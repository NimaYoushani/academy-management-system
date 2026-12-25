from collections import defaultdict

from django.contrib import messages
from django.db.models import Count, Max, Q
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse

from accounts.decorators import admin_required
from core.middleware import log_action
from core.models import SchoolSettings, DraftStatus
from .forms import EvaluationFormForm, EvaluationQuestionForm, ExamForm, GradeFormSet
from .models import EvaluationForm, EvaluationQuestion, MentorReportAnswer, TeacherReportAnswer, Exam, Grade, ReportCard
from .services import (
    alert_summary, ALERT_LABELS, calculate_final_grade, generate_report_card,
    build_bar_chart, build_donut_chart, build_sparkline, mentor_performance_summary,
)


def _answer_count(eval_form):
    return (
        MentorReportAnswer.objects.filter(question__form=eval_form).count()
        + TeacherReportAnswer.objects.filter(question__form=eval_form).count()
    )


def _courses_using(eval_form):
    from courses.models import Course
    return Course.objects.filter(teacher_eval_form=eval_form) | Course.objects.filter(mentor_eval_form=eval_form)


@admin_required
def form_list(request):
    form_for = request.GET.get("form_for", "")
    forms_qs = EvaluationForm.objects.annotate(question_count=Count("questions")).order_by("form_for", "title")
    if form_for:
        forms_qs = forms_qs.filter(form_for=form_for)
    return render(request, "evaluations/form_list.html", {
        "forms": forms_qs, "form_for": form_for,
        "form_for_choices": EvaluationForm.FormFor.choices,
    })


@admin_required
def form_edit(request, pk=None):
    instance = get_object_or_404(EvaluationForm, pk=pk) if pk else None
    if request.method == "POST":
        form = EvaluationFormForm(request.POST, instance=instance)
        if form.is_valid():
            obj = form.save()
            action = "update" if instance else "create"
            log_action(request, action=action, section="Evaluation Form Builder", obj=obj)
            messages.success(request, "فرم ارزیابی با موفقیت ذخیره شد.")
            return redirect("evaluations:form_detail", pk=obj.pk)
    else:
        form = EvaluationFormForm(instance=instance)
    return render(request, "evaluations/form_form.html", {"form": form, "instance": instance})


@admin_required
def form_detail(request, pk):
    eval_form = get_object_or_404(EvaluationForm, pk=pk)
    questions = list(eval_form.questions.all())
    return render(request, "evaluations/form_detail.html", {
        "eval_form": eval_form,
        "questions": questions,
        "courses_using": _courses_using(eval_form),
        "answer_count": _answer_count(eval_form),
    })


@admin_required
def form_delete(request, pk):
    eval_form = get_object_or_404(EvaluationForm, pk=pk)
    if request.method == "POST":
        title = str(eval_form)
        log_action(request, action="delete", section="Evaluation Form Builder", description=f"حذف فرم «{title}»")
        eval_form.delete()
        messages.success(request, "فرم ارزیابی حذف شد.")
        return redirect("evaluations:form_list")
    return redirect("evaluations:form_detail", pk=pk)


@admin_required
def form_toggle_active(request, pk):
    eval_form = get_object_or_404(EvaluationForm, pk=pk)
    if request.method == "POST":
        eval_form.is_active = not eval_form.is_active
        eval_form.save(update_fields=["is_active"])
        log_action(request, action="status_change", section="Evaluation Form Builder", obj=eval_form,
                   description="فعال" if eval_form.is_active else "غیرفعال")
        messages.success(request, "وضعیت فرم به‌روزرسانی شد.")
    return redirect("evaluations:form_detail", pk=pk)


