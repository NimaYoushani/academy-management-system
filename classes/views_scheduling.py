import datetime

from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from accounts.decorators import admin_required
from core.middleware import log_action
from core.models import DraftStatus, Holiday, Notification, SchoolSettings
from .models import SchoolClass, ClassSession, WEEKDAY_CHOICES
from .services import find_schedule_conflicts, session_attendance_status, weekday_code_for_date

# تایم‌های ثابت کلاس‌های آموزشگاه — برای جدول هفتگی تقویم آموزشی
TIME_SLOTS = [
    (datetime.time(9, 0), datetime.time(10, 30)),
    (datetime.time(10, 30), datetime.time(12, 0)),
    (datetime.time(12, 0), datetime.time(13, 30)),
    (datetime.time(13, 30), datetime.time(15, 0)),
    (datetime.time(15, 0), datetime.time(16, 30)),
    (datetime.time(16, 30), datetime.time(18, 0)),
    (datetime.time(18, 0), datetime.time(19, 30)),
    (datetime.time(19, 30), datetime.time(21, 0)),
]


def _build_weekly_grid():
    """جدول هفتگی کلاس‌های فعال بر اساس روزهای هفته و ساعت‌های ثابت هر روز از هر کلاس
    (هر کلاس می‌تواند در هر روز ساعت متفاوتی داشته باشد)."""
    active_classes = list(
        SchoolClass.objects.filter(
            class_status=SchoolClass.ClassStatus.ACTIVE,
            status=DraftStatus.APPROVED,
        )
        .exclude(weekdays="")
        .select_related("course", "teacher__user", "mentor__user")
        .prefetch_related("schedule_slots")
    )
    class_slots = {c.pk: c.weekday_slots() for c in active_classes}

    grid = []
    for slot_start, slot_end in TIME_SLOTS:
        row = {"start": slot_start, "end": slot_end, "cells": []}
        for wd_code, wd_label in WEEKDAY_CHOICES:
            cell_classes = []
            for c in active_classes:
                day_slot = class_slots[c.pk].get(wd_code)
                if day_slot and day_slot[0] < slot_end and slot_start < day_slot[1]:
                    cell_classes.append(c)
            row["cells"].append(cell_classes)
        grid.append(row)
    return grid


@admin_required
def holiday_list(request):
    if request.method == "POST":
        date_str = request.POST.get("date", "")
        title = request.POST.get("title", "").strip()
        if date_str and title:
            holiday = Holiday.objects.create(date=date_str, title=title, description=request.POST.get("description", ""))
            log_action(request, action="create", section="Academic Calendar", obj=holiday)
            messages.success(request, "تعطیلی ثبت شد.")
        else:
            messages.error(request, "تاریخ و عنوان الزامی است.")
        return redirect("scheduling:holiday_list")

    return render(request, "classes/holiday_list.html", {
        "holidays": Holiday.objects.filter(date__gte=datetime.date.today() - datetime.timedelta(days=30)),
    })


@admin_required
def holiday_delete(request, pk):
    holiday = get_object_or_404(Holiday, pk=pk)
    if request.method == "POST":
        log_action(request, action="delete", section="Academic Calendar", description=f"حذف تعطیلی «{holiday.title}»")
        holiday.delete()
        messages.success(request, "تعطیلی حذف شد.")
    return redirect("scheduling:holiday_list")


@admin_required
def calendar_view(request):
    start_str = request.GET.get("start")
    if start_str:
        start = datetime.date.fromisoformat(start_str)
    else:
        today = datetime.date.today()
        start = today - datetime.timedelta(days=(today.weekday() - 5) % 7)  # هفته از شنبه شروع می‌شود
    end = start + datetime.timedelta(days=6)

    sessions = ClassSession.objects.filter(date__range=[start, end]).select_related("school_class")
    from evaluations.models import Exam
    exams = Exam.objects.filter(exam_date__range=[start, end]).select_related("school_class")
    holidays = Holiday.objects.filter(date__range=[start, end])

    days = []
    for i in range(7):
        d = start + datetime.timedelta(days=i)
        # فقط جلسات «استثنا» (لغوشده یا جبرانی) این‌جا نشان داده می‌شوند؛ جلسات عادی
        # طبق برنامه‌ی تکرارشونده همین حالا در جدول هفتگی بالای صفحه دیده می‌شوند و
        # تکرار دوباره‌شان این‌جا فقط باعث افزونگی و اسکرول اضافه می‌شد.
        days.append({
            "date": d,
            "sessions": [s for s in sessions if s.date == d and (s.is_canceled or s.is_makeup)],
            "exams": [e for e in exams if e.exam_date == d],
            "holidays": [h for h in holidays if h.date == d],
        })

    return render(request, "classes/calendar.html", {
        "days": days, "start": start, "end": end,
        "prev_week": start - datetime.timedelta(days=7),
        "next_week": start + datetime.timedelta(days=7),
        "weekly_grid": _build_weekly_grid(),
        "weekday_labels": [label for _, label in WEEKDAY_CHOICES],
    })


