// Service worker: aplikacja działa jak natywna (ikonka na ekranie głównym),
// odbiera powiadomienia push o okazjach, a interfejs działa też bez internetu.
const CACHE = "loty-v2";
const SHELL = ["./", "index.html", "style.css", "app.js", "icon.svg", "icon-192.png", "manifest.webmanifest"];

self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
});
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim())
));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  e.respondWith(
    fetch(e.request)
      .then((r) => {
        if (r.ok && !url.pathname.includes("/data/")) {
          const copy = r.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy));
        }
        return r;
      })
      .catch(() => caches.match(e.request))
  );
});

// ---------------------------------------------------------------- powiadomienia
self.addEventListener("push", (e) => {
  let msg = {};
  try { msg = e.data ? e.data.json() : {}; } catch { msg = { title: "Loty", body: e.data ? e.data.text() : "" }; }
  const title = msg.title || "Loty – nowa okazja";
  const options = {
    body: msg.body || "",
    icon: "icon-192.png",
    badge: "icon-192.png",
    data: { url: msg.url || "" },
    silent: !!msg.silent,
    tag: msg.tag || undefined,
    renotify: !!msg.tag,
    actions: msg.url ? [{ action: "book", title: "Rezerwuj" }, { action: "panel", title: "Otwórz Loty" }] : [],
  };
  e.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const offerUrl = e.notification.data && e.notification.data.url;
  const panelUrl = self.registration.scope;
  const target = e.action === "panel" || !offerUrl ? panelUrl : offerUrl;
  e.waitUntil((async () => {
    if (target === panelUrl) {
      const wins = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const own = wins.find((w) => w.url.startsWith(panelUrl));
      if (own) return own.focus();
    }
    return self.clients.openWindow(target);
  })());
});
