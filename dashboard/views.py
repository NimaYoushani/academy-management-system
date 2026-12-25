from django.contrib.auth.decorators import login_required
from django.db.models import Avg
from django.shortcuts import render, redirect
from django.utils import timezone

from accounts.models import TeacherProfile, MentorProfile
from core.jalali import jalali_format, jalali_month_buckets
from core.models import DraftStatus, SchoolSettings
from courses.models import Course
from classes.models import SchoolClass
from students.models import Student, StudentIssue
from evaluations.models import Exam, Grade, MentorReport, TeacherReport
from evaluations.services import build_bar_chart, build_sparkline
from equipment.models import Equipment, EquipmentRequest


@login_required
def index(request):
    if request.user.is_mentor():
        return redirect("mentor_panel:index")
    if request.user.is_teacher():
        return redirect("teacher_panel:index")
    if not request.user.is_admin():
        return redirect("dashboard:coming_soon")

    students_qs = Student.objects.filter(status=DraftStatus.APPROVED)
    classes_qs = SchoolClass.objects.filter(status=DraftStatus.APPROVED)

    stats = {
        "students_total": students_qs.count(),
        "students_active": students_qs.filter(is_active=True).count(),
        "students_inactive": students_qs.filter(is_active=False).count(),
        "classes_active": classes_qs.filter(class_status=SchoolClass.ClassStatus.ACTIVE).count(),
        "classes_finished": classes_qs.filter(class_status=SchoolClass.ClassStatus.FINISHED).count(),
        "courses_count": Course.objects.filter(status=Course.Status.ACTIVE).count(),
        "teachers_count": TeacherProfile.objects.filter(is_active=True).count(),
        "mentors_count": MentorProfile.objects.filter(is_active=True).count(),
    }

    avg_grade = Grade.objects.aggregate(avg=Avg("score"))["avg"]
    academic = {
        "avg_performance": round(avg_grade, 1) if avg_grade is not None else None,
        "declining_students": StudentIssue.objects.filter(
            severity=StudentIssue.Severity.HIGH
        ).values("student").distinct().count(),
        "upcoming_exams": Exam.objects.filter(exam_date__gte=timezone.now().date()).count(),
    }

    equipment_stats = {
        "total": Equipment.objects.count(),
        "available": Equipment.objects.filter(status=Equipment.Status.AVAILABLE).count(),
        "out": Equipment.objects.filter(status=Equipment.Status.OUT).count(),
        "broken": Equipment.objects.filter(status=Equipment.Status.BROKEN).count(),
        "pending_requests": EquipmentRequest.objects.filter(status=EquipmentRequest.Status.PENDING).count(),
    }

    pending_students = Student.objects.filter(status=DraftStatus.DRAFT).count()
    pending_classes = SchoolClass.objects.filter(status=DraftStatus.DRAFT).count()

    alerts = []
    if pending_students or pending_classes:
        alerts.append({
            "level": "warn",
            "text": f"{pending_students + pending_classes} مورد (دانش‌آموز/کلاس) در انتظار تایید شماست.",
        })
    if academic["declining_students"]:
        alerts.append({
            "level": "danger",
            "text": f"{academic['declining_students']} دانش‌آموز دارای مشکل با شدت بالا ثبت شده است.",
        })
    if equipment_stats["out"]:
        alerts.append({
            "level": "info",
            "text": f"{equipment_stats['out']} قلم تجهیزات در حال حاضر خارج از انبار است.",
        })
    if equipment_stats["pending_requests"]:
        alerts.append({
            "level": "warn",
            "text": f"{equipment_stats['pending_requests']} درخواست تجهیزات در انتظار تصمیم مدیر است.",
        })
    if not alerts:
        alerts.append({"level": "info", "text": "در حال حاضر هشدار مهمی برای نمایش وجود ندارد."})

    # ---- روند ثبت‌نام دانش‌آموزان (۶ ماه اخیر شمسی) ----
    # نمودار میله‌ای تعداد دانش‌آموزان تاییدشده‌ای که در هر ماه ثبت‌نام کرده‌اند؛
    # به مدیر کمک می‌کند رشد/افت جذب دانش‌آموز در طول زمان را ببیند، نه فقط عدد لحظه‌ای «کل دانش‌آموزان».
    month_buckets = jalali_month_buckets(6)
    enrollment_points = [
        (
            b["label"],
            Student.objects.filter(
                status=DraftStatus.APPROVED, created_at__date__gte=b["start"], created_at__date__lt=b["end"],
            ).count(),
        )
        for b in month_buckets
    ]
    enrollment_chart = build_bar_chart(enrollment_points) if any(v for _, v in enrollment_points) else None

    # ---- روند میانگین عملکرد کل آموزشگاه (۱۰ هفته اخیر) ----
    # میانگین نمرات هفتگی گزارش‌های استاد و منتور (هر دو، در همه‌ی کلاس‌ها) را بر اساس
    # هفته کنار هم می‌گذارد تا رشد/افت کلی سطح آموزشگاه در طول زمان دیده شود؛
    # کارت‌های آماری بالای صفحه فقط یک عدد لحظه‌ای نشان می‌دهند و روند را گم می‌کنند.
    weekly_scores = {}
    for model in (MentorReport, TeacherReport):
        rows = model.objects.exclude(average_score=None).values("week_start").annotate(avg=Avg("average_score"))
        for row in rows:
            weekly_scores.setdefault(row["week_start"], []).append(float(row["avg"]))

    performance_points = []
    for week_start in sorted(weekly_scores.keys())[-10:]:
        vals = weekly_scores[week_start]
        performance_points.append((jalali_format(week_start, "m/d"), round(sum(vals) / len(vals), 1)))
    performance_chart = build_sparkline(performance_points) if len(performance_points) >= 2 else None

    return render(request, "dashboard/index.html", {
        "today": timezone.localdate(),
        "stats": stats,
        "academic": academic,
        "equipment_stats": equipment_stats,
        "alerts": alerts,
        "enrollment_chart": enrollment_chart,
        "performance_chart": performance_chart,
    })


@login_required
def coming_soon(request):
    if request.user.is_admin():
        return redirect("dashboard:index")
    if request.user.is_mentor():
        return redirect("mentor_panel:index")
    if request.user.is_teacher():
        return redirect("teacher_panel:index")
    return render(request, "dashboard/coming_soon.html", {"panel_name": "کاربر"})
