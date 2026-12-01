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
    "your_cartesia_api_key_here",
    "changeme",
}

DEFAULT_GEMINI_MODELS = [
    {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite (Ultra Fast & Reliable)"},
    {"id": "gemini-3.8-flash", "label": "Gemini 3.8 Flash (Balanced)"},
    {"id": "gemini-3.7-flash", "label": "Gemini 3.7 Flash"},
    {"id": "gemini-4-neon", "label": "Gemini 4 Neon (Next-Gen)"},
    {"id": "gemini-4-argon", "label": "Gemini 4 Argon (Reasoning)"},
]

DEFAULT_CARTESIA_MODELS = [
    {"id": "sonic-3", "label": "Cartesia Sonic 3 (Ultra Fast & Realistic)"},
    {"id": "sonic-latest", "label": "Cartesia Sonic Latest"},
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


def _parse_float(raw: str | None, default: float, min_val: float = 0.0, max_val: float = 2.0) -> float:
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


def get_cartesia_api_key() -> str:
    val = get_env_str("CARTESIA_API_KEY")
    return val if is_real_key(val) else ""


def get_runtime_config() -> dict[str, Any]:
    """Internal server-side runtime configuration (never serialize raw keys to clients)."""
    return {
        "gemini_model": get_env_str("GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite",
        "cartesia_voice_id": get_env_str("CARTESIA_VOICE_ID", "47c38ca4-5f35-497b-b1a3-415245fb35e1")
        or "47c38ca4-5f35-497b-b1a3-415245fb35e1",
        "cartesia_model_id": get_env_str("CARTESIA_MODEL_ID", "sonic-3") or "sonic-3",
        "cartesia_speed": _parse_float(os.environ.get("CARTESIA_SPEED"), 1.0, 0.6, 1.5),
        "cartesia_volume": _parse_float(os.environ.get("CARTESIA_VOLUME"), 1.0, 0.5, 2.0),
    }


def get_public_settings() -> dict[str, Any]:
    """Return safe configuration metadata for the frontend Settings view."""
    gemini_key = get_env_str("GEMINI_API_KEY")
    cartesia_key = get_env_str("CARTESIA_API_KEY")
    cfg = get_runtime_config()

    return {
        "gemini_configured": is_real_key(gemini_key),
        "gemini_key_hint": mask_key(gemini_key),
        "cartesia_configured": is_real_key(cartesia_key),
        "cartesia_key_hint": mask_key(cartesia_key),
        "gemini_model": cfg["gemini_model"],
        "cartesia_voice_id": cfg["cartesia_voice_id"],
        "cartesia_model_id": cfg["cartesia_model_id"],
        "cartesia_speed": cfg["cartesia_speed"],
        "cartesia_volume": cfg["cartesia_volume"],
        "available_gemini_models": DEFAULT_GEMINI_MODELS,
        "available_cartesia_models": DEFAULT_CARTESIA_MODELS,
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

    if payload.get("clear_cartesia_key"):
        _persist_env_var("CARTESIA_API_KEY", "")
    elif isinstance(payload.get("cartesia_api_key"), str) and payload["cartesia_api_key"].strip():
        clean_key = _sanitize_single_line(payload["cartesia_api_key"])
        if len(clean_key) < 8:
            raise ValueError("Cartesia API key appears too short.")
        _persist_env_var("CARTESIA_API_KEY", clean_key)

    for field, env_key in (
        ("gemini_model", "GEMINI_MODEL"),
        ("cartesia_voice_id", "CARTESIA_VOICE_ID"),
        ("cartesia_model_id", "CARTESIA_MODEL_ID"),
    ):
        val = payload.get(field)
        if isinstance(val, str) and val.strip():
            clean_val = _sanitize_single_line(val)
            if not SAFE_ID_RE.match(clean_val):
                raise ValueError(f"Invalid identifier format for {field}.")
            _persist_env_var(env_key, clean_val)

    if payload.get("cartesia_speed") is not None:
        speed = _parse_float(str(payload["cartesia_speed"]), 1.0, 0.6, 1.5)
        _persist_env_var("CARTESIA_SPEED", f"{speed:.2f}")

    if payload.get("cartesia_volume") is not None:
        volume = _parse_float(str(payload["cartesia_volume"]), 1.0, 0.5, 2.0)
        _persist_env_var("CARTESIA_VOLUME", f"{volume:.2f}")

    return get_public_settings()
