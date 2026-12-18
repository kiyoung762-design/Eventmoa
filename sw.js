/* 산타박스 서비스 워커
 * - 앱 껍데기(index.html·manifest·아이콘)는 캐시해 두고 바로 띄운다.
 * - events.json 은 네트워크 우선: 매일 0시·12시에 새로 수집되므로 최신 목록을 먼저 시도하고,
 *   네트워크가 없을 때만 마지막으로 받아 둔 목록을 보여 준다.
 */
const CACHE_NAME = 'santabox-v10'; // v10: 👀 오늘 방문자 수 추가 · v9: 평점 팝업 — 띄운 것도 기록(하루 1회·모두 2회)
const SHELL = [
  './index.html',
  './manifest.json',
  './privacy.html',
  './icon-192.png',
  './icon-512.png',
  './apple-touch-icon.png',
  './pkl-auth.js',
  './pkl-rate.js'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(SHELL).catch(() => undefined))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return; // 다른 사이트(원문 응모 링크)는 그대로 둔다

  // 페이지 이동: 네트워크 우선, 실패하면 캐시된 앱 껍데기
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put('./index.html', copy));
          return response;
        })
        .catch(() => caches.match('./index.html'))
    );
    return;
  }

  // events.json: 네트워크 우선, 실패 시 캐시
  if (url.pathname.endsWith('/events.json')) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          return response;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  // 그 외 정적 파일: 캐시 우선, 없으면 네트워크
  event.respondWith(
    caches.match(request).then((hit) => hit || fetch(request).then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
      }
      return response;
    }))
  );
});
