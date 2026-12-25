"""توابع کمکی تحلیل روند عملکرد دانش‌آموز بر اساس گزارش‌های هفتگی منتور و استاد."""
import datetime
import math
from collections import defaultdict

from django.utils import timezone

from .models import MentorReport, MentorReportWeek, TeacherReport


def consecutive_weeks_below(student, threshold):
    count = 0
    qs = MentorReport.objects.filter(student=student).exclude(average_score=None).order_by("-week_start")
    for report in qs:
        if report.average_score < threshold:
            count += 1
        else:
            break
    return count


def consecutive_weeks_above(student, threshold):
    count = 0
    qs = MentorReport.objects.filter(student=student).exclude(average_score=None).order_by("-week_start")
    for report in qs:
        if report.average_score > threshold:
            count += 1
        else:
            break
    return count


ALERT_LABELS = {
    "severe_decline": "افت شدید",
    "mild_decline": "افت ملایم",
    "strong_growth": "رشد چشمگیر",
    "mild_growth": "رشد ملایم",
    "stable": "پایدار",
    "no_data": "بدون گزارش",
}


def student_alert_status(student, school_settings):
    """بر اساس قوانین هشدار تنظیمات آموزشگاه، وضعیت روند دانش‌آموز را برمی‌گرداند."""
    threshold = float(school_settings.decline_growth_threshold)
    if not MentorReport.objects.filter(student=student).exclude(average_score=None).exists():
        return "no_data"

    below = consecutive_weeks_below(student, threshold)
    if below >= school_settings.severe_decline_weeks:
        return "severe_decline"
    if below >= school_settings.mild_decline_weeks:
        return "mild_decline"

    above = consecutive_weeks_above(student, threshold)
    if above >= school_settings.strong_growth_weeks:
        return "strong_growth"
    if above >= school_settings.mild_growth_weeks:
        return "mild_growth"

    return "stable"


def calculate_final_grade(student, school_class, school_settings=None):
    """محاسبه نمره نهایی دانش‌آموز در یک کلاس، بر اساس وزن‌های تعریف‌شده در تنظیمات آموزشگاه
    (یا وزن‌های اختصاصی همان دوره در صورت تعریف — نگاه کنید به Course.weights()).

    هر بخش به درصد (۰ تا ۱۰۰) نرمال می‌شود، سپس بر اساس وزن‌ها ترکیب می‌شود.
    نمره‌ی نهایی و ریز نمرات همگی بر مبنای ۱۰۰ هستند (مطابق سیستم نمره‌دهی آموزشگاه).
    """
    from django.db.models import Avg
    from core.models import SchoolSettings
    from .models import Grade, TeacherReport, MentorReport
    from attendance.models import AttendanceRecord

    settings_obj = school_settings or SchoolSettings.load()
    weights = school_class.course.weights(settings_obj)

    # درصد امتحانات: میانگین (نمره / حداکثر نمره) در بین امتحانات این کلاس که نمره دارند
    grades = Grade.objects.filter(student=student, exam__school_class=school_class).select_related("exam")
    exam_pct = None
    if grades:
        ratios = [float(g.score) / float(g.exam.max_score) * 100 for g in grades if g.exam.max_score]
        exam_pct = sum(ratios) / len(ratios) if ratios else None

    teacher_avg = TeacherReport.objects.filter(student=student, school_class=school_class).aggregate(a=Avg("average_score"))["a"]
    teacher_pct = float(teacher_avg) * 10 if teacher_avg is not None else None

    mentor_avg = MentorReport.objects.filter(student=student, school_class=school_class).aggregate(a=Avg("average_score"))["a"]
    mentor_pct = float(mentor_avg) * 10 if mentor_avg is not None else None

    attendance_qs = AttendanceRecord.objects.filter(student=student, session__school_class=school_class)
    attendance_pct = None
    if attendance_qs.exists():
        present = attendance_qs.filter(status="present").count()
        attendance_pct = present / attendance_qs.count() * 100

    parts = [
        (exam_pct, weights["exam"]),
        (teacher_pct, weights["teacher"]),
        (mentor_pct, weights["mentor"]),
        (attendance_pct, weights["attendance"]),
    ]
    # بخش‌هایی که در تنظیمات وزن دارند (یعنی واقعاً باید در نمره نهایی لحاظ شوند)
    required = [(pct, weight) for pct, weight in parts if weight]
    available = [(pct, weight) for pct, weight in required if pct is not None]
    total_weight = sum(weight for _, weight in available)
    weighted_pct = sum(pct * weight for pct, weight in available) / total_weight if total_weight else 0

    final_score_100 = round(weighted_pct, 2)

    # is_complete یعنی همه‌ی بخش‌های دارای وزن، داده دارند — فقط در این حالت می‌توان
    # نمره را «قبول/مردود» قطعی دانست. وگرنه (داده ناقص یا اصلاً بدون داده)، نمره صرفاً
    # یک برآورد جزئی از داده‌های موجود تاکنون است و نباید به‌عنوان نتیجه نهایی قلمداد شود.
    is_complete = bool(required) and len(available) == len(required)
    has_data = bool(available)

    return {
        "exam_pct": exam_pct, "teacher_pct": teacher_pct, "mentor_pct": mentor_pct,
        "attendance_pct": attendance_pct,
        "exam_score_100": round(exam_pct, 2) if exam_pct is not None else None,
        "teacher_score_100": round(teacher_pct, 2) if teacher_pct is not None else None,
        "mentor_score_100": round(mentor_pct, 2) if mentor_pct is not None else None,
        "attendance_score_100": round(attendance_pct, 2) if attendance_pct is not None else None,
        "final_score": final_score_100,
        "is_passing": (final_score_100 >= float(settings_obj.passing_grade)) if is_complete else None,
        "has_data": has_data,
        "is_complete": is_complete,
    }


