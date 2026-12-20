from __future__ import annotations

import json
import re
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__, history, jobs

ASSETS = Path(__file__).resolve().parent / "web" / "assets"
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".json": "application/json",
    ".txt": "text/plain; charset=utf-8",
}
_CHUNK = 1 << 20
MAX_UPLOAD = 2 * 1024**3


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, token: str):
        super().__init__(addr, Handler)
        self.token = token

    def server_bind(self):
        # HTTPServer.server_bind() calls socket.getfqdn(host), which can block for a long
        # time on machines with slow reverse DNS; bind the socket directly instead.
        import socketserver

        socketserver.TCPServer.server_bind(self)
        port = self.server_address[1]
        self.server_name = "127.0.0.1"
        self.server_port = port


class Handler(BaseHTTPRequestHandler):
    server_version = "FlightLog/" + __version__
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quiet
        pass

    # ---------- helpers ----------
    def _send(
        self,
        code: int,
        body: bytes = b"",
        ctype: str = "application/json",
        headers: dict | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _authed(self) -> bool:
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            key, _, val = part.strip().partition("=")
            if key == "fl_session" and val == self.server.token:
                return True
        return False

    def _static(self, name: str) -> None:
        if not name or "/" in name or "\\" in name or ".." in name:
            return self._send(404, b"not found", "text/plain")
        p = (ASSETS / name).resolve()
        if p.parent != ASSETS.resolve() or not p.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = _MIME.get(p.suffix.lower(), "application/octet-stream")
        self._send(200, p.read_bytes(), ctype)

    # ---------- GET ----------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            return self._index(parsed)
        if path.startswith("/static/"):
            return self._static(path[len("/static/") :])
        if path.startswith("/api/"):
            if not self._authed():
                return self._json({"error": "unauthorized"}, 401)
            return self._api_get(path)
        self._send(404, b"not found", "text/plain")

    def _index(self, parsed):
        token = self.server.token
        q = parse_qs(parsed.query)
        if q.get("t", [None])[0] == token:
            headers = {
                "Set-Cookie": f"fl_session={token}; HttpOnly; SameSite=Strict; Path=/",
                "Location": "/",
            }
            return self._send(302, b"", "text/plain", headers)
        if self._authed():
            return self._static("index.html")
        return self._send(403, _LANDING_HTML, "text/html; charset=utf-8")

    def _send_pdf(self, analysis: dict) -> None:
        from .pdf import build_pdf  # lazy: core/server work without the PDF extra

        tmp_dir = history.data_dir() / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp = tmp_dir / f"{secrets.token_hex(6)}.pdf"
        try:
            build_pdf(analysis, str(tmp))
            data = tmp.read_bytes()
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"pdf failed: {e}"}, 500)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        stem = str(analysis.get("file", {}).get("name", "flightlog")).rsplit(".", 1)[0]
        safe = "".join(c if c.isalnum() or c in "._- " else "_" for c in stem) or "flightlog"
        fname = f"{safe}_flight_report.pdf"
        return self._send(
            200,
            data,
            "application/pdf",
            {"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    def _api_get(self, path: str):
        if path == "/api/health":
            return self._json({"status": "ok", "version": __version__})
        if path == "/api/history":
            return self._json(history.list_entries())
        if path.startswith("/api/jobs/"):
            job = jobs.get(unquote(path[len("/api/jobs/") :]))
            if job is None:
                return self._json({"error": "no such job"}, 404)
            return self._json(job.to_dict())
        if path.startswith("/api/analysis/") and path.endswith("/pdf"):
            aid = unquote(path[len("/api/analysis/") : -len("/pdf")])
            analysis = history.get(aid)
            if analysis is None:
                return self._json({"error": "no such analysis"}, 404)
            return self._send_pdf(analysis)
        if path.startswith("/api/analysis/"):
            aid = unquote(path[len("/api/analysis/") :])
            analysis = history.get(aid)
            if analysis is None:
                return self._json({"error": "no such analysis"}, 404)
            return self._json(analysis)
        return self._json({"error": "not found"}, 404)

    # ---------- POST ----------
    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/upload":
            if not self._authed():
                return self._json({"error": "unauthorized"}, 401)
            return self._upload()
        self._json({"error": "not found"}, 404)

    def _upload(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return self._json({"error": "empty upload"}, 400)
        if length > MAX_UPLOAD:
            return self._json({"error": "upload too large (max 2 GB)"}, 413)
        name = unquote(self.headers.get("X-Filename", "upload.BIN")) or "upload.BIN"
        name = Path(name.replace("\\", "/")).name or "upload.BIN"
        tmp_dir = history.data_dir() / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp = tmp_dir / f"{secrets.token_hex(8)}.bin"
        remaining = length
        try:
            with open(tmp, "wb") as fh:
                while remaining > 0:
                    chunk = self.rfile.read(min(_CHUNK, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
        except OSError as e:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return self._json({"error": f"upload failed: {e}"}, 500)
        if remaining > 0:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return self._json({"error": "upload truncated"}, 400)
        job = jobs.submit(str(tmp), name)
        return self._json({"job_id": job.id, "name": name}, 202)

    # ---------- DELETE ----------
    def do_DELETE(self):
        parsed = urlparse(self.path)
        if not self._authed():
            return self._json({"error": "unauthorized"}, 401)
        if parsed.path.startswith("/api/analysis/"):
            aid = unquote(parsed.path[len("/api/analysis/") :])
            return self._json({"deleted": history.delete(aid)})
        self._json({"error": "not found"}, 404)


_LANDING_HTML = (
    '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
    "<title>FlightLog is running</title>\n<style>\n"
    "body{margin:0;background:#0E1620;color:#E8EEF4;min-height:100vh;display:grid;"
    'place-items:center;font:15px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}\n'
    ".card{max-width:560px;margin:24px;padding:28px 30px;background:#16212D;"
    "border:1px solid #243242;border-radius:12px}\n"
    ".k{color:#3FB6C9;font-size:11px;font-weight:800;letter-spacing:2px}\n"
    "h1{margin:6px 0 10px;font-size:22px}\np{margin:6px 0;color:#8FA0B0}\n"
    "code{font-family:ui-monospace,Menlo,monospace;color:#E8EEF4;background:#1B2836;"
    "padding:2px 6px;border-radius:5px}\n"
    '</style></head><body><div class="card">\n'
    '<div class="k">FLIGHTLOG</div>\n'
    "<h1>FlightLog is running \u2014 open the launch link</h1>\n"
    "<p>This address needs the one-time token printed at startup, otherwise any web page "
    "could talk to it.</p>\n"
    "<p>Open the launch link printed in the Terminal window where FlightLog is "
    "running — it carries the session token this machine expects.</p>\n"
    "</div></body></html>"
).encode("utf-8")


DEFAULT_PORT = 8765
_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")


def session_token() -> str:
    """Stable per-user session token kept in private app data so open tabs survive restarts."""
    path = history.data_dir() / "session.token"
    try:
        tok = path.read_text().strip()
        if _TOKEN_RE.match(tok):
            return tok
    except OSError:
        pass
    tok = secrets.token_hex(16)
    try:
        path.write_text(tok)
        path.chmod(0o600)
    except OSError:
        pass
    return tok


def make_server(token: str | None = None, port: int = 0) -> AppServer:
    return AppServer(("127.0.0.1", port), token or session_token())


def serve(port: int | None = None, open_browser: bool = True) -> int:
    wanted = DEFAULT_PORT if port is None else port
    try:
        srv = make_server(port=wanted)
    except OSError:
        if wanted != DEFAULT_PORT:
            raise
        srv = make_server(port=0)
    real_port = srv.server_address[1]
    url = f"http://127.0.0.1:{real_port}/?t={srv.token}"
    print(f"FlightLog {__version__} — open {url}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
