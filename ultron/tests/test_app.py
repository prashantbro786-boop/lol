"""Automated test suite for ULTRON backend, security boundaries, and PWA assets."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app import config
from app.cartesia_service import clean_text_for_speech
from app.main import app


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate .env file writes and environment variables per test."""
    env_file = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_PATH", env_file)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CARTESIA_API_KEY", raising=False)
    monkeypatch.delenv("ULTRON_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "47c38ca4-5f35-497b-b1a3-415245fb35e1")
    return env_file


@pytest.fixture()
def client(isolated_env: Path) -> TestClient:
    return TestClient(app)


def test_pwa_and_static_assets_served(client: TestClient):
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "ULTRON" in res_index.text
    assert res_index.headers.get("X-Frame-Options") == "DENY"
    assert res_index.headers.get("X-Content-Type-Options") == "nosniff"
    assert "Content-Security-Policy" in res_index.headers

    res_manifest = client.get("/manifest.webmanifest")
    assert res_manifest.status_code == 200
    assert res_manifest.json()["short_name"] == "ULTRON"

    res_sw = client.get("/sw.js")
    assert res_sw.status_code == 200
    assert res_sw.headers.get("Service-Worker-Allowed") == "/"

    for asset in (
        "/static/css/styles.css",
        "/static/js/app.js",
        "/static/js/visualizer.js",
        "/static/icons/icon-192.png",
        "/static/icons/icon-512.png",
        "/static/icons/apple-touch-icon.png",
    ):
        r = client.get(asset)
        assert r.status_code == 200, f"Missing asset {asset}"


def test_no_secret_exposure_in_frontend_or_settings(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    secret_gemini = "AIzaSySecretTestGeminiKey9876"
    secret_cartesia = "sk_car_secret_test_key_5432"
    monkeypatch.setenv("GEMINI_API_KEY", secret_gemini)
    monkeypatch.setenv("CARTESIA_API_KEY", secret_cartesia)

    res = client.get("/api/settings")
    assert res.status_code == 200
    body = res.json()
    assert body["gemini_configured"] is True
    assert body["cartesia_configured"] is True
    assert body["gemini_key_hint"] == "••••••••9876"
    assert body["cartesia_key_hint"] == "••••••••5432"
    assert secret_gemini not in res.text
    assert secret_cartesia not in res.text

    # Ensure frontend JavaScript never contains raw API keys or unsafe innerHTML sinks
    js_dir = Path(__file__).resolve().parent.parent / "static" / "js"
    for js_file in js_dir.glob("*.js"):
        content = js_file.read_text(encoding="utf-8")
        assert "innerHTML" not in content
        assert "AIza" not in content
        assert "sk_car_" not in content


def test_settings_update_persists_safely(client: TestClient, isolated_env: Path):
    res = client.post(
        "/api/settings",
        json={
            "gemini_api_key": "test-gemini-key-1234\nINJECTED=bad",
            "cartesia_api_key": "sk_car_test_key_5678",
            "gemini_model": "gemini-3.8-flash",
            "cartesia_speed": 1.15,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["gemini_configured"] is True
    assert data["cartesia_configured"] is True
    assert data["gemini_model"] == "gemini-3.8-flash"
    assert data["cartesia_speed"] == 1.15
    # Newlines stripped to prevent .env line injection
    env_text = isolated_env.read_text(encoding="utf-8")
    assert "\nINJECTED=bad" not in env_text


def test_chat_requires_key_and_handles_gemini_reply(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Without key -> clean 400
    res_missing = client.post("/api/chat", json={"message": "Hello ULTRON"})
    assert res_missing.status_code == 400
    assert "GEMINI_API_KEY" in res_missing.json()["detail"]

    # With key + mocked Gemini SDK call
    monkeypatch.setenv("GEMINI_API_KEY", "fake-valid-gemini-key")
    with patch(
        "app.gemini_service._generate_sync",
        return_value=("Systems online. How may I assist?", "gemini-3.5-flash-lite"),
    ) as mock_gen:
        res_ok = client.post(
            "/api/chat",
            json={
                "message": "Status report",
                "history": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello."}],
                "personality": "tactical",
            },
        )
    assert res_ok.status_code == 200
    assert res_ok.json()["reply"] == "Systems online. How may I assist?"
    mock_gen.assert_called_once()


def test_stt_endpoint_transcribes_audio(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-valid-gemini-key")
    with patch("app.gemini_service._transcribe_sync", return_value="What is the weather today?") as mock_stt:
        res = client.post(
            "/api/stt",
            files={"audio": ("voice.webm", b"RIFFfakeaudiobytes", "audio/webm")},
        )
    assert res.status_code == 200
    assert res.json()["text"] == "What is the weather today?"
    mock_stt.assert_called_once()


def test_voices_and_tts_endpoints(client: TestClient):
    # Unconfigured returns curated defaults
    res_unconf = client.get("/api/voices")
    assert res_unconf.status_code == 200
    assert res_unconf.json()["configured"] is False
    assert len(res_unconf.json()["voices"]) >= 3

    # TTS without key returns clean 400
    res_tts_err = client.post("/api/tts", json={"text": "Hello"})
    assert res_tts_err.status_code == 400

    # Mocked TTS returns audio/mpeg bytes
    with patch("app.main.synthesize_speech", new=AsyncMock(return_value=b"ID3fake_mp3_data")):
        res_tts = client.post("/api/tts", json={"text": "System nominal."})
    assert res_tts.status_code == 200
    assert res_tts.headers["content-type"].startswith("audio/mpeg")
    assert res_tts.content == b"ID3fake_mp3_data"


def test_clean_text_for_speech():
    raw = "**ULTRON**: Check `config.py` and [docs](https://example.com) #status"
    cleaned = clean_text_for_speech(raw)
    assert "*" not in cleaned
    assert "`" not in cleaned
    assert "docs" in cleaned
    assert "https://example.com" not in cleaned


def test_access_token_protection_when_enabled(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ULTRON_ACCESS_TOKEN", "ultron-secret-passcode-99")
    monkeypatch.setenv("ULTRON_SESSION_SECRET", "unit-test-signing-secret")

    # Health & auth status remain reachable
    assert client.get("/api/health").json()["auth_required"] is True
    assert client.get("/api/auth/status").json() == {"auth_required": True, "authenticated": False}

    # Protected API endpoints reject unauthenticated requests
    assert client.get("/api/settings").status_code == 401
    assert client.post("/api/chat", json={"message": "Hi"}).status_code == 401
    assert client.post("/api/tts", json={"text": "Hi"}).status_code == 401

    # Wrong passcode fails
    bad_login = client.post("/api/auth/login", json={"passcode": "wrong-code"})
    assert bad_login.status_code == 401

    # Valid passcode sets HttpOnly session cookie
    ok_login = client.post("/api/auth/login", json={"passcode": "ultron-secret-passcode-99"})
    assert ok_login.status_code == 200
    assert ok_login.json()["authenticated"] is True
    assert "ultron_session=" in ok_login.headers.get("set-cookie", "")
    assert "httponly" in ok_login.headers.get("set-cookie", "").lower()

    # Subsequent calls succeed with session cookie
    assert client.get("/api/auth/status").json()["authenticated"] is True
    assert client.get("/api/settings").status_code == 200

    # Logout clears access
    client.post("/api/auth/logout")
    assert client.get("/api/settings").status_code == 401
