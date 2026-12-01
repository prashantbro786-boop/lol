"""ElevenLabs Text-to-Speech and voice directory service for ULTRON."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.config import get_elevenlabs_api_key, get_runtime_config

ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1"

# Curated fallback voices displayed when API key is not yet configured
CURATED_DEFAULT_VOICES: list[dict[str, str]] = [
    {
        "voice_id": "JBFqnCBsd6RMkjVDRZzb",
        "name": "George",
        "category": "premade",
        "description": "Warm, resonant British baritone (Default ULTRON)",
    },
    {
        "voice_id": "onwK4e9ZLuTAKqWW03F9",
        "name": "Daniel",
        "category": "premade",
        "description": "Authoritative, composed British presenter",
    },
    {
        "voice_id": "nPczCjzI2devNBz1zQrb",
        "name": "Brian",
        "category": "premade",
        "description": "Deep, calm, reassuring American voice",
    },
    {
        "voice_id": "21m00Tcm4TlvDq8ikWAM",
        "name": "Rachel",
        "category": "premade",
        "description": "Clear, calm, articulate conversational voice",
    },
    {
        "voice_id": "EXAVITQu4vr4xnSDxMaL",
        "name": "Sarah",
        "category": "premade",
        "description": "Soft, poised, crisp studio clarity",
    },
]

MARKDOWN_NOISE_RE = re.compile(r"[`*_~#>]+")


def clean_text_for_speech(text: str) -> str:
    """Strip light markdown symbols so ElevenLabs reads responses naturally."""
    cleaned = MARKDOWN_NOISE_RE.sub("", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:4000]


async def list_voices() -> dict[str, Any]:
    """Fetch available ElevenLabs voices via the backend API key."""
    api_key = get_elevenlabs_api_key()
    if not api_key:
        return {
            "configured": False,
            "voices": CURATED_DEFAULT_VOICES,
            "source": "curated_defaults",
        }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{ELEVENLABS_BASE_URL}/voices",
            headers={"xi-api-key": api_key, "Accept": "application/json"},
        )

    if resp.status_code != 200:
        detail = _extract_error(resp)
        raise RuntimeError(f"ElevenLabs voices error ({resp.status_code}): {detail}")

    data = resp.json()
    voices: list[dict[str, Any]] = []
    for v in data.get("voices", []):
        labels = v.get("labels") or {}
        desc_parts = [labels.get("accent"), labels.get("tone"), labels.get("description")]
        desc = ", ".join(p for p in desc_parts if p) or v.get("category", "voice")
        voices.append(
            {
                "voice_id": v.get("voice_id", ""),
                "name": v.get("name", "Unnamed Voice"),
                "category": v.get("category", "premade"),
                "description": desc,
                "preview_url": v.get("preview_url", ""),
            }
        )

    return {
        "configured": True,
        "voices": voices or CURATED_DEFAULT_VOICES,
        "source": "elevenlabs_api",
    }


async def synthesize_speech(
    text: str,
    voice_id: str | None = None,
    model_id: str | None = None,
    stability: float | None = None,
    similarity_boost: float | None = None,
) -> bytes:
    """Convert text to MP3 audio bytes using ElevenLabs TTS API."""
    api_key = get_elevenlabs_api_key()
    if not api_key:
        raise ValueError("ElevenLabs API key is not configured. Add ELEVENLABS_API_KEY in Settings or .env.")

    spoken_text = clean_text_for_speech(text)
    if not spoken_text:
        raise ValueError("Cannot synthesize empty text.")

    cfg = get_runtime_config()
    target_voice = (voice_id or cfg["elevenlabs_voice_id"]).strip()
    target_model = (model_id or cfg["elevenlabs_model_id"]).strip()
    target_stability = cfg["elevenlabs_stability"] if stability is None else max(0.0, min(1.0, stability))
    target_similarity = (
        cfg["elevenlabs_similarity_boost"]
        if similarity_boost is None
        else max(0.0, min(1.0, similarity_boost))
    )

    payload = {
        "text": spoken_text,
        "model_id": target_model,
        "voice_settings": {
            "stability": target_stability,
            "similarity_boost": target_similarity,
            "use_speaker_boost": True,
        },
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{ELEVENLABS_BASE_URL}/text-to-speech/{target_voice}",
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json=payload,
        )

    if resp.status_code != 200:
        detail = _extract_error(resp)
        raise RuntimeError(f"ElevenLabs TTS error ({resp.status_code}): {detail}")

    return resp.content


async def test_elevenlabs_connection() -> dict[str, Any]:
    """Verify ElevenLabs API key connectivity without exposing secrets."""
    api_key = get_elevenlabs_api_key()
    if not api_key:
        return {"ok": False, "message": "ElevenLabs API key is not configured."}

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(
                f"{ELEVENLABS_BASE_URL}/voices",
                headers={"xi-api-key": api_key, "Accept": "application/json"},
            )
        if resp.status_code == 200:
            count = len(resp.json().get("voices", []))
            return {"ok": True, "message": f"Connected to ElevenLabs ({count} voices available)."}
        return {"ok": False, "message": f"ElevenLabs check failed ({resp.status_code}): {_extract_error(resp)}"}
    except Exception as exc:
        return {"ok": False, "message": f"ElevenLabs check failed: {exc}"}


def _extract_error(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        detail = body.get("detail")
        if isinstance(detail, dict):
            return detail.get("message") or str(detail)
        if detail:
            return str(detail)
        return str(body)
    except Exception:
        return resp.text[:240] or "Unknown error"
