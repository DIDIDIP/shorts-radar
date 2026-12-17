// 쇼츠 레이더 서비스 워커: 화면 파일은 저장해 두고(오프라인에서도 열림), 데이터는 항상 최신을 먼저 받아옴
const CACHE = "radar-v1";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;   // 유튜브 썸네일·플레이어는 그대로
  // 네트워크 먼저, 안 되면 저장본 (데이터·화면 모두 최신 유지)
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone();
    if (r.ok) caches.open(CACHE).then(c => c.put(url.pathname.endsWith("data.json") ? new Request("data.json") : e.request, copy));
    return r;
  }).catch(() => caches.match(url.pathname.endsWith("data.json") ? "data.json" : e.request, {ignoreSearch: true})));
});
