// Multi-mode audiophile meter engine for PureStream
// Modes: 'retro-tube' | 'mcintosh-vu' | 'scandi-editorial' | 'vinyl-lounge' | 'vintage-radio'
export class VUMeter {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas?.getContext('2d') || null;
    this.mode = 'retro-tube';
    this.playing = false;
    this.rafId = null;
    this.levelL = 0;
    this.levelR = 0;
    this.peakL = 0;
    this.peakR = 0;
    this.realL = 0;
    this.realR = 0;
    this.realPeakL = 0;
    this.realPeakR = 0;
    this.lastRealAt = 0;
    this.phase = 0;
    this.settleFrames = 0;
    this._onVisibilityChange = () => {
      if (!document.hidden && this.playing && this.canvas?.isConnected && !this.rafId) {
        this._tick();
      }
    };
    document.addEventListener('visibilitychange', this._onVisibilityChange);
  }

  setRealLevels(l, r, pl, pr) {
    this.realL = Math.max(0, Math.min(1, Number(l) || 0));
    this.realR = Math.max(0, Math.min(1, Number(r) || 0));
    this.realPeakL = Math.max(0, Math.min(1, Number(pl) || 0));
    this.realPeakR = Math.max(0, Math.min(1, Number(pr) || 0));
    this.lastRealAt = performance.now();
    if (!this.rafId && (this.playing || this.realL > 0 || this.realR > 0 || this.levelL > 0 || this.levelR > 0)) {
      this._tick();
    }
  }

  setMode(mode) {
    this.mode = mode || 'retro-tube';
    this._draw();
  }

  setCanvas(canvas) {
    this.canvas = canvas;
    this.ctx = canvas?.getContext('2d') || null;
    this._draw();
    if (this.playing && canvas?.isConnected && !this.rafId) {
      this._tick();
    }
  }

  setPlaying(isPlaying) {
    const next = Boolean(isPlaying);
    if (next === this.playing && (this.rafId || !next)) {
      this._draw();
      return;
    }
    this.playing = next;
    if (this.playing) {
      this.settleFrames = 0;
      if (!this.rafId) this._tick();
    } else {
      this.settleFrames = 28;
      if (!this.rafId) this._tick();
    }
  }

  _tick() {
    this.rafId = null;
    if (!this.canvas || !this.ctx || !this.canvas.isConnected || !this.canvas.offsetParent || document.hidden) {
      return;
    }

    if (this.playing) {
      const usingReal = (performance.now() - this.lastRealAt) < 600;
      let targetL;
      let targetR;
      if (usingReal) {
        // Real Left/Right stereo RMS & Peak from MPD parallel FIFO tap
        targetL = this.realL;
        targetR = this.realR;
        this.levelL += (targetL - this.levelL) * (targetL > this.levelL ? 0.38 : 0.16);
        this.levelR += (targetR - this.levelR) * (targetR > this.levelR ? 0.38 : 0.16);
        this.peakL = Math.max(this.realPeakL, this.peakL - 0.012);
        this.peakR = Math.max(this.realPeakR, this.peakR - 0.012);
      } else {
        // Fallback envelope for Demo mode / AirPlay without FIFO
        this.phase += 0.115;
        const envL =
          0.52 +
          0.21 * Math.sin(this.phase * 0.95) +
          0.13 * Math.sin(this.phase * 2.17 + 0.4) +
          0.11 * Math.random();
        const envR =
          0.5 +
          0.22 * Math.sin(this.phase * 0.87 + 0.65) +
          0.12 * Math.sin(this.phase * 2.03 + 1.1) +
          0.11 * Math.random();
        targetL = Math.max(0.08, Math.min(0.98, envL));
        targetR = Math.max(0.08, Math.min(0.98, envR));
        this.levelL += (targetL - this.levelL) * (targetL > this.levelL ? 0.22 : 0.1);
        this.levelR += (targetR - this.levelR) * (targetR > this.levelR ? 0.22 : 0.1);
        this.peakL = Math.max(this.levelL, this.peakL - 0.008);
        this.peakR = Math.max(this.levelR, this.peakR - 0.008);
      }
      this._draw();
      this.rafId = requestAnimationFrame(() => this._tick());
    } else if (this.settleFrames > 0) {
      this.settleFrames -= 1;
      this.levelL *= 0.82;
      this.levelR *= 0.82;
      this.peakL *= 0.86;
      this.peakR *= 0.86;
      if (this.levelL < 0.004) this.levelL = 0;
      if (this.levelR < 0.004) this.levelR = 0;
      if (this.peakL < 0.004) this.peakL = 0;
      if (this.peakR < 0.004) this.peakR = 0;
      this._draw();
      if (this.settleFrames > 0 && (this.levelL > 0 || this.levelR > 0 || this.peakL > 0)) {
        this.rafId = requestAnimationFrame(() => this._tick());
      } else {
        this.levelL = 0;
        this.levelR = 0;
        this.peakL = 0;
        this.peakR = 0;
        this._draw();
      }
    }
  }

  _draw() {
    if (!this.canvas || !this.ctx) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = this.canvas.clientWidth || 440;
    const defaultH =
      this.mode === 'retro-tube'
        ? 78
        : this.mode === 'mcintosh-vu'
          ? 34
          : this.mode === 'scandi-editorial'
            ? 52
            : this.mode === 'vintage-radio'
              ? 22
              : 56;
    const h = this.canvas.clientHeight || defaultH;
    if (this.canvas.width !== Math.round(w * dpr) || this.canvas.height !== Math.round(h * dpr)) {
      this.canvas.width = Math.round(w * dpr);
      this.canvas.height = Math.round(h * dpr);
    }

    const ctx = this.ctx;
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    if (this.mode === 'retro-tube') {
      this._drawAnalogTwin(ctx, w, h, {
        centerGapRatio: 0.3151,
        borderless: true,
        frameGradTop: '#24272b',
        frameGradBot: '#0f1114',
        bezelStroke: 'rgba(215, 222, 232, 0.36)',
        dialInner: '#fff7d4',
        dialMid: '#f4b550',
        dialOuter: '#d39342',
        ink: '#1f160e',
        red: '#c02820',
        needle: '#1c120a',
        needleShadow: 'rgba(36, 18, 4, 0.28)',
        pivot: '#181410',
        peakLed: false,
        lampTop: true,
      });
    } else if (this.mode === 'mcintosh-vu') {
      this._drawAnalogTwin(ctx, w, h, {
        frameGradTop: '#23262b',
        frameGradBot: '#0b0c0f',
        bezelStroke: 'rgba(180, 190, 204, 0.24)',
        dialInner: '#ffd97a',
        dialMid: '#f6931e',
        dialOuter: '#b84b06',
        ink: '#1a0c03',
        red: '#8f0f06',
        needle: '#1a0c03',
        needleShadow: 'rgba(30, 10, 0, 0.35)',
        pivot: '#160d07',
        peakLed: false,
      });
    } else if (this.mode === 'scandi-editorial') {
      this._drawScandiDb(ctx, w, h);
    } else if (this.mode === 'vinyl-lounge') {
      this._drawMiniTube(ctx, w, h);
    } else if (this.mode === 'vintage-radio') {
      this._drawMagicEye(ctx, w, h);
    } else {
      this._drawScandiDb(ctx, w, h);
    }

    ctx.restore();
  }

  _roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  _drawAnalogTwin(ctx, w, h, p) {
    const compact = p.borderless ? h < 42 : h < 54;
    const gap = p.centerGapRatio
      ? Math.round(w * p.centerGapRatio)
      : (compact ? 3 : Math.max(8, Math.min(18, w * 0.03)));
    const meterW = (w - gap) / 2;
    const drawSingle = (x, y, mw, mh, level, chLabel) => {
      const r = p.borderless ? 2 : (compact ? 2 : (p.lampTop ? 4 : 8));
      // Outer metallic frame (skipped when embedded borderless inside photographed chrome bezel)
      ctx.save();
      if (!p.borderless) {
        this._roundRect(ctx, x, y, mw, mh, r);
        const fg = ctx.createLinearGradient(x, y, x, y + mh);
        fg.addColorStop(0, p.frameGradTop);
        fg.addColorStop(1, p.frameGradBot);
        ctx.fillStyle = fg;
        ctx.fill();
        ctx.lineWidth = compact ? 0.8 : 1.25;
        ctx.strokeStyle = p.bezelStroke;
        ctx.stroke();
      }

      // Inner backlit dial face
      const pad = p.borderless ? 0 : (compact ? 1.2 : (p.lampTop ? 2.5 : 4));
      const dx = x + pad;
      const dy = y + pad;
      const dw = mw - pad * 2;
      const dh = mh - pad * 2;
      this._roundRect(ctx, dx, dy, dw, dh, Math.max(1, r - (p.borderless ? 0 : 1)));
      const dg = p.lampTop
        ? ctx.createRadialGradient(
            dx + dw * 0.5,
            dy + dh * 0.16,
            dw * 0.06,
            dx + dw * 0.5,
            dy + dh * 0.38,
            Math.max(dw, dh) * 0.86
          )
        : ctx.createRadialGradient(
            dx + dw * 0.5,
            dy + dh * 0.42,
            dw * 0.05,
            dx + dw * 0.5,
            dy + dh * 0.6,
            Math.max(dw, dh) * 0.78
          );
      dg.addColorStop(0, p.dialInner);
      dg.addColorStop(0.55, p.dialMid);
      dg.addColorStop(1, p.dialOuter);
      ctx.fillStyle = dg;
      ctx.fill();
      ctx.clip();

      if (p.borderless) {
        // Subtle recessed perimeter shadows so dial sits behind photographed chrome glass frame
        const psL = ctx.createLinearGradient(dx, dy, dx + 6, dy);
        psL.addColorStop(0, 'rgba(0,0,0,0.28)');
        psL.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = psL;
        ctx.fillRect(dx, dy, 6, dh);
        const psR = ctx.createLinearGradient(dx + dw - 6, dy, dx + dw, dy);
        psR.addColorStop(0, 'rgba(0,0,0,0)');
        psR.addColorStop(1, 'rgba(0,0,0,0.26)');
        ctx.fillStyle = psR;
        ctx.fillRect(dx + dw - 6, dy, 6, dh);
      }

      // Subtle inner top shadow for depth
      const shH = compact ? Math.min(6, dh * 0.25) : 18;
      const sh = ctx.createLinearGradient(dx, dy, dx, dy + shH);
      sh.addColorStop(0, 'rgba(0,0,0,0.34)');
      sh.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = sh;
      ctx.fillRect(dx, dy, dw, shH);

      // Arc geometry
      const cx = dx + dw / 2;
      const cy = dy + dh * (compact ? 1.28 : 1.18);
      const radius = Math.min(dw * (compact ? 0.54 : 0.46), dh * (compact ? 0.96 : 0.92));
      const aMin = -Math.PI / 2 - (compact ? 0.82 : 0.72); // -20 dB
      const aMax = -Math.PI / 2 + (compact ? 0.82 : 0.72); // +3 dB
      const zeroRatio = 0.72;
      const aZero = aMin + (aMax - aMin) * zeroRatio;

      // Main dark arc (-20 to 0)
      ctx.beginPath();
      ctx.arc(cx, cy, radius, aMin, aZero);
      ctx.strokeStyle = p.ink;
      ctx.lineWidth = compact ? 0.9 : 1.6;
      ctx.stroke();

      // Red overload arc (0 to +3)
      ctx.beginPath();
      ctx.arc(cx, cy, radius, aZero, aMax);
      ctx.strokeStyle = p.red;
      ctx.lineWidth = compact ? 1.8 : 3.2;
      ctx.stroke();

      // Scale ticks & dB labels
      const ticks = [
        { pos: 0.0, label: '-20', red: false },
        { pos: 0.24, label: '-10', red: false },
        { pos: 0.39, label: '-7', red: false },
        { pos: 0.51, label: '-5', red: false },
        { pos: 0.62, label: '-3', red: false },
        { pos: 0.72, label: '0', red: false },
        { pos: 0.82, label: '+1', red: true },
        { pos: 0.91, label: '+2', red: true },
        { pos: 1.0, label: '+3', red: true },
      ];
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      const fontSize = compact ? Math.max(5, Math.min(7, Math.round(dh * 0.22))) : Math.max(8, Math.min(11, Math.round(dw * 0.052)));
      ctx.font = `700 ${fontSize}px ui-monospace, "SF Mono", monospace`;

      for (const t of ticks) {
        const ang = aMin + (aMax - aMin) * t.pos;
        const rIn = radius - (compact ? 2.5 : 5);
        const rOut = radius + (compact ? (t.pos === 0 || t.pos === zeroRatio || t.pos === 1 ? 2.8 : 1.8) : (t.pos === 0 || t.pos === zeroRatio || t.pos === 1 ? 6 : 4));
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(ang) * rIn, cy + Math.sin(ang) * rIn);
        ctx.lineTo(cx + Math.cos(ang) * rOut, cy + Math.sin(ang) * rOut);
        ctx.strokeStyle = t.red ? p.red : p.ink;
        ctx.lineWidth = compact ? (t.pos === zeroRatio ? 1.1 : 0.7) : (t.pos === zeroRatio ? 1.8 : 1.1);
        ctx.stroke();

        // Hide crowding labels on very small meters
        if (compact || (dw < 85) || (dw < 155 && (t.label === '-7' || t.label === '-5' || t.label === '+1' || t.label === '+2'))) continue;
        const rLab = radius + (p.lampTop ? 9 : 14);
        ctx.fillStyle = t.red ? p.red : p.ink;
        ctx.fillText(t.label, cx + Math.cos(ang) * rLab, cy + Math.sin(ang) * rLab);
      }

      // Captions: dB + LEFT / RIGHT (omit inside tiny Revox bay since faceplate already labels channels)
      if (!compact && (!p.borderless || dh >= 46)) {
        ctx.fillStyle = p.ink;
        ctx.font = `700 ${Math.max(7, fontSize)}px ui-sans-serif, system-ui, sans-serif`;
        ctx.fillText(p.lampTop ? 'VU' : 'dB', cx, dy + dh * (p.lampTop ? 0.62 : 0.56));
        ctx.globalAlpha = 0.72;
        ctx.font = `700 ${Math.max(6, fontSize - 1)}px ui-monospace, monospace`;
        ctx.fillText(chLabel, cx, dy + dh * (p.lampTop ? 0.8 : 0.72));
        ctx.globalAlpha = 1;
      }

      // Optional Peak LED
      if (p.peakLed) {
        const lit = level > 0.82;
        const lx = dx + dw - 14;
        const ly = dy + 13;
        if (lit) {
          const glow = ctx.createRadialGradient(lx, ly, 1, lx, ly, 9);
          glow.addColorStop(0, 'rgba(255, 65, 65, 0.95)');
          glow.addColorStop(1, 'rgba(255, 65, 65, 0)');
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(lx, ly, 9, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.beginPath();
        ctx.arc(lx, ly, 3.2, 0, Math.PI * 2);
        ctx.fillStyle = lit ? '#ff3b30' : 'rgba(90, 20, 20, 0.45)';
        ctx.fill();
      }

      // Pivoting analog needle
      const nVal = Math.max(0, Math.min(1, level));
      const nAng = aMin + (aMax - aMin) * nVal;
      const nLen = radius + (compact ? 3.5 : 8);

      ctx.save();
      ctx.beginPath();
      ctx.moveTo(cx + 1, cy + 1);
      ctx.lineTo(cx + Math.cos(nAng) * nLen + 1, cy + Math.sin(nAng) * nLen + 1);
      ctx.strokeStyle = p.needleShadow;
      ctx.lineWidth = compact ? 1.5 : 2.6;
      ctx.lineCap = 'round';
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(nAng) * nLen, cy + Math.sin(nAng) * nLen);
      ctx.strokeStyle = p.needle;
      ctx.lineWidth = compact ? 1.05 : 2.0;
      ctx.lineCap = 'round';
      ctx.stroke();
      ctx.restore();

      // Bottom pivot cap dome
      ctx.beginPath();
      ctx.arc(cx, dy + dh + (compact ? 1 : 2), compact ? 4.5 : 16, Math.PI, Math.PI * 2);
      ctx.fillStyle = p.pivot;
      ctx.fill();

      // Glass diagonal sheen
      const sheen = ctx.createLinearGradient(dx, dy, dx + dw * 0.55, dy + dh * 0.85);
      sheen.addColorStop(0, 'rgba(255,255,255,0.2)');
      sheen.addColorStop(0.38, 'rgba(255,255,255,0.03)');
      sheen.addColorStop(0.4, 'rgba(255,255,255,0)');
      ctx.fillStyle = sheen;
      ctx.fillRect(dx, dy, dw, dh);

      ctx.restore();
    };

    const yPad = p.borderless ? 0 : (compact ? 0 : 2);
    drawSingle(0, yPad, meterW, h - yPad * 2, this.levelL, 'LEFT');
    drawSingle(meterW + gap, yPad, meterW, h - yPad * 2, this.levelR, 'RIGHT');
  }

  _drawScandiDb(ctx, w, h) {
    const compact = h < 56;
    this._roundRect(ctx, 0.5, 0.5, w - 1, h - 1, compact ? 6 : 8);
    ctx.fillStyle = 'rgba(8, 10, 14, 0.78)';
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.14)';
    ctx.stroke();

    const labelW = compact ? 13 : 16;
    const padL = (compact ? 8 : 14) + labelW;
    const padR = compact ? 10 : 16;
    const trackW = Math.max(60, w - padL - padR);
    const marks = [
      { pos: 0.0, label: '-60' },
      { pos: 0.36, label: '-24' },
      { pos: 0.62, label: '-12' },
      { pos: 0.82, label: '-6' },
      { pos: 1.0, label: '0 dB' },
    ];

    const scaleY = compact ? 4 : 7;
    const tickTop = compact ? 16 : 22;
    const tickBot = h - (compact ? 5 : 8);
    ctx.font = compact
      ? '500 8.5px ui-monospace, "SF Mono", monospace'
      : '500 10px ui-monospace, "SF Mono", monospace';
    ctx.fillStyle = 'rgba(242, 241, 238, 0.54)';
    ctx.textBaseline = 'top';
    for (const m of marks) {
      const mx = padL + trackW * m.pos;
      ctx.textAlign = m.pos === 0 ? 'left' : m.pos === 1 ? 'right' : 'center';
      ctx.fillText(m.label, mx, scaleY);
      ctx.fillStyle = 'rgba(255,255,255,0.12)';
      ctx.fillRect(Math.round(mx), tickTop, 1, Math.max(8, tickBot - tickTop));
      ctx.fillStyle = 'rgba(242, 241, 238, 0.54)';
    }

    const barH = compact ? 4 : 5;
    const drawBar = (y, level, peak, chLabel) => {
      ctx.font = compact
        ? '700 8px ui-monospace, "SF Mono", monospace'
        : '700 9px ui-monospace, "SF Mono", monospace';
      ctx.fillStyle = 'rgba(242, 241, 238, 0.48)';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(chLabel, compact ? 7 : 12, y + barH * 0.5);

      ctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
      ctx.fillRect(padL, y, trackW, barH);

      const lw = Math.max(0, Math.min(1, level)) * trackW;
      const splitX = trackW * 0.62;
      if (lw > 0) {
        ctx.fillStyle = '#eceae4';
        ctx.fillRect(padL, y, Math.min(lw, splitX), barH);
        if (lw > splitX) {
          ctx.fillStyle = '#e5b04a';
          ctx.fillRect(padL + splitX, y, lw - splitX, barH);
        }
      }
      if (peak > 0.02) {
        const px = padL + Math.min(1, peak) * trackW;
        ctx.fillStyle = peak > 0.62 ? '#f5b951' : '#ffffff';
        ctx.fillRect(px - 1, y - 1.5, 2, barH + 3);
      }
    };

    const yL = compact ? Math.round(h * 0.46) : Math.round(h * 0.52);
    const yR = compact ? Math.round(h * 0.72) : Math.round(h * 0.74);
    drawBar(yL, this.levelL, this.peakL, 'L');
    drawBar(yR, this.levelR, this.peakR, 'R');
  }

  _drawMiniTube(ctx, w, h) {
    const energy = this.playing ? (this.levelL + this.levelR) * 0.5 : 0.12;
    const padX = 8;
    const capW = 20;
    const tubeH = Math.min(34, h - 16);
    const tubeY = (h - tubeH) / 2;
    const gx = padX + capW;
    const gw = Math.max(60, w - (padX + capW) * 2);

    // Outer recessed slot
    this._roundRect(ctx, 1, 1, w - 2, h - 2, 10);
    ctx.fillStyle = 'rgba(10, 7, 5, 0.78)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(224, 145, 82, 0.24)';
    ctx.lineWidth = 1;
    ctx.stroke();

    // Metal end caps
    const capGrad = ctx.createLinearGradient(0, tubeY, 0, tubeY + tubeH);
    capGrad.addColorStop(0, '#5a4d44');
    capGrad.addColorStop(0.45, '#2b231e');
    capGrad.addColorStop(1, '#120d0a');
    ctx.fillStyle = capGrad;
    this._roundRect(ctx, padX, tubeY, capW + 3, tubeH, 5);
    ctx.fill();
    this._roundRect(ctx, gx + gw - 3, tubeY, capW + 3, tubeH, 5);
    ctx.fill();

    // Glass capsule body
    ctx.save();
    this._roundRect(ctx, gx, tubeY + 1, gw, tubeH - 2, 5);
    ctx.fillStyle = 'rgba(26, 18, 12, 0.92)';
    ctx.fill();
    ctx.clip();

    // Ambient filament glow radiating horizontally
    const glowGrad = ctx.createRadialGradient(
      gx + gw * 0.5,
      tubeY + tubeH * 0.5,
      2,
      gx + gw * 0.5,
      tubeY + tubeH * 0.5,
      gw * (0.28 + energy * 0.32)
    );
    const alpha = Math.min(0.95, 0.26 + energy * 0.68);
    glowGrad.addColorStop(0, `rgba(255, 214, 130, ${alpha})`);
    glowGrad.addColorStop(0.35, `rgba(232, 125, 42, ${alpha * 0.72})`);
    glowGrad.addColorStop(1, 'rgba(180, 65, 10, 0)');
    ctx.fillStyle = glowGrad;
    ctx.fillRect(gx, tubeY, gw, tubeH);

    // Internal anode grid bars
    ctx.strokeStyle = 'rgba(255, 210, 150, 0.16)';
    ctx.lineWidth = 1;
    const steps = 10;
    for (let i = 1; i < steps; i++) {
      const ix = gx + (gw / steps) * i;
      ctx.beginPath();
      ctx.moveTo(ix, tubeY + 5);
      ctx.lineTo(ix, tubeY + tubeH - 5);
      ctx.stroke();
    }

    // Bright tungsten heater wire
    const coreH = 2.5 + energy * 2.5;
    ctx.fillStyle = `rgba(255, 232, 175, ${0.45 + energy * 0.55})`;
    ctx.fillRect(gx + 10, tubeY + tubeH * 0.5 - coreH / 2, gw - 20, coreH);

    // Glass top reflection
    const spec = ctx.createLinearGradient(0, tubeY, 0, tubeY + tubeH * 0.45);
    spec.addColorStop(0, 'rgba(255,255,255,0.28)');
    spec.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = spec;
    ctx.fillRect(gx, tubeY + 2, gw, tubeH * 0.42);
    ctx.restore();

    // Subtle glass outline
    this._roundRect(ctx, gx, tubeY + 1, gw, tubeH - 2, 5);
    ctx.strokeStyle = 'rgba(255, 224, 185, 0.28)';
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  _drawMagicEye(ctx, w, h) {
    const r = Math.min(4, h * 0.28);
    ctx.save();
    this._roundRect(ctx, 0, 0, w, h, r);
    ctx.fillStyle = '#050a07';
    ctx.fill();
    ctx.clip();

    const active = this.playing || this.levelL > 0.005 || this.levelR > 0.005;
    if (active) {
      const eL = Math.max(0, Math.min(1, this.levelL * 0.72 + this.levelR * 0.28));
      const eR = Math.max(0, Math.min(1, this.levelR * 0.72 + this.levelL * 0.28));
      const lenL = w * (0.17 + eL * 0.345);
      const lenR = w * (0.17 + eR * 0.345);

      ctx.save();
      ctx.shadowColor = 'rgba(46, 255, 128, 0.85)';
      ctx.shadowBlur = Math.max(6, h * 0.45);

      const gL = ctx.createLinearGradient(0, 0, lenL, 0);
      gL.addColorStop(0, '#0ca848');
      gL.addColorStop(0.68, '#26f06e');
      gL.addColorStop(1, '#a8ffcb');
      ctx.fillStyle = gL;
      ctx.fillRect(0, 1, lenL, Math.max(1, h - 2));

      const xR = w - lenR;
      const gR = ctx.createLinearGradient(w, 0, xR, 0);
      gR.addColorStop(0, '#0ca848');
      gR.addColorStop(0.68, '#26f06e');
      gR.addColorStop(1, '#a8ffcb');
      ctx.fillStyle = gR;
      ctx.fillRect(xR, 1, lenR, Math.max(1, h - 2));
      ctx.restore();

      if (lenL + lenR >= w * 0.96) {
        const cx = w * 0.5;
        const flareW = Math.max(6, w * 0.14);
        const fg = ctx.createRadialGradient(cx, h * 0.5, 0.5, cx, h * 0.5, flareW);
        fg.addColorStop(0, 'rgba(215, 255, 232, 0.55)');
        fg.addColorStop(1, 'rgba(46, 255, 128, 0)');
        ctx.fillStyle = fg;
        ctx.fillRect(cx - flareW, 0, flareW * 2, h);
      }
    } else {
      const standW = w * 0.15;
      ctx.fillStyle = 'rgba(22, 128, 62, 0.28)';
      ctx.fillRect(0, 1, standW, Math.max(1, h - 2));
      ctx.fillRect(w - standW, 1, standW, Math.max(1, h - 2));
    }

    // Inner-cavity top/bottom shadow
    const shTop = ctx.createLinearGradient(0, 0, 0, h * 0.34);
    shTop.addColorStop(0, 'rgba(0, 0, 0, 0.56)');
    shTop.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = shTop;
    ctx.fillRect(0, 0, w, h * 0.34);

    const shBot = ctx.createLinearGradient(0, h, 0, h * 0.68);
    shBot.addColorStop(0, 'rgba(0, 0, 0, 0.58)');
    shBot.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = shBot;
    ctx.fillRect(0, h * 0.68, w, h * 0.32);

    // Curved glass top specular highlight
    const spec = ctx.createLinearGradient(0, 0, 0, h * 0.38);
    spec.addColorStop(0, 'rgba(255, 255, 255, 0.24)');
    spec.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = spec;
    ctx.fillRect(1, 1, Math.max(0, w - 2), h * 0.38);

    ctx.restore();
  }
}
