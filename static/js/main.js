// ============================================================
// سامانه مدیریت آموزشگاه — رفتارهای پایه رابط کاربری
// ============================================================

document.addEventListener("DOMContentLoaded", function () {
  initNotifications();
  initTabs();
  initWizard();
  initAutoDismissMessages();
  initSidebarDrawer();
  initBackButton();
  initSubmitLoadingState();
  initTableScrollHints();
  initFileInputs();
  initDarkMode();
  initPasswordToggles();
  initPageLoadingIndicator();
});

// ---- حالت تیره/روشن ------------------------------------------------------
// اعمال واقعیِ ویژگی data-theme روی <html> همان اسکریپت درون‌خطی ابتدای
// <head> در base.html انجام می‌دهد (تا پیش از اولین رندر اجرا شود و چشمک
// نزند)؛ اینجا فقط دکمه‌ی تعویض و هماهنگ‌کردن آیکون خورشید/ماه با وضعیت
// فعلی مدیریت می‌شود.
function initDarkMode() {
  const root = document.documentElement;
  const toggle = document.querySelector("[data-theme-toggle]");
  if (!toggle) return;

  const darkIcon = toggle.querySelector("[data-theme-icon-dark]");
  const lightIcon = toggle.querySelector("[data-theme-icon-light]");

  function syncIcons() {
    const isDark = root.getAttribute("data-theme") === "dark";
    if (darkIcon) darkIcon.style.display = isDark ? "none" : "";
    if (lightIcon) lightIcon.style.display = isDark ? "" : "none";
    toggle.setAttribute("aria-pressed", isDark ? "true" : "false");
  }
  syncIcons();

  toggle.addEventListener("click", function () {
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch (e) { /* حالت خصوصی مرورگر */ }
    syncIcons();
  });
}

// ---- نمایش/مخفی‌کردن رمز عبور ---------------------------------------------
// روی هر input[type=password] یک دکمه‌ی چشم اضافه می‌کند تا کاربر بتواند
// قبل از ارسال فرم، رمزی که تایپ کرده را چک کند — به‌خصوص برای فیلدهای رمز
// عبور استاد/منتور و تغییر رمز که غلط تایپی در آن‌ها یعنی قفل ماندن کاربر.
function initPasswordToggles() {
  document.querySelectorAll('input[type="password"]:not([data-pw-enhanced])').forEach(function (input) {
    input.setAttribute("data-pw-enhanced", "1");

    const wrap = document.createElement("span");
    wrap.className = "password-input-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    input.classList.add("password-input-native");

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "password-toggle-btn";
    btn.setAttribute("aria-label", "نمایش رمز عبور");
    btn.innerHTML =
      '<svg data-eye-open viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" width="16" height="16">' +
      '<path d="M1.5 12S5 5 12 5s10.5 7 10.5 7-3.5 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>' +
      '<svg data-eye-closed viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" width="16" height="16" style="display:none;">' +
      '<path d="M3 3l18 18M10.6 10.6a3 3 0 0 0 4.24 4.24M9.9 5.1A10.9 10.9 0 0 1 12 5c7 0 10.5 7 10.5 7a13.2 13.2 0 0 1-3.1 3.9M6.2 6.2C3.6 7.9 1.5 12 1.5 12a13.4 13.4 0 0 0 4.1 4.9"/></svg>';

    wrap.appendChild(btn);
    btn.addEventListener("click", function () {
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      btn.querySelector("[data-eye-open]").style.display = showing ? "" : "none";
      btn.querySelector("[data-eye-closed]").style.display = showing ? "none" : "";
      btn.setAttribute("aria-label", showing ? "نمایش رمز عبور" : "پنهان‌کردن رمز عبور");
    });
  });
}

