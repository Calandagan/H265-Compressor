"""The page of the program and the questions it asks, served to this computer only.

Nothing here is for the network: the server listens on 127.0.0.1, answers
only when called by its own address, and every question must carry the key
that was written into the page when it was served.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import stat
import string
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from h265_compressor.i18n import language, tr

STATIC = Path(__file__).resolve().parent / "static"
_KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
          ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".ico": "image/x-icon",
          ".png": "image/png", ".woff2": "font/woff2"}
_LONGEST_WAIT = 25.0
_BIGGEST_BODY = 4_000_000


class Refused(Exception):
    """A question that cannot be answered, with the reason to tell."""

    def __init__(self, text: str, status: int = 400):
        super().__init__(text)
        self.status = status


class _Quiet(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:
        """A page that went away while asking is not news, and the program has
        no console to write it to."""


class Server:
    def __init__(self, app, static: Path = STATIC, port: int = 0, token: str | None = None):
        self.app = app
        self.static = Path(static)
        self.token = token or secrets.token_urlsafe(24)
        self.quit = threading.Event()
        self._lock = threading.Lock()
        self.seen = False  # whether a page ever asked anything
        self._open = 0
        self._last = time.monotonic()
        self._http = _Quiet(("127.0.0.1", port), _handler(self))
        self.port = self._http.server_address[1]
        self.address = f"http://127.0.0.1:{self.port}/"
        self._names = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        self._thread = threading.Thread(target=self._http.serve_forever, args=(0.05,), name="web",
                                        daemon=True)

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self.quit.set()
        if self._thread.is_alive():
            self._http.shutdown()
            self._thread.join(5)
        self._http.server_close()

    def quiet_for(self) -> float:
        """Seconds since the page last asked something; 0 while it is asking."""
        with self._lock:
            return 0.0 if self._open else time.monotonic() - self._last

    # What the handler calls

    def entering(self) -> None:
        with self._lock:
            self.seen = True
            self._open += 1

    def leaving(self) -> None:
        with self._lock:
            self._open -= 1
            self._last = time.monotonic()

    def known(self, host: str, origin: str) -> bool:
        """Whether the call came to this server by its own name, from its own page."""
        if host.lower() not in self._names:
            return False
        return not origin or origin.lower() in {f"http://{name}" for name in self._names}

    def holds(self, token: str) -> bool:
        return hmac.compare_digest(token.encode("utf-8"), self.token.encode("utf-8"))

    def page(self) -> bytes:
        """The page, with the key of the api and the language it is shown in."""
        text = (self.static / "index.html").read_text(encoding="utf-8")
        return text.replace("{{token}}", self.token).replace(
            "{{lang}}", language()).encode("utf-8")

    def file(self, name: str) -> tuple[bytes, str] | None:
        """A file of the page, by its plain name."""
        if not name or name != Path(name).name or name.startswith("."):
            return None
        path = self.static / name
        if path.suffix not in _KINDS or not path.is_file():
            return None
        return path.read_bytes(), _KINDS[path.suffix]

    def get(self, path: str, asked: dict) -> object:
        if path == "/api/changes":
            wait = min(_LONGEST_WAIT, max(0.0, _number(asked.get("timeout", 0), float)))
            return self.app.changes(_number(asked.get("since", 0), int),
                                    _number(asked.get("generation", 0), int), wait)
        if path == "/api/settings":
            return self.app.settings()
        if path == "/api/history":
            return self.app.history()
        if path == "/api/browse":
            return browse(str(asked.get("path", "")))
        raise Refused(tr("Not found"), 404)

    def post(self, path: str, told: dict) -> object:
        app = self.app
        if path == "/api/scan":
            app.scan(_texts(told.get("folders")), told.get("recursive", True) is not False)
        elif path == "/api/enqueue":
            action = told.get("action", "compress")
            if action not in ("compress", "measure"):
                raise Refused(tr("Unknown action"))
            app.enqueue(_numbers(told.get("ids")), action)
        elif path == "/api/dequeue":
            app.dequeue(_numbers(told.get("ids")))
        elif path == "/api/control":
            what = {"pause": app.pause, "resume": app.resume, "stop": lambda: app.stop(now=True),
                    "stop_after": lambda: app.stop(now=False)}.get(told.get("do"))
            if what is None:
                raise Refused(tr("Unknown action"))
            what()
        elif path == "/api/settings":
            return app.change_settings(told)
        elif path == "/api/undo":
            try:
                return {"ok": True, "note": app.undo(_number(told.get("number"), int))}
            except (ValueError, OSError) as error:
                raise Refused(str(error) or tr("It cannot be undone")) from error
        elif path == "/api/reveal":
            reveal(app, _number(told.get("id"), int))
        elif path == "/api/fetch-ffmpeg":
            app.fetch_ffmpeg()
        elif path == "/api/quit":
            self.quit.set()
        else:
            raise Refused(tr("Not found"), 404)
        return {"ok": True}


def browse(path: str) -> dict:
    """The folders inside a folder, to choose one. Without a folder, the drives."""
    if not path.strip():
        drives = [f"{letter}:\\" for letter in string.ascii_uppercase
                  if os.path.isdir(f"{letter}:\\")] if os.name == "nt" else ["/"]
        return {"path": "", "parent": None,
                "folders": [{"name": drive, "path": drive} for drive in drives]}
    folder = Path(path)
    try:
        inside = [entry for entry in os.scandir(folder) if _a_folder_to_show(entry)]
    except OSError as error:
        raise Refused(tr("{path} cannot be opened", path=path)) from error
    inside.sort(key=lambda entry: entry.name.lower())
    return {"path": str(folder), "parent": "" if folder.parent == folder else str(folder.parent),
            "folders": [{"name": entry.name, "path": entry.path} for entry in inside]}


def reveal(app, number: int) -> None:
    """Show a film of the list in the file explorer."""
    for item in app.changes()["items"]:
        if item["id"] == number and os.name == "nt" and Path(item["path"]).exists():
            subprocess.Popen(["explorer", "/select,", item["path"]])  # noqa: S603, S607
            return
    raise Refused(tr("That file is no longer there"))


def _a_folder_to_show(entry: os.DirEntry) -> bool:
    try:
        if not entry.is_dir():
            return False
        hidden = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & (
            stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM)
    except OSError:
        return False
    return not hidden and not entry.name.startswith(("$", "."))


def _number(value, kind):
    try:
        if isinstance(value, bool):
            raise ValueError
        return kind(value)
    except (TypeError, ValueError) as error:
        raise Refused(tr("A number is missing")) from error


def _numbers(value) -> list[int]:
    if not isinstance(value, list):
        raise Refused(tr("The list of films is missing"))
    return [_number(one, int) for one in value]


def _texts(value) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(one, str) for one in value):
        raise Refused(tr("The list of folders is missing"))
    return value


def _handler(server: Server):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "H265Compressor"
        sys_version = ""

        def do_GET(self):  # noqa: N802 - the name http.server asks for
            self._answer(None)

        def do_POST(self):  # noqa: N802
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= _BIGGEST_BODY:
                self.close_connection = True
                return self._send(400, {"error": tr("The request is too large")})
            self._answer(self.rfile.read(length))

        def _answer(self, body: bytes | None) -> None:
            server.entering()
            try:
                self._route(body)
            except Refused as error:
                self._send(error.status, {"error": str(error)})
            except (BrokenPipeError, ConnectionError):
                self.close_connection = True
            except Exception as error:  # noqa: BLE001 - the page must get an answer
                self._send(500, {"error": tr("Unexpected error: {error}", error=error)})
            finally:
                server.leaving()

        def _route(self, body: bytes | None) -> None:
            parts = urlsplit(self.path)
            path = unquote(parts.path)
            if not server.known(self.headers.get("Host", ""), self.headers.get("Origin", "")):
                raise Refused(tr("Not allowed"), 403)
            if not path.startswith("/api/"):
                if body is not None:
                    raise Refused(tr("Not found"), 404)
                if path == "/":
                    return self._send(200, server.page(), _KINDS[".html"])
                found = server.file(path[len("/static/"):]) if path.startswith("/static/") else None
                if found is None:
                    raise Refused(tr("Not found"), 404)
                return self._send(200, *found)
            if not server.holds(self.headers.get("X-Token", "")):
                raise Refused(tr("Not allowed"), 403)
            if body is None:
                asked = {name: values[-1] for name, values in parse_qs(parts.query).items()}
                return self._send(200, server.get(path, asked))
            try:
                told = json.loads(body.decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError) as error:
                raise Refused(tr("The request cannot be understood")) from error
            if not isinstance(told, dict):
                raise Refused(tr("The request cannot be understood"))
            self._send(200, server.post(path, told))

        def _send(self, status: int, what, kind: str = "application/json; charset=utf-8") -> None:
            data = what if isinstance(what, bytes) else json.dumps(what).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args) -> None:
            """Nothing is written anywhere: the paths asked hold names of films."""

    return Handler