@admin_required
def question_create(request, form_pk):
    eval_form = get_object_or_404(EvaluationForm, pk=form_pk)
    if request.method == "POST":
        qform = EvaluationQuestionForm(request.POST)
        if qform.is_valid():
            question = qform.save(commit=False)
            question.form = eval_form
            question.order = (eval_form.questions.aggregate(m=Max("order"))["m"] or 0) + 1
            question.save()
            log_action(request, action="create", section="Evaluation Form Builder", obj=question,
                       description=f"افزودن سوال به «{eval_form.title}»")
            messages.success(request, "سوال با موفقیت اضافه شد.")
            return redirect("evaluations:form_detail", pk=eval_form.pk)
    else:
        qform = EvaluationQuestionForm()
    return render(request, "evaluations/question_form.html", {"form": qform, "eval_form": eval_form, "question": None})


@admin_required
def question_edit(request, pk):
    question = get_object_or_404(EvaluationQuestion, pk=pk)
    eval_form = question.form
    if request.method == "POST":
        qform = EvaluationQuestionForm(request.POST, instance=question)
        if qform.is_valid():
            qform.save()
            log_action(request, action="update", section="Evaluation Form Builder", obj=question)
            messages.success(request, "سوال با موفقیت ویرایش شد.")
            return redirect("evaluations:form_detail", pk=eval_form.pk)
    else:
        qform = EvaluationQuestionForm(instance=question)
    return render(request, "evaluations/question_form.html", {"form": qform, "eval_form": eval_form, "question": question})


@admin_required
def question_delete(request, pk):
    question = get_object_or_404(EvaluationQuestion, pk=pk)
    form_pk = question.form_id
    if request.method == "POST":
        text = question.text
        log_action(request, action="delete", section="Evaluation Form Builder", description=f"حذف سوال «{text[:80]}»")
        question.delete()
        messages.success(request, "سوال حذف شد.")
    return redirect("evaluations:form_detail", pk=form_pk)


@admin_required
def question_move(request, pk, direction):
    question = get_object_or_404(EvaluationQuestion, pk=pk)
    if request.method == "POST":
        siblings = list(question.form.questions.order_by("order", "id"))
        idx = siblings.index(question)
        swap_idx = idx - 1 if direction == "up" else idx + 1
        if 0 <= swap_idx < len(siblings):
            other = siblings[swap_idx]
            question.order, other.order = other.order, question.order
            question.save(update_fields=["order"])
            other.save(update_fields=["order"])
    return redirect("evaluations:form_detail", pk=question.form_id)


@admin_required
def alerts_list(request):
    settings_obj = SchoolSettings.load()
    status_filter = request.GET.get("status", "")
    results = alert_summary(settings_obj)

    if status_filter:
        results = [r for r in results if r[1] == status_filter]
    else:
        # پیش‌فرض: فقط دانش‌آموزانی که وضعیت پایدار/بدون‌گزارش ندارند نشان داده شوند
        results = [r for r in results if r[1] not in ("stable", "no_data")]

    results.sort(key=lambda r: (r[1] != "severe_decline", r[1] != "mild_decline", r[0].full_name))

    counts = {}
    for _, status, _ in alert_summary(settings_obj):
        counts[status] = counts.get(status, 0) + 1

    return render(request, "evaluations/alerts_list.html", {
        "results": results, "status_filter": status_filter,
        "alert_labels": ALERT_LABELS, "counts": counts,
    })


# ---------------------------------------------------------------------------
# مدیریت امتحانات و نمرات (ادمین)
# ---------------------------------------------------------------------------

@admin_required
def exam_create(request, class_pk):
    from classes.models import SchoolClass
    school_class = get_object_or_404(SchoolClass, pk=class_pk)
    if request.method == "POST":
        form = ExamForm(request.POST)
        if form.is_valid():
            exam = form.save(commit=False)
            exam.school_class = school_class
            exam.save()
            log_action(request, action="create", section="Exam Management", obj=exam)
            messages.success(request, "امتحان با موفقیت ثبت شد.")
            return redirect("evaluations:grade_entry", exam_pk=exam.pk)
    else:
        form = ExamForm()
    return render(request, "evaluations/exam_form.html", {"form": form, "school_class": school_class, "exam": None})


