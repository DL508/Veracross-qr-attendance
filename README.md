<p align="center">
  <a href="#vc-qr-attendance">
    <img src="docs/images/banner.png" alt="VC QR Attendance" width="100%">
  </a>
</p>

<h1 align="center">VC QR Attendance</h1>

<p align="center">
  An open-source QR check-in / check-out kiosk for schools on
  <a href="https://www.veracross.com">Veracross</a> — students scan a badge on an
  iPad as they arrive or leave, and their Daily Attendance record updates in
  <b>real time</b> via the Veracross Data API v3.
</p>

<p align="center"><sub>
  <b>About the name:</b> this project is called <b>VC QR Attendance</b>. "VC" is a
  neutral shorthand for the Veracross integration — the project is independent and
  <b>not affiliated with, endorsed by, or sponsored by Veracross</b>. "Veracross"
  is a trademark of its owner, used here only to describe what the tool works with.
</sub></p>

<p align="center">
  <a href="https://dl508.github.io/Veracross-qr-attendance/"><b>▶ Live Demo</b></a> ·
  <a href="#quick-start"><b>Quick Start</b></a> ·
  <a href="docs/SETUP_GUIDE.md"><b>Setup Guide</b></a> ·
  <a href="#why-i-built-this"><b>Why</b></a>
</p>

<p align="center">
  <a href="https://github.com/DL508/vc-qr-attendance/actions/workflows/ci.yml"><img src="https://github.com/DL508/vc-qr-attendance/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/version-1.1.1-blue?style=flat-square" alt="Version 1.1.1">
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="MIT License">
  <img src="https://img.shields.io/badge/validation-80%20checks%20passing-brightgreen?style=flat-square" alt="Validation">
  <img src="https://img.shields.io/badge/iOS-SwiftUI-blue?style=flat-square" alt="SwiftUI">
  <img src="https://img.shields.io/badge/middleware-FastAPI-009688?style=flat-square" alt="FastAPI">
  <img src="https://img.shields.io/badge/Veracross-Data%20API%20v3-1d4ed8?style=flat-square" alt="Veracross API v3">
</p>

---

Mark a student present the moment they walk in. A wall-mounted iPad reads the
student's QR badge, and a small self-hosted service writes the Daily Attendance
record straight into Veracross — Present or Late by your bell time, with a full
IN/OUT trail for students who leave and come back. No clipboards, no end-of-day
data entry, no waiting for an overnight batch.

<p align="center">
  <img src="docs/images/kiosk-states.png" alt="Kiosk feedback states" width="92%">
</p>

## Features

**Kiosk (iPad)**
- Continuous QR scanning with large, color-coded confirmation (green = arrived, orange = departed, blue = already recorded, teal = saved offline)
- Arrival / Departure modes that auto-switch at a configurable time, or flip manually
- Works offline: scans queue on-device and sync automatically, keeping the original scan time
- PIN-protected settings; runs locked down in iPadOS Guided Access

**Attendance logic (middleware)**
- Real-time writes to the Veracross Daily Attendance endpoint, committed before the kiosk confirms
- Present vs. Late by your `LATE_CUTOFF`; optional early-departure status
- **Multiple check-in / check-out per day** recorded as a timestamped `IN · OUT · IN · OUT` trail, with status that self-heals when a student returns
- Duplicate-scan suppression, per-student locking (no double records), and a local audit log with CSV export
- Self-healing: if Veracross is briefly unreachable, the scan is stored and reconciled on demand — never lost

**Badges (admin tool)**
- Generates one **signed** QR badge per student from the Veracross API or an Axiom CSV export
- Outputs individual PNGs **and** a print-ready PDF of badge cards
- HMAC-signed payloads: a student can't forge a classmate's badge; rotating the secret invalidates a whole batch

## New in v1.1 — the front-office features

**Live attendance dashboard** — a real-time "who's in the building" view with an
absentee list, searchable and filterable by grade/status, auto-refreshing every
20 seconds. Served at `/admin/dashboard` from the same middleware.

<p align="center">
  <img src="docs/images/dashboard.png" alt="Live attendance dashboard" width="94%">
</p>

- **Absentee detection + sweep** — list students with no arrival by your cutoff, and optionally mark them Absent in Veracross in one idempotent call (`/admin/absentee-sweep`).
- **Parent-notification webhooks** — fire a POST to your notifier on late / early-departure / absent events, so you can wire email or SMS to families.
- **Lost / damaged badge?** — PIN-gated manual check-in by student ID (`/api/manual-scan`), without weakening QR badge security.
- **Hardened badges** — quiet zone fixed to the spec-required 4 modules, error-correction raised to level H for laminated cards, and a decode self-test so an unscannable badge can never ship.
- **Generator flags** — `--student` (reprint one), `--grade` (per-class batches), `--only-new` (new enrollments), `--digital` (phone-sized badge students can keep).

Try the standalone [dashboard demo](demo/dashboard-demo.html) (sample data, no server needed).

## How it works

<p align="center">
  <img src="docs/images/architecture.png" alt="Architecture" width="94%">
</p>

The iPad never holds Veracross credentials — that's required by Veracross's own
token-security guidance. All Veracross API calls happen in the self-hosted
middleware; the iPad authenticates to it with a revocable per-device key. Each
scan is a synchronous round-trip, so the record is live the instant the student
sees the confirmation.

<p align="center">
  <img src="docs/images/sequence.png" alt="Scan sequence" width="90%">
</p>

## Try the demo

> **Live:** https://DL508.github.io/vc-qr-attendance/ (hosted on GitHub Pages — see [`PUBLISHING_GUIDE.md`](PUBLISHING_GUIDE.md)).

