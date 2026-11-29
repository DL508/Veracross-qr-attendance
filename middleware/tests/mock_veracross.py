"""
mock_veracross.py — A faithful in-process mock of the Veracross Data API v3,
used to validate the middleware end-to-end without touching a live school.

It mimics the documented behavior:
  * POST /{route}/oauth/token   → client-credentials token with an expiry.
  * GET  /{route}/v3/students/{id}
  * GET  /{route}/v3/daily_attendance?person_id=&attendance_date=  → {"data":[...]}
  * POST /{route}/v3/daily_attendance   → create, returns {"data":{"id":N}}
  * PATCH/{route}/v3/daily_attendance/{id} → partial (PATCH) update, empty body
  * Bearer-token enforcement; expired/invalid tokens → 401 (so the client's
    token-renewal + retry path is exercised).
  * Fault injection via a shared `state` dict for testing the deferred/heal path.

Because it runs in the same process as the test, the test can inspect `store`
directly and arm faults by mutating `state`.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs


class MockState:
    def __init__(self):
        self.token_ttl = 3600           # seconds; tests may lower this
        self.tokens: dict[str, float] = {}   # token -> expiry epoch
        self.fail_creates = 0           # >0: next N creates return HTTP 500
        self.fail_updates = 0
        self.token_requests = 0         # count how many tokens were minted
        self.invalidate_all = False     # force existing tokens to be treated 401 once
        self.lock = threading.Lock()


class MockStore:
    """Holds attendance records keyed by (person_id, date) plus a student roster."""
    def __init__(self):
        self.records: dict[tuple[str, str], dict] = {}
        self.next_id = 1000
        self.students: dict[str, dict] = {}
        self.lock = threading.Lock()

    def seed_student(self, pid: str, first: str, last: str, grade: str = ""):
        self.students[str(pid)] = {
            "id": int(pid), "person_id": int(pid),
            "first_name": first, "last_name": last, "current_grade": grade,
        }


def make_handler(state: MockState, store: MockStore):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # silence default logging
            pass

        # ---- helpers ----
        def _send(self, code: int, body: dict | None = None):
            payload = json.dumps(body).encode() if body is not None else b""
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if payload:
                self.wfile.write(payload)

        def _body(self) -> bytes:
            length = int(self.headers.get("Content-Length", 0))
            return self.rfile.read(length) if length else b""

        def _auth_ok(self) -> bool:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return False
            token = auth[7:]
            with state.lock:
                if state.invalidate_all:
                    # One-shot: reject valid tokens once to force a renewal+retry.
                    state.invalidate_all = False
                    state.tokens.pop(token, None)
                    return False
                exp = state.tokens.get(token)
            return exp is not None and time.time() < exp

        # ---- routing ----
        def do_POST(self):
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]

            # /{route}/oauth/token
            if len(parts) >= 3 and parts[-2] == "oauth" and parts[-1] == "token":
                with state.lock:
                    state.token_requests += 1
                    token = secrets.token_hex(16)
                    state.tokens[token] = time.time() + state.token_ttl
                    ttl = state.token_ttl
                return self._send(200, {
                    "access_token": token, "token_type": "Bearer", "expires_in": ttl,
                })

            # /{route}/v3/daily_attendance   (create)
            if parts[-1] == "daily_attendance" and "v3" in parts:
                if not self._auth_ok():
                    return self._send(401, {"error": "invalid_token"})
                with state.lock:
                    if state.fail_creates > 0:
                        state.fail_creates -= 1
                        return self._send(500, {"error": "simulated server error"})
                data = json.loads(self._body() or b"{}").get("data", {})
                pid = str(data.get("person_id"))
                date = data.get("attendance_date")
                with store.lock:
                    rid = store.next_id
                    store.next_id += 1
                    store.records[(pid, date)] = {"id": rid, **data}
                return self._send(201, {"data": {"id": rid}})

            return self._send(404, {"error": "not found"})

        def do_PATCH(self):
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            # /{route}/v3/daily_attendance/{id}
            if "daily_attendance" in parts and "v3" in parts and parts[-1].isdigit():
                if not self._auth_ok():
                    return self._send(401, {"error": "invalid_token"})
                with state.lock:
                    if state.fail_updates > 0:
                        state.fail_updates -= 1
                        return self._send(500, {"error": "simulated server error"})
                rid = int(parts[-1])
                data = json.loads(self._body() or b"{}").get("data", {})
                with store.lock:
                    for rec in store.records.values():
                        if rec["id"] == rid:
                            rec.update(data)   # PATCH = partial update
                            break
                return self._send(200)  # updates may return empty; we send 200
            return self._send(404, {"error": "not found"})

        def do_GET(self):
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            qs = parse_qs(parsed.query)

            # /{route}/v3/students/{id}
            if "students" in parts and "v3" in parts and parts[-1].isdigit():
                if not self._auth_ok():
                    return self._send(401, {"error": "invalid_token"})
                sid = parts[-1]
                student = store.students.get(sid)
                if not student:
                    return self._send(404, {"error": "no student"})
                return self._send(200, {"data": student})

            # /{route}/v3/daily_attendance?person_id=&attendance_date=
            if parts[-1] == "daily_attendance" and "v3" in parts:
                if not self._auth_ok():
                    return self._send(401, {"error": "invalid_token"})
                pid = (qs.get("person_id") or [None])[0]
                date = (qs.get("attendance_date") or [None])[0]
                with store.lock:
                    matches = [
                        r for (p, d), r in store.records.items()
                        if (pid is None or p == str(pid)) and (date is None or d == date)
                    ]
                return self._send(200, {"data": matches})

            return self._send(404, {"error": "not found"})

    return Handler


def start() -> tuple[str, MockState, MockStore, ThreadingHTTPServer]:
    state = MockState()
    store = MockStore()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state, store))
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{port}", state, store, server