@admin_required
def scheduling_dashboard(request):
    today = datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)

    classes = SchoolClass.objects.filter(status=DraftStatus.APPROVED).select_related(
        "teacher__user", "mentor__user", "course",
    )

    today_sessions = ClassSession.objects.filter(date=today, is_canceled=False).select_related("school_class")
    tomorrow_sessions = ClassSession.objects.filter(date=tomorrow, is_canceled=False).select_related("school_class")
    canceled_this_week = ClassSession.objects.filter(
        date__range=[today, today + datetime.timedelta(days=7)], is_canceled=True,
    ).select_related("school_class")
    makeup_this_week = ClassSession.objects.filter(
        date__range=[today, today + datetime.timedelta(days=7)], is_makeup=True,
    ).select_related("school_class")

    full_classes = [c for c in classes if c.is_full()]
    no_teacher = [c for c in classes if not c.teacher_id]
    no_mentor = [c for c in classes if not c.mentor_id]

    conflicted = []
    seen_pairs = set()
    for c in classes:
        slots = c.weekday_slots()
        if not slots:
            continue
        for conflict in find_schedule_conflicts(c, slots):
            pair = tuple(sorted([c.pk, conflict["other_class"].pk]))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                conflicted.append({"class_a": c, "class_b": conflict["other_class"], "role": conflict["role"]})

    return render(request, "classes/scheduling_dashboard.html", {
        "today_sessions": today_sessions, "tomorrow_sessions": tomorrow_sessions,
        "canceled_this_week": canceled_this_week, "makeup_this_week": makeup_this_week,
        "full_classes": full_classes, "no_teacher": no_teacher, "no_mentor": no_mentor,
        "conflicted": conflicted,
    })


@admin_required
def session_edit(request, pk):
    """
    ویرایش مستقیم تاریخ/ساعت/موضوع یک جلسه‌ی مشخص — برای جابه‌جایی‌های کوچک
    (مثل قطعی برق) که نیازی به لغو و ساخت جلسه‌ی جدید ندارند، فقط باید همان
    جلسه در همان روز (یا حتی روز دیگر) به ساعت درست منتقل شود.
    """
    from .forms import ClassSessionEditForm

    session = get_object_or_404(ClassSession, pk=pk)
    if request.method == "POST":
        form = ClassSessionEditForm(request.POST, instance=session)
        if form.is_valid():
            old_date, old_start, old_end = session.date, session.start_time, session.end_time
            form.save()
            log_action(request, action="update", section="Class Session", obj=session,
                       description=f"ویرایش جلسه: {old_date} {old_start}-{old_end} ← {session.date} {session.start_time}-{session.end_time}")
            if session.date != old_date or session.start_time != old_start or session.end_time != old_end:
                for profile in [session.school_class.teacher, session.school_class.mentor]:
                    if profile:
                        Notification.objects.create(
                            recipient=profile.user, title=f"زمان جلسه تغییر کرد — {session.school_class.name}",
                            message=f"جلسه‌ی {old_date} به {session.date} ساعت {session.start_time.strftime('%H:%M')} منتقل شد.",
                            level="info",
                        )
            messages.success(request, "جلسه به‌روزرسانی شد.")
            return redirect("classes:detail", pk=session.school_class_id)
    else:
        form = ClassSessionEditForm(instance=session)
    return render(request, "classes/session_edit.html", {"session": session, "form": form})


