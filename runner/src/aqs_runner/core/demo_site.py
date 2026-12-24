"""A tiny built-in web app on localhost, for trying the runner without any real app.

Pages: /login (username, password, role, Sign in), /dashboard, and a plain page for anything else.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_STYLE = b'<body style="font-family:sans-serif;margin:3rem">'

PAGE = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>AQS demo page</title></head>'
    + _STYLE
    + b'<h1 id="heading">Agentic QA Studio - demo page</h1>'
    b"<p>If you can see this, the runner opened a browser and navigated here.</p>"
    b"</body></html>"
)

LOGIN_PAGE = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>AQS demo - sign in</title></head>'
    + _STYLE
    + b"<h1>Sign in</h1>"
    b"<form onsubmit=\"location.href='/dashboard'; return false;\">"
    b'<p><label>Username <input id="username" name="username" type="text"></label></p>'
    b'<p><label>Password <input id="password" name="password" type="password"></label></p>'
    b'<p><label>Role <select id="role" name="role">'
    b"<option>QA Engineer</option><option>Admin</option></select></label></p>"
    b'<button type="submit">Sign in</button></form></body></html>'
)

DASHBOARD_PAGE = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>AQS demo - dashboard</title></head>'
    + _STYLE
    + b'<h1 class="dashboard-title">Dashboard</h1><p>Welcome to the demo app.</p></body></html>'
)

_ROUTES = {"/login": LOGIN_PAGE, "/dashboard": DASHBOARD_PAGE}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = _ROUTES.get(self.path.split("?", 1)[0], PAGE)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        pass


class _QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:
        # A browser closing a connection mid-request is normal; do not print a traceback for it.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def start_demo_site(port: int = 0) -> tuple[str, Callable[[], None]]:
    """Start the app on 127.0.0.1 (a random free port unless `port` is given). Returns (base_url, stop_function)."""
    server = _QuietServer(("127.0.0.1", port), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop() -> None:
        server.shutdown()
        server.server_close()

    return f"http://127.0.0.1:{server.server_address[1]}", stop
