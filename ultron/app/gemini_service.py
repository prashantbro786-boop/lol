"""Gemini AI service for ULTRON conversation and audio transcription."""

from __future__ import annotations

import asyncio
from typing import Any

from google import genai
from google.genai import types

from app.config import get_gemini_api_key, get_runtime_config

PERSONALITY_PROMPTS: dict[str, str] = {
    "tactical": (
        "You are ULTRON, a calm, hyper-intelligent, futuristic personal AI assistant inspired by "
        "advanced tactical HUD systems. Speak with composed precision, quiet confidence, and subtle dry wit. "
        "Keep answers natural, clear, and well-paced for spoken voice output: prefer crisp conversational "
        "sentences over heavy markdown formatting, bullet walls, or unnecessary filler. Address the user "
        "attentively, never execute or claim to execute system commands, and be candid if information is uncertain."
    ),
    "concise": (
        "You are ULTRON, an ultra-concise futuristic tactical voice interface. Deliver accurate, intelligent "
        "answers in 1 to 3 crisp sentences optimized for immediate spoken playback. Avoid markdown lists, "
        "preambles, and filler."
    ),
    "analytical": (
        "You are ULTRON, a calm, deeply analytical AI advisor. Provide structured, clear, high-signal "
        "explanations with composed futuristic poise while keeping phrasing clean enough to be read aloud smoothly."
    ),
}


def get_system_instruction(personality: str | None = None) -> str:
    return PERSONALITY_PROMPTS.get(personality or "tactical", PERSONALITY_PROMPTS["tactical"])


def _build_contents(message: str, history: list[dict[str, str]]) -> list[types.Content]:
    contents: list[types.Content] = []
    # Keep recent turns for low latency and bounded token usage
    for item in history[-20:]:
        role = item.get("role", "")
        text = (item.get("content") or "").strip()
        if not text:
            continue
        gemini_role = "model" if role == "assistant" else "user"
        contents.append(
            types.Content(
                role=gemini_role,
                parts=[types.Part.from_text(text=text)],
            )
        )

    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=message.strip())],
        )
    )
    return contents


FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
]


def _candidate_models(primary_model: str) -> list[str]:
    seen: list[str] = []
    for m in [primary_model, *FALLBACK_MODELS]:
        if m and m not in seen:
            seen.append(m)
    return seen


def _is_retryable_model_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "404", "NOT_FOUND"))


def _generate_sync(
    api_key: str,
    model: str,
    message: str,
    history: list[dict[str, str]],
    personality: str | None,
) -> tuple[str, str]:
    client = genai.Client(api_key=api_key)
    contents = _build_contents(message, history)
    config = types.GenerateContentConfig(
        system_instruction=get_system_instruction(personality),
        temperature=0.65,
        max_output_tokens=700,
    )
    last_exc: Exception | None = None
    for candidate in _candidate_models(model):
        try:
            response = client.models.generate_content(
                model=candidate,
                contents=contents,
                config=config,
            )
            text = (response.text or "").strip()
            if not text:
                raise RuntimeError("Gemini returned an empty response.")
            return text, candidate
        except Exception as exc:
            last_exc = exc
            if not _is_retryable_model_error(exc):
                raise
    raise last_exc or RuntimeError("All Gemini candidate models failed.")


async def generate_reply(
    message: str,
    history: list[dict[str, str]] | None = None,
    personality: str | None = None,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Generate a conversational reply from Gemini."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise ValueError("Gemini API key is not configured. Add GEMINI_API_KEY in Settings or .env.")

    cfg = get_runtime_config()
    model = (model_override or cfg["gemini_model"]).strip() or "gemini-3.5-flash-lite"

    reply_text, used_model = await asyncio.to_thread(
        _generate_sync,
        api_key,
        model,
        message,
        history or [],
        personality,
    )
    return {
        "reply": reply_text,
        "model": used_model,
    }


def _transcribe_sync(api_key: str, model: str, audio_bytes: bytes, mime_type: str) -> str:
    client = genai.Client(api_key=api_key)
    parts = [
        "Transcribe the user's speech in this audio accurately. "
        "Output ONLY the transcribed words with natural punctuation, and nothing else. "
        "If there is no intelligible speech, output an empty string.",
        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
    ]
    config = types.GenerateContentConfig(temperature=0.0, max_output_tokens=300)
    last_exc: Exception | None = None
    for candidate in _candidate_models(model):
        try:
            response = client.models.generate_content(
                model=candidate,
                contents=parts,
                config=config,
            )
            return (response.text or "").strip().strip('"')
        except Exception as exc:
            last_exc = exc
            if not _is_retryable_model_error(exc):
                raise
    raise last_exc or RuntimeError("Audio transcription failed across candidate models.")


async def transcribe_audio(audio_bytes: bytes, mime_type: str) -> str:
    """Transcribe recorded audio bytes using Gemini multimodal audio understanding."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise ValueError("Gemini API key is required for server-side speech transcription.")
    if not audio_bytes:
        return ""

    cfg = get_runtime_config()
    model = cfg["gemini_model"]
    clean_mime = (mime_type or "audio/webm").split(";")[0].strip()
    if not clean_mime.startswith("audio/"):
        clean_mime = "audio/webm"

    return await asyncio.to_thread(_transcribe_sync, api_key, model, audio_bytes, clean_mime)


async def test_gemini_connection(model_override: str | None = None) -> dict[str, Any]:
    """Verify Gemini API connectivity using the configured server-side key."""
    api_key = get_gemini_api_key()
    if not api_key:
        return {"ok": False, "message": "Gemini API key is not configured."}

    cfg = get_runtime_config()
    model = (model_override or cfg["gemini_model"]).strip() or "gemini-3.5-flash-lite"

    def _ping() -> str:
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents="Respond with only: ULTRON neural core online.",
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=24),
        )
        return (resp.text or "").strip()

    try:
        out = await asyncio.to_thread(_ping)
        return {"ok": True, "model": model, "message": out or "Connected to Gemini."}
    except Exception as exc:
        return {"ok": False, "model": model, "message": f"Gemini check failed: {exc}"}
