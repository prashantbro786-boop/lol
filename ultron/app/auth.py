"""Optional access-passcode authentication for securing remote ULTRON deployments."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time

from fastapi import HTTPException, Request

SESSION_COOKIE_NAME = "ultron_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 14  # 14 days

# Per-process fallback signing key when ULTRON_SESSION_SECRET is not explicitly provided
_EPHEMERAL_SECRET = secrets.token_hex(32)


def get_access_token() -> str:
    """Return the configured ULTRON access token/passcode, or empty if auth is disabled."""
    return os.environ.get("ULTRON_ACCESS_TOKEN", "").strip()


def is_auth_enabled() -> bool:
    return len(get_access_token()) > 0


def _signing_key() -> bytes:
    explicit = os.environ.get("ULTRON_SESSION_SECRET", "").strip()
    base = explicit or f"{get_access_token()}:{_EPHEMERAL_SECRET}"
    return hashlib.sha256(base.encode("utf-8")).digest()


def verify_passcode(candidate: str) -> bool:
    expected = get_access_token()
    if not expected:
        return True
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))


def create_session_cookie_value() -> str:
    expires_at = int(time.time()) + SESSION_TTL_SECONDS
    payload = f"ultron:{expires_at}"
    sig = hmac.new(_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_session_cookie(cookie_value: str | None) -> bool:
    if not cookie_value:
        return False
    parts = cookie_value.split(":")
    if len(parts) != 3 or parts[0] != "ultron":
        return False
    payload = f"{parts[0]}:{parts[1]}"
    expected_sig = hmac.new(_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(parts[2], expected_sig):
        return False
    try:
        expires_at = int(parts[1])
    except ValueError:
        return False
    return expires_at > int(time.time())


def is_request_authenticated(request: Request) -> bool:
    if not is_auth_enabled():
        return True
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME)
    if verify_session_cookie(cookie_val):
        return True
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if verify_passcode(token):
            return True
    return False


def require_auth(request: Request) -> None:
    if not is_request_authenticated(request):
        raise HTTPException(status_code=401, detail="Authentication required. Enter your ULTRON access passcode.")


def is_https_request(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return forwarded == "https" or request.url.scheme == "https"
