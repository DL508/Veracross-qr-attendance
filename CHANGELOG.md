# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/).

## [1.1.1] — 2026-11-25

### Added
- **One-command self-hosting**: `middleware/Dockerfile` (non-root, health check,
  persistent DB volume) and a root `docker-compose.yml` with an optional Caddy
  service for automatic HTTPS.
- `deploy/` helpers: a systemd unit for bare-metal installs and cron examples for
  the daily absentee sweep and periodic reconcile.
- Public demo landing page (`index.html`) and GitHub Pages hosting for the
  browser demos.

### Changed
- **Renamed the project to "VC QR Attendance"** (repo `vc-qr-attendance`) to avoid
  using the Veracross trademark as the project's own name. "VC" is a neutral
  shorthand for the Veracross integration; descriptive references to the Veracross
  product and its Data API remain (nominative use), and a trademark/non-affiliation
  notice was added.
- README Quick Start and the setup guide now document the Docker path.

## [1.1.0] — 2026-11-25

### Added
- **Live attendance dashboard** (`/admin/dashboard`): real-time "who's in the
  building" + absentees, searchable, grade/status filters, auto-refresh.
  Backing JSON at `/admin/today.json`.
- **Absentee detection** (`/admin/absentees`) and **sweep**
  (`/admin/absentee-sweep`): mark roster students with no arrival as Absent in
  Veracross (idempotent), gated by a new `STATUS_ABSENT_ID` + `ABSENT_CUTOFF`.
- **Parent-notification webhooks** (`WEBHOOK_URL` / `WEBHOOK_EVENTS`): best-effort
  async POST on late, early-departure, and absent events for your notifier.
- **Lost/damaged-badge manual check-in**: `/api/manual-scan` (server) +
  PIN-gated **Manual Entry** screen (iOS) — check a student in/out by ID without
  enabling unsigned QR codes globally.
- **`/admin/status`** health (version, token status, unsynced count, roster size).
- QR generator flags: `--student` (reprint one), `--grade` (per-class),
  `--only-new` (incremental for new enrollments), `--digital` (phone-sized badge).

### Changed (QR hardening — from the deep-vet)
- Quiet zone increased to the spec-required **4 modules** (was 2) for reliable
  real-world scanning.
- Error-correction raised to **level H (30%)** for durable laminated badges.
- Added a **decode self-test**: every badge is read back (OpenCV + pyzbar, with
  upscale/retry to avoid false positives) before shipping — an unscannable badge
  can never go out.

### Validated
- 80 automated checks across three suites (end-to-end 41, real-time 14,
  v1.1 features 25) plus a 19-point QR deep-vet (dual-reader decode, downscale,
  rotation, tamper rejection).

## [1.0.0] — 2026-11-25

First public open-source release (MIT).

### Added
- iPad SwiftUI kiosk app (`ios-app/`): continuous QR scanning, Arrival/Departure
  modes with auto-switch, offline queue with automatic retry, PIN-protected
  settings, and color-coded on-screen feedback.
- FastAPI middleware (`middleware/`): signed-badge verification, Present/Late
  and early-departure logic computed as a pure function of the day's events,
  real-time Veracross Data API v3 writes, deferred-write + `/admin/reconcile`
  self-healing, per-student locking, and CSV audit export.
- QR badge generator (`qr-generator/`): signed badges from the Veracross API or
  an Axiom CSV export, as individual PNGs and a print-ready PDF.
- Validation: a mock Veracross API plus two suites — 41 end-to-end checks and
  14 real-time checks — run in CI.
- Documentation, a clickable browser kiosk demo, and rendered mockups.

### Validated
- Multiple check-in/out per student, late/early handling, offline delivery
  preserving original scan time, duplicate suppression, OAuth token renewal,
  outage + reconcile, and concurrency (no duplicate records).
