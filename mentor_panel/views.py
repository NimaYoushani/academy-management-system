import datetime

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from accounts.decorators import mentor_required
from attendance.models import AttendanceRecord
from attendance.services import pending_absence_sms_count, send_session_absence_sms
from classes.models import SchoolClass, ClassSession, Enrollment
from classes.services import (
    resolve_class_session_for_date, session_attendance_window, session_attendance_status, session_attendance_is_open,
)
from core.middleware import log_action
from core.models import DraftStatus, SchoolSettings, Notification, ClassNote, notify_admins
from equipment.models import Equipment, EquipmentRequest, EquipmentLog
from evaluations.models import EvaluationQuestion, MentorReport, MentorReportAnswer, MentorReportWeek
from evaluations.services import (
    student_alert_status, ALERT_LABELS, latest_report_for,
    class_students_in_order, mentor_report_total_weeks, mentor_report_week_bounds,
    mentor_report_week_status, mentor_report_week_is_open, mentor_report_week_rows,
    mentor_report_active_week, mentor_report_reopened_weeks,
)
from students.models import Student, StudentIssue

from .forms import (
    MentorWeekAnswerForm, AttendanceFormSet, StudentIssueForm, MentorAvailabilityForm,
    EquipmentRequestForm, EquipmentReturnForm, ClassNoteForm,
)

User = get_user_model()


def mentor_classes_qs(user):
    return SchoolClass.objects.filter(
        mentor=user.mentor_profile, status=DraftStatus.APPROVED,
    ).select_related("course", "teacher__user")


def mentor_students_qs(user):
    return Student.objects.filter(
        status=DraftStatus.APPROVED,
        enrollments__school_class__in=mentor_classes_qs(user),
        enrollments__status=DraftStatus.APPROVED,
    ).distinct()


def get_active_mentor_form(school_class):
    """فرم ارزیابی منتور مربوط به دوره‌ی این کلاس، یا یک فرم فعال پیش‌فرض."""
    from evaluations.models import EvaluationForm
    if school_class.course.mentor_eval_form and school_class.course.mentor_eval_form.is_active:
        return school_class.course.mentor_eval_form
    return EvaluationForm.objects.filter(form_for="mentor_report", is_active=True).first()


@mentor_required
def index(request):
    mentor = request.user.mentor_profile
    settings_obj = SchoolSettings.load()
    classes = mentor_classes_qs(request.user)
    students = mentor_students_qs(request.user)

    upcoming_sessions = ClassSession.objects.filter(
        school_class__in=classes, date__gte=timezone.now().date(), is_held=False
    ).order_by("date")[:5]

    students_with_status = [(s, student_alert_status(s, settings_obj)) for s in students]
    declining = [s for s, st in students_with_status if st in ("mild_decline", "severe_decline")]
    growing = [s for s, st in students_with_status if st in ("mild_growth", "strong_growth")]

    # هفته‌ی «جاری» هر کلاس (بر اساس تاریخ شروع آن کلاس) و دانش‌آموزان بدون گزارش در آن هفته
    missing_reports = []
    reopened_weeks = []
    for school_class in classes:
        active = mentor_report_active_week(school_class)
        if active:
            missing_reports += [
                {"student": s, "school_class": school_class, "week_index": active["index"]}
                for s in active["missing_students"]
            ]
        for row in mentor_report_reopened_weeks(school_class):
            if row["missing_students"]:
                reopened_weeks.append({"school_class": school_class, "week_index": row["index"]})

    sessions_today = ClassSession.objects.filter(school_class__in=classes, date=timezone.now().date())
    unlogged_attendance = [
        s for s in sessions_today if s.attendance_records.count() < s.school_class.student_count()
    ]

    pending_equipment = EquipmentRequest.objects.filter(
        school_class__in=classes, requested_by=request.user, status=EquipmentRequest.Status.PENDING,
    )

    return render(request, "mentor_panel/dashboard.html", {
        "classes_count": classes.count(),
        "students_count": students.count(),
        "upcoming_sessions": upcoming_sessions,
        "declining_count": len(declining),
        "growing_count": len(growing),
        "needs_followup_count": len(declining),
        "missing_reports": missing_reports,
        "reopened_weeks": reopened_weeks,
        "unlogged_attendance": unlogged_attendance,
        "pending_equipment": pending_equipment,
    })


