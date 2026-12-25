import datetime

from django.contrib import messages
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from accounts.decorators import teacher_required
from attendance.models import AttendanceRecord
from attendance.services import pending_absence_sms_count, send_session_absence_sms
from classes.models import SchoolClass, ClassSession, ClassFile
from core.middleware import log_action
from core.models import DraftStatus, SchoolSettings, ClassNote, Notification, notify_admins
from evaluations.models import EvaluationForm, EvaluationQuestion, TeacherReport, TeacherReportAnswer, Exam, TeacherComment
from students.models import Student

from .forms import (
    TeacherWeeklyReportForm, AttendanceFormSet, ClassSessionForm, TeacherClassNoteForm, ClassFileForm,
    TeacherAvailabilityForm, TeacherCommentForm,
)


def current_week_start(today=None):
    """نزدیک‌ترین شنبه‌ی این هفته (یا امروز اگر شنبه باشد)."""
    today = today or timezone.now().date()
    offset = (today.weekday() - 5) % 7  # Python: Mon=0 ... Sat=5, Sun=6
    return today - datetime.timedelta(days=offset)


def teacher_classes_qs(user):
    return SchoolClass.objects.filter(
        teacher=user.teacher_profile, status=DraftStatus.APPROVED,
    ).select_related("course", "mentor__user")


def teacher_students_qs(user):
    return Student.objects.filter(
        status=DraftStatus.APPROVED,
        enrollments__school_class__in=teacher_classes_qs(user),
        enrollments__status=DraftStatus.APPROVED,
    ).distinct()


def get_active_teacher_form(school_class):
    """فرم ارزیابی استاد مربوط به دوره‌ی این کلاس، یا یک فرم فعال پیش‌فرض."""
    if school_class.course.teacher_eval_form and school_class.course.teacher_eval_form.is_active:
        return school_class.course.teacher_eval_form
    return EvaluationForm.objects.filter(form_for="teacher_report", is_active=True).first()


@teacher_required
def index(request):
    teacher = request.user.teacher_profile
    settings_obj = SchoolSettings.load()
    classes = teacher_classes_qs(request.user)
    students = teacher_students_qs(request.user)
    week_start = current_week_start()
    today = timezone.now().date()
    attendance_enabled = settings_obj.attendance_managed_by == "teacher"

    upcoming_sessions = ClassSession.objects.filter(
        school_class__in=classes, date__gte=today, is_held=False
    ).select_related("school_class").order_by("date")[:5]

    sessions_today = ClassSession.objects.filter(school_class__in=classes, date=today)

    reported_student_ids = set(
        TeacherReport.objects.filter(teacher=teacher, week_start=week_start).values_list("student_id", flat=True)
    )
    missing_reports = [s for s in students if s.pk not in reported_student_ids]

    unlogged_attendance = []
    if attendance_enabled:
        unlogged_attendance = [
            s for s in sessions_today if s.attendance_records.count() < s.school_class.student_count()
        ]

    return render(request, "teacher_panel/dashboard.html", {
        "classes_count": classes.count(),
        "students_count": students.count(),
        "sessions_today_count": sessions_today.count(),
        "upcoming_sessions": upcoming_sessions,
        "missing_reports": missing_reports,
        "attendance_enabled": attendance_enabled,
        "unlogged_attendance": unlogged_attendance,
        "week_start": week_start,
    })


@teacher_required
def class_list(request):
    classes = teacher_classes_qs(request.user)
    return render(request, "teacher_panel/class_list.html", {"classes": classes})