@admin_required
def session_cancel(request, pk):
    session = get_object_or_404(ClassSession, pk=pk)
    if request.method == "POST":
        session.is_canceled = True
        session.save(update_fields=["is_canceled"])
        log_action(request, action="update", section="Class Session", obj=session, description="لغو جلسه")
        for profile in [session.school_class.teacher, session.school_class.mentor]:
            if profile:
                Notification.objects.create(
                    recipient=profile.user, title=f"جلسه لغو شد — {session.school_class.name}",
                    message=f"جلسه تاریخ {session.date} لغو شد.", level="warning",
                )
        messages.success(request, "جلسه لغو شد.")
    return redirect("classes:detail", pk=session.school_class_id)


@admin_required
def session_reschedule(request, pk):
    session = get_object_or_404(ClassSession, pk=pk)
    if request.method == "POST":
        new_date_str = request.POST.get("new_date", "")
        if not new_date_str:
            messages.error(request, "تاریخ جدید را انتخاب کنید.")
            return redirect("classes:detail", pk=session.school_class_id)

        new_session, created = ClassSession.objects.get_or_create(
            school_class=session.school_class, date=new_date_str,
            defaults={
                "start_time": session.start_time, "end_time": session.end_time,
                "topic": session.topic, "description": session.description,
            },
        )
        session.is_canceled = True
        session.rescheduled_to = new_session
        session.save(update_fields=["is_canceled", "rescheduled_to"])
        log_action(request, action="update", section="Class Session", obj=session,
                   description=f"انتقال جلسه به {new_date_str}")
        for profile in [session.school_class.teacher, session.school_class.mentor]:
            if profile:
                Notification.objects.create(
                    recipient=profile.user, title=f"جلسه جابه‌جا شد — {session.school_class.name}",
                    message=f"جلسه تاریخ {session.date} به {new_date_str} منتقل شد.", level="info",
                )
        messages.success(request, "جلسه با موفقیت جابه‌جا شد.")
    return redirect("classes:detail", pk=session.school_class_id)


@admin_required
def session_makeup_create(request, class_pk):
    school_class = get_object_or_404(SchoolClass, pk=class_pk)
    if request.method == "POST":
        date_str = request.POST.get("date", "")
        if not date_str:
            messages.error(request, "تاریخ جلسه جبرانی را انتخاب کنید.")
            return redirect("classes:detail", pk=class_pk)

        # پیش‌فرض ساعت: اگر روز هفته‌ی همین تاریخ یکی از روزهای عادی برنامه‌ی
        # کلاس باشد، ساعت همان روز پیشنهاد می‌شود؛ وگرنه محدوده‌ی کلی کلاس
        # (اولین شروع تا آخرین پایان بین همه‌ی روزها) — در هر صورت قابل ویرایش است.
        slots = school_class.weekday_slots()
        default_start, default_end = school_class.start_time, school_class.end_time
        try:
            makeup_date = datetime.date.fromisoformat(date_str)
            day_slot = slots.get(weekday_code_for_date(makeup_date))
            if day_slot:
                default_start, default_end = day_slot
        except ValueError:
            pass

        session, created = ClassSession.objects.get_or_create(
            school_class=school_class, date=date_str,
            defaults={
                "start_time": default_start, "end_time": default_end,
                "is_makeup": True, "topic": "جلسه جبرانی",
            },
        )
        if not created:
            session.is_makeup = True
            session.save(update_fields=["is_makeup"])
        log_action(request, action="create", section="Class Session", obj=session, description="جلسه جبرانی")
        for profile in [school_class.teacher, school_class.mentor]:
            if profile:
                Notification.objects.create(
                    recipient=profile.user, title=f"جلسه جبرانی — {school_class.name}",
                    message=f"جلسه جبرانی برای تاریخ {date_str} تعریف شد.", level="info",
                )
        messages.success(request, "جلسه جبرانی ثبت شد.")
    return redirect("classes:detail", pk=class_pk)