def generate_report_card(student, school_class, school_settings=None):
    from core.models import SchoolSettings
    from .models import ReportCard

    settings_obj = school_settings or SchoolSettings.load()
    result = calculate_final_grade(student, school_class, settings_obj)

    report_card, _ = ReportCard.objects.update_or_create(
        student=student, school_class=school_class,
        defaults={
            "course": school_class.course,
            "exam_score": result["exam_score_100"] or 0,
            "teacher_score": result["teacher_score_100"] or 0,
            "mentor_score": result["mentor_score_100"] or 0,
            "attendance_score": result["attendance_score_100"] or 0,
            "final_score": result["final_score"],
        },
    )
    return report_card, result


# ---------------------------------------------------------------------
# داده‌های اختصاصیِ کارنامه‌ی خانواده‌محور: حضور بدون نمره، ارزیابی منتور
# به‌صورت اسکیل، و نمرات امتحان به‌صورت نمودار.
# ---------------------------------------------------------------------

def attendance_summary_for(student, school_class):
    """
    خلاصه‌ی حضور و غیاب برای نمایش در کارنامه — بدون هیچ نمره‌ای، فقط تعداد و
    ساعت واقعی حضور. بر پایه‌ی attendance.services.student_class_attendance_summary
    (که مدت واقعی حضور را از ساعت ورود/خروج یا از duration_minutes() جلسه محاسبه می‌کند)
    تا منطق محاسبه در یک‌جا باقی بماند.
    """
    from attendance.services import student_class_attendance_summary

    s = student_class_attendance_summary(student, school_class)
    return {
        "total_sessions": s["sessions_held"],
        "attended_sessions": s["present"] + s["late"] + s["early_leave"],
        "absences_count": s["absent"],
        "excused_count": s["excused"],
        "late_count": s["late"],
        "hours_present": s["total_hours"],
        "has_data": s["recorded_count"] > 0,
    }


