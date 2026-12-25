"""تشخیص تداخل زمانی برنامه‌ی کلاس‌ها (برنامه‌ریزی هوشمند کلاس) و بازه‌ی مجاز حضور و غیاب هر جلسه."""
import datetime as dt

from django.utils import timezone

from core.models import DraftStatus

PY_WEEKDAY_TO_CODE = {0: "mon", 1: "tue", 2: "wed", 3: "thu", 4: "fri", 5: "sat", 6: "sun"}


def weekday_code_for_date(date):
    """کد روز هفته (بر اساس WEEKDAY_CHOICES) برای یک تاریخ میلادی."""
    return PY_WEEKDAY_TO_CODE[date.weekday()]


def find_schedule_conflicts(school_class, weekday_slots):
    """کلاس‌های دیگری که استاد یا منتورِ این کلاس، در یکی از روزهای مشترک و در بازه‌ی
    زمانی هم‌پوشانِ همان روز، کلاس دیگری دارند را برمی‌گرداند.

    weekday_slots: دیکشنری {کد روز: (ساعت شروع, ساعت پایان)} — چون هر روز می‌تواند
    ساعت متفاوتی داشته باشد، مقایسه باید روز‌به‌روز انجام شود، نه با یک بازه‌ی
    مشترک برای کل هفته (که تشخیص تداخل را برای کلاس‌هایی با ساعت متفاوت در هر
    روز اشتباه می‌کرد).

    خروجی: لیستی از دیکشنری {"role": "استاد"/"منتور", "other_class": SchoolClass}
    """
    from .models import SchoolClass

    if not weekday_slots:
        return []

    others = SchoolClass.objects.filter(status=DraftStatus.APPROVED).select_related(
        "teacher__user", "mentor__user"
    )
    if school_class and school_class.pk:
        others = others.exclude(pk=school_class.pk)

    teacher_id = school_class.teacher_id if school_class else None
    mentor_id = school_class.mentor_id if school_class else None

    conflicts = []
    for other in others:
        if not (teacher_id and other.teacher_id == teacher_id) and not (mentor_id and other.mentor_id == mentor_id):
            continue
        other_slots = other.weekday_slots()
        if not other_slots:
            continue
        for code, (start_time, end_time) in weekday_slots.items():
            other_slot = other_slots.get(code)
            if not other_slot:
                continue
            other_start, other_end = other_slot
            if start_time < other_end and end_time > other_start:
                if teacher_id and other.teacher_id == teacher_id:
                    conflicts.append({"role": "استاد", "other_class": other})
                if mentor_id and other.mentor_id == mentor_id:
                    conflicts.append({"role": "منتور", "other_class": other})
    return conflicts


def suggest_class_times(teacher, mentor, session_duration_minutes=90, max_suggestions=6):
    """بر اساس زمان‌های آزاد مشترک استاد و منتور، بهترین بازه‌های زمانیِ بدون تداخل را پیشنهاد می‌دهد.

    خروجی: لیستی از {"weekday": code, "weekday_label": ..., "start_time": time, "end_time": time}
    """
    import datetime as dt
    from .models import WEEKDAY_CHOICES

    if not teacher:
        return []

    teacher_slots = {(a.weekday, a.start_time, a.end_time) for a in teacher.availabilities.all()}
    if mentor:
        mentor_slots_by_day = {}
        for a in mentor.availabilities.all():
            mentor_slots_by_day.setdefault(a.weekday, []).append((a.start_time, a.end_time))
    else:
        mentor_slots_by_day = None

    weekday_map = dict(WEEKDAY_CHOICES)
    suggestions = []

    for weekday, t_start, t_end in sorted(teacher_slots, key=lambda s: (s[0], s[1])):
        # اگر منتور مشخص است، باید بازه‌ی مشترک با آزاد بودن او هم پیدا شود
        candidate_start, candidate_end = t_start, t_end
        if mentor_slots_by_day is not None:
            day_slots = mentor_slots_by_day.get(weekday, [])
            overlap_found = False
            for m_start, m_end in day_slots:
                start = max(t_start, m_start)
                end = min(t_end, m_end)
                if start < end:
                    candidate_start, candidate_end = start, end
                    overlap_found = True
                    break
            if not overlap_found:
                continue

        # طول بازه باید حداقل به اندازه‌ی مدت یک جلسه باشد
        start_dt = dt.datetime.combine(dt.date.today(), candidate_start)
        end_dt = dt.datetime.combine(dt.date.today(), candidate_end)
        if (end_dt - start_dt).total_seconds() / 60 < session_duration_minutes:
            continue
        session_end = (start_dt + dt.timedelta(minutes=session_duration_minutes)).time()

        # نباید با کلاس‌های فعلی استاد/منتور تداخل داشته باشد
        dummy = type("Dummy", (), {"pk": None, "teacher_id": teacher.pk, "mentor_id": mentor.pk if mentor else None})()
        conflicts = find_schedule_conflicts(dummy, [weekday], candidate_start, session_end)
        if conflicts:
            continue

        suggestions.append({
            "weekday": weekday, "weekday_label": weekday_map.get(weekday, weekday),
            "start_time": candidate_start, "end_time": session_end,
        })
        if len(suggestions) >= max_suggestions:
            break

    return suggestions