@mentor_required
def class_list(request):
    classes = mentor_classes_qs(request.user)
    return render(request, "mentor_panel/class_list.html", {"classes": classes})


@mentor_required
def class_detail(request, pk):
    school_class = get_object_or_404(mentor_classes_qs(request.user), pk=pk)
    settings_obj = SchoolSettings.load()
    enrollments = school_class.enrollments.select_related("student").filter(status=DraftStatus.APPROVED)

    rows = []
    for e in enrollments:
        status = student_alert_status(e.student, settings_obj)
        rows.append({
            "student": e.student,
            "alert": status,
            "alert_label": ALERT_LABELS[status],
            "latest_report": latest_report_for(e.student),
        })

    if request.method == "POST" and "send_note" in request.POST:
        note_form = ClassNoteForm(request.POST)
        if note_form.is_valid():
            note = note_form.save(commit=False)
            note.school_class = school_class
            note.author = request.user
            note.save()
            if note.audience == ClassNote.Audience.ADMIN:
                notify_admins(
                    title=f"پیام جدید از منتور — {school_class.name}",
                    message=note.content, level="info", link=f"/classes/{school_class.pk}/",
                )
            elif school_class.teacher:
                Notification.objects.create(
                    recipient=school_class.teacher.user,
                    title=f"یادداشت جدید از منتور — {school_class.name}",
                    message=note.content, level="info",
                )
            messages.success(request, "پیام با موفقیت ارسال شد.")
            return redirect("mentor_panel:class_detail", pk=pk)
    else:
        initial = {"audience": ClassNote.Audience.ADMIN}
        if request.GET.get("subject"):
            initial["subject"] = request.GET.get("subject")
        if request.GET.get("message"):
            initial["content"] = request.GET.get("message")
        note_form = ClassNoteForm(initial=initial)

    notes = school_class.notes.select_related("author").all()[:20]

    today = timezone.localdate()
    today_session = None
    today_status = None
    today_window = (None, None)
    if settings_obj.attendance_managed_by == "mentor":
        today_session = resolve_class_session_for_date(school_class, today)
        if today_session:
            today_status = session_attendance_status(today_session)
            today_window = session_attendance_window(today_session)

    # ترتیب صعودی و بدون محدودیت به ۱۰ جلسه‌ی آخر — دقیقاً مثل «جلسات کلاس» در پنل
    # مدیریت، چون جلسات از قبل طبق برنامه‌ی هفتگی ساخته شده‌اند و این لیست عملاً
    # سرفصل کامل کلاس است، نه فقط چند جلسه‌ی اخیر.
    sessions = list(school_class.sessions.order_by("date")[:60])
    for s in sessions:
        s.attendance_status = session_attendance_status(s, settings_obj=settings_obj)
        s.is_today = s.date == today

    return render(request, "mentor_panel/class_detail.html", {
        "school_class": school_class,
        "rows": rows,
        "sessions": sessions,
        "note_form": note_form,
        "notes": notes,
        "active_week": mentor_report_active_week(school_class),
        "attendance_enabled": settings_obj.attendance_managed_by == "mentor",
        "today_session": today_session,
        "today_status": today_status,
        "today_window_start": today_window[0],
        "today_window_end": today_window[1],
    })


@mentor_required
def student_detail(request, pk):
    student = get_object_or_404(mentor_students_qs(request.user), pk=pk)
    settings_obj = SchoolSettings.load()
    school_class = student.enrollments.filter(
        status=DraftStatus.APPROVED, school_class__in=mentor_classes_qs(request.user)
    ).first().school_class

    return render(request, "mentor_panel/student_detail.html", {
        "student": student,
        "school_class": school_class,
        "active_week": mentor_report_active_week(school_class),
        "alert_label": ALERT_LABELS[student_alert_status(student, settings_obj)],
        "attendance": student.attendance_records.select_related("session")[:15],
        "reports": student.mentor_reports.filter(mentor=request.user.mentor_profile)[:15],
        "grades": student.grades.select_related("exam")[:10],
        "issues": student.issues.all()[:10],
    })