@admin_required
def exam_edit(request, pk):
    exam = get_object_or_404(Exam, pk=pk)
    if request.method == "POST":
        form = ExamForm(request.POST, instance=exam)
        if form.is_valid():
            form.save()
            log_action(request, action="update", section="Exam Management", obj=exam)
            messages.success(request, "امتحان به‌روزرسانی شد.")
            return redirect("evaluations:grade_entry", exam_pk=exam.pk)
    else:
        form = ExamForm(instance=exam)
    return render(request, "evaluations/exam_form.html", {"form": form, "school_class": exam.school_class, "exam": exam})


@admin_required
def exam_delete(request, pk):
    exam = get_object_or_404(Exam, pk=pk)
    class_pk = exam.school_class_id
    if request.method == "POST":
        title = exam.title
        log_action(request, action="delete", section="Exam Management", description=f"حذف امتحان «{title}»")
        exam.delete()
        messages.success(request, "امتحان حذف شد.")
    return redirect("classes:detail", pk=class_pk)


def _grade_entry(request, exam, template, redirect_url_name, redirect_kwargs=None):
    """منطق مشترک ثبت نمره برای پنل ادمین و پنل استاد."""
    from core.models import DraftStatus as DS
    students = [
        e.student for e in exam.school_class.enrollments.select_related("student").filter(status=DS.APPROVED)
    ]
    existing = {g.student_id: g for g in Grade.objects.filter(exam=exam)}
    initial = [{
        "student_id": s.pk,
        "score": existing[s.pk].score if s.pk in existing else None,
        "description": existing[s.pk].description if s.pk in existing else "",
    } for s in students]

    if request.method == "POST":
        formset = GradeFormSet(request.POST, initial=initial, form_kwargs={"max_score": exam.max_score})
        if formset.is_valid():
            saved = 0
            for f in formset:
                score = f.cleaned_data.get("score")
                if score is None:
                    continue
                prior = existing.get(f.cleaned_data["student_id"])
                before_score = str(prior.score) if prior else None
                grade, _ = Grade.objects.update_or_create(
                    exam=exam, student_id=f.cleaned_data["student_id"],
                    defaults={"score": score, "description": f.cleaned_data.get("description", ""),
                              "recorded_by": request.user},
                )
                if before_score != str(score):
                    log_action(request, action="update", section="Exam Management", obj=grade,
                               before={"score": before_score}, after={"score": str(score)},
                               description=f"نمره {exam.title}")
                saved += 1
            log_action(request, action="create", section="Exam Management", obj=exam,
                       description=f"ثبت {saved} نمره")
            messages.success(request, f"{saved} نمره با موفقیت ثبت شد.")
            return redirect(redirect_url_name, **(redirect_kwargs or {}))
    else:
        formset = GradeFormSet(initial=initial, form_kwargs={"max_score": exam.max_score})

    entries = list(zip(students, formset.forms))
    return render(request, template, {"exam": exam, "school_class": exam.school_class, "formset": formset, "entries": entries})


@admin_required
def grade_entry(request, exam_pk):
    exam = get_object_or_404(Exam, pk=exam_pk)
    return _grade_entry(request, exam, "evaluations/grade_entry.html", "classes:detail", {"pk": exam.school_class_id})


# ---------------------------------------------------------------------------
# کارنامه و نمره نهایی
# ---------------------------------------------------------------------------