def mentor_scale_breakdown(student, school_class, weeks=12):
    """
    میانگین هر مهارتِ ارزیابی‌شده توسط منتور را روی مقیاس ۰ تا ۱۰ برمی‌گرداند —
    برای نمایش «اسکیل» (نوار مقیاس) در کارنامه، نه یک نمودار روند. هر مهارت
    شامل درصد موقعیت روی نوار (۰ تا ۱۰۰) هم هست تا مستقیم در CSS/SVG قابل رسم باشد.
    """
    from django.db.models import Avg
    from .models import MentorReportAnswer

    answers = (
        MentorReportAnswer.objects.filter(
            report__student=student, report__school_class=school_class, score__isnull=False,
        )
        .values("question_id", "question__text", "question__skill_label", "question__order")
        .annotate(avg_score=Avg("score"))
        .order_by("question__order")
    )
    skills = []
    for row in answers:
        avg = float(row["avg_score"])
        label = row["question__skill_label"] or row["question__text"]
        skills.append({
            "label": label,
            "value": round(avg, 1),
            "percent": round(max(0, min(10, avg)) / 10 * 100, 1),
        })

    overall = None
    if skills:
        overall_value = round(sum(s["value"] for s in skills) / len(skills), 1)
        overall = {"value": overall_value, "percent": round(max(0, min(10, overall_value)) / 10 * 100, 1)}

    return {"skills": skills, "overall": overall, "has_data": bool(skills)}


def exam_grades_for_report_card(student, school_class):
    """لیست نمرات امتحان (روی مبنای ۱۰۰) برای جدول/نمودار کارنامه."""
    from .models import Grade

    grades = (
        Grade.objects.filter(student=student, exam__school_class=school_class)
        .select_related("exam").order_by("exam__exam_date", "exam__id")
    )
    rows = []
    for g in grades:
        pct = round(float(g.score) / float(g.exam.max_score) * 100, 1) if g.exam.max_score else 0
        rows.append({
            "title": g.exam.title, "exam_type": g.exam.get_exam_type_display(),
            "score": g.score, "max_score": g.exam.max_score, "percent": pct,
        })
    chart = build_bar_chart([(r["title"], r["percent"]) for r in rows], max_value=100) if rows else None
    return {"rows": rows, "chart": chart, "has_data": bool(rows)}


def latest_report_for(student):
    return MentorReport.objects.filter(student=student).order_by("-week_start").first()


# ---------------------------------------------------------------------
# باکس‌های هفتگی گزارش منتور — از زمان شروع کلاس تا تعداد هفته‌های دوره
# ---------------------------------------------------------------------

def class_students_in_order(school_class):
    """دانش‌آموزان تاییدشده‌ی کلاس، به ترتیب ثبت‌نام — برای طی‌کردن نظرسنجی پشت‌سرهم."""
    from core.models import DraftStatus
    return [
        e.student for e in
        school_class.enrollments.select_related("student")
        .filter(status=DraftStatus.APPROVED)
        .order_by("enrolled_at", "id")
    ]


def mentor_report_total_weeks(school_class):
    """تعداد باکس‌های هفته برای این کلاس — از duration_weeks دوره‌ی مربوطه."""
    return school_class.course.duration_weeks


def mentor_report_week_bounds(school_class, week_index):
    """بازه‌ی میلادی هفته‌ی k ام (۱-پایه) این کلاس، بر اساس تاریخ شروع کلاس."""
    if not school_class.start_date:
        return None, None
    start = school_class.start_date + datetime.timedelta(days=(week_index - 1) * 7)
    end = start + datetime.timedelta(days=6)
    return start, end


def mentor_report_week_index_for_date(school_class, date):
    """شماره هفته‌ای که یک تاریخ مشخص در آن قرار می‌گیرد؛ اگر خارج از بازه‌ی دوره باشد None."""
    if not school_class.start_date or date < school_class.start_date:
        return None
    total = mentor_report_total_weeks(school_class)
    idx = (date - school_class.start_date).days // 7 + 1
    if idx > total:
        return None
    return idx