@mentor_required
def weekly_report_weeks(request, class_pk):
    """لیست باکس‌های هفته‌ی این کلاس — از تاریخ شروع کلاس تا تعداد هفته‌های دوره."""
    school_class = get_object_or_404(mentor_classes_qs(request.user), pk=class_pk)
    if not school_class.start_date:
        messages.warning(
            request,
            "برای این کلاس هنوز تاریخ شروع ثبت نشده؛ ابتدا باید مدیر تاریخ شروع کلاس را در بخش مدیریت کلاس تنظیم کند.",
        )
        return redirect("mentor_panel:class_detail", pk=class_pk)

    weeks = mentor_report_week_rows(school_class)
    return render(request, "mentor_panel/weekly_report_weeks.html", {
        "school_class": school_class,
        "weeks": weeks,
        "total_weeks": mentor_report_total_weeks(school_class),
    })


def _score_choice_str(score):
    """
    مقدار Decimal ذخیره‌شده در دیتابیس (مثلاً Decimal('7.0')) را به همان شکل رشته‌ای
    که در گزینه‌های رادیویی فرم استفاده می‌شود (مثلاً "7") تبدیل می‌کند. بدون این
    تبدیل، چون str(Decimal('7.0')) == "7.0" است نه "7"، هیچ‌کدام از گزینه‌های
    رادیویی با مقدار اولیه مطابقت پیدا نمی‌کردند و نمرات قبلاً ثبت‌شده هنگام
    بازکردن فرم برای ویرایش (یا کپی از هفته‌ی قبل)، به‌اشتباه «انتخاب‌نشده»
    نمایش داده می‌شدند.
    """
    if score is None:
        return "na"
    return str(int(score)) if score == score.to_integral_value() else str(score)


