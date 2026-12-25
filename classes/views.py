from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from accounts.decorators import admin_required
from accounts.models import TeacherProfile, MentorProfile
from core.middleware import log_action
from core.models import DraftStatus, Notification, SchoolSettings
from evaluations.models import MentorReportWeek
from evaluations.services import mentor_report_week_rows, mentor_report_total_weeks
from .forms import SchoolClassForm
from .models import SchoolClass, Enrollment, WEEKDAY_CHOICES
from .services import find_schedule_conflicts, suggest_class_times, session_attendance_status, generate_class_sessions, resync_stale_sessions


@admin_required
def class_list(request):
    q = request.GET.get("q", "").strip()
    class_status = request.GET.get("status", "")

    classes = SchoolClass.objects.select_related("course", "teacher__user", "mentor__user").filter(
        status=DraftStatus.APPROVED
    )
    if q:
        classes = classes.filter(Q(name__icontains=q) | Q(course__title__icontains=q))
    if class_status:
        classes = classes.filter(class_status=class_status)

    return render(request, "classes/list.html", {"classes": classes, "q": q, "status": class_status})


@admin_required
def class_wizard(request, pk=None):
    instance = get_object_or_404(SchoolClass, pk=pk) if pk else None
    previous_mentor_id = instance.mentor_id if instance else None
    previous_teacher_id = instance.teacher_id if instance else None
    previous_weekday_slots = instance.weekday_slots() if instance else {}
    if request.method == "POST":
        form = SchoolClassForm(request.POST, instance=instance)
        if form.is_valid():
            with transaction.atomic():
                school_class = form.save(commit=False)
                if instance is None:
                    school_class.submitted_by = request.user
                school_class.save()
                # چون این ویو خودش با commit=False کنترل ذخیره‌سازی را در دست دارد،
                # هم‌گام‌سازی ردیف‌های ساعت هر روز (که در داخل شاخه‌ی commit=True فرم
                # انجام می‌شد) باید همین‌جا دستی صدا زده شود؛ وگرنه چک‌باکس‌ها و
                # ساعت‌های وارد‌شده ذخیره می‌شدند ولی جدول ClassScheduleSlot خالی
                # می‌ماند و هر روز، ساعتِ (نادرستِ) خلاصه‌ی کل کلاس را می‌گرفت.
                form._sync_schedule_slots(school_class, form.cleaned_data.get("_weekday_slots") or {})

                selected_students = form.cleaned_data["students"]
                existing = set(school_class.enrollments.values_list("student_id", flat=True))
                class_is_approved = school_class.status == DraftStatus.APPROVED
                for student in selected_students:
                    if student.pk not in existing:
                        enrollment = Enrollment.objects.create(
                            student=student, school_class=school_class, submitted_by=request.user,
                        )
                        # کلاس‌های تازه (هنوز پیش‌نویس) وقتی از «صندوق تایید» تایید می‌شوند،
                        # ثبت‌نام‌های پیش‌نویسشان هم همان‌جا تایید می‌شوند (draft_review_class).
                        # اما برای کلاسی که از قبل تایید شده، هیچ مرحله‌ی تاییدِ جداگانه‌ای
                        # برای ثبت‌نامِ دانش‌آموز تازه وجود ندارد — پس باید همین‌جا مستقیماً
                        # تایید شود؛ وگرنه ثبت‌نام برای همیشه پیش‌نویس می‌ماند و در فهرست
                        # دانش‌آموزان کلاس، حضور و غیاب و ارزیابی‌ها هرگز دیده نمی‌شود.
                        if class_is_approved:
                            enrollment.approve(request.user)
                if class_is_approved:
                    # پاک‌سازی عقب‌رونده: اگر از قبلِ این اصلاح، ثبت‌نامی برای یکی از
                    # دانش‌آموزهای همین لیست به‌صورت پیش‌نویس باقی مانده باشد (چون در
                    # آن زمان تایید خودکار نمی‌شد)، همین حالا که کلاس دوباره ذخیره
                    # می‌شود آن را هم تایید می‌کنیم — وگرنه با وجود تیک‌خوردن در فرم،
                    # همچنان در فهرست کلاس دیده نمی‌شد.
                    school_class.enrollments.filter(
                        student_id__in=[s.pk for s in selected_students], status=DraftStatus.DRAFT,
                    ).update(status=DraftStatus.APPROVED, reviewed_by=request.user, reviewed_at=timezone.now())
                # اگر در ویرایش، دانش‌آموزی از لیست برداشته شده باشد، ثبت‌نام او هم حذف می‌شود
                selected_ids = {s.pk for s in selected_students}
                school_class.enrollments.exclude(student_id__in=selected_ids).delete()

                # اگر کلاس از قبل تایید شده بود و استاد/منتور تازه‌ای اختصاص یافت، اعلان بفرستیم
                # (برای کلاس تازه‌ساز، اعلان هنگام تایید در صندوق تایید ارسال می‌شود)
                if instance is not None and school_class.status == DraftStatus.APPROVED:
                    if school_class.mentor_id and school_class.mentor_id != previous_mentor_id:
                        Notification.objects.create(
                            recipient=school_class.mentor.user, title="کلاس جدید به شما اختصاص داده شد",
                            message=f"کلاس «{school_class.name}» به شما اختصاص داده شد.", level="info",
                        )
                    if school_class.teacher_id and school_class.teacher_id != previous_teacher_id:
                        Notification.objects.create(
                            recipient=school_class.teacher.user, title="کلاس جدید به شما اختصاص داده شد",
                            message=f"کلاس «{school_class.name}» به شما اختصاص داده شد.", level="info",
                        )

                action = "update" if instance else "create"
                log_action(request, action=action, section="Class Management", obj=school_class,
                           description=f"{len(selected_students)} دانش‌آموز انتخاب شد")

            # اگر کلاس از قبل تایید شده و برنامه‌ی هفتگی‌اش تغییر کرده (روزها یا
            # ساعتِ هر روز)، اول جلساتِ آینده‌ای که با برنامه‌ی قدیم ساخته شده‌اند
            # و هنوز دست‌نخورده‌اند را با برنامه‌ی جدید هماهنگ می‌کنیم (حذف و
            # بازسازی)، بعد جلسات جدیدِ لازم برای رسیدن به تعداد هدف را هم اضافه
            # می‌کنیم. جلسات برگزارشده یا دستی‌ویرایش‌شده دست‌نخورده می‌مانند.
            sessions_created = 0
            sessions_resynced = 0
            if school_class.status == DraftStatus.APPROVED:
                if instance is not None and school_class.weekday_slots() != previous_weekday_slots:
                    sessions_resynced = resync_stale_sessions(school_class)
                sessions_created = generate_class_sessions(school_class, target_count=school_class.total_sessions_target())

            conflicts = find_schedule_conflicts(school_class, school_class.weekday_slots())
            for c in conflicts:
                messages.warning(
                    request,
                    f"⚠ تداخل زمانی: {c['role']} این کلاس هم‌زمان در کلاس «{c['other_class'].name}» نیز برنامه دارد.",
                )
            messages.success(
                request,
                "کلاس ثبت شد و در انتظار تایید مدیر است." if instance is None else "کلاس به‌روزرسانی شد.",
            )
            if sessions_resynced:
                messages.info(request, f"{sessions_resynced} جلسه‌ی آینده که با برنامه‌ی قبلی ساخته شده بود، با برنامه‌ی جدید هماهنگ شد.")
            if sessions_created:
                messages.info(request, f"{sessions_created} جلسه‌ی جدید طبق برنامه‌ی هفتگی به‌روزشده اضافه شد.")
            return redirect("classes:list")
    else:
        form = SchoolClassForm(instance=instance)

    weekday_time_fields = [
        {"code": code, "label": label, "start_field": form[f"time_{code}_start"], "end_field": form[f"time_{code}_end"]}
        for code, label in WEEKDAY_CHOICES
    ]
    return render(request, "classes/wizard.html", {
        "form": form, "instance": instance, "weekday_time_fields": weekday_time_fields,
    })


