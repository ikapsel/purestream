import {
  RADIO_FALLBACK_IMG,
  api,
  artistImageUrl,
  bumpCoverVersion,
  coverUrl,
  formatTime,
  radioLogoUrl,
} from './api.js?v=39';
import {
  LANGUAGE_OPTIONS,
  applyStaticI18n,
  formatLocalizedTrigger,
  getLang,
  setLang,
  t,
} from './i18n.js?v=59';
import { LyricsController } from './lyrics.js?v=2';
import {
  DEFAULT_THEME,
  THEME_DEFAULTS_MAP,
  applyTheme,
  bindCrossTabThemeListener,
  extractCoverColor,
  installDialogClosedByFallback,
  loadStoredTheme,
  normalizeThemeId,
  syncSliderVars,
} from './themes.js?v=40';
import { VUMeter } from './vu.js?v=53';
import { PrecisionSyncClient } from './ws.js?v=34';
import { ZenModeController } from './zen.js?v=24';

const COMPILATIONS_KEY = '__compilations__';
const ALPHA_INDEX_ORDER = [
  '#', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M',
  'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z',
];
let _artistsScrollObserver = null;
let _artistsScrollEndHandler = null;

function _artistIndexBucket(name) {
  const clean = String(name || '')
    .trim()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase();
  const ch = clean.charAt(0);
  return ch >= 'A' && ch <= 'Z' ? ch : '#';
}

function _cleanupArtistsScrollTracking() {
  if (_artistsScrollObserver) {
    _artistsScrollObserver.disconnect();
    _artistsScrollObserver = null;
  }
  if (_artistsScrollEndHandler) {
    el('main-content')?.removeEventListener('scrollend', _artistsScrollEndHandler);
    _artistsScrollEndHandler = null;
  }
}

const state = {
  view: 'now-playing',
  sideTab: 'queue',
  player: null,
  lastPlayedTrack: null,
  queue: [],
  albums: [],
  albumsCache: null,
  albumsCacheAt: 0,
  artists: [],
  artistsCache: null,
  artistsCacheAt: 0,
  albumRenderToken: 0,
  npRenderSig: '',
  queueRenderSig: '',
  lastSeekText: '',
  lastDurText: '',
  lastSeekSliderAt: 0,
  genres: [],
  selectedAlbum: null,
  albumBackContext: null,
  selectedArtist: null,
  artistsReturnTo: null,
  albumFilter: { q: '', hires: false, genre: '', decade: '', unplayed: false, dr_min: 0, favorites_only: false, sort: 'album' },
  availableDecades: [],
  folderPath: '',
  theme: loadStoredTheme(),
  customThemes: [],
  currentTrackKey: '',
  currentAlbumKey: '',
  albumMeta: null,
  artistMeta: null,
  trackMeta: null,
  trackMetaLoading: false,
  lyricsData: null,
  lyricsLoadingKey: '',
  lyricsTranslateHu: (() => {
    try { return localStorage.getItem('purestream-lyrics-translate-hu') === '1'; } catch { return false; }
  })(),
  lyricsTranslatedData: null,
  lyricsTranslating: false,
  dspState: null,
  healthJob: null,
  editingNasId: null,
  nasMounts: [],
  coverScan: null,
  coverJob: null,
  lastCoverHits: 0,
  lastVinylAlbumKey: '',
  lastVinylSide: '',
  vinylFlipTimer: null,
  vinylFlipMidTimer: null,
  cueScan: null,
  cueJob: null,
  cueScopeSubpath: '',
  playlists: [],
  selectedPlaylistId: '',
  pendingTrackForPlaylist: null,
  editingPlaylist: null,
  radioFavorites: [],
  radioResults: [],
  radioLoading: false,
  radioError: '',
  radioQuery: { q: '', country: '', tag: '', codec: '', preset: 'hu' },
  radioInitialized: false,
  sleepAnchorRemSec: 0,
  sleepAnchorPerf: 0,
  sleepIntervalId: null,
  timerSourceAlbums: [],
  timerSourcePlaylists: [],
  timerSourceRadios: [],
  editingAlarmId: '',
  editingAlarmFallback: null,
  vinylStackKey: '',
  vinylStackAlbums: [],
  vinylStackCache: {},
};

const el = (id) => document.getElementById(id);

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

const UI_ICONS = {
  alarm: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M5 3 2 6M19 3l3 3"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  music: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  play: '<polygon points="7,5 19,12 7,19" fill="currentColor" stroke="none"/>',
  pause: '<rect x="6" y="5" width="4" height="14" fill="currentColor" stroke="none"/><rect x="14" y="5" width="4" height="14" fill="currentColor" stroke="none"/>',
  heart: '<path d="M12 20s-7-4.5-9-9a5.2 5.2 0 0 1 9-4 5.2 5.2 0 0 1 9 4c-2 4.5-9 9-9 9z"/>',
  'heart-filled': '<path d="M12 20s-7-4.5-9-9a5.2 5.2 0 0 1 9-4 5.2 5.2 0 0 1 9 4c-2 4.5-9 9-9 9z" fill="currentColor"/>',
  'playlist-add': '<path d="M4 6h11M4 12h11M4 18h7"/><path d="M18 14v7M14.5 17.5h7"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  check: '<path d="m5 12 4.5 4.5L19 7"/>',
};