def mentor_report_week_status(school_class, week_index, week_state=None, today=None):
    """
    وضعیت یک باکس هفته را برمی‌گرداند:
      future            هنوز به این هفته نرسیده‌ایم — قفل
      active             هفته جاری — باز برای ثبت/ویرایش
      unlocked           هفته‌ی گذشته که مدیر دوباره بازش کرده — باز برای ثبت/ویرایش
      missed             هفته‌ی گذشته، بدون اتمام نظرسنجی و بدون بازکردن مدیر — قفل
      completed_locked   هفته‌ی گذشته که نظرسنجی‌اش تمام شده — فقط نمایش
    """
    today = today or timezone.localdate()
    start, end = mentor_report_week_bounds(school_class, week_index)
    if start is None:
        return "future"

    is_completed = bool(week_state and week_state.is_completed)
    is_unlocked = bool(week_state and week_state.admin_unlocked)
    # اگر منتور بعد از بازگشایی مدیر دوباره نظرسنجی را تمام کرده باشد (completed_at
    # جدیدتر از unlocked_at)، یعنی این «بازگشایی» دیگر منقضی شده — حتی اگر به هر
    # دلیلی admin_unlocked هنوز True مانده باشد. این جلوی برگشتنِ باگِ «هفته کامل
    # است ولی در گزارش عملکرد منتور به‌عنوان ثبت‌نشده حساب می‌شود» را می‌گیرد.
    if is_unlocked and is_completed and week_state.completed_at and (
        not week_state.unlocked_at or week_state.completed_at >= week_state.unlocked_at
    ):
        is_unlocked = False

    if today < start:
        return "future"
    if start <= today <= end:
        return "active"
    if is_unlocked:
        return "unlocked"
    return "completed_locked" if is_completed else "missed"


def mentor_report_week_is_open(status):
    return status in ("active", "unlocked")


def mentor_report_week_rows(school_class, today=None):
    """لیست تمام باکس‌های هفته‌ی این کلاس همراه با وضعیت و آمار ثبت گزارش — حداکثر ۲ کوئری، صرف‌نظر از تعداد هفته‌ها."""
    today = today or timezone.localdate()
    total = mentor_report_total_weeks(school_class)
    if not school_class.start_date or not total:
        return []

    students = class_students_in_order(school_class)
    student_ids = {s.pk for s in students}

    states = {w.week_index: w for w in MentorReportWeek.objects.filter(school_class=school_class)}

    reported_by_week = defaultdict(set)
    report_rows = MentorReport.objects.filter(
        school_class=school_class, student_id__in=student_ids,
    ).values("week_start", "student_id")
    for r in report_rows:
        reported_by_week[r["week_start"]].add(r["student_id"])

    rows = []
    for idx in range(1, total + 1):
        start, end = mentor_report_week_bounds(school_class, idx)
        state = states.get(idx)
        status = mentor_report_week_status(school_class, idx, state, today)
        reported_ids = reported_by_week.get(start, set())
        missing_students = [s for s in students if s.pk not in reported_ids]
        rows.append({
            "index": idx, "start": start, "end": end, "status": status,
            "is_open": mentor_report_week_is_open(status),
            "is_completed": bool(state and state.is_completed),
            "admin_unlocked": bool(state and state.admin_unlocked),
            "reported_count": len(students) - len(missing_students),
            "students_total": len(students),
            "missing_students": missing_students,
        })
    return rows


def mentor_report_active_week(school_class, today=None):
    """باکس هفته‌ی «جاری» کلاس را برمی‌گرداند (وضعیت active) یا None."""
    for row in mentor_report_week_rows(school_class, today):
        if row["status"] == "active":
            return row
    return None


def mentor_report_reopened_weeks(school_class, today=None):
    """باکس‌های هفته‌ای که مدیر دوباره باز کرده اما هنوز تکمیل نشده‌اند."""
    return [r for r in mentor_report_week_rows(school_class, today) if r["status"] == "unlocked"]


