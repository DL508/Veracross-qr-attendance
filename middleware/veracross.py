"""
veracross.py — Minimal Veracross Data API v3 client.

Implements the documented Veracross patterns:
  * OAuth 2.0 Client Credentials tokens from
      https://accounts.veracross.com/{school_route}/oauth/token
    (form-encoded; tokens last ~1 hour and cannot be refreshed, so we simply
    request a new one shortly before expiry).
  * Data API calls to
      https://api.veracross.com/{school_route}/v3/{endpoint}
    with `Authorization: Bearer <token>`.
  * Create/update bodies wrapped in a root {"data": {...}} object; updates
    are PATCH (partial) per the API docs.

IMPORTANT: This module runs on the server only. Never ship the client_id /
client_secret inside the iPad app — Veracross explicitly forbids embedding
OAuth credentials or access tokens in mobile or front-end code.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Optional

import httpx

log = logging.getLogger("veracross")

ACCOUNTS_BASE = "https://accounts.veracross.com"
API_BASE = "https://api.veracross.com"


class VeracrossError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class VeracrossClient:
    """Thread-safe client with automatic token acquisition/renewal."""

    def __init__(self, school_route: str, client_id: str, client_secret: str, scopes: str):
        self.school_route = school_route.strip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.scopes = scopes  # space-separated, e.g. "students:read daily_attendance:create ..."
        self._token: Optional[str] = None
        self._token_expiry: float = 0.0
        self._lock = threading.Lock()
        self._http = httpx.Client(timeout=15.0)

    # ------------------------------------------------------------------ auth

    def _get_token(self) -> str:
        with self._lock:
            # Renew 5 minutes before the (~1 hour) expiry.
            if self._token and time.time() < self._token_expiry - 300:
                return self._token

            url = f"{ACCOUNTS_BASE}/{self.school_route}/oauth/token"
            resp = self._http.post(
                url,
                data={  # must be form-encoded per Veracross docs
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": self.scopes,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if resp.status_code != 200:
                raise VeracrossError(
                    f"Token request failed ({resp.status_code}). "
                    "Check school route, client_id/secret, and that every requested "
                    "scope is enabled on the OAuth Application in Axiom.",
                    resp.status_code,
                    resp.text,
                )
            payload = resp.json()
            self._token = payload["access_token"]
            self._token_expiry = time.time() + int(payload.get("expires_in", 3600))
            log.info("Obtained new Veracross access token (scopes: %s)", self.scopes)
            return self._token

    # ------------------------------------------------------------------ http

    def _request(self, method: str, endpoint: str, *, params: dict | None = None,
                 json_body: dict | None = None) -> Any:
        url = f"{API_BASE}/{self.school_route}/v3/{endpoint.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self._get_token()}"}

        resp = self._http.request(method, url, params=params, json=json_body, headers=headers)

        if resp.status_code == 401:
            # Token may have just expired mid-flight — force renewal and retry once.
            with self._lock:
                self._token = None
            headers = {"Authorization": f"Bearer {self._get_token()}"}
            resp = self._http.request(method, url, params=params, json=json_body, headers=headers)

        if resp.status_code == 429:
            # Basic rate-limit courtesy: wait and retry once.
            wait = int(resp.headers.get("Retry-After", "5"))
            log.warning("Rate limited by Veracross; sleeping %ss", wait)
            time.sleep(min(wait, 30))
            resp = self._http.request(method, url, params=params, json=json_body, headers=headers)

        if resp.status_code >= 400:
            raise VeracrossError(
                f"Veracross API {method} {endpoint} failed ({resp.status_code})",
                resp.status_code,
                resp.text,
            )

        # Update/delete operations may return an empty body per the docs.
        if not resp.content:
            return None
        return resp.json()

    # ---------------------------------------------------------------- helpers

    def list(self, endpoint: str, params: dict | None = None) -> list[dict]:
        result = self._request("GET", endpoint, params=params)
        data = (result or {}).get("data", [])
        return data if isinstance(data, list) else [data]

    def read(self, endpoint: str, record_id: int | str) -> dict:
        result = self._request("GET", f"{endpoint}/{record_id}")
        return (result or {}).get("data", {})

    def create(self, endpoint: str, fields: dict) -> dict:
        result = self._request("POST", endpoint, json_body={"data": fields})
        return (result or {}).get("data", {})

    def update(self, endpoint: str, record_id: int | str, fields: dict) -> None:
        self._request("PATCH", f"{endpoint}/{record_id}", json_body={"data": fields})
