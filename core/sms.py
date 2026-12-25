"""ارسال پیامک از طریق وب‌سرویس کاوه‌نگار (Kavenegar).
مستندات: https://kavenegar.com/rest.html

این ماژول یک wrapper ساده روی REST API کاوه‌نگار است (بدون نیاز به SDK
خارجی — فقط `requests`)، برگرفته از پروژه‌ی «کارنامه» (آموزشگاه زبان) که
همین روش را برای ارسال پیامک کارنامه، غیبت/تاخیر و اطلاعیه استفاده می‌کند.
"""
import requests


class SMSError(Exception):
    """خطای ارسال پیامک — پیام آن مستقیماً قابل نمایش به کاربر است."""
    pass


def render_sms_template(template: str, **variables) -> str:
    """
    جایگزینی متغیرها در متنِ قابل‌ویرایشِ پیامک (SchoolSettings.sms_tpl_*).

    نگهدارنده‌ها به شکل {نام} داخل متن نوشته می‌شوند، مثل:
        "{school}\\n\\nغیبت {student} در کلاس {class} در تاریخ {date} ثبت شد."

    عمداً از str.format() استفاده نشده: چون ادمین خودش این متن را از پنل
    تنظیمات ویرایش می‌کند، ممکن است یک آکولاد تنهای اشتباهی تایپ کند —
    format() در آن صورت با KeyError کرش می‌کند. اینجا صرفاً جایگزینی متنی
    ساده انجام می‌شود، پس هر متن دلخواهی (even با آکولاد اضافه) بدون خطا
    پردازش می‌شود؛ نگهدارنده‌های ناشناخته هم دست‌نخورده در متن باقی می‌مانند.
    """
    if not template:
        return ""
    result = template
    for key, value in variables.items():
        result = result.replace("{" + key + "}", "" if value is None else str(value))
    return result


# کدهای خطای رایج کاوه‌نگار: https://kavenegar.com/rest.html#errors
_KNOWN_ERRORS = {
    401: "حساب کاوه‌نگار غیرفعال شده است.",
    402: "کلید API نامعتبر است.",
    403: "دسترسی برای این متد مجاز نیست.",
    404: "متد یا سرویس درخواستی پیدا نشد.",
    405: "متد ارسال (GET/POST) اشتباه است.",
    406: "پارامتر‌های ارسالی ناقص هستند.",
    407: "اعتبار حساب کافی نیست. لطفاً شارژ کنید.",
    409: "سرور قبول درخواست را نکرد (احتمالاً متن پیامک حاوی کلمه فیلتر شده است).",
    411: "شماره گیرنده نامعتبر است.",
    412: "شماره ارسال‌کننده (خط) نامعتبر است.",
}


def send_sms(api_key: str, sender: str, receptor: str, message: str, timeout: int = 10) -> dict:
    """
    یک پیامک متنی آزاد ارسال می‌کند.

    Args:
        api_key:  کلید API حساب کاوه‌نگار (از پنل کاربری).
        sender:   شماره خط ارسال‌کننده (خط خدماتی/اختصاصی آموزشگاه).
        receptor: شماره موبایل گیرنده، مثل 09121234567.
        message:  متن پیامک (فارسی مجاز است).

    Returns:
        دیکشنری حاوی messageid, status, statustext, ... (طبق پاسخ کاوه‌نگار)

    Raises:
        SMSError: اگر کلید API نامعتبر بود، اعتبار حساب کافی نبود،
                  شماره گیرنده نامعتبر بود یا مشکل شبکه‌ای رخ داد.
    """
    if not api_key:
        raise SMSError("کلید API کاوه‌نگار در تنظیمات آموزشگاه وارد نشده است.")
    if not receptor:
        raise SMSError("شماره گیرنده نامعتبر است.")

    url = f"https://api.kavenegar.com/v1/{api_key}/sms/send.json"
    params = {"receptor": receptor, "message": message}
    if sender:
        params["sender"] = sender

    try:
        resp = requests.post(url, data=params, timeout=timeout)
    except requests.exceptions.Timeout:
        raise SMSError("اتصال به سرویس پیامک با تاخیر مواجه شد. دوباره تلاش کنید.")
    except requests.exceptions.ConnectionError:
        raise SMSError("اتصال اینترنت برقرار نیست یا سرویس پیامک در دسترس نیست.")
    except requests.exceptions.RequestException as e:
        raise SMSError(f"خطای ارتباط با سرویس پیامک: {e}")

    try:
        data = resp.json()
    except ValueError:
        raise SMSError("پاسخ نامعتبر از سرویس پیامک دریافت شد.")

    ret = data.get("return", {})
    status_code = ret.get("status")

    if status_code != 200:
        msg = _KNOWN_ERRORS.get(status_code, ret.get("message", "خطای نامشخص از سرویس پیامک"))
        raise SMSError(msg)

    entries = data.get("entries") or []
    return entries[0] if entries else {}


def resolve_parent_phone(student):
    """اولین شماره‌ی معتبر خانواده را برمی‌گرداند: موبایل والد ← پدر ← مادر ← خودِ دانش‌آموز."""
    for value in (
        getattr(student, "parent_phone", ""),
        getattr(student, "father_phone", ""),
        getattr(student, "mother_phone", ""),
        getattr(student, "phone", ""),
    ):
        if value:
            return value
    return ""
