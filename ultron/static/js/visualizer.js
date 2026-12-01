/**
 * Futuristic circular HUD voice visualizer for ULTRON.
 * Supports idle, listening, thinking, speaking, and error states,
 * driven by Web Audio AnalyserNode when available or smooth harmonic synthesis.
 */
export class HudVisualizer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.state = "idle";
    this.analyser = null;
    this.freqData = null;
    this.smoothedLevel = 0.08;
    this.phase = 0;
    this.rafId = null;

    this._resize();
    window.addEventListener("resize", () => this._resize());
    this._loop();
  }

  _resize() {
    const rect = this.canvas.getBoundingClientRect();
    const size = Math.max(160, Math.round(rect.width || 200));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = size * dpr;
    this.canvas.height = size * dpr;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.size = size;
  }

  setState(nextState) {
    this.state = nextState || "idle";
  }

  setAnalyser(analyser) {
    this.analyser = analyser;
    this.freqData = analyser ? new Uint8Array(analyser.frequencyBinCount) : null;
  }

  _sampleEnergy() {
    if (this.analyser && this.freqData) {
      this.analyser.getByteFrequencyData(this.freqData);
      let sum = 0;
      const limit = Math.min(36, this.freqData.length);
      for (let i = 0; i < limit; i += 1) {
        sum += this.freqData[i];
      }
      return Math.min(1, sum / (limit * 165));
    }

    // Harmonic fallback when Web Speech API runs without raw audio buffer access
    if (this.state === "listening") {
      return 0.25 + 0.16 * Math.sin(this.phase * 4.5) + 0.08 * Math.cos(this.phase * 9.2);
    }
    if (this.state === "speaking") {
      return 0.34 + 0.22 * Math.sin(this.phase * 6.0) + 0.12 * Math.sin(this.phase * 11.4);
    }
    if (this.state === "thinking") {
      return 0.22 + 0.08 * Math.sin(this.phase * 5.0);
    }
    return 0.07 + 0.03 * Math.sin(this.phase * 1.4);
  }

  _palette() {
    switch (this.state) {
      case "listening":
        return { primary: "#38f9ff", secondary: "#00c8ff", core: "rgba(56, 249, 255, 0.28)" };
      case "thinking":
        return { primary: "#6aa8ff", secondary: "#2979ff", core: "rgba(77, 136, 255, 0.26)" };
      case "speaking":
        return { primary: "#7ef9ff", secondary: "#2ee59d", core: "rgba(0, 229, 255, 0.32)" };
      case "error":
        return { primary: "#ff6b85", secondary: "#ff3b5c", core: "rgba(255, 92, 122, 0.22)" };
      default:
        return { primary: "#00e5ff", secondary: "#2979ff", core: "rgba(0, 229, 255, 0.16)" };
    }
  }

  _loop() {
    this.rafId = requestAnimationFrame(() => this._loop());
    this._draw();
  }

  _draw() {
    const ctx = this.ctx;
    const size = this.size || 200;
    const cx = size / 2;
    const cy = size / 2;
    const speedBoost = this.state === "thinking" ? 0.038 : this.state === "speaking" ? 0.026 : 0.012;
    this.phase += speedBoost;

    const rawLevel = this._sampleEnergy();
    this.smoothedLevel += (rawLevel - this.smoothedLevel) * 0.22;
    const level = this.smoothedLevel;
    const colors = this._palette();

    ctx.clearRect(0, 0, size, size);

    // Ambient core halo
    const haloRadius = size * (0.31 + level * 0.12);
    const halo = ctx.createRadialGradient(cx, cy, size * 0.05, cx, cy, haloRadius);
    halo.addColorStop(0, colors.core);
    halo.addColorStop(0.65, "rgba(41, 121, 255, 0.08)");
    halo.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(cx, cy, haloRadius, 0, Math.PI * 2);
    ctx.fill();

    // Outer dotted telemetry ring
    const outerR = size * 0.45;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(this.phase * 0.35);
    ctx.strokeStyle = "rgba(0, 229, 255, 0.24)";
    ctx.lineWidth = 1.2;
    ctx.setLineDash([3, 7]);
    ctx.beginPath();
    ctx.arc(0, 0, outerR, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // Counter-rotating HUD arc segments
    const midR = size * 0.385;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-this.phase * 0.8);
    ctx.strokeStyle = colors.secondary;
    ctx.lineWidth = 2;
    ctx.shadowColor = colors.secondary;
    ctx.shadowBlur = 10;
    for (let i = 0; i < 3; i += 1) {
      const start = i * ((Math.PI * 2) / 3) + 0.18;
      ctx.beginPath();
      ctx.arc(0, 0, midR, start, start + 1.05);
      ctx.stroke();
    }
    ctx.restore();

    // Radial reactive frequency bars
    const barCount = 56;
    const innerR = size * 0.27;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.strokeStyle = colors.primary;
    ctx.lineCap = "round";
    ctx.lineWidth = 2;
    ctx.shadowColor = colors.primary;
    ctx.shadowBlur = 8;

    for (let i = 0; i < barCount; i += 1) {
      const angle = (i / barCount) * Math.PI * 2 - Math.PI / 2;
      let barAmp = level;

      if (this.analyser && this.freqData) {
        const bin = Math.min(this.freqData.length - 1, Math.floor((i / barCount) * 42));
        barAmp = Math.max(0.06, this.freqData[bin] / 255);
      } else {
        const wave = Math.sin(angle * 4 + this.phase * 5) * 0.5 + 0.5;
        barAmp = 0.08 + level * (0.45 + wave * 0.75);
      }

      const barLen = 4 + barAmp * (size * 0.085);
      const x1 = Math.cos(angle) * innerR;
      const y1 = Math.sin(angle) * innerR;
      const x2 = Math.cos(angle) * (innerR + barLen);
      const y2 = Math.sin(angle) * (innerR + barLen);

      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }
    ctx.restore();

    // Inner core circle
    const coreR = size * (0.215 + level * 0.025);
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(6, 15, 30, 0.88)";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = colors.primary;
    ctx.shadowColor = colors.primary;
    ctx.shadowBlur = 16;
    ctx.stroke();
    ctx.restore();
  }
}
