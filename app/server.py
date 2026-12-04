"""Zero-dependency HTTP server and shared RAM-only request handlers for Ek Line."""

from __future__ import annotations

import json
import os
from http import HTTPStatus
import re
import threading
import time
import urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping

from app import engine, images, reader as reader_mod
from app.engine import TurnError
from app.images import ImageError
from app.mathparse import ParseError
from app.models import ConfirmIn, ModelValidationError, ReadResult, TurnIn
from app.reader import FakeReader, Reader, ReaderError

MAX_BODY_BYTES = 17 * 1024 * 1024  # 17 MB outer HTTP upload cap
MAX_JSON_BYTES = 1 * 1024 * 1024  # 1 MB JSON body cap
MAX_PHOTOS = 2
_CHUNK_SIZE = 64 * 1024

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = PROJECT_ROOT / "static"

SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' blob: data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
    "X-Permitted-Cross-Domain-Policies": "none",
}

if (os.getenv("RENDER") or "").strip().lower() in ("1", "true", "yes", "on"):
    # Hosted behind HTTPS only; browsers ignore HSTS on plain-HTTP localhost anyway
    SECURITY_HEADERS["Strict-Transport-Security"] = "max-age=31536000"

_CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}

_BOUNDARY_RE = re.compile(r'(?:^|;)\s*boundary=(?:"([^"]*)"|([^;\s"]+))(?=\s*(?:;|$))', re.IGNORECASE)
_NAME_RE = re.compile(r';\s*name="([^"]*)"', re.IGNORECASE)
_FILENAME_RE = re.compile(r';\s*filename="([^"]*)"', re.IGNORECASE)