No iPad required — open the clickable browser kiosk and feel the real flow
(scanning, modes, late detection, duplicates, offline queue):

```bash
# from the repo root
open demo/kiosk-simulator.html        # macOS   (or just double-click the file)
```

> The demo runs entirely in your browser with an in-page stand-in for Veracross —
> no network, no data leaves the page. The badge below is a real artifact from
> the generator.

<p align="center">
  <img src="docs/images/badge-sheet.png" alt="Generated badge sheet" width="60%">
</p>

## Quick Start

The system has three parts. Full step-by-step instructions (Veracross OAuth app,
scopes, status IDs, HTTPS, Xcode build, kiosk hardening) are in the
[**Setup Guide**](docs/SETUP_GUIDE.md). The short version:

```bash
# 1. Clone
git clone --depth=1 https://github.com/DL508/vc-qr-attendance.git
cd vc-qr-attendance

# 2a. Run the middleware with Docker (easiest — no Python needed)
cp middleware/.env.example middleware/.env     # fill in creds, status IDs, device keys
docker compose up -d                            # live on http://SERVER:8000

# 2b. …or run it directly with Python
cd middleware
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 0.0.0.0 --port 8000

# 3. Validate everything end-to-end (no live Veracross needed)
PYTHONPATH=.:tests python tests/e2e_validate.py        # 41 checks
PYTHONPATH=.:tests python tests/realtime_validate.py   # 14 checks

# 4. Generate student badges (PNGs + printable PDF)
cd ../qr-generator && pip install -r requirements.txt
export QR_SIGNING_SECRET="same value as middleware .env"
python generate_qr_codes.py --csv students.example.csv --school "My School"

# 5. Build the iPad app  →  open ios-app in Xcode 15+, add the 8 Swift files,
#    set the NSCameraUsageDescription Info key, point it at your middleware URL.
```

## Project structure

```
vc-qr-attendance/
├── ios-app/AttendanceScanner/   SwiftUI iPad kiosk (8 files)
├── middleware/                  FastAPI server + Veracross API client
│   └── tests/                   mock Veracross + 3 validation suites
├── qr-generator/                signed-badge + PDF generator
├── demo/                        clickable kiosk + dashboard demos
└── docs/                        setup guide, about, images
```

## Tech Stack

| Part | Technology |
| --- | --- |
| iPad kiosk | Swift, SwiftUI, AVFoundation |
| Middleware | Python 3.11+, FastAPI, httpx |
| Veracross | Data API v3 (OAuth2 client credentials) |
| Badge generator | Python, `qrcode`, `reportlab` |
| Storage / audit | SQLite |
| Tests / CI | Mock Veracross API + GitHub Actions |

## Validation

This project ships with a mock of the Veracross Data API v3 and three suites that
drive a full simulated school day. **80 checks pass** (41 end-to-end + 14
real-time + 25 v1.1 features), covering multiple check-in/out, late/early
handling, offline delivery, duplicate suppression, OAuth token renewal, outage +
reconcile, concurrency, manual check-in, the live dashboard, absentee sweep, and
webhook notifications — plus a QR scannability test (dual-reader decode, downscale, rotation, tamper rejection). They run in CI
on every push. See [`middleware/tests/`](middleware/tests/).

```bash
cd middleware && PYTHONPATH=.:tests python tests/e2e_validate.py
```

## Why I built this

Taking attendance at the door is still a clipboard-and-retype job at a lot of
schools: a staff member marks a sheet, then someone keys it into the SIS later,
and corrections trickle in all morning. Veracross has a perfectly good real-time
API, but there was no simple, self-hostable way to put an **iPad at the entrance**
and let students check themselves in and out against it.

I built this to close that gap, and I'm releasing it open-source (MIT) so any
school on Veracross can run it without a per-seat vendor contract. The design
goals were the ones that actually matter at a school door: it has to be
**real-time** (a late arrival shows as late *now*, not tonight), it has to be
**safe with student data and credentials** (nothing sensitive on the iPad,
signed badges, an on-prem server you control), and it has to be **honest about
failure** (a dropped Wi-Fi connection can't lose a child's attendance). Those
guarantees are backed by the validation suite, not just claims in a README.

## Found a problem? (for school staff)

**No tech skills needed.** Teachers, front-office, and admin staff: if something
isn't working at the kiosk, you can tell us in two minutes.

1. Go to the **Issues** tab at the top of this page → **New issue** → choose
   **"Report a problem (school staff)"**.
2. Fill in the short form — what you were doing, what you expected, and what
   actually happened (e.g. *"A student scanned to check in and the screen stayed
   blank"*). Rough date/time and which kiosk help a lot.
3. Click **Submit new issue**. That's it — someone will follow up there.

⚠️ **Please don't include any student information** (names, IDs, photos) or any
passwords/keys in your report — a general description is all we need. Prefer
email? Tell your IT contact and they can open the issue for you.

## Contributing

Developers: issues and PRs are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Please never commit real credentials or student data; use the synthetic roster in
`qr-generator/students.example.csv`.

## Security

Credentials live only in the server's `.env`, badges are HMAC-signed, and the
local log is a student record — see [SECURITY.md](SECURITY.md) for the full
threat model and reporting process.

## License

[MIT](LICENSE) © David Lee — do what you like with it; attribution appreciated.

> **Trademark notice.** VC QR Attendance is an independent, open-source project. It
> is **not affiliated with, endorsed by, or sponsored by Veracross**. "Veracross" is
> a trademark of its respective owner and is referenced here only to describe
> compatibility (nominative use). "VC" is used as a neutral shorthand for the
> Veracross integration. This is not legal advice; if you have trademark concerns
> for your own distribution, consult counsel.
