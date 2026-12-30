// Precíziós WebSocket kapcsolat és drift-mentes Progress Bar Óra
export class PrecisionSyncClient {
  constructor({ onState, onQueue, onProgress, onConnection, onCoverJob, onCueJob, onCueScan, onTimerEvent, onHealthJob, onVu, onLibraryUpdated }) {
    this.onState = onState;
    this.onQueue = onQueue;
    this.onProgress = onProgress;
    this.onConnection = onConnection;
    this.onCoverJob = onCoverJob;
    this.onCueJob = onCueJob;
    this.onCueScan = onCueScan;
    this.onTimerEvent = onTimerEvent;
    this.onHealthJob = onHealthJob;
    this.onVu = onVu;
    this.onLibraryUpdated = onLibraryUpdated;

    this.ws = null;
    this.backoffMs = 800;
    this.reconnectTimer = null;
    this.connected = false;

    // Monotonic clock anchor for frame-accurate progress bar
    this.playbackState = 'stop';
    this.anchorElapsed = 0;
    this.anchorPerfNow = performance.now();
    this.duration = 0;
    this.isScrubbing = false;
    this.rafId = null;

    this._bindLifecycle();
  }

  _bindLifecycle() {
    const resync = () => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send('sync');
      } else {
        this.connect();
      }
    };
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) resync();
    });
    window.addEventListener('pageshow', resync);
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const url = `${proto}//${location.host}/ws`;
    try {
      this.ws = new WebSocket(url);
    } catch {
      this._scheduleReconnect();
      return;
    }

    this.ws.addEventListener('open', () => {
      this.connected = true;
      this.backoffMs = 800;
      this.onConnection?.(true);
    });

    this.ws.addEventListener('message', (ev) => {
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === 'state' && msg.data) {
        this.applyAnchor(msg.data);
        this.onState?.(msg.data);
      } else if (msg.type === 'sync' && msg.data) {
        this.applyAnchor(msg.data);
      } else if (msg.type === 'queue' && Array.isArray(msg.data)) {
        this.onQueue?.(msg.data);
      } else if (msg.type === 'cover_job' && msg.data) {
        this.onCoverJob?.(msg.data);
      } else if (msg.type === 'cue_job' && msg.data) {
        this.onCueJob?.(msg.data);
      } else if (msg.type === 'cue_scan' && msg.data) {
        this.onCueScan?.(msg.data);
      } else if (msg.type === 'timer_event' && msg.data) {
        this.onTimerEvent?.(msg.data);
      } else if (msg.type === 'health_job' && msg.data) {
        this.onHealthJob?.(msg.data);
      } else if (msg.type === 'vu') {
        this.onVu?.(msg);
      } else if (msg.type === 'library_updated') {
        this.onLibraryUpdated?.(msg);
      }
    });

    this.ws.addEventListener('close', () => {
      this.connected = false;
      this.onConnection?.(false);
      this._scheduleReconnect();
    });

    this.ws.addEventListener('error', () => {
      this.ws?.close();
    });
  }

  _scheduleReconnect() {
    clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, this.backoffMs);
    this.backoffMs = Math.min(this.backoffMs * 1.5, 10000);
  }

  applyAnchor(stateData) {
    const serverElapsed = Number(stateData.elapsed) || 0;
    const dur = Number(stateData.duration) || 0;
    this.playbackState = stateData.state || 'stop';
    this.duration = dur;

    // Account for network transit when server timestamp is available
    let transitComp = 0;
    if (stateData.sync_at_ms && this.playbackState === 'play') {
      const diffSec = (Date.now() - Number(stateData.sync_at_ms)) / 1000;
      if (diffSec > 0 && diffSec < 1.5) transitComp = diffSec;
    }
    this.anchorElapsed = Math.min(serverElapsed + transitComp, dur || serverElapsed + transitComp);
    this.anchorPerfNow = performance.now();

    if (!this.isScrubbing) {
      this.onProgress?.(this.getElapsed(), this.duration);
    }
    this._ensureRaf();
  }

  getElapsed() {
    if (this.playbackState === 'play') {
      const val = this.anchorElapsed + (performance.now() - this.anchorPerfNow) / 1000;
      return this.duration > 0 ? Math.min(Math.max(0, val), this.duration) : Math.max(0, val);
    }
    if (this.playbackState === 'pause') {
      return Math.max(0, this.duration > 0 ? Math.min(this.anchorElapsed, this.duration) : this.anchorElapsed);
    }
    return 0;
  }

  setScrubbing(flag) {
    this.isScrubbing = flag;
    if (!flag) {
      this.onProgress?.(this.getElapsed(), this.duration);
    }
  }

  _ensureRaf() {
    if (this.rafId !== null) return;
    const loop = () => {
      this.rafId = null;
      if (!this.isScrubbing && this.playbackState === 'play') {
        this.onProgress?.(this.getElapsed(), this.duration);
        this.rafId = requestAnimationFrame(loop);
      }
    };
    if (this.playbackState === 'play') {
      this.rafId = requestAnimationFrame(loop);
    }
  }

  requestSync() {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send('sync');
    }
  }
}
