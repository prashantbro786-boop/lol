"""Cartesia Sonic Text-to-Speech and voice directory service for ULTRON."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.config import get_cartesia_api_key, get_runtime_config

CARTESIA_BASE_URL = "https://api.cartesia.ai"
CARTESIA_API_VERSION = "2025-04-16"

# Curated fallback voices displayed when API key is not yet configured
CURATED_DEFAULT_VOICES: list[dict[str, str]] = [
    {
        "voice_id": "47c38ca4-5f35-497b-b1a3-415245fb35e1",
        "name": "Daniel - Modern Assistant",
        "language": "en",
        "description": "Clear, crisp male voice for digital assistants (Default ULTRON)",
    },
    {
        "voice_id": "ef191366-f52f-447a-a398-ed8c0f2943a1",
        "name": "Archie - Approachable Mate",
        "language": "en",
        "description": "Warm, conversational British male voice",
    },
    {
        "voice_id": "62ae83ad-4f6a-430b-af41-a9bede9286ca",
        "name": "Gemma - Decisive Agent",
        "language": "en",
        "description": "Confident, emotive British female voice",
    },
    {
        "voice_id": "86faee7e-bf54-4293-bd90-076138544609",
        "name": "Paige - Frontline Navigator",
        "language": "en",
        "description": "Calm, articulate conversational clarity",
    },
    {
        "voice_id": "db6b0ed5-d5d3-463d-ae85-518a07d3c2b4",
        "name": "Skylar - Friendly Guide",
        "language": "en",
        "description": "Approachable, natural conversational tone",
    },
]

MARKDOWN_NOISE_RE = re.compile(r"[`*_~#>]+")


def clean_text_for_speech(text: str) -> str:
    """Strip light markdown symbols so Cartesia reads responses naturally."""
    cleaned = MARKDOWN_NOISE_RE.sub("", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:4000]


def _cartesia_headers(api_key: str, json_body: bool = False) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Cartesia-Version": CARTESIA_API_VERSION,
    }
    if json_body:
        headers["Content-Type"] = "application/json"
    return headers


async def list_voices() -> dict[str, Any]:
    """Fetch available Cartesia voices via the backend API key."""
    api_key = get_cartesia_api_key()
    if not api_key:
        return {
            "configured": False,
            "voices": CURATED_DEFAULT_VOICES,
            "source": "curated_defaults",
        }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{CARTESIA_BASE_URL}/voices",
            headers=_cartesia_headers(api_key),
            params={"limit": 50},
        )

    if resp.status_code != 200:
        detail = _extract_error(resp)
        raise RuntimeError(f"Cartesia voices error ({resp.status_code}): {detail}")

    body = resp.json()
    raw_voices = body.get("data", []) if isinstance(body, dict) else body
    voices: list[dict[str, Any]] = []
    for v in raw_voices:
        vid = v.get("id") or ""
        if not vid:
            continue
        voices.append(
            {
                "voice_id": vid,
                "name": v.get("name", "Unnamed Voice"),
                "language": v.get("language", "en"),
                "description": (v.get("description") or "").strip(),
                "preview_url": v.get("preview_file_url", ""),
            }
        )

    return {
        "configured": True,
        "voices": voices or CURATED_DEFAULT_VOICES,
        "source": "cartesia_api",
    }


async def synthesize_speech(
    text: str,
    voice_id: str | None = None,
    model_id: str | None = None,
    speed: float | None = None,
    volume: float | None = None,
) -> bytes:
    """Convert text to MP3 audio bytes using Cartesia Sonic TTS API."""
    api_key = get_cartesia_api_key()
    if not api_key:
        raise ValueError("Cartesia API key is not configured. Add CARTESIA_API_KEY in Settings or .env.")

    spoken_text = clean_text_for_speech(text)
    if not spoken_text:
        raise ValueError("Cannot synthesize empty text.")

    cfg = get_runtime_config()
    target_voice = (voice_id or cfg["cartesia_voice_id"]).strip()
    target_model = (model_id or cfg["cartesia_model_id"]).strip() or "sonic-3"
    target_speed = cfg["cartesia_speed"] if speed is None else max(0.6, min(1.5, speed))
    target_volume = cfg["cartesia_volume"] if volume is None else max(0.5, min(2.0, volume))

    payload = {
        "model_id": target_model,
        "transcript": spoken_text,
        "voice": {
            "mode": "id",
            "id": target_voice,
        },
        "output_format": {
            "container": "mp3",
            "bit_rate": 128000,
            "sample_rate": 44100,
        },
        "generation_config": {
            "speed": round(target_speed, 2),
            "volume": round(target_volume, 2),
        },
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{CARTESIA_BASE_URL}/tts/bytes",
            headers=_cartesia_headers(api_key, json_body=True),
            json=payload,
        )

    if resp.status_code != 200:
        detail = _extract_error(resp)
        raise RuntimeError(f"Cartesia TTS error ({resp.status_code}): {detail}")

    return resp.content


async def test_cartesia_connection() -> dict[str, Any]:
    """Verify Cartesia API key connectivity without exposing secrets."""
    api_key = get_cartesia_api_key()
    if not api_key:
        return {"ok": False, "message": "Cartesia API key is not configured."}

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(
                f"{CARTESIA_BASE_URL}/voices",
                headers=_cartesia_headers(api_key),
                params={"limit": 50},
            )
        if resp.status_code == 200:
            body = resp.json()
            raw_voices = body.get("data", []) if isinstance(body, dict) else body
            return {"ok": True, "message": f"Connected to Cartesia ({len(raw_voices)} voices loaded)."}
        return {"ok": False, "message": f"Cartesia check failed ({resp.status_code}): {_extract_error(resp)}"}
    except Exception as exc:
        return {"ok": False, "message": f"Cartesia check failed: {exc}"}


def _extract_error(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            return str(body.get("error") or body.get("message") or body.get("detail") or body)
        return str(body)
    except Exception:
        return resp.text[:240] or "Unknown error"