def score_series(student, model, weeks=12):
    """آخرین N رکورد نمره‌ی هفتگی را به ترتیب زمانی (قدیم به جدید) برمی‌گرداند."""
    qs = list(
        model.objects.filter(student=student).exclude(average_score=None).order_by("-week_start")[:weeks]
    )
    qs.reverse()
    return [(r.week_start, float(r.average_score)) for r in qs]


def student_skill_breakdown(student, answer_model, weeks=12):
    """
    برای هر سوالِ «امتیازی» که این دانش‌آموز حداقل یک پاسخ برایش ثبت شده، روند نمره‌ی
    هفتگیِ همان مهارت را برمی‌گرداند — نه فقط میانگین کل، بلکه مهارت‌به‌مهارت — تا هم
    وضعیت فعلی هر مهارت مشخص باشد، هم روند پیشرفت/افتش طی هفته‌های اخیر (برای نمایش
    در بخش آموزشیِ خانواده‌محور کارت دانش‌آموز).

    answer_model: MentorReportAnswer یا TeacherReportAnswer.
    خروجی بر اساس ترتیب تعریف سوالات در فرم ارزیابی مرتب می‌شود.
    """
    from core.jalali import jalali_str

    answers = (
        answer_model.objects.filter(report__student=student, score__isnull=False)
        .select_related("question", "report")
        .order_by("report__week_start")
    )
    by_question = {}
    for a in answers:
        by_question.setdefault(a.question, []).append((a.report.week_start, float(a.score)))

    skills = []
    for question, series in by_question.items():
        series = series[-weeks:]
        if not series:
            continue
        points = [(jalali_str(week, "%m/%d"), value) for week, value in series]
        latest = series[-1][1]
        previous = series[-2][1] if len(series) > 1 else None
        skills.append({
            "question": question,
            "label": question.display_label(),
            "latest": latest,
            "delta": round(latest - previous, 1) if previous is not None else None,
            "weeks_count": len(series),
            "chart": build_sparkline(points, width=260, height=64) if len(points) >= 2 else None,
            "detail_chart": build_sparkline(points, width=640, height=220) if len(points) >= 2 else None,
            "history": list(reversed(points)),  # جدیدترین هفته اول — برای جدول داخل مودال
        })
    skills.sort(key=lambda s: s["question"].order)
    return skills


def build_sparkline(points, width=560, height=140, min_value=0, max_value=10):
    """points: [(label, value), ...] به ترتیب زمانی. خروجی مختصات آماده برای رسم SVG در تمپلیت."""
    if not points:
        return None
    n = len(points)
    pad_x, pad_y = 24, 18
    plot_w = max(width - 2 * pad_x, 1)
    plot_h = max(height - 2 * pad_y, 1)
    value_range = max(max_value - min_value, 0.0001)

    def x_for(i):
        return pad_x + (i * plot_w / max(n - 1, 1))

    def y_for(v):
        v = max(min_value, min(max_value, v))
        return pad_y + plot_h - ((v - min_value) / value_range) * plot_h

    dots = []
    path_bits = []
    for i, (label, value) in enumerate(points):
        x, y = x_for(i), y_for(value)
        path_bits.append(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}")
        dots.append({"x": round(x, 1), "y": round(y, 1), "label": label, "value": value})

    grid = [
        {"value": v, "y": round(y_for(v), 1)}
        for v in (min_value, (min_value + max_value) / 2, max_value)
    ]

    return {
        "width": width, "height": height, "path": " ".join(path_bits), "dots": dots,
        "first_label": points[0][0], "last_label": points[-1][0],
        "grid": grid, "pad_x": pad_x,
    }


