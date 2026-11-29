# Deployment helpers

- **Docker (recommended):** from the repo root, `cp middleware/.env.example
  middleware/.env`, edit it, then `docker compose up -d`. See `../docker-compose.yml`.
- **Bare metal:** use `vc-attendance.service` (systemd) with a virtualenv in
  `middleware/.venv`.
- **Scheduled jobs:** `absentee-sweep.cron` runs the daily absentee sweep and a
  periodic reconcile. Put the middleware behind HTTPS before exposing it.
