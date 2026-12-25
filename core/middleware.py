from django.contrib.contenttypes.models import ContentType

from .models import AuditLog


class AuditLogMiddleware:
    """Logs authenticated login/logout events with IP address.
    Per-object create/update/delete logs are written explicitly in the views
    (so we can capture the before/after values), this middleware only
    handles the request-level IP/user-agent context every log wants.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        return response

    @staticmethod
    def client_ip(request):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")


def log_action(request, *, user=None, action, section="", obj=None, before=None, after=None,
                description="", status="success"):
    content_type, object_id = None, None
    if obj is not None and getattr(obj, "pk", None) is not None:
        content_type = ContentType.objects.get_for_model(obj)
        object_id = obj.pk

    AuditLog.objects.create(
        user=user or (request.user if request.user.is_authenticated else None),
        role_at_time=getattr(user or request.user, "role", ""),
        action=action,
        section=section,
        object_repr=str(obj) if obj is not None else "",
        content_type=content_type,
        object_id=object_id,
        before=before,
        after=after,
        description=description,
        ip_address=AuditLogMiddleware.client_ip(request),
        status=status,
    )


def snapshot_fields(instance, field_names):
    """مقدار فعلی چند فیلد از یک نمونه‌ی مدل را برای مقایسه‌ی بعدی برمی‌گرداند."""
    result = {}
    for name in field_names:
        value = getattr(instance, name, None)
        # مقادیر JSON-friendly (تاریخ/Decimal/FK) به رشته تبدیل می‌شوند
        result[name] = str(value) if value is not None else None
    return result


def diff_fields(request, *, obj, before, field_names, section, action="update", description=""):
    """تفاوت مقادیر یک نمونه‌ی مدل قبل و بعد از ذخیره را در AuditLog ثبت می‌کند.

    نحوه استفاده: پیش از save() با snapshot_fields مقادیر قدیم را بگیرید،
    بعد از save() این تابع را با همان field_names صدا بزنید.
    """
    after = snapshot_fields(obj, field_names)
    if before == after:
        return None
    log_action(request, action=action, section=section, obj=obj, before=before, after=after, description=description)
