# End-to-end validation

`e2e_validate.py` boots the **real middleware** against `mock_veracross.py`
(a faithful in-process mock of the Veracross Data API v3) and drives a full
simulated school day, asserting the resulting attendance records are correct.

```bash
cd middleware
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=.:tests python tests/e2e_validate.py
# exit 0 = all checks passed
```

## What it covers (41 assertions)

| Phase | Scenario |
|---|---|
| 1  | On-time arrival → Present record created |
| 2  | Rapid duplicate arrival → one record, `already_recorded`, no note spam |
| 3  | **Multiple check-in/out** (in → out → in → out) → full IN/OUT trail, status self-heals on return |
| 4  | Late arrival → Late, preserved through departure |
| 5  | Early departure (no return) → Early Departure status |
| 6  | Offline scan delivered late uses the ORIGINAL scan time (Present, not Late) |
| 7  | Departure-only (no arrival) still captured |
| 8  | Rapid duplicate departure → no duplicate note |
| 9  | Forged badge (422), unknown device key (401), bad direction (400) |
| 10 | OAuth token expiry mid-day → automatic renewal + retry |
| 11 | Veracross outage → scan deferred locally → `/admin/reconcile` heals it |
| 12 | 15 concurrent scans of one student → exactly one record (per-student lock) |
| 13 | Audit CSV export with synced flag |

`v11_validate.py` adds 25 checks for the V1.1 features: manual (lost-badge)
check-in, the live dashboard data, absentee listing + idempotent sweep, parent
webhooks (late / early-departure / absent), and `/admin/status`.

Also run `python tests/realtime_validate.py` to confirm updates are real-time
(synchronous write + read-after-write) and that manual `/admin/reconcile` sync
works on demand — not on a 24-hour clock.

Extra edge probes (run separately in dev): cross-midnight day split,
multi-kiosk single record, idempotent replay.

## Mock semantics

`mock_veracross.py` mirrors the documented API: client-credentials token flow
with expiry, `{"data": ...}` envelopes, PATCH partial updates, Bearer
enforcement (expired/invalid → 401), and fault injection so the deferred/heal
path can be exercised. Because it runs in-process, the test inspects the store
directly to verify exactly what would land in Veracross.
