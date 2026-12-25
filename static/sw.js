// Service Worker — نمایش اعلان‌های فوری (Web Push) و پشتیبانی نصب PWA
// این فایل باید از مسیر ریشه‌ی سایت (/sw.js) سرو شود تا scope آن کل سایت را
// پوشش دهد؛ به همین دلیل از طریق یک view اختصاصی در Django سرو می‌شود، نه
// از مسیر /static/.

self.addEventListener("install", function (event) {
  self.skipWaiting();
});

self.addEventListener("activate", function (event) {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", function (event) {
  var data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (e) {
    data = { title: "اعلان جدید", body: event.data ? event.data.text() : "" };
  }

  var title = data.title || "اعلان جدید";
  var options = {
    body: data.body || "",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/icon-192.png",
    dir: "rtl",
    lang: "fa",
    data: { link: data.link || "/" },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", function (event) {
  event.notification.close();
  var link = (event.notification.data && event.notification.data.link) || "/";

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (windowClients) {
      for (var i = 0; i < windowClients.length; i++) {
        var client = windowClients[i];
        if ("focus" in client) {
          client.navigate(link);
          return client.focus();
        }
      }
      if (self.clients.openWindow) return self.clients.openWindow(link);
    })
  );
});