@teacher_required
def class_detail(request, pk):
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=pk)
    settings_obj = SchoolSettings.load()
    teacher = request.user.teacher_profile
    attendance_enabled = settings_obj.attendance_managed_by == "teacher"
    enrollments = school_class.enrollments.select_related("student").filter(status=DraftStatus.APPROVED)

    rows = []
    for e in enrollments:
        latest_report = TeacherReport.objects.filter(
            school_class=school_class, student=e.student, teacher=teacher
        ).order_by("-week_start").first()
        rows.append({"student": e.student, "latest_report": latest_report})

    if request.method == "POST" and "send_note" in request.POST:
        note_form = TeacherClassNoteForm(request.POST)
        if note_form.is_valid():
            note = note_form.save(commit=False)
            note.school_class = school_class
            note.author = request.user
            note.save()
            if note.audience == ClassNote.Audience.ADMIN:
                notify_admins(
                    title=f"پیام جدید از استاد — {school_class.name}",
                    message=note.content, level="info",
                )
            elif school_class.mentor:
                Notification.objects.create(
                    recipient=school_class.mentor.user,
                    title=f"یادداشت جدید از استاد — {school_class.name}",
                    message=note.content, level="info",
                )
            messages.success(request, "پیام با موفقیت ارسال شد.")
            return redirect("teacher_panel:class_detail", pk=pk)
    else:
        note_form = TeacherClassNoteForm(initial={"audience": ClassNote.Audience.MENTOR})

    notes = school_class.notes.select_related("author").all()[:20]

    return render(request, "teacher_panel/class_detail.html", {
        "school_class": school_class,
        "rows": rows,
        "sessions": school_class.sessions.order_by("date")[:60],
        "exams": school_class.exams.all()[:10],
        "attendance_enabled": attendance_enabled,
        "note_form": note_form,
        "notes": notes,
    })


@teacher_required
def student_detail(request, pk):
    student = get_object_or_404(teacher_students_qs(request.user), pk=pk)
    school_class = student.enrollments.filter(
        status=DraftStatus.APPROVED, school_class__in=teacher_classes_qs(request.user)
    ).first().school_class

    return render(request, "teacher_panel/student_detail.html", {
        "student": student,
        "school_class": school_class,
        "attendance": student.attendance_records.select_related("session")[:15],
        "reports": student.teacher_reports.filter(teacher=request.user.teacher_profile)[:15],
        "grades": student.grades.select_related("exam")[:10],
        "comment": TeacherComment.objects.filter(student=student, school_class=school_class).first(),
    })


@teacher_required
def teacher_comment_edit(request, class_pk, student_pk):
    """نظر استاد برای کارنامه — یک متن آزاد و کلی که در کارنامه دانش‌آموز درج می‌شود."""
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=class_pk)
    student = get_object_or_404(
        Student, pk=student_pk, enrollments__school_class=school_class, enrollments__status=DraftStatus.APPROVED,
    )
    comment = TeacherComment.objects.filter(student=student, school_class=school_class).first()

    if request.method == "POST":
        form = TeacherCommentForm(request.POST)
        if form.is_valid():
            TeacherComment.objects.update_or_create(
                student=student, school_class=school_class,
                defaults={"teacher": request.user.teacher_profile, "text": form.cleaned_data["text"]},
            )
            log_action(request, action="update" if comment else "create", section="Teacher Comment", obj=student,
                       description="نظر استاد برای کارنامه ثبت شد")
            messages.success(request, "نظر شما برای کارنامه ثبت شد.")
            return redirect("teacher_panel:student_detail", pk=student_pk)
    else:
        form = TeacherCommentForm(initial={"text": comment.text if comment else ""})

    return render(request, "teacher_panel/teacher_comment_form.html", {
        "form": form, "student": student, "school_class": school_class, "comment": comment,
    })


@teacher_required
def weekly_report_create(request, class_pk, student_pk):
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=class_pk)
    student = get_object_or_404(
        Student, pk=student_pk, enrollments__school_class=school_class, enrollments__status=DraftStatus.APPROVED,
    )
    eval_form = get_active_teacher_form(school_class)
    if eval_form is None:
        messages.error(request, "فرم ارزیابی استاد هنوز توسط مدیر تعریف نشده است. لطفاً از پنل جنگو ادمین یک فرم ارزیابی (نوع: گزارش استاد) بسازید.")
        return redirect("teacher_panel:student_detail", pk=student_pk)

    questions = list(eval_form.questions.all())

    if request.method == "POST":
        form = TeacherWeeklyReportForm(request.POST, questions=questions)
        if form.is_valid():
            with transaction.atomic():
                scores = [form.get_score(q) for q in questions]
                numeric_scores = [s for s in scores if s is not None]
                average = sum(numeric_scores) / len(numeric_scores) if numeric_scores else None

                report, _ = TeacherReport.objects.update_or_create(
                    school_class=school_class, student=student,
                    teacher=request.user.teacher_profile, week_start=form.cleaned_data["week_start"],
                    defaults={
                        "notes": form.cleaned_data["notes"],
                        "suggestions": form.cleaned_data["suggestions"],
                        "average_score": average,
                    },
                )
                for q in questions:
                    TeacherReportAnswer.objects.update_or_create(
                        report=report, question=q,
                        defaults={"score": form.get_score(q)},
                    )
                log_action(request, action="create", section="Teacher Report", obj=report,
                           description=f"میانگین: {average}")
            if average is not None:
                messages.success(request, f"گزارش هفتگی ثبت شد. میانگین امتیاز: {average:.1f}")
            else:
                messages.success(request, "گزارش هفتگی ثبت شد.")
            return redirect("teacher_panel:student_detail", pk=student_pk)
    else:
        form = TeacherWeeklyReportForm(initial={"week_start": current_week_start()}, questions=questions)

    return render(request, "teacher_panel/weekly_report_form.html", {
        "form": form, "student": student, "school_class": school_class,
    })