@admin_required
def report_card_detail(request, student_pk, class_pk):
    from students.models import Student
    from classes.models import SchoolClass
    from .models import TeacherComment
    from .services import attendance_summary_for, mentor_scale_breakdown, exam_grades_for_report_card

    student = get_object_or_404(Student, pk=student_pk)
    school_class = get_object_or_404(SchoolClass, pk=class_pk)

    if request.method == "POST":
        report_card, result = generate_report_card(student, school_class)
        log_action(request, action="create", section="Report Card", obj=report_card,
                   description=f"نمره نهایی: {result['final_score']}")
        messages.success(request, "کارنامه محاسبه و ذخیره شد.")
    else:
        # همیشه تازه محاسبه می‌شود تا لینک عمومی (public_token) هم از همان ابتدا آماده باشد
        report_card, result = generate_report_card(student, school_class)

    comment = TeacherComment.objects.filter(student=student, school_class=school_class).select_related("teacher__user").first()
    public_path = reverse("evaluations_public:report_card", args=[report_card.public_token])

    return render(request, "evaluations/report_card_detail.html", {
        "student": student, "school_class": school_class, "result": result, "report_card": report_card,
        "attendance": attendance_summary_for(student, school_class),
        "mentor_scale": mentor_scale_breakdown(student, school_class),
        "exam_data": exam_grades_for_report_card(student, school_class),
        "comment": comment,
        "public_url": request.build_absolute_uri(public_path),
        "sms_enabled": SchoolSettings.load().sms_enabled,
    })


@admin_required
def report_card_send_sms(request, student_pk, class_pk):
    from students.models import Student
    from classes.models import SchoolClass
    from core.sms import send_sms, render_sms_template, resolve_parent_phone, SMSError

    student = get_object_or_404(Student, pk=student_pk)
    school_class = get_object_or_404(SchoolClass, pk=class_pk)

    if request.method != "POST":
        return redirect("evaluations:report_card_detail", student_pk=student_pk, class_pk=class_pk)

    settings_obj = SchoolSettings.load()
    if not settings_obj.sms_enabled:
        messages.error(request, "ارسال پیامک در تنظیمات آموزشگاه فعال نیست.")
        return redirect("evaluations:report_card_detail", student_pk=student_pk, class_pk=class_pk)

    report_card, result = generate_report_card(student, school_class)
    phone = resolve_parent_phone(student)
    if not phone:
        messages.error(request, "برای این دانش‌آموز شماره تماسی ثبت نشده است.")
        return redirect("evaluations:report_card_detail", student_pk=student_pk, class_pk=class_pk)

    link = request.build_absolute_uri(reverse("evaluations_public:report_card", args=[report_card.public_token]))
    message = render_sms_template(
        settings_obj.sms_tpl_report_card,
        school=settings_obj.name, student=student.full_name, course=school_class.course.title,
        **{"class": school_class.name}, final_score=result["final_score"], link=link,
    )
    try:
        send_sms(api_key=settings_obj.sms_api_key, sender=settings_obj.sms_sender, receptor=phone, message=message)
    except SMSError as e:
        messages.error(request, f"ارسال پیامک ناموفق بود: {e}")
        return redirect("evaluations:report_card_detail", student_pk=student_pk, class_pk=class_pk)

    from django.utils import timezone
    report_card.sms_sent = True
    report_card.sms_sent_at = timezone.now()
    report_card.save(update_fields=["sms_sent", "sms_sent_at"])
    log_action(request, action="notify", section="Report Card", obj=report_card, description=f"پیامک کارنامه به {phone} ارسال شد")
    messages.success(request, f"پیامک کارنامه برای {phone} ارسال شد.")
    return redirect("evaluations:report_card_detail", student_pk=student_pk, class_pk=class_pk)


@admin_required
def report_card_pdf(request, student_pk, class_pk):
    from students.models import Student
    from classes.models import SchoolClass
    from .pdf import build_report_card_pdf

    student = get_object_or_404(Student, pk=student_pk)
    school_class = get_object_or_404(SchoolClass, pk=class_pk)
    report_card, result = generate_report_card(student, school_class)

    pdf_bytes = build_report_card_pdf(student, school_class, report_card, result)
    log_action(request, action="export", section="Report Card", obj=report_card, description="دانلود PDF کارنامه")

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="karnameh-{student.pk}.pdf"'
    return response


# ---------------------------------------------------------------------------
# گزارش‌های مدیریتی
# ---------------------------------------------------------------------------