@admin_required
def class_detail(request, pk):
    school_class = get_object_or_404(SchoolClass, pk=pk)
    enrollments = school_class.enrollments.select_related("student").filter(status=DraftStatus.APPROVED)
    settings_obj = SchoolSettings.load()
    # ترتیب صعودی (نزدیک‌ترین جلسه‌ی گذشته/امروز تا دورترین جلسه‌ی آینده) چون حالا
    # که کل تقویم جلسات از قبل ساخته می‌شود، این لیست عملاً «سرفصل drس» کلاس است؛
    # با ترتیب نزولی قبلی، جلسات آینده (که تعدادشان بیشتر است) اول لیست را پر
    # می‌کردند و پیدا کردن «جلسه‌ی بعدی» سخت می‌شد.
    sessions = list(school_class.sessions.order_by("date")[:60])
    today = timezone.localdate()
    for s in sessions:
        s.attendance_status = session_attendance_status(s, settings_obj=settings_obj)
        s.is_today = s.date == today
    return render(request, "classes/detail.html", {
        "school_class": school_class,
        "enrollments": enrollments,
        "sessions": sessions,
        "exams": school_class.exams.all()[:10],
    })


@admin_required
def class_set_status(request, pk, new_status):
    school_class = get_object_or_404(SchoolClass, pk=pk)
    if new_status in dict(SchoolClass.ClassStatus.choices):
        school_class.class_status = new_status
        school_class.save(update_fields=["class_status"])
        log_action(request, action="status_change", section="Class Management", obj=school_class,
                   description=f"وضعیت به {school_class.get_class_status_display()} تغییر کرد")
        messages.success(request, "وضعیت کلاس به‌روزرسانی شد.")
    return redirect("classes:detail", pk=pk)