@teacher_required
def attendance_form(request, class_pk):
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=class_pk)
    settings_obj = SchoolSettings.load()
    if settings_obj.attendance_managed_by != "teacher":
        messages.error(request, "بر اساس تنظیمات آموزشگاه، ثبت حضور و غیاب بر عهده منتور است.")
        return redirect("teacher_panel:class_detail", pk=class_pk)

    date_str = request.GET.get("date") or request.POST.get("date")
    session_date = datetime.date.fromisoformat(date_str) if date_str else timezone.now().date()
    session, _ = ClassSession.objects.get_or_create(school_class=school_class, date=session_date)

    students = [e.student for e in school_class.enrollments.select_related("student").filter(status=DraftStatus.APPROVED)]
    existing = {r.student_id: r for r in session.attendance_records.all()}

    initial = [{
        "student_id": s.pk,
        "status": existing[s.pk].status if s.pk in existing else AttendanceRecord.Status.PRESENT,
        "check_in": existing[s.pk].check_in if s.pk in existing else None,
        "check_out": existing[s.pk].check_out if s.pk in existing else None,
        "late_minutes": existing[s.pk].late_minutes if s.pk in existing else 0,
        "early_leave_minutes": existing[s.pk].early_leave_minutes if s.pk in existing else 0,
    } for s in students]

    if request.method == "POST":
        formset = AttendanceFormSet(request.POST, initial=initial)
        if formset.is_valid():
            for f in formset:
                d = f.cleaned_data
                AttendanceRecord.objects.update_or_create(
                    session=session, student_id=d["student_id"],
                    defaults={
                        "status": d["status"], "check_in": d.get("check_in"), "check_out": d.get("check_out"),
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
            return redirect(f"{request.path}?date={session_date.isoformat()}")
    else:
        formset = AttendanceFormSet(initial=initial)

    entries = list(zip(students, formset.forms))
    return render(request, "teacher_panel/attendance_form.html", {
        "school_class": school_class, "session": session, "formset": formset,
        "entries": entries, "session_date": session_date,
        "pending_sms": pending_absence_sms_count(session) if session.is_held else 0,
        "sms_enabled": settings_obj.sms_enabled,
    })


@teacher_required
def send_attendance_sms(request, class_pk):
    """ارسال پیامک غیبت/تاخیر برای جلسه‌ای که همین الان حضور و غیابش ثبت شد — برگرفته از پنل کارنامه."""
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=class_pk)
    date_str = request.POST.get("date")
    if request.method != "POST" or not date_str:
        return redirect("teacher_panel:attendance_form", class_pk=class_pk)

    session_date = datetime.date.fromisoformat(date_str)
    session = get_object_or_404(ClassSession, school_class=school_class, date=session_date)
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
    return redirect(f"{reverse('teacher_panel:attendance_form', args=[class_pk])}?date={session_date.isoformat()}")


@teacher_required
def session_form(request, class_pk):
    """ثبت اطلاعات جلسه (موضوع، توضیحات، تکلیف/تمرین، فایل آموزشی) برای یک تاریخ مشخص.

    مانند صفحه‌ی حضور و غیاب، تاریخ جلسه از طریق querystring انتخاب می‌شود تا برای
    هر (کلاس، تاریخ) همواره یک جلسه‌ی واحد ساخته یا ویرایش شود.
    """
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=class_pk)
    date_str = request.GET.get("date") or request.POST.get("date")
    session_date = datetime.date.fromisoformat(date_str) if date_str else timezone.now().date()
    session, created = ClassSession.objects.get_or_create(school_class=school_class, date=session_date)

    if request.method == "POST":
        form = ClassSessionForm(request.POST, request.FILES, instance=session)
        if form.is_valid():
            form.save()
            log_action(request, action="create" if created else "update", section="Class Session", obj=session,
                       description=form.cleaned_data.get("topic", ""))
            messages.success(request, "اطلاعات جلسه با موفقیت ثبت شد.")
            return redirect("teacher_panel:class_detail", pk=class_pk)
    else:
        form = ClassSessionForm(instance=session)

    return render(request, "teacher_panel/session_form.html", {
        "school_class": school_class, "session": session, "session_date": session_date, "form": form,
    })