def _management_report_rows(request):
    """لیست (دانش‌آموز، کلاس، نتیجه محاسبه‌شده) بر اساس فیلترهای گزارش مدیریتی."""
    from classes.models import Enrollment
    from .services import student_alert_status

    settings_obj = SchoolSettings.load()
    enrollments = Enrollment.objects.filter(status=DraftStatus.APPROVED).select_related(
        "student", "school_class", "school_class__course", "school_class__teacher__user", "school_class__mentor__user",
    )

    student_id = request.GET.get("student", "")
    class_id = request.GET.get("class", "")
    course_id = request.GET.get("course", "")
    teacher_id = request.GET.get("teacher", "")
    mentor_id = request.GET.get("mentor", "")
    alert_filter = request.GET.get("alert", "")
    attendance_filter = request.GET.get("attendance", "")
    q = request.GET.get("q", "").strip()

    if student_id:
        enrollments = enrollments.filter(student_id=student_id)
    if class_id:
        enrollments = enrollments.filter(school_class_id=class_id)
    if course_id:
        enrollments = enrollments.filter(school_class__course_id=course_id)
    if teacher_id:
        enrollments = enrollments.filter(school_class__teacher_id=teacher_id)
    if mentor_id:
        enrollments = enrollments.filter(school_class__mentor_id=mentor_id)
    if q:
        enrollments = enrollments.filter(
            Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q)
        )

    alert_cache = {}
    rows = []
    for e in enrollments:
        result = calculate_final_grade(e.student, e.school_class, settings_obj)
        if e.student_id not in alert_cache:
            alert_cache[e.student_id] = student_alert_status(e.student, settings_obj)
        alert_status = alert_cache[e.student_id]
        if alert_filter and alert_status != alert_filter:
            continue
        if attendance_filter == "below50" and (result["attendance_pct"] is None or result["attendance_pct"] >= 50):
            continue
        if attendance_filter == "below75" and (result["attendance_pct"] is None or result["attendance_pct"] >= 75):
            continue
        rows.append({
            "student": e.student, "school_class": e.school_class, "result": result,
            "alert_status": alert_status, "alert_label": ALERT_LABELS.get(alert_status, alert_status),
        })
    return rows