# ---------------------------------------------------------------------
# بازه‌ی مجاز حضور و غیاب هر جلسه — طبق تایم واقعی همان جلسه
# ---------------------------------------------------------------------

# ---------------------------------------------------------------------
# ساخت خودکار جلسات کلاس — به‌جای اینکه استاد/منتور هر جلسه را دستی بسازد،
# سیستم از همان لحظه‌ی تایید کلاس، کل تقویم جلسات را طبق روزهای هفتگی و ساعت
# کلاس، از تاریخ شروع تا رسیدن به تعداد جلسات دوره، از پیش می‌سازد — درست مثل
# باکس‌های «هفته‌»ی گزارش هفتگی که خودِ سیستم از قبل می‌سازد.
# ---------------------------------------------------------------------

def generate_class_sessions(school_class, target_count=None):
    """
    جلسات یک کلاس را به‌صورت خودکار می‌سازد (فقط جلساتی که هنوز برای آن تاریخ
    ثبت نشده‌اند؛ جلسات از قبل موجود — چه عادی، چه دستی‌ساخته، چه جبرانی/جابه‌جاشده
    — دست‌نخورده می‌مانند). می‌توان چندبار صدا زد (idempotent) — مثلاً بعد از تغییر
    ساعت/روزهای کلاس یا افزایش تعداد جلسات دوره، دوباره صدا زدنش فقط جلسات جدیدِ
    لازم را اضافه می‌کند.

    target_count پیش‌فرض: course.sessions_count (تعداد کل جلسات دوره).
    خروجی: تعداد جلسات تازه‌ساخته‌شده.
    """
    from .models import ClassSession
    from core.models import Holiday

    weekday_slots = school_class.weekday_slots()
    if not weekday_slots or not school_class.start_date:
        return 0

    target = target_count or (school_class.course.sessions_count if school_class.course_id else None)
    if not target:
        return 0

    existing_dates = set(school_class.sessions.values_list("date", flat=True))
    # جلسات لغوشده/تعطیل جزو شمارشِ «به هدف رسیدیم یا نه» حساب نمی‌شوند — چون
    # واقعاً کلاسی برگزار نشده و باید یک جلسه‌ی دیگر جای آن اضافه شود.
    counted_existing = school_class.sessions.exclude(is_canceled=True).count()
    holiday_dates = set(Holiday.objects.values_list("date", flat=True))

    new_sessions = []
    date = school_class.start_date
    # سقف ایمنی تا حلقه در تنظیمات خراب (مثلاً روز هفتگی نامعتبر) بی‌نهایت ادامه پیدا نکند.
    safety_limit = date + dt.timedelta(days=3 * 365)
    counted = counted_existing

    while counted < target and date <= safety_limit:
        slot = weekday_slots.get(weekday_code_for_date(date))
        if slot and date not in existing_dates:
            slot_start, slot_end = slot
            if date in holiday_dates:
                holiday_title = Holiday.objects.filter(date=date).values_list("title", flat=True).first()
                new_sessions.append(ClassSession(
                    school_class=school_class, date=date,
                    start_time=slot_start, end_time=slot_end,
                    is_canceled=True, topic=f"تعطیل رسمی: {holiday_title}",
                ))
                # جلسه‌ی تعطیل جزو شمارش هدف نیست؛ counted افزایش پیدا نمی‌کند.
            else:
                new_sessions.append(ClassSession(
                    school_class=school_class, date=date,
                    start_time=slot_start, end_time=slot_end,
                ))
                counted += 1
            existing_dates.add(date)
        date += dt.timedelta(days=1)

    if new_sessions:
        ClassSession.objects.bulk_create(new_sessions)
    return len(new_sessions)


def resync_stale_sessions(school_class):
    """
    وقتی برنامه‌ی هفتگی کلاس (روزها یا ساعتِ هر روز) تغییر می‌کند، جلساتی که با
    برنامه‌ی تازه هم‌خوانی ندارند و هنوز کاملاً دست‌نخورده‌اند حذف می‌شوند —
    generate_class_sessions که بعد از این تابع صدا زده می‌شود، جای خالی را طبق
    برنامه‌ی درست دوباره پر می‌کند.

    فقط جلساتی حذف می‌شوند که: برگزار نشده‌اند، لغو/تعطیل نیستند، جبرانی یا
    جابه‌جاشده نیستند، و هیچ رکورد حضور و غیابی برایشان ثبت نشده — یعنی هیچ
    داده‌ی واقعی‌ای برای از دست دادن وجود ندارد. جلسات برگزارشده یا هر جلسه‌ای
    که دستی دست‌کاری شده، برای اصلاح تک‌به‌تک از ویرایش خودِ همان جلسه دست‌نخورده
    باقی می‌مانند.

    خروجی: تعداد جلساتی که حذف شدند.
    """
    from .models import ClassSession

    weekday_slots = school_class.weekday_slots()
    candidates = school_class.sessions.filter(
        is_held=False, is_canceled=False, is_makeup=False,
        rescheduled_to__isnull=True, attendance_records__isnull=True,
    )
    stale_ids = [
        s.pk for s in candidates
        if weekday_slots.get(weekday_code_for_date(s.date)) != (s.start_time, s.end_time)
    ]
    if stale_ids:
        ClassSession.objects.filter(pk__in=stale_ids).delete()
    return len(stale_ids)


