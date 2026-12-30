import { formatTime } from './api.js';
import { t } from './i18n.js';
import { parseLrc } from './lyrics.js';

/**
 * Build a continuous timeline from LRC lines, inserting intro & long instrumental
 * segments so the CNN-style ticker scrolls smoothly from 0:00 to track end and
 * lands on every lyric line at its exact timestamp.
 */
export function buildZenTimeline(lines, { artist = '', title = '', album = '', badge = '', duration = 0 } = {}) {
  if (!Array.isArray(lines) || !lines.length) return [];
  const timeline = [];
  const firstTime = Number(lines[0].time) || 0;

  // Fill intro before the first sung line (e.g. Pink Floyd - Time starts at 2:18)
  if (firstTime > 1.5) {
    const labelParts = [];
    if (artist || title) labelParts.push([artist, title].filter(Boolean).join(' — '));
    if (album) labelParts.push(album);
    if (badge) labelParts.push(badge);
    const introMsg = labelParts.length ? labelParts.join('  •  ') : t('zen.intro');
    const startsAt = t('zen.lyrics_start_at', { time: formatTime(firstTime) });

    const slotCount = Math.max(1, Math.min(10, Math.round(firstTime / 18)));
    const slotDur = firstTime / slotCount;
    for (let s = 0; s < slotCount; s++) {
      let text;
      if (s === 0) text = `♪ ${t('zen.intro')}: ${introMsg}  •  ${startsAt}`;
      else if (s === slotCount - 1) text = `♪ ${t('zen.lyrics_coming', { time: formatTime(firstTime) })}`;
      else if (s % 2 === 1) text = `♪ ${introMsg}`;
      else text = `♪ ${startsAt}`;
      timeline.push({
        time: s * slotDur,
        endTime: (s + 1) * slotDur,
        text,
        isInstrumental: true,
      });
    }
  }

  for (let i = 0; i < lines.length; i++) {
    const cur = lines[i];
    const start = Number(cur.time) || 0;
    const nextStart =
      i + 1 < lines.length
        ? Number(lines[i + 1].time) || start + 5
        : Math.max(start + 5, Number(duration) || start + 8);
    const gap = Math.max(0.6, nextStart - start);
    const singDur = Math.max(2.5, Math.min(gap, (cur.text || '').length * 0.11 + 1.8));

    if (gap > singDur + 7.5 && i + 1 < lines.length) {
      // Sung line followed by an instrumental/solo bridge
      const bridgeStart = start + singDur;
      timeline.push({
        time: start,
        endTime: bridgeStart,
        text: cur.text,
        isInstrumental: false,
      });
      const bridgeDur = nextStart - bridgeStart;
      const bSlots = Math.max(1, Math.min(8, Math.round(bridgeDur / 16)));
      const bStep = bridgeDur / bSlots;
      for (let b = 0; b < bSlots; b++) {
        timeline.push({
          time: bridgeStart + b * bStep,
          endTime: bridgeStart + (b + 1) * bStep,
          text: b === 0 ? `♪ ${t('zen.instrumental_part')} ♪` : '♪ • ♪',
          isInstrumental: true,
        });
      }
    } else {
      timeline.push({
        time: start,
        endTime: nextStart,
        text: cur.text,
        isInstrumental: false,
      });
    }
  }

  return timeline;
}

