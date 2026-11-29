# Demos

Self-contained, browser-only demos — no server, no data leaves the page. They use
an in-browser stand-in for Veracross, so nothing real is contacted.

| File | What it shows |
| --- | --- |
| [`../index.html`](../index.html) | Public landing page (the GitHub Pages home) linking to both demos. |
| [`kiosk-simulator.html`](kiosk-simulator.html) | The iPad kiosk: scanning, Arrival/Departure modes, late detection, duplicates, offline queue. |
| [`dashboard-demo.html`](dashboard-demo.html) | The live attendance dashboard: who's in the building, late, and absent — searchable and filterable. |

## Run locally

Double-click any file, or from the repo root:

```bash
open index.html                      # macOS  (or just open it in a browser)
```

## Publish for the public

These are served automatically by GitHub Pages once enabled — see
[`../PUBLISHING_GUIDE.md`](../PUBLISHING_GUIDE.md) (Step 7). Public URLs:

- Landing: `https://DL508.github.io/vc-qr-attendance/`
- Kiosk:   `https://DL508.github.io/vc-qr-attendance/demo/kiosk-simulator.html`
- Dashboard: `https://DL508.github.io/vc-qr-attendance/demo/dashboard-demo.html`
