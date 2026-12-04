/* ================================================================
 * Service Worker — 《青空归处》阅读器 PWA
 *
 * 缓存策略：
 * - 应用外壳（index.html / manifest / 字体样式表 / 图标）：预缓存
 * - 页面导航：network-first，断网时回退到缓存的 index.html
 * - 字体（fonts/*.woff2）、封面、插图、图标：cache-first
 *
 * 注意：章节正文（.md）**不由 Service Worker 缓存**。
 *       章节由页面自己管在 Cache API 的 xinhuo-chapters-v1 里
 *       （带 sha 校验，改过的章节会自动重下），这里不重复存一份。
 *
 * 发布新版时：改 SW_VERSION，activate 阶段会清掉旧缓存。
 * ============================================================== */
const SW_VERSION = 'v3';
const SHELL_CACHE = 'xinhuo-shell-' + SW_VERSION;
const ASSET_CACHE = 'xinhuo-asset-' + SW_VERSION;

const SHELL = [
  './',
  './index.html',
  './manifest.webmanifest',
  './fonts/fonts.css',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-192.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png',
];

function canCache(res){
  return res && (res.ok || res.type === 'opaque');
}

async function networkFirst(request, cacheName, fallbackUrl){
  const cache = await caches.open(cacheName);
  try{
    const res = await fetch(request);
    if(canCache(res)) cache.put(request, res.clone());
    return res;
  }catch(e){
    const hit = await cache.match(request) || (fallbackUrl && await cache.match(fallbackUrl));
    if(hit) return hit;
    throw e;
  }
}

async function cacheFirst(request, cacheName){
  const cache = await caches.open(cacheName);
  const hit = await cache.match(request);
  if(hit) return hit;
  const res = await fetch(request);
  if(canCache(res)) cache.put(request, res.clone());
  return res;
}

self.addEventListener('install', e=>{
  e.waitUntil((async()=>{
    const cache = await caches.open(SHELL_CACHE);
    // 逐个添加：某个文件缺失时不至于让整个安装失败
    await Promise.all(SHELL.map(url=>cache.add(url).catch(()=>{})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', e=>{
  e.waitUntil((async()=>{
    const keep = [SHELL_CACHE, ASSET_CACHE, 'xinhuo-chapters-v1'];
    for(const key of await caches.keys()){
      if(!keep.includes(key)) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', e=>{
  const request = e.request;
  if(request.method !== 'GET') return;
  const url = new URL(request.url);
  if(url.protocol !== 'https:' && url.protocol !== 'http:') return;

  // 页面导航：网络优先，断网回退外壳
  if(request.mode === 'navigate'){
    e.respondWith(networkFirst(request, SHELL_CACHE, './index.html'));
    return;
  }
  if(url.origin !== location.origin) return;      // GitHub API 等跨域请求不拦截

  // 章节正文与章节索引：交给页面自己处理（页面管章节缓存）
  if(/\.md$/i.test(url.pathname) || /index\.json$/i.test(url.pathname)) return;

  // 字体、封面、插图、图标等静态资源：缓存优先
  e.respondWith(cacheFirst(request, ASSET_CACHE));
});
