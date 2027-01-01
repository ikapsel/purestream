// PureStream REST API client
export async function apiFetch(path, options = {}) {
  const opts = {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  };
  if (opts.body && typeof opts.body !== 'string') {
    opts.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(path, opts);
  const ct = resp.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    const msg = typeof data === 'object' && data?.error ? data.error : `HTTP ${resp.status}`;
    throw new Error(msg);
  }
  return data;
}

let coverVersion = 0;

export function bumpCoverVersion() {
  coverVersion += 1;
  return coverVersion;
}

export function coverUrl(trackOrAlbum, isAirPlay = false, remote = false) {
  if (isAirPlay) {
    return `/api/cover?source=airplay&current=1&t=${Math.floor(Date.now() / 4000)}`;
  }
  if (!trackOrAlbum) return '/api/cover?artist=PureStream&album=HiFi';
  const params = new URLSearchParams();
  if (trackOrAlbum.artist || trackOrAlbum.album_artist) {
    params.set('artist', trackOrAlbum.album_artist || trackOrAlbum.artist);
  }
  if (trackOrAlbum.album) params.set('album', trackOrAlbum.album);
  const f = trackOrAlbum.cover_file || trackOrAlbum.file;
  if (f) params.set('file', f);
  if (remote) params.set('remote', '1');
  if (coverVersion > 0) params.set('v', String(coverVersion));
  return `/api/cover?${params.toString()}`;
}

export function artistImageUrl(name, remote = false) {
  const qs = `artist=${encodeURIComponent(name || '')}${remote ? '&remote=1' : ''}${coverVersion > 0 ? `&v=${coverVersion}` : ''}`;
  return `/api/artist-image?${qs}`;
}

export const RADIO_FALLBACK_IMG =
  'data:image/svg+xml,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">' +
      '<rect width="128" height="128" rx="22" fill="#171b22"/>' +
      '<g fill="none" stroke="#d9a441" stroke-width="6" stroke-linecap="round">' +
      '<circle cx="64" cy="64" r="7" fill="#d9a441" stroke="none"/>' +
      '<path d="M46 46a25 25 0 0 0 0 36M82 46a25 25 0 0 1 0 36"/>' +
      '<path d="M32 32a45 45 0 0 0 0 64M96 32a45 45 0 0 1 0 64" opacity="0.65"/>' +
      '</g></svg>'
  );

export function radioLogoUrl(station) {
  const fav = String(station?.favicon || '').trim();
  if (fav.startsWith('http://') || fav.startsWith('https://')) {
    return fav;
  }
  return RADIO_FALLBACK_IMG;
}

