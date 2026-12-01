import { HudVisualizer } from "/static/js/visualizer.js";

const STORAGE_SESSIONS_KEY = "ultron_sessions_v1";
const STORAGE_ACTIVE_ID_KEY = "ultron_active_session_v1";
const STORAGE_PREFS_KEY = "ultron_prefs_v1";

const DEFAULT_PREFS = {
  muted: false,
  autoSpeak: true,
  personality: "tactical",
  sttMode: "auto",
  iosBannerDismissed: false,
};

const els = {
  historyDrawer: document.getElementById("historyDrawer"),
  drawerOverlay: document.getElementById("drawerOverlay"),
  historyToggleBtn: document.getElementById("historyToggleBtn"),
  closeDrawerBtn: document.getElementById("closeDrawerBtn"),
  newSessionBtn: document.getElementById("newSessionBtn"),
  sessionList: document.getElementById("sessionList"),
  exportChatBtn: document.getElementById("exportChatBtn"),
  clearHistoryBtn: document.getElementById("clearHistoryBtn"),

  statusDot: document.getElementById("statusDot"),
  statusText: document.getElementById("statusText"),
  headerVoiceSelect: document.getElementById("headerVoiceSelect"),
  muteToggleBtn: document.getElementById("muteToggleBtn"),
  iconVolumeOn: document.getElementById("iconVolumeOn"),
  iconVolumeOff: document.getElementById("iconVolumeOff"),
  settingsBtn: document.getElementById("settingsBtn"),
  settingsAlertDot: document.getElementById("settingsAlertDot"),

  configBanner: document.getElementById("configBanner"),
  configBannerMsg: document.getElementById("configBannerMsg"),
  openSettingsFromBanner: document.getElementById("openSettingsFromBanner"),
  iosInstallBanner: document.getElementById("iosInstallBanner"),
  dismissIosBanner: document.getElementById("dismissIosBanner"),

  visualizerCanvas: document.getElementById("visualizerCanvas"),
  orbButton: document.getElementById("orbButton"),
  orbModeLabel: document.getElementById("orbModeLabel"),
  stateBadge: document.getElementById("stateBadge"),
  stopSpeechBtn: document.getElementById("stopSpeechBtn"),
  liveTranscript: document.getElementById("liveTranscript"),

  chatStream: document.getElementById("chatStream"),
  emptyState: document.getElementById("emptyState"),
  chatForm: document.getElementById("chatForm"),
  textInput: document.getElementById("textInput"),
  sendBtn: document.getElementById("sendBtn"),
  micBtn: document.getElementById("micBtn"),
  toastBar: document.getElementById("toastBar"),

  settingsModal: document.getElementById("settingsModal"),
  closeSettingsBtn: document.getElementById("closeSettingsBtn"),
  cancelSettingsBtn: document.getElementById("cancelSettingsBtn"),
  settingsForm: document.getElementById("settingsForm"),
  geminiStatusBadge: document.getElementById("geminiStatusBadge"),
  elevenStatusBadge: document.getElementById("elevenStatusBadge"),
  geminiHintLabel: document.getElementById("geminiHintLabel"),
  elevenHintLabel: document.getElementById("elevenHintLabel"),
  geminiKeyInput: document.getElementById("geminiKeyInput"),
  elevenKeyInput: document.getElementById("elevenKeyInput"),
  geminiModelSelect: document.getElementById("geminiModelSelect"),
  settingsVoiceSelect: document.getElementById("settingsVoiceSelect"),
  elevenModelSelect: document.getElementById("elevenModelSelect"),
  stabilityRange: document.getElementById("stabilityRange"),
  similarityRange: document.getElementById("similarityRange"),
  stabilityVal: document.getElementById("stabilityVal"),
  similarityVal: document.getElementById("similarityVal"),
  personalitySelect: document.getElementById("personalitySelect"),
  sttModeSelect: document.getElementById("sttModeSelect"),
  autoSpeakCheckbox: document.getElementById("autoSpeakCheckbox"),
  testGeminiBtn: document.getElementById("testGeminiBtn"),
  testElevenBtn: document.getElementById("testElevenBtn"),
  previewVoiceBtn: document.getElementById("previewVoiceBtn"),
  settingsTestOutput: document.getElementById("settingsTestOutput"),

  authModal: document.getElementById("authModal"),
  authForm: document.getElementById("authForm"),
  authPasscodeInput: document.getElementById("authPasscodeInput"),
  authErrorOutput: document.getElementById("authErrorOutput"),
};