function uiIcon(name) {
  const path = UI_ICONS[name] || '';
  return `<svg class="ui-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
}

function eqBarsHtml(isPlaying) {
  return `<span class="eq-bars ${isPlaying ? 'playing' : ''}" aria-hidden="true"><i></i><i></i><i></i><i></i></span>`;
}

function positionSideTabIndicator() {
  const ind = el('side-tab-indicator');
  const active = document.querySelector('[data-side-tab].active');
  if (!ind || !active || !active.offsetWidth) return;
  ind.style.width = `${active.offsetWidth}px`;
  ind.style.transform = `translateX(${active.offsetLeft}px)`;
}

function bindDialogTriggerState(dialogEl, triggerEls) {
  if (!dialogEl) return;
  const syncOpen = () => {
    const isOpen = Boolean(dialogEl.open);
    triggerEls.forEach((btn) => {
      if (btn) btn.dataset.open = isOpen ? 'true' : 'false';
    });
  };
  const mo = new MutationObserver(syncOpen);
  mo.observe(dialogEl, { attributes: true, attributeFilter: ['open'] });
  dialogEl.addEventListener('close', syncOpen);
}

function toast(message) {
  const region = el('toast-region');
  const div = document.createElement('div');
  div.className = 'toast';
  div.textContent = message;
  region.appendChild(div);
  if (typeof region.showPopover === 'function') {
    try {
      if (!region.matches(':popover-open')) region.showPopover();
    } catch {
      // ignore popover state errors
    }
  }
  setTimeout(() => {
    div.remove();
    if (!region.children.length && typeof region.hidePopover === 'function') {
      try {
        if (region.matches(':popover-open')) region.hidePopover();
      } catch {
        // ignore
      }
    }
  }, 3200);
}

const vu = new VUMeter(null);
const lyrics = new LyricsController((sec) => {
  api.playerAction('seek', { position: sec }).catch(() => {});
});
const zen = new ZenModeController({
  onPrev: () => api.playerAction('previous').catch((e) => toast(e.message)),
  onToggle: () => api.playerAction('toggle').catch((e) => toast(e.message)),
  onNext: () => api.playerAction('next').catch((e) => toast(e.message)),
  onSeek: (sec) => api.playerAction('seek', { position: sec }).catch((e) => toast(e.message)),
});

const sync = new PrecisionSyncClient({
  onConnection: (online) => {
    const dot = el('conn-dot');
    const label = el('conn-label');
    if (state.player?.demo_mode && online) {
      dot.className = 'conn-dot demo';
      label.textContent = t('conn.demo');
    } else if (online) {
      dot.className = 'conn-dot online';
      label.textContent = t('conn.online');
    } else {
      dot.className = 'conn-dot';
      label.textContent = t('conn.reconnecting');
    }
  },
  onState: (data) => handlePlayerState(data),
  onQueue: (items) => {
    state.queue = items;
    if (state.sideTab === 'queue') renderSidePanel();
    if (state.view === 'queue') renderView();
    if (state.view === 'now-playing' && normalizeThemeId(state.theme.theme) === 'vinyl-lounge') {
      syncVinylTonearmFromState(sync.getElapsed(), Number(state.player?.duration || state.player?.track?.duration || 0));
    }
  },
  onProgress: (elapsed, duration) => {
    updateSeekDisplays(elapsed, duration);
    lyrics.updateTime(elapsed);
    zen.updateTime(elapsed, duration);
  },
  onCoverJob: (job) => handleCoverJobUpdate(job),
  onCueJob: (job) => handleCueJobUpdate(job),
  onCueScan: (scan) => handleCueScanUpdate(scan),
  onTimerEvent: (ev) => {
    if (ev?.message) toast(ev.message);
  },
  onHealthJob: (job) => handleHealthJobUpdate(job),
  onVu: (m) => {
    vu.setRealLevels(m.l, m.r, m.pl, m.pr);
    updateTubeGlow(m.l, m.r);
  },
  onLibraryUpdated: () => {
    state.artistsCache = null;
    state.artistsCacheAt = 0;
    state.albumsCache = null;
    state.albumsCacheAt = 0;
    if (state.view === 'artists' || state.view === 'albums') {
      renderView();
    }
  },
});

function updateSeekDisplays(elapsed, duration) {
  const dur = Math.max(0, Number(duration) || 0);
  const isLive =
    state.player?.playback_context === 'radio' ||
    (Boolean(state.player?.track) && dur <= 0 && state.player?.source !== 'airplay');
  const elap = isLive ? Math.max(0, Number(elapsed) || 0) : Math.max(0, Math.min(Number(elapsed) || 0, dur || Number(elapsed) || 0));
  const txtElapsed = formatTime(elap);
  const txtDur = isLive ? t('pb.live') : formatTime(dur);
  const textChanged = txtElapsed !== state.lastSeekText;
  const durChanged = txtDur !== state.lastDurText;

  if (textChanged) {
    state.lastSeekText = txtElapsed;
    const pbElapsed = el('pb-elapsed');
    if (pbElapsed) pbElapsed.textContent = txtElapsed;
    const mobElapsed = document.getElementById('np-mob-elapsed');
    if (mobElapsed) mobElapsed.textContent = txtElapsed;
  }
  if (durChanged) {
    state.lastDurText = txtDur;
    const pbDuration = el('pb-duration');
    if (pbDuration) pbDuration.textContent = txtDur;
    const mobDur = document.getElementById('np-mob-duration');
    if (mobDur) mobDur.textContent = txtDur;
  }

  const now = performance.now();
  if (!sync.isScrubbing && (textChanged || durChanged || now - state.lastSeekSliderAt >= 250)) {
    state.lastSeekSliderAt = now;
    const pbSeek = el('pb-seek');
    if (pbSeek) {
      pbSeek.disabled = isLive;
      pbSeek.max = String(isLive ? 100 : dur > 0 ? dur : 100);
      pbSeek.value = String(isLive ? 100 : dur > 0 ? elap : 0);
      if (textChanged || durChanged) {
        pbSeek.setAttribute('aria-valuetext', isLive ? `${txtElapsed} • ${t('pb.live')}` : `${txtElapsed} / ${txtDur}`);
      }
      syncSliderVars(pbSeek);
    }

    // Mobile inline seek inside Now Playing view
    const mobSeek = document.getElementById('np-mob-seek');
    if (mobSeek) {
      mobSeek.disabled = isLive;
      mobSeek.max = String(isLive ? 100 : dur > 0 ? dur : 100);
      mobSeek.value = String(isLive ? 100 : dur > 0 ? elap : 0);
      syncSliderVars(mobSeek);
    }

    // Track turntable tonearm across vinyl grooves (full Side A / Side B album timeline)
    if (!isLive) {
      syncVinylTonearmFromState(elap, dur);
    }

    // Update Technics RS-263AU Cassette Deck counter & dynamic tape pack diameters
    const cassChassis = document.querySelector('.cass-photo-chassis');
    if (cassChassis) {
      const cntEl = document.getElementById('cass-counter');
      if (cntEl) {
        const nextDigits = String(Math.max(0, Math.floor(elap)) % 1000).padStart(3, '0');
        if (cntEl.textContent !== nextDigits) cntEl.textContent = nextDigits;
      }
      if (dur > 0 && !isLive) {
        const ratio = Math.min(1, Math.max(0, elap / dur));
        cassChassis.style.setProperty('--cass-tape-l', (1.0 - ratio * 0.36).toFixed(3));
        cassChassis.style.setProperty('--cass-tape-r', (0.64 + ratio * 0.36).toFixed(3));
      }
    }

    // Update Revox B77 Reel-to-Reel counter & dynamic tape pack diameters
    const r2rChassis = document.querySelector('.r2r-chassis');
    if (r2rChassis) {
      const cntEl = document.getElementById('r2r-counter');
      if (cntEl) {
        const nextDigits = String(Math.min(9999, Math.max(0, Math.floor(elap)))).padStart(4, '0');
        if (cntEl.textContent !== nextDigits) cntEl.textContent = nextDigits;
      }
      if (dur > 0 && !isLive) {
        const ratio = Math.min(1, Math.max(0, elap / dur));
        r2rChassis.style.setProperty('--r2r-tape-l', (0.87 - ratio * 0.28).toFixed(3));
        r2rChassis.style.setProperty('--r2r-tape-r', (0.59 + ratio * 0.28).toFixed(3));
      }
    }
  }
}

function handlePlayerState(data) {
  const isAirPlayRaw = data.source === 'airplay';
  const isRadioRaw = !isAirPlayRaw && data.playback_context === 'radio' && Boolean(data.radio_station);
  if (!isRadioRaw && !isAirPlayRaw) {
    if (data.track?.file) {
      state.lastPlayedTrack = data.track;
    } else if (data.state === 'stop') {
      const fallbackTrack = data.last_track || state.lastPlayedTrack;
      if (fallbackTrack) {
        data = {
          ...data,
          track: fallbackTrack,
          format: data.format?.codec ? data.format : (fallbackTrack.format || data.format),
          duration: data.duration || fallbackTrack.duration || 0,
          track_ended: true,
        };
      }
    }
  }
  const wasPure = Boolean(state.player?.pure_mode);
  state.player = data;
  const isAirPlay = data.source === 'airplay';
  const isRadio = !isAirPlay && data.playback_context === 'radio' && Boolean(data.radio_station);
  const track = data.track;

  // Connection pill update
  const dot = el('conn-dot');
  const label = el('conn-label');
  if (sync.connected) {
    if (data.demo_mode) {
      dot.className = 'conn-dot demo';
      label.textContent = t('conn.demo');
    } else if (isAirPlay) {
      dot.className = 'conn-dot online';
      label.textContent = t('conn.airplay');
    } else if (isRadio) {
      dot.className = 'conn-dot online';
      label.textContent = t('conn.radio');
    } else {
      dot.className = 'conn-dot online';
      label.textContent = data.connected ? t('conn.online') : t('conn.mpd_error');
    }
  }

  el('source-banner').hidden = !isAirPlay;

  // Player bar
  const title = isRadio ? (track?.title || data.radio_station.name) : (track?.title || t('pb.no_track'));
  const artist = isRadio
    ? (track?.title && track.title !== data.radio_station.name
        ? data.radio_station.name
        : data.radio_station.country || t('np.live_radio'))
    : (track?.artist || t('pb.pick_album'));
  const pbTitleEl = el('pb-title');
  const pbArtistEl = el('pb-artist');
  const prevPbTitle = pbTitleEl.textContent;
  const prevPbArtist = pbArtistEl.textContent;
  pbTitleEl.textContent = title;
  pbArtistEl.textContent = artist;
  if ((prevPbTitle !== title || prevPbArtist !== artist) && prevPbTitle !== t('pb.no_track') && prevPbTitle !== 'Nincs lejátszott dal') {
    pbTitleEl.classList.remove('track-swap');
    pbArtistEl.classList.remove('track-swap');
    void pbTitleEl.offsetWidth;
    pbTitleEl.classList.add('track-swap');
    pbArtistEl.classList.add('track-swap');
  }

  const brandSub = el('brand-sub-device');
  if (brandSub && data.audio_output_name) {
    brandSub.textContent = data.audio_output_name;
  }
  const isPlaying = data.state === 'play';
  const isPaused = data.state === 'pause';
  const isPure = Boolean(data.pure_mode);
  const pureBtn = el('topbar-pure-btn');
  if (pureBtn) {
    pureBtn.classList.toggle('is-active', isPure);
    pureBtn.setAttribute('aria-pressed', isPure ? 'true' : 'false');
  }
  const dspBtn = el('topbar-dsp-btn');
  if (dspBtn) dspBtn.classList.toggle('active', Boolean(data.dsp?.enabled));
  el('icon-play')?.toggleAttribute('hidden', isPlaying);
  el('icon-pause')?.toggleAttribute('hidden', !isPlaying);
  vu.setMode(getActiveVuMode(data));
  vu.setPlaying(isPure ? false : isPlaying);
  if (isPure) vu.setRealLevels(0, 0, 0, 0);
  const npHeroEl = document.querySelector('.np-hero');
  if (npHeroEl) {
    npHeroEl.classList.toggle('is-playing', isPlaying);
    npHeroEl.classList.toggle('is-paused', isPaused);
  }
  const deckEl = document.querySelector('.hifi-deck');
  if (deckEl) deckEl.classList.toggle('is-playing', isPlaying);
  const cassEl = document.querySelector('.cass-photo-chassis');
  if (cassEl) {
    const volPct = (data.bit_perfect_fixed_volume || data.volume_available === false)
      ? 68
      : Math.max(8, Math.min(96, Number(data.volume ?? 68)));
    cassEl.style.setProperty('--cass-vol', `${volPct}%`);
  }
  if (!isPlaying) resetTubeGlow();

  el('btn-random').classList.toggle('active', Boolean(data.random));
  el('btn-repeat').classList.toggle('active', Boolean(data.repeat));
  el('btn-fav').classList.toggle('active', Boolean(data.is_favorite));

  const volWrap = el('vol-wrap');
  const volSlider = el('pb-volume');
  if (data.bit_perfect_fixed_volume || data.volume_available === false) {
    volWrap.style.opacity = '0.45';
    volSlider.disabled = true;
    volSlider.title = t('pb.volume_fixed');
    volSlider.value = '100';
  } else {
    volWrap.style.opacity = '1';
    volSlider.disabled = false;
    volSlider.title = t('pb.volume');
    volSlider.value = String(data.volume ?? 100);
  }
  syncSliderVars(volSlider);

  // Update cover art & ambient backdrop
  const covUrl = isRadio ? radioLogoUrl(data.radio_station) : coverUrl(track, isAirPlay, true);
  const pbCover = el('pb-cover');
  pbCover.onerror = isRadio
    ? () => {
        if (pbCover.src !== RADIO_FALLBACK_IMG) pbCover.src = RADIO_FALLBACK_IMG;
      }
    : null;
  if (pbCover.dataset.src !== covUrl) {
    pbCover.dataset.src = covUrl;
    pbCover.src = covUrl;
    el('ambient-bg').style.backgroundImage = `url("${covUrl}")`;
    const probe = new Image();
    probe.crossOrigin = 'anonymous';
    probe.onload = () => {
      const c = extractCoverColor(probe);
      if (c) document.documentElement.style.setProperty('--cover-accent', c);
    };
    probe.src = covUrl;
  }

  // Trigger metadata + lyrics fetch on track / album change (skip for live radio)
  const trackKey = track ? `${track.artist}::${track.title}` : '';
  const albumKey = track ? `${track.album_artist || track.artist}::${track.album}` : '';

  if (isRadio) {
    if (_albumMetaTimer) {
      clearTimeout(_albumMetaTimer);
      _albumMetaTimer = null;
    }
    if (_trackMetaTimer) {
      clearTimeout(_trackMetaTimer);
      _trackMetaTimer = null;
    }
    state.currentAlbumKey = '';
    state.currentTrackKey = '';
    state.albumMeta = null;
    state.artistMeta = null;
    state.trackMeta = null;
    state.trackMetaLoading = false;
    state.lyricsData = null;
    state.lyricsLoadingKey = '';
    state.lyricsTranslatedData = null;
    state.lyricsTranslating = false;
    const rs = data.radio_station;
    const radioSummary = [
      rs.name,
      track?.title && track.title !== rs.name ? track.title : '',
      rs.country,
      data.format?.badge,
      rs.tags,
    ]
      .filter(Boolean)
      .join('   •   ');
    zen.updateState(data, covUrl, null, null);
    zen.setLyrics(null, radioSummary || rs.name || t('np.live_radio'));
  } else {
    const isRealTrack = Boolean(
      track &&
        track.title &&
        track.artist &&
        !(isAirPlay && (track.title === 'Apple Music (AirPlay)' || track.artist === 'AirPlay'))
    );
    if (albumKey && albumKey !== state.currentAlbumKey && isRealTrack) {
      if (_albumMetaTimer) {
        clearTimeout(_albumMetaTimer);
        _albumMetaTimer = null;
      }
      state.currentAlbumKey = albumKey;
      state.albumMeta = null;
      state.artistMeta = null;
      const albArtist = track.album_artist || track.artist;
      const albName = track.album;
      _albumMetaTimer = setTimeout(() => {
        _albumMetaTimer = null;
        if (state.currentAlbumKey !== albumKey || state.player?.pure_mode) return;
        fetchAlbumAndArtistMeta(albArtist, albName);
        fetchVinylStackAlbums(albArtist, albName);
      }, 2200);
    }
    if (trackKey && trackKey !== state.currentTrackKey && isRealTrack) {
      if (_trackMetaTimer) {
        clearTimeout(_trackMetaTimer);
        _trackMetaTimer = null;
      }
      state.currentTrackKey = trackKey;
      state.lyricsData = null;
      state.lyricsLoadingKey = '';
      state.lyricsTranslatedData = null;
      state.lyricsTranslating = false;
      state.trackMeta = null;
      state.trackMetaLoading = !data.pure_mode;
      const trackSnapshot = { ...track };
      _trackMetaTimer = setTimeout(() => {
        _trackMetaTimer = null;
        if (state.currentTrackKey !== trackKey || state.player?.pure_mode) return;
        fetchLyricsForTrack(trackSnapshot);
        fetchTrackMeta(trackSnapshot);
      }, 2200);
    }
    if (wasPure && !isPure && isRealTrack && track) {
      ensureLyricsLoaded(track);
      if (!state.trackMeta) fetchTrackMeta(track);
      if (!state.albumMeta && track.album) {
        fetchAlbumAndArtistMeta(track.album_artist || track.artist, track.album);
      }
    }
    zen.updateState(data, covUrl, state.albumMeta, state.artistMeta);
  }

  if (state.view === 'now-playing') {
    renderNowPlaying(false);
  } else if (state.view === 'radio') {
    refreshRadioActiveIndicators();
  } else if (state.view === 'album-detail') {
    refreshAlbumActiveTrack();
  }
  if (state.sideTab === 'queue') renderSidePanel();
  syncSleepTicker(data.sleep_timer);
  renderTimersIndicators();
  if (el('timers-dialog')?.open) {
    renderTimersDialogContent();
  }
}

let _albumMetaTimer = null;
let _trackMetaTimer = null;

async function fetchAlbumAndArtistMeta(artist, album) {
  try {
    const [alb, art] = await Promise.all([
      api.getAlbumMeta(artist, album),
      api.getArtistMeta(artist),
    ]);
    if (`${artist}::${album}` !== state.currentAlbumKey) return;
    state.albumMeta = alb;
    state.artistMeta = art;
    if (state.view === 'now-playing') renderNowPlaying();
    if (state.sideTab === 'info') renderSidePanel();
    if (state.player) {
      zen.updateState(state.player, coverUrl(state.player.track, state.player.source === 'airplay', true), alb, art);
    }
  } catch {
    // offline safe
  }
}

async function fetchTrackMeta(track, forceRefresh = false) {
  if (!track?.artist || !track?.title) return;
  const reqKey = `${track.artist}::${track.title}`;
  state.trackMetaLoading = true;
  if (state.view === 'now-playing') renderNowPlaying();
  if (state.sideTab === 'info') renderSidePanel();
  try {
    const data = await api.getTrackMeta(
      track.artist,
      track.title,
      track.album || '',
      getLang(),
      forceRefresh
    );
    if (reqKey !== state.currentTrackKey) return;
    state.trackMeta = data;
    state.trackMetaLoading = false;
    if (state.view === 'now-playing') renderNowPlaying();
    if (state.sideTab === 'info') renderSidePanel();
  } catch {
    if (reqKey !== state.currentTrackKey) return;
    state.trackMetaLoading = false;
    if (state.view === 'now-playing') renderNowPlaying();
    if (state.sideTab === 'info') renderSidePanel();
  }
}

function hasTrackFacts(tm) {
  if (!tm) return false;
  return Boolean(
    tm.summary ||
      tm.musical_key ||
      tm.chords ||
      tm.bpm ||
      tm.recording_date ||
      tm.studio ||
      (tm.writers && tm.writers.length) ||
      (tm.musicians && tm.musicians.length)
  );
}

function buildTrackFactsHtml(tm) {
  if (!tm) return '';
  const items = [];
  if (tm.musical_key) items.push([t('tr.key'), tm.musical_key]);
  if (tm.chords) items.push([t('tr.chords'), tm.chords]);
  if (tm.bpm) items.push([t('tr.bpm'), tm.bpm]);
  if (tm.recording_date) items.push([t('tr.recorded'), tm.recording_date]);
  if (tm.studio) items.push([t('tr.studio'), tm.studio]);
  if (tm.writers?.length) items.push([t('tr.writers'), tm.writers.join(', ')]);
  if (!items.length) return '';
  return `<div class="track-facts-grid">${items
    .map(
      ([label, val]) =>
        `<span class="track-fact-pill"><span class="track-fact-label">${esc(label)}</span><span class="track-fact-val">${esc(val)}</span></span>`
    )
    .join('')}</div>`;
}

function buildTrackSummaryParagraphsHtml(summary) {
  if (!summary) return '';
  const paras = String(summary)
    .split(/\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean)
    .slice(0, 3);
  if (!paras.length) return '';
  return `<div class="track-summary-body">${paras.map((p) => `<p>${esc(p)}</p>`).join('')}</div>`;
}

function getActiveLyricsData() {
  return state.lyricsTranslateHu && state.lyricsTranslatedData
    ? state.lyricsTranslatedData
    : state.lyricsData;
}

function hasTranslatableLyrics(data) {
  return Boolean(data && !data.instrumental && ((data.synced_lrc || '').trim() || (data.plain_lyrics || '').trim()));
}

function refreshVisibleLyrics() {
  if (state.sideTab === 'lyrics') renderSidePanel();
  const dlg = el('info-dialog');
  const body = el('info-dialog-body');
  if (dlg?.open && body?.dataset.mode === 'lyrics') {
    renderLyricsInto(body);
  }
}

async function fetchTranslatedLyricsForTrack(track) {
  if (!track || !hasTranslatableLyrics(state.lyricsData)) return;
  const key = `${track.artist}::${track.title}`;
  if (key !== state.currentTrackKey || state.lyricsTranslatedData || state.lyricsTranslating) return;
  state.lyricsTranslating = true;
  refreshVisibleLyrics();
  try {
    const res = await api.translateLyrics(track.artist, track.title, track.album || '', track.duration || 0, 'hu');
    if (key !== state.currentTrackKey) return;
    if (res?.translated) {
      state.lyricsTranslatedData = res;
      zen.setLyrics(getActiveLyricsData());
    } else {
      state.lyricsTranslateHu = false;
      try { localStorage.setItem('purestream-lyrics-translate-hu', '0'); } catch {}
      toast(t('lyrics.translate_failed'));
    }
  } catch {
    if (key !== state.currentTrackKey) return;
    state.lyricsTranslateHu = false;
    try { localStorage.setItem('purestream-lyrics-translate-hu', '0'); } catch {}
    toast(t('lyrics.translate_failed'));
  } finally {
    if (key === state.currentTrackKey) {
      state.lyricsTranslating = false;
      refreshVisibleLyrics();
    }
  }
}

function renderLyricsInto(container) {
  if (!container) return;
  if (!state.lyricsData) {
    if (state.player?.pure_mode && !state.lyricsLoadingKey && (state.player?.track || state.lastPlayedTrack)) {
      container.innerHTML = `<div class="empty-state"><button type="button" class="btn btn-sm" id="lyrics-load-now-btn">${esc(t('np.lyrics'))}</button></div>`;
      container.querySelector('#lyrics-load-now-btn')?.addEventListener('click', () => {
        ensureLyricsLoaded();
      });
      return;
    }
    container.innerHTML = `<div class="empty-state">${esc(t('side.lyrics_loading'))}</div>`;
    return;
  }
  const canTranslate = hasTranslatableLyrics(state.lyricsData);
  const toolbarHtml = canTranslate
    ? `<div class="lyrics-toolbar">
        <button type="button" class="lyrics-translate-btn ${state.lyricsTranslateHu ? 'active' : ''}" aria-pressed="${state.lyricsTranslateHu ? 'true' : 'false'}" ${state.lyricsTranslating ? 'disabled' : ''}>
          <span class="lyrics-tr-dot" aria-hidden="true"></span>
          <span>${esc(state.lyricsTranslating ? t('lyrics.translating') : t('lyrics.translate_hu'))}</span>
        </button>
      </div>`
    : '';
  container.innerHTML = `${toolbarHtml}<div class="lyrics-body"></div>`;
  const btn = container.querySelector('.lyrics-translate-btn');
  if (btn) {
    btn.addEventListener('click', () => {
      const next = !state.lyricsTranslateHu;
      state.lyricsTranslateHu = next;
      try { localStorage.setItem('purestream-lyrics-translate-hu', next ? '1' : '0'); } catch {}
      if (next && !state.lyricsTranslatedData) {
        const tr = state.player?.track || state.lastPlayedTrack;
        if (tr) fetchTranslatedLyricsForTrack(tr);
        else refreshVisibleLyrics();
      } else {
        zen.setLyrics(getActiveLyricsData());
        refreshVisibleLyrics();
      }
    });
  }
  const bodyEl = container.querySelector('.lyrics-body');
  if (bodyEl) {
    lyrics.setData(bodyEl, getActiveLyricsData());
    lyrics.updateTime(sync.getElapsed());
  }
}

function ensureLyricsLoaded(track = null) {
  const target = track || state.player?.track || state.lastPlayedTrack;
  if (!target?.artist || !target?.title) return;
  const isLiveRadio = state.player?.playback_context === 'radio' && Boolean(state.player?.radio_station);
  if (isLiveRadio) return;
  const reqKey = `${target.artist}::${target.title}`;
  if (!state.currentTrackKey) {
    state.currentTrackKey = reqKey;
  }
  if ((state.lyricsData && reqKey === state.currentTrackKey) || state.lyricsLoadingKey === reqKey) return;
  fetchLyricsForTrack(target);
}

async function fetchLyricsForTrack(track) {
  if (!track?.artist || !track?.title) return;
  const reqKey = `${track.artist}::${track.title}`;
  if (state.lyricsLoadingKey === reqKey) return;
  state.lyricsLoadingKey = reqKey;
  refreshVisibleLyrics();
  try {
    const data = await api.getLyrics(track.artist, track.title, track.album, track.duration);
    if (reqKey !== state.currentTrackKey) return;
    state.lyricsData = data || { synced_lrc: '', plain_lyrics: '', instrumental: false };
    zen.setLyrics(getActiveLyricsData());
    if (state.lyricsTranslateHu && hasTranslatableLyrics(state.lyricsData)) {
      fetchTranslatedLyricsForTrack(track);
    }
  } catch {
    if (reqKey === state.currentTrackKey && !state.lyricsData) {
      state.lyricsData = { synced_lrc: '', plain_lyrics: '', instrumental: false };
    }
  } finally {
    if (state.lyricsLoadingKey === reqKey) {
      state.lyricsLoadingKey = '';
    }
    if (reqKey === state.currentTrackKey) {
      refreshVisibleLyrics();
    }
  }
}

// --- Views ---
function setView(viewName, titleOverride = null) {
  if (state.view === 'artists' && viewName !== 'artists') {
    _cleanupArtistsScrollTracking();
  }
  state.view = viewName;
  state.npRenderSig = '';
  document.querySelectorAll('[data-view]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.view === viewName);
  });
  const titles = {
    'now-playing': t('nav.now_playing'),
    queue: t('nav.queue'),
    albums: t('nav.albums'),
    'album-detail': state.selectedAlbum?.album || t('nav.album'),
    artists: t('nav.artists'),
    'artist-detail': state.selectedArtist === COMPILATIONS_KEY ? t('art.compilations') : (state.selectedArtist || t('nav.artist')),
    folders: t('nav.folders'),
    favorites: t('nav.favorites'),
    playlists: t('nav.playlists'),
    'playlist-detail': t('nav.playlist'),
    radio: t('nav.radio'),
    discover: t('nav.discover'),
    search: t('nav.search'),
  };
  el('topbar-title').textContent = titleOverride || titles[viewName] || 'PureStream';
  const root = el('view-root');
  if (root) {
    root.classList.remove('view-enter');
    requestAnimationFrame(() => root.classList.add('view-enter'));
  }
  renderView();
}

async function renderView() {
  const root = el('view-root');
  if (state.view === 'now-playing') {
    renderNowPlaying();
  } else if (state.view === 'queue') {
    if (!state.queue.length) {
      const q = await api.getQueue().catch(() => ({ items: [] }));
      state.queue = q.items || [];
    }
    root.innerHTML = buildQueueHtml(state.queue, true);
    bindQueueActions(root);
  } else if (state.view === 'albums') {
    await renderAlbumsView();
  } else if (state.view === 'album-detail' && state.selectedAlbum) {
    await renderAlbumDetailView(state.selectedAlbum.artist, state.selectedAlbum.album);
  } else if (state.view === 'artists') {
    await renderArtistsView();
  } else if (state.view === 'artist-detail' && state.selectedArtist) {
    await renderArtistDetailView(state.selectedArtist);
  } else if (state.view === 'folders') {
    await renderFoldersView(state.folderPath);
  } else if (state.view === 'favorites') {
    await renderFavoritesView();
  } else if (state.view === 'playlists') {
    await renderPlaylistsView();
  } else if (state.view === 'playlist-detail' && state.selectedPlaylistId) {
    await renderPlaylistDetailView(state.selectedPlaylistId);
  } else if (state.view === 'radio') {
    await renderRadioView();
  } else if (state.view === 'discover') {
    await renderDiscoverView();
  } else if (state.view === 'search') {
    renderSearchView();
  }
}

const TONEARM_MIN_DEG = 30.0;
const TONEARM_SPAN_DEG = 15.4;

function computeVinylSideProgress(playerState, queue, elapsed, duration) {
  const track = playerState?.track;
  const curDur = Math.max(0, Number(duration || track?.duration || 0));
  const curElap = Math.max(0, Math.min(curDur > 0 ? curDur : Math.max(0, Number(elapsed) || 0), Number(elapsed) || 0));
  const albumName = String(track?.album || '').trim();
  const artistName = String(track?.album_artist || track?.artist || '').trim();
  const albumKey = `${artistName.toLowerCase()}::${albumName.toLowerCase()}`;

  if (Array.isArray(queue) && queue.length >= 2 && albumName) {
    const albLow = albumName.toLowerCase();
    const songId = playerState?.song_id;
    const songPos = playerState?.song_pos;
    const curFile = String(track?.file || '').replace(/^\/+/, '');
    let curQIdx = -1;
    if (songId != null) curQIdx = queue.findIndex((q) => q.id === songId);
    if (curQIdx < 0 && songPos != null && queue[songPos]) curQIdx = Number(songPos);
    if (curQIdx < 0 && curFile) {
      curQIdx = queue.findIndex((q) => String(q.file || '').replace(/^\/+/, '') === curFile);
    }

    if (curQIdx >= 0 && String(queue[curQIdx]?.album || '').trim().toLowerCase() === albLow) {
      // Collect contiguous block of tracks from the same album around curQIdx
      let start = curQIdx;
      while (start > 0 && String(queue[start - 1]?.album || '').trim().toLowerCase() === albLow) start -= 1;
      let end = curQIdx;
      while (end + 1 < queue.length && String(queue[end + 1]?.album || '').trim().toLowerCase() === albLow) end += 1;

      const albTracks = queue.slice(start, end + 1);
      if (albTracks.length >= 2) {
        const durs = albTracks.map((tr) => Math.max(1, Number(tr.duration) || 180));
        const totalDur = durs.reduce((a, b) => a + b, 0);
        const half = totalDur / 2;

        // Pick split index (1..n-1) whose cumulative duration is closest to 50% of album length
        let bestSplit = 1;
        let bestDiff = Infinity;
        let cum = 0;
        for (let i = 0; i < albTracks.length - 1; i++) {
          cum += durs[i];
          const diff = Math.abs(cum - half);
          if (diff < bestDiff) {
            bestDiff = diff;
            bestSplit = i + 1;
          }
        }

        const curAlbIdx = curQIdx - start;
        const isSideB = curAlbIdx >= bestSplit;
        const sStart = isSideB ? bestSplit : 0;
        const sEnd = isSideB ? albTracks.length : bestSplit;
        let sideTotal = 0;
        let sideElapsed = 0;
        for (let i = sStart; i < sEnd; i++) {
          sideTotal += durs[i];
          if (i < curAlbIdx) sideElapsed += durs[i];
        }
        sideElapsed += curElap;
        const ratio = sideTotal > 0 ? Math.min(1, Math.max(0, sideElapsed / sideTotal)) : 0;
        return { side: isSideB ? 'B' : 'A', hasTwoSides: true, ratio, albumKey };
      }
    }
  }

  return {
    side: 'A',
    hasTwoSides: false,
    ratio: curDur > 0 ? Math.min(1, Math.max(0, curElap / curDur)) : 0,
    albumKey,
  };
}

function triggerVinylSideFlip(fromSide, toSide) {
  const plinth = document.querySelector('.turntable-plinth');
  if (!plinth) return;
  if (state.vinylFlipTimer) {
    clearTimeout(state.vinylFlipTimer);
    state.vinylFlipTimer = null;
  }
  if (state.vinylFlipMidTimer) {
    clearTimeout(state.vinylFlipMidTimer);
    state.vinylFlipMidTimer = null;
  }
  const badge = plinth.querySelector('.vinyl-side-badge');
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  if (reduced) {
    if (badge) badge.textContent = `SIDE ${toSide}`;
    return;
  }
  if (badge) badge.textContent = `SIDE ${fromSide}`;
  plinth.classList.remove('is-flipping');
  void plinth.offsetWidth;
  plinth.classList.add('is-flipping');
  // Swap side stamp right at the edge-on 90deg midpoint (180ms delay + 575ms half-flip)
  state.vinylFlipMidTimer = setTimeout(() => {
    state.vinylFlipMidTimer = null;
    const b = document.querySelector('.turntable-plinth .vinyl-side-badge');
    if (b) b.textContent = `SIDE ${toSide}`;
  }, 755);
  state.vinylFlipTimer = setTimeout(() => {
    state.vinylFlipTimer = null;
    document.querySelector('.turntable-plinth')?.classList.remove('is-flipping');
  }, 1380);
}

function syncVinylTonearmFromState(elap, dur) {
  const armGroup = document.querySelector('.tonearm-pivot-group');
  if (!armGroup) return;
  const vs = computeVinylSideProgress(state.player, state.queue, elap, dur);
  const deg = TONEARM_MIN_DEG + vs.ratio * TONEARM_SPAN_DEG;
  const prevDeg = Number(armGroup.dataset.deg || 0);
  if (!prevDeg || Math.abs(deg - prevDeg) >= 0.05) {
    armGroup.dataset.deg = deg.toFixed(2);
    armGroup.style.setProperty('--tonearm-play-deg', `${deg.toFixed(2)}deg`);
  }
  const plinth = document.querySelector('.turntable-plinth');
  if (vs.hasTwoSides && plinth && !plinth.classList.contains('is-flipping')) {
    const labelEl = plinth.querySelector('.vinyl-label');
    if (labelEl) {
      let badge = labelEl.querySelector('.vinyl-side-badge');
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'vinyl-side-badge';
        labelEl.appendChild(badge);
      }
      const nextTxt = `SIDE ${vs.side}`;
      if (badge.textContent !== nextTxt) badge.textContent = nextTxt;
    }
  }
}

function _vinylStackHash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function buildVinylStackHtml(stackAlbums = []) {
  if (!Array.isArray(stackAlbums) || !stackAlbums.length) return '';
  return stackAlbums
    .slice(0, 2)
    .map(
      (a, i) => `
      <button type="button" class="vinyl-stack-jacket vinyl-stack-jacket-${i + 1}" data-stack-idx="${i}" title="${esc(a.artist)} — ${esc(a.album)}" aria-label="${esc(a.artist)} — ${esc(a.album)}">
        <img src="${esc(coverUrl(a))}" alt="${esc(a.album)}" loading="lazy">
      </button>`
    )
    .join('');
}

function bindVinylStackClicks(slotEl, stackAlbums = []) {
  if (!slotEl) return;
  slotEl.querySelectorAll('[data-stack-idx]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const a = stackAlbums[Number(btn.dataset.stackIdx)];
      if (!a) return;
      state.selectedAlbum = a;
      state.albumBackContext = null;
      setView('album-detail', a.album);
    });
  });
}

function updateVinylStackDom() {
  const slot = document.getElementById('vinyl-stack-slot');
  if (!slot) return;
  slot.innerHTML = buildVinylStackHtml(state.vinylStackAlbums);
  bindVinylStackClicks(slot, state.vinylStackAlbums);
}

async function fetchVinylStackAlbums(artist, album) {
  const cleanArtist = String(artist || '').trim();
  const cleanAlbum = String(album || '').trim();
  const key = `${cleanArtist}::${cleanAlbum}`;
  if (!cleanAlbum) {
    state.vinylStackKey = '';
    state.vinylStackAlbums = [];
    updateVinylStackDom();
    return;
  }
  if (state.vinylStackCache[key]) {
    state.vinylStackKey = key;
    state.vinylStackAlbums = state.vinylStackCache[key];
    updateVinylStackDom();
    return;
  }

  const curLow = cleanAlbum.toLowerCase();
  const picked = [];
  const seen = new Set([`${cleanArtist.toLowerCase()}::${curLow}`]);

  try {
    if (cleanArtist) {
      const artRes = await api.getArtistAlbums(cleanArtist).catch(() => ({ albums: [] }));
      for (const a of (artRes?.albums || [])) {
        const aName = String(a?.album || '').trim();
        const aArt = String(a?.artist || cleanArtist).trim();
        if (!aName || aName.toLowerCase() === curLow) continue;
        const k = `${aArt.toLowerCase()}::${aName.toLowerCase()}`;
        if (seen.has(k)) continue;
        seen.add(k);
        picked.push({
          artist: aArt,
          album: aName,
          year: a.year || '',
          cover_file: a.cover_file || '',
          sample_file: a.sample_file || '',
        });
        if (picked.length >= 2) break;
      }
    }

    if (picked.length < 2) {
      let pool = state.albumsCache && state.albumsCache.length ? state.albumsCache : [];
      if (!pool.length) {
        const allRes = await api.getAlbums({ sort: 'artist' }).catch(() => ({ albums: [] }));
        pool = allRes?.albums || [];
        if (pool.length) state.albumsCache = pool;
      }
      const candidates = pool.filter((a) => {
        const aName = String(a?.album || '').trim();
        const aArt = String(a?.artist || '').trim();
        if (!aName) return false;
        const k = `${aArt.toLowerCase()}::${aName.toLowerCase()}`;
        return !seen.has(k);
      });
      if (candidates.length) {
        const start = _vinylStackHash(key) % candidates.length;
        const step = candidates.length > 3 ? Math.max(1, Math.floor(candidates.length / 3)) : 1;
        for (let i = 0; i < candidates.length && picked.length < 2; i += 1) {
          const cand = candidates[(start + i * step) % candidates.length];
          const cKey = `${String(cand.artist || '').toLowerCase()}::${String(cand.album || '').toLowerCase()}`;
          if (seen.has(cKey)) continue;
          seen.add(cKey);
          picked.push({
            artist: cand.artist || '',
            album: cand.album || '',
            year: cand.year || '',
            cover_file: cand.cover_file || '',
            sample_file: cand.sample_file || '',
          });
        }
      }
    }
  } catch {
    // offline safe
  }

  state.vinylStackCache[key] = picked;
  if (state.currentAlbumKey && state.currentAlbumKey !== key) return;
  state.vinylStackKey = key;
  state.vinylStackAlbums = picked;
  if (state.view === 'now-playing' && normalizeThemeId(state.theme.theme) === 'vinyl-lounge') {
    updateVinylStackDom();
  }
}

function buildVinylTurntableStageHtml(cov, albumAlt, progressRatio = 0, stackAlbums = [], sideInfo = null) {
  const clamped = Math.min(1, Math.max(0, Number(progressRatio) || 0));
  const deg = (TONEARM_MIN_DEG + clamped * TONEARM_SPAN_DEG).toFixed(2);
  const sideBadgeHtml = sideInfo?.hasTwoSides
    ? `<span class="vinyl-side-badge">SIDE ${esc(sideInfo.side)}</span>`
    : '';
  return `
    <div class="vinyl-scene-stage">
      <div class="turntable-plinth" aria-hidden="true">
        <div class="turntable-platter">
          <div class="vinyl-disc">
            <div class="vinyl-label" style="background-image:url('${esc(cov)}')">${sideBadgeHtml}</div>
          </div>
          <div class="vinyl-specular-overlay"></div>
          <div class="vinyl-spindle"></div>
        </div>

        <div class="turntable-play-glow"></div>

        <svg class="turntable-arm-svg" viewBox="0 0 440 342" aria-hidden="true">
          <defs>
            <linearGradient id="tt-chrome-tube" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stop-color="#4e4740"/>
              <stop offset="18%" stop-color="#bdb5aa"/>
              <stop offset="42%" stop-color="#faf6f0"/>
              <stop offset="68%" stop-color="#8b8379"/>
              <stop offset="88%" stop-color="#dcd5ca"/>
              <stop offset="100%" stop-color="#3c352f"/>
            </linearGradient>
            <linearGradient id="tt-counterweight" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#2c2621"/>
              <stop offset="22%" stop-color="#bfb7ac"/>
              <stop offset="44%" stop-color="#f4efe7"/>
              <stop offset="68%" stop-color="#756d64"/>
              <stop offset="100%" stop-color="#1e1915"/>
            </linearGradient>
            <linearGradient id="tt-brass" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stop-color="#6b3e19"/>
              <stop offset="36%" stop-color="#f2be83"/>
              <stop offset="66%" stop-color="#b87638"/>
              <stop offset="100%" stop-color="#5a3110"/>
            </linearGradient>
            <linearGradient id="tt-headshell" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#39332e"/>
              <stop offset="45%" stop-color="#191512"/>
              <stop offset="100%" stop-color="#0b0907"/>
            </linearGradient>
            <radialGradient id="tt-gimbal-cap" cx="38%" cy="32%" r="68%">
              <stop offset="0%" stop-color="#f5f0e8"/>
              <stop offset="38%" stop-color="#9e958a"/>
              <stop offset="76%" stop-color="#3f3831"/>
              <stop offset="100%" stop-color="#191410"/>
            </radialGradient>
            <radialGradient id="tt-gimbal-ring" cx="36%" cy="30%" r="72%">
              <stop offset="0%" stop-color="#6a6157"/>
              <stop offset="55%" stop-color="#26201b"/>
              <stop offset="100%" stop-color="#0d0a08"/>
            </radialGradient>
            <filter id="tt-arm-shadow" x="-30%" y="-20%" width="170%" height="170%">
              <feDropShadow dx="5" dy="9" stdDeviation="4.8" flood-color="#000" flood-opacity="0.58"/>
              <feDropShadow dx="1.5" dy="3" stdDeviation="1.4" flood-color="#000" flood-opacity="0.45"/>
            </filter>
          </defs>

          <!-- Fixed tonearm armrest saddle (parked cleanly between platter & pitch fader) -->
          <g class="turntable-armrest">
            <rect x="342" y="232" width="16" height="12" rx="3" fill="#241e19" stroke="rgba(255,236,214,0.22)" stroke-width="0.9"/>
            <rect x="344" y="235" width="12" height="5" rx="1.5" fill="#100d0a"/>
            <path d="M342 234 h16 v5 c0 2.2 -1.8 3.6 -4 3.6 h-8 c-2.2 0 -4 -1.4 -4 -3.6 z" fill="none" stroke="url(#tt-chrome-tube)" stroke-width="1.3"/>
            <circle cx="350" cy="245.5" r="2.2" fill="#4f4840" stroke="#18130f" stroke-width="0.7"/>
          </g>

          <!-- Articulated machined S-shaped SME tonearm -->
          <g class="tonearm-pivot-group" data-deg="${deg}" style="transform-origin:348.6px 96.3px;--tonearm-play-deg:${deg}deg" filter="url(#tt-arm-shadow)">
            <!-- Rear stub shaft -->
            <rect x="344.8" y="64" width="7.6" height="26" rx="1.5" fill="url(#tt-chrome-tube)" stroke="#1b1510" stroke-width="0.7"/>
            <!-- Knurled brushed-steel counterweight -->
            <rect x="333.5" y="42" width="30.2" height="25" rx="3.2" fill="url(#tt-counterweight)" stroke="#1a1511" stroke-width="0.9"/>
            <g stroke="#2a241f" stroke-width="0.65" opacity="0.48">
              <line x1="337" y1="44" x2="337" y2="65"/>
              <line x1="340" y1="44" x2="340" y2="65"/>
              <line x1="343" y1="44" x2="343" y2="65"/>
              <line x1="346" y1="44" x2="346" y2="65"/>
              <line x1="349" y1="44" x2="349" y2="65"/>
              <line x1="352" y1="44" x2="352" y2="65"/>
              <line x1="355" y1="44" x2="355" y2="65"/>
              <line x1="358" y1="44" x2="358" y2="65"/>
              <line x1="361" y1="44" x2="361" y2="65"/>
            </g>
            <!-- Calibrated black tracking-force dial collar -->
            <rect x="334.6" y="61" width="28" height="6.2" rx="1" fill="#181411" stroke="rgba(255,244,230,0.22)" stroke-width="0.6"/>
            <line x1="348.6" y1="62" x2="348.6" y2="66.2" stroke="#f0b27a" stroke-width="1"/>

            <!-- Multi-layer machined chrome S-shaped arm tube -->
            <path d="M348.6 96.3 C348.6 136, 366 158, 361 196 C356.5 228, 342 246, 348.6 268"
                  fill="none" stroke="#16110d" stroke-width="7.8" stroke-linecap="round"/>
            <path d="M348.6 96.3 C348.6 136, 366 158, 361 196 C356.5 228, 342 246, 348.6 268"
                  fill="none" stroke="url(#tt-chrome-tube)" stroke-width="5.6" stroke-linecap="round"/>
            <path d="M347.7 97 C347.7 136, 364.8 158, 359.8 196 C355.4 228, 341 246, 347.6 267.5"
                  fill="none" stroke="rgba(255,252,246,0.72)" stroke-width="1.25" stroke-linecap="round"/>

            <!-- Knurled brass/copper SME locking collar -->
            <rect x="342.4" y="261.5" width="12.4" height="7.5" rx="1.2" fill="url(#tt-brass)" stroke="#1b120b" stroke-width="0.8"/>
            <g stroke="#3d220d" stroke-width="0.6" opacity="0.55">
              <line x1="345" y1="262.2" x2="345" y2="268.2"/>
              <line x1="348.6" y1="262.2" x2="348.6" y2="268.2"/>
              <line x1="352.2" y1="262.2" x2="352.2" y2="268.2"/>
            </g>

            <!-- Perforated matte-black SME headshell + finger lift + MC cartridge + stylus -->
            <g transform="translate(348.6 268) rotate(21)">
              <!-- Curved chrome finger lift -->
              <path d="M6.8 9 C14 9.5, 19 12, 22.5 16.5" fill="none" stroke="#18120e" stroke-width="3.2" stroke-linecap="round"/>
              <path d="M6.8 9 C14 9.5, 19 12, 22.5 16.5" fill="none" stroke="url(#tt-chrome-tube)" stroke-width="1.8" stroke-linecap="round"/>
              <!-- Headshell body -->
              <rect x="-8.4" y="0" width="16.8" height="31" rx="2.6" fill="url(#tt-headshell)" stroke="rgba(240,214,182,0.34)" stroke-width="0.9"/>
              <!-- Weight-reduction cutouts -->
              <rect x="-4.8" y="4.5" width="3" height="10" rx="1.2" fill="#090706" stroke="rgba(255,255,255,0.12)" stroke-width="0.5"/>
              <rect x="1.8" y="4.5" width="3" height="10" rx="1.2" fill="#090706" stroke="rgba(255,255,255,0.12)" stroke-width="0.5"/>
              <!-- Cartridge screws -->
              <circle cx="-4.2" cy="18.2" r="1.35" fill="#d8d0c4" stroke="#1a1410" stroke-width="0.4"/>
              <circle cx="4.2" cy="18.2" r="1.35" fill="#d8d0c4" stroke="#1a1410" stroke-width="0.4"/>
              <!-- Copper Moving-Coil cartridge body + tiny gold stylus tip -->
              <rect x="-6.2" y="21" width="12.4" height="9" rx="1.4" fill="url(#tt-brass)" stroke="#231307" stroke-width="0.7"/>
              <line x1="0" y1="30" x2="0" y2="34.2" stroke="#f5d49c" stroke-width="1.35" stroke-linecap="round"/>
              <circle cx="0" cy="34.5" r="1.5" fill="#ffe3a8"/>
            </g>

            <!-- Machined gimbal yoke & bearing housing -->
            <circle cx="348.6" cy="96.3" r="19" fill="url(#tt-gimbal-ring)" stroke="rgba(232,216,198,0.28)" stroke-width="1"/>
            <rect x="331" y="92" width="35.2" height="8.6" rx="2.5" fill="url(#tt-chrome-tube)" stroke="#1b1510" stroke-width="0.7"/>
            <circle cx="334.8" cy="96.3" r="2.2" fill="#18130f"/>
            <circle cx="362.4" cy="96.3" r="2.2" fill="#18130f"/>
            <circle cx="348.6" cy="96.3" r="11.2" fill="url(#tt-gimbal-cap)" stroke="#1f1812" stroke-width="1.2"/>
            <circle cx="348.6" cy="96.3" r="5.2" fill="#1a1410" stroke="rgba(240,188,136,0.52)" stroke-width="0.8"/>
            <circle cx="348.6" cy="96.3" r="2" fill="#d9a441"/>
          </g>
        </svg>
      </div>

      <div class="vinyl-whisky-wrap" aria-hidden="true">
        <div class="vinyl-whisky-caustic"></div>
        <img class="vinyl-whisky-img" src="/img/whisky-glass.png?v=48" alt="">
      </div>

      <div class="vinyl-jacket-area">
        <div class="vinyl-stack-slot" id="vinyl-stack-slot">${buildVinylStackHtml(stackAlbums)}</div>
        <div class="vinyl-paper-sleeve" aria-hidden="true"></div>
        <div class="vinyl-jacket-cover">
          <img src="${esc(cov)}" alt="${esc(albumAlt)}">
        </div>
      </div>
    </div>
  `;
}

let _tubeGlowL = 0;
let _tubeGlowR = 0;
let _lastTubeCssL = -1;
let _lastTubeCssR = -1;

function getActiveVuMode(playerData = state.player) {
  return playerData?.radio_station?.url ? 'vintage-radio' : normalizeThemeId(state.theme.theme);
}

let _lastRadioNeedlePct = null;

function computeRadioDialPosition(rs) {
  const name = String(rs?.name || '');
  const m = name.match(/\b(8[89]|9\d|10[0-8])(?:[.,](\d))?\b/);
  let mhz = null;
  if (m) {
    const parsed = Number(`${m[1]}.${m[2] || '0'}`);
    if (parsed >= 88.0 && parsed <= 108.0) mhz = parsed;
  }
  if (mhz === null) {
    const seed = String(rs?.url || rs?.name || 'radio');
    let h = 2166136261;
    for (let i = 0; i < seed.length; i += 1) {
      h ^= seed.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    const norm = (h >>> 0) / 4294967295;
    mhz = Math.round((88.4 + norm * 19.2) * 10) / 10;
  }
  const pct = Math.max(0, Math.min(100, ((mhz - 88.0) / 20.0) * 100));
  return { mhz, pct };
}

function buildVintageRadioStageHtml({ stationName, initialPct }) {
  const playLabel = t('pb.toggle');
  const tuneLabel = t('np.radio_browse');
  return `
    <div class="vintage-radio-stage">
      <div class="vintage-radio-chassis" role="group" aria-label="${esc(stationName || 'PureStream')}">
        <div class="radio-dial-glow" aria-hidden="true">
          <div class="radio-dial-lamp radio-dial-lamp-l"></div>
          <div class="radio-dial-lamp radio-dial-lamp-r"></div>
          <div class="radio-dial-glass-sheen"></div>
        </div>
        <div class="radio-magic-eye-window" aria-hidden="true">
          <canvas id="np-vu-canvas" class="vu-canvas radio-magic-eye-canvas" aria-hidden="true"></canvas>
          <div class="radio-magic-eye-bloom"></div>
        </div>
        <div class="radio-dial-track" aria-hidden="true">
          <div class="radio-dial-needle" id="radio-dial-needle" style="--radio-needle-x:${initialPct.toFixed(2)}%"></div>
        </div>
        <button type="button" class="radio-knob-hit radio-knob-left" id="radio-knob-power" title="${esc(playLabel)}" aria-label="${esc(playLabel)}"></button>
        <button type="button" class="radio-knob-hit radio-knob-right" id="radio-knob-tune" title="${esc(tuneLabel)}" aria-label="${esc(tuneLabel)}"></button>
      </div>
    </div>
  `;
}

function resetTubeGlow() {
  _tubeGlowL = 0;
  _tubeGlowR = 0;
  _lastTubeCssL = 0;
  _lastTubeCssR = 0;
  const chamber = document.getElementById('tube-chamber');
  if (chamber) {
    chamber.style.setProperty('--tube-l', '0');
    chamber.style.setProperty('--tube-r', '0');
  }
}

function updateTubeGlow(l, r) {
  const chamber = document.getElementById('tube-chamber');
  if (!chamber || state.player?.state !== 'play') return;
  const tgtL = Math.max(0, Math.min(1, Number(l) || 0));
  const tgtR = Math.max(0, Math.min(1, Number(r) || 0));
  _tubeGlowL += (tgtL - _tubeGlowL) * (tgtL > _tubeGlowL ? 0.18 : 0.07);
  _tubeGlowR += (tgtR - _tubeGlowR) * (tgtR > _tubeGlowR ? 0.18 : 0.07);
  if (Math.abs(_tubeGlowL - _lastTubeCssL) >= 0.015) {
    _lastTubeCssL = _tubeGlowL;
    chamber.style.setProperty('--tube-l', _tubeGlowL.toFixed(3));
  }
  if (Math.abs(_tubeGlowR - _lastTubeCssR) >= 0.015) {
    _lastTubeCssR = _tubeGlowR;
    chamber.style.setProperty('--tube-r', _tubeGlowR.toFixed(3));
  }
}

function buildVacuumTubesHtml() {
  return `
    <div class="tube-chamber" id="tube-chamber" aria-hidden="true">
      <div class="tube-photo-stage">
        <img class="tube-photo-img" src="/img/vacuum-tubes-kt88.jpg?v=38" alt="" decoding="async">
        <div class="tube-glow-layer tube-glow-l"></div>
        <div class="tube-glow-layer tube-glow-r"></div>
        <div class="tube-glass-sheen"></div>
      </div>
      <span class="tube-plate-badge">CLASS A • KT88</span>
    </div>
  `;
}

function buildCassetteDeckStageHtml({
  progressRatio = 0.18,
  elapsedSec = 0,
  labelTitle = '',
  labelSub = '',
  isPlaying = false,
  isPaused = false,
  isHiRes = false,
  isLossless = true,
  volumePct = 68,
}) {
  const clamped = Math.min(1, Math.max(0, Number(progressRatio) || 0));
  const tapeL = (1.0 - clamped * 0.36).toFixed(3);
  const tapeR = (0.64 + clamped * 0.36).toFixed(3);
  const vol = Math.max(8, Math.min(96, Math.round(Number(volumePct) || 68)));
  const digits = String(Math.max(0, Math.floor(Number(elapsedSec) || 0)) % 1000).padStart(3, '0');
  const rawLabel = [labelSub, labelTitle].filter(Boolean).join(' — ');
  const labelText = rawLabel.length > 36 ? `${rawLabel.slice(0, 35)}…` : rawLabel;
  return `
    <div class="cass-deck-stage">
      <div class="cass-photo-chassis" style="--cass-tape-l:${tapeL};--cass-tape-r:${tapeR};--cass-vol:${vol}%">
        <span class="cass-lamp-bloom lamp-red ${isHiRes || isPlaying ? 'is-lit' : ''}" aria-hidden="true"></span>
        <span class="cass-lamp-bloom lamp-yellow ${isPlaying ? 'is-lit' : ''}" aria-hidden="true"></span>
        <span class="cass-lamp-bloom lamp-blue ${isLossless ? 'is-lit' : ''}" aria-hidden="true"></span>

        <div class="cass-vu-overlay">
          <canvas id="np-vu-canvas" class="vu-canvas cass-vu-canvas" aria-hidden="true"></canvas>
        </div>

        <div class="cass-window-overlay">
          <div class="cass-label-strip" aria-hidden="true">
            <span class="cass-label-side">C-90</span>
            <span class="cass-label-text">${esc(labelText || 'PureStream')}</span>
          </div>
          <div class="cass-reel-wrap cass-reel-left" aria-hidden="true">
            <div class="cass-tape-pack"></div>
            <img class="cass-spool-img" src="/img/cassette-spool.png" alt="">
            <div class="cass-reel-sheen"></div>
          </div>
          <div class="cass-window-scale" aria-hidden="true">
            <span>100</span>
            <span>50</span>
            <span>0</span>
          </div>
          <div class="cass-reel-wrap cass-reel-right" aria-hidden="true">
            <div class="cass-tape-pack"></div>
            <img class="cass-spool-img" src="/img/cassette-spool.png" alt="">
            <div class="cass-reel-sheen"></div>
          </div>
          <div class="cass-tape-ribbon" aria-hidden="true"></div>
          <div class="cass-window-glare" aria-hidden="true"></div>
        </div>

        <div class="cass-counter" id="cass-counter" aria-hidden="true">${digits}</div>

        <button type="button" class="cass-hitbox cass-hit-rew" id="cass-key-prev" title="${esc(t('pb.prev'))}" aria-label="${esc(t('pb.prev'))}"></button>
        <button type="button" class="cass-hitbox cass-hit-ff" id="cass-key-next" title="${esc(t('pb.next'))}" aria-label="${esc(t('pb.next'))}"></button>
        <button type="button" class="cass-hitbox cass-hit-play ${isPlaying ? 'is-latched' : ''}" id="cass-key-play" title="${esc(t('pb.toggle'))}" aria-label="${esc(t('pb.toggle'))}"></button>
        <button type="button" class="cass-hitbox cass-hit-stop" id="cass-key-stop" title="${esc(t('pb.stop'))}" aria-label="${esc(t('pb.stop'))}"></button>
        <button type="button" class="cass-hitbox cass-hit-pause ${isPaused ? 'is-latched' : ''}" id="cass-key-pause" title="${esc(t('pb.toggle'))}" aria-label="${esc(t('pb.toggle'))}"></button>

        <div class="cass-metal-glint" aria-hidden="true"></div>
      </div>
    </div>
  `;
}

function buildR2RDeckStageHtml(progressRatio = 0, elapsedSec = 0) {
  const clamped = Math.min(1, Math.max(0, Number(progressRatio) || 0));
  const tapeL = (0.87 - clamped * 0.28).toFixed(3);
  const tapeR = (0.59 + clamped * 0.28).toFixed(3);
  const digits = String(Math.min(9999, Math.max(0, Math.floor(Number(elapsedSec) || 0)))).padStart(4, '0');
  return `
    <div class="r2r-deck-stage">
      <div class="r2r-chassis" style="--r2r-tape-l:${tapeL};--r2r-tape-r:${tapeR}">
        <div class="r2r-reel-wrap r2r-reel-left" aria-hidden="true">
          <div class="r2r-tape-pack"></div>
          <img class="r2r-reel-img" src="/img/r2r-reel-blue.png" alt="">
          <div class="r2r-reel-sheen"></div>
        </div>
        <div class="r2r-reel-wrap r2r-reel-right" aria-hidden="true">
          <div class="r2r-tape-pack"></div>
          <img class="r2r-reel-img" src="/img/r2r-reel-blue.png" alt="">
          <div class="r2r-reel-sheen"></div>
        </div>
        <div class="r2r-counter" id="r2r-counter" aria-hidden="true">${digits}</div>
        <div class="r2r-vu-window">
          <canvas id="np-vu-canvas" class="vu-canvas r2r-vu-canvas" aria-hidden="true"></canvas>
          <div class="r2r-vu-glass" aria-hidden="true"></div>
        </div>
      </div>
    </div>
  `;
}

function buildScandiStreamerStageHtml({
  cov,
  coverAlt,
  title,
  artist,
  albumLine,
  eyebrowHtml,
  coverImgId = '',
  isRadio = false,
}) {
  return `
    <div class="scandi-streamer-stage">
      <div class="scandi-streamer-unit">
        <div class="scandi-oled-screen">
          <div class="scandi-oled-bg" style="background-image:url('${esc(cov)}')" aria-hidden="true"></div>
          <div class="scandi-oled-content">
            <div class="scandi-oled-cover ${isRadio ? 'is-radio' : ''}">
              <img${coverImgId ? ` id="${esc(coverImgId)}"` : ''} src="${esc(cov)}" alt="${esc(coverAlt)}">
            </div>
            <div class="scandi-oled-info">
              <div class="scandi-oled-eyebrow">${eyebrowHtml}</div>
              <h2 class="scandi-oled-title">${esc(title)}</h2>
              <div class="scandi-oled-artist">${esc(artist)}</div>
              <div class="scandi-oled-album">${esc(albumLine)}</div>
              <div class="scandi-oled-vu-wrap">
                <canvas id="np-vu-canvas" class="vu-canvas scandi-oled-vu" aria-hidden="true"></canvas>
              </div>
            </div>
          </div>
          <div class="scandi-oled-glare" aria-hidden="true"></div>
        </div>
        <button type="button" class="scandi-knob-btn" id="scandi-knob-play" title="${esc(t('pb.toggle'))}" aria-label="${esc(t('pb.toggle'))}">
          <span class="scandi-knob-halo" aria-hidden="true"></span>
        </button>
      </div>
    </div>
  `;
}

function openAlbumForTrack(track) {
  if (!track?.album) return;
  let targetArtist = track.album_artist || track.artist || '';
  let targetAlbum = track.album;
  const trackFile = String(track.file || '');
  const trackDir = trackFile.includes('/') ? trackFile.slice(0, trackFile.lastIndexOf('/')).toLowerCase() : '';
  const cacheList = state.albumsCache || state.albums || [];
  if (cacheList.length) {
    const exact = cacheList.find(
      (a) =>
        String(a.album || '').toLowerCase() === targetAlbum.toLowerCase() &&
        String(a.artist || '').toLowerCase() === targetArtist.toLowerCase()
    );
    const byFolder = !exact && trackDir
      ? cacheList.find((a) => {
          const cf = String(a.cover_file || '').toLowerCase();
          const adir = cf.includes('/') ? cf.slice(0, cf.lastIndexOf('/')) : '';
          if (!adir) return false;
          const parentA = adir.includes('/') ? adir.slice(0, adir.lastIndexOf('/')) : adir;
          const parentT = trackDir.includes('/') ? trackDir.slice(0, trackDir.lastIndexOf('/')) : trackDir;
          return adir === trackDir || (parentA && parentA === parentT && String(a.artist || '').toLowerCase() === targetArtist.toLowerCase());
        })
      : null;
    const hit = exact || byFolder;
    if (hit) {
      targetArtist = hit.artist;
      targetAlbum = hit.album;
    }
  }
  if (zen.isOpen()) zen.close();
  state.selectedAlbum = { artist: targetArtist, album: targetAlbum };
  state.albumBackContext = null;
  setView('album-detail', targetAlbum);
}

function renderNowPlaying(force = true) {
  const root = el('view-root');
  const d = state.player;
  const track = d?.track;
  const isAirPlay = d?.source === 'airplay';
  const isRadio = !isAirPlay && d?.playback_context === 'radio' && Boolean(d?.radio_station);
  const fmt = d?.format || track?.format || {};
  const elap = sync.getElapsed();
  const dur = Number(d?.duration || track?.duration || 0);
  const activeTheme = normalizeThemeId(state.theme.theme);
  const isPlaying = d?.state === 'play';
  const isPaused = d?.state === 'pause';
  const cassVolPct = (d?.bit_perfect_fixed_volume || d?.volume_available === false)
    ? 68
    : Math.max(8, Math.min(96, Number(d?.volume ?? 68)));

  const npSig = JSON.stringify([
    isRadio ? 'radio' : 'track',
    isAirPlay ? 1 : 0,
    activeTheme,
    isRadio ? d?.radio_station?.url : (track?.file || ''),
    track?.title || '',
    track?.artist || '',
    track?.album || '',
    Boolean(d?.is_favorite),
    Boolean(d?.pure_mode),
    Boolean(d?.dsp?.enabled),
    Boolean(d?.dsp?.eq_enabled),
    Boolean(d?.dsp?.night_loudness),
    Boolean(d?.dsp?.fir_enabled),
    d?.dr?.dr_score || 0,
    d?.signal_path?.summary || '',
    Boolean(d?.volume_leveling_active),
    state.trackMetaLoading ? 1 : 0,
    hasTrackFacts(state.trackMeta) ? (state.trackMeta?.summary_source || '1') : '',
    state.albumMeta?.bio ? (state.albumMeta.bio_source || '1') : '',
    state.artistMeta?.bio ? (state.artistMeta.bio_source || '1') : '',
  ]);
  if (!force && npSig === state.npRenderSig && root.querySelector('.np-hero')) {
    const heroEl = root.querySelector('.np-hero');
    heroEl.classList.toggle('is-playing', isPlaying);
    heroEl.classList.toggle('is-paused', isPaused);
    root.querySelector('.hifi-deck')?.classList.toggle('is-playing', isPlaying);
    const cassEl = root.querySelector('.cass-photo-chassis');
    if (cassEl) cassEl.style.setProperty('--cass-vol', `${cassVolPct}%`);
    if (!isPlaying) resetTubeGlow();
    vu.setPlaying(isPlaying);
    return;
  }
  state.npRenderSig = npSig;

  if (isRadio) {
    const rs = d.radio_station;
    const logo = radioLogoUrl(rs);
    const displayTitle = track?.title || rs.name;
    const displaySub = track?.title && track.title !== rs.name ? rs.name : (rs.country || t('np.live_radio'));
    const { mhz: freqMhz, pct: targetPct } = computeRadioDialPosition(rs);
    const initialPct = _lastRadioNeedlePct === null ? targetPct : _lastRadioNeedlePct;
    const radioAlbumLine = [rs.country, rs.tags].filter(Boolean).join(' • ');
    root.innerHTML = `
      <section class="np-hero has-vintage-radio ${isPlaying ? 'is-playing' : ''} ${isPaused ? 'is-paused' : ''}">
        ${buildVintageRadioStageHtml({ stationName: rs.name, initialPct })}
        <div class="np-meta">
          <div class="radio-station-row">
            <div class="radio-mini-cover">
              <img id="np-radio-img" src="${esc(logo)}" alt="${esc(rs.name)}">
            </div>
            <div class="radio-station-text">
              <div class="np-eyebrow">
                <span class="tech-badge radio-live">● ${esc(t('np.live_radio_badge'))}</span>
                ${fmt.badge ? `<span class="tech-badge ${fmt.is_hires ? 'hires' : ''}">${esc(fmt.badge)}</span>` : ''}
                <span class="tech-badge radio-freq-badge">FM ${freqMhz.toFixed(1)} MHz</span>
              </div>
              <h2 class="np-title">${esc(displayTitle)}</h2>
              <div class="np-artist">${esc(displaySub)}</div>
              <div class="np-album">${esc(radioAlbumLine)}</div>
            </div>
          </div>

          <div class="tech-strip">
            ${fmt.bitrate ? `<span class="tech-badge">${esc(fmt.bitrate)} kbps</span>` : ''}
            ${rs.countrycode ? `<span class="tech-badge">${esc(rs.countrycode)}</span>` : ''}
          </div>

          <div class="mobile-seek-card">
            <div class="seek-row">
              <span class="time-label" id="np-mob-elapsed">${formatTime(elap)}</span>
              <input type="range" class="ps-slider" id="np-mob-seek" min="0" max="100" step="1" value="100" disabled aria-label="Élő stream">
              <span class="time-label" id="np-mob-duration">${esc(t('pb.live'))}</span>
            </div>
          </div>

          <div class="np-actions">
            <button type="button" class="btn btn-primary" id="np-zen-btn">${esc(t('pb.zen'))}</button>
            <button type="button" class="btn" id="np-radio-browse">${esc(t('np.radio_browse'))}</button>
            <button type="button" class="btn" id="np-fav-btn">${uiIcon(d?.is_favorite ? 'heart-filled' : 'heart')}<span>${esc(t('np.fav_station'))}</span></button>
          </div>
        </div>
      </section>

      ${rs.tags || rs.homepage || rs.country ? `
        <article class="info-card">
          <h3><span>${esc(t('np.about_station'))}</span><span class="chip">${esc(rs.countrycode || t('nav.radio'))}</span></h3>
          <p>${esc([rs.name, rs.country ? t('np.country_prefix', { country: rs.country }) : '', rs.tags ? t('np.style_prefix', { tags: rs.tags }) : ''].filter(Boolean).join(' • '))}</p>
          ${rs.homepage ? `<div class="info-chips"><a class="chip" href="${esc(rs.homepage)}" target="_blank" rel="noopener noreferrer">${esc(t('np.open_website'))}</a></div>` : ''}
        </article>
      ` : ''}
    `;
    const npImg = document.getElementById('np-radio-img');
    if (npImg) {
      npImg.onerror = () => {
        if (npImg.src !== RADIO_FALLBACK_IMG) npImg.src = RADIO_FALLBACK_IMG;
      };
    }
    const needleEl = document.getElementById('radio-dial-needle');
    if (needleEl && Math.abs(targetPct - initialPct) > 0.05) {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          needleEl.style.setProperty('--radio-needle-x', `${targetPct.toFixed(2)}%`);
        });
      });
    }
    _lastRadioNeedlePct = targetPct;
    vu.setMode(getActiveVuMode(d));
    vu.setCanvas(document.getElementById('np-vu-canvas'));
    vu.setPlaying(isPlaying);
    document.getElementById('radio-knob-power')?.addEventListener('click', () => api.toggle());
    document.getElementById('radio-knob-tune')?.addEventListener('click', () => setView('radio'));
    document.getElementById('np-zen-btn')?.addEventListener('click', () => {
    ensureLyricsLoaded(track);
    zen.open();
  });
    document.getElementById('np-radio-browse')?.addEventListener('click', () => setView('radio'));
    document.getElementById('np-fav-btn')?.addEventListener('click', () => toggleCurrentFav());
    return;
  }

  const cov = coverUrl(track, isAirPlay, true);
  const meta = state.albumMeta;
  const tm = state.trackMeta;
  const tmReady = hasTrackFacts(tm);
  const bioText = meta?.bio || state.artistMeta?.bio || '';
  const bioSource = meta?.bio ? meta.bio_source : state.artistMeta?.bio_source || '';
  const isLeveling = Boolean(d?.volume_leveling_active && !isAirPlay);
  const gainDb = d?.track_loudness?.gain_db;
  const gainTxt = typeof gainDb === 'number' ? ` ${gainDb >= 0 ? '+' : ''}${gainDb.toFixed(1)} dB` : '';
  const showVinyl = activeTheme === 'vinyl-lounge';
  const showScandi = activeTheme === 'scandi-editorial';
  const showR2R = activeTheme === 'mcintosh-vu';
  const showCassette = activeTheme === 'retro-tube';
  const inlineVu =
    activeTheme === 'vinyl-lounge'
      ? `<div class="vu-wrapper"><canvas id="np-vu-canvas" class="vu-canvas" aria-hidden="true"></canvas></div>`
      : '';
  const deckVu = '';

  let npInfoCardHtml = '';
  if (track && state.trackMetaLoading) {
    npInfoCardHtml = `
      <article class="info-card">
        <h3><span>${esc(t('np.about_track'))}</span></h3>
        <p style="color:var(--text-subtle)">${esc(t('tr.loading'))}</p>
      </article>
    `;
  } else if (tmReady) {
    const factsHtml = buildTrackFactsHtml(tm);
    const parasHtml = buildTrackSummaryParagraphsHtml(tm.summary);
    const musHtml = tm.musicians?.length
      ? `<div class="track-section-label">${esc(t('tr.musicians'))}</div><div class="info-chips" style="margin-top:0.2rem">${tm.musicians
          .map((m) => `<span class="chip">${esc(m.name)}${m.role ? ` — ${esc(m.role)}` : ''}</span>`)
          .join('')}</div>`
      : '';
    const genresHtml =
      !tm.musicians?.length && tm.genres?.length
        ? `<div class="info-chips">${tm.genres.map((g) => `<span class="chip">${esc(g)}</span>`).join('')}</div>`
        : '';
    npInfoCardHtml = `
      <article class="info-card">
        <h3>
          <span>${esc(t('np.about_track'))}</span>
          ${tm.summary_source ? `<span class="chip">${esc(tm.summary_source)}</span>` : ''}
        </h3>
        ${factsHtml}
        ${parasHtml}
        ${musHtml}
        ${genresHtml}
      </article>
    `;
  } else if (bioText) {
    npInfoCardHtml = `
      <article class="info-card">
        <h3>
          <span>${esc(meta?.bio ? t('np.about_album') : t('np.about_artist'))}</span>
          <span class="chip">${esc(bioSource)}</span>
        </h3>
        <p>${esc(bioText)}</p>
        ${(meta?.genres?.length || meta?.credits?.length) ? `
          <div class="info-chips">
            ${(meta?.genres || []).map((g) => `<span class="chip">${esc(g)}</span>`).join('')}
            ${(meta?.credits || []).slice(0, 6).map((c) => `<span class="chip">${esc(c.name)} — ${esc(c.role)}</span>`).join('')}
          </div>
        ` : ''}
      </article>
    `;
  }

  const sig = d?.signal_path;
  const sigClass = sig?.quality === 'enhanced' ? 'leveling' : (sig?.quality === 'lossy' ? '' : 'bitperfect');
  const sigLabel = sig?.summary || (isLeveling ? `EBU R128${gainTxt}` : 'BIT-PERFECT');
  const drInfo = d?.dr;
  const drBadgeHtml = drInfo?.dr_score
    ? `<span class="dr-badge dr-${esc(drInfo.rating || 'high')}" title="${esc(t('sig.dr_label'))}: RMS ${esc(drInfo.rms_db)} dB / Peak ${esc(drInfo.peak_db)} dB">DR${esc(drInfo.dr_score)}</span>`
    : '';
  const dspOn = Boolean(d?.dsp?.enabled);

  const initialProg = dur > 0 ? Math.min(1, Math.max(0, elap / dur)) : 0;
  const vinylSide = showVinyl ? computeVinylSideProgress(d, state.queue, elap, dur) : null;
  const curAlbKey = `${track?.album_artist || track?.artist || ''}::${track?.album || ''}`;
  const stackForRender = showVinyl && state.vinylStackKey === curAlbKey ? state.vinylStackAlbums : [];
  const trackEyebrow = `
    ${fmt.badge ? `<span class="tech-badge ${fmt.is_hires ? 'hires' : ''}">${esc(fmt.badge)}</span>` : ''}
    ${track ? `<button type="button" class="tech-badge tech-badge-btn ${sigClass}" id="np-signal-btn" title="${esc(t('sig.title'))}">● ${esc(sigLabel)}</button>` : ''}
    ${drBadgeHtml}
    ${isAirPlay ? `<span class="tech-badge hires">AirPlay • Apple Music</span>` : ''}
  `;
  const trackAlbumLine = `${track?.album || ''}${track?.date ? ` • ${track.date.slice(0, 4)}` : ''}`;
  const scandiEyebrow = `
    ${fmt.badge ? `<span class="tech-badge ${fmt.is_hires ? 'hires' : ''}">${esc(fmt.badge)}</span>` : ''}
    ${track ? `<button type="button" class="tech-badge tech-badge-btn ${sigClass}" id="np-signal-btn" title="${esc(t('sig.title'))}">● ${esc(sigLabel)}</button>` : ''}
    ${drBadgeHtml}
    ${fmt.bitrate ? `<span class="tech-badge">${esc(fmt.bitrate)} kbps</span>` : ''}
    ${isAirPlay ? `<span class="tech-badge hires">AirPlay</span>` : ''}
  `;
  root.innerHTML = `
    <section class="np-hero ${showVinyl ? 'has-turntable' : ''} ${showScandi ? 'has-scandi-streamer' : ''} ${showR2R ? 'has-r2r-deck' : ''} ${showCassette ? 'has-cassette-deck' : ''} ${isPlaying ? 'is-playing' : ''} ${isPaused ? 'is-paused' : ''}">
      ${showVinyl
        ? buildVinylTurntableStageHtml(cov, track?.album || 'Borító', vinylSide ? vinylSide.ratio : initialProg, stackForRender, vinylSide)
        : showScandi
          ? buildScandiStreamerStageHtml({
              cov,
              coverAlt: track?.album || 'Borító',
              title: track?.title || t('np.pick_music'),
              artist: track?.artist || '',
              albumLine: trackAlbumLine,
              eyebrowHtml: scandiEyebrow,
            })
          : showCassette
            ? buildCassetteDeckStageHtml({
                progressRatio: initialProg,
                elapsedSec: elap,
                labelTitle: track?.title || t('np.pick_music'),
                labelSub: track?.artist || '',
                isPlaying,
                isPaused,
                isHiRes: Boolean(fmt.is_hires),
                isLossless: sig?.quality !== 'lossy',
                volumePct: cassVolPct,
              })
          : showR2R
            ? buildR2RDeckStageHtml(initialProg, elap)
            : `<div class="np-cover-stage">
                <div class="np-cover-wrap">
                  <img src="${esc(cov)}" alt="${esc(track?.album || 'Borító')}">
                </div>
              </div>`}
      <div class="np-meta">
        ${showScandi ? '' : (showR2R || showCassette) ? `
          <div class="${showCassette ? 'cass-album-row' : 'r2r-album-row'}">
            <div class="${showCassette ? 'cass-mini-cover' : 'r2r-mini-cover'}">
              <img src="${esc(cov)}" alt="${esc(track?.album || 'Borító')}">
            </div>
            <div class="${showCassette ? 'cass-album-text' : 'r2r-album-text'}">
              <div class="np-eyebrow">${trackEyebrow}</div>
              <h2 class="np-title">${esc(track?.title || t('np.pick_music'))}</h2>
              <div class="np-artist">${esc(track?.artist || '')}</div>
              <div class="np-album">${esc(trackAlbumLine)}</div>
            </div>
          </div>
          <div class="tech-strip">
            ${fmt.bitrate ? `<span class="tech-badge">${esc(fmt.bitrate)} kbps</span>` : ''}
            ${meta?.label ? `<span class="tech-badge">${esc(meta.label)}</span>` : ''}
            ${track?.genre ? `<span class="tech-badge">${esc(track.genre)}</span>` : ''}
          </div>
        ` : `
          <div class="np-eyebrow">${trackEyebrow}</div>
          <h2 class="np-title">${esc(track?.title || t('np.pick_music'))}</h2>
          <div class="np-artist">${esc(track?.artist || '')}</div>
          <div class="np-album">${esc(trackAlbumLine)}</div>

          <div class="tech-strip">
            ${fmt.bitrate ? `<span class="tech-badge">${esc(fmt.bitrate)} kbps</span>` : ''}
            ${meta?.label ? `<span class="tech-badge">${esc(meta.label)}</span>` : ''}
            ${track?.genre ? `<span class="tech-badge">${esc(track.genre)}</span>` : ''}
          </div>
        `}

        ${inlineVu}

        <div class="mobile-seek-card">
          <div class="seek-row">
            <span class="time-label" id="np-mob-elapsed">${formatTime(elap)}</span>
            <input type="range" class="ps-slider" id="np-mob-seek" min="0" max="${dur > 0 ? dur : 100}" step="0.1" value="${dur > 0 ? elap : 0}" aria-label="Lejátszási pozíció">
            <span class="time-label" id="np-mob-duration">${formatTime(dur)}</span>
          </div>
        </div>

        <div class="np-actions">
          <button type="button" class="btn btn-primary" id="np-zen-btn">${esc(t('pb.zen'))}</button>
          ${!isAirPlay && track?.album ? `<button type="button" class="btn" id="np-open-album">${esc(t('np.back_to_album'))}</button>` : ''}
          ${!isAirPlay && track ? `<button type="button" class="btn" id="np-add-playlist">${esc(t('np.add_playlist'))}</button>` : ''}
          ${!isAirPlay && track ? `<button type="button" class="btn" id="np-fav-btn">${uiIcon(d?.is_favorite ? 'heart-filled' : 'heart')}<span>${esc(d?.is_favorite ? t('np.fav_in') : t('np.fav'))}</span></button>` : ''}
          ${track ? `<button type="button" class="btn" id="np-lyrics-btn">${esc(t('np.lyrics'))}</button>` : ''}
          ${track ? `<button type="button" class="btn" id="np-info-btn">${esc(t('np.track_info'))}</button>` : ''}
          ${!isAirPlay && track ? `<button type="button" class="btn" id="np-booklet-btn">${esc(t('bk.btn'))}</button>` : ''}
          ${(() => {
            const loudOn = Boolean(d?.dsp?.night_loudness);
            const firOn = Boolean(d?.dsp?.fir_enabled);
            const eqOn = Boolean(d?.dsp?.eq_enabled);
            const pureOn = Boolean(d?.pure_mode);
            const directOn = !dspOn && !pureOn;
            const dspBtnCls = pureOn
              ? 'is-active is-pure'
              : (firOn || eqOn)
                ? 'is-active is-dsp'
                : directOn
                  ? 'is-active is-direct'
                  : '';
            const dspBtnLbl =
              firOn && eqOn
                ? 'FIR + EQ'
                : firOn
                  ? 'FIR • ON'
                  : eqOn
                    ? 'EQ • ON'
                    : pureOn
                      ? 'Pure • ON'
                      : directOn
                        ? 'Pure Direct'
                        : 'EQ / FIR';
            return `
              <button type="button" class="btn mode-toggle-btn ${loudOn ? 'is-active is-loudness' : ''}" id="np-loudness-btn" aria-pressed="${loudOn ? 'true' : 'false'}"><span class="mode-led" aria-hidden="true"></span><span>${esc(t('dsp.loudness_btn'))}</span></button>
              <button type="button" class="btn mode-toggle-btn ${dspBtnCls}" id="np-dsp-btn"><span class="mode-led" aria-hidden="true"></span><span>${esc(dspBtnLbl)}</span></button>
            `;
          })()}
        </div>
      </div>
    </section>
    ${deckVu}

    ${npInfoCardHtml}
  `;

  vu.setMode(getActiveVuMode(d));
  vu.setCanvas(document.getElementById('np-vu-canvas'));
  vu.setPlaying(isPlaying);

  if (showVinyl) {
    bindVinylStackClicks(document.getElementById('vinyl-stack-slot'), stackForRender);
    if (track?.album && state.vinylStackKey !== curAlbKey) {
      fetchVinylStackAlbums(track.album_artist || track.artist, track.album);
    }
    if (vinylSide?.hasTwoSides) {
      const prevKey = state.lastVinylAlbumKey;
      const prevSide = state.lastVinylSide;
      state.lastVinylAlbumKey = vinylSide.albumKey;
      state.lastVinylSide = vinylSide.side;
      if (prevKey && prevKey === vinylSide.albumKey && prevSide && prevSide !== vinylSide.side) {
        triggerVinylSideFlip(prevSide, vinylSide.side);
      }
    } else {
      state.lastVinylAlbumKey = vinylSide?.albumKey || '';
      state.lastVinylSide = vinylSide?.side || '';
    }
  }

  const mobSeek = document.getElementById('np-mob-seek');
  if (mobSeek) bindSeekSlider(mobSeek);

  document.getElementById('scandi-knob-play')?.addEventListener('click', () => api.toggle());
  document.getElementById('cass-key-prev')?.addEventListener('click', () => api.prev());
  document.getElementById('cass-key-next')?.addEventListener('click', () => api.next());
  document.getElementById('cass-key-play')?.addEventListener('click', () => api.toggle());
  document.getElementById('cass-key-stop')?.addEventListener('click', () => api.stop());
  document.getElementById('cass-key-pause')?.addEventListener('click', () => api.toggle());
  document.getElementById('np-signal-btn')?.addEventListener('click', () => openSignalPathDialog());
  document.getElementById('np-loudness-btn')?.addEventListener('click', async () => {
    const next = !Boolean(state.player?.dsp?.night_loudness);
    try {
      const saved = await api.setNightLoudness(next);
      state.dspState = saved;
      if (state.player) {
        state.player.pure_mode = Boolean(saved.pure_mode);
        state.player.dsp = {
          ...(state.player.dsp || {}),
          night_loudness: Boolean(saved.night_loudness),
          enabled: Boolean(saved.night_loudness || (saved.enabled && saved.preset !== 'pure_direct') || (saved.fir?.enabled && saved.fir?.active_id)),
        };
        handlePlayerState(state.player);
      }
      toast(next ? t('dsp.loudness_on') : t('dsp.loudness_off'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  document.getElementById('np-dsp-btn')?.addEventListener('click', () => openDspDialog());
  document.getElementById('np-booklet-btn')?.addEventListener('click', () => {
    if (track) openBookletDialog(track.album_artist || track.artist, track.album, track.file || '');
  });
  document.getElementById('np-zen-btn')?.addEventListener('click', () => {
    ensureLyricsLoaded(track);
    zen.open();
  });
  document.getElementById('np-open-album')?.addEventListener('click', () => {
    openAlbumForTrack(track || state.player?.last_track || state.lastPlayedTrack);
  });
  document.getElementById('np-add-playlist')?.addEventListener('click', () => {
    if (track) openAddToPlaylistDialog(track);
  });
  document.getElementById('np-info-btn')?.addEventListener('click', () => {
    if (track) openTrackInfoDialog(track);
  });
  document.getElementById('np-fav-btn')?.addEventListener('click', () => toggleCurrentFav());
  document.getElementById('np-lyrics-btn')?.addEventListener('click', () => {
    if (window.innerWidth <= 1120) {
      openLyricsDialog();
    } else {
      switchSideTab('lyrics');
    }
  });
}

function _filterAndSortAlbumsLocal(allAlbums, f) {
  const ql = String(f.q || '').trim().toLowerCase();
  const gLow = String(f.genre || '').trim().toLowerCase();
  const decadesSet = new Set();
  const out = [];
  for (const a of allAlbums) {
    const yrStr = String(a.year || '').slice(0, 4);
    const decStr = /^\d{4}$/.test(yrStr) ? `${yrStr.slice(0, 3)}0` : '';
    if (decStr) decadesSet.add(decStr);
    if (ql && !String(a.album || '').toLowerCase().includes(ql) && !String(a.artist || '').toLowerCase().includes(ql)) {
      continue;
    }
    if (f.hires && !a.is_hires) continue;
    if (gLow && !String(a.genre || '').toLowerCase().includes(gLow)) continue;
    if (f.decade && decStr !== f.decade) continue;
    if (f.dr_min > 0 && (!a.dr_score || a.dr_score < f.dr_min)) continue;
    out.push(a);
  }
  if (f.sort === 'artist') {
    out.sort((a, b) =>
      String(a.artist || '').toLowerCase().localeCompare(String(b.artist || '').toLowerCase()) ||
      String(a.year || '').localeCompare(String(b.year || '')) ||
      String(a.album || '').toLowerCase().localeCompare(String(b.album || '').toLowerCase())
    );
  } else if (f.sort === 'year') {
    out.sort((a, b) =>
      String(b.year || '0000').localeCompare(String(a.year || '0000')) ||
      String(b.album || '').toLowerCase().localeCompare(String(a.album || '').toLowerCase())
    );
  } else {
    out.sort((a, b) =>
      String(a.album || '').toLowerCase().localeCompare(String(b.album || '').toLowerCase()) ||
      String(a.artist || '').toLowerCase().localeCompare(String(b.artist || '').toLowerCase())
    );
  }
  return {
    albums: out,
    available_decades: [...decadesSet].sort().reverse(),
  };
}

function _albumCardHtml(a, idx) {
  const drCls = a.dr_score >= 10 ? 'dr-high' : (a.dr_score >= 7 ? 'dr-medium' : 'dr-low');
  return `
    <button type="button" class="album-card" data-alb-idx="${idx}">
      <div class="album-cover-box">
        <img loading="lazy" decoding="async" src="${esc(coverUrl(a))}" alt="${esc(a.album)}">
        ${a.is_hires ? `<span class="album-cover-badge">HI-RES</span>` : ''}
        ${a.dr_score ? `<span class="album-cover-dr ${drCls}">DR${esc(a.dr_score)}</span>` : ''}
      </div>
      <div class="album-title">${esc(a.album)}</div>
      <div class="album-artist">${esc(a.artist)}</div>
      <div class="album-sub">${esc(a.year || '—')}${a.disc_count > 1 ? ` • ${esc(t('alb.discs_badge', { n: a.disc_count }))}` : ''} • ${esc(a.format?.badge || 'FLAC')}</div>
    </button>`;
}

function _renderAlbumsChunked(grid, albums, token) {
  const FIRST_BATCH = 60;
  const NEXT_BATCH = 80;
  grid.innerHTML = albums.slice(0, FIRST_BATCH).map((a, i) => _albumCardHtml(a, i)).join('');
  let offset = FIRST_BATCH;
  if (offset >= albums.length) return;
  const step = () => {
    if (token !== state.albumRenderToken || !grid.isConnected) return;
    const end = Math.min(offset + NEXT_BATCH, albums.length);
    let html = '';
    for (let i = offset; i < end; i++) {
      html += _albumCardHtml(albums[i], i);
    }
    grid.insertAdjacentHTML('beforeend', html);
    offset = end;
    if (offset < albums.length) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

async function renderAlbumsView() {
  const root = el('view-root');
  if (!state.genres.length) {
    api.getGenres().then((r) => { state.genres = r.genres || []; }).catch(() => {});
  }
  const f = state.albumFilter;
  const canUseLocal = Boolean(state.albumsCache && !f.unplayed && !f.favorites_only);
  let data;
  if (canUseLocal) {
    data = _filterAndSortAlbumsLocal(state.albumsCache, f);
    if (Date.now() - state.albumsCacheAt > 60000) {
      api.getAlbums({ sort: 'album' }).then((fresh) => {
        if (fresh?.albums) {
          state.albumsCache = fresh.albums;
          state.albumsCacheAt = Date.now();
        }
      }).catch(() => {});
    }
  } else {
    data = await api.getAlbums(f).catch(() => ({ albums: [], available_decades: [] }));
    const isUnfiltered = !f.q && !f.hires && !f.genre && !f.decade && !f.unplayed && !f.dr_min && !f.favorites_only;
    if (isUnfiltered && data.albums) {
      state.albumsCache = data.albums;
      state.albumsCacheAt = Date.now();
    }
  }
  state.albums = data.albums || [];
  state.availableDecades = data.available_decades || [];
  const noSmart = !f.hires && !f.unplayed && !f.dr_min && !f.favorites_only;
  const token = ++state.albumRenderToken;

  root.innerHTML = `
    <div class="toolbar">
      <input type="search" class="input search-input" id="alb-search" placeholder="${esc(t('alb.search_ph'))}" value="${esc(f.q)}">
      <select class="select" id="alb-genre">
        <option value="">${esc(t('alb.all_genres'))}</option>
        ${state.genres.map((g) => `<option value="${esc(g)}" ${f.genre === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}
      </select>
      <select class="select" id="alb-decade">
        <option value="">${esc(t('alb.all_decades'))}</option>
        ${state.availableDecades.map((dc) => `<option value="${esc(dc)}" ${f.decade === dc ? 'selected' : ''}>${esc(dc)}s</option>`).join('')}
      </select>
      <select class="select" id="alb-sort">
        <option value="album" ${f.sort === 'album' ? 'selected' : ''}>${esc(t('alb.sort_album'))}</option>
        <option value="artist" ${f.sort === 'artist' ? 'selected' : ''}>${esc(t('alb.sort_artist'))}</option>
        <option value="year" ${f.sort === 'year' ? 'selected' : ''}>${esc(t('alb.sort_year'))}</option>
      </select>
      <button type="button" class="btn" id="alb-fetch-covers">${esc(t('alb.fetch_covers'))}</button>
    </div>
    <div class="smart-filter-bar">
      <button type="button" class="chip-btn ${noSmart ? 'active' : ''}" id="alb-flt-all">${esc(t('alb.filter_all'))}</button>
      <button type="button" class="chip-btn ${f.hires ? 'active' : ''}" id="alb-hires">${esc(t('alb.hires'))}</button>
      <button type="button" class="chip-btn ${f.unplayed ? 'active' : ''}" id="alb-unplayed">${esc(t('alb.filter_unplayed'))}</button>
      <button type="button" class="chip-btn ${f.dr_min >= 10 ? 'active' : ''}" id="alb-dr10">${esc(t('alb.filter_dr10'))}</button>
      <button type="button" class="chip-btn ${f.favorites_only ? 'active' : ''}" id="alb-favonly">${esc(t('alb.filter_fav'))}</button>
    </div>
    ${state.albums.length ? `<div class="album-grid" id="alb-grid"></div>` : `<div class="empty-state">${esc(t('alb.no_results'))}</div>`}
  `;

  const grid = document.getElementById('alb-grid');
  if (grid) {
    _renderAlbumsChunked(grid, state.albums, token);
    grid.addEventListener('click', (ev) => {
      const card = ev.target.closest('[data-alb-idx]');
      if (!card) return;
      const a = state.albums[Number(card.dataset.albIdx)];
      if (a) {
        state.selectedAlbum = a;
        state.albumBackContext = null;
        setView('album-detail', a.album);
      }
    });
  }

  let debounce;
  document.getElementById('alb-search')?.addEventListener('input', (ev) => {
    clearTimeout(debounce);
    state.albumFilter.q = ev.target.value;
    debounce = setTimeout(() => renderAlbumsView(), 180);
  });
  document.getElementById('alb-flt-all')?.addEventListener('click', () => {
    Object.assign(state.albumFilter, { hires: false, unplayed: false, dr_min: 0, favorites_only: false, decade: '' });
    renderAlbumsView();
  });
  document.getElementById('alb-hires')?.addEventListener('click', () => {
    state.albumFilter.hires = !state.albumFilter.hires;
    renderAlbumsView();
  });
  document.getElementById('alb-unplayed')?.addEventListener('click', () => {
    state.albumFilter.unplayed = !state.albumFilter.unplayed;
    renderAlbumsView();
  });
  document.getElementById('alb-dr10')?.addEventListener('click', () => {
    state.albumFilter.dr_min = state.albumFilter.dr_min >= 10 ? 0 : 10;
    renderAlbumsView();
  });
  document.getElementById('alb-favonly')?.addEventListener('click', () => {
    state.albumFilter.favorites_only = !state.albumFilter.favorites_only;
    renderAlbumsView();
  });
  document.getElementById('alb-genre')?.addEventListener('change', (ev) => {
    state.albumFilter.genre = ev.target.value;
    renderAlbumsView();
  });
  document.getElementById('alb-decade')?.addEventListener('change', (ev) => {
    state.albumFilter.decade = ev.target.value;
    renderAlbumsView();
  });
  document.getElementById('alb-sort')?.addEventListener('change', (ev) => {
    state.albumFilter.sort = ev.target.value;
    renderAlbumsView();
  });
  document.getElementById('alb-fetch-covers')?.addEventListener('click', () => openCoversDialog());
}

function getActiveAlbumTrackState() {
  const d = state.player;
  if (!d || d.source === 'airplay' || d.playback_context === 'radio' || d.state === 'stop') {
    return { file: '', isPlaying: false };
  }
  return {
    file: String(d.track?.file || '').replace(/^\/+/, ''),
    isPlaying: d.state === 'play',
  };
}

function refreshAlbumActiveTrack() {
  if (state.view !== 'album-detail') return;
  const active = getActiveAlbumTrackState();
  const rows = document.querySelectorAll('#view-root .album-track-row');
  rows.forEach((row) => {
    const isCurrent = Boolean(active.file && row.dataset.trackFile && row.dataset.trackFile === active.file);
    row.classList.toggle('active', isCurrent);
    if (isCurrent) {
      row.setAttribute('aria-current', 'true');
    } else {
      row.removeAttribute('aria-current');
    }
    const idxEl = row.querySelector('.album-track-idx');
    if (!idxEl) return;
    if (isCurrent) {
      const bars = idxEl.querySelector('.eq-bars');
      if (bars) {
        bars.classList.toggle('playing', active.isPlaying);
      } else {
        idxEl.innerHTML = eqBarsHtml(active.isPlaying);
      }
    } else if (idxEl.querySelector('.eq-bars') || idxEl.textContent !== (row.dataset.trackNum || '')) {
      idxEl.textContent = row.dataset.trackNum || '';
    }
  });
}

async function renderAlbumDetailView(artist, album) {
  const root = el('view-root');
  const backCtx = state.albumBackContext;
  const hasArtistCtx = backCtx?.from === 'artist-detail';
  const [trRes, artistAlbsRes] = await Promise.all([
    api.getAlbumTracks(artist, album).catch(() => ({ tracks: [] })),
    !hasArtistCtx && artist
      ? api.getArtistAlbums(artist).catch(() => ({ albums: [] }))
      : Promise.resolve(null),
  ]);
  const tracks = trRes.tracks || [];
  const first = tracks[0] || state.selectedAlbum;

  const activeTrack = getActiveAlbumTrackState();
  const discNumOf = (tr) => {
    const p = String(tr?.disc || '1').split('/')[0].trim();
    const n = parseInt(p, 10);
    return Number.isFinite(n) && n > 0 ? n : 1;
  };
  const distinctDiscs = [...new Set(tracks.map(discNumOf))];
  const isMultiDisc = distinctDiscs.length > 1;
  let lastDisc = null;
  const trackListHtml = tracks
    .map((tItem, i) => {
      const dNum = discNumOf(tItem);
      let headerHtml = '';
      if (isMultiDisc && dNum !== lastDisc) {
        lastDisc = dNum;
        const sub = tItem.disc_subtitle ? ` — ${esc(tItem.disc_subtitle)}` : '';
        headerHtml = `<div class="disc-section-header">${esc(t('alb.disc_header', { n: dNum }))}${sub}</div>`;
      }
      const normFile = String(tItem.file || '').replace(/^\/+/, '');
      const trackNumLabel = String(tItem.track || i + 1);
      const isCurrent = Boolean(activeTrack.file && normFile && normFile === activeTrack.file);
      return `${headerHtml}
        <div class="list-row album-track-row ${isCurrent ? 'active' : ''}" data-track-file="${esc(normFile)}" data-track-num="${esc(trackNumLabel)}"${isCurrent ? ' aria-current="true"' : ''}>
          <span class="row-dur album-track-idx">${isCurrent ? eqBarsHtml(activeTrack.isPlaying) : esc(trackNumLabel)}</span>
          <button type="button" class="row-main" style="text-align:left" data-play-idx="${i}">
            <div class="row-title">${esc(tItem.title)}</div>
            <div class="row-sub">${esc(tItem.artist)} • ${esc(tItem.format?.badge || '')}</div>
          </button>
          <span class="row-dur">${formatTime(tItem.duration)}</span>
          <div class="row-actions">
            <button type="button" class="icon-btn" data-pl-add-idx="${i}" title="${esc(t('pb.add_playlist'))}">${uiIcon('playlist-add')}</button>
            <button type="button" class="icon-btn" data-add-uri="${esc(tItem.file)}" title="${esc(t('alb.add_queue'))}">+</button>
          </div>
        </div>`;
    })
    .join('');

  const isVarious = String(artist || '').toLowerCase().includes('various');
  let backArtistName = '';
  let backAlbumCount = 0;
  if (hasArtistCtx) {
    backArtistName = backCtx.artistName;
    backAlbumCount = backCtx.artistAlbumCount;
  } else if (artist) {
    const fetchedAlbs = artistAlbsRes?.albums || [];
    backAlbumCount = fetchedAlbs.length;
    backArtistName = isVarious ? COMPILATIONS_KEY : (fetchedAlbs[0]?.artist || artist);
  }
  const backLabel = backArtistName && backAlbumCount > 1
    ? t('alb.back_artist_albums')
    : (backArtistName && backAlbumCount === 1 ? t('art.back') : t('alb.back'));

  root.innerHTML = `
    <div style="margin-bottom:0.85rem">
      <button type="button" class="btn" id="back-to-albums">${esc(backLabel)}</button>
    </div>
    <div class="detail-head">
      <img class="detail-cover" src="${esc(coverUrl(first, false, true))}" alt="${esc(album)}">
      <div>
        <div class="np-eyebrow">
          ${first?.format?.badge ? `<span class="tech-badge ${first.format.is_hires ? 'hires' : ''}">${esc(first.format.badge)}</span>` : ''}
          ${isMultiDisc ? `<span class="tech-badge">${esc(t('alb.discs_badge', { n: distinctDiscs.length }))}</span>` : ''}
          ${trRes.dr_score ? `<span class="dr-badge ${trRes.dr_score >= 10 ? 'dr-high' : (trRes.dr_score >= 7 ? 'dr-medium' : 'dr-low')}">DR${esc(trRes.dr_score)}</span>` : ''}
          <span id="album-label-badge-slot"></span>
        </div>
        <h2 style="margin:0.4rem 0 0.25rem;font-size:1.85rem">${esc(album)}</h2>
        <div class="detail-artist-line">${esc(artist)}<span id="album-year-slot">${first?.date ? ` • ${esc(first.date.slice(0, 4))}` : ''}</span></div>
        <div style="display:flex;flex-wrap:wrap;gap:0.55rem">
          <button type="button" class="btn btn-primary" id="play-full-album">${uiIcon('play')}<span>${esc(t('alb.play'))}</span></button>
          <button type="button" class="btn" id="album-zen-btn">${esc(t('pb.zen'))}</button>
          <button type="button" class="btn" id="album-info-modal">${esc(t('alb.detailed_info'))}</button>
          ${trRes.has_extras ? `<button type="button" class="btn" id="album-booklet-btn">${esc(t('bk.title'))}</button>` : ''}
          <button type="button" class="btn" id="album-refresh-cover">${esc(t('alb.refresh_cover'))}</button>
          <button type="button" class="btn" id="album-search-cover">${esc(t('alb.search_cover'))}</button>
          <button type="button" class="btn" id="album-edit-meta">${esc(t('meta.edit_btn'))}</button>
        </div>
      </div>
    </div>
    <div id="album-meta-slot"></div>
    <div class="list-stack">
      ${trackListHtml}
    </div>
  `;

  api.getAlbumMeta(artist, album).then((meta) => {
    if (!meta || state.view !== 'album-detail') return;
    if (state.selectedAlbum?.artist !== artist || state.selectedAlbum?.album !== album) return;
    if (meta.label) {
      const slot = document.getElementById('album-label-badge-slot');
      if (slot) slot.innerHTML = `<span class="tech-badge">${esc(meta.label)}</span>`;
    }
    if (meta.year) {
      const yrSlot = document.getElementById('album-year-slot');
      if (yrSlot) yrSlot.textContent = ` • ${String(meta.year).slice(0, 4)}`;
    }
    if (meta.bio) {
      const metaSlot = document.getElementById('album-meta-slot');
      if (metaSlot) {
        metaSlot.innerHTML = `<article class="info-card" style="margin-bottom:1.15rem"><h3><span>${esc(t('alb.desc'))}</span><span class="chip">${esc(meta.bio_source)}</span></h3><p>${esc(meta.bio)}</p></article>`;
      }
    }
  }).catch(() => {});

  document.getElementById('back-to-albums')?.addEventListener('click', () => {
    if (backArtistName && backAlbumCount > 1) {
      state.selectedArtist = backArtistName;
      setView(
        'artist-detail',
        backArtistName === COMPILATIONS_KEY ? t('art.compilations') : backArtistName
      );
    } else if (backArtistName && backAlbumCount === 1) {
      state.artistsReturnTo = backArtistName;
      setView('artists');
    } else {
      setView('albums');
    }
  });
  document.getElementById('play-full-album')?.addEventListener('click', async () => {
    await api.queuePlayAlbum(artist, album, 0);
    toast(t('toast.playing', { name: album }));
  });
  document.getElementById('album-zen-btn')?.addEventListener('click', () => zen.open());
  document.getElementById('album-info-modal')?.addEventListener('click', () => openInfoDialog(artist, album));
  document.getElementById('album-booklet-btn')?.addEventListener('click', () => openBookletDialog(artist, album, first?.file || ''));
  document.getElementById('album-search-cover')?.addEventListener('click', () => openCoverSearchDialog(artist, album, first?.file || ''));
  document.getElementById('album-edit-meta')?.addEventListener('click', () => openMetaEditDialog({ type: 'album', artist, album }));
  document.getElementById('album-refresh-cover')?.addEventListener('click', async (ev) => {
    const btn = ev.currentTarget;
    btn.disabled = true;
    try {
      const res = await api.refreshAlbumCover(artist, album, first?.file || '');
      bumpCoverVersion();
      if (res.ok) {
        toast(t('toast.cover_updated', { src: res.source || 'Internet' }));
      } else {
        toast(t('toast.cover_not_found'));
      }
      refreshUiAfterCoverChange(artist, album, first?.file || '');
      renderAlbumDetailView(artist, album);
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
      btn.disabled = false;
    }
  });
  root.querySelectorAll('[data-play-idx]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.queuePlayAlbum(artist, album, Number(b.dataset.playIdx));
    });
  });
  root.querySelectorAll('[data-pl-add-idx]').forEach((b) => {
    b.addEventListener('click', () => {
      const tr = tracks[Number(b.dataset.plAddIdx)];
      if (tr) openAddToPlaylistDialog(tr);
    });
  });
  root.querySelectorAll('[data-add-uri]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.queueAdd(b.dataset.addUri);
      toast(t('toast.added_queue'));
    });
  });
}

