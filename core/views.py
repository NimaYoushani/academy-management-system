from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import render, redirect

from accounts.decorators import admin_required
from .forms import SchoolSettingsForm
from .middleware import log_action, snapshot_fields, diff_fields
from .models import SchoolSettings

SETTINGS_TRACKED_FIELDS = [
    "name", "manager_name", "phone", "email", "passing_grade", "exam_weight", "teacher_weight", "mentor_weight",
    "attendance_weight", "mild_decline_weeks", "severe_decline_weeks", "mild_growth_weeks",
    "strong_growth_weeks", "decline_growth_threshold", "attendance_managed_by",
    "min_class_capacity", "max_class_capacity", "default_sessions_count", "max_login_attempts",
    "sms_enabled",
]


@admin_required
def settings_edit(request):
    instance = SchoolSettings.load()
    if request.method == "POST":
        before = snapshot_fields(instance, SETTINGS_TRACKED_FIELDS)
        form = SchoolSettingsForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            diff_fields(request, obj=instance, before=before, field_names=SETTINGS_TRACKED_FIELDS,
                        section="System Settings")
            messages.success(request, "تنظیمات آموزشگاه با موفقیت ذخیره شد.")
            return redirect("settings:settings_edit")
    else:
        form = SchoolSettingsForm(instance=instance)
    return render(request, "core/settings_form.html", {"form": form, "instance": instance})



def service_worker(request):
    """
    Service Worker را از ریشه‌ی سایت (/sw.js) سرو می‌کند — نه از /static/ —
    تا scope آن کل سایت را پوشش دهد و بتواند برای همه‌ی صفحات push دریافت کند.
    """
    sw_path = settings.BASE_DIR / "static" / "sw.js"
    with open(sw_path, "r", encoding="utf-8") as f:
        content = f.read()
    return HttpResponse(content, content_type="application/javascript")
