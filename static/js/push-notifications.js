// ============================================================
// اعلان‌های فوری مرورگر (Web Push) — ثبت Service Worker و مدیریت اشتراک
// ============================================================
(function () {
  "use strict";

  function supported() {
    return "serviceWorker" in navigator && "PushManager" in window;
  }

  function getCookie(name) {
    const match = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return match ? decodeURIComponent(match[2]) : null;
  }

  function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);
    for (let i = 0; i < rawData.length; i++) outputArray[i] = rawData.charCodeAt(i);
    return outputArray;
  }

  function postJson(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken") },
      body: JSON.stringify(body),
    });
  }

  function updateButton(btn, subscribed) {
    btn.textContent = subscribed ? "🔕 غیرفعال‌سازی اعلان فوری" : "🔔 فعال‌سازی اعلان فوری";
    btn.dataset.subscribed = subscribed ? "1" : "0";
    btn.style.display = "block";
  }

  function initPushUI() {
    const btn = document.querySelector("[data-push-subscribe-btn]");
    if (!btn || !supported()) return;

    navigator.serviceWorker.register("/sw.js", { scope: "/" }).then(function (registration) {
      registration.pushManager.getSubscription().then(function (sub) {
        updateButton(btn, !!sub);
      });

      btn.addEventListener("click", function () {
        if (btn.dataset.subscribed === "1") {
          unsubscribe(registration, btn);
        } else {
          subscribe(registration, btn);
        }
      });
    }).catch(function () {
      // اگر ثبت Service Worker شکست بخورد (مثلاً روی http بدون گواهی SSL)، دکمه مخفی می‌ماند
    });
  }

  function subscribe(registration, btn) {
    Notification.requestPermission().then(function (permission) {
      if (permission !== "granted") return;

      fetch("/notifications/push/vapid-key/").then(function (r) { return r.json(); }).then(function (data) {
        return registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(data.publicKey),
        });
      }).then(function (subscription) {
        return postJson("/notifications/push/subscribe/", subscription.toJSON());
      }).then(function () {
        updateButton(btn, true);
      }).catch(function () {
        // شکست بی‌صدا؛ کاربر می‌تواند دوباره تلاش کند
      });
    });
  }

  function unsubscribe(registration, btn) {
    registration.pushManager.getSubscription().then(function (sub) {
      if (!sub) { updateButton(btn, false); return; }
      const endpoint = sub.endpoint;
      sub.unsubscribe().then(function () {
        return postJson("/notifications/push/unsubscribe/", { endpoint: endpoint });
      }).then(function () {
        updateButton(btn, false);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", initPushUI);
})();