// ---- نشانگر بارگذاری صفحه -------------------------------------------------
// یک نوار باریک بالای صفحه، هم موقع رفتن به لینک‌های داخلی و هم موقع
// بازگشت/جلو رفتن تاریخچه‌ی مرورگر نشان داده می‌شود؛ فرم‌ها جداگانه با
// initSubmitLoadingState مدیریت می‌شوند (چون آن‌ها روی خودِ دکمه است، نه سراسری).
function initPageLoadingIndicator() {
  const bar = document.createElement("div");
  bar.className = "page-loading-bar";
  document.body.appendChild(bar);

  document.addEventListener("click", function (e) {
    const link = e.target.closest("a[href]");
    if (!link) return;
    const href = link.getAttribute("href");
    if (!href || href.startsWith("#") || href.startsWith("javascript:")) return;
    if (link.target === "_blank" || e.metaKey || e.ctrlKey || e.shiftKey) return;
    if (link.hasAttribute("data-no-loading")) return;
    bar.classList.add("is-active");
  });
  window.addEventListener("pageshow", function () { bar.classList.remove("is-active"); });
}

// ---- راهنمای اسکرول افقی جدول‌ها در موبایل ------------------------------
// سایه‌ی محو کنار جدول را وقتی محتوای بیشتری برای دیدن نیست، مخفی می‌کند
// (وگرنه حتی جدول‌های کوتاه که اصلاً اسکرول نمی‌خورند هم سایه نشان می‌دادند،
// و بعد از رسیدن کاربر به انتهای اسکرول هم سایه بی‌مورد باقی می‌ماند).
function initTableScrollHints() {
  const wraps = document.querySelectorAll(".table-wrap");
  if (!wraps.length) return;

  function update(el) {
    const hasOverflow = el.scrollWidth - el.clientWidth > 4;
    const atEnd = Math.abs(el.scrollLeft) + el.clientWidth >= el.scrollWidth - 4;
    el.classList.toggle("is-scroll-end", !hasOverflow || atEnd);
  }

  wraps.forEach(function (el) {
    update(el);
    el.addEventListener("scroll", function () { update(el); }, { passive: true });
  });
  window.addEventListener("resize", function () { wraps.forEach(update); });
}

// ---- استایل‌دهی سفارشی input[type=file] --------------------------------
// دکمه‌ی پیش‌فرض مرورگر («Choose File») و متن آن به زبان و ظاهر مرورگر کاربر
// بستگی دارد و با ظاهر یک‌دست فارسی سایر فرم‌ها هم‌خوانی ندارد؛ این تابع یک
// دکمه‌ی سفارشی («انتخاب فایل») و نمایش نام فایل انتخاب‌شده را جایگزین آن می‌کند.
function initFileInputs() {
  document.querySelectorAll('input[type="file"]:not([data-enhanced])').forEach(function (input) {
    input.setAttribute("data-enhanced", "1");

    const wrap = document.createElement("span");
    wrap.className = "file-input-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    input.classList.add("file-input-native");

    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline btn-sm file-input-btn";
    button.textContent = "انتخاب فایل";

    const nameEl = document.createElement("span");
    nameEl.className = "file-input-name";
    nameEl.textContent = "فایلی انتخاب نشده";

    wrap.appendChild(button);
    wrap.appendChild(nameEl);

    button.addEventListener("click", function () { input.click(); });
    input.addEventListener("change", function () {
      nameEl.textContent = input.files && input.files.length ? input.files[0].name : "فایلی انتخاب نشده";
    });
  });
}

// ---- Mobile sidebar drawer --------------------------------------------
function initSidebarDrawer() {
  const shell = document.querySelector(".app-shell");
  const toggle = document.querySelector("[data-sidebar-toggle]");
  const overlay = document.querySelector("[data-sidebar-overlay]");
  if (!shell || !toggle) return;

  function closeDrawer() {
    shell.classList.remove("sidebar-open");
  }
  function openDrawer() {
    shell.classList.add("sidebar-open");
  }

  toggle.addEventListener("click", function () {
    if (shell.classList.contains("sidebar-open")) {
      closeDrawer();
    } else {
      openDrawer();
    }
  });

  if (overlay) overlay.addEventListener("click", closeDrawer);

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeDrawer();
  });

  // Close automatically if the viewport grows past the drawer breakpoint
  window.addEventListener("resize", function () {
    if (window.innerWidth > 960) closeDrawer();
  });
}

