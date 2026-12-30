// LRC szinkronizált dalszöveg feldolgozó és megjelenítő
import { t } from './i18n.js?v=55';

const TIME_RE = /\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]/g;

export function parseLrc(lrcText) {
  if (!lrcText) return [];
  const lines = [];
  for (const rawLine of lrcText.split(/\r?\n/)) {
    const timestamps = [];
    let m;
    TIME_RE.lastIndex = 0;
    while ((m = TIME_RE.exec(rawLine)) !== null) {
      const min = Number(m[1]);
      const sec = Number(m[2]);
      const msRaw = m[3] || '0';
      const frac = Number(msRaw.padEnd(3, '0')) / 1000;
      timestamps.push(min * 60 + sec + frac);
    }
    const text = rawLine.replace(TIME_RE, '').trim();
    if (timestamps.length && text) {
      for (const ts of timestamps) {
        lines.push({ time: ts, text });
      }
    }
  }
  lines.sort((a, b) => a.time - b.time);
  return lines;
}

export class LyricsController {
  constructor(onSeek) {
    this.onSeek = onSeek;
    this.parsed = [];
    this.plain = '';
    this.instrumental = false;
    this.activeIdx = -1;
    this.container = null;
  }

  setData(container, data) {
    this.container = container;
    this.parsed = parseLrc(data?.synced_lrc || '');
    this.plain = data?.plain_lyrics || '';
    this.instrumental = Boolean(data?.instrumental);
    this.activeIdx = -1;
    this.render();
  }

  render() {
    if (!this.container) return;
    if (this.instrumental) {
      this.container.innerHTML = `<div class="empty-state">${t('lyrics.instrumental')}</div>`;
      return;
    }
    if (this.parsed.length) {
      const wrap = document.createElement('div');
      wrap.className = 'lyrics-list';
      this.parsed.forEach((line, idx) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'lyric-line';
        btn.dataset.idx = String(idx);
        btn.textContent = line.text;
        btn.addEventListener('click', () => this.onSeek?.(line.time));
        wrap.appendChild(btn);
      });
      this.container.replaceChildren(wrap);
      return;
    }
    if (this.plain) {
      const hint = document.createElement('div');
      hint.className = 'lyrics-plain-hint';
      hint.textContent = t('lyrics.plain_hint');
      const div = document.createElement('div');
      div.className = 'lyrics-plain';
      div.textContent = this.plain;
      this.container.replaceChildren(hint, div);
      return;
    }
    this.container.innerHTML = `<div class="empty-state">${t('lyrics.not_found')}</div>`;
  }

  updateTime(elapsed) {
    if (!this.container || !this.parsed.length) return;
    let nextIdx = -1;
    for (let i = 0; i < this.parsed.length; i++) {
      if (this.parsed[i].time <= elapsed + 0.15) nextIdx = i;
      else break;
    }
    if (nextIdx === this.activeIdx) return;
    const prev = this.container.querySelector('.lyric-line.active');
    if (prev) prev.classList.remove('active');
    this.activeIdx = nextIdx;
    if (nextIdx >= 0) {
      const cur = this.container.querySelector(`.lyric-line[data-idx="${nextIdx}"]`);
      if (cur) {
        cur.classList.add('active');
        cur.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }
  }
}