async function renderArtistsView() {
  _cleanupArtistsScrollTracking();
  const returnArtist = state.artistsReturnTo;
  state.artistsReturnTo = null;
  const root = el('view-root');
  if (state.artistsCache) {
    state.artists = state.artistsCache;
    if (Date.now() - state.artistsCacheAt > 60000) {
      api.getArtists().then((fresh) => {
        if (fresh?.artists) {
          state.artistsCache = fresh.artists;
          state.artistsCacheAt = Date.now();
        }
      }).catch(() => {});
    }
  } else {
    const data = await api.getArtists().catch(() => ({ artists: [] }));
    state.artists = data.artists || [];
    state.artistsCache = state.artists;
    state.artistsCacheAt = Date.now();
  }

  if (!state.artists.length) {
    root.innerHTML = `<div class="empty-state">${esc(t('art.empty'))}</div>`;
    return;
  }

  let compilationItem = null;
  const buckets = new Map();
  for (const a of state.artists) {
    if (a.is_compilation || a.name === COMPILATIONS_KEY) {
      compilationItem = a;
      continue;
    }
    const letter = _artistIndexBucket(a.name);
    if (!buckets.has(letter)) buckets.set(letter, []);
    buckets.get(letter).push(a);
  }
  for (const arr of buckets.values()) {
    arr.sort((x, y) => String(x.name || '').localeCompare(String(y.name || ''), undefined, { sensitivity: 'base' }));
  }

  const activeLetters = ALPHA_INDEX_ORDER.filter((ltr) => buckets.has(ltr));
  const secIdFor = (ltr) => `artist-sec-${ltr === '#' ? 'num' : ltr}`;

  const compHtml = compilationItem ? `
    <div class="list-stack" style="margin-bottom:0.35rem">
      <button type="button" class="list-row compilation-row" style="text-align:left" data-artist="${esc(COMPILATIONS_KEY)}">
        <span class="artist-folder-avatar" aria-hidden="true">${uiIcon('folder')}</span>
        <div class="row-main">
          <div class="row-title">${esc(t('art.compilations'))}</div>
          <div class="row-sub">${compilationItem.album_count ? esc(t('art.comp_albums', { count: compilationItem.album_count })) : esc(t('art.comp_sub'))}</div>
        </div>
        <span class="row-dur">→</span>
      </button>
    </div>
  ` : '';

  const sectionsHtml = activeLetters.map((ltr) => {
    const rows = buckets.get(ltr).map((a) => `
      <button type="button" class="list-row" style="text-align:left" data-artist="${esc(a.name)}">
        <img class="row-thumb artist-avatar" loading="lazy" decoding="async" src="${esc(artistImageUrl(a.name))}" alt="${esc(a.name)}">
        <div class="row-main">
          <div class="row-title">${esc(a.name)}</div>
          <div class="row-sub">${a.track_count ? esc(t('art.count', { count: a.track_count })) : esc(t('art.artist'))}</div>
        </div>
        <span class="row-dur">→</span>
      </button>
    `).join('');
    return `
      <section class="artist-alpha-section" id="${secIdFor(ltr)}" data-alpha-sec="${ltr}" tabindex="-1">
        <div class="artist-alpha-heading">${ltr}</div>
        <div class="list-stack">${rows}</div>
      </section>
    `;
  }).join('');

  const railHtml = ALPHA_INDEX_ORDER.map((ltr) => {
    if (buckets.has(ltr)) {
      return `<a href="#${secIdFor(ltr)}" class="alpha-index-item" data-alpha-jump="${ltr}" data-alpha-letter="${ltr}">${ltr}</a>`;
    }
    return `<span class="alpha-index-item is-empty" data-alpha-letter="${ltr}" aria-hidden="true">${ltr}</span>`;
  }).join('');

  root.innerHTML = `
    <div class="artists-layout">
      <div class="artists-main-col" id="artists-list">
        ${compHtml}
        ${sectionsHtml}
      </div>
      <nav class="alpha-index-rail" id="alpha-index-rail" aria-label="${esc(t('art.alpha_nav'))}">${railHtml}</nav>
      <div class="alpha-scrub-hud" id="alpha-scrub-hud" aria-hidden="true"></div>
    </div>
  `;

  document.getElementById('artists-list')?.addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-artist]');
    if (!b) return;
    state.selectedArtist = b.dataset.artist;
    setView('artist-detail', b.dataset.artist === COMPILATIONS_KEY ? t('art.compilations') : b.dataset.artist);
  });

  const rail = document.getElementById('alpha-index-rail');
  const hud = document.getElementById('alpha-scrub-hud');
  const scrollContainer = el('main-content');

  const setActiveLetter = (ltr) => {
    if (!rail || !ltr) return;
    rail.querySelectorAll('a[data-alpha-jump]').forEach((link) => {
      const isActive = link.dataset.alphaJump === ltr;
      link.classList.toggle('target-current', isActive);
      link.setAttribute('aria-current', isActive ? 'true' : 'false');
    });
  };

  const resolveNearestLetter = (ltr) => {
    if (!activeLetters.length) return '';
    if (buckets.has(ltr)) return ltr;
    const idx = ALPHA_INDEX_ORDER.indexOf(ltr);
    if (idx < 0) return activeLetters[0];
    let best = activeLetters[0];
    let bestDist = 999;
    for (const candidate of activeLetters) {
      const dist = Math.abs(ALPHA_INDEX_ORDER.indexOf(candidate) - idx);
      if (dist < bestDist) {
        bestDist = dist;
        best = candidate;
      }
    }
    return best;
  };

  const restoreReturnPosition = () => {
    if (returnArtist) {
      const listEl = document.getElementById('artists-list');
      const targetRow = listEl
        ? Array.from(listEl.querySelectorAll('[data-artist]')).find(
            (row) => row.dataset.artist === returnArtist
          )
        : null;
      if (targetRow) {
        const targetLetter =
          returnArtist === COMPILATIONS_KEY
            ? (activeLetters[0] || '')
            : resolveNearestLetter(_artistIndexBucket(returnArtist));
        const alignTarget = () => {
          if (state.view !== 'artists' || !targetRow.isConnected) return;
          targetRow.scrollIntoView({ block: 'start', behavior: 'instant' });
          setActiveLetter(targetLetter);
        };
        targetRow.classList.add('is-return-focus');
        alignTarget();
        requestAnimationFrame(() => {
          alignTarget();
          requestAnimationFrame(alignTarget);
        });
        return;
      }
    }
    if (scrollContainer) scrollContainer.scrollTop = 0;
    setActiveLetter(activeLetters[0] || '');
  };

  restoreReturnPosition();
  if (!rail || !activeLetters.length) return;

  let hudTimer = null;
  let lastJumped = '';
  const jumpToLetter = (rawLetter, instant = false) => {
    const ltr = resolveNearestLetter(rawLetter);
    if (hud) {
      hud.textContent = ltr;
      hud.classList.add('is-visible');
      clearTimeout(hudTimer);
      hudTimer = setTimeout(() => hud.classList.remove('is-visible'), 450);
    }
    if (instant && ltr === lastJumped) return;
    lastJumped = ltr;
    const sec = document.getElementById(secIdFor(ltr));
    if (sec) {
      sec.scrollIntoView({ block: 'start', behavior: instant ? 'instant' : 'smooth' });
      setActiveLetter(ltr);
    }
  };

  let dragging = false;
  let pointerHandledClick = false;
  rail.addEventListener('click', (ev) => {
    const link = ev.target.closest('a[data-alpha-jump]');
    if (!link) return;
    ev.preventDefault();
    if (pointerHandledClick) {
      pointerHandledClick = false;
      return;
    }
    lastJumped = '';
    jumpToLetter(link.dataset.alphaJump, false);
  });

  const scrubFromClientY = (clientY) => {
    const rect = rail.getBoundingClientRect();
    const clampedY = Math.max(rect.top + 2, Math.min(rect.bottom - 2, clientY));
    const hit = document.elementFromPoint(rect.left + rect.width / 2, clampedY);
    const ltr = hit?.closest?.('[data-alpha-letter]')?.dataset?.alphaLetter;
    if (ltr) jumpToLetter(ltr, true);
  };

  rail.addEventListener('pointerdown', (ev) => {
    if (ev.button && ev.button !== 0) return;
    dragging = true;
    pointerHandledClick = true;
    lastJumped = '';
    try { rail.setPointerCapture(ev.pointerId); } catch {}
    scrubFromClientY(ev.clientY);
  });
  rail.addEventListener('pointermove', (ev) => {
    if (!dragging) return;
    scrubFromClientY(ev.clientY);
  });
  const endDrag = (ev) => {
    if (!dragging) return;
    dragging = false;
    try { rail.releasePointerCapture(ev.pointerId); } catch {}
    clearTimeout(hudTimer);
    hudTimer = setTimeout(() => hud?.classList.remove('is-visible'), 450);
  };
  rail.addEventListener('pointerup', endDrag);
  rail.addEventListener('pointercancel', endDrag);

  // Scrollspy: native scroll-target-group + aria-current sync, with IntersectionObserver fallback
  const supportsScrollTargetGroup =
    typeof CSS !== 'undefined' && typeof CSS.supports === 'function' && CSS.supports('scroll-target-group: auto');

  if (supportsScrollTargetGroup && scrollContainer) {
    _artistsScrollEndHandler = () => {
      const currentLink = rail.querySelector('a:target-current');
      if (currentLink) {
        rail.querySelectorAll('a[data-alpha-jump]').forEach((link) => {
          const isCur = link === currentLink;
          link.classList.toggle('target-current', isCur);
          link.setAttribute('aria-current', isCur ? 'true' : 'false');
        });
      }
    };
    scrollContainer.addEventListener('scrollend', _artistsScrollEndHandler);
  } else if (typeof IntersectionObserver !== 'undefined') {
    const sections = root.querySelectorAll('.artist-alpha-section');
    _artistsScrollObserver = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((en) => en.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible.length) {
          const ltr = visible[0].target.dataset.alphaSec;
          if (ltr) setActiveLetter(ltr);
        }
      },
      { root: scrollContainer, rootMargin: '-12% 0px -75% 0px', threshold: 0 }
    );
    sections.forEach((sec) => _artistsScrollObserver.observe(sec));
  }
}

