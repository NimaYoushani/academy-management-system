"""محاسبه‌ی خلاصه‌ی حضور و غیاب دانش‌آموز — تعداد هر وضعیت و مجموع ساعت حضور واقعی."""
import datetime

from .models import AttendanceRecord

ATTENDED_STATUSES = (
    AttendanceRecord.Status.PRESENT,
    AttendanceRecord.Status.LATE,
    AttendanceRecord.Status.EARLY_LEAVE,
)


def _session_duration_minutes(session):
    return session.duration_minutes()


def _record_duration_minutes(record):
    """
    مدت حضور واقعیِ یک رکورد بر حسب دقیقه:
      - اگر ساعت ورود و خروج هر دو ثبت شده باشند (از دکمه‌های سریع)، از تفاضل آن‌ها.
      - وگرنه از کل بازه‌ی جلسه منهای دقایق تاخیر/خروج زودهنگام ثبت‌شده (برای ثبت‌های دستی/قدیمی).
    """
    session = record.session
    if record.check_in and record.check_out:
        delta = (
            datetime.datetime.combine(session.date, record.check_out)
            - datetime.datetime.combine(session.date, record.check_in)
        )
        return max(0, int(delta.total_seconds() // 60))
    total = _session_duration_minutes(session)
    return max(0, total - record.late_minutes - record.early_leave_minutes)


def student_class_attendance_summary(student, school_class):
    """خلاصه‌ی حضور و غیاب یک دانش‌آموز در یک کلاس مشخص — تعداد هر وضعیت + مجموع ساعت حضور."""
    sessions_held = school_class.sessions.filter(is_held=True).count()
    records = list(
        AttendanceRecord.objects.filter(student=student, session__school_class=school_class).select_related("session")
    )

    counts = {choice.value: 0 for choice in AttendanceRecord.Status}
    total_minutes = 0
    for r in records:
        counts[r.status] = counts.get(r.status, 0) + 1
        if r.status in ATTENDED_STATUSES:
            total_minutes += _record_duration_minutes(r)

    recorded_count = len(records)
    attended_count = counts.get(AttendanceRecord.Status.PRESENT, 0) + counts.get(AttendanceRecord.Status.LATE, 0) + counts.get(AttendanceRecord.Status.EARLY_LEAVE, 0)
    return {
        "school_class": school_class,
        "sessions_held": sessions_held,
        "recorded_count": recorded_count,
        "no_record_count": max(0, sessions_held - recorded_count),
        "present": counts.get(AttendanceRecord.Status.PRESENT, 0),
        "absent": counts.get(AttendanceRecord.Status.ABSENT, 0),
        "excused": counts.get(AttendanceRecord.Status.EXCUSED, 0),
        "late": counts.get(AttendanceRecord.Status.LATE, 0),
        "early_leave": counts.get(AttendanceRecord.Status.EARLY_LEAVE, 0),
        "total_minutes": total_minutes,
        "total_hours": round(total_minutes / 60, 1),
        "attendance_rate": round((attended_count / sessions_held) * 100) if sessions_held else None,
    }


def student_attendance_summaries(student):
    """خلاصه‌ی حضور و غیاب دانش‌آموز به تفکیک همه‌ی کلاس‌هایی که در آن‌ها ثبت‌نام تاییدشده دارد."""
    from core.models import DraftStatus
    from classes.models import SchoolClass

    class_ids = (
        student.enrollments.filter(status=DraftStatus.APPROVED)
        .values_list("school_class_id", flat=True).distinct()
    )
    classes = SchoolClass.objects.filter(pk__in=class_ids).select_related("course").order_by("-start_date")
    return [student_class_attendance_summary(student, sc) for sc in classes]


# ---------------------------------------------------------------------
# پیامک غیبت و تاخیر — برگرفته از پنل «کارنامه» (آموزشگاه زبان)، برای ارسال
# سریع بعد از ثبت حضور و غیاب یک جلسه. نگاه کنید به core/sms.py.
# ---------------------------------------------------------------------

def pending_absence_sms_count(session):
    """تعداد رکوردهای غایب/تاخیردار این جلسه که هنوز پیامکشان ارسال نشده — برای نمایش دکمه."""
    return AttendanceRecord.objects.filter(
        session=session, status__in=[AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE], sms_sent=False,
    ).count()


def send_session_absence_sms(session, settings_obj=None):
    """
    برای همه‌ی دانش‌آموزان غایب/تاخیردارِ یک جلسه که هنوز پیامکشان ارسال
    نشده، پیامک می‌فرستد و sms_sent را ست می‌کند. idempotent است: رکوردهایی
    که قبلاً ارسال شده باشند دوباره ارسال نمی‌شوند.
    """
    from core.models import SchoolSettings
    from core.sms import send_sms, render_sms_template, resolve_parent_phone, SMSError
    from core.jalali import jalali_str

    settings_obj = settings_obj or SchoolSettings.load()
    result = {"sent": 0, "failed": 0, "no_phone": 0}
    if not settings_obj.sms_enabled:
        return result

    records = AttendanceRecord.objects.filter(
        session=session, status__in=[AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE], sms_sent=False,
    ).select_related("student")

    for record in records:
        phone = resolve_parent_phone(record.student)
        if not phone:
            result["no_phone"] += 1
            continue
        template = (
            settings_obj.sms_tpl_attendance_absent
            if record.status == AttendanceRecord.Status.ABSENT
            else settings_obj.sms_tpl_attendance_late
        )
        message = render_sms_template(
            template, school=settings_obj.name, student=record.student.full_name,
            **{"class": session.school_class.name}, date=jalali_str(session.date),
        )
        try:
            send_sms(api_key=settings_obj.sms_api_key, sender=settings_obj.sms_sender, receptor=phone, message=message)
        except SMSError:
            result["failed"] += 1
            continue
        record.sms_sent = True
        record.save(update_fields=["sms_sent"])
        result["sent"] += 1

    return result
