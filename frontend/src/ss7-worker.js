// Solo la navegación del módulo de Sala y los archivos públicos del formulario.
const archivos = __ARCHIVOS__;
const nombre = 'siscap-campo-' + __VERSION__;
self.addEventListener('install', (event) =>
  event.waitUntil(
    (async () => {
      const cache = await caches.open(nombre);
      await cache.addAll(archivos.map((path) => new Request(path, { cache: 'reload' })));
      await self.skipWaiting();
    })(),
  ),
);
self.addEventListener('activate', (event) =>
  event.waitUntil(
    (async () => {
      for (const k of await caches.keys())
        if (k.startsWith('siscap-campo-') && k !== nombre) await caches.delete(k);
      await self.clients.claim();
    })(),
  ),
);
self.addEventListener('fetch', (event) => {
  const r = event.request;
  const url = new URL(r.url);
  if (r.method !== 'GET' || url.origin !== self.location.origin) return;
  if (r.mode === 'navigate' && url.pathname === '/dept/sala-situacional/gestion') {
    event.respondWith(fetch(r).catch(async () => (await caches.open(nombre)).match(archivos[0])));
  } else if (archivos.includes(url.pathname) && !url.search) {
    event.respondWith((async () => (await (await caches.open(nombre)).match(url.pathname)) || fetch(r))());
  }
});
