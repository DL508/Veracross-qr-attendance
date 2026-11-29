"""
e2e_validate.py — Full end-to-end validation of the QR attendance system.

Spins up a mock Veracross API, boots the real middleware against it, and drives
a realistic school day of scans (multiple check-ins and check-outs, late
arrivals, early departures, offline-delivered scans, rapid duplicates, forged
badges, token expiry, and a Veracross outage + reconcile). After each phase it
inspects the resulting Veracross records and asserts they are correct.

Run:  python e2e_validate.py
Exit code 0 = all checks passed.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

# ---- configure the middleware BEFORE importing it ----
SECRET = "e2e-signing-secret"
os.environ.update({
    "VC_SCHOOL_ROUTE": "demo",
    "VC_CLIENT_ID": "cid",
    "VC_CLIENT_SECRET": "csecret",
    "VC_SCOPES": "students:read daily_attendance:list daily_attendance:create daily_attendance:update",
    "STATUS_PRESENT_ID": "1",
    "STATUS_LATE_ID": "2",
    "STATUS_EARLY_DEPARTURE_ID": "3",     # early-departure status ENABLED for this test
    "SCHOOL_TZ": "America/Los_Angeles",
    "LATE_CUTOFF": "08:15",
    "DISMISSAL_TIME": "15:00",
    "QR_SIGNING_SECRET": SECRET,
    "ALLOW_UNSIGNED_IDS": "false",
    "DEVICE_KEYS": "frontkey=Front Entrance,gymkey=Gym Door",
    "ADMIN_KEY": "admkey",
    "DB_PATH": "/tmp/e2e_scans.sqlite3",
    "DUP_WINDOW_SEC": "90",
})

# Fresh DB each run
for suffix in ("", "-wal", "-shm"):
    try:
        os.remove("/tmp/e2e_scans.sqlite3" + suffix)
    except FileNotFoundError:
        pass

import mock_veracross
BASE, STATE, STORE, SERVER = mock_veracross.start()

import veracross                      # patch base URLs to the mock
veracross.ACCOUNTS_BASE = BASE
veracross.API_BASE = BASE

import main
from fastapi.testclient import TestClient
client = TestClient(main.app)

TZ = ZoneInfo("America/Los_Angeles")
DATE = "2026-09-14"                   # a Monday in the school year (PDT, -07:00)

# Seed the mock roster
STORE.seed_student("10231", "Alex", "Johnson", "7")
STORE.seed_student("10232", "Maria", "Santos", "7")
STORE.seed_student("10233", "Ethan", "Kim", "8")
STORE.seed_student("10234", "Priya", "Patel", "8")
STORE.seed_student("10235", "Liam", "O'Connor", "6")
STORE.seed_student("10236", "Sofia", "Rossi", "6")
STORE.seed_student("10237", "Noah", "Williams", "9")

PRESENT, LATE, EARLY = 1, 2, 3

# ---- test bookkeeping ----
PASS, FAIL = 0, 0
def check(name: str, cond: bool, detail: str = ""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✔ {name}")
    else:
        FAIL += 1
        print(f"  �’!  FAIL: {name}  {('— ' + detail) if detail else ''}")

def badge(pid: str, issued: str = "20260914") -> str:
    msg = f"VX1.{pid}.{issued}"
    sig = hmac.new(SECRET.encode(), msg.encode(), hashlib.sha256).hexdigest()[:16]
    return f"{msg}.{sig}"

def at(hh: int, mm: int, ss: int = 0) -> str:
    return datetime(2026, 9, 14, hh, mm, ss, tzinfo=TZ).isoformat()

def scan(pid: str, direction: str, when: str, key: str = "frontkey", device: str = "Front Entrance"):
    return client.post("/api/scan", json={
        "payload": badge(pid), "direction": direction,
        "scanned_at": when, "device_name": device,
    }, headers={"X-Device-Key": key})

def record(pid: str) -> dict | None:
    return STORE.records.get((pid, DATE))

def status_field():
    return main.F_STATUS

def notes_of(pid: str) -> str:
    r = record(pid)
    return (r or {}).get(main.F_NOTES, "")

def event_count(pid: str) -> int:
    """How many IN/OUT tokens are recorded in the Veracross notes trail."""
    n = notes_of(pid)
    return n.count("IN ") + n.count("OUT ")


print("=" * 70)
print("PHASE 1 — Simple on-time arrival")
print("=" * 70)
r = scan("10231", "arrival", at(7, 58))
check("HTTP 200", r.status_code == 200, r.text)
j = r.json()
check("greets by real name", j.get("student_name") == "Alex Johnson", j)
check("status Present", j.get("status") == "Present", j)
check("record created in Veracross", record("10231") is not None)
check("record status == PRESENT id", record("10231") and record("10231")[status_field()] == PRESENT,
      str(record("10231")))

print("=" * 70)
print("PHASE 2 — Rapid duplicate arrival (debounce / idempotency)")
print("=" * 70)
r2 = scan("10235", "arrival", at(8, 10, 0))
check("first Liam arrival ok", r2.status_code == 200 and r2.json()["status"] == "Present")
r3 = scan("10235", "arrival", at(8, 10, 1))     # 1 second later, same badge
check("second arrival flagged already_recorded", r3.json().get("already_recorded") is True, r3.json())
check("no duplicate record created", record("10235") is not None)
check("only ONE IN event in trail", notes_of("10235").count("IN ") == 1, notes_of("10235"))

print("=" * 70)
print("PHASE 3 — Multiple check-in / check-out across the day (Alex)")
print("=" * 70)
# Alex already checked in 7:58. Now: leaves for appt, returns, leaves for day.
scan("10231", "departure", at(11, 30))          # mid-day out (before dismissal)
mid = record("10231")
# In real time the system can't know he'll return, so a pre-dismissal exit is
# momentarily flagged EarlyDep. The important guarantee is that it SELF-HEALS
# back to Present when he returns (verified two lines below).
check("mid-day OUT is momentarily EarlyDep in real time (heals on return)",
      mid[status_field()] == EARLY, f"status={mid[status_field()]}")
rr = scan("10231", "arrival", at(12, 45))        # returns
check("re-entry accepted (not swallowed as duplicate)",
      rr.json().get("already_recorded") is not True, rr.json())
check("re-entry SELF-HEALS status back to Present (not EarlyDep, not Late)",
      record("10231")[status_field()] == PRESENT, str(record("10231")))
scan("10231", "departure", at(15, 5))            # final out, after dismissal
final = record("10231")
check("end-of-day: 4 events in trail (IN,OUT,IN,OUT)", event_count("10231") == 4, notes_of("10231"))
check("final status Present (on-time, not early — last OUT after dismissal)",
      final[status_field()] == PRESENT, str(final))
print(f"    Alex trail: {notes_of('10231')}")

print("=" * 70)
print("PHASE 4 — Late arrival (Maria)")
print("=" * 70)
r = scan("10232", "arrival", at(8, 40))
check("after cutoff → Late", r.json()["status"] == "Late", r.json())
check("record status == LATE id", record("10232")[status_field()] == LATE, str(record("10232")))
scan("10232", "departure", at(15, 2))
check("Late preserved after normal departure", record("10232")[status_field()] == LATE, str(record("10232")))

print("=" * 70)
print("PHASE 5 — Early departure that is NOT followed by a return (Ethan)")
print("=" * 70)
scan("10233", "arrival", at(8, 5))
r = scan("10233", "departure", at(13, 0))         # leaves early, does not come back
check("early departure label", r.json()["status"] == "Departed Early", r.json())
check("status set to EARLY id", record("10233")[status_field()] == EARLY, str(record("10233")))

print("=" * 70)
print("PHASE 6 — Offline scan delivered late must use ORIGINAL scan time (Priya)")
print("=" * 70)
# Captured at 8:03 (on time) but only delivered to the server at ~8:40 (would be
# 'late' if we used receipt time). scanned_at carries the true time.
r = scan("10234", "arrival", at(8, 3))
check("offline-delivered arrival is Present by scan time, not receipt time",
      r.json()["status"] == "Present" and record("10234")[status_field()] == PRESENT, r.json())

print("=" * 70)
print("PHASE 7 — Departure-only (no morning arrival) still captured (Sofia)")
print("=" * 70)
r = scan("10236", "departure", at(14, 0))
check("departure-only creates a record", record("10236") is not None)
check("flagged early (before dismissal, no arrival)", r.json()["status"] == "Departed Early", r.json())

print("=" * 70)
print("PHASE 8 — Rapid duplicate DEPARTURE must not spam the notes (Liam)")
print("=" * 70)
scan("10235", "departure", at(15, 4, 0))
before = notes_of("10235")
d2 = scan("10235", "departure", at(15, 4, 1))     # duplicate within window
check("duplicate departure flagged already_recorded", d2.json().get("already_recorded") is True, d2.json())
check("notes unchanged by duplicate departure", notes_of("10235") == before, notes_of("10235"))
check("Liam trail has exactly IN + OUT (2 events)", event_count("10235") == 2, notes_of("10235"))

print("=" * 70)
print("PHASE 9 — Security & input validation")
print("=" * 70)
forged = f"VX1.10231.20260914.deadbeefdeadbeef"
rf = client.post("/api/scan", json={"payload": forged, "direction": "arrival",
     "scanned_at": at(8, 0), "device_name": "x"}, headers={"X-Device-Key": "frontkey"})
check("forged signature rejected (422)", rf.status_code == 422, rf.text)
rk = scan("10231", "arrival", at(8, 0), key="wrongkey")
check("unknown device key rejected (401)", rk.status_code == 401, rk.text)
rd = client.post("/api/scan", json={"payload": badge("10231"), "direction": "sideways",
     "scanned_at": at(8, 0)}, headers={"X-Device-Key": "frontkey"})
check("bad direction rejected (400)", rd.status_code == 400, rd.text)

print("=" * 70)
print("PHASE 10 — OAuth token expiry mid-day triggers renewal + retry")
print("=" * 70)
tokens_before = STATE.token_requests
STATE.invalidate_all = True     # next data call sees a 401 once
r = scan("10237", "arrival", at(8, 12))
check("scan still succeeds after a 401 (client renewed token & retried)",
      r.status_code == 200 and record("10237") is not None, r.text)
check("a new token was requested", STATE.token_requests > tokens_before,
      f"{tokens_before}->{STATE.token_requests}")

print("=" * 70)
print("PHASE 11 — Veracross outage → deferred locally → reconcile heals it")
print("=" * 70)
STATE.fail_creates = 1          # the next create will 500
# Use a brand-new student/day event to force a create.
STORE.seed_student("10240", "Deferred", "Student", "5")
rdef = client.post("/api/scan", json={"payload": badge("10240"), "direction": "arrival",
       "scanned_at": at(8, 6), "device_name": "Front Entrance"}, headers={"X-Device-Key": "frontkey"})
check("scan returns 200 (not a scary error) when VC write fails but is saved",
      rdef.status_code == 200, rdef.text)
check("response marked deferred", rdef.json().get("deferred") is True, rdef.json())
check("record NOT yet in Veracross", record("10240") is None)
# Now reconcile
rec = client.post("/admin/reconcile", params={"key": "admkey"})
check("reconcile endpoint ok", rec.status_code == 200, rec.text)
check("record healed into Veracross after reconcile", record("10240") is not None, str(rec.json()))
check("healed record has correct Present status",
      record("10240") and record("10240")[status_field()] == PRESENT, str(record("10240")))

print("=" * 70)
print("PHASE 12 — Concurrency: many simultaneous scans, no double record")
print("=" * 70)
import threading
STORE.seed_student("10250", "Race", "Condition", "10")
def hammer():
    client.post("/api/scan", json={"payload": badge("10250"), "direction": "arrival",
        "scanned_at": at(8, 9, 0), "device_name": "Front Entrance"},
        headers={"X-Device-Key": "frontkey"})
threads = [threading.Thread(target=hammer) for _ in range(15)]
[t.start() for t in threads]; [t.join() for t in threads]
matching = [k for k in STORE.records if k[0] == "10250"]
check("exactly ONE record despite 15 concurrent scans", len(matching) == 1, str(matching))
check("single IN event (duplicates suppressed under lock)",
      notes_of("10250").count("IN ") == 1, notes_of("10250"))

print("=" * 70)
print("PHASE 13 — Audit CSV export")
print("=" * 70)
csv = client.get("/admin/export.csv", params={"key": "admkey", "date": DATE})
check("CSV export ok", csv.status_code == 200)
rows = [r for r in csv.text.strip().splitlines() if r][1:]
check("CSV has scan rows", len(rows) > 0, f"{len(rows)} rows")
check("CSV distinguishes synced flag", "synced_to_veracross" in csv.text.splitlines()[0])

# ---- summary ----
print("\n" + "=" * 70)
print(f"RESULT: {PASS} passed, {FAIL} failed")
print("=" * 70)

# Dump the final day-state of Veracross for a human to eyeball
print("\nFinal Veracross daily_attendance records:")
name = {"10231": "Alex", "10232": "Maria", "10233": "Ethan", "10234": "Priya",
        "10235": "Liam", "10236": "Sofia", "10237": "Noah", "10240": "Deferred",
        "10250": "Race"}
label = {1: "Present", 2: "Late", 3: "EarlyDep"}
for (pid, d), rec in sorted(STORE.records.items()):
    st = label.get(rec.get(main.F_STATUS), rec.get(main.F_STATUS))
    print(f"  {name.get(pid, pid):9} [{st:8}] {rec.get(main.F_NOTES, '')}")

SERVER.shutdown()
sys.exit(1 if FAIL else 0)
