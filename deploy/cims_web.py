"""Production web server for CIMS.

Serves the built frontend (frontend/dist) with SPA fallback and proxies
/api/* to the local CIMS API, so browsers talk to a single origin.
Standard library only; run with the repository venv Python.

Configuration (environment):
  CIMS_WEB_HOST         bind address (default 0.0.0.0)
  CIMS_WEB_PORT         bind port (default 8086)
  CIMS_WEB_DIST         directory of the built frontend (default frontend/dist)
  CIMS_API_TARGET       API origin, e.g. http://127.0.0.1:8000
  CIMS_WEB_STRIP_PREFIX optional URL prefix to strip before routing
                        (default "CIMS"; set empty to disable)
"""

from __future__ import annotations

import mimetypes
import os
from http import HTTPStatus
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

REPO_ROOT = Path(__file__).resolve().parents[1]

WEB_HOST = os.environ.get("CIMS_WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.environ.get("CIMS_WEB_PORT", "8086"))
DIST = Path(os.environ.get("CIMS_WEB_DIST", REPO_ROOT / "frontend" / "dist"))
API_TARGET = urlsplit(
    os.environ.get("CIMS_API_TARGET", "http://127.0.0.1:8000")
)
STRIP_PREFIX = os.environ.get("CIMS_WEB_STRIP_PREFIX", "CIMS")
PROXY_TIMEOUT = 120.0

# Hop-by-hop headers must not be forwarded by a proxy (RFC 7230).
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
}

EXTRA_MIME = {
    ".wasm": "application/wasm",
    ".mjs": "text/javascript",
    ".map": "application/json",
}
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/json", ".map")


def resolve_static(path: str) -> Path | None:
    """Map a request path to a file inside DIST, or None when unsafe/missing."""
    rel = unquote(urlsplit(path).path).lstrip("/")
    if rel.startswith("@"):
        return None
    full = (DIST / rel).resolve() if rel else DIST
    try:
        full.relative_to(DIST.resolve())
    except ValueError:
        return None
    if full.is_dir():
        full /= "index.html"
    return full if full.is_file() else None


class CimsWebHandler(BaseHTTPRequestHandler):
    server_version = "cims-web/1.0"

    def _write_json(self, status: HTTPStatus, message: str) -> None:
        body = message.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _proxy(self, request_path: str) -> None:
        path = urlsplit(request_path)
        target_path = urlunsplit(
            ("", "", path.path, path.query, path.fragment)
        )
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        try:
            connection = HTTPConnection(
                API_TARGET.hostname or "127.0.0.1",
                API_TARGET.port or 8000,
                timeout=PROXY_TIMEOUT,
            )
            headers = {
                key: value
                for key, value in self.headers.items()
                if key.lower() not in HOP_BY_HOP
            }
            connection.request(self.command, target_path, body=body, headers=headers)
            upstream = connection.getresponse()
            payload = upstream.read()
        except (OSError, ValueError) as exc:
            self._write_json(
                HTTPStatus.BAD_GATEWAY, f"backend unavailable: {exc}"
            )
            return
        finally:
            try:
                connection.close()
            except (NameError, OSError):
                pass
        self.send_response(upstream.status)
        for key, value in upstream.getheaders():
            if key.lower() in HOP_BY_HOP or key.lower() == "content-length":
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _static(self, path: str) -> None:
        file = resolve_static(path)
        if file is None:
            # SPA fallback: extension-less paths are client-side routes.
            if "." not in unquote(urlsplit(path).path).rsplit("/", 1)[-1]:
                file = DIST / "index.html"
                if not file.is_file():
                    self._write_json(
                        HTTPStatus.NOT_FOUND,
                        "frontend build not found; run npm run build",
                    )
                    return
            else:
                self._write_json(HTTPStatus.NOT_FOUND, "not found")
                return
        mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        payload = file.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    @staticmethod
    def _strip_prefix(path: str) -> str:
        if not STRIP_PREFIX:
            return path
        root = f"/{STRIP_PREFIX}"
        if path in (root, root + "/"):
            return "/"
        if path.startswith(root + "/"):
            return path[len(root):]
        return path

    def _route(self) -> None:
        split = urlsplit(self.path)
        path = self._strip_prefix(split.path)
        suffix = f"?{split.query}" if split.query else ""
        if path == "/api" or path.startswith("/api/"):
            self._proxy(path + suffix)
        else:
            self._static(path + suffix)

    do_GET = _route
    do_HEAD = _route
    do_POST = _route
    do_PUT = _route
    do_PATCH = _route
    do_DELETE = _route


def main() -> None:
    server = ThreadingHTTPServer((WEB_HOST, WEB_PORT), CimsWebHandler)
    print(
        f"cims-web: serving {DIST} on http://{WEB_HOST}:{WEB_PORT}, "
        f"proxying /api to {API_TARGET.geturl()}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()