export class ZenModeController {
  constructor({ onPrev, onToggle, onNext, onSeek } = {}) {
    this.onPrev = onPrev;
    this.onToggle = onToggle;
    this.onNext = onNext;
    this.onSeek = onSeek;

    this.overlay = document.getElementById('zen-overlay');
    this.bgEl = document.getElementById('zen-bg');
    this.bgBlurEl = document.getElementById('zen-bg-blur');
    this.trackLabelEl = document.getElementById('zen-track-label');
    this.timeEl = document.getElementById('zen-time');
    this.progressEl = document.querySelector('.zen-progress');
    this.progressFillEl = document.getElementById('zen-progress-fill');
    this.viewportEl = document.getElementById('zen-ticker-viewport');
    this.trackEl = document.getElementById('zen-ticker-track');
    this.iconPlayEl = document.getElementById('zen-icon-play');
    this.iconPauseEl = document.getElementById('zen-icon-pause');
    this.fitBtnEl = document.getElementById('zen-fit-btn');
    this.albumBtnEl = document.getElementById('zen-open-album');

    this.openState = false;
    this.fitContain = true;
    this.overlay?.classList.add('fit-contain');
    if (this.fitBtnEl) this.fitBtnEl.textContent = t('zen.fill');
    this.isPlaying = false;
    this.mode = 'marquee'; // 'lrc' | 'marquee'
    this.parsedLrc = [];
    this.timeline = [];
    this.plainText = '';
    this.trackInfo = { artist: '', title: '', album: '', badge: '' };
    this.fallbackInfo = '';
    this.segments = [];
    this.activeIdx = -1;
    this.currentX = 0;
    this.marqueeX = 0;
    this.halfWidth = 0;
    this.lastFrameTs = 0;
    this.marqueeRaf = null;
    this.lastElapsed = 0;
    this.lastDuration = 0;
    this.lastLyricsSignature = '';
    this.isLive = false;
    this.badgeTagEl = document.querySelector('.zen-badge-tag');

    this._bindControls();
    this._bindResize();
  }