@mentor_required
def weekly_report_week(request, class_pk, week_index):
    """
    باکس یک هفته: منتور دانش‌آموزان کلاس را پشت‌سرهم نظرسنجی می‌کند و در پایان
    دکمه‌ی «پایان نظرسنجی» را می‌زند. اگر تاریخ این هفته گذشته باشد و مدیر هم
    دسترسی را دوباره باز نکرده باشد، ثبت یا ویرایش امکان‌پذیر نیست.
    """
    school_class = get_object_or_404(mentor_classes_qs(request.user), pk=class_pk)
    total_weeks = mentor_report_total_weeks(school_class)
    if not school_class.start_date or week_index < 1 or week_index > total_weeks:
        raise Http404("این هفته برای کلاس مورد نظر وجود ندارد.")

    mentor = request.user.mentor_profile
    week_state = MentorReportWeek.objects.filter(school_class=school_class, week_index=week_index).first()
    start, end = mentor_report_week_bounds(school_class, week_index)
    status = mentor_report_week_status(school_class, week_index, week_state)
    is_open = mentor_report_week_is_open(status)

    students = class_students_in_order(school_class)
    reports_qs = MentorReport.objects.filter(school_class=school_class, mentor=mentor, week_start=start)
    reported_ids = set(reports_qs.values_list("student_id", flat=True))

    base_ctx = {
        "school_class": school_class, "week_index": week_index, "total_weeks": total_weeks,
        "week_start": start, "week_end": end, "status": status, "is_open": is_open,
        "students_total": len(students),
        "reported_count": len([s for s in students if s.pk in reported_ids]),
    }

    # ---- دکمه‌ی «پایان نظرسنجی» ----
    if request.method == "POST" and request.POST.get("action") == "finish":
        if not is_open:
            raise PermissionDenied("دسترسی ثبت گزارش برای این هفته بسته است.")
        missing = [s for s in students if s.pk not in reported_ids]
        if missing:
            messages.error(request, f"هنوز برای {len(missing)} دانش‌آموز در این هفته گزارشی ثبت نشده است.")
            return redirect("mentor_panel:weekly_report_week", class_pk=class_pk, week_index=week_index)
        week_state = week_state or MentorReportWeek(school_class=school_class, week_index=week_index)
        week_state.is_completed = True
        week_state.completed_at = timezone.now()
        week_state.completed_by = request.user
        # اگر این هفته قبلاً توسط مدیر بازگشایی شده بود، حالا که منتور دوباره
        # تکمیلش کرده، آن حالت «بازگشایی‌شده» رفع شده — وگرنه در گزارش عملکرد
        # منتور (mentor_performance_summary) همچنان به‌عنوان «ثبت‌نشده» شمرده
        # می‌شود، با اینکه واقعاً کامل است (باگ گزارش‌شده).
        week_state.admin_unlocked = False
        week_state.unlocked_by = None
        week_state.unlocked_at = None
        week_state.save()
        log_action(request, action="update", section="Mentor Weekly Report", obj=week_state,
                   description=f"اتمام نظرسنجی هفته {week_index} — {school_class}")
        messages.success(request, f"نظرسنجی هفته {week_index} با موفقیت به پایان رسید.")
        return redirect("mentor_panel:weekly_report_weeks", class_pk=class_pk)

    # ---- هفته قفل است (آینده / دیرکرد / تکمیل‌شده‌ی قفل‌شده) → فقط نمایش ----
    if not is_open:
        from core.jalali import jalali_format
        return render(request, "mentor_panel/weekly_report_week_locked.html", {
            **base_ctx,
            "reports": reports_qs.select_related("student").order_by("student__first_name", "student__last_name"),
            "subject_text": f"درخواست باز شدن دسترسی هفته {week_index} — {school_class.name}",
            "message_text": (
                f"لطفاً دسترسی ثبت گزارش هفتگی هفته {week_index} "
                f"({jalali_format(start, 'Y/m/d')} تا {jalali_format(end, 'Y/m/d')}) "
                f"کلاس «{school_class.name}» را برایم باز کنید."
            ),
        })

    # ---- تعیین دانش‌آموز جاری: از querystring/فرم یا اولین نفر بدون گزارش ----
    student_pk = request.POST.get("student_id") or request.GET.get("student")
    if student_pk:
        student = next((s for s in students if str(s.pk) == str(student_pk)), None)
        if student is None:
            raise Http404("این دانش‌آموز در کلاس یافت نشد.")
    else:
        student = next((s for s in students if s.pk not in reported_ids), None)

    # ---- همه دانش‌آموزان گزارش دارند → صفحه‌ی اتمام نظرسنجی ----
    if student is None:
        # همین که آخرین دانش‌آموز هم ثبت شد، هفته را تکمیل‌شده علامت می‌زنیم —
        # نه فقط با کلیک دکمه‌ی «پایان نظرسنجی». چون در عمل، بعضی از منتورها بعد
        # از ثبت گزارشِ آخرین دانش‌آموز، صفحه را می‌بندند و آن کلیکِ جداگانه را
        # نمی‌زنند، و در نتیجه با اینکه همه‌ی گزارش‌ها واقعاً ثبت شده، در گزارش
        # عملکرد منتور (mentor_performance_summary) به‌عنوان «ثبت‌نشده» شمرده
        # می‌شد — دقیقاً همان مشکلی که گزارش شده بود. دکمه‌ی «پایان نظرسنجی»
        # برای تایید صریح و ثبتِ completed_by/completed_at دقیق همچنان می‌ماند.
        if not (week_state and week_state.is_completed):
            week_state = week_state or MentorReportWeek(school_class=school_class, week_index=week_index)
            week_state.is_completed = True
            week_state.completed_at = timezone.now()
            week_state.completed_by = request.user
            week_state.admin_unlocked = False
            week_state.unlocked_by = None
            week_state.unlocked_at = None
            week_state.save()
        return render(request, "mentor_panel/weekly_report_week_finish.html", {
            **base_ctx,
            "reports": reports_qs.select_related("student").order_by("student__first_name", "student__last_name"),
            "is_completed": bool(week_state and week_state.is_completed),
        })

    eval_form = get_active_mentor_form(school_class)
    if eval_form is None:
        messages.error(
            request,
            "فرم ارزیابی منتور هنوز توسط مدیر تعریف نشده است. لطفاً از پنل جنگو ادمین یک فرم ارزیابی (نوع: گزارش منتور) بسازید.",
        )
        return redirect("mentor_panel:weekly_report_weeks", class_pk=class_pk)
    questions = list(eval_form.questions.all())

    existing_report = MentorReport.objects.filter(
        school_class=school_class, student=student, mentor=mentor, week_start=start,
    ).first()
    initial = {}
    if existing_report:
        initial["notes"] = existing_report.notes
        initial.update({
            f"q_{a.question_id}": _score_choice_str(a.score)
            for a in existing_report.answers.all()
        })

    # ---- گزینه‌ی «کپی از هفته قبل» ----
    # چون فرم برای هر دانش‌آموز ۸ سوال × ۱۱ گزینه دارد، پر کردن دستی آن هر هفته
    # برای منتورهایی که چند کلاس دارند طاقت‌فرساست؛ اگر همین دانش‌آموز هفته‌ی قبل
    # هم گزارشی داشته، نمراتش را در اختیار جاوااسکریپت صفحه می‌گذاریم تا با یک
    # کلیک روی دکمه‌ی «کپی از هفته قبل» به‌عنوان نقطه‌ی شروع پر شوند (کاربر همچنان
    # قبل از ثبت می‌تواند هرکدام را تغییر بدهد).
    prev_scores = None
    if not existing_report and week_index > 1:
        prev_start, _ = mentor_report_week_bounds(school_class, week_index - 1)
        prev_report = MentorReport.objects.filter(
            school_class=school_class, student=student, mentor=mentor, week_start=prev_start,
        ).first()
        if prev_report:
            prev_scores = {
                f"q_{a.question_id}": _score_choice_str(a.score)
                for a in prev_report.answers.all()
            }
            prev_scores["notes"] = prev_report.notes or ""

    if request.method == "POST" and request.POST.get("action") == "save":
        form = MentorWeekAnswerForm(request.POST, questions=questions)
        if form.is_valid():
            with transaction.atomic():
                scores = [form.get_score(q) for q in questions]
                numeric_scores = [s for s in scores if s is not None]
                average = sum(numeric_scores) / len(numeric_scores) if numeric_scores else None

                report, _ = MentorReport.objects.update_or_create(
                    school_class=school_class, student=student, mentor=mentor, week_start=start,
                    defaults={"notes": form.cleaned_data["notes"], "average_score": average},
                )
                for q in questions:
                    MentorReportAnswer.objects.update_or_create(
                        report=report, question=q, defaults={"score": form.get_score(q)},
                    )
                log_action(request, action="create", section="Mentor Report", obj=report,
                           description=f"هفته {week_index} — میانگین: {average}")
            messages.success(request, f"گزارش «{student.full_name}» ثبت شد.")
            return redirect("mentor_panel:weekly_report_week", class_pk=class_pk, week_index=week_index)
    else:
        form = MentorWeekAnswerForm(initial=initial, questions=questions)

    position = next((i for i, s in enumerate(students, start=1) if s.pk == student.pk), None)

    return render(request, "mentor_panel/weekly_report_week.html", {
        **base_ctx,
        "form": form, "student": student, "position": position,
        "students": students, "reported_ids": reported_ids,
        "is_edit": existing_report is not None,
        "prev_scores": prev_scores,
    })