// ---- Back button --------------------------------------------------------
// از history مرورگر برای بازگشت به صفحه‌ی قبل استفاده می‌کند؛ اگر صفحه بدون
// سابقه باز شده باشد (مثلاً از یک لینک مستقیم/بوکمارک)، به fallback می‌رود.
function initBackButton() {
  document.querySelectorAll("[data-back-button]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var fallback = btn.getAttribute("data-fallback");
      if (window.history.length > 1) {
        window.history.back();
      } else if (fallback) {
        window.location.href = fallback;
      }
    });
  });
}

// ---- Notification dropdown -------------------------------------------
function initNotifications() {
  const trigger = document.querySelector("[data-notif-trigger]");
  const panel = document.querySelector("[data-notif-panel]");
  if (!trigger || !panel) return;

  trigger.addEventListener("click", function (e) {
    e.stopPropagation();
    panel.classList.toggle("open");
  });
  document.addEventListener("click", function (e) {
    if (!panel.contains(e.target)) panel.classList.remove("open");
  });
}

// ---- Simple tab groups (student/class detail pages) -------------------
function initTabs() {
  document.querySelectorAll("[data-tabs]").forEach(function (group) {
    const links = group.querySelectorAll(".tab-link");
    const panels = group.querySelectorAll(".tab-panel");
    links.forEach(function (link) {
      link.addEventListener("click", function (e) {
        e.preventDefault();
        const target = link.getAttribute("data-target");
        links.forEach((l) => l.classList.remove("active"));
        panels.forEach((p) => p.classList.remove("active"));
        link.classList.add("active");
        group.querySelector('[data-panel="' + target + '"]').classList.add("active");
      });
    });
  });
}

// ---- Class creation wizard (client-side steps, single form submit) ----
function initWizard() {
  const wizard = document.querySelector("[data-wizard]");
  if (!wizard) return;

  const steps = Array.from(wizard.querySelectorAll(".wizard-panel"));
  const stepIndicators = Array.from(wizard.querySelectorAll(".step"));
  let current = 0;

  function render() {
    steps.forEach((p, i) => p.classList.toggle("active", i === current));
    stepIndicators.forEach((s, i) => {
      s.classList.toggle("active", i === current);
      s.classList.toggle("done", i < current);
    });
    wizard.querySelectorAll("[data-wizard-prev]").forEach((b) => {
      b.style.visibility = current === 0 ? "hidden" : "visible";
    });
    wizard.querySelectorAll("[data-wizard-next]").forEach((b) => {
      b.style.display = current === steps.length - 1 ? "none" : "inline-flex";
    });
    wizard.querySelectorAll("[data-wizard-submit]").forEach((b) => {
      b.style.display = current === steps.length - 1 ? "inline-flex" : "none";
    });
  }

  function validateStep(index) {
    const panel = steps[index];
    const requiredFields = panel.querySelectorAll("[required]");
    for (const field of requiredFields) {
      if (!field.value) {
        field.reportValidity();
        return false;
      }
    }
    return true;
  }

  wizard.querySelectorAll("[data-wizard-next]").forEach((btn) => {
    btn.addEventListener("click", function () {
      if (!validateStep(current)) return;
      if (current < steps.length - 1) current += 1;
      render();
      window.scrollTo({ top: wizard.offsetTop - 20, behavior: "smooth" });
    });
  });
  wizard.querySelectorAll("[data-wizard-prev]").forEach((btn) => {
    btn.addEventListener("click", function () {
      if (current > 0) current -= 1;
      render();
    });
  });

  render();
}

// ---- Auto-dismiss Django messages after a while ------------------------
function initAutoDismissMessages() {
  document.querySelectorAll(".msg[data-autohide]").forEach(function (el) {
    setTimeout(function () {
      el.style.transition = "opacity .4s ease";
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 400);
    }, 5000);
  });
}

