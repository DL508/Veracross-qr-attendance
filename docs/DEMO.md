# Demo

## Clickable browser kiosk (no iPad needed)

Open [`demo/kiosk-simulator.html`](../demo/kiosk-simulator.html) in any browser
(double-click the file, or `open demo/kiosk-simulator.html` on macOS). It mimics
the real iPad kiosk with an in-page stand-in for Veracross — nothing leaves your
browser.

Things to try:

1. **Normal arrival** — tap **Alex** in Arrival mode → green *"Welcome, Alex! Present"*.
2. **Check-out** — switch to **Departure**, tap Alex → orange *"Goodbye, Alex! Departed"*.
3. **Multiple in/out** — Departure → Alex, then Arrival → Alex again → *"Welcome back"* (re-entry), status self-heals to Present.
4. **Late** — the demo clock starts at 08:02; let it run past 08:15 (or just read the logic) → scanning a first arrival yields **Late**.
5. **Duplicate** — tap the same student twice quickly → blue *"already recorded"*, no double entry.
6. **Offline** — flip **Network** to *Offline*, scan a few students (teal *"saved"*, pending counter climbs), then flip back to *Online* → the queue drains and syncs.

## Rendered mockups

| | |
| --- | --- |
| ![Kiosk states](images/kiosk-states.png) | ![Architecture](images/architecture.png) |
| ![Sequence](images/sequence.png) | ![Badge sheet](images/badge-sheet.png) |

## Live validation transcript

Run the suites to see a real end-to-end day printed out:

```bash
cd middleware && PYTHONPATH=.:tests python tests/e2e_validate.py
```

Produces, among 41 checks, the final day's Veracross records:

```
Alex   [Present ] IN 7:58 AM · OUT 11:30 AM · IN 12:45 PM · OUT 3:05 PM
Maria  [Late    ] IN 8:40 AM · OUT 3:02 PM
Ethan  [EarlyDep] IN 8:05 AM · OUT 1:00 PM
```

## Live attendance dashboard (v1.1)

Open [`demo/dashboard-demo.html`](../demo/dashboard-demo.html) for a standalone
preview with sample data (no server). The real dashboard runs at
`/admin/dashboard?key=ADMIN_KEY` and auto-refreshes from your middleware.

![Dashboard](images/dashboard.png)

## Digital badges (v1.1)

`python generate_qr_codes.py --csv students.csv --digital` emits a phone-sized
badge card per student (in `out/digital/`) they can keep in their camera roll:

![Digital badge](images/digital-badge.png)