async function renderArtistDetailView(name) {
  const root = el('view-root');
  const sc = el('main-content');
  if (sc) sc.scrollTop = 0;
  const isComp = name === COMPILATIONS_KEY;
  if (isComp) {
    const albsRes = await api.getArtistAlbums(name).catch(() => ({ albums: [] }));
    const albums = albsRes.albums || [];
    root.innerHTML = `
      <div style="margin-bottom:0.85rem">
        <button type="button" class="btn" id="back-to-artists">${esc(t('art.back'))}</button>
      </div>
      <div class="artist-detail-head">
        <div class="artist-folder-hero" aria-hidden="true">${uiIcon('folder')}</div>
        <div>
          <h2 style="margin:0 0 0.3rem;font-size:1.85rem">${esc(t('art.compilations'))}</h2>
          <div style="color:var(--text-muted)">${esc(t('art.comp_albums', { count: albums.length }))}</div>
        </div>
      </div>
      <div class="album-grid">
        ${albums.map((a, idx) => `
          <button type="button" class="album-card" data-art-alb="${idx}">
            <div class="album-cover-box"><img loading="lazy" decoding="async" src="${esc(coverUrl(a))}" alt="${esc(a.album)}"></div>
            <div class="album-title">${esc(a.album)}</div>
            <div class="album-artist">${esc(a.artist)}</div>
            <div class="album-sub">${esc(a.year || '—')}${a.disc_count > 1 ? ` • ${esc(t('alb.discs_badge', { n: a.disc_count }))}` : ''} • ${esc(a.format?.badge || '')}</div>
          </button>
        `).join('')}
      </div>
    `;
    document.getElementById('back-to-artists')?.addEventListener('click', () => {
      state.artistsReturnTo = name;
      setView('artists');
    });
    root.querySelector('.album-grid')?.addEventListener('click', (ev) => {
      const b = ev.target.closest('[data-art-alb]');
      if (!b) return;
      const a = albums[Number(b.dataset.artAlb)];
      if (a) {
        state.selectedAlbum = a;
        state.albumBackContext = { from: 'artist-detail', artistName: name, artistAlbumCount: albums.length };
        setView('album-detail', a.album);
      }
    });
    return;
  }

  const albsRes = await api.getArtistAlbums(name).catch(() => ({ albums: [] }));
  const albums = albsRes.albums || [];
  root.innerHTML = `
    <div style="margin-bottom:0.85rem;display:flex;align-items:center;justify-content:space-between;gap:0.6rem;flex-wrap:wrap">
      <button type="button" class="btn" id="back-to-artists">${esc(t('art.back'))}</button>
      <button type="button" class="btn" id="artist-edit-meta">${esc(t('meta.edit_btn'))}</button>
    </div>
    <div class="artist-detail-head">
      <img class="artist-hero-avatar" src="${esc(artistImageUrl(name, true))}" alt="${esc(name)}">
      <div>
        <h2 style="margin:0 0 0.3rem;font-size:1.85rem">${esc(name)}</h2>
        <div id="artist-sub-slot" style="color:var(--text-muted)"></div>
      </div>
    </div>
    <div id="artist-meta-slot"></div>
    <div class="album-grid">
      ${albums.map((a, idx) => `
        <button type="button" class="album-card" data-art-alb="${idx}">
          <div class="album-cover-box"><img loading="lazy" decoding="async" src="${esc(coverUrl(a))}" alt="${esc(a.album)}"></div>
          <div class="album-title">${esc(a.album)}</div>
          <div class="album-sub">${esc(a.year || '—')}${a.disc_count > 1 ? ` • ${esc(t('alb.discs_badge', { n: a.disc_count }))}` : ''} • ${esc(a.format?.badge || '')}</div>
        </button>
      `).join('')}
    </div>
  `;
  document.getElementById('back-to-artists')?.addEventListener('click', () => {
    state.artistsReturnTo = name;
    setView('artists');
  });
  document.getElementById('artist-edit-meta')?.addEventListener('click', () => {
    openMetaEditDialog({ type: 'artist', artist: name });
  });
  root.querySelector('.album-grid')?.addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-art-alb]');
    if (!b) return;
    const a = albums[Number(b.dataset.artAlb)];
    if (a) {
      state.selectedAlbum = a;
      state.albumBackContext = { from: 'artist-detail', artistName: name, artistAlbumCount: albums.length };
      setView('album-detail', a.album);
    }
  });
  api.getArtistMeta(name).then((meta) => {
    if (!meta || state.view !== 'artist-detail' || state.selectedArtist !== name) return;
    const subSlot = document.getElementById('artist-sub-slot');
    if (subSlot) {
      subSlot.textContent = `${meta.country || ''}${meta.active_years ? ` • ${meta.active_years}` : ''}`;
    }
    if (meta.bio) {
      const metaSlot = document.getElementById('artist-meta-slot');
      if (metaSlot) {
        metaSlot.innerHTML = `<article class="info-card" style="margin-bottom:1.25rem"><h3><span>${esc(t('art.bio'))}</span><span class="chip">${esc(meta.bio_source)}</span></h3><p>${esc(meta.bio)}</p></article>`;
      }
    }
  }).catch(() => {});
}

async function renderFoldersView(path) {
  const root = el('view-root');
  const data = await api.getFolders(path).catch(() => ({ directories: [], files: [], playlists: [] }));
  const parent = path.includes('/') ? path.split('/').slice(0, -1).join('/') : '';

  root.innerHTML = `
    <div class="toolbar">
      ${path ? `<button type="button" class="btn" id="folder-up">${esc(t('fold.up'))}</button>` : ''}
      <span class="tech-badge" style="font-size:0.82rem">/${esc(path || '')}</span>
      <button type="button" class="btn" id="folder-open-cue" style="margin-left:auto">${esc(t('fold.cue_btn'))}</button>
    </div>
    <div class="list-stack">
      ${(data.directories || []).map((d) => `
        <button type="button" class="list-row" style="text-align:left" data-dir="${esc(d.path)}">
          <span style="color:var(--accent);display:inline-flex">${uiIcon('folder')}</span>
          <div class="row-main"><div class="row-title">${esc(d.name)}</div></div>
        </button>
      `).join('')}
      ${(data.files || []).map((f, fi) => `
        <div class="list-row">
          <span style="color:var(--text-subtle);display:inline-flex">${uiIcon('music')}</span>
          <button type="button" class="row-main" style="text-align:left" data-play-uri="${esc(f.file)}">
            <div class="row-title">${esc(f.title)}</div>
            <div class="row-sub">${esc(f.artist)} • ${esc(f.format?.badge || '')}</div>
          </button>
          <span class="row-dur">${formatTime(f.duration)}</span>
          <button type="button" class="icon-btn" data-folder-pl="${fi}" title="${esc(t('pb.add_playlist'))}">${uiIcon('playlist-add')}</button>
          <button type="button" class="icon-btn" data-add-uri="${esc(f.file)}" title="${esc(t('alb.add_queue'))}">+</button>
        </div>
      `).join('')}
    </div>
    ${!data.directories?.length && !data.files?.length ? `<div class="empty-state">${esc(t('fold.empty'))}</div>` : ''}
  `;

  document.getElementById('folder-up')?.addEventListener('click', () => {
    state.folderPath = parent;
    renderFoldersView(parent);
  });
  document.getElementById('folder-open-cue')?.addEventListener('click', () => openCueDialog(state.folderPath || ''));
  root.querySelectorAll('[data-dir]').forEach((b) => {
    b.addEventListener('click', () => {
      state.folderPath = b.dataset.dir;
      renderFoldersView(b.dataset.dir);
    });
  });
  root.querySelectorAll('[data-play-uri]').forEach((b) => {
    b.addEventListener('click', () => api.queuePlayTrack(b.dataset.playUri));
  });
  root.querySelectorAll('[data-folder-pl]').forEach((b) => {
    b.addEventListener('click', () => {
      const f = (data.files || [])[Number(b.dataset.folderPl)];
      if (f) openAddToPlaylistDialog(f);
    });
  });
  root.querySelectorAll('[data-add-uri]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.queueAdd(b.dataset.addUri);
      toast(t('toast.added_queue'));
    });
  });
}

async function renderFavoritesView() {
  const root = el('view-root');
  const [favRes, plRes] = await Promise.all([
    api.getFavorites().catch(() => ({ favorites: [] })),
    api.getPlaylists().catch(() => ({ playlists: [] })),
  ]);
  const favs = favRes.favorites || [];
  const playlists = plRes.playlists || [];

  root.innerHTML = `
    <section style="margin-bottom:1.5rem">
      <h3 style="margin:0 0 0.65rem">${esc(t('fav.title', { count: favs.length }))}</h3>
      ${favs.length ? `
        <div class="list-stack">
          ${favs.map((uri) => `
            <div class="list-row">
              <button type="button" class="row-main" style="text-align:left" data-fav-play="${esc(uri)}">
                <div class="row-title">${esc(uri.split('/').pop())}</div>
                <div class="row-sub">${esc(uri)}</div>
              </button>
              <button type="button" class="icon-btn" data-fav-del="${esc(uri)}" title="${esc(t('fav.remove'))}">✕</button>
            </div>
          `).join('')}
        </div>
      ` : `<div class="empty-state">${esc(t('fav.empty'))}</div>`}
    </section>

    <section>
      <h3 style="margin:0 0 0.65rem">${esc(t('fav.saved_lists'))}</h3>
      <div style="display:flex;gap:0.5rem;margin-bottom:0.85rem">
        <input type="text" class="input" id="pl-save-name" placeholder="${esc(t('fav.save_ph'))}" style="flex:1">
        <button type="button" class="btn btn-primary" id="pl-save-btn">${esc(t('fav.save_btn'))}</button>
      </div>
      <div class="list-stack">
        ${playlists.map((p) => `
          <div class="list-row">
            <div class="row-main"><div class="row-title">${esc(p.name)}</div></div>
            <button type="button" class="btn" data-pl-load="${esc(p.name)}">${esc(t('fav.play'))}</button>
          </div>
        `).join('')}
      </div>
    </section>
  `;

  root.querySelectorAll('[data-fav-play]').forEach((b) => {
    b.addEventListener('click', () => api.queuePlayTrack(b.dataset.favPlay));
  });
  root.querySelectorAll('[data-fav-del]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.toggleFavorite(b.dataset.favDel);
      renderFavoritesView();
    });
  });
  document.getElementById('pl-save-btn')?.addEventListener('click', async () => {
    const name = document.getElementById('pl-save-name')?.value?.trim();
    if (!name) return;
    await api.savePlaylist(name);
    toast(t('toast.pl_saved', { name }));
    renderFavoritesView();
  });
  root.querySelectorAll('[data-pl-load]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.loadPlaylist(b.dataset.plLoad, true);
      toast(t('toast.pl_loaded', { name: b.dataset.plLoad }));
    });
  });
}

// --- Full Playlists Views & Dialogs ---
async function renderPlaylistsView() {
  const root = el('view-root');
  const res = await api.listPlaylists().catch(() => ({ playlists: [] }));
  state.playlists = res.playlists || [];

  root.innerHTML = `
    <div class="toolbar">
      <button type="button" class="btn btn-primary" id="pl-new-btn">${esc(t('pl.new_btn'))}</button>
      <button type="button" class="btn" id="pl-from-queue-btn">${esc(t('pl.from_queue_btn'))}</button>
    </div>
    ${state.playlists.length ? `
      <div class="album-grid" style="grid-template-columns:repeat(auto-fill,minmax(270px,1fr))">
        ${state.playlists.map((p) => {
          const cov = p.preview_tracks?.[0] ? coverUrl(p.preview_tracks[0]) : '/api/cover?artist=PureStream&album=Playlist';
          return `
            <div class="pl-card">
              <button type="button" class="pl-card-head" style="text-align:left" data-pl-open="${esc(p.id)}">
                <img class="row-thumb" style="width:60px;height:60px;border-radius:10px" src="${esc(cov)}" alt="">
                <div class="row-main">
                  <div class="row-title" style="font-size:1rem">${esc(p.name)}</div>
                  <div class="row-sub">${esc(t('art.count', { count: p.track_count }))} • ${formatTime(p.total_duration)}</div>
                  ${p.auto_volume ? `<span class="lufs-badge" style="margin-top:0.28rem">${esc(t('pl.leveling_badge'))}</span>` : `<span class="chip" style="margin-top:0.28rem">${esc(t('pl.bitperfect'))}</span>`}
                </div>
              </button>
              ${p.description ? `<div style="font-size:0.82rem;color:var(--text-muted)">${esc(p.description)}</div>` : ''}
              <div class="pl-card-actions">
                <button type="button" class="btn btn-primary" style="height:32px;font-size:0.82rem" data-pl-play="${esc(p.id)}" ${p.track_count === 0 ? 'disabled' : ''}>${uiIcon('play')}<span>${esc(t('pl.play'))}</span></button>
                <button type="button" class="btn" style="height:32px;font-size:0.82rem" data-pl-edit="${esc(p.id)}">${esc(t('pl.edit'))}</button>
                <button type="button" class="btn btn-danger" style="height:32px;font-size:0.82rem" data-pl-del="${esc(p.id)}">${esc(t('pl.delete'))}</button>
              </div>
            </div>`;
        }).join('')}
      </div>
    ` : `<div class="empty-state">${esc(t('pl.empty'))}</div>`}
  `;

  document.getElementById('pl-new-btn')?.addEventListener('click', () => openPlaylistEditDialog(null, false));
  document.getElementById('pl-from-queue-btn')?.addEventListener('click', () => openPlaylistEditDialog(null, true));
  root.querySelectorAll('[data-pl-open]').forEach((b) => {
    b.addEventListener('click', () => {
      state.selectedPlaylistId = b.dataset.plOpen;
      setView('playlist-detail', t('nav.playlist'));
    });
  });
  root.querySelectorAll('[data-pl-play]').forEach((b) => {
    b.addEventListener('click', async () => {
      try {
        await api.playPlaylist(b.dataset.plPlay, 0);
        toast(t('toast.pl_started'));
      } catch (err) {
        toast(t('common.error', { msg: err.message }));
      }
    });
  });
  root.querySelectorAll('[data-pl-edit]').forEach((b) => {
    b.addEventListener('click', () => {
      const p = state.playlists.find((x) => x.id === b.dataset.plEdit);
      if (p) openPlaylistEditDialog(p, false);
    });
  });
  root.querySelectorAll('[data-pl-del]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.deletePlaylist(b.dataset.plDel);
      toast(t('toast.pl_deleted'));
      renderPlaylistsView();
    });
  });
}

async function renderPlaylistDetailView(playlistId) {
  const root = el('view-root');
  let pl;
  try {
    pl = await api.getPlaylist(playlistId);
  } catch {
    setView('playlists');
    return;
  }
  el('topbar-title').textContent = pl.name;
  const tracks = pl.tracks || [];
  const cov = tracks[0] ? coverUrl(tracks[0]) : '/api/cover?artist=PureStream&album=Playlist';

  root.innerHTML = `
    <div style="margin-bottom:0.85rem">
      <button type="button" class="btn" id="back-to-playlists">${esc(t('pl.back'))}</button>
    </div>
    <div class="detail-head">
      <img class="detail-cover" src="${esc(cov)}" alt="${esc(pl.name)}">
      <div>
        <div class="np-eyebrow">
          ${pl.auto_volume ? `<span class="tech-badge leveling">● ${esc(t('pl.leveling_badge'))}</span>` : `<span class="tech-badge bitperfect">● ${esc(t('pl.bitperfect'))}</span>`}
          <span class="tech-badge">${esc(t('art.count', { count: pl.track_count }))} • ${formatTime(pl.total_duration)}</span>
        </div>
        <h2 style="margin:0.4rem 0 0.25rem;font-size:1.85rem">${esc(pl.name)}</h2>
        ${pl.description ? `<div style="color:var(--text-muted);margin-bottom:0.75rem">${esc(pl.description)}</div>` : ''}
        <div style="display:flex;flex-wrap:wrap;gap:0.55rem">
          <button type="button" class="btn btn-primary" id="pld-play" ${tracks.length === 0 ? 'disabled' : ''}>${uiIcon('play')}<span>${esc(t('pl.play'))}</span></button>
          <button type="button" class="btn" id="pld-edit">${esc(t('pl.edit'))}</button>
          <button type="button" class="btn" id="pld-analyze" ${tracks.length === 0 ? 'disabled' : ''}>${esc(t('pl.analyze'))}</button>
          <button type="button" class="btn btn-danger" id="pld-delete">${esc(t('pl.delete'))}</button>
        </div>
      </div>
    </div>
    ${tracks.length ? `
      <div class="list-stack">
        ${tracks.map((tr, i) => {
          const g = tr.loudness?.gain_db;
          const badge = typeof g === 'number' ? `<span class="lufs-badge" title="${esc(t('pl.measured_tip', { lufs: tr.loudness.integrated_lufs }))}">${g >= 0 ? '+' : ''}${g.toFixed(1)} dB</span>` : '';
          return `
            <div class="list-row">
              <span class="row-dur" style="width:26px;text-align:center">${i + 1}</span>
              <button type="button" class="row-main" style="text-align:left" data-pld-play="${i}">
                <div class="row-title">${esc(tr.title)}</div>
                <div class="row-sub">${esc(tr.artist)}${tr.album ? ` — ${esc(tr.album)}` : ''}</div>
              </button>
              ${badge}
              <span class="row-dur">${formatTime(tr.duration)}</span>
              <div class="row-actions">
                ${i > 0 ? `<button type="button" class="icon-btn" style="width:26px;height:26px" data-pld-up="${tr.id}" data-pos="${i - 1}" title="${esc(t('pl.move_up'))}">↑</button>` : ''}
                ${i < tracks.length - 1 ? `<button type="button" class="icon-btn" style="width:26px;height:26px" data-pld-down="${tr.id}" data-pos="${i + 1}" title="${esc(t('pl.move_down'))}">↓</button>` : ''}
                <button type="button" class="icon-btn" style="width:26px;height:26px" data-pld-del="${tr.id}" title="${esc(t('fav.remove'))}">✕</button>
              </div>
            </div>`;
        }).join('')}
      </div>
    ` : `<div class="empty-state">${esc(t('pl.detail_empty'))}</div>`}
  `;

  document.getElementById('back-to-playlists')?.addEventListener('click', () => setView('playlists'));
  document.getElementById('pld-play')?.addEventListener('click', async () => {
    await api.playPlaylist(pl.id, 0);
    toast(t('toast.playing', { name: pl.name }));
  });
  document.getElementById('pld-edit')?.addEventListener('click', () => openPlaylistEditDialog(pl, false));
  document.getElementById('pld-analyze')?.addEventListener('click', async (ev) => {
    const btn = ev.currentTarget;
    btn.disabled = true;
    btn.textContent = t('pl.analyzing');
    try {
      const res = await api.analyzePlaylistLoudness(pl.id);
      const r = res.report || {};
      const tagged = r.tagged ? t('toast.pl_tagged_suffix', { n: r.tagged }) : '';
      toast(t('toast.pl_analyzed', { n: r.analyzed || 0, tagged }));
      renderPlaylistDetailView(pl.id);
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
      btn.disabled = false;
      btn.textContent = t('pl.analyze');
    }
  });
  document.getElementById('pld-delete')?.addEventListener('click', async () => {
    await api.deletePlaylist(pl.id);
    toast(t('toast.pl_deleted'));
    setView('playlists');
  });
  root.querySelectorAll('[data-pld-play]').forEach((b) => {
    b.addEventListener('click', () => api.playPlaylist(pl.id, Number(b.dataset.pldPlay)));
  });
  root.querySelectorAll('[data-pld-up], [data-pld-down]').forEach((b) => {
    b.addEventListener('click', async () => {
      const itemId = Number(b.dataset.pldUp || b.dataset.pldDown);
      await api.movePlaylistTrack(pl.id, itemId, Number(b.dataset.pos));
      renderPlaylistDetailView(pl.id);
    });
  });
  root.querySelectorAll('[data-pld-del]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.removeTrackFromPlaylist(pl.id, Number(b.dataset.pldDel));
      toast(t('toast.pl_track_removed'));
      renderPlaylistDetailView(pl.id);
    });
  });
}

async function openAddToPlaylistDialog(track) {
  if (!track || (!track.file && !track.uri)) {
    toast(t('toast.pl_no_track'));
    return;
  }
  state.pendingTrackForPlaylist = track;
  const dlg = el('add-to-playlist-dialog');
  el('add-pl-track-card').innerHTML = `
    <img class="row-thumb" src="${esc(coverUrl(track))}" alt="">
    <div class="row-main">
      <div class="row-title">${esc(track.title || track.file)}</div>
      <div class="row-sub">${esc(track.artist || '')}${track.album ? ` — ${esc(track.album)}` : ''}</div>
    </div>
  `;
  el('add-pl-list').innerHTML = `<div class="empty-state" style="padding:1rem">${esc(t('pl.loading'))}</div>`;
  if (!dlg.open) dlg.showModal();

  const res = await api.listPlaylists().catch(() => ({ playlists: [] }));
  state.playlists = res.playlists || [];
  const box = el('add-pl-list');
  if (!state.playlists.length) {
    box.innerHTML = `<div style="font-size:0.84rem;color:var(--text-muted);padding:0.5rem">${esc(t('pl.none_yet'))}</div>`;
    return;
  }
  box.innerHTML = state.playlists
    .map(
      (p) => `
      <button type="button" class="list-row" style="text-align:left;background:var(--bg-elevated);border-color:var(--border)" data-pick-pl="${esc(p.id)}">
        <div class="row-main">
          <div class="row-title">${esc(p.name)}</div>
          <div class="row-sub">${esc(t('art.count', { count: p.track_count }))}${p.auto_volume ? ' • EBU R128' : ''}</div>
        </div>
        <span style="color:var(--accent);font-weight:700">＋</span>
      </button>`
    )
    .join('');

  box.querySelectorAll('[data-pick-pl]').forEach((b) => {
    b.addEventListener('click', async () => {
      const pid = b.dataset.pickPl;
      try {
        const out = await api.addTrackToPlaylist(pid, { track: state.pendingTrackForPlaylist });
        toast(t('toast.pl_track_added', { name: out.playlist?.name || t('nav.playlist') }));
        dlg.close();
        if (state.view === 'playlist-detail' && state.selectedPlaylistId === pid) {
          renderPlaylistDetailView(pid);
        }
      } catch (err) {
        toast(t('common.error', { msg: err.message }));
      }
    });
  });
}

function openPlaylistEditDialog(playlist = null, defaultFromQueue = false) {
  state.editingPlaylist = playlist;
  const dlg = el('playlist-edit-dialog');
  el('pl-edit-title').textContent = playlist ? t('pl.edit_title') : t('pl.edit_new_title');
  el('pl-edit-name').value = playlist ? playlist.name : '';
  el('pl-edit-desc').value = playlist ? (playlist.description || '') : '';
  el('pl-edit-autovol').checked = playlist ? Boolean(playlist.auto_volume) : true;
  el('pl-edit-from-queue-wrap').style.display = playlist ? 'none' : 'flex';
  el('pl-edit-from-queue').checked = Boolean(!playlist && defaultFromQueue);
  if (!dlg.open) dlg.showModal();
}

// --- Web Radio View & Helpers ---
const RADIO_PRESETS = [
  { key: 'hu', labelKey: 'radio.preset_hu', preset: 'hu', country: 'HU', tag: '', codec: '' },
  { key: 'flac', labelKey: 'radio.preset_flac', preset: 'flac', country: '', tag: '', codec: 'FLAC' },
  { key: 'jazz', labelKey: 'radio.preset_jazz', preset: '', country: '', tag: 'jazz', codec: '' },
  { key: 'classical', labelKey: 'radio.preset_classical', preset: '', country: '', tag: 'classical', codec: '' },
  { key: 'rock', labelKey: 'radio.preset_rock', preset: '', country: '', tag: 'rock', codec: '' },
  { key: 'ambient', labelKey: 'radio.preset_ambient', preset: '', country: '', tag: 'ambient', codec: '' },
  { key: 'top', labelKey: 'radio.preset_top', preset: 'top', country: '', tag: '', codec: '' },
];

function radioFormatBadge(station) {
  const codec = String(station?.codec || '').toUpperCase();
  const br = Number(station?.bitrate || 0);
  if (!codec && !br) return '';
  if (br > 0) return `${codec || 'STREAM'} • ${br} kbps`;
  return codec === 'FLAC' ? 'FLAC • Lossless' : codec;
}

function isStationCurrentlyPlaying(station) {
  if (state.player?.playback_context !== 'radio' || !state.player?.radio_station) return false;
  const activeUrl = String(state.player.radio_station.url || '').toLowerCase();
  return Boolean(activeUrl && activeUrl === String(station?.url || '').toLowerCase());
}

function openCustomRadioDialog() {
  const dlg = el('radio-custom-dialog');
  if (dlg && !dlg.open) dlg.showModal();
}

