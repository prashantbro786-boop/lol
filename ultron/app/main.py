"""FastAPI backend for ULTRON AI Voice Assistant."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_session_cookie_value,
    is_auth_enabled,
    is_https_request,
    is_request_authenticated,
    require_auth,
    verify_passcode,
)
from app.config import (
    get_public_settings,
    get_runtime_config,
    update_settings,
)
from app.elevenlabs_service import (
    list_voices,
    synthesize_speech,
    test_elevenlabs_connection,
)
from app.gemini_service import (
    generate_reply,
    test_gemini_connection,
    transcribe_audio,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
MAX_AUDIO_BYTES = 15 * 1024 * 1024  # 15 MB upload cap for STT

app = FastAPI(
    title="ULTRON AI Voice Assistant",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url=None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self)"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob: data:; "
        "connect-src 'self';"
    )
    return response


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=40)
    personality: Literal["tactical", "concise", "analytical"] = "tactical"
    model: str | None = Field(default=None, max_length=80)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice_id: str | None = Field(default=None, max_length=80)
    model_id: str | None = Field(default=None, max_length=80)
    stability: float | None = Field(default=None, ge=0.0, le=1.0)
    similarity_boost: float | None = Field(default=None, ge=0.0, le=1.0)


class SettingsUpdateRequest(BaseModel):
    gemini_api_key: str | None = Field(default=None, max_length=256)
    elevenlabs_api_key: str | None = Field(default=None, max_length=256)
    clear_gemini_key: bool = False
    clear_elevenlabs_key: bool = False
    gemini_model: str | None = Field(default=None, max_length=80)
    elevenlabs_voice_id: str | None = Field(default=None, max_length=80)
    elevenlabs_model_id: str | None = Field(default=None, max_length=80)
    elevenlabs_stability: float | None = Field(default=None, ge=0.0, le=1.0)
    elevenlabs_similarity_boost: float | None = Field(default=None, ge=0.0, le=1.0)


class TestConnectionRequest(BaseModel):
    provider: Literal["all", "gemini", "elevenlabs"] = "all"


class AuthLoginRequest(BaseModel):
    passcode: str = Field(..., min_length=1, max_length=256)


@app.get("/api/health")
async def health_check() -> dict[str, object]:
    return {
        "status": "online",
        "service": "ULTRON",
        "auth_required": is_auth_enabled(),
    }


@app.get("/api/auth/status")
async def auth_status_endpoint(request: Request) -> JSONResponse:
    return JSONResponse(
        content={
            "auth_required": is_auth_enabled(),
            "authenticated": is_request_authenticated(request),
        },
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/auth/login")
async def auth_login_endpoint(payload: AuthLoginRequest, request: Request) -> JSONResponse:
    if not is_auth_enabled():
        return JSONResponse(content={"authenticated": True, "auth_required": False})
    if not verify_passcode(payload.passcode):
        raise HTTPException(status_code=401, detail="Invalid ULTRON access passcode.")

    response = JSONResponse(
        content={"authenticated": True, "auth_required": True},
        headers={"Cache-Control": "no-store"},
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_cookie_value(),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        path="/",
    )
    return response


@app.post("/api/auth/logout")
async def auth_logout_endpoint() -> JSONResponse:
    response = JSONResponse(content={"authenticated": False}, headers={"Cache-Control": "no-store"})
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return response


@app.post("/api/chat", dependencies=[Depends(require_auth)])
async def chat_endpoint(payload: ChatRequest) -> dict[str, object]:
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    history_dicts = [{"role": m.role, "content": m.content} for m in payload.history]
    try:
        result = await generate_reply(
            message=message,
            history=history_dicts,
            personality=payload.personality,
            model_override=payload.model,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini request failed: {exc}") from exc


@app.post("/api/stt", dependencies=[Depends(require_auth)])
async def speech_to_text_endpoint(audio: UploadFile = File(...)) -> dict[str, str]:
    raw_bytes = await audio.read()
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording exceeds 15 MB limit.")
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty audio payload.")

    try:
        transcript = await transcribe_audio(raw_bytes, audio.content_type or "audio/webm")
        return {"text": transcript}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Speech transcription failed: {exc}") from exc


@app.get("/api/voices", dependencies=[Depends(require_auth)])
async def voices_endpoint() -> dict[str, object]:
    try:
        data = await list_voices()
        cfg = get_runtime_config()
        data["selected_voice_id"] = cfg["elevenlabs_voice_id"]
        return data
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/tts", dependencies=[Depends(require_auth)])
async def tts_endpoint(payload: TTSRequest) -> Response:
    try:
        audio_bytes = await synthesize_speech(
            text=payload.text,
            voice_id=payload.voice_id,
            model_id=payload.model_id,
            stability=payload.stability,
            similarity_boost=payload.similarity_boost,
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Cache-Control": "no-store"},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"ElevenLabs TTS failed: {exc}") from exc


@app.get("/api/settings", dependencies=[Depends(require_auth)])
async def get_settings_endpoint() -> JSONResponse:
    return JSONResponse(
        content=get_public_settings(),
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/settings", dependencies=[Depends(require_auth)])
async def update_settings_endpoint(payload: SettingsUpdateRequest) -> JSONResponse:
    try:
        updated = update_settings(payload.model_dump())
        return JSONResponse(content=updated, headers={"Cache-Control": "no-store"})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/settings/test", dependencies=[Depends(require_auth)])
async def test_settings_endpoint(payload: TestConnectionRequest) -> dict[str, object]:
    results: dict[str, object] = {}
    if payload.provider in ("all", "gemini"):
        results["gemini"] = await test_gemini_connection()
    if payload.provider in ("all", "elevenlabs"):
        results["elevenlabs"] = await test_elevenlabs_connection()
    return results


@app.get("/manifest.webmanifest")
async def manifest_endpoint() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "manifest.webmanifest",
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
async def service_worker_endpoint() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache",
        },
    )


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index_endpoint() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")