// ---- Confirm dialogs for destructive/status-changing actions -----------
document.addEventListener("submit", function (e) {
  const form = e.target;
  if (form.matches("[data-confirm]")) {
    const msg = form.getAttribute("data-confirm");
    if (!confirm(msg)) e.preventDefault();
  }
});

// ---- حالت "در حال ارسال" روی دکمه‌ها هنگام Submit ------------------------
// روی هاست اشتراکی ممکنه شبکه یا سرور کند باشه؛ بدون این، کاربر چند بار دکمه
// را می‌زند و ممکن است رکورد تکراری ثبت شود (مثلاً حضور غیاب دوبار ثبت بشه).
function initSubmitLoadingState() {
  document.addEventListener("submit", function (e) {
    if (e.defaultPrevented) return; // مثلاً کاربر روی دیالوگ confirm گزینه‌ی لغو را زد
    const form = e.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (form.hasAttribute("data-no-loading")) return;

    // اگر دکمه‌ی کلیک‌شده name/value دارد (مثلاً <button name="bulk_action"
    // value="...">‌ برای فرم‌های چند-عملیاتی که سرور از روی همین می‌فهمد کدام
    // دکمه زده شده)، قبل از غیرفعال‌کردنِ زیر همین‌جا یک input مخفی با همان
    // name/value می‌سازیم. وگرنه چون مرورگرها مقدار دکمه‌ی disabled را اصلاً در
    // داده‌ی فرم ارسال نمی‌کنند، همین چند خط پایین‌تر (غیرفعال‌کردن دکمه برای
    // نمایش «در حال ثبت…») بی‌سروصدا آن فیلد را از درخواست حذف می‌کرد.
    const submitter = e.submitter;
    if (submitter && submitter.tagName === "BUTTON" && submitter.name) {
      const hidden = document.createElement("input");
      hidden.type = "hidden";
      hidden.name = submitter.name;
      hidden.value = submitter.value;
      form.appendChild(hidden);
    }

    const submitters = form.querySelectorAll('button[type="submit"], input[type="submit"]');
    const isGet = (form.getAttribute("method") || "get").toLowerCase() === "get";
    const defaultLabel = isGet ? "در حال جستجو…" : "در حال ثبت…";

    submitters.forEach(function (btn) {
      if (btn.disabled) return;
      const label = btn.getAttribute("data-loading-text") || defaultLabel;
      btn.classList.add("is-loading");
      btn.disabled = true;
      if (btn.tagName === "BUTTON") {
        btn.dataset.originalHtml = btn.innerHTML;
        btn.innerHTML = '<span class="btn-spinner" aria-hidden="true"></span>' + label;
      } else {
        btn.dataset.originalHtml = btn.value;
        btn.value = label;
      }
    });

    // شبکه‌ی خیلی کند یا خطای بی‌صدا: بعد از ۲۰ ثانیه دکمه‌ها را برگردان تا کاربر گیر نکند
    window.setTimeout(function () {
      submitters.forEach(resetLoadingButton);
    }, 20000);
  });

  // اگر کاربر با دکمه‌ی Back مرورگر به این صفحه از bfcache برگشت
  window.addEventListener("pageshow", function () {
    document.querySelectorAll(".is-loading").forEach(resetLoadingButton);
  });
}

function resetLoadingButton(btn) {
  if (btn.dataset.originalHtml === undefined) return;
  btn.disabled = false;
  btn.classList.remove("is-loading");
  if (btn.tagName === "BUTTON") {
    btn.innerHTML = btn.dataset.originalHtml;
  } else {
    btn.value = btn.dataset.originalHtml;
  }
  delete btn.dataset.originalHtml;
}

// ---- بستن مودال روند مهارت با کلید Escape ------------------------------
document.addEventListener("keydown", function (e) {
  if (e.key !== "Escape") return;
  document.querySelectorAll(".skill-modal:not([hidden])").forEach(function (modal) {
    modal.hidden = true;
  });
});
