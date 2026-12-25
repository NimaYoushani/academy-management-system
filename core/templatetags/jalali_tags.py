from django import template

from core.jalali import jalali_format

register = template.Library()


@register.filter(name="jalali")
def jalali(value, arg="Y/m/d"):
    """
    نمایش تاریخ به شمسی — دقیقاً هم‌نحو با فیلتر توکار |date، مثال:
        {{ obj.created_at|jalali:"Y/m/d H:i" }}
        {{ obj.some_date|jalali }}  {# پیش‌فرض: Y/m/d #}
    """
    return jalali_format(value, arg)


@register.filter(name="get_item")
def get_item(mapping, key):
    """دسترسی به دیکشنری با کلید متغیر در تمپلیت: {{ mydict|get_item:key }}"""
    if mapping is None:
        return None
    try:
        return mapping.get(key)
    except AttributeError:
        return None


_GENDER_FA = {"male": "پسر", "female": "دختر"}
_LEVEL_FA = {"beginner": "مقدماتی", "intermediate": "متوسط", "advanced": "پیشرفته"}


@register.filter(name="gender_fa")
def gender_fa(code):
    """کد ذخیره‌شدهٔ جنسیت (male/female) را به برچسب فارسی تبدیل می‌کند."""
    return _GENDER_FA.get(code, code)


@register.filter(name="level_fa")
def level_fa(code):
    """کد ذخیره‌شدهٔ سطح (beginner/...) را به برچسب فارسی تبدیل می‌کند."""
    return _LEVEL_FA.get(code, code)
