# Security Policy

This project handles student data and school credentials, so please treat
security reports seriously.

## Reporting a vulnerability

Please **do not** open a public issue for a security vulnerability. Instead,
use GitHub's **"Report a vulnerability"** (Security → Advisories) on this
repository, or email the maintainer listed in the repo profile. You'll get an
acknowledgement within a few days.

## Design guarantees worth knowing

- **No Veracross credentials in the app.** The iPad kiosk never holds the
  Veracross `client_id`/`client_secret` or an access token — all Veracross API
  calls happen in the server-side middleware, per Veracross's own token-security
  guidance. The iPad authenticates to the middleware with a revocable per-device
  key.
- **Signed badges.** QR payloads are HMAC-signed; a student cannot forge a
  classmate's badge with an off-the-shelf QR generator. Rotating the signing
  secret invalidates an entire badge batch.
- **Secrets stay in `.env`.** `chmod 600 .env`, keep it out of version control
  (it's gitignored), and serve the middleware over HTTPS only.

## Handling student data

The middleware's local SQLite log contains student names and movement times.
Treat it as a student record under your jurisdiction's privacy rules
(FERPA-equivalent), keep the host access-controlled, and set a retention policy.