const visualizer = new HudVisualizer(els.visualizerCanvas);

const state = {
  prefs: loadPrefs(),
  sessions: loadSessions(),
  activeSessionId: localStorage.getItem(STORAGE_ACTIVE_ID_KEY) || "",
  settings: null,
  voices: [],
  uiState: "idle", // idle | listening | thinking | speaking | error
  isRecording: false,
  recognition: null,
  mediaRecorder: null,
  mediaStream: null,
  recordedChunks: [],
  audioCtx: null,
  analyser: null,
  audioEl: new Audio(),
  audioSourceConnected: false,
  currentAudioUrl: null,
  toastTimer: null,
};

state.audioEl.preload = "auto";
state.audioEl.playsInline = true;

function loadPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_PREFS_KEY);
    return raw ? { ...DEFAULT_PREFS, ...JSON.parse(raw) } : { ...DEFAULT_PREFS };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

function savePrefs() {
  localStorage.setItem(STORAGE_PREFS_KEY, JSON.stringify(state.prefs));
}

function loadSessions() {
  try {
    const raw = localStorage.getItem(STORAGE_SESSIONS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveSessions() {
  localStorage.setItem(STORAGE_SESSIONS_KEY, JSON.stringify(state.sessions));
  if (state.activeSessionId) {
    localStorage.setItem(STORAGE_ACTIVE_ID_KEY, state.activeSessionId);
  }
}

function createSession() {
  const session = {
    id: `sess_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    title: "New Session",
    updatedAt: Date.now(),
    messages: [],
  };
  state.sessions.unshift(session);
  state.activeSessionId = session.id;
  saveSessions();
  return session;
}

function getActiveSession() {
  let found = state.sessions.find((s) => s.id === state.activeSessionId);
  if (!found) {
    found = state.sessions[0] || createSession();
    state.activeSessionId = found.id;
    saveSessions();
  }
  return found;
}

function showToast(message, isError = false, duration = 4000) {
  if (state.toastTimer) clearTimeout(state.toastTimer);
  els.toastBar.textContent = message;
  els.toastBar.classList.toggle("error", isError);
  els.toastBar.hidden = false;
  if (duration > 0) {
    state.toastTimer = setTimeout(() => {
      els.toastBar.hidden = true;
    }, duration);
  }
}

function setUIState(nextState, labelOverride = "") {
  state.uiState = nextState;
  visualizer.setState(nextState);
  els.stateBadge.dataset.state = nextState;

  const badgeLabels = {
    idle: state.prefs.muted ? "STANDBY · MUTED" : "STANDBY",
    listening: "LISTENING",
    thinking: "PROCESSING",
    speaking: "SPEAKING",
    error: "FAULT",
  };
  els.stateBadge.textContent = labelOverride || badgeLabels[nextState] || "STANDBY";

  const orbLabels = {
    idle: "TAP TO SPEAK",
    listening: "LISTENING...",
    thinking: "ANALYZING...",
    speaking: "TRANSMITTING",
    error: "RETRY",
  };
  els.orbModeLabel.textContent = orbLabels[nextState] || "TAP TO SPEAK";

  els.micBtn.classList.toggle("recording", state.isRecording);
  els.stopSpeechBtn.hidden = nextState !== "speaking";
}

function ensureAudioContext() {
  if (!state.audioCtx) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) {
      state.audioCtx = new AudioCtx();
      state.analyser = state.audioCtx.createAnalyser();
      state.analyser.fftSize = 128;
    }
  }
  if (state.audioCtx && state.audioCtx.state === "suspended") {
    state.audioCtx.resume().catch(() => {});
  }
}

function unlockAudioElement() {
  ensureAudioContext();
  if (state.audioCtx && state.analyser && !state.audioSourceConnected) {
    try {
      const source = state.audioCtx.createMediaElementSource(state.audioEl);
      source.connect(state.analyser);
      state.analyser.connect(state.audioCtx.destination);
      state.audioSourceConnected = true;
    } catch {
      // Fallback: play audio directly without MediaElementSource
    }
  }
}

function stopAudioPlayback() {
  if (!state.audioEl.paused) {
    state.audioEl.pause();
  }
  state.audioEl.currentTime = 0;
  if (state.currentAudioUrl) {
    URL.revokeObjectURL(state.currentAudioUrl);
    state.currentAudioUrl = null;
  }
  visualizer.setAnalyser(null);
  if (state.uiState === "speaking") {
    setUIState("idle");
  }
}

async function speakText(text, force = false) {
  if (!text || (!force && (state.prefs.muted || !state.prefs.autoSpeak))) {
    return;
  }
  if (state.settings && !state.settings.elevenlabs_configured) {
    if (force) {
      showToast("ElevenLabs API key is required for voice synthesis.", true);
    }
    return;
  }

  stopAudioPlayback();
  setUIState("speaking");

  try {
    const response = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        voice_id: els.headerVoiceSelect.value || undefined,
      }),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || `TTS HTTP ${response.status}`);
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    state.currentAudioUrl = url;

    state.audioEl.src = url;
    if (state.audioSourceConnected && state.analyser) {
      visualizer.setAnalyser(state.analyser);
    }

    await new Promise((resolve, reject) => {
      state.audioEl.onended = () => {
        visualizer.setAnalyser(null);
        setUIState("idle");
        resolve();
      };
      state.audioEl.onerror = () => {
        visualizer.setAnalyser(null);
        setUIState("idle");
        reject(new Error("Audio playback failed."));
      };
      const playPromise = state.audioEl.play();
      if (playPromise) {
        playPromise.catch((err) => {
          visualizer.setAnalyser(null);
          setUIState("idle");
          reject(err);
        });
      }
    });
  } catch (err) {
    visualizer.setAnalyser(null);
    setUIState("idle");
    showToast(`Voice playback: ${err.message}`, true);
  }
}

function updateMuteUI() {
  const muted = state.prefs.muted;
  els.iconVolumeOn.hidden = muted;
  els.iconVolumeOff.hidden = !muted;
  els.muteToggleBtn.classList.toggle("active-muted", muted);
  els.muteToggleBtn.setAttribute("aria-label", muted ? "Unmute voice output" : "Mute voice output");
  if (state.uiState === "idle") {
    setUIState("idle");
  }
}

function renderSessions() {
  const active = getActiveSession();
  els.sessionList.textContent = "";

  state.sessions.forEach((sess) => {
    const item = document.createElement("div");
    item.className = `session-item${sess.id === active.id ? " active" : ""}`;
    item.setAttribute("role", "listitem");

    const meta = document.createElement("div");
    meta.className = "session-meta";

    const title = document.createElement("div");
    title.className = "session-title";
    title.textContent = sess.title || "New Session";

    const time = document.createElement("div");
    time.className = "session-time";
    time.textContent = new Date(sess.updatedAt || Date.now()).toLocaleString([], {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });

    meta.append(title, time);

    const delBtn = document.createElement("button");
    delBtn.className = "session-delete-btn";
    delBtn.type = "button";
    delBtn.title = "Delete session";
    delBtn.setAttribute("aria-label", "Delete session");
    delBtn.textContent = "×";
    delBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      deleteSession(sess.id);
    });

    item.append(meta, delBtn);
    item.addEventListener("click", () => {
      state.activeSessionId = sess.id;
      saveSessions();
      renderSessions();
      renderMessages();
      closeDrawer();
    });

    els.sessionList.appendChild(item);
  });
}

function deleteSession(sessionId) {
  state.sessions = state.sessions.filter((s) => s.id !== sessionId);
  if (state.activeSessionId === sessionId) {
    state.activeSessionId = state.sessions[0]?.id || "";
  }
  getActiveSession();
  saveSessions();
  renderSessions();
  renderMessages();
}

function renderMessages() {
  const session = getActiveSession();
  const messages = session.messages || [];

  // Remove old message rows while keeping emptyState element
  Array.from(els.chatStream.querySelectorAll(".msg-row")).forEach((node) => node.remove());
  els.emptyState.hidden = messages.length > 0;

  messages.forEach((msg) => {
    const row = document.createElement("div");
    row.className = `msg-row ${msg.role}`;

    const header = document.createElement("div");
    header.className = "msg-header";
    const timeStr = msg.timestamp
      ? new Date(msg.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
      : "";
    header.textContent = `${msg.role === "assistant" ? "ULTRON" : "YOU"}${timeStr ? ` · ${timeStr}` : ""}`;

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    bubble.textContent = msg.content;

    row.append(header, bubble);

    if (msg.role === "assistant") {
      const actions = document.createElement("div");
      actions.className = "msg-actions";
      const replayBtn = document.createElement("button");
      replayBtn.type = "button";
      replayBtn.className = "replay-btn";
      replayBtn.textContent = "Replay Audio";
      replayBtn.addEventListener("click", () => {
        unlockAudioElement();
        speakText(msg.content, true);
      });
      actions.appendChild(replayBtn);
      row.appendChild(actions);
    }

    els.chatStream.appendChild(row);
  });

  els.chatStream.scrollTop = els.chatStream.scrollHeight;
}

async function sendMessage(rawText) {
  const text = (rawText || "").trim();
  if (!text) return;

  unlockAudioElement();
  stopAudioPlayback();

  const session = getActiveSession();
  const historyPayload = session.messages.map((m) => ({
    role: m.role,
    content: m.content,
  }));

  if (session.messages.length === 0) {
    session.title = text.slice(0, 42) + (text.length > 42 ? "..." : "");
  }

  session.messages.push({
    role: "user",
    content: text,
    timestamp: Date.now(),
  });
  session.updatedAt = Date.now();
  saveSessions();
  renderSessions();
  renderMessages();

  setUIState("thinking");
  els.textInput.value = "";
  els.sendBtn.disabled = true;

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        history: historyPayload,
        personality: state.prefs.personality,
      }),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `Server error (${response.status})`);
    }

    const reply = data.reply || "No response received.";
    session.messages.push({
      role: "assistant",
      content: reply,
      timestamp: Date.now(),
    });
    session.updatedAt = Date.now();
    saveSessions();
    renderSessions();
    renderMessages();

    await speakText(reply, false);
    if (state.uiState !== "speaking") {
      setUIState("idle");
    }
  } catch (err) {
    setUIState("error", "API ERROR");
    showToast(err.message, true, 6000);
    setTimeout(() => {
      if (state.uiState === "error") setUIState("idle");
    }, 2500);
  } finally {
    els.sendBtn.disabled = false;
  }
}

/* -------------------- Voice Input (Dual Mode) -------------------- */

function isIosDevice() {
  return /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

function isStandalonePwa() {
  return window.navigator.standalone === true ||
    window.matchMedia("(display-mode: standalone)").matches;
}

function resolveSttStrategy() {
  if (state.prefs.sttMode === "server") return "server";
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (state.prefs.sttMode === "browser") {
    return SpeechRec ? "browser" : "server";
  }
  // Auto mode: prefer server MediaRecorder STT inside iOS Home Screen PWA or if Web Speech API unavailable
  if (!SpeechRec || (isIosDevice() && isStandalonePwa())) {
    return "server";
  }
  return "browser";
}

function toggleVoiceInput() {
  unlockAudioElement();
  if (state.isRecording) {
    stopVoiceInput();
  } else {
    startVoiceInput();
  }
}

function startVoiceInput() {
  stopAudioPlayback();
  const strategy = resolveSttStrategy();
  if (strategy === "browser") {
    startBrowserSpeechRecognition();
  } else {
    startServerAudioRecording();
  }
}

function stopVoiceInput() {
  if (state.recognition) {
    try {
      state.recognition.stop();
    } catch {
      // ignore
    }
  }
  if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
    state.mediaRecorder.stop();
  }
}

function startBrowserSpeechRecognition() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    startServerAudioRecording();
    return;
  }

  const recognition = new SpeechRec();
  recognition.lang = navigator.language || "en-US";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  let finalTranscript = "";
  let fallbackToServer = false;
  state.recognition = recognition;
  state.isRecording = true;
  setUIState("listening");
  els.liveTranscript.textContent = "Listening...";
  els.liveTranscript.hidden = false;

  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const piece = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalTranscript += piece;
      } else {
        interim += piece;
      }
    }
    const preview = (finalTranscript || interim).trim();
    if (preview) {
      els.liveTranscript.textContent = preview;
    }
  };

  recognition.onerror = (event) => {
    state.isRecording = false;
    state.recognition = null;
    els.liveTranscript.hidden = true;

    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      showToast("Microphone permission denied. Allow microphone access in browser settings.", true, 5500);
      setUIState("idle");
      return;
    }
    if (event.error === "no-speech") {
      showToast("No speech detected. Try again.", false, 2800);
      setUIState("idle");
      return;
    }
    if (event.error === "aborted") {
      setUIState("idle");
      return;
    }
    // Fallback to server MediaRecorder STT when browser speech service is unavailable
    fallbackToServer = true;
    showToast("Switching to server audio transcription...", false, 2500);
  };

  recognition.onend = () => {
    state.isRecording = false;
    state.recognition = null;
    els.liveTranscript.hidden = true;
    if (fallbackToServer) {
      startServerAudioRecording();
      return;
    }
    const text = finalTranscript.trim();
    if (text) {
      sendMessage(text);
    } else if (state.uiState === "listening") {
      setUIState("idle");
    }
  };

  try {
    recognition.start();
  } catch (err) {
    state.isRecording = false;
    state.recognition = null;
    els.liveTranscript.hidden = true;
    setUIState("idle");
    showToast(`Voice start failed: ${err.message}`, true);
  }
}

async function startServerAudioRecording() {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    showToast("Microphone recording is not supported in this browser.", true);
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.mediaStream = stream;

    ensureAudioContext();
    if (state.audioCtx && state.analyser) {
      const micSource = state.audioCtx.createMediaStreamSource(stream);
      const micAnalyser = state.audioCtx.createAnalyser();
      micAnalyser.fftSize = 128;
      micSource.connect(micAnalyser);
      visualizer.setAnalyser(micAnalyser);
    }

    const mimeCandidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
    const canCheckMime = typeof MediaRecorder.isTypeSupported === "function";
    const supportedMime = canCheckMime ? (mimeCandidates.find((m) => MediaRecorder.isTypeSupported(m)) || "") : "";
    const recorder = supportedMime
      ? new MediaRecorder(stream, { mimeType: supportedMime })
      : new MediaRecorder(stream);

    state.recordedChunks = [];
    state.mediaRecorder = recorder;
    state.isRecording = true;
    setUIState("listening");
    els.liveTranscript.textContent = "Recording audio... Tap again to send";
    els.liveTranscript.hidden = false;

    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) {
        state.recordedChunks.push(e.data);
      }
    };

    recorder.onstop = async () => {
      state.isRecording = false;
      visualizer.setAnalyser(null);
      stream.getTracks().forEach((t) => t.stop());
      state.mediaStream = null;

      const mimeType = recorder.mimeType || supportedMime || "audio/webm";
      const blob = new Blob(state.recordedChunks, { type: mimeType });
      state.recordedChunks = [];

      if (blob.size < 400) {
        els.liveTranscript.hidden = true;
        setUIState("idle");
        return;
      }

      els.liveTranscript.textContent = "Transcribing audio...";
      setUIState("thinking", "TRANSCRIBING");

      try {
        const formData = new FormData();
        const ext = mimeType.includes("mp4") ? "m4a" : "webm";
        formData.append("audio", blob, `voice.${ext}`);

        const resp = await fetch("/api/stt", { method: "POST", body: formData });
        const data = await resp.json().catch(() => ({}));
        els.liveTranscript.hidden = true;

        if (!resp.ok) {
          throw new Error(data.detail || "Transcription failed.");
        }
        const transcript = (data.text || "").trim();
        if (transcript) {
          await sendMessage(transcript);
        } else {
          showToast("No speech detected in recording.", false, 3000);
          setUIState("idle");
        }
      } catch (err) {
        els.liveTranscript.hidden = true;
        setUIState("idle");
        showToast(err.message, true, 5000);
      }
    };

    recorder.start();
  } catch (err) {
    state.isRecording = false;
    setUIState("idle");
    showToast(`Microphone error: ${err.message}`, true, 5000);
  }
}

/* -------------------- Settings & Voices -------------------- */

async function refreshSystemConfig() {
  try {
    const [settingsRes, voicesRes] = await Promise.all([
      fetch("/api/settings"),
      fetch("/api/voices"),
    ]);

    if (settingsRes.ok) {
      state.settings = await settingsRes.json();
      applySettingsToUI(state.settings);
    }
    if (voicesRes.ok) {
      const voiceData = await voicesRes.json();
      state.voices = voiceData.voices || [];
      populateVoiceSelects(state.voices, state.settings?.elevenlabs_voice_id || voiceData.selected_voice_id);
    }
  } catch (err) {
    els.statusDot.className = "status-dot danger";
    els.statusText.textContent = "BACKEND OFFLINE";
    showToast(`Unable to reach backend: ${err.message}`, true);
  }
}

function applySettingsToUI(cfg) {
  const ready = cfg.gemini_configured && cfg.elevenlabs_configured;
  if (ready) {
    els.statusDot.className = "status-dot";
    els.statusText.textContent = "SYSTEM ONLINE";
    els.configBanner.hidden = true;
    els.settingsAlertDot.hidden = true;
  } else {
    els.statusDot.className = "status-dot warning";
    els.statusText.textContent = "SETUP REQUIRED";
    els.settingsAlertDot.hidden = false;
    els.configBanner.hidden = false;

    const missing = [];
    if (!cfg.gemini_configured) missing.push("Gemini API key");
    if (!cfg.elevenlabs_configured) missing.push("ElevenLabs API key");
    els.configBannerMsg.textContent = `Configure ${missing.join(" and ")} in Settings to enable full voice operation.`;
  }

  // Settings badges
  els.geminiStatusBadge.textContent = cfg.gemini_configured ? "Configured" : "Missing";
  els.geminiStatusBadge.className = `pill-badge ${cfg.gemini_configured ? "ok" : "warn"}`;
  els.geminiHintLabel.textContent = cfg.gemini_key_hint ? `(${cfg.gemini_key_hint})` : "";

  els.elevenStatusBadge.textContent = cfg.elevenlabs_configured ? "Configured" : "Missing";
  els.elevenStatusBadge.className = `pill-badge ${cfg.elevenlabs_configured ? "ok" : "warn"}`;
  els.elevenHintLabel.textContent = cfg.elevenlabs_key_hint ? `(${cfg.elevenlabs_key_hint})` : "";

  // Models
  populateModelSelect(els.geminiModelSelect, cfg.available_gemini_models || [], cfg.gemini_model);
  populateModelSelect(els.elevenModelSelect, cfg.available_elevenlabs_models || [], cfg.elevenlabs_model_id);

  // Sliders
  els.stabilityRange.value = cfg.elevenlabs_stability ?? 0.5;
  els.stabilityVal.textContent = Number(els.stabilityRange.value).toFixed(2);
  els.similarityRange.value = cfg.elevenlabs_similarity_boost ?? 0.75;
  els.similarityVal.textContent = Number(els.similarityRange.value).toFixed(2);

  // Client preferences
  els.personalitySelect.value = state.prefs.personality;
  els.sttModeSelect.value = state.prefs.sttMode;
  els.autoSpeakCheckbox.checked = state.prefs.autoSpeak;
}

function populateModelSelect(selectEl, models, activeId) {
  selectEl.textContent = "";
  models.forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = m.label || m.id;
    if (m.id === activeId) opt.selected = true;
    selectEl.appendChild(opt);
  });
  if (activeId && !models.some((m) => m.id === activeId)) {
    const custom = document.createElement("option");
    custom.value = activeId;
    custom.textContent = activeId;
    custom.selected = true;
    selectEl.appendChild(custom);
  }
}

function populateVoiceSelects(voices, selectedId) {
  [els.headerVoiceSelect, els.settingsVoiceSelect].forEach((selectEl) => {
    selectEl.textContent = "";
    voices.forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v.voice_id;
      const shortName = (v.name || "Voice").split(" - ")[0].trim();
      opt.textContent = selectEl === els.settingsVoiceSelect && v.description
        ? `${shortName} — ${v.description}`
        : shortName;
      if (v.voice_id === selectedId) opt.selected = true;
      selectEl.appendChild(opt);
    });
  });
}

async function saveSettingsForm(event) {
  event.preventDefault();

  const payload = {
    gemini_model: els.geminiModelSelect.value,
    elevenlabs_voice_id: els.settingsVoiceSelect.value,
    elevenlabs_model_id: els.elevenModelSelect.value,
    elevenlabs_stability: parseFloat(els.stabilityRange.value),
    elevenlabs_similarity_boost: parseFloat(els.similarityRange.value),
  };

  if (els.geminiKeyInput.value.trim()) {
    payload.gemini_api_key = els.geminiKeyInput.value.trim();
  }
  if (els.elevenKeyInput.value.trim()) {
    payload.elevenlabs_api_key = els.elevenKeyInput.value.trim();
  }

  try {
    const res = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || "Failed to update settings.");
    }

    // Never keep secret input values in DOM after saving
    els.geminiKeyInput.value = "";
    els.elevenKeyInput.value = "";

    state.prefs.personality = els.personalitySelect.value;
    state.prefs.sttMode = els.sttModeSelect.value;
    state.prefs.autoSpeak = els.autoSpeakCheckbox.checked;
    savePrefs();

    state.settings = data;
    await refreshSystemConfig();
    closeSettingsModal();
    showToast("ULTRON configuration saved securely.");
  } catch (err) {
    els.settingsTestOutput.textContent = err.message;
    els.settingsTestOutput.hidden = false;
  }
}

async function runProviderTest(provider) {
  els.settingsTestOutput.textContent = `Testing ${provider}...`;
  els.settingsTestOutput.hidden = false;

  // Save pending key inputs first if user entered a key before clicking Test
  const pendingPayload = {};
  if (provider === "gemini" && els.geminiKeyInput.value.trim()) {
    pendingPayload.gemini_api_key = els.geminiKeyInput.value.trim();
    pendingPayload.gemini_model = els.geminiModelSelect.value;
  }
  if (provider === "elevenlabs" && els.elevenKeyInput.value.trim()) {
    pendingPayload.elevenlabs_api_key = els.elevenKeyInput.value.trim();
  }

  try {
    if (Object.keys(pendingPayload).length > 0) {
      const saveRes = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(pendingPayload),
      });
      if (saveRes.ok) {
        els.geminiKeyInput.value = "";
        els.elevenKeyInput.value = "";
        await refreshSystemConfig();
      }
    }

    const res = await fetch("/api/settings/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider }),
    });
    const data = await res.json();
    const result = data[provider] || {};
    els.settingsTestOutput.textContent = `${result.ok ? "ONLINE" : "FAILED"}: ${result.message || "Unknown response"}`;
  } catch (err) {
    els.settingsTestOutput.textContent = `Test error: ${err.message}`;
  }
}

function openSettingsModal() {
  els.settingsTestOutput.hidden = true;
  els.settingsModal.hidden = false;
}

function closeSettingsModal() {
  els.geminiKeyInput.value = "";
  els.elevenKeyInput.value = "";
  els.settingsModal.hidden = true;
}

function openDrawer() {
  if (window.innerWidth >= 980) {
    els.historyDrawer.classList.toggle("collapsed");
  } else {
    els.historyDrawer.classList.add("open");
    els.drawerOverlay.hidden = false;
  }
}

function closeDrawer() {
  els.historyDrawer.classList.remove("open");
  els.drawerOverlay.hidden = true;
}

function exportActiveSession() {
  const session = getActiveSession();
  if (!session.messages.length) {
    showToast("No messages in current session to export.");
    return;
  }
  const lines = session.messages.map((m) => {
    const label = m.role === "assistant" ? "ULTRON" : "YOU";
    return `[${label}] ${m.content}`;
  });
  const blob = new Blob([lines.join("\n\n")], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `ultron-transcript-${new Date().toISOString().slice(0, 10)}.txt`;
  a.click();
  URL.revokeObjectURL(url);
}

/* -------------------- Event Wiring -------------------- */

function bindEvents() {
  els.historyToggleBtn.addEventListener("click", openDrawer);
  els.closeDrawerBtn.addEventListener("click", closeDrawer);
  els.drawerOverlay.addEventListener("click", closeDrawer);

  els.newSessionBtn.addEventListener("click", () => {
    createSession();
    renderSessions();
    renderMessages();
    closeDrawer();
  });

  els.clearHistoryBtn.addEventListener("click", () => {
    state.sessions = [];
    createSession();
    renderSessions();
    renderMessages();
    showToast("Conversation history cleared.");
  });

  els.exportChatBtn.addEventListener("click", exportActiveSession);

  els.muteToggleBtn.addEventListener("click", () => {
    state.prefs.muted = !state.prefs.muted;
    savePrefs();
    if (state.prefs.muted) {
      stopAudioPlayback();
    }
    updateMuteUI();
  });

  els.headerVoiceSelect.addEventListener("change", async () => {
    const voiceId = els.headerVoiceSelect.value;
    els.settingsVoiceSelect.value = voiceId;
    try {
      await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ elevenlabs_voice_id: voiceId }),
      });
      showToast("Voice profile updated.");
    } catch {
      // ignore
    }
  });

  els.orbButton.addEventListener("click", toggleVoiceInput);
  els.micBtn.addEventListener("click", toggleVoiceInput);
  els.stopSpeechBtn.addEventListener("click", stopAudioPlayback);

  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(els.textInput.value);
  });

  document.querySelectorAll(".prompt-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      sendMessage(chip.dataset.prompt || chip.textContent);
    });
  });

  els.settingsBtn.addEventListener("click", openSettingsModal);
  els.openSettingsFromBanner.addEventListener("click", openSettingsModal);
  els.closeSettingsBtn.addEventListener("click", closeSettingsModal);
  els.cancelSettingsBtn.addEventListener("click", closeSettingsModal);
  els.settingsModal.addEventListener("click", (e) => {
    if (e.target === els.settingsModal) closeSettingsModal();
  });

  els.settingsForm.addEventListener("submit", saveSettingsForm);
  els.testGeminiBtn.addEventListener("click", () => runProviderTest("gemini"));
  els.testElevenBtn.addEventListener("click", () => runProviderTest("elevenlabs"));

  els.previewVoiceBtn.addEventListener("click", () => {
    unlockAudioElement();
    els.headerVoiceSelect.value = els.settingsVoiceSelect.value;
    speakText("ULTRON neural voice channel calibrated and standing by.", true);
  });

  els.stabilityRange.addEventListener("input", () => {
    els.stabilityVal.textContent = Number(els.stabilityRange.value).toFixed(2);
  });

  els.similarityRange.addEventListener("input", () => {
    els.similarityVal.textContent = Number(els.similarityRange.value).toFixed(2);
  });

  els.dismissIosBanner.addEventListener("click", () => {
    els.iosInstallBanner.hidden = true;
    state.prefs.iosBannerDismissed = true;
    savePrefs();
  });

  els.authForm?.addEventListener("submit", handleAuthLogin);

  // Spacebar shortcut to toggle voice when not typing in inputs
  window.addEventListener("keydown", (e) => {
    const tag = document.activeElement?.tagName;
    if (
      e.code === "Space" &&
      tag !== "INPUT" &&
      tag !== "SELECT" &&
      tag !== "TEXTAREA" &&
      els.settingsModal.hidden &&
      els.authModal.hidden
    ) {
      e.preventDefault();
      toggleVoiceInput();
    }
    if (e.code === "Escape" && !els.settingsModal.hidden) {
      closeSettingsModal();
    }
  });
}

async function ensureAuthenticated() {
  try {
    const res = await fetch("/api/auth/status");
    if (!res.ok) return true;
    const data = await res.json();
    if (data.auth_required && !data.authenticated) {
      els.statusDot.className = "status-dot warning";
      els.statusText.textContent = "LOCKED";
      els.authModal.hidden = false;
      els.authPasscodeInput.focus();
      return false;
    }
    els.authModal.hidden = true;
    return true;
  } catch {
    return true;
  }
}

async function handleAuthLogin(event) {
  event.preventDefault();
  const passcode = (els.authPasscodeInput.value || "").trim();
  if (!passcode) return;

  els.authErrorOutput.hidden = true;
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ passcode }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || "Invalid passcode.");
    }
    els.authPasscodeInput.value = "";
    els.authModal.hidden = true;
    await refreshSystemConfig();
    showToast("Security clearance verified.");
  } catch (err) {
    els.authErrorOutput.textContent = err.message;
    els.authErrorOutput.hidden = false;
  }
}

function checkIosInstallBanner() {
  if (isIosDevice() && !isStandalonePwa() && !state.prefs.iosBannerDismissed) {
    els.iosInstallBanner.hidden = false;
  }
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

async function init() {
  bindEvents();
  updateMuteUI();
  renderSessions();
  renderMessages();
  checkIosInstallBanner();
  registerServiceWorker();
  const unlocked = await ensureAuthenticated();
  if (unlocked) {
    await refreshSystemConfig();
  }
}

init();