@admin_required
def class_delete(request, pk):
    """حذف کامل کلاس و تمام سوابق وابسته (ثبت‌نام‌ها، جلسات، حضور و غیاب، نمرات، گزارش‌ها)."""
    school_class = get_object_or_404(SchoolClass, pk=pk)
    if request.method == "POST":
        name = school_class.name
        log_action(request, action="delete", section="Class Management",
                   description=f"حذف کلاس «{name}» و تمام سوابق وابسته")
        school_class.delete()
        messages.success(request, f"کلاس «{name}» به همراه تمام سوابقش حذف شد.")
        return redirect("classes:list")
    return redirect("classes:detail", pk=pk)


@admin_required
def sync_sessions(request, pk):
    """
    برای کلاس‌هایی که پیش از فعال‌شدن ساخت خودکار جلسات ایجاد شده‌اند، یا وقتی
    برنامه‌ی هفتگی/تعداد جلسات دوره بعداً تغییر کرده، این دکمه به‌صورت دستی هم
    جلسات آینده‌ی ناهم‌خوان با برنامه‌ی فعلی را اصلاح می‌کند، هم جلسات جاافتاده
    را طبق برنامه‌ی فعلی کلاس اضافه می‌کند. جلسات برگزارشده یا دارای حضور و غیاب
    دست‌نخورده می‌مانند (idempotent). برخلاف ذخیره‌ی فرم ویرایش کلاس (که فقط
    وقتی برنامه در همان درخواست عوض شده باشد این کار را می‌کند)، این دکمه همیشه
    بازبینی می‌کند — برای رفع جلساتی که از قبل، پیش از این اصلاح، نادرست ساخته
    شده بودند.
    """
    school_class = get_object_or_404(SchoolClass, pk=pk)
    resynced = resync_stale_sessions(school_class)
    created = generate_class_sessions(school_class, target_count=school_class.total_sessions_target())
    if resynced or created:
        log_action(request, action="update", section="Class Management", obj=school_class,
                   description=f"همگام‌سازی جلسات — {resynced} جلسه اصلاح، {created} جلسه اضافه شد")
        parts = []
        if resynced:
            parts.append(f"{resynced} جلسه‌ی آینده که با برنامه‌ی فعلی هم‌خوانی نداشت، اصلاح شد")
        if created:
            parts.append(f"{created} جلسه‌ی جدید اضافه شد")
        messages.success(request, "؛ ".join(parts) + ".")
    else:
        messages.info(request, "جلسات این کلاس از قبل با برنامه‌ی هفتگی کلاس هماهنگ است؛ چیزی برای اصلاح نبود.")
    return redirect("classes:detail", pk=pk)


@admin_required
def suggest_times_api(request):
    teacher_id = request.GET.get("teacher")
    mentor_id = request.GET.get("mentor")
    duration = int(request.GET.get("duration", 90))

    if not teacher_id:
        return JsonResponse({"suggestions": []})

    teacher = TeacherProfile.objects.filter(pk=teacher_id).first()
    mentor = MentorProfile.objects.filter(pk=mentor_id).first() if mentor_id else None
    if not teacher:
        return JsonResponse({"suggestions": []})

    suggestions = suggest_class_times(teacher, mentor, session_duration_minutes=duration)
    return JsonResponse({"suggestions": [
        {
            "weekday": s["weekday"], "weekday_label": s["weekday_label"],
            "start_time": s["start_time"].strftime("%H:%M"), "end_time": s["end_time"].strftime("%H:%M"),
        }
        for s in suggestions
    ]})


@admin_required
def mentor_weeks(request, pk):
    """لیست همه‌ی باکس‌های هفته‌ی گزارش منتور این کلاس، برای مشاهده و بازکردن دسترسی هفته‌های عقب‌افتاده."""
    school_class = get_object_or_404(SchoolClass, pk=pk)
    weeks = mentor_report_week_rows(school_class)
    return render(request, "classes/mentor_weeks.html", {
        "school_class": school_class,
        "weeks": weeks,
        "total_weeks": mentor_report_total_weeks(school_class),
    })


