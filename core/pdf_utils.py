"""ابزار مشترک تولید PDF فارسی (راست‌به‌چپ) با reportlab.

از فونت Vazirmatn (همان فونت وب‌سایت) به همراه arabic_reshaper و python-bidi
برای شکل‌دهی درست حروف فارسی استفاده می‌کند. این روش کاملاً پایتونی است و
هیچ وابستگی سیستمی (مثل wkhtmltopdf یا مرورگر headless) ندارد؛ بنابراین
روی هاست اشتراکی (cPanel) هم بدون مشکل نصب می‌شود.
"""
import os

import arabic_reshaper
from bidi.algorithm import get_display
from django.conf import settings
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = os.path.join(settings.BASE_DIR, "static", "fonts")
_FONTS_REGISTERED = False


def register_fonts():
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    pdfmetrics.registerFont(TTFont("Vazirmatn", os.path.join(FONT_DIR, "Vazirmatn-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Vazirmatn-Bold", os.path.join(FONT_DIR, "Vazirmatn-Bold.ttf")))
    _FONTS_REGISTERED = True


def rtl(text):
    """متن فارسی/عربی را برای نمایش صحیح در PDF آماده می‌کند."""
    if text is None:
        return ""
    text = str(text)
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def wrap_rtl_lines(text, font_name, font_size, max_width):
    """
    متن فارسیِ چندکلمه‌ای را برای رسم راست‌چین در PDF، به چند خط می‌شکند.

    نکته‌ی مهم: reshape/bidi باید روی هر خطِ *نهایی* (بعد از تصمیم‌گیری محل
    شکستن خط) اعمال شود، نه روی کل متن از قبل — وگرنه ترتیب کلمات در هر خط
    به‌هم می‌ریزد. اینجا شکستن خط بر اساس ترتیب منطقی (اصلی) کلمات انجام
    می‌شود و عرض هر خط با اندازه‌گیری نسخه‌ی shape‌شده‌ی همان خط سنجیده
    می‌شود؛ خروجی، لیستی از رشته‌های آماده برای drawRightString است.
    """
    if not text:
        return []
    lines = []
    for paragraph in str(text).splitlines() or [""]:
        words = paragraph.split(" ")
        current = []
        for word in words:
            if not word:
                continue
            trial = current + [word]
            shaped_trial = rtl(" ".join(trial))
            if not current or stringWidth(shaped_trial, font_name, font_size) <= max_width:
                current = trial
            else:
                lines.append(rtl(" ".join(current)))
                current = [word]
        lines.append(rtl(" ".join(current)) if current else "")
    return lines
