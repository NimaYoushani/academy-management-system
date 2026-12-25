import io
import json
import tempfile

from django.contrib import messages
from django.core import management
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone

from accounts.decorators import admin_required
from .middleware import log_action

# اپ‌های داده‌ای که در بکاپ گنجانده می‌شوند (خارج از session/contenttypes/admin log)
BACKUP_APPS = [
    "accounts", "students", "courses", "classes", "evaluations",
    "attendance", "equipment", "core",
]


@admin_required
def backup_download(request):
    buffer = io.StringIO()
    management.call_command(
        "dumpdata", *BACKUP_APPS, natural_foreign=True, natural_primary=False,
        indent=2, stdout=buffer,
    )
    content = buffer.getvalue()

    filename = f"backup-{timezone.now().strftime('%Y%m%d-%H%M')}.json"
    response = HttpResponse(content, content_type="application/json")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    log_action(request, action="export", section="Backup", description=f"دانلود پشتیبان ({filename})")
    return response


@admin_required
def backup_restore(request):
    if request.method == "POST":
        confirm_text = request.POST.get("confirm_text", "").strip()
        uploaded = request.FILES.get("file")

        if confirm_text != "بازیابی اطلاعات":
            messages.error(request, 'برای تایید، عبارت «بازیابی اطلاعات» را دقیقاً وارد کنید.')
            return redirect("backup:restore")
        if not uploaded:
            messages.error(request, "فایل بکاپ (JSON) را انتخاب کنید.")
            return redirect("backup:restore")

        try:
            raw = uploaded.read()
            json.loads(raw)  # اعتبارسنجی اولیه فرمت JSON قبل از اجرای loaddata
        except (json.JSONDecodeError, UnicodeDecodeError):
            messages.error(request, "فایل انتخاب‌شده یک JSON معتبر نیست.")
            return redirect("backup:restore")

        try:
            with tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            management.call_command("loaddata", tmp_path)
        except Exception as e:
            log_action(request, action="update", section="Backup", status="failed",
                       description=f"بازیابی ناموفق: {e}")
            messages.error(request, f"بازیابی با خطا مواجه شد: {e}")
            return redirect("backup:restore")

        log_action(request, action="update", section="Backup", description="بازیابی موفق از فایل بکاپ")
        messages.success(request, "اطلاعات با موفقیت بازیابی شد.")
        return redirect("backup:restore")

    return render(request, "core/backup.html")
