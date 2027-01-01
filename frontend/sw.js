const CACHE_NAME = 'purestream-shell-v66';
const SHELL_ASSETS = [
  '/',
  '/manifest.json',
  '/css/themes.css',
  '/css/app.css',
  '/js/i18n.js',
  '/js/api.js',
  '/js/ws.js',
  '/js/themes.js',
  '/js/lyrics.js',
  '/js/vu.js',
  '/js/zen.js',
  '/js/app.js',
  '/img/vacuum-tubes-kt88.jpg',
  '/img/turntable-plinth.jpg',
  '/img/vinyl-record.jpg',
  '/img/table-walnut.jpg',
  '/img/scandi-streamer.jpg',
  '/img/r2r-deck.jpg',
  '/img/technics-walnut.jpg',
  '/img/technics-walnut-v.jpg',
  '/img/cassette-deck.jpg',
  '/img/cassette-spool.png',
  '/img/r2r-reel-blue.png',
  '/img/whisky-glass.png',
  '/img/vintage-radio.jpg',
  '/icons/icon.svg'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) =>
        Promise.all(
          SHELL_ASSETS.map((url) =>
            fetch(new Request(url, { cache: 'no-cache' }))
              .then((resp) => (resp.ok ? cache.put(url, resp) : null))
              .catch(() => {})
          )
        )
      )
      .catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith('/api/') || url.pathname === '/ws') {
    return;
  }
  if (event.request.method !== 'GET') {
    return;
  }
  event.respondWith(
    fetch(event.request, { cache: 'no-cache' })
      .then((resp) => {
        if (resp.ok) {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone)).catch(() => {});
        }
        return resp;
      })
      .catch(() => caches.match(event.request).then((r) => r || caches.match('/')))
  );
});