@admin_required
def mentor_week_toggle_unlock(request, pk, week_index):
    """اگر منتور برای یک هفته‌ی گذشته گزارش ثبت نکرده، مدیر می‌تواند دسترسی آن هفته را دوباره باز (یا قفل) کند."""
    school_class = get_object_or_404(SchoolClass, pk=pk)
    if request.method == "POST":
        week_state, _ = MentorReportWeek.objects.get_or_create(school_class=school_class, week_index=week_index)
        if week_state.admin_unlocked:
            week_state.admin_unlocked = False
            week_state.unlocked_by = None
            week_state.unlocked_at = None
            week_state.unlock_note = ""
            week_state.save(update_fields=["admin_unlocked", "unlocked_by", "unlocked_at", "unlock_note"])
            log_action(request, action="update", section="Mentor Weekly Report", obj=week_state,
                       description=f"قفل مجدد هفته {week_index} — {school_class}")
            messages.success(request, f"دسترسی هفته {week_index} دوباره قفل شد.")
        else:
            week_state.admin_unlocked = True
            week_state.unlocked_by = request.user
            week_state.unlocked_at = timezone.now()
            week_state.unlock_note = request.POST.get("note", "").strip()
            week_state.save(update_fields=["admin_unlocked", "unlocked_by", "unlocked_at", "unlock_note"])
            log_action(request, action="update", section="Mentor Weekly Report", obj=week_state,
                       description=f"باز کردن دسترسی هفته {week_index} — {school_class}")
            if school_class.mentor:
                Notification.objects.create(
                    recipient=school_class.mentor.user,
                    title=f"دسترسی گزارش هفته {week_index} باز شد",
                    message=f"مدیر دسترسی ثبت گزارش هفته {week_index} کلاس «{school_class.name}» را دوباره برای شما باز کرد.",
                    level="info",
                )
            messages.success(request, f"دسترسی هفته {week_index} برای منتور باز شد.")
    return redirect("classes:mentor_weeks", pk=pk)


@admin_required
def mentor_weeks_bulk_unlock(request, pk):
    """
    به‌جای باز کردن دسترسی هفته‌های عقب‌افتاده یکی‌یکی، مدیر با یک کلیک همه‌ی
    هفته‌هایی که منتور هنوز گزارش نداده (دیرکرد یا تکمیل‌شده‌ی قفل‌شده) را
    یک‌جا باز می‌کند — برای وقتی مثلاً منتور یک هفته کلاً غایب بوده و چند هفته
    عقب افتاده است.
    """
    school_class = get_object_or_404(SchoolClass, pk=pk)
    if request.method == "POST":
        count = 0
        for w in mentor_report_week_rows(school_class):
            if w["status"] not in ("missed", "completed_locked"):
                continue
            week_state, _ = MentorReportWeek.objects.get_or_create(school_class=school_class, week_index=w["index"])
            if not week_state.admin_unlocked:
                week_state.admin_unlocked = True
                week_state.unlocked_by = request.user
                week_state.unlocked_at = timezone.now()
                week_state.unlock_note = "باز شده به‌صورت گروهی توسط مدیر"
                week_state.save(update_fields=["admin_unlocked", "unlocked_by", "unlocked_at", "unlock_note"])
                count += 1
        if count:
            log_action(request, action="update", section="Mentor Weekly Report", obj=school_class,
                       description=f"باز کردن گروهی دسترسی {count} هفته")
            if school_class.mentor:
                Notification.objects.create(
                    recipient=school_class.mentor.user,
                    title="دسترسی چند هفته‌ی عقب‌افتاده باز شد",
                    message=f"مدیر دسترسی ثبت {count} هفته‌ی عقب‌افتاده‌ی کلاس «{school_class.name}» را برایتان باز کرد.",
                    level="info",
                )
            messages.success(request, f"دسترسی {count} هفته‌ی عقب‌افتاده برای منتور باز شد.")
        else:
            messages.info(request, "هفته‌ی عقب‌افتاده‌ای برای باز کردن دسترسی وجود نداشت.")
    return redirect("classes:mentor_weeks", pk=pk)


@admin_required
def mentor_weeks_bulk_lock(request, pk):
    """قفل‌کردن دوباره‌ی تمام هفته‌هایی که مدیر قبلاً دسترسی‌شان را باز کرده بود —
    برای وقتی که مثلاً بازکردن گروهی اشتباه بوده یا دیگر لازم نیست."""
    school_class = get_object_or_404(SchoolClass, pk=pk)
    if request.method == "POST":
        count = 0
        for week_state in MentorReportWeek.objects.filter(school_class=school_class, admin_unlocked=True):
            week_state.admin_unlocked = False
            week_state.unlocked_by = None
            week_state.unlocked_at = None
            week_state.unlock_note = ""
            week_state.save(update_fields=["admin_unlocked", "unlocked_by", "unlocked_at", "unlock_note"])
            count += 1
        if count:
            log_action(request, action="update", section="Mentor Weekly Report", obj=school_class,
                       description=f"قفل مجدد گروهی {count} هفته")
            messages.success(request, f"دسترسی {count} هفته دوباره قفل شد.")
        else:
            messages.info(request, "هیچ هفته‌ی بازی برای قفل‌کردن وجود نداشت.")
    return redirect("classes:mentor_weeks", pk=pk)
