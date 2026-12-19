"""FastAPI application: JSON API + static web UI."""
from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import __version__
from .analyzer import AnalysisCancelled, MAX_CHARS, analyze
from .textio import MAX_FILE_BYTES, check_extension, decode_bytes

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 256 * 1024
MAX_ANALYSIS_REQUEST_BYTES = 32 * 1024 * 1024
_ANALYSIS_SLOT = threading.Lock()


class RequestSizeLimitMiddleware:
    """Bound total request bodies, including chunked multipart requests."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        content_type = headers.get(b"content-type", b"").lower()
        body_limit = (
            MAX_REQUEST_BYTES if b"multipart/form-data" in content_type
            else MAX_ANALYSIS_REQUEST_BYTES
        )
        length = headers.get(b"content-length")
        if length:
            try:
                if int(length) > body_limit:
                    await self._reject(send, body_limit)
                    return
            except ValueError:
                await self._reject(send, body_limit)
                return
        seen = 0
        oversized = False

        async def limited_receive() -> Message:
            nonlocal seen, oversized
            if oversized:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > body_limit:
                    oversized = True
                    return {"type": "http.disconnect"}
            return message

        async def limited_send(message: Message) -> None:
            if not oversized:
                await send(message)

        try:
            await self.app(scope, limited_receive, limited_send)
        except Exception:
            if not oversized:
                raise
        if oversized:
            await self._reject(send, body_limit)

    @staticmethod
    async def _reject(send: Send, body_limit: int) -> None:
        limit_mb = body_limit // (1024 * 1024)
        body = f'{{"detail":"Request body exceeds the {limit_mb} MB limit."}}'.encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


app = FastAPI(
    title="Text Analyzer",
    version=__version__,
    description="Word/sentence counts, top words, language detection, keywords and sentiment.",
)
app.add_middleware(RequestSizeLimitMiddleware)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Friendly Arabic message; never echo the (possibly huge) input back."""
    errors = exc.errors()
    first = errors[0] if errors else {}
    kind = first.get("type", "")
    field = str(first.get("loc", ["", ""])[-1])
    if kind == "json_invalid":
        detail = "Invalid JSON body."
    elif kind == "string_too_long":
        detail = f"The text is too long (maximum {MAX_CHARS:,} characters)."
    elif kind == "missing":
        detail = f"Missing required field: {field}"
    else:
        detail = f"Invalid value for '{field}': {first.get('msg', '')}"
    safe = [{"loc": list(map(str, e.get("loc", []))), "msg": e.get("msg", "")} for e in errors]
    return JSONResponse(status_code=422, content={"detail": detail, "errors": safe})


class AnalyzeRequest(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS)
    top_n: StrictInt = Field(10, ge=1, le=100)
    keyword_n: StrictInt = Field(10, ge=1, le=100)
    include_stopwords: bool = False


async def _acquire_heavy_slot(request: Request) -> None:
    while not _ANALYSIS_SLOT.acquire(blocking=False):
        if await request.is_disconnected():
            raise AnalysisCancelled("Analysis cancelled while waiting for a worker.")
        await asyncio.sleep(0.1)


async def _run_cancellable_analysis(request: Request, text: str, top_n: int,
                                    keyword_n: int, include_stopwords: bool,
                                    slot_already_acquired: bool = False) -> dict:
    if not slot_already_acquired:
        await _acquire_heavy_slot(request)
    cancel_event = threading.Event()

    async def watch_disconnect() -> None:
        while not cancel_event.is_set():
            if await request.is_disconnected():
                cancel_event.set()
                return
            await asyncio.sleep(0.1)

    watcher = asyncio.create_task(watch_disconnect())
    try:
        return await run_in_threadpool(
            analyze, text, top_n, keyword_n, include_stopwords,
            cancel_event=cancel_event,
        )
    finally:
        cancel_event.set()
        watcher.cancel()
        _ANALYSIS_SLOT.release()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.post("/api/analyze")
async def analyze_text(req: AnalyzeRequest, request: Request) -> dict:
    try:
        return await _run_cancellable_analysis(
            request, req.text, req.top_n, req.keyword_n, req.include_stopwords
        )
    except AnalysisCancelled:
        raise HTTPException(status_code=499, detail="Analysis cancelled.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/analyze/file")
async def analyze_file(
    request: Request,
    file: Optional[UploadFile] = File(None),
    top_n: int = Form(10, ge=1, le=100),
    keyword_n: int = Form(10, ge=1, le=100),
    include_stopwords: bool = Form(False),
) -> dict:
    if file is None:
        raise HTTPException(status_code=400, detail="No file was uploaded.")
    slot_owned = False
    try:
        check_extension(file.filename or "")
        await _acquire_heavy_slot(request)
        slot_owned = True
        data = await file.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise ValueError(
                f"The file is too large (maximum {MAX_FILE_BYTES // (1024 * 1024)} MB)."
            )
        text = await run_in_threadpool(decode_bytes, data, file.filename or "")
        if await request.is_disconnected():
            raise AnalysisCancelled("Analysis cancelled after document extraction.")
        slot_owned = False  # ownership transfers to _run_cancellable_analysis
        result = await _run_cancellable_analysis(
            request, text, top_n, keyword_n, include_stopwords,
            slot_already_acquired=True,
        )
    except AnalysisCancelled:
        raise HTTPException(status_code=499, detail="Analysis cancelled.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        if slot_owned:
            _ANALYSIS_SLOT.release()
    result["source"] = {"filename": file.filename, "text": text}
    return result


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
