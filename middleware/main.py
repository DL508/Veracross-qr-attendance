"""
main.py — Attendance middleware between the iPad kiosk app and Veracross.  v1.1

Core principle (unchanged from v1.0): a student's Daily Attendance record for a
day is a PURE FUNCTION of that day's ordered scan events, recomputed and
rewritten on every scan. Idempotent and self-healing.

v1.1 adds the features a school needs day-to-day:
  • Live attendance dashboard (/admin/dashboard) — who's in the building + absentees
  • Absentee detection and an optional sweep that marks Absent in Veracross
  • Parent-notification webhooks on configurable events (late, early departure, absent)
  • Lost/damaged-badge manual check-in (/api/manual-scan) without weakening badge security
  • /admin/status health for monitoring

Run:  uvicorn main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from veracross import VeracrossClient, VeracrossError

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("attendance")

APP_VERSION = "1.1.0"

# --------------------------------------------------------------------- config

SCHOOL_ROUTE = os.environ["VC_SCHOOL_ROUTE"]
VC_CLIENT_ID = os.environ["VC_CLIENT_ID"]
VC_CLIENT_SECRET = os.environ["VC_CLIENT_SECRET"]
VC_SCOPES = os.getenv(
    "VC_SCOPES",
    "students:list students:read daily_attendance:list "
    "daily_attendance:create daily_attendance:update",
)

ATTENDANCE_ENDPOINT = os.getenv("VC_ATTENDANCE_ENDPOINT", "daily_attendance")
F_PERSON = os.getenv("VC_FIELD_PERSON", "person_id")
F_DATE = os.getenv("VC_FIELD_DATE", "attendance_date")
F_STATUS = os.getenv("VC_FIELD_STATUS", "attendance_status_id")
F_NOTES = os.getenv("VC_FIELD_NOTES", "notes")

STATUS_PRESENT_ID = int(os.environ["STATUS_PRESENT_ID"])
STATUS_LATE_ID = int(os.environ["STATUS_LATE_ID"])
STATUS_EARLY_DEPARTURE_ID = int(os.getenv("STATUS_EARLY_DEPARTURE_ID", "0"))
STATUS_ABSENT_ID = int(os.getenv("STATUS_ABSENT_ID", "0"))   # 0 = sweep won't write to VC

SCHOOL_TZ = ZoneInfo(os.getenv("SCHOOL_TZ", "America/Los_Angeles"))
LATE_CUTOFF = dtime.fromisoformat(os.getenv("LATE_CUTOFF", "08:15"))
DISMISSAL_TIME = dtime.fromisoformat(os.getenv("DISMISSAL_TIME", "15:00"))
ABSENT_CUTOFF = dtime.fromisoformat(os.getenv("ABSENT_CUTOFF", "10:00"))  # no arrival by now => absent
DUP_WINDOW_SEC = int(os.getenv("DUP_WINDOW_SEC", "90"))

QR_SIGNING_SECRET = os.environ["QR_SIGNING_SECRET"]
ALLOW_UNSIGNED_IDS = os.getenv("ALLOW_UNSIGNED_IDS", "false").lower() == "true"

DEVICE_KEYS: dict[str, str] = {}
for pair in os.environ["DEVICE_KEYS"].split(","):
    key, _, name = pair.strip().partition("=")
    if key:
        DEVICE_KEYS[key] = name or "Unnamed kiosk"

ADMIN_KEY = os.environ["ADMIN_KEY"]
DB_PATH = os.getenv("DB_PATH", "scans.sqlite3")

# Roster (optional) — needed to know who is ABSENT (expected but never scanned).
# CSV columns: person_id, (name | first_name+last_name), grade
ROSTER_CSV = os.getenv("ROSTER_CSV", "")

# Parent-notification webhook (optional). Fired (best-effort, async) when a
# scan/sweep produces one of WEBHOOK_EVENTS. The receiver sends the email/SMS.
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")
WEBHOOK_EVENTS = {e.strip() for e in os.getenv(
    "WEBHOOK_EVENTS", "late,early_departure,absent").split(",") if e.strip()}

vc = VeracrossClient(SCHOOL_ROUTE, VC_CLIENT_ID, VC_CLIENT_SECRET, VC_SCOPES)
app = FastAPI(title="VC QR Attendance Middleware", version=APP_VERSION)

_person_locks: dict[str, threading.Lock] = {}
_person_locks_guard = threading.Lock()
_last_sync_at: dict[str, str] = {"ts": ""}   # for /admin/status

def person_lock(person_id: str) -> threading.Lock:
    with _person_locks_guard:
        return _person_locks.setdefault(person_id, threading.Lock())

# ------------------------------------------------------------------ local log

def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS events (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               person_id TEXT, student_name TEXT, direction TEXT,
               scanned_at TEXT, local_date TEXT, local_epoch REAL,
               device TEXT, synced INTEGER, detail TEXT)"""
    )
    return conn