@mentor_required
def attendance_form(request, class_pk):
    """
    ثبت حضور و غیاب فقط در بازه‌ی زمانی واقعی همان جلسه باز است (طبق ساعت کلاس ±
    بافر تنظیمات آموزشگاه). برای هر دانش‌آموز فقط وضعیت (حاضر/غایب/غیبت موجه/
    تاخیر/خروج زودهنگام) انتخاب می‌شود؛ برای تاخیر یا خروج زودهنگام هم عدد دقیقه
    وارد می‌شود تا در پایان ترم، مجموع دقایق واقعی حضور هر دانش‌آموز (مدت جلسه
    منهای همین دقایق) قابل محاسبه باشد — رجوع کنید به attendance.services.
    """
    school_class = get_object_or_404(mentor_classes_qs(request.user), pk=class_pk)
    settings_obj = SchoolSettings.load()
    if settings_obj.attendance_managed_by != "mentor":
        messages.error(request, "بر اساس تنظیمات آموزشگاه، ثبت حضور و غیاب بر عهده استاد است.")
        return redirect("mentor_panel:class_detail", pk=class_pk)

    date_str = request.GET.get("date") or request.POST.get("date")
    session_date = datetime.date.fromisoformat(date_str) if date_str else timezone.now().date()
    same_page_url = f"{request.path}?date={session_date.isoformat()}"

    session = resolve_class_session_for_date(school_class, session_date)
    if session is None:
        return render(request, "mentor_panel/attendance_form.html", {
            "school_class": school_class, "session": None, "status": "no_session",
            "session_date": session_date, "entries": [],
        })

    status = session_attendance_status(session)
    is_open = session_attendance_is_open(status)
    window_start, window_end = session_attendance_window(session)

    students = [e.student for e in school_class.enrollments.select_related("student").filter(status=DraftStatus.APPROVED)]
    existing = {r.student_id: r for r in session.attendance_records.all()}

    # ---- ثبت گروهی «کل کلاس سر وقت حاضر بود» — میان‌بر برای حالت رایج ----
    if request.method == "POST" and request.POST.get("bulk_action") == "present_on_time":
        if status != "open":
            messages.error(request, "این جلسه در بازه‌ی زمانی زنده‌اش نیست.")
            return redirect(same_page_url)
        for student in students:
            AttendanceRecord.objects.update_or_create(
                session=session, student=student,
                defaults={
                    "status": AttendanceRecord.Status.PRESENT,
                    "late_minutes": 0, "early_leave_minutes": 0,
                    "recorded_by": request.user,
                },
            )
        if not session.is_held:
            session.is_held = True
            session.save(update_fields=["is_held"])
        log_action(
            request, action="create", section="Attendance", obj=session,
            description=f"ثبت گروهی: {len(students)} دانش‌آموز حاضر",
        )
        messages.success(request, "حضور همه‌ی دانش‌آموزان «حاضر» ثبت شد؛ در صورت نیاز می‌توانید استثناها را در جدول زیر اصلاح کنید.")
        return redirect(same_page_url)

    initial = [{
        "student_id": s.pk,
        "status": existing[s.pk].status if s.pk in existing else AttendanceRecord.Status.ABSENT,
        "late_minutes": existing[s.pk].late_minutes if s.pk in existing else 0,
        "early_leave_minutes": existing[s.pk].early_leave_minutes if s.pk in existing else 0,
    } for s in students]

    # ---- فرم گروهی وضعیت حضور / تاخیر / خروج زودهنگام ----
    if request.method == "POST":
        if not is_open:
            messages.error(request, "بازه‌ی ثبت حضور و غیاب این جلسه باز نیست.")
            return redirect(same_page_url)
        formset = AttendanceFormSet(request.POST, initial=initial)
        if formset.is_valid():
            for f in formset:
                d = f.cleaned_data
                AttendanceRecord.objects.update_or_create(
                    session=session, student_id=d["student_id"],
                    defaults={
                        "status": d["status"],
                        "late_minutes": d.get("late_minutes") or 0,
                        "early_leave_minutes": d.get("early_leave_minutes") or 0,
                        "recorded_by": request.user,
                    },
                )
            session.is_held = True
            session.save(update_fields=["is_held"])
            log_action(request, action="create", section="Attendance", obj=session,
                       description=f"{len(students)} دانش‌آموز")
            messages.success(request, "حضور و غیاب با موفقیت ثبت شد.")
            return redirect(same_page_url)
    else:
        formset = AttendanceFormSet(initial=initial)

    existing = {r.student_id: r for r in session.attendance_records.all()}  # به‌روزرسانی بعد از احتمالی ثبت بالا
    entries = [
        {"student": s, "form": f, "record": existing.get(s.pk)}
        for s, f in zip(students, formset.forms)
    ]
    return render(request, "mentor_panel/attendance_form.html", {
        "school_class": school_class, "session": session, "formset": formset,
        "entries": entries, "session_date": session_date,
        "status": status, "is_open": is_open,
        "window_start": window_start, "window_end": window_end,
        "session_minutes": session.duration_minutes(),
        "pending_sms": pending_absence_sms_count(session) if session.is_held else 0,
        "sms_enabled": settings_obj.sms_enabled,
    })