@admin_required
def report_charts(request):
    """
    بخش «نمودار گزارشات» — تصویر کلی و بصری از وضعیت آموزشگاه که در جدول‌های
    متنی (گزارش‌های مدیریتی) به همین راحتی دیده نمی‌شود. همه‌ی نمودارها با
    SVG محاسبه‌شده در سرور رسم می‌شوند (بدون کتابخانه‌ی جاوااسکریپتی)، درست
    مثل نمودارهای داشبورد. هر میله/بخش، لینک به گزارش جزئیِ همان مورد است —
    برای دیدن جزئیات، فقط نمایش کافی نیست.
    """
    from django.db.models import Avg
    from django.urls import reverse
    from students.models import Student
    from classes.models import SchoolClass
    from attendance.models import AttendanceRecord
    from evaluations.models import MentorReport, TeacherReport
    from core.jalali import jalali_month_buckets, jalali_format

    settings_obj = SchoolSettings.load()
    mgmt_url = reverse("evaluations:management_reports")
    students_url = reverse("students:list")
    attendance_url = reverse("evaluations:attendance_report")

    def link_bars(chart, url_for_label):
        if chart:
            for b in chart["bars"]:
                b["url"] = url_for_label(b["label"])
        return chart

    def link_arcs(chart, url_for_label):
        if chart:
            for a in chart["arcs"]:
                a["url"] = url_for_label(a["label"])
        return chart

    # ---- روند ثبت‌نام دانش‌آموزان (۱۲ ماه اخیر) ----
    month_buckets = jalali_month_buckets(12)
    enrollment_points = [
        (
            b["label"],
            Student.objects.filter(
                status=DraftStatus.APPROVED, created_at__date__gte=b["start"], created_at__date__lt=b["end"],
            ).count(),
        )
        for b in month_buckets
    ]
    enrollment_chart = build_bar_chart(enrollment_points, height=170) if any(v for _, v in enrollment_points) else None
    enrollment_chart = link_bars(enrollment_chart, lambda label: f"{students_url}?status=active")

    # ---- روند میانگین عملکرد آموزشگاه (۱۶ هفته اخیر) ----
    weekly_scores = {}
    for model in (MentorReport, TeacherReport):
        rows = model.objects.exclude(average_score=None).values("week_start").annotate(avg=Avg("average_score"))
        for row in rows:
            weekly_scores.setdefault(row["week_start"], []).append(float(row["avg"]))
    performance_points = []
    for week_start in sorted(weekly_scores.keys())[-16:]:
        vals = weekly_scores[week_start]
        performance_points.append((jalali_format(week_start, "m/d"), round(sum(vals) / len(vals), 1)))
    performance_chart = build_sparkline(performance_points) if len(performance_points) >= 2 else None

    # ---- روند نرخ حضور ماهانه (۶ ماه اخیر) ----
    attendance_month_buckets = jalali_month_buckets(6)
    attendance_rate_points = []
    for b in attendance_month_buckets:
        month_qs = AttendanceRecord.objects.filter(session__date__gte=b["start"], session__date__lt=b["end"])
        total = month_qs.count()
        if total:
            attended = month_qs.filter(status__in=["present", "late"]).count()
            attendance_rate_points.append((b["label"], round(attended / total * 100, 1)))
    attendance_rate_chart = (
        build_sparkline(attendance_rate_points, min_value=0, max_value=100)
        if len(attendance_rate_points) >= 2 else None
    )

    # ---- توزیع سطح دانش‌آموزان ----
    level_labels = dict(Student.Level.choices)
    level_code_by_label = {v: k for k, v in level_labels.items()}
    level_counts = (
        Student.objects.filter(status=DraftStatus.APPROVED, is_active=True)
        .exclude(current_level="")
        .values("current_level").annotate(c=Count("id"))
    )
    level_colors = {"beginner": "var(--info)", "intermediate": "var(--warn)", "advanced": "var(--success)"}
    level_chart = build_donut_chart([
        (level_labels.get(row["current_level"], row["current_level"]), row["c"], level_colors.get(row["current_level"], "var(--accent)"))
        for row in level_counts
    ])
    level_chart = link_arcs(level_chart, lambda label: f"{students_url}?level={level_code_by_label.get(label, '')}")

    # ---- وضعیت کلی حضور و غیاب (همه‌ی رکوردهای ثبت‌شده) ----
    status_labels = dict(AttendanceRecord.Status.choices)
    status_code_by_label = {v: k for k, v in status_labels.items()}
    status_colors = {
        "present": "var(--success)", "late": "var(--warn)", "absent": "var(--danger)",
        "excused": "var(--info)", "early_leave": "var(--accent)",
    }
    attendance_counts = AttendanceRecord.objects.values("status").annotate(c=Count("id"))
    attendance_chart = build_donut_chart([
        (status_labels.get(row["status"], row["status"]), row["c"], status_colors.get(row["status"], "var(--ink-faint)"))
        for row in attendance_counts
    ])
    attendance_chart = link_arcs(attendance_chart, lambda label: f"{attendance_url}?status={status_code_by_label.get(label, '')}")

    # ---- میانگین نمره و تعداد هشدار به تفکیک کلاس / استاد / منتور ----
    # فقط دانش‌آموزانی که داده‌شان کامل است (is_complete) در میانگین لحاظ می‌شوند؛
    # وگرنه کلاسی که هنوز کسی نمره‌ی نهایی نگرفته، به‌اشتباه میانگین صفر نشان می‌دهد
    # (همان اصلی که در رفع باگ «بدون داده به‌جای مردود» رعایت شد).
    rows = _management_report_rows(request)
    by_class_scores, by_class_alerts, class_names = defaultdict(list), defaultdict(int), {}
    by_teacher_scores, teacher_names = defaultdict(list), {}
    by_mentor_scores, mentor_names = defaultdict(list), {}
    for r in rows:
        cls = r["school_class"]
        class_names[cls.pk] = cls.name
        if r["result"]["is_complete"]:
            by_class_scores[cls.pk].append(r["result"]["final_score"])
            if cls.teacher_id:
                teacher_names[cls.teacher_id] = str(cls.teacher)
                by_teacher_scores[cls.teacher_id].append(r["result"]["final_score"])
            if cls.mentor_id:
                mentor_names[cls.mentor_id] = str(cls.mentor)
                by_mentor_scores[cls.mentor_id].append(r["result"]["final_score"])
        if r["alert_status"] in ("severe_decline", "mild_decline"):
            by_class_alerts[cls.pk] += 1

    class_name_to_pk = {name: pk for pk, name in class_names.items()}
    class_score_points = [
        (class_names[pk], round(sum(scores) / len(scores), 1))
        for pk, scores in by_class_scores.items() if scores
    ]
    class_score_chart = build_bar_chart(class_score_points, max_value=20, height=170) if class_score_points else None
    class_score_chart = link_bars(class_score_chart, lambda label: f"{mgmt_url}?class={class_name_to_pk.get(label, '')}")

    class_alert_points = [(class_names[pk], count) for pk, count in by_class_alerts.items() if count]
    class_alert_chart = build_bar_chart(class_alert_points, height=170) if class_alert_points else None
    class_alert_chart = link_bars(class_alert_chart, lambda label: f"{mgmt_url}?class={class_name_to_pk.get(label, '')}")

    teacher_name_to_pk = {name: pk for pk, name in teacher_names.items()}
    teacher_score_points = [
        (teacher_names[pk], round(sum(scores) / len(scores), 1))
        for pk, scores in by_teacher_scores.items() if scores
    ]
    teacher_score_chart = build_bar_chart(teacher_score_points, max_value=20, height=170) if teacher_score_points else None
    teacher_score_chart = link_bars(teacher_score_chart, lambda label: f"{mgmt_url}?teacher={teacher_name_to_pk.get(label, '')}")

    mentor_name_to_pk = {name: pk for pk, name in mentor_names.items()}
    mentor_score_points = [
        (mentor_names[pk], round(sum(scores) / len(scores), 1))
        for pk, scores in by_mentor_scores.items() if scores
    ]
    mentor_score_chart = build_bar_chart(mentor_score_points, max_value=20, height=170) if mentor_score_points else None
    mentor_score_chart = link_bars(mentor_score_chart, lambda label: f"{mgmt_url}?mentor={mentor_name_to_pk.get(label, '')}")

    return render(request, "evaluations/report_charts.html", {
        "enrollment_chart": enrollment_chart,
        "performance_chart": performance_chart,
        "attendance_rate_chart": attendance_rate_chart,
        "level_chart": level_chart,
        "attendance_chart": attendance_chart,
        "class_score_chart": class_score_chart,
        "class_alert_chart": class_alert_chart,
        "teacher_score_chart": teacher_score_chart,
        "mentor_score_chart": mentor_score_chart,
    })



