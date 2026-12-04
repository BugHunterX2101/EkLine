"""FastAPI adapter (when installed) with zero-dependency ThreadingHTTPServer fallback."""

from __future__ import annotations

import os
from typing import Any

from app import reader as reader_mod
from app.engine import TurnError
from app.images import ImageError
from app.mathparse import ParseError
from app.models import ModelValidationError
from app.reader import Reader, ReaderError
from app.server import (
    MAX_BODY_BYTES,
    MAX_JSON_BYTES,
    SECURITY_HEADERS,
    HttpError,
    _load_dotenv_if_available,
    create_http_server,
    default_host,
    extract_client_ip,
    handle_card,
    handle_confirm,
    handle_health,
    handle_session_start,
    handle_turn,
    reader_name,
    resolve_static_file,
)

try:
    from fastapi import FastAPI, Request, Response
    from fastapi.responses import JSONResponse
    from starlette.concurrency import run_in_threadpool
except ImportError:  # pragma: no cover - stdlib-only mode
    FastAPI = None  # type: ignore[assignment,misc]
    Request = Any  # type: ignore[assignment,misc]
    Response = Any  # type: ignore[assignment,misc]
    JSONResponse = None  # type: ignore[assignment,misc]
    run_in_threadpool = None  # type: ignore[assignment]


async def _read_stream_capped(request: Request, limit: int) -> bytes:
    """Read request body strictly in RAM, enforcing size limit before buffering."""
    cl = request.headers.get("content-length")
    if cl is not None:
        try:
            expected = int(cl.strip())
        except ValueError as exc:
            raise HttpError(400, "Invalid Content-Length header.") from exc
        if expected < 0:
            raise HttpError(400, "Negative Content-Length header.")
        if expected > limit:
            raise HttpError(413, f"Request body exceeds {limit // (1024 * 1024)} MB limit.")

    buf = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(buf) + len(chunk) > limit:
            raise HttpError(413, f"Request body exceeds {limit // (1024 * 1024)} MB limit.")
        buf.extend(chunk)
    return bytes(buf)


def create_app(reader: Reader | None = None) -> Any:
    """Build the FastAPI ASGI application if available, else ThreadingHTTPServer."""
    active_reader = reader if reader is not None else reader_mod.from_env()

    if FastAPI is None:
        host = default_host()
        port = int(os.getenv("PORT", "8000"))
        return create_http_server(host=host, port=port, reader=active_reader)

    app = FastAPI(
        title="Ek Line",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        for key, val in SECURITY_HEADERS.items():
            response.headers[key] = val
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(HttpError)
    async def _on_http_error(_req: Request, exc: HttpError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.exception_handler(ImageError)
    async def _on_image_error(_req: Request, exc: ImageError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.exception_handler(ReaderError)
    async def _on_reader_error(_req: Request, exc: ReaderError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=502)

    @app.exception_handler(TurnError)
    async def _on_turn_error(_req: Request, exc: TurnError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.exception_handler(ModelValidationError)
    async def _on_model_error(_req: Request, exc: ModelValidationError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(ParseError)
    async def _on_parse_error(_req: Request, exc: ParseError) -> JSONResponse:
        return JSONResponse({"detail": f"I cannot read that: {exc}"}, status_code=422)

    @app.exception_handler(Exception)
    async def _on_unexpected_error(_req: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            {"detail": "Internal server error."},
            status_code=500,
            headers={**SECURITY_HEADERS, "Cache-Control": "no-store"},
        )

    @app.api_route("/", methods=["GET", "HEAD"])
    async def index() -> Response:
        resolved = resolve_static_file("index.html")
        if resolved is None:
            return JSONResponse({"detail": "Page not found."}, status_code=404)
        content, ctype = resolved
        # pyrefly: ignore[bad-instantiation]
        return Response(
            content=content,
            media_type=ctype,
            headers={"Cache-Control": "no-store"},
        )

    @app.api_route("/static/{file_path:path}", methods=["GET", "HEAD"])
    async def static_asset(file_path: str) -> Response:
        resolved = resolve_static_file(file_path)
        if resolved is None:
            return JSONResponse({"detail": "File not found."}, status_code=404)
        content, ctype = resolved
        # pyrefly: ignore[bad-instantiation]
        return Response(
            content=content,
            media_type=ctype,
            headers={"Cache-Control": "no-store"},
        )

    @app.api_route("/health", methods=["GET", "HEAD"])
    async def health() -> JSONResponse:
        return JSONResponse(handle_health(active_reader), headers={"Cache-Control": "no-store"})

    @app.post("/session")
    async def post_session(request: Request) -> JSONResponse:
        # Read raw bytes into RAM only — never use Starlette UploadFile disk spooling
        raw_body = await _read_stream_capped(request, MAX_BODY_BYTES)
        ctype = request.headers.get("content-type", "")
        direct_ip = request.client.host if request.client else "unknown"
        client_ip = extract_client_ip(request.headers, direct_ip)
        # Photo decoding and live vision reads block for seconds; keep the event loop free
        view = await run_in_threadpool(
            handle_session_start, ctype, raw_body, active_reader, client_ip
        )
        return JSONResponse(view, headers={"Cache-Control": "no-store"})

    @app.post("/session/{session_id}/confirm")
    async def post_confirm(session_id: str, request: Request) -> JSONResponse:
        raw_body = await _read_stream_capped(request, MAX_JSON_BYTES)
        view = await run_in_threadpool(handle_confirm, session_id, raw_body)
        return JSONResponse(view, headers={"Cache-Control": "no-store"})

    @app.post("/session/{session_id}/turn")
    async def post_turn(session_id: str, request: Request) -> JSONResponse:
        raw_body = await _read_stream_capped(request, MAX_JSON_BYTES)
        view = await run_in_threadpool(handle_turn, session_id, raw_body)
        return JSONResponse(view, headers={"Cache-Control": "no-store"})

    @app.get("/session/{session_id}/card")
    async def get_card(session_id: str) -> JSONResponse:
        view = await run_in_threadpool(handle_card, session_id)
        return JSONResponse(view, headers={"Cache-Control": "no-store"})

    return app


def main() -> None:
    _load_dotenv_if_available()
    host = default_host()
    port = int(os.getenv("PORT", "8000"))
    app_or_server = create_app()

    if FastAPI is not None and isinstance(app_or_server, FastAPI):
        try:
            import uvicorn

            uvicorn.run(app_or_server, host=host, port=port)
            return
        except ImportError:
            app_or_server = create_http_server(host=host, port=port)

    print(
        f"Ek Line listening on http://{host}:{app_or_server.server_port} "
        f"(reader={reader_name(app_or_server.reader)})"
    )
    try:
        app_or_server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app_or_server.server_close()


if __name__ == "__main__":
    main()