def log_event(person_id, name, direction, local_dt, device, synced, detail=""):
    with db() as conn:
        conn.execute(
            "INSERT INTO events (person_id, student_name, direction, scanned_at,"
            " local_date, local_epoch, device, synced, detail) VALUES (?,?,?,?,?,?,?,?,?)",
            (person_id, name, direction, local_dt.isoformat(), local_dt.date().isoformat(),
             local_dt.timestamp(), device, int(synced), detail),
        )


def todays_events(person_id, local_date):
    with db() as conn:
        rows = conn.execute(
            "SELECT direction, scanned_at, synced FROM events"
            " WHERE person_id=? AND local_date=? ORDER BY local_epoch, id",
            (person_id, local_date),
        ).fetchall()
    return [(d, datetime.fromisoformat(ts).astimezone(SCHOOL_TZ), s) for d, ts, s in rows]


def scanned_ids_for(local_date):
    with db() as conn:
        rows = conn.execute("SELECT DISTINCT person_id FROM events WHERE local_date=?",
                            (local_date,)).fetchall()
    return {r[0] for r in rows}


def mark_synced(person_id, local_date):
    with db() as conn:
        conn.execute("UPDATE events SET synced=1 WHERE person_id=? AND local_date=?",
                     (person_id, local_date))

# ------------------------------------------------------- pure decision helpers

def _fmt(t): return t.strftime("%I:%M %p").lstrip("0")


def compute_status(events):
    """(veracross_status_id, human_label) from a day's ordered events. Pure."""
    arrivals = [t for d, t in events if d == "arrival"]
    last_dir, last_time = events[-1]
    if arrivals:
        arrival_late = min(arrivals).timetz().replace(tzinfo=None) > LATE_CUTOFF
    else:
        arrival_late = False
    arrival_status = STATUS_LATE_ID if arrival_late else STATUS_PRESENT_ID
    arrival_label = "Late" if arrival_late else "Present"
    before_dismissal = last_time.timetz().replace(tzinfo=None) < DISMISSAL_TIME
    if last_dir == "departure" and before_dismissal and STATUS_EARLY_DEPARTURE_ID:
        return STATUS_EARLY_DEPARTURE_ID, "Departed Early"
    if last_dir == "departure":
        return arrival_status, "Departed"
    if len(arrivals) > 1:
        return arrival_status, "Re-entry"
    return arrival_status, arrival_label


def build_notes(events, device):
    trail = " · ".join(f"{'IN' if d == 'arrival' else 'OUT'} {_fmt(t)}" for d, t in events)
    return f"{trail} (via {device})"


def event_name(direction, label):
    """Normalized event name used for webhook filtering."""
    if label == "Late":
        return "late"
    if label == "Departed Early":
        return "early_departure"
    if direction == "departure":
        return "departure"
    return "arrival"

# --------------------------------------------------------------- QR verification

def verify_payload(payload: str) -> str:
    payload = payload.strip()
    if payload.startswith("VX1."):
        parts = payload.split(".")
        if len(parts) != 4:
            raise HTTPException(400, "Malformed badge code.")
        _, person_id, issued, signature = parts
        message = f"VX1.{person_id}.{issued}".encode()
        expected = hmac.new(QR_SIGNING_SECRET.encode(), message, hashlib.sha256).hexdigest()[:16]
        if not hmac.compare_digest(signature, expected):
            raise HTTPException(422, "Badge signature is invalid — badge may be forged or from an old batch.")
        return person_id
    if ALLOW_UNSIGNED_IDS and payload.isdigit():
        return payload
    raise HTTPException(400, "Unrecognized badge format.")

# --------------------------------------------------------------- student names

_name_cache: dict[str, str] = {}

