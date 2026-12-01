# ULTRON — Futuristic AI Voice Assistant

A responsive, installable PWA voice assistant inspired by Iron Man's HUD AI interfaces, built with a dark navy/cyan glowing aesthetic, **Google Gemini** for intelligence, and **ElevenLabs** for realistic speech synthesis.

## Features

- **Voice & Text Input**: Tap the glowing HUD orb or microphone button to speak, or type in the bottom dock.
- **Dual-Mode Speech Recognition**: Uses Browser Web Speech API (`SpeechRecognition`) on desktop/mobile Safari, with automatic or selectable **Server Audio STT** (recorded audio transcribed by Gemini) for iOS standalone PWAs and unsupported browsers.
- **ElevenLabs Realistic Voice**: Speaks every response aloud with selectable ElevenLabs voices, low-latency `eleven_flash_v2_5` synthesis, voice stability/similarity tuning, mute toggle, and per-message replay.
- **Futuristic Circular Visualizer**: Canvas-based concentric HUD arc reactor and radial frequency bars reacting to listening, thinking, and speaking states.
- **Conversation History**: Local session management (new session, switch, delete, clear, export `.txt` transcript).
- **Secure Backend Settings**: Configure and test your Gemini and ElevenLabs API keys directly from the Settings UI—keys are persisted server-side in `.env` and never exposed in frontend JavaScript.
- **iPhone & Desktop PWA**: Installable via "Add to Home Screen" on iOS Safari and desktop Chromium browsers.

## Security Architecture

- API keys (`GEMINI_API_KEY`, `ELEVENLABS_API_KEY`) are stored exclusively in environment variables / `.env` on the backend.
- The frontend never receives raw API keys (`GET /api/settings` returns only masked `••••1234` hints and boolean status flags).
- No AI response is ever executed as code or shell commands.
- CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and strict Pydantic validation are enforced on all endpoints.

## Local Setup & Running

1. **Navigate to the project directory**:
   ```powershell
   cd C:\Users\Asus\.gemini\antigravity\scratch\ultron
   ```

2. **Create `.env` from `.env.example`** (or configure keys later inside the app's Settings modal):
   ```powershell
   copy .env.example .env
   ```
   Edit `.env` and set your keys:
   - `GEMINI_API_KEY` — from [Google AI Studio](https://aistudio.google.com/apikey)
   - `ELEVENLABS_API_KEY` — from [ElevenLabs API Keys](https://elevenlabs.io/app/settings/api-keys)

3. **Start the server**:
   ```powershell
   .\.venv\Scripts\python.exe run.py
   ```

4. **Open in browser**:
   - Desktop: `http://localhost:8000`
   - iPhone PWA: Deploy over HTTPS (Render/Railway/Docker or Cloudflare Tunnel/Tailscale HTTPS), open in **Safari** on iPhone, tap **Share -> Add to Home Screen**.

## Deploying Securely for iPhone Access

iOS Safari requires **HTTPS** for both PWA installation and microphone access on non-localhost URLs.

1. **Protect your deployment with a passcode**: Set `ULTRON_ACCESS_TOKEN` (and optionally `ULTRON_SESSION_SECRET`) in your host's environment variables or `.env`. Anyone opening the URL will be prompted for your passcode once, stored as a signed `HttpOnly; Secure; SameSite=Lax` cookie.
2. **Option A — Cloud Deploy (Render / Railway / Fly.io)**:
   - This repository includes a non-root [Dockerfile](Dockerfile) and [render.yaml](render.yaml).
   - Push to a **private** Git repository (never commit `.env`), connect it to Render or Railway, and set `GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, and `ULTRON_ACCESS_TOKEN` in the platform's Environment Variables dashboard.
3. **Option B — Instant HTTPS Tunnel from your PC**:
   - Set `ULTRON_ACCESS_TOKEN` in `.env`, start `.\.venv\Scripts\python.exe run.py`, and run `cloudflared tunnel --url http://localhost:8000` (or Tailscale Serve).
4. **Add to iPhone Home Screen (Safari)**:
   - Open your `https://...` URL in **Safari** on iPhone (not Chrome/in-app browsers, which cannot install iOS PWAs directly).
   - Tap **Share** (square with upward arrow) -> **Add to Home Screen** -> **Add**.
   - Launch **ULTRON** from your Home Screen icon. On first launch, enter your passcode (if set), tap the glowing orb, and grant Microphone permission.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