  _bindControls() {
    document.getElementById('zen-prev')?.addEventListener('click', () => this.onPrev?.());
    document.getElementById('zen-toggle')?.addEventListener('click', () => this.onToggle?.());
    document.getElementById('zen-next')?.addEventListener('click', () => this.onNext?.());
    this.fitBtnEl?.addEventListener('click', () => this.toggleFit());
    document.getElementById('zen-fs-btn')?.addEventListener('click', () => this.toggleFullscreen());
    this.progressEl?.addEventListener('click', (ev) => {
      if (this.isLive || !this.lastDuration || !this.onSeek) return;
      const rect = this.progressEl.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (ev.clientX - rect.left) / Math.max(1, rect.width)));
      this.onSeek(ratio * this.lastDuration);
    });
  }

  _bindResize() {
    const remeasure = () => {
      if (!this.openState) return;
      if (this.mode === 'lrc') {
        this._measureSegments();
        this._applyLrcPosition(this.lastElapsed, true);
      } else {
        this._measureMarquee();
      }
    };
    window.addEventListener('resize', remeasure);
    if (typeof ResizeObserver !== 'undefined' && this.viewportEl) {
      new ResizeObserver(remeasure).observe(this.viewportEl);
    }
  }

  isOpen() {
    return this.openState;
  }

  open() {
    if (!this.overlay) return;
    this.openState = true;
    this.overlay.hidden = false;
    document.body.classList.add('zen-open');
    requestAnimationFrame(() => {
      if (this.mode === 'lrc') {
        this._measureSegments();
        this._applyLrcPosition(this.lastElapsed, true);
      } else {
        this._measureMarquee();
        this._ensureMarqueeLoop();
      }
    });
  }

  close() {
    if (!this.overlay) return;
    this.openState = false;
    this.overlay.hidden = true;
    document.body.classList.remove('zen-open');
    this._stopMarqueeLoop();
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    }
  }

  toggleFit() {
    if (!this.overlay) return;
    this.fitContain = !this.fitContain;
    this.overlay.classList.toggle('fit-contain', this.fitContain);
    if (this.fitBtnEl) {
      this.fitBtnEl.textContent = this.fitContain ? t('zen.fill') : t('zen.full');
    }
  }

  refreshLanguage() {
    if (this.fitBtnEl) {
      this.fitBtnEl.textContent = this.fitContain ? t('zen.fill') : t('zen.full');
    }
    if (this.badgeTagEl) {
      this.badgeTagEl.textContent = this.isLive ? t('zen.tag_radio') : t('zen.tag_lyrics');
    }
    if (this.trackLabelEl && !this.trackInfo.title && !this.trackInfo.artist) {
      this.trackLabelEl.textContent = t('zen.no_track');
    }
  }

  toggleFullscreen() {
    if (!this.overlay) return;
    try {
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(() => {});
      } else if (this.overlay.requestFullscreen) {
        this.overlay.requestFullscreen().catch(() => {});
      }
    } catch {
      // ignore on iOS Safari where fullscreen may be unavailable
    }
  }

  _buildFallbackText(playerState, albumMeta, artistMeta) {
    const tr = playerState?.track;
    if (!tr) return t('zen.fallback_empty');
    const parts = [];
    if (tr.artist) parts.push(tr.artist);
    if (tr.title) parts.push(tr.title);
    if (tr.album) {
      parts.push(tr.date ? `${tr.album} (${String(tr.date).slice(0, 4)})` : tr.album);
    }
    const badge = playerState?.format?.badge;
    if (badge) parts.push(badge);
    const bio = (albumMeta?.bio || artistMeta?.bio || '').replace(/\s+/g, ' ').trim();
    if (bio) parts.push(bio);
    return parts.join('   •   ');
  }

  updateState(playerState, coverImgUrl, albumMeta = null, artistMeta = null) {
    this.isPlaying = playerState?.state === 'play';
    this.isLive = playerState?.playback_context === 'radio';
    if (this.badgeTagEl) {
      this.badgeTagEl.textContent = this.isLive ? t('zen.tag_radio') : t('zen.tag_lyrics');
    }
    if (this.bgEl && coverImgUrl) {
      const bgVal = `url("${coverImgUrl}")`;
      if (this.bgEl.dataset.src !== coverImgUrl) {
        this.bgEl.dataset.src = coverImgUrl;
        this.bgEl.style.backgroundImage = bgVal;
        if (this.bgBlurEl) this.bgBlurEl.style.backgroundImage = bgVal;
      }
    }
    const tr = playerState?.track;
    const prevKey = `${this.trackInfo.artist}::${this.trackInfo.title}`;
    const nextKey = tr ? `${tr.artist || ''}::${tr.title || ''}` : '';
    this.trackInfo = {
      artist: tr?.artist || '',
      title: tr?.title || '',
      album: tr?.album || '',
      badge: playerState?.format?.badge || '',
    };
    if (this.trackLabelEl) {
      this.trackLabelEl.textContent = tr ? `${tr.artist || ''} — ${tr.title || ''}` : t('zen.no_track');
    }
    if (this.albumBtnEl) {
      this.albumBtnEl.hidden = Boolean(this.isLive || playerState?.source === 'airplay' || !tr?.album);
    }
    this.iconPlayEl?.toggleAttribute('hidden', this.isPlaying);
    this.iconPauseEl?.toggleAttribute('hidden', !this.isPlaying);

    const isEnded = Boolean(playerState?.track_ended || (playerState?.state === 'stop' && tr && !this.isLive));
    this.fallbackInfo = this._buildFallbackText(playerState, albumMeta, artistMeta);
    if (isEnded) {
      if (this.mode !== 'marquee' || this.trackEl?.dataset.marqueeText !== this.fallbackInfo) {
        this._renderMarquee(this.fallbackInfo);
      }
    } else if (!this.parsedLrc.length && !this.plainText) {
      if (this.mode !== 'marquee' || this.trackEl?.dataset.marqueeText !== this.fallbackInfo) {
        this._renderMarquee(this.fallbackInfo);
      }
    } else if (this.parsedLrc.length && (prevKey !== nextKey || (this.isPlaying && this.mode === 'marquee'))) {
      // Refresh intro label for new track or restore LRC when playback resumes
      this._renderLrc(this.parsedLrc);
    }
    if (this.openState && this.mode === 'marquee') {
      this._ensureMarqueeLoop();
    }
  }

  setLyrics(lyricsData, fallbackInfo = '') {
    if (fallbackInfo) this.fallbackInfo = fallbackInfo;
    const synced = (lyricsData?.synced_lrc || '').trim();
    const plain = (lyricsData?.plain_lyrics || '').trim();
    const sig = `${this.trackInfo.artist}::${this.trackInfo.title}::${synced.length}:${plain.length}:${synced.slice(0, 32)}`;
    if (sig === this.lastLyricsSignature && (synced || plain)) return;
    this.lastLyricsSignature = sig;

    this.parsedLrc = parseLrc(synced);
    this.plainText = plain;
    this.activeIdx = -1;

    if (this.parsedLrc.length > 0) {
      this._renderLrc(this.parsedLrc);
    } else if (plain) {
      const joined = plain
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean)
        .join('   •   ');
      this._renderMarquee(joined);
    } else {
      this._renderMarquee(this.fallbackInfo || t('zen.default_msg'));
    }
  }

  _renderLrc(lines) {
    if (!this.trackEl) return;
    this._stopMarqueeLoop();
    this.mode = 'lrc';
    this.currentX = 0;
    this.timeline = buildZenTimeline(lines, {
      ...this.trackInfo,
      duration: this.lastDuration,
    });
    this.trackEl.classList.remove('is-marquee');
    this.trackEl.replaceChildren();

    const frag = document.createDocumentFragment();
    this.timeline.forEach((entry, i) => {
      if (i > 0) {
        const sep = document.createElement('span');
        sep.className = 'zen-lyric-sep';
        sep.setAttribute('aria-hidden', 'true');
        sep.textContent = '•';
        frag.appendChild(sep);
      }
      const span = document.createElement('span');
      span.className = `zen-lyric-seg${entry.isInstrumental ? ' instrumental' : ''}`;
      span.dataset.idx = String(i);
      span.textContent = entry.text;
      span.addEventListener('click', () => this.onSeek?.(entry.time));
      frag.appendChild(span);
    });
    this.trackEl.appendChild(frag);
    this.trackEl.style.transform = 'translate3d(0, 0, 0)';

    requestAnimationFrame(() => {
      this._measureSegments();
      if (this.openState) this._applyLrcPosition(this.lastElapsed, true);
    });
  }

  _measureSegments() {
    if (!this.trackEl || !this.timeline.length) {
      this.segments = [];
      return;
    }
    const nodes = [...this.trackEl.querySelectorAll('.zen-lyric-seg')];
    this.segments = nodes.map((node, i) => {
      const entry = this.timeline[i];
      const stride =
        i + 1 < nodes.length
          ? Math.max(1, nodes[i + 1].offsetLeft - node.offsetLeft)
          : node.offsetWidth + 48;
      return {
        el: node,
        left: node.offsetLeft,
        width: node.offsetWidth,
        stride,
        time: entry.time,
        endTime: entry.endTime,
        isInstrumental: Boolean(entry.isInstrumental),
      };
    });
  }

  _renderMarquee(text) {
    if (!this.trackEl) return;
    this.mode = 'marquee';
    this.segments = [];
    this.timeline = [];
    this.activeIdx = -1;
    this.marqueeX = 0;
    this.trackEl.classList.add('is-marquee');
    this.trackEl.replaceChildren();

    const clean = (text || t('zen.default_msg')).trim();
    this.trackEl.dataset.marqueeText = text || '';
    const copy1 = document.createElement('span');
    copy1.className = 'zen-marquee-copy';
    copy1.textContent = `${clean}     •     `;
    const copy2 = document.createElement('span');
    copy2.className = 'zen-marquee-copy';
    copy2.setAttribute('aria-hidden', 'true');
    copy2.textContent = `${clean}     •     `;
    this.trackEl.append(copy1, copy2);
    this.trackEl.style.transform = 'translate3d(0, 0, 0)';

    requestAnimationFrame(() => {
      this._measureMarquee();
      if (this.openState) this._ensureMarqueeLoop();
    });
  }

  _measureMarquee() {
    if (!this.trackEl) return;
    const first = this.trackEl.querySelector('.zen-marquee-copy');
    this.halfWidth = first ? first.offsetWidth : 0;
  }

  _ensureMarqueeLoop() {
    if (this.marqueeRaf !== null || !this.openState || this.mode !== 'marquee') return;
    this.lastFrameTs = performance.now();
    const step = (ts) => {
      this.marqueeRaf = null;
      if (!this.openState || this.mode !== 'marquee') return;
      const dt = Math.min(0.1, Math.max(0, (ts - this.lastFrameTs) / 1000));
      this.lastFrameTs = ts;
      if (this.isPlaying && this.halfWidth > 0 && this.trackEl) {
        this.marqueeX += 72 * dt; // CNN breaking-news cruise speed
        if (this.marqueeX >= this.halfWidth) {
          this.marqueeX -= this.halfWidth;
        }
        this.trackEl.style.transform = `translate3d(${-this.marqueeX}px, 0, 0)`;
      }
      this.marqueeRaf = requestAnimationFrame(step);
    };
    this.marqueeRaf = requestAnimationFrame(step);
  }

  _stopMarqueeLoop() {
    if (this.marqueeRaf !== null) {
      cancelAnimationFrame(this.marqueeRaf);
      this.marqueeRaf = null;
    }
  }

  _applyLrcPosition(elapsed, snap = false) {
    if (!this.trackEl || !this.viewportEl || !this.timeline.length) return;
    if (!this.segments.length || (this.segments[0].width === 0 && this.viewportEl.clientWidth > 0)) {
      this._measureSegments();
    }
    if (!this.segments.length) return;

    let idx = 0;
    for (let i = 0; i < this.segments.length; i++) {
      if (this.segments[i].time <= elapsed + 0.08) idx = i;
      else break;
    }
    if (idx !== this.activeIdx) {
      if (this.activeIdx >= 0 && this.segments[this.activeIdx]) {
        this.segments[this.activeIdx].el.classList.remove('active');
      }
      this.activeIdx = idx;
      if (this.segments[idx]) {
        this.segments[idx].el.classList.add('active');
      }
    }

    const seg = this.segments[idx];
    const span = Math.max(0.5, seg.endTime - seg.time);
    const frac = Math.max(0, Math.min(1, (elapsed - seg.time) / span));
    const viewW = this.viewportEl.clientWidth || 640;
    const anchor = viewW * 0.2;
    const targetX = seg.left + seg.stride * frac - anchor;

    if (snap || Math.abs(targetX - this.currentX) > viewW * 0.9) {
      this.currentX = targetX;
    } else {
      this.currentX += (targetX - this.currentX) * 0.16;
    }
    this.trackEl.style.transform = `translate3d(${-this.currentX}px, 0, 0)`;
  }

  updateTime(elapsed, duration) {
    this.lastElapsed = Number(elapsed) || 0;
    this.lastDuration = Number(duration) || 0;
    const liveMode = this.isLive || (this.lastDuration <= 0 && this.isPlaying);
    if (this.timeEl) {
      this.timeEl.textContent = liveMode
        ? `${formatTime(this.lastElapsed)} • ${t('pb.live')}`
        : `${formatTime(this.lastElapsed)} / ${formatTime(this.lastDuration)}`;
    }
    if (this.progressFillEl) {
      const pct = liveMode
        ? 100
        : this.lastDuration > 0
          ? Math.min(100, (this.lastElapsed / this.lastDuration) * 100)
          : 0;
      this.progressFillEl.style.width = `${pct.toFixed(2)}%`;
    }
    if (!this.openState) return;
    if (this.mode === 'lrc') {
      this._applyLrcPosition(this.lastElapsed, false);
    } else if (this.mode === 'marquee') {
      this._ensureMarqueeLoop();
    }
  }
}