def student_name(person_id: str) -> str:
    if person_id in _name_cache:
        return _name_cache[person_id]
    roster = load_roster()
    if person_id in roster and roster[person_id]["name"]:
        _name_cache[person_id] = roster[person_id]["name"]
        return _name_cache[person_id]
    try:
        record = vc.read("students", person_id)
    except VeracrossError:
        return f"Student {person_id}"
    first = record.get("preferred_name") or record.get("first_name") or ""
    last = record.get("last_name") or ""
    name = f"{first} {last}".strip() or f"Student {person_id}"
    _name_cache[person_id] = name
    return name

# -------------------------------------------------------------------- roster

_roster_cache: dict | None = None

def load_roster() -> dict:
    """person_id -> {name, grade} from ROSTER_CSV (cached). Empty if unset."""
    global _roster_cache
    if _roster_cache is not None:
        return _roster_cache
    roster: dict[str, dict] = {}
    if ROSTER_CSV and os.path.exists(ROSTER_CSV):
        with open(ROSTER_CSV, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            cols = {c.lower().strip().replace(" ", "_"): c for c in (reader.fieldnames or [])}
            for row in reader:
                pid = (row.get(cols.get("person_id", "")) or "").strip()
                if not pid:
                    continue
                name = (row.get(cols.get("name", "")) or "").strip()
                if not name:
                    f = (row.get(cols.get("first_name", "")) or "").strip()
                    l = (row.get(cols.get("last_name", "")) or "").strip()
                    name = f"{f} {l}".strip()
                grade = (row.get(cols.get("grade", "")) or "").strip()
                roster[pid] = {"name": name or f"Student {pid}", "grade": grade}
    _roster_cache = roster
    return roster

# -------------------------------------------------------------------- webhook

def fire_webhook(event: str, data: dict):
    """Best-effort async POST so parents can be notified. Never blocks a scan."""
    if not WEBHOOK_URL or event not in WEBHOOK_EVENTS:
        return
    payload = {"event": event, **data}

    def _post():
        try:
            httpx.post(WEBHOOK_URL, json=payload, timeout=4.0)
        except Exception as exc:
            log.warning("Webhook POST failed for %s: %s", event, exc)

    threading.Thread(target=_post, daemon=True).start()

# --------------------------------------------------------- Veracross upsert

def upsert_record(person_id, local_date, events, device):
    status_id, _ = compute_status(events)
    notes = build_notes(events, device)
    existing = vc.list(ATTENDANCE_ENDPOINT, params={F_PERSON: person_id, F_DATE: local_date})
    if existing:
        vc.update(ATTENDANCE_ENDPOINT, existing[0]["id"], {F_STATUS: status_id, F_NOTES: notes})
    else:
        vc.create(ATTENDANCE_ENDPOINT, {
            F_PERSON: int(person_id), F_DATE: local_date,
            F_STATUS: status_id, F_NOTES: notes,
        })
    _last_sync_at["ts"] = datetime.now(SCHOOL_TZ).isoformat()

# ------------------------------------------------- shared scan processing

def process_scan(person_id, name, direction, local, device, source="qr"):
    """Core: dedup, recompute, upsert, log, webhook. Shared by QR + manual scans."""
    local_date = local.date().isoformat()
    with person_lock(person_id):
        prior = todays_events(person_id, local_date)
        synced_same = [t for d, t, s in prior if d == direction and s == 1]
        if synced_same and abs((local - max(synced_same)).total_seconds()) < DUP_WINDOW_SEC:
            _, label = compute_status([(d, t) for d, t, _ in prior] or [(direction, local)])
            return {"ok": True, "student_name": name, "status": label,
                    "already_recorded": True, "deferred": False, "message": None}

        events = [(d, t) for d, t, _ in prior] + [(direction, local)]
        _, label = compute_status(events)
        try:
            t0 = time.perf_counter()
            upsert_record(person_id, local_date, events, device)
            sync_ms = round((time.perf_counter() - t0) * 1000, 1)
            log_event(person_id, name, direction, local, device, synced=True)
            log.info("REALTIME sync %s %s -> %s in %.1f ms", person_id, direction, label, sync_ms)
            fire_webhook(event_name(direction, label), {
                "person_id": person_id, "student_name": name, "status": label,
                "direction": direction, "time": local.isoformat(),
                "date": local_date, "device": device, "source": source,
            })
            return {"ok": True, "student_name": name, "status": label,
                    "already_recorded": False, "deferred": False, "message": None,
                    "veracross_sync_ms": sync_ms}
        except VeracrossError as exc:
            log_event(person_id, name, direction, local, device, synced=False, detail=str(exc))
            log.error("Deferred scan for %s: %s", person_id, exc)
            return {"ok": True, "student_name": name, "status": label,
                    "already_recorded": False, "deferred": True,
                    "message": "Saved — will sync to Veracross automatically."}

# -------------------------------------------------- dashboard/absentee helpers

def today_rows(local_date):
    """Per-student status for the dashboard: roster ∪ anyone who scanned."""
    roster = load_roster()
    now_local = datetime.now(SCHOOL_TZ)
    past_absent_cutoff = (local_date < now_local.date().isoformat()) or \
        (local_date == now_local.date().isoformat() and
         now_local.timetz().replace(tzinfo=None) >= ABSENT_CUTOFF)

    ids = set(roster.keys()) | scanned_ids_for(local_date)
    rows = []
    for pid in ids:
        evs = todays_events(pid, local_date)
        info = roster.get(pid, {})
        name = info.get("name") or _name_cache.get(pid) or f"Student {pid}"
        grade = info.get("grade", "")
        if evs:
            _, label = compute_status([(d, t) for d, t, _ in evs])
            in_building = evs[-1][0] == "arrival"
            trail = " · ".join(f"{'IN' if d == 'arrival' else 'OUT'} {_fmt(t)}" for d, t, _ in evs)
            last_time = _fmt(evs[-1][1])
        else:
            label = "Absent" if past_absent_cutoff else "Not in yet"
            in_building = False
            trail = ""
            last_time = ""
        rows.append({"person_id": pid, "name": name, "grade": grade,
                     "status": label, "in_building": in_building,
                     "trail": trail, "last_time": last_time,
                     "in_roster": pid in roster})
    rows.sort(key=lambda r: (r["status"], r["name"]))
    return rows


def absentees_for(local_date):
    """Roster students with no arrival event on the date."""
    roster = load_roster()
    scanned = scanned_ids_for(local_date)
    out = []
    for pid, info in roster.items():
        evs = todays_events(pid, local_date)
        if not any(d == "arrival" for d, _, _ in evs):
            out.append({"person_id": pid, "name": info.get("name", f"Student {pid}"),
                        "grade": info.get("grade", "")})
    return out

# -------------------------------------------------------------------- schemas

class ScanIn(BaseModel):
    payload: str
    direction: str
    scanned_at: datetime
    device_name: str | None = None

class ManualScanIn(BaseModel):
    person_id: str
    direction: str
    scanned_at: datetime
    device_name: str | None = None
    staff: str | None = None   # who performed the manual entry (for the audit log)

# ------------------------------------------------------------------ endpoints

def _require_admin(key):
    if key != ADMIN_KEY:
        raise HTTPException(401, "Bad admin key.")


@app.get("/api/health")
def health():
    return {"ok": True, "version": APP_VERSION}


@app.post("/api/scan")
def scan(body: ScanIn, x_device_key: str | None = Header(default=None)):
    if x_device_key not in DEVICE_KEYS:
        raise HTTPException(401, "Unknown device key.")
    device = body.device_name or DEVICE_KEYS[x_device_key]
    if body.direction not in ("arrival", "departure"):
        raise HTTPException(400, "direction must be 'arrival' or 'departure'.")
    person_id = verify_payload(body.payload)
    name = student_name(person_id)
    local = body.scanned_at.astimezone(SCHOOL_TZ)
    return JSONResponse(process_scan(person_id, name, body.direction, local, device, source="qr"))


@app.post("/api/manual-scan")
def manual_scan(body: ManualScanIn, x_device_key: str | None = Header(default=None)):
    """Lost/damaged-badge fallback: a trusted kiosk (valid device key, gated
    behind the staff PIN in the app) checks a student in/out by ID — WITHOUT
    enabling unsigned QR codes globally. Flagged in the audit log as manual."""
    if x_device_key not in DEVICE_KEYS:
        raise HTTPException(401, "Unknown device key.")
    if body.direction not in ("arrival", "departure"):
        raise HTTPException(400, "direction must be 'arrival' or 'departure'.")
    if not body.person_id.isdigit():
        raise HTTPException(400, "person_id must be numeric.")
    device = f"manual:{body.staff or DEVICE_KEYS[x_device_key]}"
    name = student_name(body.person_id)
    local = body.scanned_at.astimezone(SCHOOL_TZ)
    result = process_scan(body.person_id, name, body.direction, local, device, source="manual")
    result["manual"] = True
    return JSONResponse(result)


@app.get("/admin/status")
def status(key: str = ""):
    _require_admin(key)
    today = datetime.now(SCHOOL_TZ).date().isoformat()
    with db() as conn:
        unsynced = conn.execute("SELECT COUNT(*) FROM events WHERE synced=0").fetchone()[0]
        today_count = conn.execute("SELECT COUNT(DISTINCT person_id) FROM events WHERE local_date=?",
                                   (today,)).fetchone()[0]
    token_ok = True
    try:
        vc._get_token()
    except VeracrossError:
        token_ok = False
    return {"ok": True, "version": APP_VERSION, "veracross_token_ok": token_ok,
            "unsynced_events": unsynced, "students_scanned_today": today_count,
            "roster_size": len(load_roster()), "last_sync_at": _last_sync_at["ts"] or None,
            "webhook_configured": bool(WEBHOOK_URL)}


@app.get("/admin/today.json")
def today_json(key: str = "", date: str | None = None):
    _require_admin(key)
    d = date or datetime.now(SCHOOL_TZ).date().isoformat()
    rows = today_rows(d)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    in_building = sum(1 for r in rows if r["in_building"])
    return {"date": d, "counts": counts, "in_building": in_building,
            "total": len(rows), "students": rows,
            "roster_configured": bool(load_roster())}


@app.get("/admin/absentees")
def absentees(key: str = "", date: str | None = None):
    _require_admin(key)
    if not load_roster():
        raise HTTPException(400, "No roster configured. Set ROSTER_CSV to compute absentees.")
    d = date or datetime.now(SCHOOL_TZ).date().isoformat()
    out = absentees_for(d)
    return {"date": d, "absent_count": len(out), "absentees": out}


@app.post("/admin/absentee-sweep")
def absentee_sweep(key: str = "", date: str | None = None):
    """Mark roster students with no arrival as Absent in Veracross (idempotent)
    and fire an 'absent' webhook for each newly-marked student."""
    _require_admin(key)
    if not load_roster():
        raise HTTPException(400, "No roster configured (set ROSTER_CSV).")
    d = date or datetime.now(SCHOOL_TZ).date().isoformat()
    marked = already = notified = 0
    for a in absentees_for(d):
        pid = a["person_id"]
        try:
            existing = vc.list(ATTENDANCE_ENDPOINT, params={F_PERSON: pid, F_DATE: d})
            if existing:
                already += 1
                continue
            if STATUS_ABSENT_ID:
                vc.create(ATTENDANCE_ENDPOINT, {
                    F_PERSON: int(pid), F_DATE: d, F_STATUS: STATUS_ABSENT_ID,
                    F_NOTES: "No arrival scan by cutoff (auto-marked absent)",
                })
                marked += 1
            fire_webhook("absent", {"person_id": pid, "student_name": a["name"],
                                    "status": "Absent", "date": d, "source": "sweep"})
            notified += 1
        except VeracrossError as exc:
            log.error("Absentee sweep failed for %s: %s", pid, exc)
    return {"ok": True, "date": d, "absent_marked": marked,
            "already_had_record": already, "notified": notified,
            "status_write_enabled": bool(STATUS_ABSENT_ID)}


@app.post("/admin/reconcile")
def reconcile(key: str = ""):
    _require_admin(key)
    with db() as conn:
        groups = conn.execute(
            "SELECT DISTINCT person_id, local_date FROM events WHERE synced=0").fetchall()
    healed = failed = 0
    for person_id, local_date in groups:
        with person_lock(person_id):
            events = [(d, t) for d, t, _ in todays_events(person_id, local_date)]
            try:
                upsert_record(person_id, local_date, events, "reconcile")
                mark_synced(person_id, local_date)
                healed += 1
            except VeracrossError:
                failed += 1
    return {"ok": failed == 0, "healed": healed, "still_failing": failed}


@app.get("/admin/export.csv")
def export_csv(key: str = "", date: str | None = None):
    _require_admin(key)
    query = ("SELECT person_id, student_name, local_date, direction, scanned_at,"
             " device, synced FROM events")
    params: tuple = ()
    if date:
        query += " WHERE local_date = ?"
        params = (date,)
    with db() as conn:
        rows = conn.execute(query + " ORDER BY local_epoch, id", params).fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["person_id", "student_name", "date", "direction", "scanned_at",
                "device", "synced_to_veracross"])
    w.writerows(rows)
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=attendance_scans.csv"})


