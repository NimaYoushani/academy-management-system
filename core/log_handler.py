import logging


class DatabaseErrorHandler(logging.Handler):
    """خطاهای سطح ERROR/CRITICAL (مثل استثناهای ۵۰۰) را در جدول SystemErrorLog ذخیره می‌کند.

    از django.request logger استفاده می‌کند که Django به‌صورت پیش‌فرض هر ۵۰۰ اینترنال
    سرور را به آن می‌فرستد؛ بنابراین نیازی به تغییر کد ویوها نیست.
    """

    def emit(self, record):
        try:
            from django.db import connections
            from .models import SystemErrorLog

            # اگر دیتابیس در دسترس نباشد (مثلاً موقع migrate)، از ثبت صرف‌نظر کن
            if not connections["default"].introspection.table_names():
                return

            request = getattr(record, "request", None)
            user = None
            path, method = "", ""
            if request is not None:
                path = getattr(request, "path", "")
                method = getattr(request, "method", "")
                if getattr(request, "user", None) and request.user.is_authenticated:
                    user = request.user

            SystemErrorLog.objects.create(
                level="critical" if record.levelno >= logging.CRITICAL else "error",
                message=self.format(record),
                path=path, method=method,
                traceback=record.exc_text or "",
                user=user,
            )
        except Exception:
            # هرگز نباید ثبت خطا خودش باعث کرش سیستم شود
            pass