@mentor_required
def send_attendance_sms(request, class_pk):
    """ارسال پیامک غیبت/تاخیر برای جلسه‌ای که همین الان حضور و غیابش ثبت شد — برگرفته از پنل کارنامه."""
    school_class = get_object_or_404(mentor_classes_qs(request.user), pk=class_pk)
    date_str = request.POST.get("date")
    if request.method != "POST" or not date_str:
        return redirect("mentor_panel:attendance_form", class_pk=class_pk)

    session_date = datetime.date.fromisoformat(date_str)
    session = resolve_class_session_for_date(school_class, session_date)
    if session is None:
        return redirect(f"{reverse('mentor_panel:attendance_form', args=[class_pk])}?date={session_date.isoformat()}")

    result = send_session_absence_sms(session)
    if result["sent"]:
        messages.success(request, f"پیامک غیبت/تاخیر برای {result['sent']} خانواده ارسال شد.")
    if result["failed"]:
        messages.error(request, f"ارسال پیامک برای {result['failed']} مورد ناموفق بود.")
    if result["no_phone"]:
        messages.warning(request, f"{result['no_phone']} دانش‌آموز شماره تماس ثبت‌شده ندارند.")
    if not any(result.values()):
        messages.info(request, "پیامکی برای ارسال وجود نداشت (شاید قبلاً ارسال شده).")

    log_action(request, action="notify", section="Attendance", obj=session,
               description=f"پیامک غیبت/تاخیر: {result['sent']} ارسال شد")
    return redirect(f"{reverse('mentor_panel:attendance_form', args=[class_pk])}?date={session_date.isoformat()}")