@app.get("/admin/dashboard", response_class=HTMLResponse)
def dashboard(key: str = ""):
    _require_admin(key)
    return DASHBOARD_HTML.replace("__KEY__", key)


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Attendance — Live</title>
<style>
 :root{--bg:#f1f5f9;--card:#fff;--ink:#0f172a;--muted:#64748b;--line:#e2e8f0}
 @media(prefers-color-scheme:dark){:root{--bg:#0b1220;--card:#111a2e;--ink:#e2e8f0;--muted:#94a3b8;--line:#24314d}}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
   font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;padding:20px}
 h1{font-size:20px;margin:0 0 2px}.sub{color:var(--muted);font-size:13px;margin:0 0 16px}
 .cards{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}
 .c{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 18px;min-width:120px}
 .c .n{font-size:28px;font-weight:700}.c .l{color:var(--muted);font-size:12px}
 .tools{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:12px}
 input,select{padding:9px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);font-size:14px}
 table{width:100%;border-collapse:collapse;background:var(--card);border-radius:12px;overflow:hidden}
 th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);font-size:14px}
 th{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}
 .pill{padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;color:#fff;white-space:nowrap}
 .Present,.Re-entry{background:#16a34a}.Late{background:#ea580c}.Departed,.Departed-Early{background:#f59e0b;color:#1f2937}
 .Absent{background:#dc2626}.Not-in-yet{background:#64748b}
 .trail{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
</style></head><body>
 <h1>Attendance — Live</h1>
 <p class="sub">Auto-refreshes every 20s · <span id="date"></span> · <span id="upd"></span></p>
 <div class="cards" id="cards"></div>
 <div class="tools">
   <input id="q" placeholder="Search name or ID…" oninput="render()">
   <select id="g" onchange="render()"><option value="">All grades</option></select>
   <select id="s" onchange="render()">
     <option value="">All statuses</option><option>Present</option><option>Late</option>
     <option>Departed</option><option>Departed Early</option><option>Re-entry</option>
     <option>Absent</option><option>Not in yet</option></select>
 </div>
 <table><thead><tr><th>Student</th><th>Grade</th><th>Status</th><th>In?</th><th>Timeline</th></tr></thead>
 <tbody id="rows"></tbody></table>
<script>
const KEY="__KEY__"; let DATA={students:[],counts:{}};
async function load(){
  try{const r=await fetch(`/admin/today.json?key=${encodeURIComponent(KEY)}`);DATA=await r.json();
    document.getElementById('date').textContent=DATA.date;
    document.getElementById('upd').textContent='updated '+new Date().toLocaleTimeString();
    const gs=[...new Set(DATA.students.map(s=>s.grade).filter(Boolean))].sort();
    const sel=document.getElementById('g');const cur=sel.value;
    sel.innerHTML='<option value="">All grades</option>'+gs.map(g=>`<option>${g}</option>`).join('');sel.value=cur;
    cards();render();
  }catch(e){document.getElementById('upd').textContent='connection error';}
}
function cards(){
  const c=DATA.counts||{};const order=['Present','Late','Re-entry','Departed','Departed Early','Absent','Not in yet'];
  const html=[`<div class="c"><div class="n">${DATA.in_building||0}</div><div class="l">In building</div></div>`,
    `<div class="c"><div class="n">${DATA.total||0}</div><div class="l">On roster</div></div>`]
    .concat(order.filter(k=>c[k]).map(k=>`<div class="c"><div class="n">${c[k]}</div><div class="l">${k}</div></div>`));
  document.getElementById('cards').innerHTML=html.join('');
}
function render(){
  const q=document.getElementById('q').value.toLowerCase();
  const g=document.getElementById('g').value, s=document.getElementById('s').value;
  const rows=DATA.students.filter(x=>
    (!q||x.name.toLowerCase().includes(q)||x.person_id.includes(q))&&
    (!g||String(x.grade)===g)&&(!s||x.status===s));
  document.getElementById('rows').innerHTML=rows.map(x=>{
    const cls=x.status.replace(/ /g,'-');
    return `<tr><td>${x.name}</td><td>${x.grade||''}</td>
      <td><span class="pill ${cls}">${x.status}</span></td>
      <td>${x.in_building?'✅':''}</td><td class="trail">${x.trail||''}</td></tr>`;}).join('');
}
load(); setInterval(load, 20000);
</script></body></html>"""