def resolve_class_session_for_date(school_class, date):
    """
    جلسه‌ی کلاس در یک تاریخ مشخص را برمی‌گرداند:
      - اگر جلسه‌ای (عادی/جبرانی/جابه‌جاشده) از قبل برای این تاریخ ثبت شده، همان برگردانده می‌شود.
      - اگر آن تاریخ تعطیل رسمی آموزشگاه باشد، یک جلسه‌ی لغوشده با ذکر نام تعطیلی ساخته می‌شود
        (تا هم در لیست جلسات کلاس مشخص باشد چرا جلسه‌ای نبوده، هم دسترسی حضور و غیاب باز نشود).
      - اگر جلسه‌ای نیست ولی این تاریخ یکی از روزهای عادی برنامه‌ی هفتگی کلاس است، یک جلسه‌ی
        جدید با ساعت شروع/پایان خود کلاس ساخته می‌شود.
      - در غیر این صورت None (این تاریخ اصلاً روز جلسه‌ی این کلاس نیست).
    """
    from .models import ClassSession
    from core.models import Holiday

    session = ClassSession.objects.filter(school_class=school_class, date=date).first()
    if session:
        return session

    slot = school_class.weekday_slots().get(weekday_code_for_date(date))
    if not slot:
        return None
    slot_start, slot_end = slot

    holiday = Holiday.objects.filter(date=date).first()
    if holiday:
        return ClassSession.objects.create(
            school_class=school_class, date=date,
            start_time=slot_start, end_time=slot_end,
            is_canceled=True, topic=f"تعطیل رسمی: {holiday.title}",
        )

    return ClassSession.objects.create(
        school_class=school_class, date=date,
        start_time=slot_start, end_time=slot_end,
    )


def session_attendance_window(session, settings_obj=None):
    """بازه‌ی مجاز ثبت حضور و غیاب یک جلسه: (شروع - بافر, پایان + بافر) — datetime محلی (naive)."""
    from core.models import SchoolSettings

    start_time = session.start_time or session.school_class.start_time
    end_time = session.end_time or session.school_class.end_time
    if not start_time or not end_time:
        return None, None

    settings_obj = settings_obj or SchoolSettings.load()
    buffer_minutes = settings_obj.attendance_window_minutes
    window_start = dt.datetime.combine(session.date, start_time) - dt.timedelta(minutes=buffer_minutes)
    window_end = dt.datetime.combine(session.date, end_time) + dt.timedelta(minutes=buffer_minutes)
    return window_start, window_end


def session_attendance_status(session, now=None, settings_obj=None):
    """
    وضعیت دسترسی ثبت حضور و غیاب یک جلسه را برمی‌گرداند:
      canceled   جلسه لغو شده
      holiday    آن تاریخ تعطیل رسمی آموزشگاه است
      moved      این جلسه به تاریخ دیگری منتقل شده
      no_time    کلاس هنوز ساعت مشخصی ندارد
      future     هنوز به بازه‌ی مجاز نرسیده‌ایم
      open       الان در بازه‌ی مجاز هستیم — قابل ثبت/ویرایش
      unlocked   بازه گذشته ولی مدیر دوباره دسترسی را باز کرده — قابل ثبت/ویرایش
      past       بازه‌ی مجاز این جلسه گذشته و دسترسی بازنشده — فقط نمایش
    """
    from core.models import Holiday

    # تعطیلی رسمی همیشه اولویت دارد — چه جلسه از قبل با is_canceled ساخته شده باشد
    # (توسط resolve_class_session_for_date) و چه بعداً تعطیل شدنش کشف شود.
    if Holiday.objects.filter(date=session.date).exists():
        return "holiday"
    if session.is_canceled:
        return "canceled"
    if session.rescheduled_to_id:
        return "moved"

    window_start, window_end = session_attendance_window(session, settings_obj=settings_obj)
    if window_start is None:
        return "no_time"

    now = now or timezone.localtime().replace(tzinfo=None)
    if now < window_start:
        return "future"
    if now > window_end:
        return "unlocked" if session.attendance_unlocked else "past"
    return "open"


def session_attendance_is_open(status):
    return status in ("open", "unlocked")