@teacher_required
def grade_entry(request, exam_pk):
    from evaluations.views import _grade_entry
    exam = get_object_or_404(Exam, pk=exam_pk, school_class__in=teacher_classes_qs(request.user))
    return _grade_entry(
        request, exam, "teacher_panel/grade_entry.html",
        "teacher_panel:class_detail", {"pk": exam.school_class_id},
    )


@teacher_required
def class_performance(request, pk):
    from evaluations.services import calculate_final_grade
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=pk)
    settings_obj = SchoolSettings.load()
    enrollments = school_class.enrollments.select_related("student").filter(status=DraftStatus.APPROVED)

    rows = []
    for e in enrollments:
        result = calculate_final_grade(e.student, school_class, settings_obj)
        rows.append({"student": e.student, "result": result})

    scored = [r for r in rows if r["result"]["has_data"]]
    scored_sorted = sorted(scored, key=lambda r: r["result"]["final_score"], reverse=True)

    avg_score = round(sum(r["result"]["final_score"] for r in scored) / len(scored), 2) if scored else None
    attendance_values = [r["result"]["attendance_pct"] for r in rows if r["result"]["attendance_pct"] is not None]
    avg_attendance = round(sum(attendance_values) / len(attendance_values), 1) if attendance_values else None

    return render(request, "teacher_panel/class_performance.html", {
        "school_class": school_class,
        "avg_score": avg_score,
        "avg_attendance": avg_attendance,
        "top_students": scored_sorted[:5],
        "weak_students": list(reversed(scored_sorted[-5:])) if scored_sorted else [],
        "no_data_students": [r["student"] for r in rows if not r["result"]["has_data"]],
        "total_students": len(rows),
    })


@teacher_required
def file_list(request, pk):
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=pk)
    if request.method == "POST":
        form = ClassFileForm(request.POST, request.FILES)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.school_class = school_class
            obj.uploaded_by = request.user
            obj.save()
            log_action(request, action="create", section="Class Files", obj=obj)
            messages.success(request, "فایل با موفقیت اضافه شد.")
            return redirect("teacher_panel:file_list", pk=pk)
    else:
        form = ClassFileForm()

    return render(request, "teacher_panel/file_list.html", {
        "school_class": school_class, "form": form, "files": school_class.files.select_related("uploaded_by").all(),
    })


@teacher_required
def file_delete(request, pk, file_pk):
    school_class = get_object_or_404(teacher_classes_qs(request.user), pk=pk)
    file_obj = get_object_or_404(ClassFile, pk=file_pk, school_class=school_class)
    if request.method == "POST":
        title = file_obj.title
        log_action(request, action="delete", section="Class Files", description=f"حذف فایل «{title}»")
        file_obj.delete()
        messages.success(request, "فایل حذف شد.")
    return redirect("teacher_panel:file_list", pk=pk)


@teacher_required
def availability_list(request):
    teacher = request.user.teacher_profile
    if request.method == "POST":
        form = TeacherAvailabilityForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.teacher = teacher
            obj.save()
            messages.success(request, "زمان آزاد اضافه شد.")
            return redirect("teacher_panel:availability_list")
    else:
        form = TeacherAvailabilityForm()

    return render(request, "teacher_panel/availability_list.html", {
        "form": form, "availabilities": teacher.availabilities.all(),
    })


@teacher_required
def availability_delete(request, pk):
    teacher = request.user.teacher_profile
    avail = get_object_or_404(teacher.availabilities, pk=pk)
    if request.method == "POST":
        avail.delete()
        messages.success(request, "زمان آزاد حذف شد.")
    return redirect("teacher_panel:availability_list")