def build_bar_chart(points, width=560, height=150, min_value=0, max_value=None):
    """
    points: [(label, value), ...] از قدیم به جدید. مثل build_sparkline اما به‌جای خط،
    مستطیل‌های SVG (نمودار میله‌ای) تولید می‌کند — برای مقادیر شمارشی گسسته مثل
    «تعداد ثبت‌نام در هر ماه» که با نمودار خطی به‌اندازه‌ی میله‌ای خوانا نیست.
    بدون هیچ کتابخانه‌ی جاوااسکریپتی؛ همه‌ی مختصات همین‌جا در سرور محاسبه می‌شود.
    """
    if not points:
        return None
    n = len(points)
    pad_x, pad_y, label_h = 6, 14, 22
    plot_w = max(width - 2 * pad_x, 1)
    plot_h = max(height - pad_y - label_h, 1)

    values = [v for _, v in points]
    if max_value is None:
        max_value = max(values) if max(values) > 0 else 1
    value_range = max(max_value - min_value, 0.0001)

    slot_w = plot_w / n
    bar_w = max(min(slot_w * 0.5, 46), 6)
    baseline_y = pad_y + plot_h

    bars = []
    for i, (label, value) in enumerate(points):
        h = ((max(value, min_value) - min_value) / value_range) * plot_h if value else 0
        x = pad_x + i * slot_w + (slot_w - bar_w) / 2
        y = baseline_y - h
        bars.append({
            "x": round(x, 1), "y": round(y, 1), "width": round(bar_w, 1),
            "height": round(max(h, 1.5), 1) if value else 0,
            "label_x": round(x + bar_w / 2, 1), "label": label, "value": value,
        })

    return {"width": width, "height": height, "bars": bars, "baseline_y": round(baseline_y, 1)}


def build_donut_chart(segments, size=180, thickness=26):
    """
    نمودار حلقه‌ای (دونات) بدون هیچ کتابخانه‌ی جاوااسکریپتی — segments:
    [(label, value, color_var), ...]. مقادیر صفر یا منفی نادیده گرفته می‌شوند.
    خروجی شامل مسیر SVG هر بخش (به‌صورت stroke-dasharray روی یک دایره) و
    درصد هر بخش برای نمایش در راهنمای رنگی (legend) است.
    """
    segments = [(label, value, color) for label, value, color in segments if value and value > 0]
    total = sum(v for _, v, _ in segments)
    if not segments or not total:
        return None

    radius = (size - thickness) / 2
    circumference = 2 * math.pi * radius
    center = size / 2

    arcs = []
    offset = 0.0
    for label, value, color in segments:
        fraction = value / total
        length = fraction * circumference
        arcs.append({
            "label": label, "value": value, "color": color,
            "percent": round(fraction * 100, 1),
            "dasharray": f"{length:.2f} {circumference - length:.2f}",
            "dashoffset": round(-offset, 2),
        })
        offset += length

    return {"size": size, "radius": radius, "center": center, "thickness": thickness, "arcs": arcs, "total": total}


def alert_summary(school_settings, students=None):
    """برای همه‌ی دانش‌آموزان (یا زیرمجموعه‌ی داده‌شده)، وضعیت هشدار را محاسبه می‌کند."""
    from students.models import Student
    from core.models import DraftStatus
    if students is None:
        students = Student.objects.filter(status=DraftStatus.APPROVED, is_active=True)
    results = []
    for s in students:
        status = student_alert_status(s, school_settings)
        results.append((s, status, ALERT_LABELS[status]))
    return results


