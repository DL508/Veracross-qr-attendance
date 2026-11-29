"""
v11_validate.py — Validation for the V1.1 features:
  • Manual (lost-badge) check-in without enabling unsigned QR globally
  • Live dashboard data (/admin/today.json) with roster + absentee derivation
  • Absentee listing and sweep (marks Absent in Veracross, idempotent)
  • Parent-notification webhook firing on late / early-departure / absent
  • /admin/status health
Boots the real middleware against the mock Veracross, plus a tiny webhook sink.

Run:  PYTHONPATH=.:tests python tests/v11_validate.py
"""
from __future__ import annotations
import hashlib, hmac, json, os, sys, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

SECRET = "v11-secret"
# write a small roster file for absentee computation
ROSTER = "/tmp/v11_roster.csv"
open(ROSTER, "w").write(
    "person_id,first_name,last_name,grade\n"
    "10231,Alex,Johnson,7\n10232,Maria,Santos,7\n10233,Ethan,Kim,8\n"
    "10234,Priya,Patel,8\n10235,Liam,O'Connor,6\n")

# webhook sink
HOOKS = []
class Hook(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        HOOKS.append(json.loads(self.rfile.read(n) or b"{}"))
        self.send_response(200); self.end_headers()
hook_srv = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
HOOK_URL = f"http://127.0.0.1:{hook_srv.server_address[1]}/notify"
threading.Thread(target=hook_srv.serve_forever, daemon=True).start()

os.environ.update({
    "VC_SCHOOL_ROUTE": "demo", "VC_CLIENT_ID": "c", "VC_CLIENT_SECRET": "s",
    "STATUS_PRESENT_ID": "1", "STATUS_LATE_ID": "2", "STATUS_EARLY_DEPARTURE_ID": "3",
    "STATUS_ABSENT_ID": "4",
    "SCHOOL_TZ": "America/Los_Angeles", "LATE_CUTOFF": "08:15", "DISMISSAL_TIME": "15:00",
    "ABSENT_CUTOFF": "10:00", "QR_SIGNING_SECRET": SECRET,
    "DEVICE_KEYS": "k=Front Entrance", "ADMIN_KEY": "adm", "DB_PATH": "/tmp/v11_scans.sqlite3",
    "ROSTER_CSV": ROSTER, "WEBHOOK_URL": HOOK_URL,
    "WEBHOOK_EVENTS": "late,early_departure,absent", "DUP_WINDOW_SEC": "90",
})
for sfx in ("", "-wal", "-shm"):
    try: os.remove("/tmp/v11_scans.sqlite3" + sfx)
    except FileNotFoundError: pass

import mock_veracross
BASE, STATE, STORE, SRV = mock_veracross.start()
import veracross; veracross.ACCOUNTS_BASE = BASE; veracross.API_BASE = BASE
import main
from fastapi.testclient import TestClient
client = TestClient(main.app)

TZ = ZoneInfo("America/Los_Angeles"); DATE = "2026-09-14"
for pid, f, l in [("10231","Alex","Johnson"),("10232","Maria","Santos"),
                  ("10233","Ethan","Kim"),("10234","Priya","Patel"),("10235","Liam","O'Connor")]:
    STORE.seed_student(pid, f, l, "7")

def badge(pid):
    m = f"VX1.{pid}.20260914"; return m + "." + hmac.new(SECRET.encode(), m.encode(), hashlib.sha256).hexdigest()[:16]
def at(h, m, s=0): return datetime(2026,9,14,h,m,s,tzinfo=TZ).isoformat()
def scan(pid, d, when): return client.post("/api/scan", json={"payload":badge(pid),"direction":d,"scanned_at":when,"device_name":"Front Entrance"}, headers={"X-Device-Key":"k"})
def rec(pid): return STORE.records.get((pid, DATE))

P=F=0
def ck(n,c,d=""):
    global P,F
    if c: P+=1; print(f"  ✔ {n}")
    else: F+=1; print(f"  ✗ FAIL: {n}  {d}")

print("="*68); print("1. Manual (lost-badge) check-in — no global unsigned IDs"); print("="*68)
# ALLOW_UNSIGNED_IDS is false; a plain-id QR scan must still be rejected
bad = client.post("/api/scan", json={"payload":"10231","direction":"arrival","scanned_at":at(8,0)}, headers={"X-Device-Key":"k"})
ck("plain-ID via /api/scan still rejected (badge security intact)", bad.status_code == 400, bad.text)
# but a trusted kiosk can manually check in by ID
m = client.post("/api/manual-scan", json={"person_id":"10231","direction":"arrival","scanned_at":at(8,2),"staff":"Ms. Rivera"}, headers={"X-Device-Key":"k"})
ck("manual-scan accepted from trusted device", m.status_code == 200 and m.json().get("manual") is True, m.text)
ck("manual-scan created the Veracross record (Present)", rec("10231") and rec("10231")[main.F_STATUS]==1, str(rec("10231")))
ck("manual-scan rejects a bad device key", client.post("/api/manual-scan", json={"person_id":"10231","direction":"arrival","scanned_at":at(8,2)}, headers={"X-Device-Key":"nope"}).status_code == 401)
ck("manual-scan rejects non-numeric id", client.post("/api/manual-scan", json={"person_id":"abc","direction":"arrival","scanned_at":at(8,2)}, headers={"X-Device-Key":"k"}).status_code == 400)

print("="*68); print("2. Live dashboard data (/admin/today.json)"); print("="*68)
scan("10232","arrival",at(8,40))              # Maria late
scan("10233","arrival",at(8,5))               # Ethan present
scan("10233","departure",at(13,0))            # Ethan early departure
tj = client.get("/admin/today.json", params={"key":"adm","date":DATE}).json()
byid = {r["person_id"]: r for r in tj["students"]}
ck("dashboard lists the whole roster", tj["total"] >= 5, tj["total"])
ck("Alex shows Present", byid["10231"]["status"]=="Present")
ck("Maria shows Late", byid["10232"]["status"]=="Late")
ck("Ethan shows Departed Early", byid["10233"]["status"]=="Departed Early")
ck("Priya (never scanned, after cutoff) shows Absent", byid["10234"]["status"]=="Absent", byid["10234"])
ck("in_building counts only those currently in", tj["in_building"]>=2)
ck("dashboard HTML renders with key", client.get("/admin/dashboard", params={"key":"adm"}).status_code==200)
ck("dashboard rejects bad key", client.get("/admin/today.json", params={"key":"x"}).status_code==401)

print("="*68); print("3. Absentee listing + sweep (idempotent, marks Absent in VC)"); print("="*68)
ab = client.get("/admin/absentees", params={"key":"adm","date":DATE}).json()
absent_ids = {a["person_id"] for a in ab["absentees"]}
ck("absentees = roster students with no arrival (Priya, Liam)", absent_ids=={"10234","10235"}, str(absent_ids))
HOOKS.clear()
sw = client.post("/admin/absentee-sweep", params={"key":"adm","date":DATE}).json()
ck("sweep marked 2 absent in Veracross", sw["absent_marked"]==2, sw)
ck("Priya now has Absent record (status 4)", rec("10234") and rec("10234")[main.F_STATUS]==4, str(rec("10234")))
# idempotency: running again marks 0 new (records already exist)
sw2 = client.post("/admin/absentee-sweep", params={"key":"adm","date":DATE}).json()
ck("sweep is idempotent (0 new on second run)", sw2["absent_marked"]==0 and sw2["already_had_record"]==2, sw2)

print("="*68); print("4. Parent-notification webhooks"); print("="*68)
time.sleep(0.4)  # let async webhook threads deliver
events = [h["event"] for h in HOOKS]
ck("absent webhook fired for each swept student", events.count("absent")==2, events)
HOOKS.clear()
scan("10235","arrival",at(9,30))              # Liam arrives late -> 'late' webhook
time.sleep(0.4)
ck("late arrival fires a 'late' webhook", any(h["event"]=="late" and h["person_id"]=="10235" for h in HOOKS), HOOKS)
HOOKS.clear()
scan("10231","departure",at(12,0))            # Alex early departure -> 'early_departure'
time.sleep(0.4)
ck("early departure fires an 'early_departure' webhook", any(h["event"]=="early_departure" for h in HOOKS), HOOKS)
HOOKS.clear()
scan("10231","arrival",at(12,30))             # ordinary re-entry -> NOT in WEBHOOK_EVENTS
time.sleep(0.3)
ck("ordinary arrival does NOT spam webhooks", all(h["event"]!="arrival" for h in HOOKS), HOOKS)

print("="*68); print("5. /admin/status health"); print("="*68)
st = client.get("/admin/status", params={"key":"adm"}).json()
ck("status reports version 1.1.0", st["version"]=="1.1.0", st)
ck("status reports roster size", st["roster_size"]==5, st)
ck("status reports Veracross token ok", st["veracross_token_ok"] is True, st)
ck("status reports webhook configured", st["webhook_configured"] is True, st)

print("\n" + "="*68)
print(f"RESULT: {P} passed, {F} failed")
print("="*68)
SRV.shutdown(); hook_srv.shutdown()
sys.exit(1 if F else 0)