@admin_required
def session_attendance_toggle_unlock(request, pk):
    """اگر بازه‌ی حضور و غیاب یک جلسه گذشته و استاد/منتور گزارشی ثبت نکرده، مدیر می‌تواند دسترسی را دوباره باز کند."""
    session = get_object_or_404(ClassSession, pk=pk)
    if request.method == "POST":
        if session.attendance_unlocked:
            session.attendance_unlocked = False
            session.attendance_unlocked_by = None
            session.attendance_unlocked_at = None
            session.save(update_fields=["attendance_unlocked", "attendance_unlocked_by", "attendance_unlocked_at"])
            log_action(request, action="update", section="Attendance", obj=session, description="قفل مجدد دسترسی حضور و غیاب")
            messages.success(request, "دسترسی حضور و غیاب این جلسه دوباره قفل شد.")
        else:
            session.attendance_unlocked = True
            session.attendance_unlocked_by = request.user
            session.attendance_unlocked_at = timezone.now()
            session.save(update_fields=["attendance_unlocked", "attendance_unlocked_by", "attendance_unlocked_at"])
            log_action(request, action="update", section="Attendance", obj=session, description="باز کردن دسترسی حضور و غیاب")
            owner_profile = (
                session.school_class.mentor
                if SchoolSettings.load().attendance_managed_by == "mentor"
                else session.school_class.teacher
            )
            if owner_profile:
                Notification.objects.create(
                    recipient=owner_profile.user,
                    title=f"دسترسی حضور و غیاب باز شد — {session.school_class.name}",
                    message=f"مدیر دسترسی ثبت حضور و غیاب جلسه‌ی تاریخ {session.date} را دوباره برایتان باز کرد.",
                    level="info",
                )
            messages.success(request, "دسترسی حضور و غیاب این جلسه برای ثبت/ویرایش باز شد.")
    return redirect("classes:detail", pk=session.school_class_id)


@admin_required
def sessions_attendance_bulk_unlock(request, class_pk):
    """
    به‌جای باز کردن دسترسی حضور و غیاب جلسه‌های گذشته یکی‌یکی، مدیر با یک کلیک
    دسترسی همه‌ی جلسات این کلاس که بازه‌شان گذشته را یک‌جا باز می‌کند.
    """
    school_class = get_object_or_404(SchoolClass, pk=class_pk)
    if request.method == "POST":
        settings_obj = SchoolSettings.load()
        count = 0
        for session in school_class.sessions.filter(is_canceled=False, attendance_unlocked=False):
            if session_attendance_status(session, settings_obj=settings_obj) != "past":
                continue
            session.attendance_unlocked = True
            session.attendance_unlocked_by = request.user
            session.attendance_unlocked_at = timezone.now()
            session.save(update_fields=["attendance_unlocked", "attendance_unlocked_by", "attendance_unlocked_at"])
            count += 1
        if count:
            log_action(request, action="update", section="Attendance", obj=school_class,
                       description=f"باز کردن گروهی دسترسی حضور و غیاب {count} جلسه")
            owner_profile = (
                school_class.mentor if settings_obj.attendance_managed_by == "mentor" else school_class.teacher
            )
            if owner_profile:
                Notification.objects.create(
                    recipient=owner_profile.user,
                    title=f"دسترسی حضور و غیاب چند جلسه باز شد — {school_class.name}",
                    message=f"مدیر دسترسی ثبت حضور و غیاب {count} جلسه‌ی گذشته‌ی این کلاس را برایتان باز کرد.",
                    level="info",
                )
            messages.success(request, f"دسترسی حضور و غیاب {count} جلسه‌ی گذشته باز شد.")
        else:
            messages.info(request, "جلسه‌ی گذشته‌ای برای باز کردن دسترسی وجود نداشت.")
    return redirect("classes:detail", pk=class_pk)


@admin_required
def sessions_attendance_bulk_lock(request, class_pk):
    """قفل‌کردن دوباره‌ی دسترسی حضور و غیاب تمام جلساتی که مدیر قبلاً باز کرده بود."""
    school_class = get_object_or_404(SchoolClass, pk=class_pk)
    if request.method == "POST":
        count = school_class.sessions.filter(attendance_unlocked=True).update(
            attendance_unlocked=False, attendance_unlocked_by=None, attendance_unlocked_at=None,
        )
        if count:
            log_action(request, action="update", section="Attendance", obj=school_class,
                       description=f"قفل مجدد گروهی دسترسی حضور و غیاب {count} جلسه")
            messages.success(request, f"دسترسی حضور و غیاب {count} جلسه دوباره قفل شد.")
        else:
            messages.info(request, "هیچ جلسه‌ی بازی برای قفل‌کردن وجود نداشت.")
    return redirect("classes:detail", pk=class_pk)
