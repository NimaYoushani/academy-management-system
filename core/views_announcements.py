from django.contrib import messages
from django.shortcuts import render, redirect

from accounts.decorators import admin_required
from .forms import AnnouncementForm
from .middleware import log_action
from .models import Announcement, SchoolSettings
from .sms import send_sms, resolve_parent_phone, SMSError


@admin_required
def announcement_list(request):
    announcements = Announcement.objects.prefetch_related("classes").all()[:50]
    return render(request, "core/announcement_list.html", {"announcements": announcements})


@admin_required
def announcement_create(request):
    """
    ساخت و ارسال اطلاعیه گروهی — مدیر عنوان + متن دلخواه می‌نویسد، یک یا چند
    کلاس (یا «ارسال به همه») را انتخاب می‌کند، و پیامک متنی آزاد برای
    دانش‌آموزان همان کلاس‌ها ارسال می‌شود. کاربردها: شروع ترم، تعطیلی کلاس،
    تخفیف، تغییر ساعت کلاس، آزمون‌ها و غیره. برگرفته از پنل کارنامه.
    """
    from students.models import Student
    from core.models import DraftStatus

    settings_obj = SchoolSettings.load()

    if request.method == "POST":
        form = AnnouncementForm(request.POST)
        if form.is_valid():
            if not settings_obj.sms_enabled:
                messages.error(request, "ارسال پیامک فعال نیست. ابتدا از بخش تنظیمات، سرویس پیامک را فعال کنید.")
                return redirect("core_announcements:announcement_create")

            title = form.cleaned_data["title"]
            body = form.cleaned_data["body"]
            send_to_all = form.cleaned_data["send_to_all"]
            school_classes = form.cleaned_data["classes"]

            if send_to_all:
                students_qs = Student.objects.filter(status=DraftStatus.APPROVED, is_active=True)
            else:
                students_qs = Student.objects.filter(
                    status=DraftStatus.APPROVED, is_active=True,
                    enrollments__school_class__in=school_classes,
                    enrollments__status=DraftStatus.APPROVED,
                ).distinct()

            message = f"{settings_obj.name}\n\nاطلاعیه: {title}\n\n{body}"

            seen_phones, sent, failed = set(), 0, 0
            for student in students_qs:
                phone = resolve_parent_phone(student)
                if not phone or phone in seen_phones:
                    continue
                seen_phones.add(phone)
                try:
                    send_sms(api_key=settings_obj.sms_api_key, sender=settings_obj.sms_sender,
                             receptor=phone, message=message)
                    sent += 1
                except SMSError:
                    failed += 1

            if sent == 0 and failed == 0:
                messages.error(request, "هیچ دانش‌آموزی با شماره تماس ثبت‌شده در این انتخاب یافت نشد.")
                return redirect("core_announcements:announcement_create")

            announcement = Announcement.objects.create(
                title=title, body=body, send_to_all=send_to_all,
                sent_count=sent, failed_count=failed, created_by=request.user,
            )
            if not send_to_all:
                announcement.classes.set(school_classes)

            log_action(request, action="create", section="Announcement", obj=announcement,
                       description=f"{sent} ارسال شد، {failed} ناموفق")
            suffix = f" ({failed} ناموفق)" if failed else ""
            messages.success(request, f"اطلاعیه «{title}» برای {sent} خانواده ارسال شد{suffix}.")
            return redirect("core_announcements:announcement_list")
    else:
        form = AnnouncementForm()

    return render(request, "core/announcement_form.html", {"form": form, "sms_enabled": settings_obj.sms_enabled})