export function formatTime(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${String(r).padStart(2, '0')}`;
}

export const api = {
  getState: () => apiFetch('/api/state'),
  playerAction: (action, body = {}) => apiFetch(`/api/player/${action}`, { method: 'POST', body }),
  getQueue: () => apiFetch('/api/queue'),
  queueAdd: (uri) => apiFetch('/api/queue/add', { method: 'POST', body: { uri } }),
  queuePlayAlbum: (artist, album, start_index = 0) =>
    apiFetch('/api/queue/play-album', { method: 'POST', body: { artist, album, start_index } }),
  queuePlayTrack: (uri) => apiFetch('/api/queue/play-track', { method: 'POST', body: { uri } }),
  queuePlayIndex: (song_id) => apiFetch('/api/queue/play-index', { method: 'POST', body: { song_id } }),
  queueMove: (song_id, to_pos) => apiFetch('/api/queue/move', { method: 'POST', body: { song_id, to_pos } }),
  queueDelete: (song_id) => apiFetch(`/api/queue/${song_id}`, { method: 'DELETE' }),
  queueClear: () => apiFetch('/api/queue/clear', { method: 'POST' }),

  getAlbums: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== '' && v !== false && v != null) qs.set(k, String(v));
    });
    return apiFetch(`/api/library/albums?${qs.toString()}`);
  },
  getAlbumTracks: (artist, album) =>
    apiFetch(`/api/library/album?artist=${encodeURIComponent(artist)}&album=${encodeURIComponent(album)}`),
  getArtists: () => apiFetch('/api/library/artists'),
  getArtistAlbums: (name) => apiFetch(`/api/library/artist?name=${encodeURIComponent(name)}`),
  getGenres: () => apiFetch('/api/library/genres'),
  getFolders: (path = '') => apiFetch(`/api/library/folders?path=${encodeURIComponent(path)}`),
  search: (q) => apiFetch(`/api/library/search?q=${encodeURIComponent(q)}`),
  getFavorites: () => apiFetch('/api/library/favorites'),
  toggleFavorite: (file) => apiFetch('/api/library/favorites/toggle', { method: 'POST', body: { file } }),
  getPlaylists: () => apiFetch('/api/library/playlists'),
  savePlaylist: (name) => apiFetch('/api/library/playlists/save', { method: 'POST', body: { name } }),
  loadPlaylist: (name, replace = true) =>
    apiFetch('/api/library/playlists/load', { method: 'POST', body: { name, replace } }),
  rescan: () => apiFetch('/api/library/rescan', { method: 'POST' }),

  getAlbumMeta: (artist, album, refresh = false) =>
    apiFetch(`/api/metadata/album?artist=${encodeURIComponent(artist)}&album=${encodeURIComponent(album)}&refresh=${refresh ? 1 : 0}`),
  getArtistMeta: (artist, refresh = false) =>
    apiFetch(`/api/metadata/artist?artist=${encodeURIComponent(artist)}&refresh=${refresh ? 1 : 0}`),
  searchMetadata: (type, q) =>
    apiFetch(`/api/metadata/search?type=${encodeURIComponent(type)}&q=${encodeURIComponent(q)}`),
  resolveMetadata: (payload) =>
    apiFetch('/api/metadata/resolve', { method: 'POST', body: payload }),
  saveArtistMeta: (payload) =>
    apiFetch('/api/metadata/artist', { method: 'PUT', body: payload }),
  saveAlbumMeta: (payload) =>
    apiFetch('/api/metadata/album', { method: 'PUT', body: payload }),
  setArtistImageFromUrl: (artist, url) =>
    apiFetch('/api/artist-image/from-url', { method: 'POST', body: { artist, url } }),
  uploadArtistImage: async (artist, file) => {
    const resp = await fetch(`/api/artist-image/upload?artist=${encodeURIComponent(artist)}`, {
      method: 'POST',
      headers: { 'Content-Type': file.type || 'application/octet-stream' },
      body: file,
    });
    const ct = resp.headers.get('content-type') || '';
    const data = ct.includes('application/json') ? await resp.json() : await resp.text();
    if (!resp.ok) {
      const msg = typeof data === 'object' && data?.error ? data.error : `HTTP ${resp.status}`;
      throw new Error(msg);
    }
    return data;
  },
  clearArtistImage: (artist) =>
    apiFetch(`/api/artist-image?artist=${encodeURIComponent(artist)}`, { method: 'DELETE' }),
  getTrackMeta: (artist, title, album = '', lang = 'hu', refresh = false) =>
    apiFetch(`/api/metadata/track?artist=${encodeURIComponent(artist)}&title=${encodeURIComponent(title)}&album=${encodeURIComponent(album)}&lang=${encodeURIComponent(lang)}&refresh=${refresh ? 1 : 0}`),
  getLyrics: (artist, title, album = '', duration = 0) =>
    apiFetch(`/api/metadata/lyrics?artist=${encodeURIComponent(artist)}&title=${encodeURIComponent(title)}&album=${encodeURIComponent(album)}&duration=${duration || 0}`),
  translateLyrics: (artist, title, album = '', duration = 0, target = 'hu') =>
    apiFetch(`/api/metadata/lyrics/translate?artist=${encodeURIComponent(artist)}&title=${encodeURIComponent(title)}&album=${encodeURIComponent(album)}&duration=${duration || 0}&target=${encodeURIComponent(target)}`),

  getSettings: () => apiFetch('/api/settings'),
  saveSettings: (payload) => apiFetch('/api/settings', { method: 'PUT', body: payload }),
  getThemes: () => apiFetch('/api/themes'),
  saveTheme: (name, settings) => apiFetch('/api/themes', { method: 'POST', body: { name, settings } }),
  deleteTheme: (id) => apiFetch(`/api/themes/${id}`, { method: 'DELETE' }),

  getNas: () => apiFetch('/api/nas'),
  saveNas: (payload) => apiFetch('/api/nas', { method: 'POST', body: payload }),
  deleteNas: (id) => apiFetch(`/api/nas/${id}`, { method: 'DELETE' }),
  mountNas: (id) => apiFetch(`/api/nas/${id}/mount`, { method: 'POST' }),
  unmountNas: (id) => apiFetch(`/api/nas/${id}/unmount`, { method: 'POST' }),

  getSystemInfo: () => apiFetch('/api/system/info'),
  getAudioOutputs: () => apiFetch('/api/system/audio-outputs'),
  applyAudioOutput: (payload) => apiFetch('/api/system/audio-output', { method: 'POST', body: payload }),
  shutdown: () => apiFetch('/api/system/shutdown', { method: 'POST' }),
  reboot: () => apiFetch('/api/system/reboot', { method: 'POST' }),

  getMissingCovers: () => apiFetch('/api/covers/missing'),
  startFetchMissingCovers: () => apiFetch('/api/covers/fetch-missing', { method: 'POST' }),
  cancelFetchMissingCovers: () => apiFetch('/api/covers/fetch-missing/cancel', { method: 'POST' }),
  getCoverJobStatus: () => apiFetch('/api/covers/fetch-missing/status'),
  refreshAlbumCover: (artist, album, file = '') =>
    apiFetch('/api/covers/refresh', { method: 'POST', body: { artist, album, file } }),
  setCoverFromExtra: (artist, album, token) =>
    apiFetch('/api/covers/from-extra', { method: 'POST', body: { artist, album, token } }),
  searchCovers: (q, artist = '', album = '') => {
    const qs = new URLSearchParams();
    if (q) qs.set('q', q);
    if (artist) qs.set('artist', artist);
    if (album) qs.set('album', album);
    return apiFetch(`/api/covers/search?${qs.toString()}`);
  },
  setCoverFromUrl: (artist, album, url) =>
    apiFetch('/api/covers/from-url', { method: 'POST', body: { artist, album, url } }),
  uploadAlbumCover: async (artist, album, file) => {
    const qs = new URLSearchParams({ artist, album });
    const resp = await fetch(`/api/covers/upload?${qs.toString()}`, {
      method: 'POST',
      headers: { 'Content-Type': file.type || 'application/octet-stream' },
      body: file,
    });
    const ct = resp.headers.get('content-type') || '';
    const data = ct.includes('application/json') ? await resp.json() : await resp.text();
    if (!resp.ok) {
      const msg = typeof data === 'object' && data?.error ? data.error : `HTTP ${resp.status}`;
      throw new Error(msg);
    }
    return data;
  },

  uploadThemeBackground: async (themeId, file) => {
    const resp = await fetch(`/api/backgrounds/${encodeURIComponent(themeId)}`, {
      method: 'POST',
      headers: { 'Content-Type': file.type || 'application/octet-stream' },
      body: file,
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data?.error || `HTTP ${resp.status}`);
    return data;
  },
  deleteThemeBackground: (themeId) =>
    apiFetch(`/api/backgrounds/${encodeURIComponent(themeId)}`, { method: 'DELETE' }),

  scanCueAlbums: (subpath = '', force = false) => {
    const params = new URLSearchParams();
    if (subpath) params.set('subpath', subpath);
    if (force) params.set('force', '1');
    const qs = params.toString();
    return apiFetch(qs ? `/api/cue/scan?${qs}` : '/api/cue/scan');
  },
  getCueScanStatus: () => apiFetch('/api/cue/scan/status'),
  cancelCueScan: () => apiFetch('/api/cue/scan/cancel', { method: 'POST' }),
  startCueSplit: (payload = {}) => apiFetch('/api/cue/split', { method: 'POST', body: payload }),
  cancelCueSplit: () => apiFetch('/api/cue/split/cancel', { method: 'POST' }),
  getCueStatus: () => apiFetch('/api/cue/status'),

  listPlaylists: () => apiFetch('/api/playlists'),
  getPlaylist: (id) => apiFetch(`/api/playlists/${encodeURIComponent(id)}`),
  createPlaylist: (payload) => apiFetch('/api/playlists', { method: 'POST', body: payload }),
  updatePlaylist: (id, payload) => apiFetch(`/api/playlists/${encodeURIComponent(id)}`, { method: 'PUT', body: payload }),
  deletePlaylist: (id) => apiFetch(`/api/playlists/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  addTrackToPlaylist: (id, payload) => apiFetch(`/api/playlists/${encodeURIComponent(id)}/tracks`, { method: 'POST', body: payload }),
  removeTrackFromPlaylist: (id, itemId) => apiFetch(`/api/playlists/${encodeURIComponent(id)}/tracks/${itemId}`, { method: 'DELETE' }),
  movePlaylistTrack: (id, item_id, to_pos) => apiFetch(`/api/playlists/${encodeURIComponent(id)}/tracks/move`, { method: 'POST', body: { item_id, to_pos } }),
  playPlaylist: (id, start_index = 0) => apiFetch(`/api/playlists/${encodeURIComponent(id)}/play`, { method: 'POST', body: { start_index } }),
  analyzePlaylistLoudness: (id) => apiFetch(`/api/playlists/${encodeURIComponent(id)}/analyze-loudness`, { method: 'POST' }),

  searchRadio: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== '' && v !== false && v != null) qs.set(k, String(v));
    });
    return apiFetch(`/api/radio/search?${qs.toString()}`);
  },
  getFavoriteRadios: () => apiFetch('/api/radio/favorites'),
  saveFavoriteRadio: (station) => apiFetch('/api/radio/favorites', { method: 'POST', body: station }),
  deleteFavoriteRadio: (id) => apiFetch(`/api/radio/favorites/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  playRadio: (station) => apiFetch('/api/radio/play', { method: 'POST', body: station }),

  getAlarms: () => apiFetch('/api/alarms'),
  createAlarm: (payload) => apiFetch('/api/alarms', { method: 'POST', body: payload }),
  updateAlarm: (id, payload) => apiFetch(`/api/alarms/${encodeURIComponent(id)}`, { method: 'PUT', body: payload }),
  deleteAlarm: (id) => apiFetch(`/api/alarms/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  testAlarm: (id) => apiFetch(`/api/alarms/${encodeURIComponent(id)}/test`, { method: 'POST' }),

  getSleep: () => apiFetch('/api/sleep'),
  setSleep: (payload) => apiFetch('/api/sleep', { method: 'POST', body: payload }),
  cancelSleep: () => apiFetch('/api/sleep', { method: 'DELETE' }),

  getSignalPath: () => apiFetch('/api/signal-path'),
  getAlbumExtras: (artist, album, file = '') =>
    apiFetch(`/api/album/extras?artist=${encodeURIComponent(artist)}&album=${encodeURIComponent(album)}&file=${encodeURIComponent(file || '')}`),
  getHistory: (limit = 40) => apiFetch(`/api/history?limit=${limit}`),
  getStats: () => apiFetch('/api/stats'),
  getRoulette: (count = 3) => apiFetch(`/api/discover/roulette?count=${count}`),

  getDsp: () => apiFetch('/api/dsp'),
  saveDsp: (payload) => apiFetch('/api/dsp', { method: 'PUT', body: payload }),
  importRew: (text) => apiFetch('/api/dsp/import-rew', { method: 'POST', body: { text } }),
  setNightLoudness: (enabled) => apiFetch('/api/dsp/night-loudness', { method: 'POST', body: { enabled } }),
  setPureMode: (enabled) => apiFetch('/api/pure-mode', { method: 'POST', body: { enabled } }),
  uploadFirWav: async (file) => {
    const fd = new FormData();
    fd.append('file', file);
    const resp = await fetch('/api/dsp/fir/upload', { method: 'POST', body: fd });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data?.error || `HTTP ${resp.status}`);
    return data;
  },
  deleteFirWav: (id) => apiFetch(`/api/dsp/fir/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  exportBackupUrl: () => '/api/backup/export',
  importBackup: (payload) => apiFetch('/api/backup/import', { method: 'POST', body: payload }),

  getHealthStatus: () => apiFetch('/api/health/status'),
  startHealthScan: () => apiFetch('/api/health/scan', { method: 'POST' }),
  cancelHealthScan: () => apiFetch('/api/health/cancel', { method: 'POST' }),
};
