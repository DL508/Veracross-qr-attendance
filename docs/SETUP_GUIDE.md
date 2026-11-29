# QR Attendance for Veracross — Setup & Integration Guide

This guide walks a school administrator and IT staff through deploying a complete QR-code attendance system: students scan a personal QR badge on an iPad at the door when they arrive or leave, and their Daily Attendance record in Veracross is updated in real time.

---

## 1. How the system works

```
┌──────────────┐   scan    ┌─────────────────┐  OAuth2 + Data API v3  ┌────────────┐
│ Student QR    │ ────────▶ │ iPad kiosk app  │ ──────┐               │            │
│ badge (print) │           │ (AttendanceScanner)      │               │  Veracross │
└──────────────┘           └─────────────────┘        ▼               │  SIS       │
                                    │ HTTPS      ┌──────────────┐     │            │
                                    └──────────▶ │  Middleware  │ ──▶ │  Daily     │
                                    X-Device-Key │  (FastAPI)   │     │  Attendance│
                                                 └──────────────┘     └────────────┘
```

Three components, all included in this package:

1. **iPad kiosk app** (`ios-app/`) — a SwiftUI app that continuously scans QR codes, shows a big green/orange confirmation with the student's name, works offline (queues scans and syncs later), and auto-switches between Arrival and Departure modes.
2. **Middleware server** (`middleware/`) — a small FastAPI service the school hosts (any always-on machine or a $5/month cloud VM). It verifies badge signatures, applies your school's Present/Late rules, and writes Daily Attendance records to Veracross through the Data API v3. It also keeps a local audit log of every scan.
3. **QR badge generator** (`qr-generator/`) — a script the admin runs to produce one QR badge per student, either pulled live from Veracross student records or from a CSV exported from an Axiom query. It outputs individual PNGs plus a print-ready PDF of badge cards.

### Why is there a middleware server? Why doesn't the iPad talk to Veracross directly?

Veracross's own security guidance requires it: access tokens created with client credentials are only for secure, server-side use, and the client secret must never be hard-coded into mobile apps or front-end code. The iPad therefore holds no Veracross credentials at all — only a revocable per-device key for your middleware. This also gives you offline resilience, a single place to change attendance rules, and an audit log.

### About the "Daily Attendance Import Type" article

The Veracross article you may have seen (community.veracross.com → "Daily Attendance Import Type") describes the **Data Importer**, a batch tool where an admin uploads a CSV of daily attendance records through the Importer site. That is a manual, batch path — not real-time. This system uses the **Veracross Data API v3** for true real-time updates, and keeps the CSV importer available as a documented fallback (Section 9) using the middleware's export endpoint. Note that per Veracross, the importer only accepts records for the current school year.

---

## 2. Prerequisites

Before you start, make sure you have:

1. A Veracross admin (or IT) account with the `OAuth_App_Admin` security role in Axiom, so you can create an OAuth Application and enable API scopes.
2. Your school's **school route** — the short identifier in your Axiom/Portals URLs (e.g. `https://axiom.veracross.com/myschool/...` → route is `myschool`). It's the same route used for API calls.
3. A server to run the middleware: any Linux machine, on-prem VM, or small cloud instance with Python 3.11+ and HTTPS (a free Let's Encrypt certificate behind Caddy or nginx is fine). It must be reachable from the school Wi-Fi the iPads use.
4. A Mac with Xcode 15+ and an Apple Developer account (a free account works for testing; a paid organization account is needed for long-term deployment — see Section 6.4).
5. One or more iPads (any model that runs iPadOS 16+), ideally with mounts near the entrances.
6. A printer for the badge sheets (card stock and laminating pouches recommended).

---

## 3. Part 1 — Configure Veracross

### 3.1 Create an OAuth Application

1. Log in to Axiom and open the **Identity & Access Management (IAM)** homepage.
2. Create a new **OAuth Application** for internal use (Veracross also supports inviting a partner, but for a school-built integration you create it yourself). If you don't see the option, confirm your account has the `OAuth_App_Admin` role, then refresh.
3. Name it something clear, e.g. `QR Attendance Kiosk`.
4. Record the **Client ID** and **Client Secret** it generates. Treat the secret like a password — it will live only in the middleware's `.env` file on the server. If it ever leaks, you can reset it from the same screen (this invalidates the old one immediately).

### 3.2 Enable the required scopes

On the OAuth Application's scope list, enable only what this integration needs:

1. `List Students` and `Read Student` — used by the badge generator (student roster) and by the middleware (to greet students by name).
2. The **Daily Attendance** scopes for list, create, and update. On each endpoint page at https://api-docs.veracross.com the exact scope string is shown (the pattern is `resource:action`, e.g. `students:list`); copy the daily-attendance scope names exactly as the docs show them.

Veracross best practice is to keep the scope list minimal, and schools can decline scopes case-by-case — don't enable anything beyond the above.

### 3.3 Verify the Daily Attendance endpoint schema (5 minutes, important)

Open https://api-docs.veracross.com and find the **Daily Attendance** endpoints (List / Create / Update). Confirm three things and note them down:

1. The endpoint path (expected: `daily_attendance`).
2. The field names for the person, date, status, and notes fields (expected: `person_id`, `attendance_date`, `attendance_status_id`, `notes`).
3. The exact scope strings for list/create/update.

The middleware ships with those expected defaults, and every one of them is configurable in `.env` (`VC_ATTENDANCE_ENDPOINT`, `VC_FIELD_*`, `VC_SCOPES`) — so if your instance's schema differs, you fix it with a config edit, not a code change.

### 3.4 Find your attendance status IDs

Your Veracross instance defines its own Daily Attendance status codes (Present, Late/Tardy, Absent, etc.), each with a numeric ID. You need the IDs for **Present** and **Late** (and optionally **Early Departure**). Two ways to get them:

1. Via API (cleanest): after 3.1–3.2, call the **List Attendance Status Codes** endpoint documented at api-docs.veracross.com. A quick way from any machine with `curl`:

   ```bash
   # 1. Get a token (form-encoded, per Veracross docs)
   curl -s -X POST "https://accounts.veracross.com/YOUR_ROUTE/oauth/token" \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "grant_type=client_credentials&client_id=YOUR_ID&client_secret=YOUR_SECRET&scope=SCOPE_FROM_DOCS"

   # 2. List status codes with the returned access_token
   curl -s "https://api.veracross.com/YOUR_ROUTE/v3/attendance_status_codes" \
     -H "Authorization: Bearer THE_TOKEN"
   ```

2. Via Axiom: run a query on the attendance status configuration table and read the IDs from there, or ask your Veracross account manager.

Write down the IDs — you'll put them in the middleware `.env` as `STATUS_PRESENT_ID` and `STATUS_LATE_ID`.

---

## 4. Part 2 — Deploy the middleware server

### 4.1 Install

On your server:

```bash
git clone <this repo> && cd vc-qr-attendance/middleware   # or copy the folder
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 4.2 Configure `.env`

Open `.env` and fill in every value. The file is commented, but the critical ones:

1. `VC_SCHOOL_ROUTE`, `VC_CLIENT_ID`, `VC_CLIENT_SECRET` — from Part 1.
2. `VC_SCOPES` — the exact scope strings from step 3.3.
3. `STATUS_PRESENT_ID`, `STATUS_LATE_ID` — from step 3.4.
4. `SCHOOL_TZ`, `LATE_CUTOFF`, `DISMISSAL_TIME` — your school's timezone and bell times. A scan at or before `LATE_CUTOFF` records Present; after it, Late (with the arrival time written into the notes field). Departure scans append a "Departed hh:mm" note; departures before `DISMISSAL_TIME` can optionally set an early-departure status via `STATUS_EARLY_DEPARTURE_ID`.
5. `QR_SIGNING_SECRET` — generate a strong random value: `python -c "import secrets; print(secrets.token_hex(32))"`. The badge generator must use the same value.
6. `DEVICE_KEYS` — one random key per iPad, formatted `key=Kiosk Name,key2=Other Kiosk`. Generate each with `python -c "import secrets; print(secrets.token_urlsafe(24))"`. To retire a lost iPad, delete its key and restart the service.
7. `ADMIN_KEY` — protects the CSV export endpoint.

### 4.3 Run it

For a first test:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

Then from another machine: `curl http://SERVER:8000/api/health` → should return `{"ok": true}`.

The easiest production path is Docker: from the repo root, `cp
middleware/.env.example middleware/.env`, edit it, then `docker compose up -d`.
The middleware comes up on port 8000 with a health check and a persistent volume
for the audit database; uncomment the Caddy service in `docker-compose.yml` for
automatic HTTPS. Deployment helpers (systemd unit, absentee-sweep + reconcile
cron) are in `deploy/`.

Alternatively, run it as a systemd service and put HTTPS in front (example with Caddy, which auto-provisions certificates):

```ini
# /etc/systemd/system/qr-attendance.service
[Unit]
Description=VC QR Attendance middleware
After=network.target
[Service]
WorkingDirectory=/opt/vc-qr-attendance/middleware
EnvironmentFile=/opt/vc-qr-attendance/middleware/.env
ExecStart=/opt/vc-qr-attendance/middleware/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
[Install]
WantedBy=multi-user.target
```

```
# /etc/caddy/Caddyfile
attendance.myschool.org {
    reverse_proxy 127.0.0.1:8000
}
```

`sudo systemctl enable --now qr-attendance` and you're live at `https://attendance.myschool.org`.

### 4.4 Test a scan with curl (before touching an iPad)

```bash
# Generate a valid signed payload for a real test student:
python3 - << 'EOF'
import hmac, hashlib, datetime
secret = "PASTE_QR_SIGNING_SECRET"
pid = "12345"  # a real person_id from your instance
issued = datetime.date.today().strftime("%Y%m%d")
msg = f"VX1.{pid}.{issued}"
print(f"{msg}." + hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()[:16])
EOF

curl -s https://attendance.myschool.org/api/scan \
  -H "Content-Type: application/json" -H "X-Device-Key: YOUR_DEVICE_KEY" \
  -d '{"payload":"PASTE_PAYLOAD","direction":"arrival","scanned_at":"2026-09-01T08:02:00-07:00","device_name":"Test"}'
```

Expected: `{"ok": true, "student_name": "…", "status": "Present", ...}` — then open that student's record in Axiom and confirm today's Daily Attendance shows Present with an "Arrived …" note. If you get an error, see Troubleshooting (Section 10).

---

## 5. Part 3 — Generate the student QR badges

School admins run this whenever badges are needed (start of year, new enrollments, lost badges).

### 5.1 Get the student list

Option A — straight from Veracross (recommended, always current):

```bash
cd qr-generator
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
export QR_SIGNING_SECRET="same value as the middleware .env"
python generate_qr_codes.py --from-api \
  --school "Bayview Academy" \
  --school-route myschool --client-id XXX --client-secret YYY
```

Option B — from an Axiom query export: build a student query in Axiom with the columns Person ID, First Name, Last Name, Grade, export it as CSV, then:

```bash
python generate_qr_codes.py --csv students.csv --school "Bayview Academy"
```

(Column headers are matched case-insensitively; "Person ID" works as well as `person_id`. See `students.example.csv`.)

### 5.2 What you get

The script writes to `out/`:

1. `out/badges.pdf` — a print-ready sheet, 8 badge cards per US-letter page, each with the school name, student name, grade, ID, issue date, and QR code, with dashed cut lines. Print on card stock, cut, and laminate or slip into badge holders.
2. `out/qr/<Last_First_ID>.png` — individual QR images, useful for emailing to families or importing into an existing ID-card system.
3. `out/manifest.csv` — an audit log of exactly which badges were issued and when.

### 5.3 How the QR codes are secured

Each code contains `VX1.<person_id>.<issue-date>.<signature>` where the signature is an HMAC-SHA256 (truncated) computed with your `QR_SIGNING_SECRET`. Because a student can't compute the signature, they can't fabricate a code for a classmate with a phone QR-maker app. If a badge batch is compromised, rotate `QR_SIGNING_SECRET` on the server and re-print — every old badge instantly stops working. (If you'd rather use plain student-ID barcodes from an existing ID card system, set `ALLOW_UNSIGNED_IDS=true` on the middleware, understanding the trade-off.)

---

## 6. Part 4 — Build and install the iPad app

### 6.1 Create the Xcode project

1. On your Mac, open Xcode → File → New → Project → **iOS App**.
2. Product Name: `AttendanceScanner`. Interface: **SwiftUI**. Language: **Swift**. Uncheck tests.
3. In the project navigator, delete the generated `ContentView.swift` and the default `<AppName>App.swift`.
4. Drag all seven files from this package's `ios-app/AttendanceScanner/` folder into the project (check "Copy items if needed"): `AttendanceScannerApp.swift`, `ContentView.swift`, `ScannerView.swift`, `SettingsView.swift`, `CheckInViewModel.swift`, `APIClient.swift`, `OfflineQueue.swift`, `Models.swift`.
5. Select the project → target → **Info** tab → add a new key: `Privacy - Camera Usage Description` (`NSCameraUsageDescription`) with the value: `The camera is used to scan student attendance QR badges.` The app cannot access the camera without this.
6. Under **General**, set Deployment Target to iOS 16.0 and check only iPad under Supported Destinations. Under Deployment Info, consider locking orientation to Landscape for a mounted kiosk.

### 6.2 Run it on the iPad

1. Connect the iPad by USB, select it as the run destination.
2. Under **Signing & Capabilities**, pick your team (personal or organization) and let Xcode manage signing.
3. Press Run. The first launch on-device requires approving the developer certificate on the iPad (Settings → General → VPN & Device Management).

### 6.3 Configure the app

1. On first launch, tap the gear icon (bottom-right). The default staff PIN is `0000` — change it immediately.
2. Enter the Server URL (`https://attendance.myschool.org`) and this iPad's Device Key from the middleware `.env`.
3. Set the device name (e.g. "Front Entrance") — it appears in Veracross attendance notes.
4. Optionally adjust the auto-switch time: before it, the kiosk defaults to Arrival mode; after it, Departure. Staff can always flip the mode manually on screen.

### 6.4 Long-term deployment options

A free developer account's app installs expire after 7 days, so for production choose one of:

1. **Apple Business Manager + MDM** (best for schools): enroll the iPads, distribute the app as a custom/in-house app, and push settings centrally.
2. **Paid Apple Developer organization account** with Ad Hoc distribution (registered device UDIDs, 1-year profiles) or TestFlight (90-day builds, easy updates).
3. Unlisted App Store distribution if you want Apple-hosted installs without public listing.

---

## 7. Part 5 — Kiosk hardening

1. **Guided Access** (single-app lock): Settings → Accessibility → Guided Access → on, set a passcode. Open AttendanceScanner, triple-click the top button, tap Start. Students now can't leave the app. (With MDM you can use Single App Mode instead, which survives reboots.)
2. Disable auto-lock (Settings → Display & Brightness → Auto-Lock → Never) — the app also requests the screen stay awake, but belt and suspenders.
3. Mount the iPad at chest height near the door with the **front camera** facing the student (the app prefers the front camera so students see the confirmation screen while scanning). Avoid direct backlight/glare on badges.
4. Ensure the mount location has solid Wi-Fi. If it drops anyway, scans queue on-device (a yellow "pending sync" pill appears) and sync automatically, preserving the original scan times.

---

## 8. Part 6 — End-to-end test checklist

Run through this before going live, with 2–3 test students:

1. Print test badges (Section 5) and confirm each scans in under a second at arm's length.
2. Scan an arrival before the late cutoff → screen shows green "Welcome, NAME! Present" → Axiom shows a Present record with the arrival note.
3. Scan the same badge again → blue "already recorded" message, no duplicate record in Axiom.
4. Set the iPad clock past the cutoff (or scan after it) → "Late" status in Axiom with arrival time.
5. Switch to Departure mode and scan → Axiom notes show "Departed hh:mm @ device".
6. Make a fake QR code containing a student ID (any phone QR app) and scan it → red "Scan not accepted" (signature check).
7. Turn off Wi-Fi on the iPad, scan → teal "Scan saved" and pending counter; re-enable Wi-Fi → syncs within ~20 seconds and appears in Axiom with the original scan time.
8. Verify teachers/front office see the updates in their normal Veracross attendance screens in real time.

---

## 8b. Automated validation (run before every deployment)

The package includes a full end-to-end test harness that boots the real
middleware against a faithful mock of the Veracross Data API v3 and drives a
complete simulated school day — multiple check-ins/check-outs, late arrivals,
early departures, offline-delivered scans, rapid duplicates, forged badges,
token expiry, a Veracross outage with reconcile, and concurrent scans. It makes
41 assertions about the exact records that would land in Veracross.

```bash
cd middleware && source .venv/bin/activate
PYTHONPATH=.:tests python tests/e2e_validate.py     # exit 0 = all pass
```

It prints a per-scenario pass/fail report and a final dump of the day's records,
e.g.:

```
  Alex   [Present ] IN 7:58 AM · OUT 11:30 AM · IN 12:45 PM · OUT 3:05 PM
  Maria  [Late    ] IN 8:40 AM · OUT 3:02 PM
  Ethan  [EarlyDep] IN 8:05 AM · OUT 1:00 PM
```

Run this after any change to `main.py` or `veracross.py`. See `middleware/tests/README.md`.

### How the "multiple check-in / check-out" logic works

A student's daily record is treated as a pure function of that day's ordered
scan events, recomputed and rewritten on every scan (never mutated
incrementally). This makes the system idempotent and self-healing:

1. First arrival sets Present (on time) or Late (after `LATE_CUTOFF`); that
   arrival status is preserved for the rest of the day.
2. Every subsequent IN/OUT is appended to the record's notes as a timestamped
   trail (`IN 7:58 AM · OUT 11:30 AM · IN 12:45 PM …`).
3. A re-scan of the same direction within `DUP_WINDOW_SEC` (default 90s) is
   suppressed as an accidental double-scan.
4. If `STATUS_EARLY_DEPARTURE_ID` is enabled, a departure before `DISMISSAL_TIME`
   momentarily sets the Early-Departure status; if the student later scans back
   in, the status **self-heals** to their arrival status. (Left at the default
   `0`/disabled, departures are captured in the notes trail only and never flip
   the status — recommended if students also scan for lunch/restroom trips.)

---

## 8c. Real-time vs. manual sync — confirming there is no 24-hour delay

A common worry with Veracross is the overnight/batch behavior of the **CSV Data
Importer**. This system does **not** use that path for live attendance. Here is
exactly how updates propagate:

1. **Normal scan → real-time.** On each scan the middleware calls the Veracross
   Data API v3 to create/update the Daily Attendance record and *waits for
   Veracross to confirm* before the kiosk shows its confirmation. Veracross's
   API commits synchronously — a create returns the new record's id in the
   response — so the record is live the instant the scan completes and is
   immediately visible to teachers, the front office, and any other Veracross
   reader. Each `/api/scan` response includes a `veracross_sync_ms` field and
   the server logs a `REALTIME sync … in N ms` line, so you have per-scan proof
   of the actual write latency against your live tenant (typically well under a
   second).
2. **Connection blip → automatic sync within seconds.** If the iPad briefly
   loses Wi-Fi, the scan is queued on-device and auto-retried about every 20
   seconds, preserving the original scan time. If the *server* momentarily can't
   reach Veracross, the scan is stored server-side (response `deferred: true`)
   and healed automatically on the next scan.
3. **Manual sync on demand.** An admin can force any deferred scans through
   immediately with a single call — no waiting for a nightly job:
   `POST https://attendance.myschool.org/admin/reconcile?key=ADMIN_KEY`.
   You can also run this on a cron every few minutes as a safety net.
4. **CSV Data Importer → only an explicit fallback.** The batch importer (§9) is
   available for disaster recovery but is never part of the live path.

**Caveat on Veracross-side rollups.** The raw daily-attendance *record* is
real-time as above. Some *derived/aggregate* values in Veracross (for example
cumulative absence tallies or certain summary reports) may recalculate on
Veracross's own internal schedule; that is a Veracross platform behavior
independent of this integration and does not delay the underlying record.

You can reproduce all of the above yourself:

```bash
cd middleware && PYTHONPATH=.:tests python tests/realtime_validate.py
```

It proves the write is synchronous (a deliberately slowed Veracross call shows
up in the kiosk round-trip), that the record is readable by an independent API
client the instant the scan returns (read-after-write), and that a manual
reconcile heals a deferred scan on demand.

---

## 8d. V1.1 operations — dashboard, absentees, notifications, manual entry

These features are optional and off by default; enable the ones you want in `.env`.

### Live attendance dashboard

Open `https://attendance.myschool.org/admin/dashboard?key=ADMIN_KEY` in the front
office. It shows everyone currently in the building, who's late, who's departed,
and (if a roster is configured) who's absent — searchable and filterable by
grade and status, auto-refreshing every 20 seconds. The data is also available
as JSON at `/admin/today.json?key=ADMIN_KEY` if you want to embed it elsewhere.

> The dashboard is protected only by `ADMIN_KEY` over HTTPS. Keep it on your
> internal network, or put it behind your own SSO/reverse-proxy auth for
> production. A standalone preview with sample data is in `demo/dashboard-demo.html`.

### Absentee detection and sweep

To know who is *absent* (expected but never scanned), the middleware needs an
expected roster. Point `ROSTER_CSV` at a CSV with `person_id, first_name,
last_name, grade` — the generator's `out/manifest.csv` works directly. Then:

- `GET /admin/absentees?key=…&date=YYYY-MM-DD` lists students with no arrival.
- `POST /admin/absentee-sweep?key=…` marks each of them Absent in Veracross
  (only if you set `STATUS_ABSENT_ID` to your Absent status) and fires an
  `absent` webhook per student. It's idempotent — safe to run on a cron, e.g.
  every school day at `ABSENT_CUTOFF`:
  ```
  15 10 * * 1-5  curl -s -X POST "https://attendance.myschool.org/admin/absentee-sweep?key=ADMIN_KEY"
  ```

### Parent-notification webhooks

Set `WEBHOOK_URL` to your own notifier (an endpoint you host that sends email or
SMS). On each event in `WEBHOOK_EVENTS` (default `late,early_departure,absent`)
the middleware POSTs JSON like:
```json
{ "event":"late", "person_id":"10231", "student_name":"Alex Johnson",
  "status":"Late", "direction":"arrival", "time":"2026-09-14T08:40:00-07:00",
  "date":"2026-09-14", "device":"Front Entrance", "source":"qr" }
```
It's best-effort and asynchronous, so a slow or down notifier never delays a
scan. The middleware does not send email/SMS itself by design — you connect it to
whatever your school already uses.

### Lost or damaged badge — manual check-in

On the kiosk, a staff member opens Settings (gear + PIN) → **Manual check-in /
out**, enters the student's ID and their own name, and records an arrival or
departure. This calls `/api/manual-scan`, which accepts a plain student ID from a
trusted device **without** enabling unsigned QR codes globally, and tags the
entry as manual (with the staff name) in the audit log. Reissue a fresh badge
with `python generate_qr_codes.py --student <id> …`.

### Hardened badges (what changed and why)

The badge generator now uses a 4-module quiet zone (QR-spec minimum, for
reliable scanning), error-correction level H (durable on laminated cards), and a
built-in decode self-test — every badge is read back with two independent
decoders before it ships, so an unscannable badge can't go out. No QR, at any
error-correction level, survives a solid blob over a corner pattern, so laminate
badges and reissue visibly damaged ones.

---

## 9. Fallback — batch upload via the Veracross Data Importer

If the API path is ever unavailable (outage, expired credentials, scopes changed), no scans are lost: every scan is also written to the middleware's local database. To recover a day into Veracross manually:

1. Download the log: `https://attendance.myschool.org/admin/export.csv?key=ADMIN_KEY&date=2026-09-01`.
2. In the Veracross Importer site, open the **Daily Attendance import type** and download its CSV template (the template on the Importer site defines the exact required columns and their order — the file must contain all columns in that order even if some are empty).
3. Reshape the exported scan log into that template in Excel/Sheets (person ID, date, and the attendance status your school uses per row).
4. Upload via the Data Importer. Per Veracross documentation, this import both inserts new daily attendance records and can overwrite existing ones for the same person/day, and only works for the current school year.

---

## 10. Troubleshooting

| Symptom | Likely cause & fix |
|---|---|
| Token request fails (401) in middleware logs | Wrong school route, client ID/secret, or a requested scope isn't enabled on the OAuth Application in Axiom. Scope names must match the endpoint docs exactly. |
| `Veracross API ... failed (401)` on data calls | Token was created for a different school route, or expired mid-request (the client auto-retries once — persistent 401s mean credential/scope issues). |
| `failed (404)` on attendance calls | Endpoint path differs on your instance — check api-docs and set `VC_ATTENDANCE_ENDPOINT`. |
| `failed (422)` on create | Field names differ — adjust `VC_FIELD_*` in `.env` to match the documented schema; also confirm the status ID exists. |
| iPad shows "Device key rejected" | Key not present in `DEVICE_KEYS` or service not restarted after editing `.env`. |
| iPad shows "Scan not accepted — badge signature invalid" | Generator and middleware `QR_SIGNING_SECRET` values differ, or badges are from a batch printed before a secret rotation. Re-print. |
| Camera is black | `NSCameraUsageDescription` missing from Info, or camera permission denied (Settings → Privacy → Camera). |
| Scans stuck in "pending sync" | iPad can't reach the server URL — check Wi-Fi, HTTPS certificate validity, and that the URL has no typo (Settings screen). |
| Everything works but nothing appears in Axiom | You may be writing to a sandbox route, or the attendance date falls outside the current school year calendar. |

---

## 11. Security & privacy notes

1. Veracross credentials live only in the server's `.env`, never on iPads — this is required by Veracross's token security guidance. Restrict file permissions (`chmod 600 .env`).
2. Rotate the OAuth client secret and `QR_SIGNING_SECRET` annually (e.g. each summer with the badge re-print).
3. The QR badge itself contains only the Veracross person ID, an issue date, and a signature — no name, grade, or other personal data is encoded.
4. The middleware's SQLite log contains student names and movement times; treat it as a student record under your school's data-retention and FERPA-equivalent policies, and keep the server access-controlled.
5. Serve the middleware over HTTPS only.
