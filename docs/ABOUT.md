# About this repository

This file holds the text for GitHub's **About** panel (the sidebar on the repo
home page) plus a longer "why this exists" note. Paste the pieces below into
**⚙️ Edit repository details** on GitHub.

---

## GitHub "About" description (the one-liner)

> Open-source QR check-in/out kiosk for Veracross schools — students scan an iPad badge on arrival/departure and their Daily Attendance updates in Veracross in real time.

## Website field

Use your GitHub Pages demo URL (set up in `PUBLISHING_GUIDE.md`):

```
https://DL508.github.io/vc-qr-attendance/
```

## Topics (tags)

```
veracross  attendance  qr-code  sis  school  ios  swiftui  fastapi
kiosk  education  edtech  real-time  self-hosted  open-source  dashboard  notifications
```

---

## Why this repo exists

At many schools, door attendance is still manual: a staff member marks a sheet
and the data is retyped into the SIS later, so the record lags reality by hours
and corrections dribble in all morning. Veracross exposes a real-time Data API,
but there wasn't a simple, self-hostable way to stand an **iPad at the entrance**
and let students check themselves in and out against it.

This repository is that missing piece, released under the MIT license so any
Veracross school can run it without a per-seat vendor contract. It is built
around three non-negotiables for a school environment:

1. **Real-time.** Each scan writes synchronously to Veracross before the kiosk
   confirms, so a late arrival is *Late now* — not after an overnight batch.
2. **Safe with student data.** No Veracross credentials ever touch the iPad
   (per Veracross's own guidance); badges are cryptographically signed so they
   can't be forged; the server is yours to host and lock down.
3. **Honest about failure.** A Wi-Fi blip can't lose a child's attendance —
   scans queue and reconcile automatically, and every event is logged locally.

Those properties aren't just asserted; they're exercised by a validation suite
(a mock Veracross API plus a full simulated school day) that runs in CI.

## What's intentionally out of scope

- It writes **Daily Attendance**, not class/period attendance (that's a natural
  extension via the same API client).
- It is not affiliated with or endorsed by Veracross.
- Derived Veracross rollups (e.g. cumulative absence tallies) refresh on
  Veracross's own schedule; the underlying attendance record is immediate.
