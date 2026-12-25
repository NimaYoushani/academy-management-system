import csv

from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from accounts.decorators import admin_required
from accounts.models import User
from .middleware import log_action
from .models import AuditLog, SystemErrorLog
from .jalali import jalali_str

ACTION_LABELS = {
    "create": "ایجاد", "update": "ویرایش", "delete": "حذف", "status_change": "تغییر وضعیت",
    "login": "ورود", "logout": "خروج", "export": "خروجی گرفتن",
}
ROLE_LABELS = dict(User.Role.choices)


def _filtered_logs(request):
    logs = AuditLog.objects.select_related("user")
    filters = {
        "q": request.GET.get("q", "").strip(),
        "user": request.GET.get("user", ""),
        "role": request.GET.get("role", ""),
        "action": request.GET.get("action", ""),
        "section": request.GET.get("section", ""),
        "status": request.GET.get("status", ""),
        "date_from": request.GET.get("date_from", ""),
        "date_to": request.GET.get("date_to", ""),
    }
    if filters["q"]:
        logs = logs.filter(Q(object_repr__icontains=filters["q"]) | Q(description__icontains=filters["q"]))
    if filters["user"]:
        logs = logs.filter(user_id=filters["user"])
    if filters["role"]:
        logs = logs.filter(role_at_time=filters["role"])
    if filters["action"]:
        logs = logs.filter(action=filters["action"])
    if filters["section"]:
        logs = logs.filter(section=filters["section"])
    if filters["status"]:
        logs = logs.filter(status=filters["status"])
    if filters["date_from"]:
        logs = logs.filter(created_at__date__gte=filters["date_from"])
    if filters["date_to"]:
        logs = logs.filter(created_at__date__lte=filters["date_to"])
    return logs.order_by("-created_at"), filters


@admin_required
def audit_log_list(request):
    logs, filters = _filtered_logs(request)

    today = timezone.now().date()
    stats = {
        "today_count": AuditLog.objects.filter(created_at__date=today).count(),
        "failed_logins_today": AuditLog.objects.filter(created_at__date=today, action="login", status="failed").count(),
        "total_count": AuditLog.objects.count(),
    }

    paginator = Paginator(logs, 40)
    page_obj = paginator.get_page(request.GET.get("page"))
    for log in page_obj:
        log.action_label = ACTION_LABELS.get(log.action, log.action)
        log.role_label = ROLE_LABELS.get(log.role_at_time, log.role_at_time or "—")

    querystring = request.GET.copy()
    querystring.pop("page", None)

    section_choices = (
        AuditLog.objects.exclude(section="").order_by("section").values_list("section", flat=True).distinct()
    )
    user_choices = User.objects.filter(audit_logs__isnull=False).distinct().order_by("username")

    return render(request, "core/audit_log_list.html", {
        "page_obj": page_obj,
        "filters": filters,
        "stats": stats,
        "action_choices": ACTION_LABELS.items(),
        "role_choices": User.Role.choices,
        "section_choices": section_choices,
        "status_choices": AuditLog.STATUS_CHOICES,
        "user_choices": user_choices,
        "querystring": querystring.urlencode(),
    })


@admin_required
def audit_log_export(request):
    logs, _ = _filtered_logs(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="audit-log.csv"'
    response.write("\ufeff")  # BOM so Excel opens Persian text correctly
    writer = csv.writer(response)
    writer.writerow(["تاریخ (شمسی)", "کاربر", "نقش", "نوع عملیات", "بخش", "شیء", "وضعیت", "IP", "توضیحات"])
    count = 0
    for log in logs[:5000]:
        writer.writerow([
            jalali_str(log.created_at, "%Y/%m/%d %H:%M"),
            log.user.username if log.user else "—",
            ROLE_LABELS.get(log.role_at_time, log.role_at_time),
            ACTION_LABELS.get(log.action, log.action),
            log.section, log.object_repr,
            "موفق" if log.status == "success" else "ناموفق",
            log.ip_address or "", log.description,
        ])
        count += 1
    log_action(request, action="export", section="Audit Log", description=f"خروجی CSV — {count} رکورد")
    return response


@admin_required
def entity_history(request, app_label, model_name, object_id):
    """تاریخچه‌ی کامل تغییرات یک رکورد خاص (مثلاً یک دانش‌آموز یا یک دوره)."""
    try:
        content_type = ContentType.objects.get(app_label=app_label, model=model_name)
    except ContentType.DoesNotExist:
        raise Http404("نوع موجودیت نامعتبر است.")

    logs = AuditLog.objects.filter(content_type=content_type, object_id=object_id).select_related("user")
    for log in logs:
        log.action_label = ACTION_LABELS.get(log.action, log.action)
        log.role_label = ROLE_LABELS.get(log.role_at_time, log.role_at_time or "—")

    obj = content_type.get_object_for_this_type(pk=object_id) if content_type.model_class().objects.filter(pk=object_id).exists() else None

    return render(request, "core/entity_history.html", {
        "logs": logs, "object_repr": str(obj) if obj else logs.first().object_repr if logs else "—",
        "app_label": app_label, "model_name": model_name, "object_id": object_id,
    })


@admin_required
def system_error_list(request):
    status = request.GET.get("status", "unresolved")
    errors = SystemErrorLog.objects.select_related("user")
    if status == "unresolved":
        errors = errors.filter(is_resolved=False)
    elif status == "resolved":
        errors = errors.filter(is_resolved=True)

    paginator = Paginator(errors, 30)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "core/system_error_list.html", {
        "page_obj": page_obj, "status": status,
        "unresolved_count": SystemErrorLog.objects.filter(is_resolved=False).count(),
    })


@admin_required
def system_error_resolve(request, pk):
    error = get_object_or_404(SystemErrorLog, pk=pk)
    if request.method == "POST":
        error.is_resolved = True
        error.save(update_fields=["is_resolved"])
        messages.success(request, "خطا به‌عنوان بررسی‌شده علامت خورد.")
    return redirect("audit:system_error_list")