@admin_required
def management_reports(request):
    from students.models import Student
    from classes.models import SchoolClass
    from courses.models import Course
    from accounts.models import TeacherProfile, MentorProfile

    rows = _management_report_rows(request)

    return render(request, "evaluations/management_reports.html", {
        "rows": rows,
        "students": Student.objects.filter(status=DraftStatus.APPROVED).order_by("first_name"),
        "classes": SchoolClass.objects.filter(status=DraftStatus.APPROVED),
        "courses": Course.objects.all(),
        "teachers": TeacherProfile.objects.select_related("user"),
        "mentors": MentorProfile.objects.select_related("user"),
        "alert_labels": ALERT_LABELS,
        "filters": request.GET,
    })


@admin_required
def management_reports_export(request):
    import openpyxl
    from openpyxl.utils import get_column_letter

    rows = _management_report_rows(request)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "گزارش عملکرد"
    headers = ["دانش‌آموز", "کلاس", "دوره", "استاد", "منتور", "نمره امتحان", "نمره استاد",
               "نمره منتور", "درصد حضور", "نمره نهایی", "وضعیت", "هشدار"]
    ws.append(headers)
    for r in rows:
        res = r["result"]
        if not res["has_data"]:
            result_text = "بدون داده"
        elif not res["is_complete"]:
            result_text = "ناقص"
        else:
            result_text = "قبول" if res["is_passing"] else "مردود"
        ws.append([
            r["student"].full_name, r["school_class"].name, r["school_class"].course.title,
            str(r["school_class"].teacher) if r["school_class"].teacher_id else "—",
            str(r["school_class"].mentor) if r["school_class"].mentor_id else "—",
            res["exam_score_100"] if res["exam_pct"] is not None else None,
            res["teacher_score_100"] if res["teacher_pct"] is not None else None,
            res["mentor_score_100"] if res["mentor_pct"] is not None else None,
            round(res["attendance_pct"], 1) if res["attendance_pct"] is not None else None,
            res["final_score"] if res["has_data"] else None, result_text,
            ALERT_LABELS.get(r["alert_status"], r["alert_status"]),
        ])
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 18

    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="management-report.xlsx"'
    wb.save(response)
    log_action(request, action="export", section="Management Reports", description=f"{len(rows)} ردیف")
    return response


