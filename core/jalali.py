"""
تبدیل تاریخ میلادی به شمسی برای نمایش در کل پلتفرم.

نکته: در دیتابیس و منطق داخلی برنامه، تمام تاریخ‌ها همچنان میلادی (Gregorian)
ذخیره و پردازش می‌شوند — این ماژول فقط لایه‌ی *نمایش* را شمسی می‌کند تا هیچ‌کدام
از محاسبات، فرم‌های HTML5 date، یا کوئری‌های URL (که به تاریخ میلادی ISO نیاز
دارند) دست‌نخورده باقی بمانند.
"""
import datetime

import jdatetime
from django.utils import timezone

PERSIAN_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

# ترتیب دقیقاً مطابق weekday() کتابخانه jdatetime (شنبه=۰) و هم‌راستا با
# WEEKDAY_CHOICES در classes/models.py
PERSIAN_WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]


def _coerce(value):
    """ورودی را به (jdatetime.date, hour|None, minute|None) تبدیل می‌کند."""
    if value in (None, ""):
        return None, None, None

    if isinstance(value, str):
        try:
            value = datetime.date.fromisoformat(value[:10])
        except ValueError:
            return None, None, None

    if isinstance(value, datetime.datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return jdatetime.date.fromgregorian(date=value.date()), value.hour, value.minute

    if isinstance(value, datetime.date):
        return jdatetime.date.fromgregorian(date=value), None, None

    return None, None, None


def jalali_format(value, fmt="Y/m/d"):
    """معادلِ فیلتر |date با همان کاراکترهای Y m d H i l M، اما در تقویم شمسی."""
    jd, hour, minute = _coerce(value)
    if jd is None:
        return ""
    out = []
    for ch in fmt:
        if ch == "Y":
            out.append(f"{jd.year:04d}")
        elif ch == "m":
            out.append(f"{jd.month:02d}")
        elif ch == "d":
            out.append(f"{jd.day:02d}")
        elif ch == "l":
            out.append(PERSIAN_WEEKDAYS[jd.weekday()])
        elif ch == "M":
            out.append(PERSIAN_MONTHS[jd.month - 1])
        elif ch == "H":
            out.append(f"{hour:02d}" if hour is not None else "")
        elif ch == "i":
            out.append(f"{minute:02d}" if minute is not None else "")
        else:
            out.append(ch)
    return "".join(out)


def jalali_str(value, fmt="%Y/%m/%d"):
    """برای استفاده در کد پایتون (strftime وار) — خروجی CSV/Excel/PDF."""
    jd, hour, minute = _coerce(value)
    if jd is None:
        return ""
    out = fmt
    out = out.replace("%Y", f"{jd.year:04d}")
    out = out.replace("%m", f"{jd.month:02d}")
    out = out.replace("%d", f"{jd.day:02d}")
    out = out.replace("%H", f"{hour:02d}" if hour is not None else "")
    out = out.replace("%M", f"{minute:02d}" if minute is not None else "")
    return out


def jalali_month_buckets(n=6, today=None):
    """
    n سطلِ «ماه شمسی» را از قدیم به جدید برمی‌گرداند (آخرین سطل = ماه جاری)،
    هرکدام همراه بازه‌ی میلادی نیم‌باز [start, end) متناظرش برای کوئری در ORM
    (چون در دیتابیس تاریخ‌ها میلادی ذخیره می‌شوند) و برچسب فارسی ماه.

    برای نمودارهایی مثل «روند ثبت‌نام ماهانه» استفاده می‌شود؛ چون ماه‌های شمسی
    دقیقاً روی ماه‌های میلادی نمی‌افتند، سطل‌بندی مستقیماً بر اساس تقویم شمسی
    انجام می‌شود تا با نحوه‌ی نمایش تاریخ در بقیه‌ی برنامه هم‌خوان باشد.
    """
    today = today or timezone.localdate()
    jtoday = jdatetime.date.fromgregorian(date=today)
    y, m = jtoday.year, jtoday.month

    buckets = []
    for _ in range(n):
        start = jdatetime.date(y, m, 1).togregorian()
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        end = jdatetime.date(ny, nm, 1).togregorian()
        buckets.append({"label": PERSIAN_MONTHS[m - 1], "year": y, "month": m, "start": start, "end": end})
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)

    buckets.reverse()
    return buckets