@mentor_required
def issue_create(request, student_pk):
    student = get_object_or_404(mentor_students_qs(request.user), pk=student_pk)
    if request.method == "POST":
        form = StudentIssueForm(request.POST)
        if form.is_valid():
            issue = form.save(commit=False)
            issue.student = student
            issue.reported_by = request.user
            issue.save()
            log_action(request, action="create", section="Student Issue", obj=issue)
            messages.success(request, "مشکل با موفقیت ثبت شد.")
            return redirect("mentor_panel:student_detail", pk=student_pk)
    else:
        form = StudentIssueForm()
    return render(request, "mentor_panel/issue_form.html", {"form": form, "student": student})


@mentor_required
def equipment_list(request):
    classes = mentor_classes_qs(request.user)
    my_requests = EquipmentRequest.objects.filter(school_class__in=classes, requested_by=request.user).select_related("equipment", "school_class")
    received = EquipmentLog.objects.filter(school_class__in=classes, action=EquipmentLog.Action.CHECK_OUT).select_related("equipment", "school_class")

    request_form = EquipmentRequestForm()
    return_form = EquipmentReturnForm()

    if request.method == "POST" and "submit_request" in request.POST:
        class_pk = request.POST.get("school_class")
        school_class = get_object_or_404(classes, pk=class_pk)
        request_form = EquipmentRequestForm(request.POST)
        if request_form.is_valid():
            req = request_form.save(commit=False)
            req.school_class = school_class
            req.requested_by = request.user
            req.save()
            notify_admins(
                title=f"درخواست تجهیزات جدید — {school_class.name}",
                message=f"{req.equipment} × {req.quantity}", level="info",
            )
            messages.success(request, "درخواست تجهیزات ثبت شد و برای مدیر ارسال شد.")
            return redirect("mentor_panel:equipment_list")

    elif request.method == "POST" and "submit_return" in request.POST:
        class_pk = request.POST.get("school_class")
        school_class = get_object_or_404(classes, pk=class_pk)
        return_form = EquipmentReturnForm(request.POST)
        if return_form.is_valid():
            d = return_form.cleaned_data
            EquipmentLog.objects.create(
                equipment=d["equipment"], school_class=school_class, action=EquipmentLog.Action.RETURN,
                quantity=d["quantity"], condition_note=("خراب — " if d["condition"] == "broken" else "سالم — ") + d["description"],
                performed_by=request.user,
            )
            if d["condition"] == "ok":
                equip = d["equipment"]
                equip.available_count = min(equip.total_count, equip.available_count + d["quantity"])
                equip.save(update_fields=["available_count"])
            messages.success(request, "بازگشت تجهیزات ثبت شد.")
            return redirect("mentor_panel:equipment_list")

    return render(request, "mentor_panel/equipment.html", {
        "classes": classes, "my_requests": my_requests, "received": received,
        "request_form": request_form, "return_form": return_form,
    })


@mentor_required
def availability_list(request):
    mentor = request.user.mentor_profile
    if request.method == "POST":
        form = MentorAvailabilityForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.mentor = mentor
            obj.save()
            messages.success(request, "زمان آزاد اضافه شد.")
            return redirect("mentor_panel:availability_list")
    else:
        form = MentorAvailabilityForm()

    return render(request, "mentor_panel/availability_list.html", {
        "form": form, "availabilities": mentor.availabilities.all(),
    })


@mentor_required
def availability_delete(request, pk):
    mentor = request.user.mentor_profile
    avail = get_object_or_404(mentor.availabilities, pk=pk)
    if request.method == "POST":
        avail.delete()
        messages.success(request, "زمان آزاد حذف شد.")
    return redirect("mentor_panel:availability_list")