class HttpError(Exception):
    """HTTP error raised during request framing or parsing."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class _SlidingRateLimiter:
    """Bounded per-IP sliding-window rate limiter (zero external dependencies)."""

    MAX_KEYS = 2048

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()

    def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self.MAX_KEYS:
                    self._evict_locked(cutoff)
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True

    def _evict_locked(self, cutoff: float) -> None:
        stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
        for k in stale:
            del self._buckets[k]
        if len(self._buckets) >= self.MAX_KEYS:
            # Drop oldest entry to keep memory strictly bounded
            oldest_key = min(self._buckets, key=lambda k: self._buckets[k][-1] if self._buckets[k] else 0.0)
            del self._buckets[oldest_key]


_session_limiter = _SlidingRateLimiter()
_photo_limiter = _SlidingRateLimiter()


def reset_rate_limits() -> None:
    """Clear in-memory rate-limit counters (useful for isolated tests)."""
    _session_limiter.clear()
    _photo_limiter.clear()


def _is_truthy(val: str | None) -> bool:
    return (val or "").strip().lower() in ("1", "true", "yes", "on")


def _int_env(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def extract_client_ip(headers: Mapping[str, str] | Any, direct_ip: str = "unknown") -> str:
    """Extract client IP safely, honoring proxy headers only when TRUST_PROXY/RENDER is active."""
    trust_proxy = _is_truthy(os.getenv("TRUST_PROXY")) or _is_truthy(os.getenv("RENDER"))
    if trust_proxy and headers is not None:
        for hdr in ("cf-connecting-ip", "true-client-ip", "x-forwarded-for"):
            raw = headers.get(hdr) if hasattr(headers, "get") else None
            if isinstance(raw, str) and raw.strip():
                candidate = raw.split(",")[0].strip()
                if candidate:
                    return candidate[:64]
    return (direct_ip or "unknown")[:64]


def parse_multipart_form(content_type: str, body: bytes) -> tuple[dict[str, str], list[bytes]]:
    """Parse multipart/form-data strictly in RAM without tempfile or cgi."""
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise HttpError(415, "Expected multipart/form-data upload.")

    match = _BOUNDARY_RE.search(content_type)
    if not match:
        raise HttpError(400, "Missing multipart boundary.")
    boundary_str = match.group(1) if match.group(1) is not None else (match.group(2) or "")
    if not boundary_str.strip() or '"' in boundary_str:
        raise HttpError(400, "Empty multipart boundary.")

    boundary = boundary_str.encode("latin-1")
    delimiter = b"--" + boundary
    parts = body.split(delimiter)
    if len(parts) < 2:
        raise HttpError(400, "Malformed multipart body.")

    fields: dict[str, str] = {}
    photos: list[bytes] = []

    for raw_part in parts[1:]:
        if raw_part.startswith(b"--"):
            break  # Closing boundary '--'
        if raw_part.startswith(b"\r\n"):
            part = raw_part[2:]
        elif raw_part.startswith(b"\n"):
            part = raw_part[1:]
        else:
            part = raw_part

        if part.endswith(b"\r\n"):
            part = part[:-2]
        elif part.endswith(b"\n"):
            part = part[:-1]

        sep_idx = part.find(b"\r\n\r\n")
        sep_len = 4
        if sep_idx == -1:
            sep_idx = part.find(b"\n\n")
            sep_len = 2
        if sep_idx == -1:
            continue

        header_bytes = part[:sep_idx]
        payload = part[sep_idx + sep_len :]
        header_text = header_bytes.decode("latin-1", errors="replace")

        disp_line = ""
        for line in header_text.splitlines():
            if line.lower().startswith("content-disposition:"):
                disp_line = line
                break
        if not disp_line:
            continue

        name_m = _NAME_RE.search(disp_line)
        if not name_m:
            continue
        field_name = name_m.group(1)
        filename_m = _FILENAME_RE.search(disp_line)
        has_filename = filename_m is not None
        filename = filename_m.group(1) if filename_m else ""

        if field_name in ("photos", "photo", "file") or (has_filename and field_name != "sample"):
            if has_filename and filename == "" and len(payload) == 0:
                continue
            if len(photos) >= MAX_PHOTOS:
                raise ImageError(415, "You can upload at most 2 photos.")
            if len(payload) > images.MAX_IMAGE_BYTES:
                raise ImageError(
                    413,
                    "Photo is over 8 MB. Please retake it closer or resize before uploading.",
                )
            photos.append(payload)
        else:
            fields[field_name] = payload.decode("utf-8", errors="replace")

    return fields, photos


def reader_name(active_reader: Reader) -> str:
    name = getattr(active_reader, "name", None)
    if isinstance(name, str) and name:
        return name
    return type(active_reader).__name__.lower()


def handle_health(active_reader: Reader) -> dict[str, str]:
    return {"status": "ok", "reader": reader_name(active_reader)}


def handle_session_start(
    content_type: str,
    body: bytes,
    active_reader: Reader,
    client_ip: str = "local",
) -> dict[str, Any]:
    """Shared RAM-only POST /session handler used by both stdlib and FastAPI."""
    default_sess_limit = 60 if _is_truthy(os.getenv("RENDER")) else 0
    sess_limit = _int_env("SESSION_RATE_LIMIT_PER_MIN", default_sess_limit)
    if sess_limit > 0 and not _session_limiter.allow(client_ip, sess_limit, 60.0):
        raise TurnError(429, "Too many requests. Please wait a moment and try again.")

    fields, raw_photos = parse_multipart_form(content_type, body)

    language = (fields.get("language") or "en").strip() or "en"
    if language not in ("en", "hinglish"):
        raise TurnError(422, "Language must be 'en' or 'hinglish'.")

    sample = (fields.get("sample") or "").strip().lower()
    if len(raw_photos) > MAX_PHOTOS:
        raise ImageError(415, "You can upload at most 2 photos.")

    if engine.active_session_count() >= engine.MAX_SESSIONS:
        raise TurnError(429, "Too many active sessions. Please wait and try again.")

    if sample:
        # A sample page never reads uploaded photos, so they are not decoded at all
        if sample not in reader_mod.SAMPLE_FILES:
            raise TurnError(422, f"Unknown sample page: {sample!r}.")
        read_result = FakeReader(sample=sample).read([])
    elif raw_photos:
        # Rate-limit before decoding so rejected requests never pay for Pillow work
        is_live_reader = reader_name(active_reader) != "fake"
        default_photo_limit = 15 if is_live_reader else 0
        photo_limit = _int_env("PHOTO_RATE_LIMIT", default_photo_limit)
        if photo_limit > 0 and not _photo_limiter.allow(client_ip, photo_limit, 600.0):
            raise TurnError(
                429,
                "Too many photo reads right now. Please wait a bit or type the lines instead.",
            )
        prepared_jpegs = [images.prepare(raw) for raw in raw_photos]
        read_result = active_reader.read(prepared_jpegs)
    else:
        read_result = ReadResult(question="", lines=[], readable=True)

    return engine.create_session(read_result, language=language).to_dict()


def handle_confirm(session_id: str, raw_body: bytes) -> dict[str, Any]:
    data = _parse_json_object(raw_body)
    payload = ConfirmIn.from_dict(data)
    return engine.confirm(session_id, payload).to_dict()


def handle_turn(session_id: str, raw_body: bytes) -> dict[str, Any]:
    data = _parse_json_object(raw_body)
    payload = TurnIn.from_dict(data)
    return engine.turn(session_id, payload).to_dict()


def handle_card(session_id: str) -> dict[str, Any]:
    return engine.card(session_id).to_dict()


def resolve_static_file(rel_path: str) -> tuple[bytes, str] | None:
    """Resolve a static file safely under STATIC_DIR, blocking path traversal."""
    if not rel_path or "\\" in rel_path or "\x00" in rel_path:
        return None
    parts = rel_path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None

    static_root = STATIC_DIR.resolve()
    candidate = (static_root / rel_path).resolve()
    try:
        candidate.relative_to(static_root)
    except ValueError:
        return None

    if not candidate.is_file():
        return None

    ctype = _CONTENT_TYPES.get(candidate.suffix.lower(), "application/octet-stream")
    return candidate.read_bytes(), ctype


def _parse_json_object(raw_body: bytes) -> dict[str, Any]:
    if not raw_body:
        raise HttpError(422, "Request body must be valid JSON.")
    try:
        decoded = raw_body.decode("utf-8")
        data = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HttpError(422, "Request body must be valid JSON.") from exc
    if not isinstance(data, dict):
        raise HttpError(422, "JSON body must be an object.")
    return data


class EkLineHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        *,
        reader: Reader,
    ) -> None:
        self.reader = reader
        super().__init__(server_address, RequestHandlerClass)


class EkLineRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: EkLineHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        # Avoid logging request bodies or student maths; respect QUIET_LOGS=1 in tests
        if os.getenv("EKLINE_QUIET_LOGS", "0") == "1":
            return
        super().log_message(format, *args)

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        payload: bytes,
        *,
        cache_control: str = "no-store",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", cache_control)
        for key, val in SECURITY_HEADERS.items():
            self.send_header(key, val)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _send_json(self, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", raw, cache_control="no-store")

    def _send_error_json(self, status: int, detail: str) -> None:
        self._send_json(status, {"detail": detail})

    def _read_body_capped(self, limit: int) -> bytes:
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        cl_header = self.headers.get("Content-Length")

        if cl_header is not None and te:
            # RFC 9112 §6.1: both headers together is a request-smuggling signal
            self.close_connection = True
            raise HttpError(400, "Send either Content-Length or Transfer-Encoding, not both.")

        if cl_header is not None:
            try:
                content_length = int(cl_header.strip())
            except ValueError as exc:
                raise HttpError(400, "Invalid Content-Length header.") from exc
            if content_length < 0:
                raise HttpError(400, "Negative Content-Length header.")
            if content_length > limit:
                self.close_connection = True
                raise HttpError(413, f"Request body exceeds {limit // (1024 * 1024)} MB limit.")

            buf = bytearray()
            remaining = content_length
            while remaining > 0:
                chunk = self.rfile.read(min(_CHUNK_SIZE, remaining))
                if not chunk:
                    raise HttpError(400, "Incomplete request body.")
                buf.extend(chunk)
                remaining -= len(chunk)
                if len(buf) > limit:  # pragma: no cover
                    self.close_connection = True
                    raise HttpError(413, "Request body exceeds size limit.")
            self._body_consumed = True
            return bytes(buf)

        if "chunked" in te:
            buf = bytearray()
            while True:
                size_line = self.rfile.readline(64)
                if not size_line:
                    raise HttpError(400, "Incomplete chunked body.")
                if not size_line.endswith(b"\n"):
                    self.close_connection = True
                    raise HttpError(400, "Invalid chunk size.")
                size_str = size_line.split(b";", 1)[0].strip()
                if not re.fullmatch(rb"[0-9a-fA-F]+", size_str):
                    self.close_connection = True
                    raise HttpError(400, "Invalid chunk size.")
                chunk_len = int(size_str, 16)
                if chunk_len < 0:  # pragma: no cover - guarded by regex above
                    self.close_connection = True
                    raise HttpError(400, "Invalid chunk size.")
                if chunk_len == 0:
                    # Consume trailing CRLF/headers
                    while True:
                        trailer = self.rfile.readline(1024)
                        if trailer in (b"", b"\r\n", b"\n"):
                            break
                    break
                if len(buf) + chunk_len > limit:
                    self.close_connection = True
                    raise HttpError(413, "Request body exceeds size limit.")
                remaining = chunk_len
                while remaining > 0:
                    piece = self.rfile.read(min(_CHUNK_SIZE, remaining))
                    if not piece:
                        raise HttpError(400, "Incomplete chunked data.")
                    buf.extend(piece)
                    remaining -= len(piece)
                # Consume trailing CRLF after chunk
                crlf = self.rfile.readline(4)
                if crlf not in (b"\r\n", b"\n"):
                    self.close_connection = True
                    raise HttpError(400, "Invalid chunk terminator.")
            self._body_consumed = True
            return bytes(buf)

        if te:
            # Only chunked framing is understood; anything else cannot be delimited
            self.close_connection = True
            raise HttpError(501, "Unsupported Transfer-Encoding.")

        self._body_consumed = True
        return b""

    def _declares_body(self) -> bool:
        cl = (self.headers.get("Content-Length") or "").strip()
        te = (self.headers.get("Transfer-Encoding") or "").strip()
        return bool(te) or (cl not in ("", "0"))

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Framework-level errors (400/414/431/501) as JSON with security headers."""
        self.close_connection = True
        try:
            phrase = HTTPStatus(code).phrase
        except ValueError:
            phrase = "Error"
        detail = message or phrase
        if code in (204, 304) or code < 200:  # pragma: no cover - never sent by us
            super().send_error(code, message, explain)
            return
        self._send_error_json(code, detail)

    def _run_guarded(self, fn: Any) -> None:
        self._body_consumed = False
        try:
            self._run_guarded_inner(fn)
        finally:
            # An unread body would be parsed as the next request on a keep-alive
            # connection (request desync), so drop the connection instead.
            if not self._body_consumed and self._declares_body():
                self.close_connection = True

    def _run_guarded_inner(self, fn: Any) -> None:
        try:
            fn()
        except HttpError as exc:
            self._send_error_json(exc.status_code, exc.message)
        except ImageError as exc:
            self._send_error_json(exc.status_code, exc.message)
        except ReaderError as exc:
            self._send_error_json(502, exc.message)
        except TurnError as exc:
            self._send_error_json(exc.status_code, exc.message)
        except ModelValidationError as exc:
            self._send_error_json(422, str(exc))
        except ParseError as exc:
            self._send_error_json(422, f"I cannot read that: {exc}")
        except Exception:
            self._send_error_json(500, "Internal server error.")

    def do_GET(self) -> None:  # noqa: N802
        def _handle() -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path == "/":
                index_file = resolve_static_file("index.html")
                if index_file is None:
                    self._send_error_json(404, "Page not found.")
                    return
                content, ctype = index_file
                self._send_bytes(200, ctype, content, cache_control="no-store")
                return

            if path.startswith("/static/"):
                raw_rel = urllib.parse.unquote(path[len("/static/") :])
                resolved = resolve_static_file(raw_rel)
                if resolved is None:
                    self._send_error_json(404, "File not found.")
                    return
                content, ctype = resolved
                self._send_bytes(200, ctype, content, cache_control="no-store")
                return

            if path == "/health":
                self._send_json(200, handle_health(self.server.reader))
                return

            m_card = re.fullmatch(r"/session/([^/]+)/card", path)
            if m_card:
                sid = urllib.parse.unquote(m_card.group(1))
                self._send_json(200, handle_card(sid))
                return

            self._send_error_json(404, "Not found.")

        self._run_guarded(_handle)

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_POST(self) -> None:  # noqa: N802
        def _handle() -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path == "/session":
                ctype = self.headers.get("Content-Type", "")
                raw_body = self._read_body_capped(MAX_BODY_BYTES)
                direct_ip = self.client_address[0] if self.client_address else "unknown"
                client_ip = extract_client_ip(self.headers, direct_ip)
                view_dict = handle_session_start(
                    ctype,
                    raw_body,
                    self.server.reader,
                    client_ip=client_ip,
                )
                self._send_json(200, view_dict)
                return

            m_confirm = re.fullmatch(r"/session/([^/]+)/confirm", path)
            if m_confirm:
                sid = urllib.parse.unquote(m_confirm.group(1))
                raw_body = self._read_body_capped(MAX_JSON_BYTES)
                self._send_json(200, handle_confirm(sid, raw_body))
                return

            m_turn = re.fullmatch(r"/session/([^/]+)/turn", path)
            if m_turn:
                sid = urllib.parse.unquote(m_turn.group(1))
                raw_body = self._read_body_capped(MAX_JSON_BYTES)
                self._send_json(200, handle_turn(sid, raw_body))
                return

            self._send_error_json(404, "Not found.")

        self._run_guarded(_handle)


def create_http_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    reader: Reader | None = None,
) -> EkLineHTTPServer:
    """Create a configured zero-dependency ThreadingHTTPServer instance."""
    active_reader = reader if reader is not None else reader_mod.from_env()
    return EkLineHTTPServer((host, port), EkLineRequestHandler, reader=active_reader)


def _load_dotenv_if_available() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:
        pass


def default_host() -> str:
    explicit = (os.getenv("HOST") or "").strip()
    if explicit:
        return explicit
    return "0.0.0.0" if _is_truthy(os.getenv("RENDER")) else "127.0.0.1"


def main() -> None:
    _load_dotenv_if_available()
    host = default_host()
    port = int(os.getenv("PORT", "8000"))
    server = create_http_server(host=host, port=port)
    print(f"Ek Line listening on http://{host}:{server.server_port} (reader={reader_name(server.reader)})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
