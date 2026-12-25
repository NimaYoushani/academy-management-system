// ============================================================
// انتخاب‌گر تاریخ شمسی — Progressive enhancement برای input[type=date]
// مقدار واقعیِ ورودی (برای ارسال به سرور و ولیدیشن جنگو) همیشه میلادی و
// به‌فرمت ISO باقی می‌ماند؛ فقط لایه‌ی نمایشی که کاربر می‌بیند شمسی است.
// ============================================================

(function () {
  "use strict";

  // ---- تبدیل تقویم جلالی <-> میلادی (الگوریتم استاندارد، بدون وابستگی) ----
  function div(a, b) { return Math.trunc(a / b); }
  function mod(a, b) { return a - Math.trunc(a / b) * b; }

  var breaks = [-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178];

  function jalCal(jy) {
    var bl = breaks.length, gy = jy + 621, leapJ = -14, jp = breaks[0], jm, jump, leap, leapG, march, n, i;
    for (i = 1; i < bl; i += 1) {
      jm = breaks[i];
      jump = jm - jp;
      if (jy < jm) break;
      leapJ = leapJ + div(jump, 33) * 8 + div(mod(jump, 33), 4);
      jp = jm;
    }
    n = jy - jp;
    leapJ = leapJ + div(n, 33) * 8 + div(mod(n, 33) + 3, 4);
    if (mod(jump, 33) === 4 && jump - n === 4) leapJ += 1;
    leapG = div(gy, 4) - div((div(gy, 100) + 1) * 3, 4) - 150;
    march = 20 + leapJ - leapG;
    if (jump - n < 6) n = n - jump + div(jump + 4, 33) * 33;
    leap = mod(mod(n + 1, 33) - 1, 4);
    if (leap === -1) leap = 4;
    return { leap: leap, gy: gy, march: march };
  }

  function g2d(gy, gm, gd) {
    var d = div((gy + div(gm - 8, 6) + 100100) * 1461, 4)
      + div(153 * mod(gm + 9, 12) + 2, 5) + gd - 34840408;
    d = d - div(div(gy + 100100 + div(gm - 8, 6), 100) * 3, 4) + 752;
    return d;
  }

  function d2g(jdn) {
    var j, i, gd, gm, gy;
    j = 4 * jdn + 139361631;
    j = j + div(div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908;
    i = div(mod(j, 1461), 4) * 5 + 308;
    gd = div(mod(i, 153), 5) + 1;
    gm = mod(div(i, 153), 12) + 1;
    gy = div(j, 1461) - 100100 + div(8 - gm, 6);
    return { gy: gy, gm: gm, gd: gd };
  }

  function j2d(jy, jm, jd) {
    var r = jalCal(jy);
    return g2d(r.gy, 3, r.march) + (jm - 1) * 31 - div(jm, 7) * (jm - 7) + jd - 1;
  }

  function d2j(jdn) {
    var gy = d2g(jdn).gy, jy = gy - 621, r, jdn1f, jd, jm, k;
    r = jalCal(jy);
    jdn1f = g2d(gy, 3, r.march);
    k = jdn - jdn1f;
    if (k >= 0) {
      if (k <= 185) {
        jm = 1 + div(k, 31);
        jd = mod(k, 31) + 1;
        return { jy: jy, jm: jm, jd: jd };
      }
      k -= 186;
    } else {
      jy -= 1;
      k += 179;
      if (r.leap === 1) k += 1;
    }
    jm = 7 + div(k, 30);
    jd = mod(k, 30) + 1;
    return { jy: jy, jm: jm, jd: jd };
  }

  function toJalaali(gy, gm, gd) { return d2j(g2d(gy, gm, gd)); }
  function toGregorian(jy, jm, jd) { return d2g(j2d(jy, jm, jd)); }
  function jalaaliMonthLength(jy, jm) {
    if (jm <= 6) return 31;
    if (jm <= 11) return 30;
    return jalCal(jy).leap === 0 ? 30 : 29; // اسفند
  }

  var MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  var WEEKDAYS = ["ش", "ی", "د", "س", "چ", "پ", "ج"]; // شنبه ... جمعه

  function pad2(n) { return (n < 10 ? "0" : "") + n; }

  function isoToJalaliText(iso) {
    if (!iso) return "";
    var parts = iso.split("-");
    if (parts.length !== 3) return "";
    var j = toJalaali(parseInt(parts[0], 10), parseInt(parts[1], 10), parseInt(parts[2], 10));
    return j.jy + "/" + pad2(j.jm) + "/" + pad2(j.jd);
  }

  function todayJalali() {
    var now = new Date();
    return toJalaali(now.getFullYear(), now.getMonth() + 1, now.getDate());
  }

  // ---- ساخت پاپ‌آپ تقویم -------------------------------------------------
  var activePopup = null;

  function closePopup() {
    if (activePopup) {
      activePopup.remove();
      activePopup = null;
    }
    document.removeEventListener("mousedown", onDocClick, true);
    document.removeEventListener("keydown", onDocKeydown, true);
  }

  function onDocClick(e) {
    if (activePopup && !activePopup.contains(e.target) && e.target !== activePopup.__trigger) {
      closePopup();
    }
  }
  function onDocKeydown(e) {
    if (e.key === "Escape") closePopup();
  }

  function buildPopup(nativeInput, displayInput) {
    closePopup();

    var initial;
    if (nativeInput.value) {
      var p = nativeInput.value.split("-");
      initial = toJalaali(parseInt(p[0], 10), parseInt(p[1], 10), parseInt(p[2], 10));
    } else {
      initial = todayJalali();
    }
    var viewYear = initial.jy, viewMonth = initial.jm;
    var selected = nativeInput.value ? { jy: initial.jy, jm: initial.jm, jd: initial.jd } : null;

    var pop = document.createElement("div");
    pop.className = "jalali-cal-popup";
    pop.__trigger = displayInput;

    function render() {
      pop.innerHTML = "";

      var head = document.createElement("div");
      head.className = "jalali-cal-head";

      var prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "jalali-cal-nav";
      prevBtn.textContent = "‹";
      prevBtn.setAttribute("aria-label", "ماه قبل");
      prevBtn.addEventListener("click", function () {
        viewMonth -= 1;
        if (viewMonth < 1) { viewMonth = 12; viewYear -= 1; }
        render();
      });

      var nextBtn = document.createElement("button");
      nextBtn.type = "button";
      nextBtn.className = "jalali-cal-nav";
      nextBtn.textContent = "›";
      nextBtn.setAttribute("aria-label", "ماه بعد");
      nextBtn.addEventListener("click", function () {
        viewMonth += 1;
        if (viewMonth > 12) { viewMonth = 1; viewYear += 1; }
        render();
      });

      // به‌جای عنوان ثابتِ فقط-متنی («مرداد ۱۴۰۵»)، دو فهرست کشویی ماه و سال —
      // چون برای تاریخ‌هایی مثل تاریخ تولد که ممکن است چند دهه عقب‌تر باشد، رفتن
      // ماه‌به‌ماه با فلش‌ها بسیار کند و خسته‌کننده است؛ با این فهرست‌ها می‌شود
      // مستقیم به هر سال/ماهی پرید. فلش‌ها هم برای جابه‌جایی سریع یک‌ماهه باقی
      // مانده‌اند (بعد از رسیدن نزدیک هدف با فهرست، مفیدند).
      var monthSelect = document.createElement("select");
      monthSelect.className = "jalali-cal-select jalali-cal-select-month";
      monthSelect.setAttribute("aria-label", "ماه");
      MONTHS.forEach(function (m, idx) {
        var opt = document.createElement("option");
        opt.value = String(idx + 1);
        opt.textContent = m;
        if (idx + 1 === viewMonth) opt.selected = true;
        monthSelect.appendChild(opt);
      });
      monthSelect.addEventListener("change", function () {
        viewMonth = parseInt(monthSelect.value, 10);
        render();
      });
      monthSelect.addEventListener("click", function (e) { e.stopPropagation(); });

      var yearSelect = document.createElement("select");
      yearSelect.className = "jalali-cal-select jalali-cal-select-year";
      yearSelect.setAttribute("aria-label", "سال");
      // بازه‌ی ۱۰۰ سال قبل تا ۱۰ سال بعدِ سال جاری — هم تاریخ تولد هرکسی را
      // پوشش می‌دهد، هم تاریخ‌های آینده‌ی نه‌چندان دور (مثل تاریخ شروع کلاس).
      var thisJalaliYear = todayJalali().jy;
      var minYear = thisJalaliYear - 100;
      var maxYear = thisJalaliYear + 10;
      // اگر تاریخِ از قبل انتخاب‌شده بیرون از این بازه بود (داده‌ی قدیمی/غیرعادی)، بازه را باز می‌کنیم
      if (viewYear < minYear) minYear = viewYear;
      if (viewYear > maxYear) maxYear = viewYear;
      for (var y = maxYear; y >= minYear; y--) {
        var yopt = document.createElement("option");
        yopt.value = String(y);
        yopt.textContent = String(y);
        if (y === viewYear) yopt.selected = true;
        yearSelect.appendChild(yopt);
      }
      yearSelect.addEventListener("change", function () {
        viewYear = parseInt(yearSelect.value, 10);
        render();
      });
      yearSelect.addEventListener("click", function (e) { e.stopPropagation(); });

      var selects = document.createElement("div");
      selects.className = "jalali-cal-selects";
      selects.appendChild(monthSelect);
      selects.appendChild(yearSelect);

      // در RTL، دکمه‌ی «ماه بعد» باید سمت چپ باشد
      head.appendChild(nextBtn);
      head.appendChild(selects);
      head.appendChild(prevBtn);
      pop.appendChild(head);

      var grid = document.createElement("div");
      grid.className = "jalali-cal-grid";

      WEEKDAYS.forEach(function (w) {
        var el = document.createElement("div");
        el.className = "jalali-cal-wd";
        el.textContent = w;
        grid.appendChild(el);
      });

      // شنبه = ستون اول؛ محاسبه‌ی آفست روز اول ماه با تبدیل به میلادی و JS Date.getDay()
      var firstGregorian = toGregorian(viewYear, viewMonth, 1);
      var jsDate = new Date(Date.UTC(firstGregorian.gy, firstGregorian.gm - 1, firstGregorian.gd));
      var jsDay = jsDate.getUTCDay(); // 0=یکشنبه ... 6=شنبه
      var offset = (jsDay + 1) % 7; // 0=شنبه ... 6=جمعه

      for (var i = 0; i < offset; i++) {
        var empty = document.createElement("div");
        empty.className = "jalali-cal-day jalali-cal-day-empty";
        grid.appendChild(empty);
      }

      var monthLen = jalaaliMonthLength(viewYear, viewMonth);
      var t = todayJalali();

      for (var d = 1; d <= monthLen; d++) {
        (function (day) {
          var cell = document.createElement("button");
          cell.type = "button";
          cell.className = "jalali-cal-day";
          cell.textContent = day;
          if (selected && selected.jy === viewYear && selected.jm === viewMonth && selected.jd === day) {
            cell.classList.add("is-selected");
          }
          if (t.jy === viewYear && t.jm === viewMonth && t.jd === day) {
            cell.classList.add("is-today");
          }
          cell.addEventListener("click", function () {
            var g = toGregorian(viewYear, viewMonth, day);
            var iso = g.gy + "-" + pad2(g.gm) + "-" + pad2(g.gd);
            nativeInput.value = iso;
            nativeInput.dispatchEvent(new Event("change", { bubbles: true }));
            displayInput.value = viewYear + "/" + pad2(viewMonth) + "/" + pad2(day);
            closePopup();
          });
          grid.appendChild(cell);
        })(d);
      }

      pop.appendChild(grid);

      var footer = document.createElement("div");
      footer.className = "jalali-cal-footer";
      var todayBtn = document.createElement("button");
      todayBtn.type = "button";
      todayBtn.className = "jalali-cal-today-btn";
      todayBtn.textContent = "امروز";
      todayBtn.addEventListener("click", function () {
        var tt = todayJalali();
        var g = toGregorian(tt.jy, tt.jm, tt.jd);
        var iso = g.gy + "-" + pad2(g.gm) + "-" + pad2(g.gd);
        nativeInput.value = iso;
        nativeInput.dispatchEvent(new Event("change", { bubbles: true }));
        displayInput.value = tt.jy + "/" + pad2(tt.jm) + "/" + pad2(tt.jd);
        closePopup();
      });
      var clearBtn = document.createElement("button");
      clearBtn.type = "button";
      clearBtn.className = "jalali-cal-clear-btn";
      clearBtn.textContent = "پاک کردن";
      clearBtn.addEventListener("click", function () {
        nativeInput.value = "";
        nativeInput.dispatchEvent(new Event("change", { bubbles: true }));
        displayInput.value = "";
        closePopup();
      });
      footer.appendChild(todayBtn);
      footer.appendChild(clearBtn);
      pop.appendChild(footer);
    }

    render();
    document.body.appendChild(pop);
    positionPopup(pop, displayInput);
    activePopup = pop;

    setTimeout(function () {
      document.addEventListener("mousedown", onDocClick, true);
      document.addEventListener("keydown", onDocKeydown, true);
    }, 0);
  }

  function positionPopup(pop, anchor) {
    var rect = anchor.getBoundingClientRect();
    var top = rect.bottom + window.scrollY + 6;
    var left = rect.left + window.scrollX;
    var popWidth = 268;

    // اطمینان از اینکه پاپ‌آپ از عرض صفحه (به‌خصوص موبایل) بیرون نزند
    if (left + popWidth > window.scrollX + document.documentElement.clientWidth - 8) {
      left = window.scrollX + document.documentElement.clientWidth - popWidth - 8;
    }
    if (left < 8) left = 8;

    pop.style.position = "absolute";
    pop.style.top = top + "px";
    pop.style.left = left + "px";
  }

  function enhance(nativeInput) {
    if (nativeInput.__jalaliEnhanced) return;
    nativeInput.__jalaliEnhanced = true;

    var wrap = document.createElement("span");
    wrap.className = "jalali-date-wrap";
    if (nativeInput.getAttribute("style")) {
      wrap.setAttribute("style", nativeInput.getAttribute("style"));
    }
    nativeInput.parentNode.insertBefore(wrap, nativeInput);
    wrap.appendChild(nativeInput);
    nativeInput.classList.add("jalali-native-input");
    nativeInput.removeAttribute("style");
    nativeInput.tabIndex = -1;

    var display = document.createElement("input");
    display.type = "text";
    display.className = nativeInput.className.replace("jalali-native-input", "").trim() || "form-input";
    display.classList.add("jalali-display-input");
    display.setAttribute("readonly", "readonly");
    display.setAttribute("placeholder", "انتخاب تاریخ");
    display.setAttribute("autocomplete", "off");
    display.value = isoToJalaliText(nativeInput.value);
    if (nativeInput.disabled) display.disabled = true;

    // آیکون تقویم به‌صورت SVG داخلی (نه اموجی): رندر اموجی به فونت/سیستم‌عامل کاربر
    // وابسته است و ممکن است به شکل یک نویسه‌ی نامرتبط یا نامفهوم نمایش داده شود؛
    // SVG با currentColor همیشه یکسان و هم‌رنگ با تم برنامه رندر می‌شود.
    var icon = document.createElement("span");
    icon.className = "jalali-date-icon";
    icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="5" width="17" height="16" rx="2.2"/><path d="M3.5 9.5h17"/><path d="M8 3v3.6M16 3v3.6"/></svg>';
    icon.setAttribute("aria-hidden", "true");

    wrap.appendChild(display);
    wrap.appendChild(icon);

    function openHandler() {
      if (display.disabled) return;
      buildPopup(nativeInput, display);
    }
    display.addEventListener("click", openHandler);
    icon.addEventListener("click", openHandler);

    // اگر فرم به‌صورت برنامه‌نویسی‌شده مقدار input اصلی را عوض کرد (مثلاً reset فرم)
    nativeInput.addEventListener("change", function () {
      display.value = isoToJalaliText(nativeInput.value);
    });
  }

  function enhanceAll(root) {
    var inputs = (root || document).querySelectorAll('input[type="date"]:not([data-no-jalali])');
    inputs.forEach(enhance);
  }

  document.addEventListener("DOMContentLoaded", function () {
    enhanceAll(document);
  });

  // برای فرم‌هایی که بعداً به‌صورت پویا اضافه می‌شوند (مثلاً formset جدید)
  window.enhanceJalaliDateInputs = enhanceAll;
})();