def mentor_performance_summary(settings_obj=None, mentor=None):
    """
    برای هر منتور، خلاصه‌ای از دو وظیفه‌ی تکرارشونده‌اش را برمی‌گرداند: تکمیل
    گزارش هفتگیِ هر کلاس، و (اگر طبق تنظیمات آموزشگاه ثبت حضور و غیاب هم بر
    عهده‌ی منتور باشد) ثبت حضور و غیاب هر جلسه‌ی برگزارشده. فقط هفته‌ها/جلساتی
    که زمانشان گذشته حساب می‌شوند — نه هفته‌ی جاری، نه جلسات آینده.

    خروجی برای هر منتور شامل شمارش کلی (برای نمایش خلاصه) و فهرست دقیق موارد
    ثبت‌نشده (برای پیگیری) است. با mentor=<MentorProfile> فقط همان یک منتور
    محاسبه می‌شود.
    """
    from classes.models import SchoolClass, ClassSession
    from attendance.models import AttendanceRecord
    from accounts.models import MentorProfile
    from core.models import Holiday, SchoolSettings, DraftStatus

    settings_obj = settings_obj or SchoolSettings.load()
    today = timezone.localdate()
    attendance_is_mentor_task = settings_obj.attendance_managed_by == "mentor"

    mentors_qs = MentorProfile.objects.select_related("user").filter(is_active=True)
    if mentor is not None:
        mentors_qs = mentors_qs.filter(pk=mentor.pk)

    holiday_dates = set(Holiday.objects.filter(date__lt=today).values_list("date", flat=True))

    results = []
    for mp in mentors_qs:
        classes = list(SchoolClass.objects.filter(mentor=mp, status=DraftStatus.APPROVED))

        weeks_due, weeks_done, missed_weeks = 0, 0, []
        last_completed_week_at = None
        for sc in classes:
            if not sc.start_date or not sc.course_id:
                continue
            for row in mentor_report_week_rows(sc, today=today):
                if row["status"] not in ("missed", "unlocked", "completed_locked"):
                    continue  # «آینده» یا «جاری» هنوز موعدش نرسیده
                weeks_due += 1
                if row["status"] == "completed_locked":
                    weeks_done += 1
                else:
                    missed_weeks.append({
                        "school_class": sc, "week_index": row["index"],
                        "start": row["start"], "end": row["end"],
                        "reported": row["reported_count"], "total": row["students_total"],
                        "reopened": row["status"] == "unlocked",
                    })
        last_completed_week_at = (
            MentorReportWeek.objects.filter(school_class__in=classes, is_completed=True)
            .order_by("-completed_at").values_list("completed_at", flat=True).first()
        )

        sessions_due, sessions_done, missing_attendance = 0, 0, []
        last_attendance_session_date = None
        if attendance_is_mentor_task and classes:
            sessions = list(
                ClassSession.objects.filter(
                    school_class__in=classes, date__lt=today, is_canceled=False,
                ).exclude(date__in=holiday_dates).select_related("school_class").order_by("date")
            )
            recorded_ids = set(
                AttendanceRecord.objects.filter(session__in=sessions)
                .values_list("session_id", flat=True).distinct()
            )
            for s in sessions:
                sessions_due += 1
                if s.pk in recorded_ids:
                    sessions_done += 1
                    if last_attendance_session_date is None or s.date > last_attendance_session_date:
                        last_attendance_session_date = s.date
                else:
                    missing_attendance.append({"school_class": s.school_class, "session": s})

        last_activity_date = None
        if last_completed_week_at is not None:
            last_activity_date = timezone.localtime(last_completed_week_at).date()
        if last_attendance_session_date is not None:
            if last_activity_date is None or last_attendance_session_date > last_activity_date:
                last_activity_date = last_attendance_session_date
        days_since_activity = (today - last_activity_date).days if last_activity_date else None

        results.append({
            "mentor": mp,
            "classes_count": len(classes),
            "weeks_due": weeks_due, "weeks_done": weeks_done, "missed_weeks": missed_weeks,
            "weeks_percent": round(weeks_done / weeks_due * 100) if weeks_due else None,
            "sessions_due": sessions_due, "sessions_done": sessions_done,
            "missing_attendance": missing_attendance,
            "sessions_percent": round(sessions_done / sessions_due * 100) if sessions_due else None,
            "attendance_is_mentor_task": attendance_is_mentor_task,
            "outstanding_count": len(missed_weeks) + len(missing_attendance),
            "last_activity_date": last_activity_date,
            "days_since_activity": days_since_activity,
        })

    results.sort(key=lambda r: (-r["outstanding_count"], -(r["days_since_activity"] or 0)))
    return results