@admin_required
def attendance_report(request):
    """
    گزارش حضور و غیاب — فهرست رکوردهای حضور و غیاب با فیلتر بر اساس دانش‌آموز،
    کلاس و وضعیت. هم یک گزارش مستقل است، هم مقصد کلیک از نمودار دونات «وضعیت
    کلی حضور و غیاب» در صفحه‌ی نمودار گزارشات.
    """
    from django.core.paginator import Paginator
    from students.models import Student
    from classes.models import SchoolClass
    from attendance.models import AttendanceRecord

    records = AttendanceRecord.objects.select_related(
        "student", "session", "session__school_class",
    ).order_by("-session__date", "-id")

    student_id = request.GET.get("student", "")
    class_id = request.GET.get("class", "")
    status_filter = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()

    if student_id:
        records = records.filter(student_id=student_id)
    if class_id:
        records = records.filter(session__school_class_id=class_id)
    if status_filter:
        records = records.filter(status=status_filter)
    if q:
        records = records.filter(
            Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q)
        )

    paginator = Paginator(records, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "evaluations/attendance_report.html", {
        "page_obj": page_obj,
        "students": Student.objects.filter(status=DraftStatus.APPROVED).order_by("first_name"),
        "classes": SchoolClass.objects.filter(status=DraftStatus.APPROVED),
        "status_choices": AttendanceRecord.Status.choices,
        "student_id": student_id, "class_id": class_id, "status_filter": status_filter, "q": q,
    })


@admin_required
def mentor_performance(request):
    """
    گزارش عملکرد منتورها — برای هر منتور: چند هفته گزارش داشته، چند تا را واقعاً
    تکمیل کرده و کدام‌ها را نه؛ و (اگر حضور و غیاب هم بر عهده‌ی منتور باشد) کدام
    جلسات هنوز حضور و غیابشان ثبت نشده. برخلاف گزارش‌های دیگر که میانگین و
    نتیجه‌ی نهایی را نشان می‌دهند، این صفحه مشخصاً روی «کارِ انجام‌نشده» تمرکز دارد.
    """
    settings_obj = SchoolSettings.load()
    summary = mentor_performance_summary(settings_obj=settings_obj)

    total_mentors = len(summary)
    fully_caught_up = sum(1 for r in summary if r["outstanding_count"] == 0)
    total_missed_weeks = sum(len(r["missed_weeks"]) for r in summary)
    total_missing_attendance = sum(len(r["missing_attendance"]) for r in summary)

    return render(request, "evaluations/mentor_performance.html", {
        "summary": summary,
        "total_mentors": total_mentors,
        "fully_caught_up": fully_caught_up,
        "total_missed_weeks": total_missed_weeks,
        "total_missing_attendance": total_missing_attendance,
        "attendance_is_mentor_task": settings_obj.attendance_managed_by == "mentor",
    })