// --- Alarms & Sleep Timer ---
function formatCountdown(totalSec) {
  const s = Math.max(0, Math.floor(Number(totalSec) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

function getLiveSleepRemainingSec() {
  const st = state.player?.sleep_timer;
  if (!st?.active) return 0;
  const elapsed = (performance.now() - state.sleepAnchorPerf) / 1000;
  return Math.max(0, Math.ceil(state.sleepAnchorRemSec - elapsed));
}

function updateSleepCountdownTexts() {
  const rem = getLiveSleepRemainingSec();
  const formatted = formatCountdown(rem);
  const bEl = document.getElementById('sleep-banner-countdown');
  const dEl = document.getElementById('sleep-dlg-countdown');
  if (bEl) bEl.textContent = formatted;
  if (dEl) dEl.textContent = formatted;
}

function syncSleepTicker(sleepTimer) {
  if (sleepTimer?.active) {
    state.sleepAnchorRemSec = Number(sleepTimer.remaining_sec) || 0;
    state.sleepAnchorPerf = performance.now();
    if (!state.sleepIntervalId) {
      state.sleepIntervalId = setInterval(() => {
        if (!state.player?.sleep_timer?.active) {
          clearInterval(state.sleepIntervalId);
          state.sleepIntervalId = null;
          return;
        }
        updateSleepCountdownTexts();
      }, 1000);
    }
    updateSleepCountdownTexts();
  } else {
    state.sleepAnchorRemSec = 0;
    if (state.sleepIntervalId) {
      clearInterval(state.sleepIntervalId);
      state.sleepIntervalId = null;
    }
  }
}

function repeatDaysLabel(days) {
  if (!Array.isArray(days) || !days.length) return t('tim.rep_once');
  const key = [...days].sort((a, b) => a - b).join(',');
  if (key === '0,1,2,3,4,5,6') return t('tim.rep_daily');
  if (key === '0,1,2,3,4') return t('tim.rep_weekdays');
  if (key === '5,6') return t('tim.rep_weekend');
  return days.map((d) => t(`tim.wds_${d}`)).filter(Boolean).join(', ');
}

function daysFromRepeatKey(val) {
  if (val === 'daily') return [0, 1, 2, 3, 4, 5, 6];
  if (val === 'weekdays') return [0, 1, 2, 3, 4];
  if (val === 'weekend') return [5, 6];
  return [];
}

function repeatKeyFromDays(days) {
  if (!Array.isArray(days) || !days.length) return 'once';
  const key = [...days].sort((a, b) => a - b).join(',');
  if (key === '0,1,2,3,4,5,6') return 'daily';
  if (key === '0,1,2,3,4') return 'weekdays';
  if (key === '5,6') return 'weekend';
  return 'once';
}

function syncAlarmFormModeUi() {
  const form = el('alarm-form');
  const banner = el('alarm-edit-banner');
  const cancelBtn = el('alarm-cancel-edit-btn');
  const submitLabel = el('alarm-submit-label');
  const editing = state.editingAlarmId
    ? (state.player?.alarms || []).find((x) => x.id === state.editingAlarmId)
    : null;
  if (state.editingAlarmId && !editing) {
    state.editingAlarmId = '';
    state.editingAlarmFallback = null;
  }
  const active = Boolean(editing);
  if (form) form.classList.toggle('is-editing', active);
  if (banner) {
    banner.hidden = !active;
    banner.textContent = active
      ? t('tim.editing_banner', { time: editing.time_hhmm, label: editing.source_label })
      : '';
  }
  if (cancelBtn) cancelBtn.hidden = !active;
  if (submitLabel) submitLabel.textContent = t(active ? 'tim.save_alarm' : 'tim.set_alarm');
}

function resetAlarmForm() {
  state.editingAlarmId = '';
  state.editingAlarmFallback = null;
  const input = el('alarm-source-input');
  const valEl = el('alarm-source-value');
  const clearBtn = el('alarm-source-clear');
  if (input) input.value = '';
  if (valEl) valEl.value = '';
  if (clearBtn) clearBtn.hidden = true;
  closeAlarmCombobox();
  syncAlarmFormModeUi();
  renderTimersDialogContent();
}

function startEditAlarm(alarmId) {
  const a = (state.player?.alarms || []).find((x) => x.id === alarmId);
  if (!a) return;
  state.editingAlarmId = a.id;
  state.editingAlarmFallback = {
    source_type: a.source_type,
    source_artist: a.source_artist || '',
    source_album: a.source_album || '',
    source_playlist_id: a.source_playlist_id || '',
    source_radio_url: a.source_radio_url || '',
    source_label: a.source_label || '',
  };

  const timeEl = el('alarm-time');
  const repeatEl = el('alarm-repeat');
  const typeEl = el('alarm-source-type');
  if (timeEl) timeEl.value = a.time_hhmm || '07:00';
  if (repeatEl) repeatEl.value = repeatKeyFromDays(a.days);
  if (typeEl) typeEl.value = a.source_type || 'album';

  populateAlarmSourceSelect(a.source_type);

  let match = null;
  if (a.source_type === 'album') {
    match = alarmComboState.items.find((it) => {
      const alb = state.timerSourceAlbums[Number(it.value)];
      return alb && alb.artist === a.source_artist && alb.album === a.source_album;
    }) || alarmComboState.items.find((it) => {
      const alb = state.timerSourceAlbums[Number(it.value)];
      return alb
        && String(alb.artist || '').toLowerCase() === String(a.source_artist || '').toLowerCase()
        && String(alb.album || '').toLowerCase() === String(a.source_album || '').toLowerCase();
    });
  } else if (a.source_type === 'playlist') {
    match = alarmComboState.items.find((it) => it.value === String(a.source_playlist_id));
  } else if (a.source_type === 'radio') {
    match = alarmComboState.items.find((it) => {
      const rad = state.timerSourceRadios[Number(it.value)];
      return rad && rad.url === a.source_radio_url;
    }) || alarmComboState.items.find((it) => {
      const rad = state.timerSourceRadios[Number(it.value)];
      return rad && rad.name === a.source_label;
    });
  }

  if (match) {
    selectAlarmSourceItem(match);
  } else {
    const input = el('alarm-source-input');
    const valEl = el('alarm-source-value');
    const clearBtn = el('alarm-source-clear');
    if (input) {
      input.disabled = false;
      input.value = a.source_label || '';
    }
    if (valEl) valEl.value = '__keep__';
    if (clearBtn) clearBtn.hidden = !(a.source_label);
    closeAlarmCombobox();
  }

  syncAlarmFormModeUi();
  renderTimersDialogContent();
  el('alarm-form')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  timeEl?.focus();
}

function renderTimersIndicators() {
  const nextAlarm = state.player?.next_alarm || null;
  const activeAlarmsCount = Number(state.player?.active_alarms_count || 0);
  const sleepActive = Boolean(state.player?.sleep_timer?.active);
  const hasAny = Boolean(nextAlarm || sleepActive);

  const topBtn = el('topbar-timers-btn');
  if (topBtn) {
    topBtn.classList.toggle('active', hasAny);
    const tips = [];
    if (nextAlarm) tips.push(`${t('tim.alarm_banner')} ${formatLocalizedTrigger(nextAlarm)}`);
    if (sleepActive) tips.push(`Sleep (${formatCountdown(getLiveSleepRemainingSec())})`);
    topBtn.title = tips.length ? tips.join(' • ') : t('nav.timers');
  }

  const sideBadge = el('sidebar-timers-badge');
  if (sideBadge) {
    sideBadge.hidden = !hasAny;
    sideBadge.textContent = activeAlarmsCount > 0 ? String(activeAlarmsCount) : '';
  }

  const banner = el('timers-banner');
  if (!banner) return;
  if (!hasAny) {
    banner.hidden = true;
    banner.innerHTML = '';
    return;
  }

  const parts = [];
  if (nextAlarm) {
    const more = activeAlarmsCount > 1 ? ` <span class="chip">${esc(t('tim.more', { n: activeAlarmsCount - 1 }))}</span>` : '';
    parts.push(`
      <div class="timer-pill alarm">
        <span class="timer-pill-text">
          <strong>${uiIcon('alarm')} ${esc(t('tim.alarm_banner'))}</strong> ${esc(formatLocalizedTrigger(nextAlarm))} — ${esc(nextAlarm.source_label)}${more}
        </span>
        <div class="timer-pill-actions">
          <button type="button" class="btn" data-tb-open>${esc(t('tim.setup'))}</button>
          <button type="button" class="btn btn-danger" data-tb-del-alarm="${esc(nextAlarm.id)}">✕ ${esc(t('common.delete'))}</button>
        </div>
      </div>
    `);
  }
  if (sleepActive) {
    parts.push(`
      <div class="timer-pill sleep">
        <span class="timer-pill-text">
          <strong>${uiIcon('moon')} ${esc(t('tim.sleep_banner'))}</strong> <span id="sleep-banner-countdown" class="mono">${formatCountdown(getLiveSleepRemainingSec())}</span> ${esc(t('tim.sleep_stops_in'))}
        </span>
        <div class="timer-pill-actions">
          <button type="button" class="btn" data-tb-sleep-extend>${esc(t('tim.extend_short'))}</button>
          <button type="button" class="btn btn-danger" data-tb-sleep-cancel>✕ ${esc(t('common.delete'))}</button>
        </div>
      </div>
    `);
  }
  banner.innerHTML = parts.join('');
  banner.hidden = false;

  banner.querySelector('[data-tb-open]')?.addEventListener('click', () => openTimersDialog());
  banner.querySelector('[data-tb-del-alarm]')?.addEventListener('click', async (ev) => {
    const id = ev.currentTarget.dataset.tbDelAlarm;
    try {
      await api.deleteAlarm(id);
      toast(t('toast.alarm_deleted'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  banner.querySelector('[data-tb-sleep-extend]')?.addEventListener('click', async () => {
    try {
      await api.setSleep({ extend_minutes: 15 });
      toast(t('toast.sleep_extended'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  banner.querySelector('[data-tb-sleep-cancel]')?.addEventListener('click', async () => {
    try {
      await api.cancelSleep();
      toast(t('toast.sleep_cancelled'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
}

const ALARM_COMBO_MAX_SHOWN = 40;
const alarmComboState = {
  type: 'album',
  items: [],
  matches: [],
  activeIdx: -1,
  open: false,
};

function normalizeAlarmSearch(str) {
  return String(str || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function filterAlarmSourceItems(query) {
  const q = normalizeAlarmSearch(query);
  if (!q) return alarmComboState.items.slice();
  const tokens = q.split(/\s+/).filter(Boolean);
  if (!tokens.length) return alarmComboState.items.slice();

  const wordRegexes = tokens.map((tok) => new RegExp(`(?:^|[\\s\\-_/(&.,:])${escapeRegExp(tok)}`));
  const tier0 = [];
  const tier1 = [];
  const tier2 = [];

  for (const item of alarmComboState.items) {
    let allMatch = true;
    for (const tok of tokens) {
      if (!item.searchAll.includes(tok)) {
        allMatch = false;
        break;
      }
    }
    if (!allMatch) continue;
    if (item.searchTitle.startsWith(q) || item.searchArtist.startsWith(q)) {
      tier0.push(item);
    } else if (wordRegexes.every((re) => re.test(item.searchTitle) || re.test(item.searchArtist))) {
      tier1.push(item);
    } else {
      tier2.push(item);
    }
  }
  return tier0.concat(tier1, tier2);
}

function closeAlarmCombobox() {
  const listbox = el('alarm-source-listbox');
  const input = el('alarm-source-input');
  alarmComboState.open = false;
  alarmComboState.activeIdx = -1;
  if (listbox) listbox.hidden = true;
  if (input) input.setAttribute('aria-expanded', 'false');
}

function updateAlarmComboboxActiveOption(scroll = false) {
  const listbox = el('alarm-source-listbox');
  if (!listbox) return;
  const opts = listbox.querySelectorAll('.alarm-opt');
  opts.forEach((node, idx) => {
    const active = idx === alarmComboState.activeIdx;
    node.classList.toggle('is-active', active);
    if (active && scroll) {
      node.scrollIntoView({ block: 'nearest' });
    }
  });
}

function selectAlarmSourceItem(item) {
  const input = el('alarm-source-input');
  const valEl = el('alarm-source-value');
  const clearBtn = el('alarm-source-clear');
  if (!item) return;
  if (valEl) valEl.value = item.value;
  if (input) input.value = item.label;
  if (clearBtn) clearBtn.hidden = false;
  closeAlarmCombobox();
}

function renderAlarmComboboxList(open = true, useFullList = false) {
  const listbox = el('alarm-source-listbox');
  const input = el('alarm-source-input');
  const valEl = el('alarm-source-value');
  if (!listbox || !input) return;

  if (!open || input.disabled) {
    closeAlarmCombobox();
    return;
  }

  const rawQuery = useFullList ? '' : input.value;
  const matches = filterAlarmSourceItems(rawQuery);
  alarmComboState.matches = matches;
  const shown = matches.slice(0, ALARM_COMBO_MAX_SHOWN);
  const selectedVal = valEl?.value || '';

  if (shown.length === 0) {
    alarmComboState.activeIdx = -1;
    listbox.innerHTML = `<div class="alarm-opt-empty">${esc(t('tim.no_matches'))}</div>`;
  } else {
    const selectedShownIdx = selectedVal ? shown.findIndex((x) => x.value === selectedVal) : -1;
    alarmComboState.activeIdx = selectedShownIdx >= 0 ? selectedShownIdx : 0;
    let html = shown
      .map((item, idx) => {
        const isSel = selectedVal && item.value === selectedVal;
        const isAct = idx === alarmComboState.activeIdx;
        const thumbHtml = item.thumb
          ? `<img class="alarm-opt-thumb" src="${esc(item.thumb)}" loading="lazy" alt="">`
          : '';
        return `<button type="button" role="option" class="alarm-opt${isAct ? ' is-active' : ''}" aria-selected="${isSel ? 'true' : 'false'}" data-opt-idx="${idx}">${thumbHtml}<span class="alarm-opt-text"><span class="alarm-opt-title">${esc(item.title)}</span>${item.sub ? `<span class="alarm-opt-sub">${esc(item.sub)}</span>` : ''}</span></button>`;
      })
      .join('');
    if (matches.length > ALARM_COMBO_MAX_SHOWN) {
      html += `<div class="alarm-opt-footer">${esc(t('tim.more_results', { shown: ALARM_COMBO_MAX_SHOWN, total: matches.length }))}</div>`;
    }
    listbox.innerHTML = html;
  }

  alarmComboState.open = true;
  listbox.hidden = false;
  input.setAttribute('aria-expanded', 'true');
  listbox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

function populateAlarmSourceSelect(type, { preserve = false } = {}) {
  const input = el('alarm-source-input');
  const valEl = el('alarm-source-value');
  const clearBtn = el('alarm-source-clear');
  if (!input || !valEl) return;

  let items = [];
  let phKey = 'tim.search_album_ph';
  let emptyKey = 'tim.no_album';

  if (type === 'album') {
    items = state.timerSourceAlbums.map((a, i) => ({
      value: String(i),
      label: `${a.artist} — ${a.album}`,
      title: a.album,
      sub: a.year ? `${a.artist} • ${a.year}` : a.artist,
      thumb: coverUrl(a.artist, a.album, a.sample_file),
      searchArtist: normalizeAlarmSearch(a.artist),
      searchTitle: normalizeAlarmSearch(a.album),
      searchAll: normalizeAlarmSearch(`${a.artist} ${a.album} ${a.year || ''}`),
    }));
  } else if (type === 'playlist') {
    phKey = 'tim.search_playlist_ph';
    emptyKey = 'tim.no_playlist';
    items = state.timerSourcePlaylists.map((p) => ({
      value: String(p.id),
      label: p.name,
      title: p.name,
      sub: t('art.count', { count: p.track_count }),
      thumb: '',
      searchArtist: '',
      searchTitle: normalizeAlarmSearch(p.name),
      searchAll: normalizeAlarmSearch(p.name),
    }));
  } else if (type === 'radio') {
    phKey = 'tim.search_radio_ph';
    emptyKey = 'tim.no_radio';
    items = state.timerSourceRadios.map((r, i) => ({
      value: String(i),
      label: r.name,
      title: r.name,
      sub: r.country || r.tags || '',
      thumb: r.favicon ? radioLogoUrl(r.favicon) : '',
      searchArtist: '',
      searchTitle: normalizeAlarmSearch(r.name),
      searchAll: normalizeAlarmSearch(`${r.name} ${r.tags || ''} ${r.country || ''}`),
    }));
  }

  alarmComboState.type = type;
  alarmComboState.items = items;
  alarmComboState.matches = items;

  if (!items.length) {
    input.disabled = true;
    input.placeholder = t(emptyKey);
    input.value = '';
    valEl.value = '';
    if (clearBtn) clearBtn.hidden = true;
    closeAlarmCombobox();
    return;
  }

  input.disabled = false;
  input.placeholder = t(phKey);

  if (preserve && valEl.value !== '') {
    const existing = items.find((x) => x.value === valEl.value);
    if (existing) {
      input.value = existing.label;
      if (clearBtn) clearBtn.hidden = false;
      return;
    }
  }

  input.value = '';
  valEl.value = '';
  if (clearBtn) clearBtn.hidden = true;
  closeAlarmCombobox();
}

function renderTimersDialogContent() {
  const sleepBox = el('sleep-active-box');
  const sleepActive = Boolean(state.player?.sleep_timer?.active);
  if (sleepBox) {
    sleepBox.hidden = !sleepActive;
    if (sleepActive) updateSleepCountdownTexts();
  }

  const list = el('alarms-list');
  if (!list) return;
  const alarms = state.player?.alarms || [];
  syncAlarmFormModeUi();
  if (!alarms.length) {
    list.innerHTML = `<div style="font-size:0.84rem;color:var(--text-muted)">${esc(t('tim.none'))}</div>`;
    return;
  }

  const typeLabel = { album: t('tim.src_album'), playlist: t('tim.src_playlist'), radio: t('nav.radio') };
  list.innerHTML = alarms
    .map(
      (a) => `
      <div class="list-row alarm-row ${a.enabled ? 'active' : ''} ${a.id === state.editingAlarmId ? 'is-editing' : ''}" style="background:var(--bg-elevated);border-color:var(--border)">
        <div class="alarm-time-badge">${esc(a.time_hhmm)}</div>
        <div class="row-main">
          <div class="row-title">${esc(a.source_label)}</div>
          <div class="row-sub">
            ${esc(typeLabel[a.source_type] || a.source_type)} • ${esc(repeatDaysLabel(a.days))}${a.enabled && a.next_trigger_at_ms ? ` • ${esc(t('tim.next', { when: formatLocalizedTrigger(a) }))}` : ` • ${esc(t('tim.disabled'))}`}
          </div>
        </div>
        <div class="row-actions" style="gap:0.3rem;flex-wrap:wrap">
          <button type="button" class="btn" style="height:30px;padding:0 0.6rem;font-size:0.78rem" data-al-edit="${esc(a.id)}">${uiIcon('edit')} ${esc(t('tim.edit'))}</button>
          <button type="button" class="btn" style="height:30px;padding:0 0.6rem;font-size:0.78rem" data-al-toggle="${esc(a.id)}" data-enabled="${a.enabled ? '0' : '1'}">${esc(a.enabled ? t('tim.turn_off') : t('tim.turn_on'))}</button>
          <button type="button" class="btn" style="height:30px;padding:0 0.6rem;font-size:0.78rem" data-al-test="${esc(a.id)}" title="${esc(t('tim.test_play'))}">${uiIcon('play')}</button>
          <button type="button" class="btn btn-danger" style="height:30px;padding:0 0.6rem;font-size:0.78rem" data-al-del="${esc(a.id)}">✕ ${esc(t('common.delete'))}</button>
        </div>
      </div>`
    )
    .join('');

  list.querySelectorAll('[data-al-edit]').forEach((b) => {
    b.addEventListener('click', () => startEditAlarm(b.dataset.alEdit));
  });
  list.querySelectorAll('[data-al-toggle]').forEach((b) => {
    b.addEventListener('click', async () => {
      try {
        await api.updateAlarm(b.dataset.alToggle, { enabled: b.dataset.enabled === '1' });
        toast(b.dataset.enabled === '1' ? t('toast.alarm_on') : t('toast.alarm_off'));
      } catch (err) {
        toast(t('common.error', { msg: err.message }));
      }
    });
  });
  list.querySelectorAll('[data-al-test]').forEach((b) => {
    b.addEventListener('click', async () => {
      try {
        await api.testAlarm(b.dataset.alTest);
        toast(t('toast.alarm_test'));
      } catch (err) {
        toast(t('common.error', { msg: err.message }));
      }
    });
  });
  list.querySelectorAll('[data-al-del]').forEach((b) => {
    b.addEventListener('click', async () => {
      try {
        const delId = b.dataset.alDel;
        await api.deleteAlarm(delId);
        if (state.editingAlarmId === delId) resetAlarmForm();
        toast(t('toast.alarm_deleted'));
      } catch (err) {
        toast(t('common.error', { msg: err.message }));
      }
    });
  });
}

async function openTimersDialog() {
  const dlg = el('timers-dialog');
  if (dlg && !dlg.open) dlg.showModal();
  renderTimersDialogContent();

  const [albs, pls, rads] = await Promise.all([
    api.getAlbums({ sort: 'artist' }).catch(() => ({ albums: [] })),
    api.listPlaylists().catch(() => ({ playlists: [] })),
    api.getFavoriteRadios().catch(() => ({ favorites: [] })),
  ]);
  state.timerSourceAlbums = albs.albums || [];
  state.timerSourcePlaylists = pls.playlists || [];
  state.timerSourceRadios = rads.favorites || [];
  if (state.editingAlarmId) {
    startEditAlarm(state.editingAlarmId);
  } else {
    populateAlarmSourceSelect(el('alarm-source-type')?.value || 'album');
  }
}

async function loadRadioFavorites() {
  const res = await api.getFavoriteRadios().catch(() => ({ favorites: [] }));
  state.radioFavorites = res.favorites || [];
  syncRadioResultFavFlags();
}

function syncRadioResultFavFlags() {
  const byUrl = new Map();
  const byUuid = new Map();
  for (const f of state.radioFavorites) {
    if (f.url) byUrl.set(String(f.url).toLowerCase(), f.id);
    if (f.stationuuid) byUuid.set(String(f.stationuuid), f.id);
  }
  for (const s of state.radioResults) {
    const fid = byUrl.get(String(s.url || '').toLowerCase()) || byUuid.get(String(s.stationuuid || '')) || '';
    s.is_favorite = Boolean(fid);
    s.favorite_id = fid;
  }
}

async function runRadioSearch(updateDom = true) {
  state.radioLoading = true;
  state.radioError = '';
  if (updateDom) renderRadioResultsSection();
  const rq = state.radioQuery;
  try {
    const res = await api.searchRadio({
      q: rq.q,
      country: rq.country,
      tag: rq.tag,
      codec: rq.codec,
      preset: rq.preset,
      limit: 30,
    });
    state.radioResults = res.stations || [];
    state.radioError = res.error || '';
    syncRadioResultFavFlags();
  } catch (err) {
    state.radioResults = [];
    state.radioError = err.message || 'Hiba a rádiókeresés során.';
  } finally {
    state.radioLoading = false;
    if (updateDom && state.view === 'radio') renderRadioResultsSection();
  }
}

async function playOrToggleRadio(station) {
  if (isStationCurrentlyPlaying(station)) {
    await api.playerAction('toggle').catch((e) => toast(e.message));
    return;
  }
  try {
    await api.playRadio(station);
    toast(t('toast.radio_started', { name: station.name }));
  } catch (err) {
    toast(t('common.error', { msg: err.message }));
  }
}

async function toggleRadioFavorite(station) {
  try {
    const existing = state.radioFavorites.find(
      (f) =>
        String(f.url || '').toLowerCase() === String(station.url || '').toLowerCase() ||
        (station.stationuuid && f.stationuuid === station.stationuuid)
    );
    if (existing) {
      const res = await api.deleteFavoriteRadio(existing.id);
      state.radioFavorites = res.favorites || [];
      toast(t('toast.radio_removed', { name: station.name }));
    } else {
      const res = await api.saveFavoriteRadio(station);
      state.radioFavorites = res.favorites || [];
      toast(t('toast.radio_saved', { name: station.name }));
    }
    syncRadioResultFavFlags();
    if (state.view === 'radio') {
      renderRadioFavoritesSection();
      renderRadioResultsSection();
    }
  } catch (err) {
    toast(t('common.error', { msg: err.message }));
  }
}

function attachRadioLogoFallbacks(container) {
  container.querySelectorAll('img.radio-logo').forEach((img) => {
    img.onerror = () => {
      if (img.src !== RADIO_FALLBACK_IMG) img.src = RADIO_FALLBACK_IMG;
    };
  });
}

function refreshRadioActiveIndicators() {
  if (state.view !== 'radio') return;
  const favBox = document.getElementById('radio-favs-box');
  const resBox = document.getElementById('radio-results-box');
  if (favBox) renderRadioFavoritesSection();
  if (resBox) renderRadioResultsSection();
}

function renderRadioFavoritesSection() {
  const box = document.getElementById('radio-favs-box');
  const countEl = document.getElementById('radio-fav-count');
  if (countEl) countEl.textContent = String(state.radioFavorites.length);
  if (!box) return;

  if (!state.radioFavorites.length) {
    box.innerHTML = `<div class="empty-state" style="padding:1.25rem">${esc(t('radio.fav_empty'))}</div>`;
    return;
  }

  box.innerHTML = `
    <div class="radio-grid">
      ${state.radioFavorites
        .map((s, idx) => {
          const active = isStationCurrentlyPlaying(s);
          const playing = active && state.player?.state === 'play';
          const badge = radioFormatBadge(s);
          const isFlac = String(s.codec || '').toUpperCase() === 'FLAC';
          return `
            <div class="radio-card ${active ? 'active' : ''}">
              <div class="radio-card-head">
                <img class="radio-logo" loading="lazy" src="${esc(radioLogoUrl(s))}" alt="${esc(s.name)}">
                <div class="row-main">
                  <div class="row-title" style="font-size:0.96rem">${esc(s.name)}</div>
                  <div class="row-sub">${esc([s.country, s.tags].filter(Boolean).join(' • ') || s.url)}</div>
                </div>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:0.35rem;align-items:center">
                ${active ? `<span class="tech-badge radio-live">● ${esc(playing ? t('pb.live') : t('pb.pause'))}</span>` : ''}
                ${badge ? `<span class="tech-badge ${isFlac ? 'hires' : ''}">${esc(badge)}</span>` : ''}
              </div>
              <div class="pl-card-actions">
                <button type="button" class="btn btn-primary" style="height:32px;font-size:0.82rem" data-rfav-play="${idx}">
                  ${playing ? `${uiIcon('pause')}<span>${esc(t('radio.pause'))}</span>` : `${uiIcon('play')}<span>${esc(t('radio.play'))}</span>`}
                </button>
                <button type="button" class="btn btn-danger" style="height:32px;font-size:0.82rem" data-rfav-del="${esc(s.id)}">✕ ${esc(t('common.delete'))}</button>
              </div>
            </div>`;
        })
        .join('')}
    </div>
  `;

  attachRadioLogoFallbacks(box);
  box.querySelectorAll('[data-rfav-play]').forEach((b) => {
    b.addEventListener('click', () => {
      const s = state.radioFavorites[Number(b.dataset.rfavPlay)];
      if (s) playOrToggleRadio(s);
    });
  });
  box.querySelectorAll('[data-rfav-del]').forEach((b) => {
    b.addEventListener('click', async () => {
      const id = b.dataset.rfavDel;
      try {
        const res = await api.deleteFavoriteRadio(id);
        state.radioFavorites = res.favorites || [];
        syncRadioResultFavFlags();
        toast(t('toast.radio_deleted'));
        renderRadioFavoritesSection();
        renderRadioResultsSection();
      } catch (err) {
        toast(t('common.error', { msg: err.message }));
      }
    });
  });
}

function renderRadioResultsSection() {
  const box = document.getElementById('radio-results-box');
  if (!box) return;

  if (state.radioLoading) {
    box.innerHTML = `<div class="empty-state">${esc(t('radio.searching'))}</div>`;
    return;
  }
  if (state.radioError) {
    box.innerHTML = `<div class="empty-state">${esc(state.radioError)}</div>`;
    return;
  }
  if (!state.radioResults.length) {
    box.innerHTML = `<div class="empty-state">${esc(t('radio.no_results'))}</div>`;
    return;
  }

  box.innerHTML = `
    <div class="list-stack">
      ${state.radioResults
        .map((s, idx) => {
          const active = isStationCurrentlyPlaying(s);
          const playing = active && state.player?.state === 'play';
          const badge = radioFormatBadge(s);
          const isFlac = String(s.codec || '').toUpperCase() === 'FLAC';
          return `
            <div class="list-row ${active ? 'active' : ''}" style="background:var(--bg-elevated);border-color:var(--border)">
              <img class="radio-logo" loading="lazy" src="${esc(radioLogoUrl(s))}" alt="${esc(s.name)}">
              <div class="row-main">
                <div class="row-title">${esc(s.name)}</div>
                <div class="row-sub">${esc([s.country, s.tags].filter(Boolean).join(' • ') || s.url)}</div>
              </div>
              <div style="display:flex;align-items:center;gap:0.45rem;flex-wrap:wrap;justify-content:flex-end">
                ${badge ? `<span class="tech-badge ${isFlac ? 'hires' : ''}">${esc(badge)}</span>` : ''}
                <button type="button" class="btn btn-primary" style="height:32px;font-size:0.8rem" data-rres-play="${idx}">
                  ${playing ? `${uiIcon('pause')}<span>${esc(t('radio.pause'))}</span>` : `${uiIcon('play')}<span>${esc(t('radio.listen'))}</span>`}
                </button>
                <button type="button" class="btn ${s.is_favorite ? 'active' : ''}" style="height:32px;font-size:0.8rem" data-rres-fav="${idx}">
                  ${uiIcon(s.is_favorite ? 'heart-filled' : 'heart')}<span>${esc(s.is_favorite ? t('radio.saved') : t('radio.save'))}</span>
                </button>
              </div>
            </div>`;
        })
        .join('')}
    </div>
  `;

  attachRadioLogoFallbacks(box);
  box.querySelectorAll('[data-rres-play]').forEach((b) => {
    b.addEventListener('click', () => {
      const s = state.radioResults[Number(b.dataset.rresPlay)];
      if (s) playOrToggleRadio(s);
    });
  });
  box.querySelectorAll('[data-rres-fav]').forEach((b) => {
    b.addEventListener('click', () => {
      const s = state.radioResults[Number(b.dataset.rresFav)];
      if (s) toggleRadioFavorite(s);
    });
  });
}

async function renderRadioView() {
  const root = el('view-root');
  if (!state.radioInitialized) {
    state.radioInitialized = true;
    root.innerHTML = `<div class="empty-state">${esc(t('radio.loading'))}</div>`;
    await Promise.all([loadRadioFavorites(), runRadioSearch(false)]);
  }

  const rq = state.radioQuery;
  root.innerHTML = `
    <section style="margin-bottom:1.6rem">
      <div class="radio-section-head">
        <h2 style="margin:0;font-size:1.15rem">${esc(t('radio.favorites'))} (<span id="radio-fav-count">${state.radioFavorites.length}</span>)</h2>
        <button type="button" class="btn btn-primary" id="radio-add-custom-btn">${esc(t('radio.add_custom'))}</button>
      </div>
      <div id="radio-favs-box"></div>
    </section>

    <section>
      <div class="radio-section-head">
        <h2 style="margin:0;font-size:1.15rem">${esc(t('radio.search_title'))}</h2>
      </div>
      <form id="radio-search-form" class="toolbar">
        <input type="search" class="input search-input" id="radio-search-input" placeholder="${esc(t('radio.search_ph'))}" value="${esc(rq.q)}">
        <select class="select" id="radio-country-select" aria-label="${esc(t('radio.country_all'))}">
          <option value="" ${rq.country === '' ? 'selected' : ''}>${esc(t('radio.country_all'))}</option>
          <option value="HU" ${rq.country === 'HU' ? 'selected' : ''}>${esc(t('radio.country_hu'))}</option>
          <option value="GB" ${rq.country === 'GB' ? 'selected' : ''}>${esc(t('radio.country_gb'))}</option>
          <option value="US" ${rq.country === 'US' ? 'selected' : ''}>${esc(t('radio.country_us'))}</option>
          <option value="DE" ${rq.country === 'DE' ? 'selected' : ''}>${esc(t('radio.country_de'))}</option>
          <option value="AT" ${rq.country === 'AT' ? 'selected' : ''}>${esc(t('radio.country_at'))}</option>
          <option value="CH" ${rq.country === 'CH' ? 'selected' : ''}>${esc(t('radio.country_ch'))}</option>
          <option value="FR" ${rq.country === 'FR' ? 'selected' : ''}>${esc(t('radio.country_fr'))}</option>
          <option value="NL" ${rq.country === 'NL' ? 'selected' : ''}>${esc(t('radio.country_nl'))}</option>
        </select>
        <button type="submit" class="btn btn-primary">${esc(t('radio.search_btn'))}</button>
      </form>
      <div class="radio-presets" id="radio-presets-bar">
        ${RADIO_PRESETS.map((p) => {
          const isAct =
            (p.preset && rq.preset === p.preset && !rq.q && !rq.tag) ||
            (p.tag && rq.tag === p.tag && !rq.q);
          return `<button type="button" class="chip-btn ${isAct ? 'active' : ''}" data-radio-preset="${p.key}">${esc(t(p.labelKey))}</button>`;
        }).join('')}
      </div>
      <div id="radio-results-box"></div>
    </section>
  `;

  renderRadioFavoritesSection();
  renderRadioResultsSection();

  document.getElementById('radio-add-custom-btn')?.addEventListener('click', openCustomRadioDialog);

  document.getElementById('radio-search-form')?.addEventListener('submit', (ev) => {
    ev.preventDefault();
    state.radioQuery.q = document.getElementById('radio-search-input')?.value.trim() || '';
    state.radioQuery.country = document.getElementById('radio-country-select')?.value || '';
    state.radioQuery.tag = '';
    state.radioQuery.codec = '';
    state.radioQuery.preset = state.radioQuery.q || state.radioQuery.country ? '' : 'top';
    document.querySelectorAll('#radio-presets-bar [data-radio-preset]').forEach((b) => b.classList.remove('active'));
    runRadioSearch(true);
  });

  document.getElementById('radio-country-select')?.addEventListener('change', (ev) => {
    state.radioQuery.country = ev.target.value;
    state.radioQuery.preset = ev.target.value === 'HU' && !state.radioQuery.q && !state.radioQuery.tag ? 'hu' : '';
    runRadioSearch(true);
  });

  root.querySelectorAll('[data-radio-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = RADIO_PRESETS.find((x) => x.key === btn.dataset.radioPreset);
      if (!p) return;
      state.radioQuery = { q: '', country: p.country, tag: p.tag, codec: p.codec, preset: p.preset };
      const inp = document.getElementById('radio-search-input');
      const sel = document.getElementById('radio-country-select');
      if (inp) inp.value = '';
      if (sel) sel.value = p.country;
      root.querySelectorAll('[data-radio-preset]').forEach((b) => b.classList.toggle('active', b === btn));
      runRadioSearch(true);
    });
  });
}

function renderSearchView() {
  const root = el('view-root');
  root.innerHTML = `
    <div class="toolbar">
      <input type="search" class="input search-input" id="global-search" placeholder="${esc(t('search.ph'))}" autofocus>
    </div>
    <div id="search-results"><div class="empty-state">${esc(t('search.min_chars'))}</div></div>
  `;
  let timer;
  document.getElementById('global-search')?.addEventListener('input', (ev) => {
    const q = ev.target.value.trim();
    clearTimeout(timer);
    if (q.length < 2) {
      document.getElementById('search-results').innerHTML = `<div class="empty-state">${esc(t('search.min_chars'))}</div>`;
      return;
    }
    timer = setTimeout(async () => {
      const res = await api.search(q).catch(() => ({ albums: [], artists: [], tracks: [] }));
      const box = document.getElementById('search-results');
      if (!box) return;
      box.innerHTML = `
        ${res.artists?.length ? `
          <h3 style="margin:0 0 0.6rem">${esc(t('search.artists'))}</h3>
          <div class="list-stack" style="margin-bottom:1.25rem">
            ${res.artists.map((a) => `
              <button type="button" class="list-row" style="text-align:left" data-s-artist="${esc(a.name)}">
                <img class="row-thumb artist-avatar" loading="lazy" src="${esc(artistImageUrl(a.name))}" alt="${esc(a.name)}">
                <div class="row-main">
                  <div class="row-title">${esc(a.name)}</div>
                  <div class="row-sub">${esc(t('art.artist'))}</div>
                </div>
                <span class="row-dur">→</span>
              </button>
            `).join('')}
          </div>
        ` : ''}
        ${res.albums?.length ? `
          <h3 style="margin:0 0 0.6rem">${esc(t('search.albums'))}</h3>
          <div class="album-grid" style="margin-bottom:1.25rem">
            ${res.albums.map((a, i) => `
              <button type="button" class="album-card" data-s-alb="${i}">
                <div class="album-cover-box"><img src="${esc(coverUrl(a))}" alt="${esc(a.album)}"></div>
                <div class="album-title">${esc(a.album)}</div>
                <div class="album-artist">${esc(a.artist)}</div>
              </button>
            `).join('')}
          </div>
        ` : ''}
        ${res.tracks?.length ? `
          <h3 style="margin:0 0 0.6rem">${esc(t('search.tracks'))}</h3>
          <div class="list-stack">
            ${res.tracks.map((tr, ti) => `
              <div class="list-row">
                <button type="button" class="row-main" style="text-align:left" data-s-play="${esc(tr.file)}">
                  <div class="row-title">${esc(tr.title)}</div>
                  <div class="row-sub">${esc(tr.artist)} — ${esc(tr.album)}</div>
                </button>
                <span class="row-dur">${formatTime(tr.duration)}</span>
                <button type="button" class="icon-btn" data-s-pl="${ti}" title="${esc(t('pb.add_playlist'))}">${uiIcon('playlist-add')}</button>
                <button type="button" class="icon-btn" data-s-add="${esc(tr.file)}">+</button>
              </div>
            `).join('')}
          </div>
        ` : ''}
        ${!res.artists?.length && !res.albums?.length && !res.tracks?.length ? `<div class="empty-state">${esc(t('search.no_results', { q }))}</div>` : ''}
      `;
      box.querySelectorAll('[data-s-artist]').forEach((b) => {
        b.addEventListener('click', () => {
          state.selectedArtist = b.dataset.sArtist;
          setView('artist-detail', b.dataset.sArtist);
        });
      });
      box.querySelectorAll('[data-s-alb]').forEach((b) => {
        b.addEventListener('click', () => {
          state.selectedAlbum = res.albums[Number(b.dataset.sAlb)];
          state.albumBackContext = null;
          setView('album-detail', state.selectedAlbum.album);
        });
      });
      box.querySelectorAll('[data-s-play]').forEach((b) => {
        b.addEventListener('click', () => api.queuePlayTrack(b.dataset.sPlay));
      });
      box.querySelectorAll('[data-s-pl]').forEach((b) => {
        b.addEventListener('click', () => {
          const t = res.tracks[Number(b.dataset.sPl)];
          if (t) openAddToPlaylistDialog(t);
        });
      });
      box.querySelectorAll('[data-s-add]').forEach((b) => {
        b.addEventListener('click', async () => {
          await api.queueAdd(b.dataset.sAdd);
          toast(t('toast.added_queue'));
        });
      });
    }, 240);
  });
}

// --- Queue & Side Panel ---
function buildQueueHtml(items, showHeader = false) {
  const curId = state.player?.song_id;
  const isPlaying = state.player?.state === 'play';
  return `
    ${showHeader ? `
      <div class="toolbar" style="justify-content:space-between">
        <span style="color:var(--text-muted)">${esc(t('q.count_long', { count: items.length }))}</span>
        <button type="button" class="btn" data-q-clear>${esc(t('q.clear_long'))}</button>
      </div>
    ` : `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem">
        <span style="font-size:0.78rem;color:var(--text-muted)">${esc(t('q.count_short', { count: items.length }))}</span>
        <button type="button" class="btn" style="height:30px;padding:0 0.65rem;font-size:0.76rem" data-q-clear>${esc(t('q.clear_short'))}</button>
      </div>
    `}
    ${items.length ? `
      <div class="list-stack">
        ${items.map((tr, i) => `
          <div class="list-row ${tr.id === curId ? 'active' : ''}">
            ${tr.id === curId ? eqBarsHtml(isPlaying) : ''}
            <button type="button" class="row-main" style="text-align:left" data-q-play="${tr.id}">
              <div class="row-title">${esc(tr.title)}</div>
              <div class="row-sub">${esc(tr.artist)}</div>
            </button>
            <span class="row-dur">${formatTime(tr.duration)}</span>
            <div class="row-actions">
              <button type="button" class="icon-btn" style="width:28px;height:28px" data-q-pl="${i}" title="${esc(t('pb.add_playlist'))}">${uiIcon('playlist-add')}</button>
              ${i > 0 ? `<button type="button" class="icon-btn" style="width:26px;height:26px" data-q-up="${tr.id}" data-pos="${i - 1}" title="${esc(t('pl.move_up'))}">↑</button>` : ''}
              ${i < items.length - 1 ? `<button type="button" class="icon-btn" style="width:26px;height:26px" data-q-down="${tr.id}" data-pos="${i + 1}" title="${esc(t('pl.move_down'))}">↓</button>` : ''}
              <button type="button" class="icon-btn" style="width:26px;height:26px" data-q-del="${tr.id}" title="${esc(t('common.delete'))}">✕</button>
            </div>
          </div>
        `).join('')}
      </div>
    ` : `<div class="empty-state">${esc(t('q.empty'))}</div>`}
  `;
}

function bindQueueActions(container) {
  container.querySelector('[data-q-clear]')?.addEventListener('click', () => api.queueClear());
  container.querySelectorAll('[data-q-play]').forEach((b) => {
    b.addEventListener('click', () => api.queuePlayIndex(Number(b.dataset.qPlay)));
  });
  container.querySelectorAll('[data-q-up], [data-q-down]').forEach((b) => {
    b.addEventListener('click', () => {
      const id = Number(b.dataset.qUp || b.dataset.qDown);
      api.queueMove(id, Number(b.dataset.pos));
    });
  });
  container.querySelectorAll('[data-q-pl]').forEach((b) => {
    b.addEventListener('click', () => {
      const t = state.queue[Number(b.dataset.qPl)];
      if (t) openAddToPlaylistDialog(t);
    });
  });
  container.querySelectorAll('[data-q-del]').forEach((b) => {
    b.addEventListener('click', () => api.queueDelete(Number(b.dataset.qDel)));
  });
}

function switchSideTab(tab) {
  state.sideTab = tab;
  state.queueRenderSig = '';
  document.querySelectorAll('[data-side-tab]').forEach((btn) => {
    const active = btn.dataset.sideTab === tab;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-selected', String(active));
  });
  positionSideTabIndicator();
  if (tab === 'lyrics') {
    ensureLyricsLoaded();
  }
  renderSidePanel();
}

function renderSidePanel() {
  const body = el('sidepanel-body');
  if (!body) return;
  if (state.sideTab === 'queue') {
    const qSig = `${state.player?.song_id ?? ''}|${state.player?.state === 'play' ? 1 : 0}|${state.queue.map((x) => x.id).join(',')}`;
    if (qSig === state.queueRenderSig) return;
    state.queueRenderSig = qSig;
    body.innerHTML = buildQueueHtml(state.queue, false);
    bindQueueActions(body);
  } else if (state.sideTab === 'lyrics') {
    renderLyricsInto(body);
  } else if (state.sideTab === 'info') {
    const d = state.player;
    const isRadio = d?.source !== 'airplay' && d?.playback_context === 'radio' && Boolean(d?.radio_station);
    if (isRadio) {
      const rs = d.radio_station;
      body.innerHTML = `
        <div class="side-track-head">
          <h4>${esc(rs.name || t('nav.radio'))}</h4>
          ${rs.countrycode ? `<span class="chip">${esc(rs.countrycode)}</span>` : ''}
        </div>
        <p style="font-size:0.85rem;line-height:1.56;color:var(--text-muted);margin:0">${esc([rs.country ? t('np.country_prefix', { country: rs.country }) : '', rs.tags ? t('np.style_prefix', { tags: rs.tags }) : ''].filter(Boolean).join(' • '))}</p>
      `;
      return;
    }

    const track = d?.track;
    const tm = state.trackMeta;
    if (state.trackMetaLoading) {
      body.innerHTML = `<div class="empty-state">${esc(t('tr.loading'))}</div>`;
      return;
    }
    if (hasTrackFacts(tm)) {
      const factsHtml = buildTrackFactsHtml(tm);
      const parasHtml = buildTrackSummaryParagraphsHtml(tm.summary);
      const musHtml = tm.musicians?.length
        ? `<div class="track-section-label">${esc(t('tr.musicians'))}</div><div class="info-chips">${tm.musicians
            .map((m) => `<span class="chip">${esc(m.name)}${m.role ? ` (${esc(m.role)})` : ''}</span>`)
            .join('')}</div>`
        : '';
      body.innerHTML = `
        <div class="side-track-head">
          <h4>${esc(track?.title || tm.title)}</h4>
          ${tm.summary_source ? `<span class="chip">${esc(tm.summary_source)}</span>` : ''}
        </div>
        ${factsHtml}
        ${parasHtml}
        ${musHtml}
      `;
      return;
    }

    const m = state.albumMeta;
    const am = state.artistMeta;
    if (!m && !am) {
      body.innerHTML = `<div class="empty-state">${esc(t('tr.no_info'))}</div>`;
      return;
    }
    body.innerHTML = `
      ${m?.bio ? `<h4 style="margin:0 0 0.45rem">${esc(m.album)}</h4><p style="font-size:0.86rem;line-height:1.58;color:var(--text-muted);margin:0 0 1rem">${esc(m.bio)}</p>` : ''}
      ${am?.bio && am.bio !== m?.bio ? `<h4 style="margin:0 0 0.45rem">${esc(am.artist)}</h4><p style="font-size:0.86rem;line-height:1.58;color:var(--text-muted);margin:0 0 1rem">${esc(am.bio)}</p>` : ''}
      ${m?.credits?.length ? `<h4 style="margin:0 0 0.45rem">${esc(t('side.credits'))}</h4><div class="info-chips">${m.credits.map((c) => `<span class="chip">${esc(c.name)} (${esc(c.role)})</span>`).join('')}</div>` : ''}
    `;
  }
}

// --- Dialogs ---
async function openTrackInfoDialog(track, forceRefresh = false) {
  if (!track?.artist || !track?.title) return;
  const dlg = el('info-dialog');
  const body = el('info-dialog-body');
  if (body) body.dataset.mode = 'info';
  const refreshBtn = el('info-refresh-btn');
  el('info-dialog-title').textContent = `${track.title} — ${track.artist}`;
  body.innerHTML = `<div class="empty-state">${esc(t('tr.loading'))}</div>`;
  if (refreshBtn) {
    refreshBtn.hidden = false;
    refreshBtn.disabled = true;
    refreshBtn.onclick = () => openTrackInfoDialog(track, true);
  }
  if (!dlg.open) dlg.showModal();
  const tm = await api
    .getTrackMeta(track.artist, track.title, track.album || '', getLang(), forceRefresh)
    .catch(() => null);
  if (refreshBtn) refreshBtn.disabled = false;
  if (`${track.artist}::${track.title}` === state.currentTrackKey && tm) {
    state.trackMeta = tm;
    state.trackMetaLoading = false;
    if (state.view === 'now-playing') renderNowPlaying();
    if (state.sideTab === 'info') renderSidePanel();
  }
  const albBio =
    state.albumMeta?.bio && state.albumMeta.bio !== tm?.summary ? state.albumMeta : null;
  if (!hasTrackFacts(tm)) {
    body.innerHTML = `
      <div class="empty-state">${esc(t('tr.no_info'))}</div>
      ${albBio ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('tr.album_context'))} <span class="chip">${esc(albBio.bio_source)}</span></h3><p style="margin:0;line-height:1.6;color:var(--text-muted)">${esc(albBio.bio)}</p></div>` : ''}
    `;
    return;
  }
  body.innerHTML = `
    ${buildTrackFactsHtml(tm)}
    ${tm.summary ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('np.about_track'))} ${tm.summary_source ? `<span class="chip">${esc(tm.summary_source)}</span>` : ''}</h3>${buildTrackSummaryParagraphsHtml(tm.summary)}</div>` : ''}
    ${tm.musicians?.length ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('tr.musicians'))}</h3><div class="info-chips">${tm.musicians.map((m) => `<span class="chip">${esc(m.name)}${m.role ? ` — ${esc(m.role)}` : ''}</span>`).join('')}</div></div>` : ''}
    ${tm.genres?.length ? `<div class="info-chips" style="margin:0">${tm.genres.map((g) => `<span class="chip">${esc(g)}</span>`).join('')}</div>` : ''}
    ${albBio ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('tr.album_context'))} <span class="chip">${esc(albBio.bio_source)}</span></h3><p style="margin:0;line-height:1.6;color:var(--text-muted)">${esc(albBio.bio)}</p></div>` : ''}
  `;
}

async function openInfoDialog(artist, album, forceRefresh = false) {
  const dlg = el('info-dialog');
  const body = el('info-dialog-body');
  if (body) body.dataset.mode = 'info';
  const refreshBtn = el('info-refresh-btn');
  el('info-dialog-title').textContent = `${album} — ${artist}`;
  body.innerHTML = `<div class="empty-state">${esc(t('info.loading'))}</div>`;
  if (refreshBtn) {
    refreshBtn.hidden = false;
    refreshBtn.disabled = true;
    refreshBtn.onclick = () => openInfoDialog(artist, album, true);
  }
  if (!dlg.open) dlg.showModal();
  const [m, am] = await Promise.all([
    api.getAlbumMeta(artist, album, forceRefresh).catch(() => null),
    api.getArtistMeta(artist, forceRefresh).catch(() => null),
  ]);
  if (refreshBtn) refreshBtn.disabled = false;
  if (`${artist}::${album}` === state.currentAlbumKey) {
    if (m) state.albumMeta = m;
    if (am) state.artistMeta = am;
    if (state.view === 'now-playing') renderNowPlaying();
    if (state.sideTab === 'info') renderSidePanel();
  }
  body.innerHTML = `
    <div class="info-chips" style="margin:0">
      ${m?.year ? `<span class="chip">${esc(t('info.year', { val: m.year }))}</span>` : ''}
      ${m?.label ? `<span class="chip">${esc(t('info.label', { val: m.label }))}</span>` : ''}
      ${am?.country ? `<span class="chip">${esc(t('info.country', { val: am.country }))}</span>` : ''}
      ${am?.active_years ? `<span class="chip">${esc(t('info.active', { val: am.active_years }))}</span>` : ''}
      ${(m?.genres || []).map((g) => `<span class="chip">${esc(g)}</span>`).join('')}
    </div>
    ${m?.bio ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('np.about_album'))} <span class="chip">${esc(m.bio_source)}</span></h3><p style="margin:0;line-height:1.6;color:var(--text-muted)">${esc(m.bio)}</p></div>` : ''}
    ${am?.bio && am.bio !== m?.bio ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('np.about_artist'))} <span class="chip">${esc(am.bio_source)}</span></h3><p style="margin:0;line-height:1.6;color:var(--text-muted)">${esc(am.bio)}</p></div>` : ''}
    ${m?.credits?.length ? `<div><h3 style="margin:0 0 0.4rem">${esc(t('side.credits'))}</h3><div class="info-chips">${m.credits.map((c) => `<span class="chip">${esc(c.name)} — ${esc(c.role)}</span>`).join('')}</div></div>` : ''}
  `;
}

function openLyricsDialog() {
  const dlg = el('info-dialog');
  const body = el('info-dialog-body');
  const refreshBtn = el('info-refresh-btn');
  const activeTrack = state.player?.track || state.lastPlayedTrack;
  if (refreshBtn) refreshBtn.hidden = true;
  if (body) body.dataset.mode = 'lyrics';
  el('info-dialog-title').textContent = activeTrack?.title || t('np.lyrics');
  ensureLyricsLoaded(activeTrack);
  renderLyricsInto(body);
  if (!dlg.open) dlg.showModal();
}

const THEME_LABEL_KEYS = {
  'retro-tube': 'th.retro_name',
  'mcintosh-vu': 'th.mc_name',
  'scandi-editorial': 'th.scandi_name',
  'vinyl-lounge': 'th.vinyl_name',
};

function syncThemeControls() {
  const th = state.theme;
  document.querySelectorAll('[data-pick-theme]').forEach((b) => {
    b.classList.toggle('active', b.dataset.pickTheme === th.theme);
  });
  el('th-scheme').value = th.color_scheme || 'dark';
  el('th-accent').value = th.accent || '#d9a441';
  el('th-blur').value = String(th.blur_strength ?? 48);
  el('th-blur-out').textContent = String(th.blur_strength ?? 48);
  el('th-radius').value = String(th.radius ?? 14);
  el('th-radius-out').textContent = String(th.radius ?? 14);
  el('th-density').value = th.density || 'comfortable';
  el('th-badges').checked = Boolean(th.show_tech_badges);
  el('th-vu').checked = Boolean(th.show_vu);
  syncSliderVars(el('th-blur'));
  syncSliderVars(el('th-radius'));

  // Per-theme custom wallpaper controls
  const bgUrl = (th.backgrounds && th.backgrounds[th.theme]) || '';
  el('th-bg-theme-name').textContent = THEME_LABEL_KEYS[th.theme] ? t(THEME_LABEL_KEYS[th.theme]) : th.theme;
  const preview = el('th-bg-preview');
  const previewEmpty = el('th-bg-preview-empty');
  const removeBtn = el('th-bg-remove-btn');
  if (bgUrl) {
    preview.style.backgroundImage = `url("${bgUrl}")`;
    previewEmpty.hidden = true;
    removeBtn.hidden = false;
  } else {
    preview.style.backgroundImage = 'none';
    previewEmpty.hidden = false;
    removeBtn.hidden = true;
  }
  const op = Number(th.bg_opacity ?? 42);
  const bl = Number(th.bg_blur ?? 0);
  el('th-bg-opacity').value = String(op);
  el('th-bg-opacity-out').textContent = String(op);
  el('th-bg-blur').value = String(bl);
  el('th-bg-blur-out').textContent = String(bl);
  syncSliderVars(el('th-bg-opacity'));
  syncSliderVars(el('th-bg-blur'));
}

async function openThemeDialog() {
  syncThemeControls();
  const dlg = el('theme-dialog');
  if (!dlg.open) dlg.showModal();
  const res = await api.getThemes().catch(() => ({ themes: [] }));
  state.customThemes = res.themes || [];
  renderCustomThemes();
}

function renderCustomThemes() {
  const box = el('th-presets-list');
  box.innerHTML = state.customThemes
    .map(
      (p) => `
      <span class="chip" style="gap:0.4rem">
        <button type="button" data-load-preset="${esc(p.id)}" style="font-weight:600">${esc(p.name)}</button>
        <button type="button" data-del-preset="${esc(p.id)}" aria-label="Törlés">✕</button>
      </span>`
    )
    .join('');
  box.querySelectorAll('[data-load-preset]').forEach((b) => {
    b.addEventListener('click', () => {
      const p = state.customThemes.find((x) => x.id === b.dataset.loadPreset);
      if (p) updateTheme(p.settings);
    });
  });
  box.querySelectorAll('[data-del-preset]').forEach((b) => {
    b.addEventListener('click', async () => {
      await api.deleteTheme(b.dataset.delPreset);
      state.customThemes = state.customThemes.filter((x) => x.id !== b.dataset.delPreset);
      renderCustomThemes();
    });
  });
}

let themeSaveTimer;
function updateTheme(patch) {
  const prevTheme = state.theme.theme;
  state.theme = applyTheme({ ...state.theme, ...patch }, true);
  vu.setMode(getActiveVuMode());
  syncThemeControls();
  if (state.theme.theme !== prevTheme && state.view === 'now-playing') {
    renderNowPlaying();
  }
  clearTimeout(themeSaveTimer);
  themeSaveTimer = setTimeout(() => {
    api.saveSettings({ theme_settings: state.theme }).catch(() => {});
  }, 350);
}

async function openSettingsDialog() {
  const dlg = el('settings-dialog');
  if (!dlg.open) dlg.showModal();
  const [sys, s, nas, audioInfo] = await Promise.all([
    api.getSystemInfo().catch(() => null),
    api.getSettings().catch(() => null),
    api.getNas().catch(() => ({ mounts: [] })),
    api.getAudioOutputs().catch(() => null),
  ]);
  if (sys) {
    const upH = Math.floor((sys.uptime_sec || 0) / 3600);
    const upM = Math.floor(((sys.uptime_sec || 0) % 3600) / 60);
    const pwr = sys.power || {};
    const pwrCls = pwr.status === 'critical' ? 'power-crit' : (pwr.status === 'warn' ? 'power-warn' : 'power-ok');
    el('sys-info-grid').innerHTML = `
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_alsa'))}</div><div class="kv-val">${esc(sys.alsa?.driver || '—')}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_rate'))}</div><div class="kv-val">${esc(sys.alsa?.active_rate || t('set.sys_idle'))}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_temp'))}</div><div class="kv-val">${sys.cpu_temp_c != null ? `${sys.cpu_temp_c} °C` : 'Demo'}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_mem'))}</div><div class="kv-val">${sys.memory?.total_mb ? `${sys.memory.used_mb} / ${sys.memory.total_mb} MB` : 'Demo'}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_uptime'))}</div><div class="kv-val">${sys.uptime_sec ? `${upH}h ${upM}m` : 'Demo'}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_power'))}</div><div class="kv-val ${pwrCls}" style="font-size:0.78rem">${esc(pwr.label || '—')}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_net'))}</div><div class="kv-val" style="font-size:0.78rem">${esc(sys.network?.label || '—')}</div></div>
      <div class="kv-box"><div class="kv-label">${esc(t('set.sys_hw'))}</div><div class="kv-val" style="font-size:0.78rem">${esc(sys.hostname)}</div></div>
    `;
  }
  if (s) {
    if (el('set-language')) el('set-language').value = getLang();
    el('set-fixed-vol').checked = Boolean(s.bit_perfect_fixed_volume);
    el('set-airplay-mode').value = s.airplay_mode || 'airplay1';
    el('set-auto-split-cue').checked = Boolean(s.auto_split_cue);
    el('set-pl-auto-vol').checked = Boolean(s.playlist_auto_volume ?? true);
    el('set-pl-lufs').value = String(Math.round(Number(s.playlist_target_lufs ?? -18)));
    if (el('set-auto-rescan')) el('set-auto-rescan').checked = Boolean(s.auto_rescan_enabled);
    if (el('set-auto-rescan-time')) el('set-auto-rescan-time').value = s.auto_rescan_time || '03:00';
    if (el('set-lb-token')) el('set-lb-token').value = s.scrobble_listenbrainz_token || '';
    if (el('set-lfm-key')) el('set-lfm-key').value = s.scrobble_lastfm_api_key || '';
    if (el('set-lfm-secret')) el('set-lfm-secret').value = s.scrobble_lastfm_api_secret || '';
    if (el('set-lfm-sk')) el('set-lfm-sk').value = s.scrobble_lastfm_session_key || '';
  }
  renderNasList(nas.mounts || []);
  if (audioInfo) renderAudioOutputControls(audioInfo);
}

function renderAudioOutputControls(audioInfo) {
  const profSel = el('set-audio-profile');
  const alsaSel = el('set-audio-alsa');
  const statusEl = el('set-audio-status');
  const rebootBtn = el('btn-audio-reboot-now');
  if (!profSel || !alsaSel) return;

  const profiles = audioInfo.profiles || [];
  const cats = [
    { key: 'hat', label: t('set.audio_cat_hat') },
    { key: 'usb', label: t('set.audio_cat_usb') },
    { key: 'builtin', label: t('set.audio_cat_builtin') },
  ];
  profSel.innerHTML = cats
    .map((c) => {
      const items = profiles.filter((p) => p.category === c.key);
      if (!items.length) return '';
      return `<optgroup label="${esc(c.label)}">${items
        .map(
          (p) =>
            `<option value="${esc(p.id)}" ${audioInfo.profile === p.id ? 'selected' : ''}>${esc(p.name)}</option>`
        )
        .join('')}</optgroup>`;
    })
    .join('');

  const cards = audioInfo.cards || [];
  const curAlsa = audioInfo.alsa_device || '';
  const hasCur = !curAlsa || cards.some((c) => c.device === curAlsa);
  alsaSel.innerHTML =
    `<option value="" ${!curAlsa ? 'selected' : ''}>${esc(t('set.audio_auto'))}</option>` +
    cards
      .map(
        (c) =>
          `<option value="${esc(c.device)}" ${curAlsa === c.device ? 'selected' : ''}>${esc(c.name)} (${esc(c.device)})</option>`
      )
      .join('') +
    (!hasCur ? `<option value="${esc(curAlsa)}" selected>${esc(curAlsa)}</option>` : '');

  if (statusEl) {
    statusEl.hidden = true;
    statusEl.textContent = '';
  }
  if (rebootBtn) rebootBtn.hidden = true;
}

function syncNasProtoUi() {
  const isSmb = (el('nas-proto')?.value || 'smb') === 'smb';
  const wrap = el('nas-smb-vers-wrap');
  if (wrap) wrap.hidden = !isSmb;
}

function resetNasForm() {
  state.editingNasId = null;
  const form = el('nas-form');
  if (form) form.reset();
  if (el('nas-writable')) el('nas-writable').checked = true;
  if (el('nas-smb-vers')) el('nas-smb-vers').value = '';
  if (el('nas-options')) el('nas-options').value = '';
  if (el('nas-pass')) el('nas-pass').placeholder = '••••••';
  if (el('nas-cancel-edit')) el('nas-cancel-edit').hidden = true;
  if (el('nas-save-btn')) el('nas-save-btn').textContent = t('set.nas_save');
  syncNasProtoUi();
}

function populateNasFormForEdit(m) {
  state.editingNasId = m.id;
  if (el('nas-name')) el('nas-name').value = m.name || '';
  if (el('nas-proto')) el('nas-proto').value = m.protocol || 'smb';
  if (el('nas-host')) el('nas-host').value = m.host || '';
  if (el('nas-share')) el('nas-share').value = m.share_path || '';
  if (el('nas-user')) el('nas-user').value = m.username || '';
  if (el('nas-pass')) {
    el('nas-pass').value = '';
    el('nas-pass').placeholder = t('set.nas_pass_keep');
  }
  if (el('nas-writable')) el('nas-writable').checked = Boolean(m.writable ?? true);

  const tokens = String(m.options || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  const versTok = tokens.find((tok) => tok.toLowerCase().startsWith('vers=')) || '';
  const otherToks = tokens.filter((tok) => !tok.toLowerCase().startsWith('vers='));
  const sel = el('nas-smb-vers');
  if (sel) {
    const known = [...sel.options].some((o) => o.value === versTok);
    if (versTok && !known) {
      otherToks.unshift(versTok);
      sel.value = '';
    } else {
      sel.value = versTok;
    }
  }
  if (el('nas-options')) el('nas-options').value = otherToks.join(',');
  if (el('nas-cancel-edit')) el('nas-cancel-edit').hidden = false;
  if (el('nas-save-btn')) el('nas-save-btn').textContent = t('set.nas_update');
  syncNasProtoUi();
  el('nas-form')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function renderNasList(mounts) {
  state.nasMounts = mounts || [];
  const box = el('nas-list');
  if (!mounts.length) {
    box.innerHTML = `<div style="font-size:0.84rem;color:var(--text-muted)">${esc(t('set.nas_empty'))}</div>`;
    return;
  }
  box.innerHTML = mounts
    .map(
      (m) => `
      <div class="list-row" style="background:var(--bg-elevated);border-color:var(--border)">
        <div class="row-main">
          <div class="row-title">${esc(m.name)} <span class="chip">${esc(m.protocol.toUpperCase())}</span> <span class="chip">${m.writable ? 'RW' : 'RO'}</span> ${m.options ? `<span class="chip">${esc(m.options)}</span>` : ''} ${m.mounted ? `<span class="tech-badge bitperfect">${esc(t('set.nas_mounted'))}</span>` : ''}</div>
          <div class="row-sub">${esc(m.host)} / ${esc(m.share_path)} → ${esc(m.mount_point)}</div>
        </div>
        <button type="button" class="btn" data-nas-edit="${esc(m.id)}">${esc(t('set.nas_edit'))}</button>
        <button type="button" class="btn" data-nas-mount="${esc(m.id)}">${esc(m.mounted ? t('set.nas_remount') : t('set.nas_mount'))}</button>
        <button type="button" class="icon-btn" data-nas-del="${esc(m.id)}" title="${esc(t('common.delete'))}">✕</button>
      </div>`
    )
    .join('');

  box.querySelectorAll('[data-nas-edit]').forEach((b) => {
    b.addEventListener('click', () => {
      const m = state.nasMounts.find((x) => x.id === b.dataset.nasEdit);
      if (m) populateNasFormForEdit(m);
    });
  });
  box.querySelectorAll('[data-nas-mount]').forEach((b) => {
    b.addEventListener('click', async () => {
      try {
        const res = await api.mountNas(b.dataset.nasMount);
        state.albumsCache = null;
        state.artistsCache = null;
        toast(res.message || 'Sikeres csatolás');
        openSettingsDialog();
      } catch (err) {
        toast(`Hiba: ${err.message}`);
      }
    });
  });
  box.querySelectorAll('[data-nas-del]').forEach((b) => {
    b.addEventListener('click', async () => {
      if (state.editingNasId === b.dataset.nasDel) resetNasForm();
      await api.deleteNas(b.dataset.nasDel);
      state.albumsCache = null;
      state.artistsCache = null;
      openSettingsDialog();
    });
  });
}

// --- Missing Covers Fetch Dialog ---
async function openCoversDialog() {
  const dlg = el('covers-dialog');
  if (!dlg.open) dlg.showModal();
  el('covers-list').innerHTML = `<div class="empty-state">${esc(t('cov.scanning'))}</div>`;
  try {
    const scan = await api.getMissingCovers();
    state.coverScan = scan;
    state.coverJob = scan.job || null;
    if (state.coverJob) {
      state.lastCoverHits = (state.coverJob.downloaded || 0) + (state.coverJob.local_found || 0);
    }
    renderCoversDialog(scan, state.coverJob);
  } catch (err) {
    el('covers-list').innerHTML = `<div class="empty-state">${esc(t('common.error', { msg: err.message }))}</div>`;
  }
}

function renderCoversDialog(scan, job) {
  const isRunning = Boolean(job?.running);
  const hasJobResults = Boolean(job && (job.running || (job.results && job.results.length > 0)));
  const total = hasJobResults ? job.total : (scan?.total ?? 0);
  const withCover = hasJobResults ? job.with_cover : (scan?.with_cover ?? 0);
  const missingCount = Math.max(0, total - withCover);

  el('cov-stat-total').textContent = String(total);
  el('cov-stat-with').textContent = String(withCover);
  el('cov-stat-missing').textContent = String(missingCount);

  const progWrap = el('covers-progress-wrap');
  const progBar = el('covers-progress-bar');
  const progText = el('covers-progress-text');
  const progCount = el('covers-progress-count');
  const currentEl = el('covers-current');

  if (hasJobResults) {
    progWrap.hidden = false;
    const denom = Math.max(1, job.missing_total || 1);
    const pct = Math.min(100, Math.round(((job.processed || 0) / denom) * 100));
    progBar.value = isRunning ? pct : (job.missing_total ? pct : 100);
    progCount.textContent = `${job.processed || 0} / ${job.missing_total || 0}`;
    if (isRunning) {
      progText.textContent = job.cancelled ? t('cov.cancelling') : t('cov.downloading');
      currentEl.textContent = job.current_album
        ? `${job.current_artist} — ${job.current_album}`
        : t('cov.preparing');
    } else if (job.cancelled) {
      progText.textContent = t('cov.cancelled', { dl: job.downloaded || 0, loc: job.local_found || 0 });
      currentEl.textContent = '';
    } else {
      progText.textContent = t('cov.done', { dl: job.downloaded || 0, loc: job.local_found || 0, nf: job.not_found || 0 });
      currentEl.textContent = '';
    }
  } else {
    progWrap.hidden = true;
  }

  const startBtn = el('btn-start-cover-fetch');
  const cancelBtn = el('btn-cancel-cover-fetch');
  const rescanBtn = el('btn-rescan-missing');
  startBtn.disabled = isRunning || (!isRunning && (scan?.missing_count ?? missingCount) === 0);
  cancelBtn.hidden = !isRunning;
  rescanBtn.disabled = isRunning;

  const listHeading = el('covers-list-heading');
  const listEl = el('covers-list');

  if (hasJobResults && job.results.length > 0) {
    listHeading.textContent = isRunning ? t('cov.live_heading') : t('cov.results_heading');
    const items = [...job.results].reverse();
    listEl.innerHTML = items
      .map((r) => {
        let cls = 'err';
        let label = t('cov.status_nf');
        if (r.status === 'downloaded') {
          cls = 'ok';
          label = t('cov.status_downloaded', { src: r.source || 'Internet' });
        } else if (r.status === 'local') {
          cls = 'ok';
          label = t('cov.status_local');
        } else if (r.status === 'exists') {
          cls = 'ok';
          label = t('cov.status_exists');
        }
        return `
          <div class="list-row" style="background:var(--bg-elevated);border-color:var(--border)">
            <img class="row-thumb" src="${esc(coverUrl(r))}" alt="" loading="lazy">
            <div class="row-main">
              <div class="row-title">${esc(r.album)}</div>
              <div class="row-sub">${esc(r.artist)}</div>
            </div>
            <span class="cover-status-badge ${cls}">${esc(label)}</span>
          </div>`;
      })
      .join('');
  } else {
    const missing = scan?.missing || [];
    listHeading.textContent = missing.length ? t('cov.missing_count', { count: missing.length }) : t('cov.missing_heading');
    if (!missing.length) {
      listEl.innerHTML = `<div class="empty-state" style="display:flex;align-items:center;justify-content:center;gap:0.45rem">${uiIcon('check')}<span>${esc(t('cov.all_ok'))}</span></div>`;
    } else {
      listEl.innerHTML = missing
        .map(
          (m) => `
          <div class="list-row" style="background:var(--bg-elevated);border-color:var(--border)">
            <div class="row-main">
              <div class="row-title">${esc(m.album)}</div>
              <div class="row-sub">${esc(m.artist)}</div>
            </div>
            <span class="cover-status-badge missing">${esc(t('cov.status_missing'))}</span>
          </div>`
        )
        .join('');
    }
  }
}

function handleCoverJobUpdate(job) {
  const wasRunning = Boolean(state.coverJob?.running);
  const prevHits = state.lastCoverHits || 0;
  const curHits = (job.downloaded || 0) + (job.local_found || 0);
  state.coverJob = job;

  const dlg = el('covers-dialog');
  if (dlg?.open) {
    renderCoversDialog(state.coverScan, job);
  }

  if (curHits > prevHits || (wasRunning && !job.running)) {
    state.lastCoverHits = curHits;
    bumpCoverVersion();
    const track = state.player?.track;
    const isAirPlay = state.player?.source === 'airplay';
    if (track && !isAirPlay) {
      const cov = coverUrl(track, false);
      el('pb-cover').src = cov;
      el('pb-cover').dataset.src = cov;
      el('ambient-bg').style.backgroundImage = `url("${cov}")`;
    }
    if (state.view === 'albums') renderAlbumsView();
    else if (state.view === 'now-playing') renderNowPlaying();
  }

  if (wasRunning && !job.running) {
    const dl = job.downloaded || 0;
    const loc = job.local_found || 0;
    if (job.cancelled) {
      toast(t('toast.covers_cancelled', { dl }));
    } else {
      toast(t('toast.covers_done', { dl, loc: loc ? `, ${loc}` : '' }));
    }
  }
}

// --- FLAC + CUE Splitter Dialog ---
let _cueScanPollTimer = null;

function _stopCueScanPoll() {
  if (_cueScanPollTimer) {
    clearInterval(_cueScanPollTimer);
    _cueScanPollTimer = null;
  }
}

function _ensureCueScanPoll() {
  if (_cueScanPollTimer) return;
  _cueScanPollTimer = setInterval(async () => {
    if (!el('cue-dialog')?.open) {
      _stopCueScanPoll();
      return;
    }
    try {
      const scan = await api.getCueScanStatus();
      handleCueScanUpdate(scan);
      if (!scan?.scan_running) _stopCueScanPoll();
    } catch {
      // transient poll error ignored
    }
  }, 1500);
}

async function openCueDialog(subpath = '', force = false) {
  const dlg = el('cue-dialog');
  if (!dlg.open) dlg.showModal();
  state.cueScopeSubpath = String(subpath || '');
  _stopCueScanPoll();
  el('cue-list').innerHTML = `<div class="empty-state">${esc(t('cue.scanning'))}</div>`;
  try {
    const [scan, s] = await Promise.all([
      api.scanCueAlbums(state.cueScopeSubpath, force),
      api.getSettings().catch(() => null),
    ]);
    state.cueScan = scan;
    state.cueJob = scan.job || null;
    if (s) el('cue-delete-orig').checked = Boolean(s.cue_delete_original);
    renderCueDialog(scan, state.cueJob);
    if (scan?.scan_running) {
      _ensureCueScanPoll();
    }
  } catch (err) {
    el('cue-list').innerHTML = `<div class="empty-state">${esc(t('common.error', { msg: err.message }))}</div>`;
  }
}

function handleCueScanUpdate(scan) {
  if (!scan) return;
  state.cueScan = scan;
  if (scan.job) state.cueJob = scan.job;
  if (!scan.scan_running) _stopCueScanPoll();
  const dlg = el('cue-dialog');
  if (dlg?.open) {
    renderCueDialog(scan, state.cueJob);
  }
}

function renderCueDialog(scan, job) {
  const albums = scan?.albums || [];
  const totalTracks = albums.reduce((sum, a) => sum + (a.track_count || 0), 0);
  const ffmpegOk = Boolean(job?.ffmpeg_available ?? scan?.ffmpeg_available);
  const isRunning = Boolean(job?.running);
  const isScanning = Boolean(scan?.scan_running);
  const hasJobResults = Boolean(job && (job.running || (job.results && job.results.length > 0)));

  const scopeBar = el('cue-scope-bar');
  const scopeLabel = el('cue-scope-label');
  if (scopeBar && scopeLabel) {
    const activeScope = scan?.subpath || state.cueScopeSubpath || '';
    if (activeScope) {
      scopeBar.hidden = false;
      scopeLabel.textContent = t('cue.scope_folder', { path: activeScope });
    } else {
      scopeBar.hidden = true;
      scopeLabel.textContent = '';
    }
  }

  el('cue-stat-albums').textContent = String(albums.length);
  el('cue-stat-tracks').textContent = String(totalTracks);
  el('cue-stat-ffmpeg').textContent = ffmpegOk ? t('cue.ffmpeg_ok') : t('cue.ffmpeg_missing');
  el('cue-stat-ffmpeg').style.color = ffmpegOk ? 'var(--success)' : 'var(--danger)';

  const progWrap = el('cue-progress-wrap');
  const progBar = el('cue-progress-bar');
  const progText = el('cue-progress-text');
  const progCount = el('cue-progress-count');
  const currentEl = el('cue-current');

  if (hasJobResults) {
    progWrap.hidden = false;
    const denom = Math.max(1, job.total_albums || 1);
    const pct = Math.min(100, Math.round(((job.processed_albums || 0) / denom) * 100));
    progBar.value = isRunning ? pct : (job.total_albums ? pct : 100);
    progCount.textContent = `${job.processed_albums || 0} / ${job.total_albums || 0}`;
    if (isRunning) {
      progText.textContent = job.cancelled ? t('cov.cancelling') : t('cue.running');
      currentEl.textContent = job.current_album
        ? `${job.current_album}${job.current_track ? ` → (${job.current_track_idx}/${job.current_track_total}) ${job.current_track}` : ''}`
        : t('cov.preparing');
    } else if (job.cancelled) {
      progText.textContent = t('cue.cancelled', { ok: job.succeeded || 0, err: job.failed || 0 });
      currentEl.textContent = '';
    } else {
      progText.textContent = t('cue.done', { ok: job.succeeded || 0, err: job.failed || 0 });
      currentEl.textContent = '';
    }
  } else if (isScanning) {
    progWrap.hidden = false;
    progBar.removeAttribute('value');
    progText.textContent = scan.scan_cancelled
      ? t('cov.cancelling')
      : t('cue.scan_progress', { dirs: scan.scanned_dirs || 0, found: albums.length });
    progCount.textContent = `${albums.length}`;
    currentEl.textContent = scan.current_dir || '';
  } else {
    progWrap.hidden = true;
    progBar.value = 0;
  }

  el('btn-start-cue-split').disabled = isRunning || !ffmpegOk || albums.length === 0;
  el('btn-cancel-cue-split').hidden = !isRunning;
  el('btn-rescan-cue').disabled = isRunning || isScanning;
  const cancelScanBtn = el('btn-cancel-cue-scan');
  if (cancelScanBtn) cancelScanBtn.hidden = !isScanning || isRunning;
  const scanFullBtn = el('btn-scan-full-cue');
  if (scanFullBtn) scanFullBtn.disabled = isRunning;

  const listHeading = el('cue-list-heading');
  const listEl = el('cue-list');

  if (hasJobResults && !isRunning && job.results.length > 0) {
    listHeading.textContent = t('cue.results_heading');
    listEl.innerHTML = job.results
      .map(
        (r) => `
        <div class="cue-album-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem">
            <div>
              <strong>${esc(r.album)}</strong>
              <div style="font-size:0.8rem;color:var(--text-muted)">${esc(r.artist)}</div>
            </div>
            <span class="cover-status-badge ${r.status === 'ok' ? 'ok' : 'err'}">
              ${r.status === 'ok' ? esc(t('cue.tracks_created', { count: r.tracks_created })) : esc(t('cue.error'))}
            </span>
          </div>
          ${r.error ? `<div style="font-size:0.78rem;color:#ff8c86">${esc(r.error)}</div>` : ''}
          ${r.archived_to ? `<div style="font-size:0.75rem;color:var(--text-subtle)">${esc(t('cue.backup', { path: r.archived_to }))}</div>` : ''}
        </div>`
      )
      .join('');
    return;
  }

  listHeading.textContent = albums.length ? t('cue.found_heading', { count: albums.length }) : t('cue.list_heading');
  if (!albums.length) {
    listEl.innerHTML = `<div class="empty-state">${esc(isScanning ? t('cue.scanning') : t('cue.none'))}</div>`;
    return;
  }

  listEl.innerHTML = albums
    .map(
      (a, idx) => `
      <div class="cue-album-card">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;flex-wrap:wrap">
          <div style="min-width:0;flex:1">
            <strong>${esc(a.album)}</strong> — <span style="color:var(--accent)">${esc(a.album_artist)}</span>
            <div style="font-size:0.78rem;color:var(--text-muted);margin-top:0.15rem">
              ${esc(a.flac_name)} (${a.flac_size_mb} MB) + ${esc(a.cue_name)} → <strong>${esc(t('cue.tracks_word', { count: a.track_count }))}</strong>
            </div>
          </div>
          <button type="button" class="btn" data-split-one="${idx}" ${isRunning || !ffmpegOk ? 'disabled' : ''}>${esc(t('cue.split_one'))}</button>
        </div>
        <div class="cue-track-preview">
          ${a.tracks.map((t) => `<div>${esc(t.output_name)}</div>`).join('')}
        </div>
      </div>`
    )
    .join('');

  listEl.querySelectorAll('[data-split-one]').forEach((b) => {
    b.addEventListener('click', async () => {
      const target = albums[Number(b.dataset.splitOne)];
      if (!target) return;
      try {
        const job = await api.startCueSplit({
          folders: [target.folder],
          delete_original: el('cue-delete-orig').checked,
        });
        state.cueJob = job;
        renderCueDialog(state.cueScan, job);
      } catch (err) {
        toast(`Hiba: ${err.message}`);
      }
    });
  });
}

function handleCueJobUpdate(job) {
  const wasRunning = Boolean(state.cueJob?.running);
  state.cueJob = job;
  const dlg = el('cue-dialog');
  if (dlg?.open) {
    renderCueDialog(state.cueScan, job);
  }
  if (wasRunning && !job.running) {
    if (job.cancelled) {
      toast(t('toast.cue_cancelled', { ok: job.succeeded || 0 }));
    } else {
      toast(t('toast.cue_done', { ok: job.succeeded || 0, err: job.failed ? `, ${job.failed}` : '' }));
    }
    if (state.view === 'folders') renderFoldersView(state.folderPath);
    api.getCueScanStatus().then((scan) => {
      if (scan) state.cueScan = scan;
    }).catch(() => {});
  }
}

async function toggleCurrentFav() {
  if (state.player?.playback_context === 'radio' && state.player?.radio_station) {
    await loadRadioFavorites();
    await toggleRadioFavorite(state.player.radio_station);
    return;
  }
  const file = state.player?.track?.file;
  if (!file || state.player?.source === 'airplay') return;
  const res = await api.toggleFavorite(file).catch(() => null);
  if (res) {
    toast(res.is_favorite ? t('toast.fav_added') : t('toast.fav_removed'));
  }
}

function bindSeekSlider(slider) {
  syncSliderVars(slider);
  slider.addEventListener('pointerdown', () => sync.setScrubbing(true));
  slider.addEventListener('input', () => {
    syncSliderVars(slider);
    const val = Number(slider.value);
    const e1 = el('pb-elapsed');
    const e2 = document.getElementById('np-mob-elapsed');
    if (e1) e1.textContent = formatTime(val);
    if (e2) e2.textContent = formatTime(val);
  });
  const commit = async () => {
    const val = Number(slider.value);
    try {
      await api.playerAction('seek', { position: val });
    } finally {
      sync.setScrubbing(false);
    }
  };
  slider.addEventListener('change', commit);
  slider.addEventListener('pointerup', () => {
    setTimeout(() => sync.setScrubbing(false), 120);
  });
}

async function applyLanguageChange(lang, saveToServer = true) {
  const code = setLang(lang, true);
  applyStaticI18n(document);
  if (el('set-language')) el('set-language').value = code;
  if (state.player) handlePlayerState(state.player);
  const activeTrack = state.player?.track;
  const isLiveRadio = state.player?.playback_context === 'radio' && Boolean(state.player?.radio_station);
  if (activeTrack && state.player?.source !== 'airplay' && !isLiveRadio) {
    fetchTrackMeta(activeTrack);
  }
  renderSidePanel();
  syncThemeControls();
  renderTimersIndicators();
  zen.refreshLanguage();
  setView(state.view);
  if (el('timers-dialog')?.open) {
    renderTimersDialogContent();
    populateAlarmSourceSelect(el('alarm-source-type')?.value || 'album', { preserve: true });
  }
  if (el('settings-dialog')?.open) {
    openSettingsDialog();
  }
  if (el('covers-dialog')?.open && state.coverScan) {
    renderCoversDialog(state.coverScan, state.coverJob);
  }
  if (el('cue-dialog')?.open && state.cueScan) {
    renderCueDialog(state.cueScan, state.cueJob);
  }
  if (saveToServer) {
    try {
      await api.saveSettings({ language: code });
      const opt = LANGUAGE_OPTIONS.find((o) => o.code === code);
      toast(t('toast.lang_changed', { lang: opt ? opt.label : code }));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  }
}

// --- Discover, History, Stats & Roulette ---
function formatListeningDuration(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

async function renderDiscoverView() {
  const root = el('view-root');
  root.innerHTML = `<div class="empty-state">${esc(t('tr.loading'))}</div>`;
  const [roulette, stats, hist] = await Promise.all([
    api.getRoulette(3).catch(() => ({ albums: [] })),
    api.getStats().catch(() => ({ total_plays: 0, total_duration_sec: 0, top_artists: [], top_albums: [] })),
    api.getHistory(25).catch(() => ({ items: [] })),
  ]);
  const picks = roulette.albums || [];
  const items = hist.items || [];

  root.innerHTML = `
    <section class="discover-section">
      <div class="discover-head">
        <h3>${esc(t('disc.roulette'))}</h3>
        <button type="button" class="btn" id="disc-reroll-btn">${esc(t('disc.reroll'))}</button>
      </div>
      ${picks.length ? `
        <div class="album-grid" style="grid-template-columns:repeat(auto-fill,minmax(190px,1fr))">
          ${picks.map((a, idx) => `
            <button type="button" class="album-card" data-roul-idx="${idx}">
              <div class="album-cover-box"><img src="${esc(coverUrl(a))}" alt="${esc(a.album)}"></div>
              <div class="album-title">${esc(a.album)}</div>
              <div class="album-artist">${esc(a.artist)}</div>
              <div class="album-sub">${esc(a.year || '—')}${a.disc_count > 1 ? ` • ${esc(t('alb.discs_badge', { n: a.disc_count }))}` : ''} • ${esc(a.format?.badge || 'FLAC')}</div>
            </button>
          `).join('')}
        </div>
      ` : `<div class="empty-state">${esc(t('alb.no_results'))}</div>`}
    </section>

    <section class="discover-section">
      <div class="discover-head"><h3>${esc(t('disc.stats'))}</h3></div>
      <div class="stat-kpi-grid">
        <div class="kv-box"><div class="kv-label">${esc(t('disc.total_plays'))}</div><div class="kv-val">${esc(stats.total_plays || 0)}</div></div>
        <div class="kv-box"><div class="kv-label">${esc(t('disc.total_time'))}</div><div class="kv-val">${esc(formatListeningDuration(stats.total_duration_sec))}</div></div>
        <div class="kv-box"><div class="kv-label">${esc(t('disc.top_artists'))}</div><div class="kv-val">${esc(stats.top_artists?.[0]?.artist || '—')}</div></div>
        <div class="kv-box"><div class="kv-label">${esc(t('disc.top_albums'))}</div><div class="kv-val" style="font-size:0.86rem">${esc(stats.top_albums?.[0]?.album || '—')}</div></div>
      </div>
      ${(stats.top_artists?.length || stats.top_albums?.length) ? `
        <div class="discover-cols">
          <div class="info-card" style="margin:0;padding:1rem">
            <h3 style="margin-bottom:0.5rem">${esc(t('disc.top_artists'))}</h3>
            <div class="list-stack">
              ${(stats.top_artists || []).map((a) => `
                <div class="list-row" style="padding:0.4rem 0.5rem">
                  <div class="row-main"><div class="row-title">${esc(a.artist)}</div></div>
                  <span class="row-dur">${esc(t('disc.plays', { n: a.plays }))}</span>
                </div>
              `).join('')}
            </div>
          </div>
          <div class="info-card" style="margin:0;padding:1rem">
            <h3 style="margin-bottom:0.5rem">${esc(t('disc.top_albums'))}</h3>
            <div class="list-stack">
              ${(stats.top_albums || []).map((a) => `
                <div class="list-row" style="padding:0.4rem 0.5rem">
                  <div class="row-main"><div class="row-title">${esc(a.album)}</div><div class="row-sub">${esc(a.artist)}</div></div>
                  <span class="row-dur">${esc(t('disc.plays', { n: a.plays }))}</span>
                </div>
              `).join('')}
            </div>
          </div>
        </div>
      ` : ''}
    </section>

    <section class="discover-section">
      <div class="discover-head"><h3>${esc(t('disc.history'))}</h3></div>
      ${items.length ? `
        <div class="list-stack">
          ${items.map((it) => {
            const dt = new Date(Number(it.played_at || 0) * 1000);
            const stamp = dt.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
            return `
              <div class="list-row">
                <button type="button" class="row-main" style="text-align:left" data-hist-play="${esc(it.file_uri)}">
                  <div class="row-title">${esc(it.title)}</div>
                  <div class="row-sub">${esc(it.artist)}${it.album ? ` — ${esc(it.album)}` : ''}</div>
                </button>
                <span class="row-dur">${esc(stamp)}</span>
              </div>`;
          }).join('')}
        </div>
      ` : `<div class="empty-state">${esc(t('disc.empty'))}</div>`}
    </section>
  `;

  document.getElementById('disc-reroll-btn')?.addEventListener('click', () => renderDiscoverView());
  root.querySelectorAll('[data-roul-idx]').forEach((b) => {
    b.addEventListener('click', () => {
      const a = picks[Number(b.dataset.roulIdx)];
      if (a) {
        state.selectedAlbum = a;
        state.albumBackContext = null;
        setView('album-detail', a.album);
      }
    });
  });
  root.querySelectorAll('[data-hist-play]').forEach((b) => {
    b.addEventListener('click', () => {
      const uri = b.dataset.histPlay;
      if (uri && !uri.startsWith('airplay://')) api.queuePlayTrack(uri);
    });
  });
}

// --- Signal Path Inspector Dialog ---
async function openSignalPathDialog() {
  const dlg = el('signal-path-dialog');
  const body = el('signal-path-body');
  if (!dlg.open) dlg.showModal();
  const sig = await api.getSignalPath().catch(() => state.player?.signal_path);
  if (!sig || !sig.steps) {
    body.innerHTML = `<div class="empty-state">—</div>`;
    return;
  }
  const q = sig.quality || 'lossless';
  const qLabel = q === 'enhanced' ? t('sig.enhanced') : (q === 'lossy' ? t('sig.lossy') : t('sig.lossless'));
  const drHtml = sig.dr?.dr_score
    ? `<span class="dr-badge dr-${esc(sig.dr.rating || 'high')}">DR${esc(sig.dr.dr_score)}</span>`
    : '';
  body.innerHTML = `
    <div class="signal-summary">
      <div style="display:flex;align-items:center;gap:0.55rem">
        <span class="signal-dot ${esc(q)}"></span>
        <div>
          <div style="font-weight:700;font-size:0.94rem">${esc(sig.summary || qLabel)}</div>
          <div style="font-size:0.76rem;color:var(--text-muted)">${esc(qLabel)}</div>
        </div>
      </div>
      ${drHtml}
    </div>
    <div class="signal-chain">
      ${sig.steps.map((s) => `
        <div class="signal-node">
          <span class="signal-dot ${esc(s.status || 'lossless')}"></span>
          <div class="signal-node-main">
            <div class="signal-node-title">${esc(s.title)}</div>
            <div class="signal-node-detail">${esc(s.detail)}</div>
          </div>
          <span class="tech-badge">${esc(s.badge || '')}</span>
        </div>
      `).join('')}
    </div>
  `;
}

// --- DSP / Parametric EQ Dialog with live Biquad SVG response ---
function computeBiquadDb(freq, bands, preampDb) {
  let db = Number(preampDb) || 0;
  for (const b of bands || []) {
    if (!b.enabled) continue;
    const fc = Math.max(20, Number(b.freq) || 1000);
    const g = Number(b.gain_db) || 0;
    const q = Math.max(0.3, Number(b.q) || 1.0);
    if (Math.abs(g) < 0.01) continue;
    const logRatio = Math.log2(freq / fc);
    if (b.type === 'LSC') {
      db += g / (1 + Math.pow(freq / fc, 2.6 * Math.min(1.5, q)));
    } else if (b.type === 'HSC') {
      db += g / (1 + Math.pow(fc / freq, 2.6 * Math.min(1.5, q)));
    } else {
      const bw = 1 / q;
      db += g * Math.exp(-0.5 * Math.pow(logRatio / (bw * 0.65), 2));
    }
  }
  return Math.max(-14, Math.min(14, db));
}

function renderDspCurveSvg() {
  const svg = el('dsp-curve-svg');
  const cfg = state.dspState;
  if (!svg || !cfg) return;
  const W = 640;
  const H = 180;
  const padL = 38;
  const padR = 14;
  const padT = 16;
  const padB = 24;
  const iw = W - padL - padR;
  const ih = H - padT - padB;
  const fMin = 20;
  const fMax = 20000;
  const toX = (f) => padL + (Math.log10(f / fMin) / Math.log10(fMax / fMin)) * iw;
  const toY = (d) => padT + ((12 - d) / 24) * ih;

  const gridDb = [-12, -6, 0, 6, 12];
  const gridHz = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000];
  let g = '';
  gridDb.forEach((d) => {
    const y = toY(d).toFixed(1);
    g += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="${d === 0 ? 'rgba(255,255,255,0.28)' : 'rgba(255,255,255,0.08)'}" stroke-dasharray="${d === 0 ? '' : '3 3'}"/>`;
    g += `<text x="${padL - 6}" y="${Number(y) + 4}" text-anchor="end" fill="rgba(255,255,255,0.5)" font-size="10" font-family="monospace">${d > 0 ? '+' : ''}${d}</text>`;
  });
  gridHz.forEach((f) => {
    const x = toX(f).toFixed(1);
    const lbl = f >= 1000 ? `${f / 1000}k` : `${f}`;
    g += `<line x1="${x}" y1="${padT}" x2="${x}" y2="${H - padB}" stroke="rgba(255,255,255,0.07)"/>`;
    g += `<text x="${x}" y="${H - 7}" text-anchor="middle" fill="rgba(255,255,255,0.5)" font-size="10" font-family="monospace">${lbl}</text>`;
  });

  const NIGHT_LOUDNESS_BANDS_UI = [
    { type: 'LSC', freq: 60, gain_db: 4.0, q: 0.65, enabled: true },
    { type: 'PK', freq: 140, gain_db: 1.5, q: 0.8, enabled: true },
    { type: 'HSC', freq: 11000, gain_db: 2.0, q: 0.71, enabled: true },
  ];
  const activeCurves = [];
  if (cfg.enabled && cfg.preset !== 'pure_direct') activeCurves.push(...(cfg.bands || []));
  const loudOn = Boolean(cfg.night_loudness);
  if (loudOn) activeCurves.push(...NIGHT_LOUDNESS_BANDS_UI);
  const curveActive = activeCurves.length > 0;
  const effPreamp = (cfg.enabled ? Number(cfg.preamp_db || 0) : 0) + (loudOn ? -4.5 : 0);

  const pts = [];
  const N = 120;
  for (let i = 0; i <= N; i++) {
    const f = fMin * Math.pow(fMax / fMin, i / N);
    const d = curveActive ? computeBiquadDb(f, activeCurves, effPreamp) : 0;
    pts.push(`${toX(f).toFixed(1)},${toY(d).toFixed(1)}`);
  }
  const poly = pts.join(' ');
  const fillPts = `${padL},${toY(0).toFixed(1)} ${poly} ${W - padR},${toY(0).toFixed(1)}`;
  const strokeColor = curveActive ? '#3b9eff' : '#5ce09e';
  const fillColor = curveActive ? 'rgba(59,158,255,0.18)' : 'rgba(92,224,158,0.10)';
  svg.innerHTML = `${g}<polygon points="${fillPts}" fill="${fillColor}"/><polyline points="${poly}" fill="none" stroke="${strokeColor}" stroke-width="2.4" stroke-linejoin="round"/>`;
}

function renderDspDialogUI() {
  const cfg = state.dspState;
  if (!cfg) return;
  const eng = cfg.engine || {};
  const banner = el('dsp-engine-banner');
  if (banner) {
    banner.className = `dsp-engine-banner ${eng.camilladsp_running ? 'is-active' : eng.camilladsp_installed ? 'is-ready' : 'is-missing'}`;
    banner.textContent = eng.camilladsp_running
      ? t('dsp.engine_active')
      : eng.camilladsp_installed
        ? t('dsp.engine_ready')
        : t('dsp.engine_missing');
  }
  el('dsp-enabled').checked = Boolean(cfg.enabled);
  const loudEl = el('dsp-night-loudness');
  if (loudEl) loudEl.checked = Boolean(cfg.night_loudness);
  const fir = cfg.fir || { enabled: false, active_id: '', files: [] };
  const firEnabledEl = el('dsp-fir-enabled');
  if (firEnabledEl) {
    firEnabledEl.checked = Boolean(fir.enabled);
    firEnabledEl.disabled = !(fir.files && fir.files.length);
  }
  const firList = el('dsp-fir-list');
  if (firList) {
    const files = fir.files || [];
    if (!files.length) {
      firList.innerHTML = `<div class="dsp-fir-empty">${esc(t('dsp.fir_empty'))}</div>`;
    } else {
      firList.innerHTML = files
        .map((f) => {
          const isAct = fir.active_id === f.id;
          const chTxt = Number(f.channels) >= 2 ? t('dsp.fir_stereo') : t('dsp.fir_mono');
          const srTxt = `${(Number(f.sample_rate) / 1000).toFixed(Number(f.sample_rate) % 1000 ? 1 : 0)} kHz`;
          const tapsTxt = `${Number(f.taps || 0).toLocaleString()} tap`;
          return `
            <div class="dsp-fir-item ${isAct && fir.enabled ? 'is-active' : ''}">
              <label class="dsp-fir-radio">
                <input type="radio" name="dsp-fir-active" value="${esc(f.id)}" ${isAct ? 'checked' : ''}>
                <span class="dsp-fir-name">${esc(f.name)}</span>
              </label>
              <span class="tech-badge">${esc(srTxt)}</span>
              <span class="tech-badge">${esc(tapsTxt)}</span>
              <span class="tech-badge">${esc(chTxt)}</span>
              ${f.pi3_warning ? `<span class="dsp-fir-warn" title="${esc(t('dsp.fir_pi3_warn'))}">⚠</span>` : ''}
              <button type="button" class="icon-btn dsp-fir-del" data-fir-del="${esc(f.id)}" title="${esc(t('common.delete'))}" aria-label="${esc(t('common.delete'))}">✕</button>
            </div>`;
        })
        .join('');
      firList.querySelectorAll('input[name="dsp-fir-active"]').forEach((inp) => {
        inp.addEventListener('change', async () => {
          const nextFir = { ...fir, active_id: inp.value, enabled: true };
          const saved = await api.saveDsp({ ...cfg, fir: nextFir }).catch((e) => { toast(e.message); return null; });
          if (saved) {
            state.dspState = saved;
            renderDspDialogUI();
            toast(t('dsp.saved'));
          }
        });
      });
      firList.querySelectorAll('[data-fir-del]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const saved = await api.deleteFirWav(btn.dataset.firDel).catch((e) => { toast(e.message); return null; });
          if (saved) {
            state.dspState = saved;
            renderDspDialogUI();
            toast(t('dsp.fir_deleted'));
          }
        });
      });
    }
  }
  const activeLabels = [];
  if (fir.enabled && fir.active_id) activeLabels.push('FIR');
  if (cfg.night_loudness) activeLabels.push('Loudness');
  if (cfg.enabled && cfg.preset !== 'pure_direct') activeLabels.push(`EQ (${cfg.preset})`);
  el('dsp-mode-label').textContent = activeLabels.length ? activeLabels.join(' + ') : t('dsp.pure_direct');
  el('dsp-preamp').value = String(cfg.preamp_db ?? 0);
  el('dsp-preamp-val').textContent = `${Number(cfg.preamp_db ?? 0) >= 0 ? '+' : ''}${Number(cfg.preamp_db ?? 0).toFixed(1)} dB`;
  syncSliderVars(el('dsp-preamp'));
  const sel = el('dsp-preset-select');
  sel.innerHTML = (cfg.presets || [])
    .map((p) => `<option value="${esc(p.id)}" ${cfg.preset === p.id ? 'selected' : ''}>${esc(p.name)}</option>`)
    .join('') + `<option value="custom" ${cfg.preset === 'custom' ? 'selected' : ''}>Custom</option>`;

  const box = el('dsp-bands-list');
  box.innerHTML = (cfg.bands || [])
    .map(
      (b, idx) => `
      <div class="dsp-band-row" data-band-idx="${idx}">
        <input type="checkbox" data-bf="enabled" ${b.enabled ? 'checked' : ''} aria-label="Band enabled">
        <select class="select" data-bf="type" style="height:30px;padding:0 0.4rem;font-size:0.78rem">
          <option value="PK" ${b.type === 'PK' ? 'selected' : ''}>PK</option>
          <option value="LSC" ${b.type === 'LSC' ? 'selected' : ''}>LSC</option>
          <option value="HSC" ${b.type === 'HSC' ? 'selected' : ''}>HSC</option>
        </select>
        <input type="number" class="input" data-bf="freq" min="20" max="20000" value="${esc(b.freq)}" style="height:30px;padding:0 0.4rem;font-size:0.78rem">
        <input type="range" class="ps-slider" data-bf="gain_db" min="-12" max="12" step="0.5" value="${esc(b.gain_db)}">
        <span class="time-label" data-bf-gain-lbl style="text-align:right">${b.gain_db >= 0 ? '+' : ''}${Number(b.gain_db).toFixed(1)}</span>
        <input type="number" class="input" data-bf="q" min="0.3" max="12" step="0.1" value="${esc(b.q)}" style="height:30px;padding:0 0.4rem;font-size:0.78rem" title="Q">
      </div>`
    )
    .join('');

  box.querySelectorAll('.dsp-band-row').forEach((row) => {
    const idx = Number(row.dataset.bandIdx);
    const band = cfg.bands[idx];
    const slider = row.querySelector('[data-bf="gain_db"]');
    if (slider) syncSliderVars(slider);
    row.addEventListener('input', (ev) => {
      const f = ev.target.dataset.bf;
      if (!f) return;
      if (f === 'enabled') band.enabled = ev.target.checked;
      else if (f === 'type') band.type = ev.target.value;
      else if (f === 'freq') band.freq = Number(ev.target.value) || 1000;
      else if (f === 'q') band.q = Number(ev.target.value) || 1.0;
      else if (f === 'gain_db') {
        band.gain_db = Number(ev.target.value) || 0;
        syncSliderVars(ev.target);
        const lbl = row.querySelector('[data-bf-gain-lbl]');
        if (lbl) lbl.textContent = `${band.gain_db >= 0 ? '+' : ''}${band.gain_db.toFixed(1)}`;
      }
      cfg.preset = 'custom';
      cfg.enabled = true;
      el('dsp-enabled').checked = true;
      renderDspCurveSvg();
    });
  });
  renderDspCurveSvg();
}

async function openDspDialog() {
  const dlg = el('dsp-dialog');
  if (!dlg.open) dlg.showModal();
  const data = await api.getDsp().catch(() => null);
  if (!data) return;
  state.dspState = data;
  renderDspDialogUI();
}

function refreshUiAfterCoverChange(artist, album, file = '') {
  if (
    state.view === 'album-detail' &&
    state.selectedAlbum &&
    state.selectedAlbum.album === album &&
    state.selectedAlbum.artist === artist
  ) {
    const detImg = document.querySelector('.detail-cover');
    if (detImg) detImg.src = coverUrl({ artist, album, file }, false, true);
  }

  const cur = state.player?.track;
  const curArtist = cur ? (cur.album_artist || cur.artist) : '';
  if (cur && state.player?.source !== 'airplay' && cur.album === album && curArtist === artist) {
    const cov = coverUrl(cur, false, true);
    const pbCover = el('pb-cover');
    if (pbCover) {
      pbCover.dataset.src = cov;
      pbCover.src = cov;
    }
    const ambBg = el('ambient-bg');
    if (ambBg) ambBg.style.backgroundImage = `url("${cov}")`;
    zen.updateState(state.player, cov, state.albumMeta, state.artistMeta);
    if (state.view === 'now-playing') renderNowPlaying(true);
  }
}

// --- Metadata Correction / Identify Dialog (Artist & Album) ---
function _applyArtistMetaToDom(artist, meta) {
  if (state.view !== 'artist-detail' || state.selectedArtist !== artist) return;
  const subSlot = document.getElementById('artist-sub-slot');
  if (subSlot) {
    subSlot.textContent = `${meta?.country || ''}${meta?.active_years ? ` • ${meta.active_years}` : ''}`;
  }
  const metaSlot = document.getElementById('artist-meta-slot');
  if (metaSlot) {
    if (meta?.bio) {
      metaSlot.innerHTML = `<article class="info-card" style="margin-bottom:1.25rem"><h3><span>${esc(t('art.bio'))}</span><span class="chip">${esc(meta.bio_source || '')}</span></h3><p>${esc(meta.bio)}</p></article>`;
    } else {
      metaSlot.innerHTML = '';
    }
  }
}

function _applyAlbumMetaToDom(artist, album, meta) {
  if (state.view !== 'album-detail') return;
  if (state.selectedAlbum?.artist !== artist || state.selectedAlbum?.album !== album) return;
  const labelSlot = document.getElementById('album-label-badge-slot');
  if (labelSlot) {
    labelSlot.innerHTML = meta?.label ? `<span class="tech-badge">${esc(meta.label)}</span>` : '';
  }
  const yrSlot = document.getElementById('album-year-slot');
  if (yrSlot && meta?.year) {
    yrSlot.textContent = ` • ${String(meta.year).slice(0, 4)}`;
  }
  const metaSlot = document.getElementById('album-meta-slot');
  if (metaSlot) {
    if (meta?.bio) {
      metaSlot.innerHTML = `<article class="info-card" style="margin-bottom:1.15rem"><h3><span>${esc(t('alb.desc'))}</span><span class="chip">${esc(meta.bio_source || '')}</span></h3><p>${esc(meta.bio)}</p></article>`;
    } else {
      metaSlot.innerHTML = '';
    }
  }
}

async function openMetaEditDialog({ type, artist, album = '' }) {
  const isArtist = type === 'artist';
  const dlg = el('meta-edit-dialog');
  const titleEl = el('meta-edit-title');
  const searchForm = el('meta-search-form');
  const searchInput = el('meta-search-input');
  const searchSubmit = el('meta-search-submit');
  const resultsEl = el('meta-search-results');
  const photoSec = el('meta-photo-section');
  const photoPreview = el('meta-photo-preview');
  const photoUrlForm = el('meta-photo-url-form');
  const photoUrlInput = el('meta-photo-url-input');
  const photoUrlSubmit = el('meta-photo-url-submit');
  const photoUploadBtn = el('meta-photo-upload-btn');
  const photoUploadFile = el('meta-photo-upload-file');
  const photoClearBtn = el('meta-photo-clear-btn');
  const artistFields = el('meta-artist-fields');
  const albumFields = el('meta-album-fields');
  const countryIn = el('meta-country');
  const activeYearsIn = el('meta-active-years');
  const yearIn = el('meta-year');
  const labelIn = el('meta-label');
  const genresIn = el('meta-genres');
  const bioIn = el('meta-bio');
  const bioSrcIn = el('meta-bio-source');
  const mbidIn = el('meta-mbid');
  const resetBtn = el('meta-reset-btn');
  const saveBtn = el('meta-save-btn');
  if (!dlg || !searchInput || !resultsEl) return;

  titleEl.textContent = isArtist
    ? `${t('meta.edit_artist_title')} — ${artist}`
    : `${t('meta.edit_album_title')} — ${album}`;
  searchInput.value = isArtist ? artist : `${artist} ${album}`.trim();
  resultsEl.innerHTML = '';
  photoSec.hidden = !isArtist;
  artistFields.hidden = !isArtist;
  albumFields.hidden = isArtist;
  photoUrlInput.value = '';
  photoUploadFile.value = '';

  const syncPhotoPreview = () => {
    if (!isArtist) return;
    const url = artistImageUrl(artist, false);
    photoPreview.src = url;
    const heroImg = document.querySelector('.artist-hero-avatar');
    if (heroImg && state.view === 'artist-detail' && state.selectedArtist === artist) {
      heroImg.src = url;
    }
  };
  syncPhotoPreview();

  const populateFields = (meta) => {
    countryIn.value = meta?.country || '';
    activeYearsIn.value = meta?.active_years || '';
    yearIn.value = meta?.year || '';
    labelIn.value = meta?.label || '';
    genresIn.value = Array.isArray(meta?.genres) ? meta.genres.join(', ') : '';
    bioIn.value = meta?.bio || '';
    bioSrcIn.value = meta?.bio_source || '';
    mbidIn.value = meta?.mbid || '';
  };

  if (!dlg.open) dlg.showModal();
  populateFields({});
  try {
    const curMeta = isArtist
      ? await api.getArtistMeta(artist)
      : await api.getAlbumMeta(artist, album);
    populateFields(curMeta);
  } catch {}

  let lastCandidates = [];
  let activeReq = 0;

  searchForm.onsubmit = async (ev) => {
    ev.preventDefault();
    const q = searchInput.value.trim();
    if (!q) return;
    const reqId = ++activeReq;
    searchSubmit.disabled = true;
    resultsEl.innerHTML = `<div class="empty-state">${esc(t('meta.searching'))}</div>`;
    try {
      const data = await api.searchMetadata(type, q);
      if (reqId !== activeReq) return;
      lastCandidates = data?.results || [];
      if (!lastCandidates.length) {
        resultsEl.innerHTML = `<div class="empty-state">${esc(t('meta.search_empty'))}</div>`;
        return;
      }
      resultsEl.innerHTML = `
        <div class="meta-candidate-list">
          ${lastCandidates.map((c, idx) => `
            <div class="meta-candidate-card">
              <div class="meta-candidate-main">
                <div style="display:flex;align-items:center;gap:0.4rem;flex-wrap:wrap;margin-bottom:0.2rem">
                  <span class="cover-pick-chip">${esc(c.source)}</span>
                  <strong>${esc(c.title)}</strong>
                </div>
                ${c.snippet ? `<div class="meta-candidate-snippet">${esc(c.snippet)}</div>` : ''}
              </div>
              <button type="button" class="btn btn-primary" data-meta-pick="${idx}">${esc(t('meta.pick_btn'))}</button>
            </div>
          `).join('')}
        </div>
      `;
    } catch (err) {
      if (reqId !== activeReq) return;
      resultsEl.innerHTML = `<div class="empty-state">${esc(t('common.error', { msg: err.message }))}</div>`;
    } finally {
      if (reqId === activeReq) searchSubmit.disabled = false;
    }
  };

  resultsEl.onclick = async (ev) => {
    const btn = ev.target.closest('[data-meta-pick]');
    if (!btn) return;
    const cand = lastCandidates[Number(btn.dataset.metaPick)];
    if (!cand) return;
    btn.disabled = true;
    try {
      const resolved = await api.resolveMetadata({
        type,
        source: cand.source,
        lang: cand.lang,
        title: cand.title,
        mbid: cand.mbid,
      });
      if (resolved.bio) bioIn.value = resolved.bio;
      if (resolved.bio_source) bioSrcIn.value = resolved.bio_source;
      if (resolved.mbid) mbidIn.value = resolved.mbid;
      if (isArtist) {
        if (resolved.country || cand.country) countryIn.value = resolved.country || cand.country;
        if (resolved.active_years || cand.active_years) activeYearsIn.value = resolved.active_years || cand.active_years;
        if (resolved.thumbnail && !photoUrlInput.value) {
          photoUrlInput.value = resolved.thumbnail;
        }
      } else {
        if (resolved.year || cand.year) yearIn.value = resolved.year || cand.year;
        if (resolved.label) labelIn.value = resolved.label;
        if (Array.isArray(resolved.genres) && resolved.genres.length) {
          genresIn.value = resolved.genres.join(', ');
        }
      }
      toast(t('meta.applied_candidate', { title: cand.title }));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      btn.disabled = false;
    }
  };

  photoUrlForm.onsubmit = async (ev) => {
    ev.preventDefault();
    const rawUrl = photoUrlInput.value.trim();
    if (!rawUrl || !isArtist) return;
    photoUrlSubmit.disabled = true;
    try {
      await api.setArtistImageFromUrl(artist, rawUrl);
      bumpCoverVersion();
      syncPhotoPreview();
      photoUrlInput.value = '';
      toast(t('toast.cover_updated', { src: 'URL' }));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      photoUrlSubmit.disabled = false;
    }
  };

  photoUploadBtn.onclick = () => photoUploadFile.click();
  photoUploadFile.onchange = async () => {
    const f = photoUploadFile.files?.[0];
    if (!f || !isArtist) return;
    photoUploadBtn.disabled = true;
    try {
      await api.uploadArtistImage(artist, f);
      bumpCoverVersion();
      syncPhotoPreview();
      toast(t('bk.cover_set_ok', { name: f.name }));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      photoUploadBtn.disabled = false;
      photoUploadFile.value = '';
    }
  };

  photoClearBtn.onclick = async () => {
    if (!isArtist) return;
    photoClearBtn.disabled = true;
    try {
      await api.clearArtistImage(artist);
      bumpCoverVersion();
      syncPhotoPreview();
      toast(t('meta.photo_cleared'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      photoClearBtn.disabled = false;
    }
  };

  saveBtn.onclick = async () => {
    saveBtn.disabled = true;
    try {
      if (isArtist) {
        const res = await api.saveArtistMeta({
          artist,
          country: countryIn.value.trim(),
          active_years: activeYearsIn.value.trim(),
          bio: bioIn.value.trim(),
          bio_source: bioSrcIn.value.trim(),
          mbid: mbidIn.value.trim(),
        });
        _applyArtistMetaToDom(artist, res.metadata);
        if (state.player?.track && (state.player.track.album_artist || state.player.track.artist) === artist) {
          state.artistMeta = res.metadata;
        }
      } else {
        const res = await api.saveAlbumMeta({
          artist,
          album,
          year: yearIn.value.trim(),
          label: labelIn.value.trim(),
          genres: genresIn.value.split(',').map((g) => g.trim()).filter(Boolean),
          bio: bioIn.value.trim(),
          bio_source: bioSrcIn.value.trim(),
          mbid: mbidIn.value.trim(),
        });
        _applyAlbumMetaToDom(artist, album, res.metadata);
        if (state.player?.track && state.player.track.album === album) {
          state.albumMeta = res.metadata;
        }
      }
      toast(t('meta.saved'));
      if (dlg.open) dlg.close();
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      saveBtn.disabled = false;
    }
  };

  resetBtn.onclick = async () => {
    resetBtn.disabled = true;
    try {
      if (isArtist) {
        const res = await api.saveArtistMeta({ artist, reset: true });
        populateFields(res.metadata);
        _applyArtistMetaToDom(artist, res.metadata);
        bumpCoverVersion();
        syncPhotoPreview();
      } else {
        const res = await api.saveAlbumMeta({ artist, album, reset: true });
        populateFields(res.metadata);
        _applyAlbumMetaToDom(artist, album, res.metadata);
      }
      toast(t('meta.reset_ok'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      resetBtn.disabled = false;
    }
  };
}

// --- Online Cover Art Search & Picker Dialog ---
function _coverGoogleImagesUrl(query) {
  const q = `${query || ''} album cover`.trim();
  return `https://www.google.com/search?tbm=isch&q=${encodeURIComponent(q)}`;
}

async function openCoverSearchDialog(artist, album, file = '') {
  const dlg = el('cover-search-dialog');
  const titleEl = el('cover-search-title');
  const inputEl = el('cover-search-input');
  const submitBtn = el('cover-search-submit');
  const searchForm = el('cover-search-form');
  const googleLink = el('cover-search-google');
  const urlForm = el('cover-url-form');
  const urlInput = el('cover-url-input');
  const urlSubmit = el('cover-url-submit');
  const uploadBtn = el('cover-upload-btn');
  const uploadInput = el('cover-upload-file');
  const resultsEl = el('cover-search-results');

  if (!dlg || !inputEl || !resultsEl) return;

  titleEl.textContent = `${t('cov.search_title')} — ${album}`;
  const initialQuery = `${artist} ${album}`.trim();
  inputEl.value = initialQuery;
  urlInput.value = '';
  uploadInput.value = '';
  googleLink.href = _coverGoogleImagesUrl(initialQuery);
  resultsEl.innerHTML = '';

  let activeReqId = 0;

  const updateGoogleLink = () => {
    googleLink.href = _coverGoogleImagesUrl(inputEl.value.trim() || initialQuery);
  };

  const runSearch = async () => {
    const q = inputEl.value.trim();
    updateGoogleLink();
    if (!q) return;
    const reqId = ++activeReqId;
    submitBtn.disabled = true;
    resultsEl.innerHTML = `<div class="empty-state">${esc(t('cov.searching'))}</div>`;
    try {
      const data = await api.searchCovers(q, artist, album);
      if (reqId !== activeReqId) return;
      const items = data?.results || [];
      if (!items.length) {
        resultsEl.innerHTML = `<div class="empty-state">${esc(t('cov.search_empty'))}</div>`;
        return;
      }
      resultsEl.innerHTML = `
        <div class="cover-pick-grid">
          ${items.map((it) => `
            <div class="cover-pick-card">
              <div class="cover-pick-thumb">
                <img src="${esc(it.thumb_url || it.url)}" alt="${esc(it.title || album)}" loading="lazy" referrerpolicy="no-referrer">
              </div>
              <div class="cover-pick-title" title="${esc(it.title || '')}">${esc(it.title || album)}</div>
              <div class="cover-pick-meta">
                ${it.source ? `<span class="cover-pick-chip">${esc(it.source)}</span>` : ''}
                ${it.size ? `<span class="cover-pick-chip muted">${esc(it.size)}</span>` : ''}
              </div>
              <button type="button" class="btn booklet-set-cover-btn" data-pick-cover-url="${esc(it.url)}" data-pick-cover-src="${esc(it.source || '')}">${esc(t('bk.set_cover'))}</button>
            </div>
          `).join('')}
        </div>
      `;
    } catch (err) {
      if (reqId !== activeReqId) return;
      resultsEl.innerHTML = `<div class="empty-state">${esc(t('common.error', { msg: err.message }))}</div>`;
    } finally {
      if (reqId === activeReqId) submitBtn.disabled = false;
    }
  };

  inputEl.oninput = updateGoogleLink;

  searchForm.onsubmit = (ev) => {
    ev.preventDefault();
    runSearch();
  };

  resultsEl.onclick = async (ev) => {
    const btn = ev.target.closest('[data-pick-cover-url]');
    if (!btn) return;
    const imgUrl = btn.dataset.pickCoverUrl;
    const srcLabel = btn.dataset.pickCoverSrc || 'Internet';
    btn.disabled = true;
    try {
      await api.setCoverFromUrl(artist, album, imgUrl);
      bumpCoverVersion();
      refreshUiAfterCoverChange(artist, album, file);
      toast(t('toast.cover_updated', { src: srcLabel }));
      if (dlg.open) dlg.close();
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
      btn.disabled = false;
    }
  };

  urlForm.onsubmit = async (ev) => {
    ev.preventDefault();
    const rawUrl = urlInput.value.trim();
    if (!rawUrl) return;
    urlSubmit.disabled = true;
    try {
      await api.setCoverFromUrl(artist, album, rawUrl);
      bumpCoverVersion();
      refreshUiAfterCoverChange(artist, album, file);
      toast(t('toast.cover_updated', { src: 'URL' }));
      if (dlg.open) dlg.close();
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      urlSubmit.disabled = false;
    }
  };

  uploadBtn.onclick = () => uploadInput.click();
  uploadInput.onchange = async () => {
    const pickedFile = uploadInput.files?.[0];
    if (!pickedFile) return;
    uploadBtn.disabled = true;
    try {
      await api.uploadAlbumCover(artist, album, pickedFile);
      bumpCoverVersion();
      refreshUiAfterCoverChange(artist, album, file);
      toast(t('bk.cover_set_ok', { name: pickedFile.name }));
      if (dlg.open) dlg.close();
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      uploadBtn.disabled = false;
      uploadInput.value = '';
    }
  };

  if (!dlg.open) dlg.showModal();
  runSearch();
}

// --- Digital Booklet & Artwork Scans Dialog ---
async function openBookletDialog(artist, album, file = '') {
  const dlg = el('booklet-dialog');
  const body = el('booklet-dialog-body');
  el('booklet-dialog-title').textContent = `${t('bk.title')} — ${album}`;
  body.innerHTML = `<div class="empty-state">${esc(t('tr.loading'))}</div>`;
  if (!dlg.open) dlg.showModal();
  const res = await api.getAlbumExtras(artist, album, file).catch(() => ({ pdfs: [], images: [] }));
  const pdfs = res.pdfs || [];
  const imgs = res.images || [];
  if (!pdfs.length && !imgs.length) {
    body.innerHTML = `<div class="empty-state">${esc(t('bk.empty'))}</div>`;
    return;
  }
  body.innerHTML = `
    ${pdfs.length ? `
      <section>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem">
          <h3 style="margin:0;font-size:0.95rem">${esc(t('bk.pdfs'))}</h3>
          <a class="chip" href="${esc(pdfs[0].url)}" target="_blank" rel="noopener noreferrer">${esc(t('bk.open_tab'))}</a>
        </div>
        <iframe class="booklet-frame" src="${esc(pdfs[0].url)}" title="${esc(pdfs[0].name)}"></iframe>
      </section>
    ` : ''}
    ${imgs.length ? `
      <section>
        <h3 style="margin:0 0 0.55rem;font-size:0.95rem">${esc(t('bk.scans'))}</h3>
        <div class="booklet-gallery">
          ${imgs.map((im) => `
            <div class="booklet-img-card">
              <a class="booklet-img-link" href="${esc(im.url)}" target="_blank" rel="noopener noreferrer">
                <img src="${esc(im.url)}" alt="${esc(im.name)}" loading="lazy">
                <span style="font-size:0.78rem;color:var(--text-muted);text-overflow:ellipsis;overflow:hidden;white-space:nowrap">${esc(im.name)}</span>
              </a>
              <button type="button" class="btn booklet-set-cover-btn" data-set-cover-token="${esc(im.token)}" data-set-cover-name="${esc(im.name)}">${esc(t('bk.set_cover'))}</button>
            </div>
          `).join('')}
        </div>
      </section>
    ` : ''}
  `;

  body.onclick = async (ev) => {
    const btn = ev.target.closest('[data-set-cover-token]');
    if (!btn) return;
    const token = btn.dataset.setCoverToken;
    const name = btn.dataset.setCoverName || '';
    btn.disabled = true;
    try {
      await api.setCoverFromExtra(artist, album, token);
      bumpCoverVersion();
      toast(t('bk.cover_set_ok', { name }));

      body.querySelectorAll('[data-set-cover-token]').forEach((b) => {
        b.classList.remove('btn-primary');
        b.textContent = t('bk.set_cover');
        b.disabled = false;
      });
      btn.classList.add('btn-primary');
      btn.textContent = `✓ ${t('bk.set_cover')}`;

      refreshUiAfterCoverChange(artist, album, file);
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
      btn.disabled = false;
    }
  };
}

// --- Library Health Dialog ---
function handleHealthJobUpdate(job) {
  state.healthJob = job;
  if (el('health-dialog')?.open) {
    renderHealthDialog(job);
  }
}

function renderHealthDialog(job) {
  const j = job || {};
  el('hlth-stat-flac').textContent = String(j.flac_checked ?? 0);
  el('hlth-stat-err').textContent = String(j.flac_errors ?? 0);
  el('hlth-stat-tags').textContent = String(j.missing_tags ?? 0);
  el('hlth-stat-dup').textContent = String(j.duplicates ?? 0);
  const running = Boolean(j.running);
  el('btn-health-start').hidden = running;
  el('btn-health-cancel').hidden = !running;
  const wrap = el('health-progress-wrap');
  wrap.hidden = !(running || j.total > 0);
  const bar = el('health-progress-bar');
  bar.max = Math.max(1, j.total || 1);
  bar.value = j.processed || 0;
  el('health-progress-count').textContent = `${j.processed || 0} / ${j.total || 0}`;
  el('health-current').textContent = j.current_file || '';
  const list = el('health-issues-list');
  const issues = j.issues || [];
  if (!issues.length) {
    list.innerHTML = j.finished_at
      ? `<div class="empty-state">${esc(t('hlth.all_clean'))}</div>`
      : '';
    return;
  }
  list.innerHTML = issues
    .map(
      (iss) => `
      <div class="list-row" style="background:var(--bg-elevated);border-color:var(--border)">
        <span class="chip">${esc(iss.severity.toUpperCase())}</span>
        <div class="row-main">
          <div class="row-title">${esc(iss.message)}</div>
          <div class="row-sub">${esc(iss.file)}</div>
        </div>
      </div>`
    )
    .join('');
}

async function openHealthDialog() {
  const dlg = el('health-dialog');
  if (!dlg.open) dlg.showModal();
  const st = await api.getHealthStatus().catch(() => null);
  renderHealthDialog(st);
}

// --- Keyboard Shortcuts Dialog & Global Handlers ---
function openShortcutsDialog() {
  const dlg = el('shortcuts-dialog');
  const body = el('shortcuts-dialog-body');
  const rows = [
    ['Space', t('kbd.play_pause')],
    ['← / →', t('kbd.seek')],
    ['N / P', t('kbd.next_prev')],
    ['Z', t('kbd.zen')],
    ['L', t('kbd.lyrics')],
    ['I', t('kbd.info')],
    ['/', t('kbd.search')],
    ['?', t('kbd.help')],
  ];
  body.innerHTML = rows
    .map(([k, label]) => `<div class="shortcut-row"><span>${esc(label)}</span><span class="kbd">${esc(k)}</span></div>`)
    .join('');
  if (!dlg.open) dlg.showModal();
}

function bindKeyboardShortcuts() {
  document.addEventListener('keydown', (ev) => {
    const tag = (ev.target?.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || ev.target?.isContentEditable) return;
    if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
    if (document.querySelector('dialog[open]') && ev.key !== 'Escape') return;

    const k = ev.key;
    if (k === ' ') {
      ev.preventDefault();
      api.playerAction('toggle').catch(() => {});
    } else if (k === 'ArrowRight') {
      ev.preventDefault();
      api.playerAction('seek', { position: sync.getElapsed() + 10 }).catch(() => {});
    } else if (k === 'ArrowLeft') {
      ev.preventDefault();
      api.playerAction('seek', { position: Math.max(0, sync.getElapsed() - 10) }).catch(() => {});
    } else if (k === 'n' || k === 'N') {
      api.playerAction('next').catch(() => {});
    } else if (k === 'p' || k === 'P') {
      api.playerAction('previous').catch(() => {});
    } else if (k === 'z' || k === 'Z') {
      zen.isOpen() ? zen.close() : zen.open();
    } else if (k === 'l' || k === 'L') {
      if (window.innerWidth <= 1120) openLyricsDialog();
      else switchSideTab('lyrics');
    } else if (k === 'i' || k === 'I') {
      if (window.innerWidth <= 1120 && state.player?.track) openTrackInfoDialog(state.player.track);
      else switchSideTab('info');
    } else if (k === '/') {
      ev.preventDefault();
      setView('search');
      setTimeout(() => document.getElementById('global-search')?.focus(), 80);
    } else if (k === '?') {
      ev.preventDefault();
      openShortcutsDialog();
    }
  });
}

// --- Bootstrap ---
function init() {
  applyStaticI18n(document);
  installDialogClosedByFallback();
  applyTheme(state.theme, false);
  bindCrossTabThemeListener((next) => {
    state.theme = next;
    syncThemeControls();
  });

  // Navigation buttons
  document.querySelectorAll('[data-view]').forEach((btn) => {
    btn.addEventListener('click', () => setView(btn.dataset.view));
  });
  el('pb-now-btn').addEventListener('click', () => setView('now-playing'));

  // Sidepanel tabs
  document.querySelectorAll('[data-side-tab]').forEach((btn) => {
    btn.addEventListener('click', () => switchSideTab(btn.dataset.sideTab));
  });

  // Transport controls (optimistic UI feedback)
  el('btn-toggle').addEventListener('click', () => {
    const willPlay = state.player?.state !== 'play';
    el('icon-play')?.toggleAttribute('hidden', willPlay);
    el('icon-pause')?.toggleAttribute('hidden', !willPlay);
    document.querySelector('.np-hero')?.classList.toggle('is-playing', willPlay);
    api.playerAction('toggle').catch((e) => toast(e.message));
  });
  el('btn-prev').addEventListener('click', () => api.playerAction('previous').catch((e) => toast(e.message)));
  el('btn-next').addEventListener('click', () => api.playerAction('next').catch((e) => toast(e.message)));
  el('btn-random').addEventListener('click', () => {
    el('btn-random').classList.toggle('active');
    api.playerAction('random').catch((e) => toast(e.message));
  });
  el('btn-repeat').addEventListener('click', () => {
    el('btn-repeat').classList.toggle('active');
    api.playerAction('repeat').catch((e) => toast(e.message));
  });
  el('btn-fav').addEventListener('click', () => toggleCurrentFav());

  // Sliders (throttled volume updates)
  bindSeekSlider(el('pb-seek'));
  const volSlider = el('pb-volume');
  syncSliderVars(volSlider);
  let volTimer = null;
  let lastVolSentAt = 0;
  const sendVol = () => {
    lastVolSentAt = performance.now();
    api.playerAction('volume', { volume: Number(volSlider.value) }).catch(() => {});
  };
  volSlider.addEventListener('input', () => {
    syncSliderVars(volSlider);
    const wait = 90 - (performance.now() - lastVolSentAt);
    if (wait <= 0) {
      clearTimeout(volTimer);
      sendVol();
    } else {
      clearTimeout(volTimer);
      volTimer = setTimeout(sendVol, wait);
    }
  });
  volSlider.addEventListener('change', () => {
    clearTimeout(volTimer);
    sendVol();
  });

  // Theme dialog wiring
  el('open-theme-btn').addEventListener('click', openThemeDialog);
  el('topbar-theme-btn').addEventListener('click', openThemeDialog);
  document.querySelectorAll('[data-pick-theme]').forEach((b) => {
    b.addEventListener('click', () => {
      const pick = normalizeThemeId(b.dataset.pickTheme);
      const defaults = THEME_DEFAULTS_MAP[pick] || {};
      updateTheme({ theme: pick, ...defaults });
    });
  });
  el('th-scheme').addEventListener('change', (e) => updateTheme({ color_scheme: e.target.value }));
  el('th-accent').addEventListener('input', (e) => updateTheme({ accent: e.target.value }));
  el('th-blur').addEventListener('input', (e) => {
    syncSliderVars(e.target);
    el('th-blur-out').textContent = e.target.value;
    updateTheme({ blur_strength: Number(e.target.value) });
  });
  el('th-radius').addEventListener('input', (e) => {
    syncSliderVars(e.target);
    el('th-radius-out').textContent = e.target.value;
    updateTheme({ radius: Number(e.target.value) });
  });
  el('th-density').addEventListener('change', (e) => updateTheme({ density: e.target.value }));
  el('th-badges').addEventListener('change', (e) => updateTheme({ show_tech_badges: e.target.checked }));
  el('th-vu').addEventListener('change', (e) => updateTheme({ show_vu: e.target.checked }));

  // Per-theme custom wallpaper wiring
  el('th-bg-upload-btn').addEventListener('click', () => el('th-bg-file').click());
  el('th-bg-file').addEventListener('change', async (ev) => {
    const file = ev.target.files?.[0];
    ev.target.value = '';
    if (!file) return;
    try {
      const res = await api.uploadThemeBackground(state.theme.theme, file);
      state.theme = applyTheme({ ...state.theme, backgrounds: res.backgrounds }, true);
      syncThemeControls();
      toast(t('toast.bg_saved'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('th-bg-remove-btn').addEventListener('click', async () => {
    try {
      const res = await api.deleteThemeBackground(state.theme.theme);
      state.theme = applyTheme({ ...state.theme, backgrounds: res.backgrounds }, true);
      syncThemeControls();
      toast(t('toast.bg_deleted'));
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('th-bg-opacity').addEventListener('input', (e) => {
    syncSliderVars(e.target);
    el('th-bg-opacity-out').textContent = e.target.value;
    updateTheme({ bg_opacity: Number(e.target.value) });
  });
  el('th-bg-blur').addEventListener('input', (e) => {
    syncSliderVars(e.target);
    el('th-bg-blur-out').textContent = e.target.value;
    updateTheme({ bg_blur: Number(e.target.value) });
  });

  el('th-reset-btn').addEventListener('click', () => updateTheme({ ...DEFAULT_THEME, backgrounds: state.theme.backgrounds || {} }));
  el('th-preset-save').addEventListener('click', async () => {
    const name = el('th-preset-name').value.trim();
    if (!name) return;
    await api.saveTheme(name, state.theme);
    el('th-preset-name').value = '';
    toast(t('toast.preset_saved', { name }));
    const res = await api.getThemes();
    state.customThemes = res.themes || [];
    renderCustomThemes();
  });

  // Settings & NAS dialog wiring
  el('open-settings-btn').addEventListener('click', openSettingsDialog);
  el('topbar-settings-btn').addEventListener('click', openSettingsDialog);
  el('mob-settings-btn')?.addEventListener('click', openSettingsDialog);
  el('set-language')?.addEventListener('change', (e) => applyLanguageChange(e.target.value, true));
  el('set-fixed-vol').addEventListener('change', (e) =>
    api.saveSettings({ bit_perfect_fixed_volume: e.target.checked }).then(() => toast(t('toast.vol_updated')))
  );
  el('btn-audio-reboot-now')?.addEventListener('click', async () => {
    const res = await api.reboot();
    if (res?.message) toast(res.message);
  });
  el('btn-apply-audio-output')?.addEventListener('click', async () => {
    const profile = el('set-audio-profile')?.value || 'allo-digione';
    const alsa_device = el('set-audio-alsa')?.value || '';
    const statusEl = el('set-audio-status');
    const rebootBtn = el('btn-audio-reboot-now');
    const applyBtn = el('btn-apply-audio-output');
    if (applyBtn) applyBtn.disabled = true;
    try {
      const res = await api.applyAudioOutput({ profile, alsa_device });
      if (res?.profile?.short_name && el('brand-sub-device')) {
        el('brand-sub-device').textContent = res.profile.short_name;
      }
      if (statusEl) {
        statusEl.hidden = false;
        statusEl.textContent = res?.reboot_required
          ? t('set.audio_reboot_hint')
          : (res?.message || t('set.audio_applied', { name: res?.profile?.name || profile }));
      }
      if (rebootBtn) rebootBtn.hidden = !Boolean(res?.reboot_required);
      toast(res?.message || t('set.audio_applied', { name: res?.profile?.name || profile }));
      const sys = await api.getSystemInfo().catch(() => null);
      if (sys?.alsa?.driver && el('sys-info-grid')) {
        const upH = Math.floor((sys.uptime_sec || 0) / 3600);
        const upM = Math.floor(((sys.uptime_sec || 0) % 3600) / 60);
        const pwr = sys.power || {};
        const pwrCls = pwr.status === 'critical' ? 'power-crit' : (pwr.status === 'warn' ? 'power-warn' : 'power-ok');
        el('sys-info-grid').innerHTML = `
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_alsa'))}</div><div class="kv-val">${esc(sys.alsa?.driver || '—')}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_rate'))}</div><div class="kv-val">${esc(sys.alsa?.active_rate || t('set.sys_idle'))}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_temp'))}</div><div class="kv-val">${sys.cpu_temp_c != null ? `${sys.cpu_temp_c} °C` : 'Demo'}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_mem'))}</div><div class="kv-val">${sys.memory?.total_mb ? `${sys.memory.used_mb} / ${sys.memory.total_mb} MB` : 'Demo'}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_uptime'))}</div><div class="kv-val">${sys.uptime_sec ? `${upH}h ${upM}m` : 'Demo'}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_power'))}</div><div class="kv-val ${pwrCls}" style="font-size:0.78rem">${esc(pwr.label || '—')}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_net'))}</div><div class="kv-val" style="font-size:0.78rem">${esc(sys.network?.label || '—')}</div></div>
          <div class="kv-box"><div class="kv-label">${esc(t('set.sys_hw'))}</div><div class="kv-val" style="font-size:0.78rem">${esc(sys.hostname)}</div></div>
        `;
      }
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    } finally {
      if (applyBtn) applyBtn.disabled = false;
    }
  });
  el('set-airplay-mode').addEventListener('change', (e) =>
    api.saveSettings({ airplay_mode: e.target.value }).then(() => toast(t('toast.airplay_saved')))
  );
  el('btn-rescan').addEventListener('click', async () => {
    state.albumsCache = null;
    state.artistsCache = null;
    await api.rescan();
    toast(t('toast.rescan_started'));
  });
  el('btn-open-covers-settings').addEventListener('click', () => {
    el('settings-dialog').close();
    openCoversDialog();
  });
  el('btn-start-cover-fetch').addEventListener('click', async () => {
    try {
      state.lastCoverHits = 0;
      const job = await api.startFetchMissingCovers();
      state.coverJob = job;
      renderCoversDialog(state.coverScan, job);
      toast(t('toast.covers_started'));
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('btn-cancel-cover-fetch').addEventListener('click', async () => {
    try {
      const job = await api.cancelFetchMissingCovers();
      state.coverJob = job;
      renderCoversDialog(state.coverScan, job);
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('btn-rescan-missing').addEventListener('click', () => openCoversDialog());
  el('set-auto-split-cue').addEventListener('change', (e) =>
    api.saveSettings({ auto_split_cue: e.target.checked }).then(() => toast(t('toast.cue_auto_updated')))
  );
  el('btn-open-cue-settings').addEventListener('click', () => {
    el('settings-dialog').close();
    openCueDialog('');
  });
  el('cue-delete-orig').addEventListener('change', (e) =>
    api.saveSettings({ cue_delete_original: e.target.checked }).catch(() => {})
  );
  el('btn-start-cue-split').addEventListener('click', async () => {
    try {
      const albums = state.cueScan?.albums || [];
      const payload = { delete_original: el('cue-delete-orig').checked };
      if (albums.length) payload.folders = albums.map((a) => a.folder);
      const job = await api.startCueSplit(payload);
      state.cueJob = job;
      renderCueDialog(state.cueScan, job);
      toast(t('toast.cue_started'));
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('btn-cancel-cue-split').addEventListener('click', async () => {
    try {
      const job = await api.cancelCueSplit();
      state.cueJob = job;
      renderCueDialog(state.cueScan, job);
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('btn-rescan-cue').addEventListener('click', () => openCueDialog(state.cueScopeSubpath, true));
  el('btn-scan-full-cue')?.addEventListener('click', () => openCueDialog('', true));
  el('btn-cancel-cue-scan')?.addEventListener('click', async () => {
    try {
      const scan = await api.cancelCueScan();
      handleCueScanUpdate(scan);
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('cue-dialog')?.addEventListener('close', () => _stopCueScanPoll());
  el('btn-zen-mode').addEventListener('click', () => zen.open());
  el('zen-back-btn').addEventListener('click', () => zen.close());
  el('zen-open-album')?.addEventListener('click', () => {
    openAlbumForTrack(state.player?.track || state.player?.last_track || state.lastPlayedTrack);
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && zen.isOpen() && !document.querySelector('dialog[open]')) {
      zen.close();
    }
  });
  el('topbar-timers-btn').addEventListener('click', openTimersDialog);
  el('open-timers-btn').addEventListener('click', openTimersDialog);
  document.querySelectorAll('[data-sleep-min]').forEach((b) => {
    b.addEventListener('click', async () => {
      const min = Number(b.dataset.sleepMin);
      try {
        await api.setSleep({ minutes: min });
        toast(t('toast.sleep_set', { min }));
      } catch (err) {
        toast(`Hiba: ${err.message}`);
      }
    });
  });
  el('sleep-custom-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const min = Number(el('sleep-custom-min').value);
    if (!min || min < 1) return;
    try {
      await api.setSleep({ minutes: min });
      toast(`Alvásidőzítő beállítva: ${min} perc`);
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('sleep-extend-btn').addEventListener('click', async () => {
    try {
      await api.setSleep({ extend_minutes: 15 });
      toast(t('toast.sleep_extended'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('sleep-cancel-btn').addEventListener('click', async () => {
    try {
      await api.cancelSleep();
      toast(t('toast.sleep_cancelled'));
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('alarm-source-type').addEventListener('change', (ev) => {
    if (state.editingAlarmFallback && ev.target.value !== state.editingAlarmFallback.source_type) {
      state.editingAlarmFallback = null;
    }
    populateAlarmSourceSelect(ev.target.value);
  });
  el('alarm-cancel-edit-btn').addEventListener('click', () => {
    resetAlarmForm();
  });
  el('timers-dialog').addEventListener('close', () => {
    if (state.editingAlarmId) resetAlarmForm();
  });
  {
    const srcInput = el('alarm-source-input');
    const srcVal = el('alarm-source-value');
    const srcClear = el('alarm-source-clear');
    const srcList = el('alarm-source-listbox');
    const srcCombo = el('alarm-source-combobox');
    const timersDlg = el('timers-dialog');

    srcInput.addEventListener('input', () => {
      srcVal.value = '';
      srcClear.hidden = !srcInput.value;
      renderAlarmComboboxList(true, false);
    });
    srcInput.addEventListener('focus', () => {
      renderAlarmComboboxList(true, srcVal.value !== '');
    });
    srcInput.addEventListener('click', () => {
      if (!alarmComboState.open) {
        renderAlarmComboboxList(true, srcVal.value !== '');
      }
    });
    srcInput.addEventListener('keydown', (ev) => {
      const shownLen = Math.min(alarmComboState.matches.length, ALARM_COMBO_MAX_SHOWN);
      if (ev.key === 'ArrowDown') {
        ev.preventDefault();
        if (!alarmComboState.open) {
          renderAlarmComboboxList(true, srcVal.value !== '');
          return;
        }
        if (shownLen > 0) {
          alarmComboState.activeIdx = (alarmComboState.activeIdx + 1) % shownLen;
          updateAlarmComboboxActiveOption(true);
        }
      } else if (ev.key === 'ArrowUp') {
        ev.preventDefault();
        if (!alarmComboState.open) {
          renderAlarmComboboxList(true, srcVal.value !== '');
          return;
        }
        if (shownLen > 0) {
          alarmComboState.activeIdx = (alarmComboState.activeIdx - 1 + shownLen) % shownLen;
          updateAlarmComboboxActiveOption(true);
        }
      } else if (ev.key === 'Enter') {
        if (alarmComboState.open && alarmComboState.activeIdx >= 0 && alarmComboState.activeIdx < shownLen) {
          ev.preventDefault();
          selectAlarmSourceItem(alarmComboState.matches[alarmComboState.activeIdx]);
        }
      } else if (ev.key === 'Escape') {
        if (alarmComboState.open) {
          ev.preventDefault();
          ev.stopPropagation();
          closeAlarmCombobox();
        }
      }
    });
    srcList.addEventListener('pointerdown', (ev) => {
      if (ev.target.closest('.alarm-opt')) {
        ev.preventDefault();
      }
    });
    srcList.addEventListener('click', (ev) => {
      const btn = ev.target.closest('.alarm-opt');
      if (!btn) return;
      const idx = Number(btn.dataset.optIdx);
      const item = alarmComboState.matches[idx];
      if (item) selectAlarmSourceItem(item);
    });
    srcClear.addEventListener('click', () => {
      srcInput.value = '';
      srcVal.value = '';
      srcClear.hidden = true;
      srcInput.focus();
      renderAlarmComboboxList(true, true);
    });
    timersDlg.addEventListener('click', (ev) => {
      if (alarmComboState.open && !srcCombo.contains(ev.target)) {
        closeAlarmCombobox();
      }
    });
  }
  el('alarm-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const time_hhmm = el('alarm-time').value;
    const days = daysFromRepeatKey(el('alarm-repeat').value);
    const source_type = el('alarm-source-type').value;
    let selVal = el('alarm-source-value').value;
    if (selVal === '') {
      const q = el('alarm-source-input').value.trim();
      if (q) {
        const matches = filterAlarmSourceItems(q);
        if (matches.length === 1) {
          selectAlarmSourceItem(matches[0]);
          selVal = matches[0].value;
        }
      }
    }
    if (!time_hhmm || selVal === '') {
      toast(t('toast.alarm_no_source'));
      el('alarm-source-input').focus();
      return;
    }
    const payload = {
      time_hhmm,
      days,
      source_type,
      source_artist: '',
      source_album: '',
      source_playlist_id: '',
      source_radio_url: '',
      source_label: '',
    };
    if (selVal === '__keep__' && state.editingAlarmFallback && state.editingAlarmFallback.source_type === source_type) {
      payload.source_artist = state.editingAlarmFallback.source_artist;
      payload.source_album = state.editingAlarmFallback.source_album;
      payload.source_playlist_id = state.editingAlarmFallback.source_playlist_id;
      payload.source_radio_url = state.editingAlarmFallback.source_radio_url;
      payload.source_label = state.editingAlarmFallback.source_label;
    } else if (source_type === 'album') {
      const a = state.timerSourceAlbums[Number(selVal)];
      if (!a) return;
      payload.source_artist = a.artist;
      payload.source_album = a.album;
      payload.source_label = `${a.artist} — ${a.album}`;
    } else if (source_type === 'playlist') {
      const p = state.timerSourcePlaylists.find((x) => x.id === selVal);
      if (!p) return;
      payload.source_playlist_id = p.id;
      payload.source_label = p.name;
    } else if (source_type === 'radio') {
      const r = state.timerSourceRadios[Number(selVal)];
      if (!r) return;
      payload.source_radio_url = r.url;
      payload.source_label = r.name;
    }
    try {
      if (state.editingAlarmId) {
        await api.updateAlarm(state.editingAlarmId, payload);
        toast(t('toast.alarm_updated', { time: time_hhmm, label: payload.source_label }));
        resetAlarmForm();
      } else {
        await api.createAlarm(payload);
        toast(t('toast.alarm_set', { time: time_hhmm, label: payload.source_label }));
        el('alarm-source-input').value = '';
        el('alarm-source-value').value = '';
        el('alarm-source-clear').hidden = true;
        closeAlarmCombobox();
      }
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });

  el('topbar-radio-btn').addEventListener('click', () => setView('radio'));
  el('topbar-playlists-btn').addEventListener('click', () => setView('playlists'));
  el('radio-custom-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const name = el('radio-custom-name').value.trim();
    const url = el('radio-custom-url').value.trim();
    const tags = el('radio-custom-tags').value.trim();
    const favicon = el('radio-custom-favicon').value.trim();
    if (!name || !url) return;
    try {
      const res = await api.saveFavoriteRadio({ name, url, tags, favicon });
      state.radioFavorites = res.favorites || [];
      syncRadioResultFavFlags();
      ev.currentTarget.reset();
      el('radio-custom-dialog').close();
      toast(t('toast.radio_saved', { name }));
      if (state.view === 'radio') {
        renderRadioFavoritesSection();
        renderRadioResultsSection();
      }
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('btn-add-playlist').addEventListener('click', () => {
    const tr = state.player?.track;
    if (!tr || state.player?.source === 'airplay') {
      toast(t('toast.pl_no_local'));
      return;
    }
    openAddToPlaylistDialog(tr);
  });
  el('set-pl-auto-vol').addEventListener('change', (e) =>
    api.saveSettings({ playlist_auto_volume: e.target.checked }).then(() => toast(t('toast.pl_autovol_updated')))
  );
  el('set-pl-lufs').addEventListener('change', (e) =>
    api.saveSettings({ playlist_target_lufs: Number(e.target.value) }).then(() => toast(t('toast.pl_target_lufs', { val: e.target.value })))
  );
  el('add-pl-new-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const name = el('add-pl-new-name').value.trim();
    if (!name || !state.pendingTrackForPlaylist) return;
    try {
      await api.createPlaylist({
        name,
        auto_volume: true,
        track: state.pendingTrackForPlaylist,
      });
      el('add-pl-new-name').value = '';
      el('add-to-playlist-dialog').close();
      toast(t('toast.pl_track_added', { name }));
      if (state.view === 'playlists') renderPlaylistsView();
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('playlist-edit-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const name = el('pl-edit-name').value.trim();
    if (!name) return;
    const description = el('pl-edit-desc').value.trim();
    const auto_volume = el('pl-edit-autovol').checked;
    try {
      if (state.editingPlaylist) {
        const res = await api.updatePlaylist(state.editingPlaylist.id, { name, description, auto_volume });
        toast(t('toast.pl_updated', { name: res.playlist.name }));
        el('playlist-edit-dialog').close();
        if (state.view === 'playlist-detail') renderPlaylistDetailView(state.editingPlaylist.id);
        else renderPlaylistsView();
      } else {
        const from_queue = el('pl-edit-from-queue').checked;
        await api.createPlaylist({ name, description, auto_volume, from_queue });
        toast(t('toast.pl_created', { name }));
        el('playlist-edit-dialog').close();
        setView('playlists');
      }
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    }
  });
  el('nas-proto')?.addEventListener('change', syncNasProtoUi);
  el('nas-cancel-edit')?.addEventListener('click', resetNasForm);
  el('nas-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const form = ev.currentTarget;
    const submitBtn = form.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    try {
      const proto = el('nas-proto').value;
      const extraTokens = (el('nas-options')?.value || '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const smbVers = proto === 'smb' ? (el('nas-smb-vers')?.value || '').trim() : '';
      const mergedOpts = [];
      if (smbVers && !extraTokens.some((tok) => tok.toLowerCase().startsWith('vers='))) {
        mergedOpts.push(smbVers);
      }
      mergedOpts.push(...extraTokens);
      const pwdVal = el('nas-pass').value;
      const isEdit = Boolean(state.editingNasId);
      const payload = {
        name: el('nas-name').value.trim(),
        protocol: proto,
        host: el('nas-host').value.trim(),
        share_path: el('nas-share').value.trim(),
        username: el('nas-user').value.trim(),
        password: pwdVal,
        options: mergedOpts.join(','),
        writable: Boolean(el('nas-writable')?.checked ?? true),
      };
      if (isEdit) {
        payload.id = state.editingNasId;
        if (pwdVal === '') payload.keep_password = true;
      }
      await api.saveNas(payload);
      resetNasForm();
      toast(t(isEdit ? 'toast.nas_updated' : 'toast.nas_saved'));
      await openSettingsDialog();
    } catch (err) {
      toast(`Hiba: ${err.message}`);
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });
  el('btn-reboot').addEventListener('click', async () => {
    const res = await api.reboot();
    toast(res.message);
  });
  el('btn-shutdown-open').addEventListener('click', () => {
    const dlg = el('confirm-shutdown-dialog');
    if (!dlg.open) dlg.showModal();
  });
  el('confirm-shutdown-dialog').addEventListener('close', async (ev) => {
    const dlg = ev.currentTarget;
    const val = dlg.returnValue;
    dlg.returnValue = '';
    if (val === 'shutdown') {
      const res = await api.shutdown();
      toast(res.message);
    }
  });

  // Dialog trigger pressed states (Stageshow craft.md)
  bindDialogTriggerState(el('theme-dialog'), [el('open-theme-btn'), el('topbar-theme-btn')]);
  bindDialogTriggerState(el('settings-dialog'), [el('open-settings-btn'), el('topbar-settings-btn'), el('mob-settings-btn')]);
  bindDialogTriggerState(el('timers-dialog'), [el('open-timers-btn'), el('topbar-timers-btn')]);
  bindDialogTriggerState(el('dsp-dialog'), [el('topbar-dsp-btn')]);

  // New audiophile suite controls
  el('topbar-pure-btn')?.addEventListener('click', async () => {
    const next = !Boolean(state.player?.pure_mode);
    try {
      const st = await api.setPureMode(next);
      if (st) handlePlayerState(st);
      toast(next ? t('pure.on_toast') : t('pure.off_toast'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('topbar-dsp-btn')?.addEventListener('click', openDspDialog);
  el('dsp-night-loudness')?.addEventListener('change', async (e) => {
    const next = Boolean(e.target.checked);
    const saved = await api.setNightLoudness(next).catch((err) => { toast(err.message); return null; });
    if (saved) {
      state.dspState = saved;
      renderDspDialogUI();
      toast(next ? t('dsp.loudness_on') : t('dsp.loudness_off'));
    }
  });
  el('dsp-fir-enabled')?.addEventListener('change', async (e) => {
    if (!state.dspState) return;
    const fir = { ...(state.dspState.fir || {}), enabled: Boolean(e.target.checked) };
    const saved = await api.saveDsp({ ...state.dspState, fir }).catch((err) => { toast(err.message); return null; });
    if (saved) {
      state.dspState = saved;
      renderDspDialogUI();
      toast(t('dsp.saved'));
    }
  });
  el('dsp-fir-upload-btn')?.addEventListener('click', () => el('dsp-fir-file')?.click());
  el('dsp-fir-file')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const saved = await api.uploadFirWav(file);
      state.dspState = saved;
      renderDspDialogUI();
      toast(t('dsp.fir_uploaded', { name: saved.uploaded?.name || file.name }));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('topbar-shortcuts-btn')?.addEventListener('click', openShortcutsDialog);
  el('sig-open-dsp-btn')?.addEventListener('click', () => {
    el('signal-path-dialog')?.close();
    openDspDialog();
  });
  el('btn-open-dsp-settings')?.addEventListener('click', () => {
    el('settings-dialog')?.close();
    openDspDialog();
  });
  el('btn-open-health-settings')?.addEventListener('click', () => {
    el('settings-dialog')?.close();
    openHealthDialog();
  });
  el('btn-health-start')?.addEventListener('click', async () => {
    const st = await api.startHealthScan().catch((e) => { toast(e.message); return null; });
    if (st) renderHealthDialog(st);
  });
  el('btn-health-cancel')?.addEventListener('click', async () => {
    const st = await api.cancelHealthScan().catch(() => null);
    if (st) renderHealthDialog(st);
  });
  el('dsp-enabled')?.addEventListener('change', (e) => {
    if (!state.dspState) return;
    state.dspState.enabled = e.target.checked;
    if (!e.target.checked) state.dspState.preset = 'pure_direct';
    else if (state.dspState.preset === 'pure_direct') state.dspState.preset = 'custom';
    renderDspDialogUI();
  });
  el('dsp-preset-select')?.addEventListener('change', async (e) => {
    const preset = e.target.value;
    if (preset === 'custom') return;
    const saved = await api.saveDsp({ preset, apply_preset: true }).catch(() => null);
    if (saved) {
      state.dspState = saved;
      renderDspDialogUI();
      toast(t('dsp.saved'));
    }
  });
  el('dsp-preamp')?.addEventListener('input', (e) => {
    if (!state.dspState) return;
    const v = Number(e.target.value) || 0;
    state.dspState.preamp_db = v;
    syncSliderVars(e.target);
    el('dsp-preamp-val').textContent = `${v >= 0 ? '+' : ''}${v.toFixed(1)} dB`;
    renderDspCurveSvg();
  });
  el('dsp-pure-direct-btn')?.addEventListener('click', async () => {
    const saved = await api.saveDsp({ preset: 'pure_direct', apply_preset: true }).catch(() => null);
    if (saved) {
      state.dspState = saved;
      renderDspDialogUI();
      toast(t('dsp.pure_direct'));
    }
  });
  el('dsp-save-btn')?.addEventListener('click', async () => {
    if (!state.dspState) return;
    const saved = await api.saveDsp(state.dspState).catch((e) => { toast(e.message); return null; });
    if (saved) {
      state.dspState = saved;
      renderDspDialogUI();
      toast(t('dsp.saved'));
    }
  });
  el('dsp-rew-import-btn')?.addEventListener('click', async () => {
    const txt = el('dsp-rew-text')?.value?.trim() || '';
    if (!txt) return;
    try {
      const saved = await api.importRew(txt);
      state.dspState = saved;
      renderDspDialogUI();
      toast(t('dsp.saved'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('set-auto-rescan')?.addEventListener('change', (e) => {
    api.saveSettings({
      auto_rescan_enabled: e.target.checked,
      auto_rescan_time: el('set-auto-rescan-time')?.value || '03:00',
    }).then(() => toast(t('set.nightly_rescan'))).catch(() => {});
  });
  el('set-auto-rescan-time')?.addEventListener('change', (e) => {
    api.saveSettings({ auto_rescan_time: e.target.value }).catch(() => {});
  });
  el('btn-save-scrobble')?.addEventListener('click', async () => {
    try {
      await api.saveSettings({
        scrobble_listenbrainz_token: el('set-lb-token')?.value.trim() || '',
        scrobble_lastfm_api_key: el('set-lfm-key')?.value.trim() || '',
        scrobble_lastfm_api_secret: el('set-lfm-secret')?.value.trim() || '',
        scrobble_lastfm_session_key: el('set-lfm-sk')?.value.trim() || '',
      });
      toast(t('set.scrobble_saved'));
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });
  el('btn-backup-export')?.addEventListener('click', () => {
    const a = document.createElement('a');
    a.href = api.exportBackupUrl();
    a.download = 'purestream-backup.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
  });
  el('btn-backup-import')?.addEventListener('click', () => el('backup-import-file')?.click());
  el('backup-import-file')?.addEventListener('change', async (ev) => {
    const file = ev.target.files?.[0];
    ev.target.value = '';
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const res = await api.importBackup(parsed);
      const r = res.restored || {};
      toast(t('bkp.restored', { pl: r.playlists || 0, rad: r.favorite_radios || 0, al: r.alarms || 0 }));
      openSettingsDialog();
    } catch (err) {
      toast(t('common.error', { msg: err.message }));
    }
  });

  bindKeyboardShortcuts();

  // Sliding sidepanel tab indicator
  requestAnimationFrame(positionSideTabIndicator);
  window.addEventListener('resize', positionSideTabIndicator);

  // Register Service Worker for iPhone PWA
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }

  // Initial load & live WebSocket
  api.getQueue().then((q) => {
    state.queue = q.items || [];
    if (state.sideTab === 'queue') renderSidePanel();
  }).catch(() => {});
  api.getSettings().then((s) => {
    if (s?.language && !localStorage.getItem('purestream-lang')) {
      applyLanguageChange(s.language, false);
    }
    if (s?.theme_settings) {
      const serverTheme = {
        ...s.theme_settings,
        theme: normalizeThemeId(s.theme_settings.theme),
      };
      if (!localStorage.getItem('purestream-theme-settings')) {
        state.theme = applyTheme(serverTheme, true);
      } else if (serverTheme.backgrounds) {
        // Always sync server-stored per-theme wallpapers across devices
        state.theme = applyTheme({ ...state.theme, backgrounds: serverTheme.backgrounds }, true);
      }
      vu.setMode(getActiveVuMode());
      if (state.view === 'now-playing') renderNowPlaying();
    }
  }).catch(() => {});
  sync.connect();
}

init();
