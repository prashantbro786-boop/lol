"""Secure configuration and environment management for ULTRON."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv, set_key

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

# Load .env on module import if it exists
load_dotenv(dotenv_path=ENV_PATH, override=False)

PLACEHOLDER_VALUES = {
    "",
    "your_gemini_api_key_here",
    "your_elevenlabs_api_key_here",
    "changeme",
}

DEFAULT_GEMINI_MODELS = [
    {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite (Ultra Fast & Reliable)"},
    {"id": "gemini-3.8-flash", "label": "Gemini 3.8 Flash (Balanced)"},
    {"id": "gemini-3.7-flash", "label": "Gemini 3.7 Flash"},
    {"id": "gemini-4-neon", "label": "Gemini 4 Neon (Next-Gen)"},
    {"id": "gemini-4-argon", "label": "Gemini 4 Argon (Reasoning)"},
]

DEFAULT_ELEVENLABS_MODELS = [
    {"id": "eleven_flash_v2_5", "label": "Eleven Flash v2.5 (Ultra Low Latency)"},
    {"id": "eleven_turbo_v2_5", "label": "Eleven Turbo v2.5 (Balanced)"},
    {"id": "eleven_multilingual_v2", "label": "Eleven Multilingual v2 (Expressive)"},
]

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{2,80}$")


def is_real_key(value: str | None) -> bool:
    """Return True if value looks like an actual non-placeholder API key."""
    if not value:
        return False
    cleaned = value.strip()
    return cleaned not in PLACEHOLDER_VALUES and len(cleaned) >= 8


def mask_key(value: str | None) -> str:
    """Return a safe masked hint without exposing key material."""
    if not is_real_key(value):
        return ""
    cleaned = value.strip()
    if len(cleaned) <= 8:
        return "••••••••"
    return f"••••••••{cleaned[-4:]}"


def _parse_float(raw: str | None, default: float, min_val: float = 0.0, max_val: float = 1.0) -> float:
    try:
        val = float(raw) if raw is not None else default
    except (TypeError, ValueError):
        return default
    return max(min_val, min(max_val, val))


def get_env_str(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def get_gemini_api_key() -> str:
    val = get_env_str("GEMINI_API_KEY")
    return val if is_real_key(val) else ""


def get_elevenlabs_api_key() -> str:
    val = get_env_str("ELEVENLABS_API_KEY")
    return val if is_real_key(val) else ""


def get_runtime_config() -> dict[str, Any]:
    """Internal server-side runtime configuration (never serialize raw keys to clients)."""
    return {
        "gemini_model": get_env_str("GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite",
        "elevenlabs_voice_id": get_env_str("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb") or "JBFqnCBsd6RMkjVDRZzb",
        "elevenlabs_model_id": get_env_str("ELEVENLABS_MODEL_ID", "eleven_flash_v2_5") or "eleven_flash_v2_5",
        "elevenlabs_stability": _parse_float(os.environ.get("ELEVENLABS_STABILITY"), 0.5),
        "elevenlabs_similarity_boost": _parse_float(os.environ.get("ELEVENLABS_SIMILARITY_BOOST"), 0.75),
    }


def get_public_settings() -> dict[str, Any]:
    """Return safe configuration metadata for the frontend Settings view."""
    gemini_key = get_env_str("GEMINI_API_KEY")
    eleven_key = get_env_str("ELEVENLABS_API_KEY")
    cfg = get_runtime_config()

    return {
        "gemini_configured": is_real_key(gemini_key),
        "gemini_key_hint": mask_key(gemini_key),
        "elevenlabs_configured": is_real_key(eleven_key),
        "elevenlabs_key_hint": mask_key(eleven_key),
        "gemini_model": cfg["gemini_model"],
        "elevenlabs_voice_id": cfg["elevenlabs_voice_id"],
        "elevenlabs_model_id": cfg["elevenlabs_model_id"],
        "elevenlabs_stability": cfg["elevenlabs_stability"],
        "elevenlabs_similarity_boost": cfg["elevenlabs_similarity_boost"],
        "available_gemini_models": DEFAULT_GEMINI_MODELS,
        "available_elevenlabs_models": DEFAULT_ELEVENLABS_MODELS,
    }


def _sanitize_single_line(value: str) -> str:
    """Strip CR/LF and whitespace to prevent .env injection."""
    return value.replace("\r", "").replace("\n", "").strip()


def _persist_env_var(key: str, value: str) -> None:
    os.environ[key] = value
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    set_key(str(ENV_PATH), key, value, quote_mode="never")


def update_settings(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and persist updated configuration values on the backend."""
    if payload.get("clear_gemini_key"):
        _persist_env_var("GEMINI_API_KEY", "")
    elif isinstance(payload.get("gemini_api_key"), str) and payload["gemini_api_key"].strip():
        clean_key = _sanitize_single_line(payload["gemini_api_key"])
        if len(clean_key) < 8:
            raise ValueError("Gemini API key appears too short.")
        _persist_env_var("GEMINI_API_KEY", clean_key)

    if payload.get("clear_elevenlabs_key"):
        _persist_env_var("ELEVENLABS_API_KEY", "")
    elif isinstance(payload.get("elevenlabs_api_key"), str) and payload["elevenlabs_api_key"].strip():
        clean_key = _sanitize_single_line(payload["elevenlabs_api_key"])
        if len(clean_key) < 8:
            raise ValueError("ElevenLabs API key appears too short.")
        _persist_env_var("ELEVENLABS_API_KEY", clean_key)

    for field, env_key in (
        ("gemini_model", "GEMINI_MODEL"),
        ("elevenlabs_voice_id", "ELEVENLABS_VOICE_ID"),
        ("elevenlabs_model_id", "ELEVENLABS_MODEL_ID"),
    ):
        val = payload.get(field)
        if isinstance(val, str) and val.strip():
            clean_val = _sanitize_single_line(val)
            if not SAFE_ID_RE.match(clean_val):
                raise ValueError(f"Invalid identifier format for {field}.")
            _persist_env_var(env_key, clean_val)

    if payload.get("elevenlabs_stability") is not None:
        stability = _parse_float(str(payload["elevenlabs_stability"]), 0.5)
        _persist_env_var("ELEVENLABS_STABILITY", f"{stability:.2f}")

    if payload.get("elevenlabs_similarity_boost") is not None:
        similarity = _parse_float(str(payload["elevenlabs_similarity_boost"]), 0.75)
        _persist_env_var("ELEVENLABS_SIMILARITY_BOOST", f"{similarity:.2f}")

    return get_public_settings()
