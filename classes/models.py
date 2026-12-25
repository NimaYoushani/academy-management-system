from django.conf import settings
from django.db import models

from core.models import DraftModel

WEEKDAY_CHOICES = [
    ("sat", "شنبه"), ("sun", "یکشنبه"), ("mon", "دوشنبه"),
    ("tue", "سه‌شنبه"), ("wed", "چهارشنبه"), ("thu", "پنجشنبه"), ("fri", "جمعه"),
]


class SchoolClass(DraftModel):
    # NOTE: `status` (draft/approved/rejected) is inherited from DraftModel — the
    # class's own فعال/پایان‌یافته/لغو‌شده lifecycle is a *different* field
    # (class_status) so the two workflows never collide.
    class ClassStatus(models.TextChoices):
        ACTIVE = "active", "فعال"
        FINISHED = "finished", "پایان یافته"
        CANCELED = "canceled", "لغو شده"

    name = models.CharField(max_length=255)
    course = models.ForeignKey("courses.Course", on_delete=models.PROTECT, related_name="classes")
    teacher = models.ForeignKey("accounts.TeacherProfile", null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="classes")
    mentor = models.ForeignKey("accounts.MentorProfile", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="classes")
    capacity = models.PositiveIntegerField(default=15)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    weekdays = models.CharField(max_length=100, blank=True, help_text="کدهای روز با , جدا شده")
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    extra_sessions = models.PositiveIntegerField(
        default=0,
        help_text="جلسات اضافه، فراتر از تعداد جلسات پیش‌فرضِ دوره — برای کلاس‌هایی که در همان تعداد جلسه تمام نمی‌شوند.",
    )
    class_status = models.CharField(max_length=10, choices=ClassStatus.choices, default=ClassStatus.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "کلاس"
        verbose_name_plural = "کلاس‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def weekday_labels(self):
        codes = [c for c in self.weekdays.split(",") if c]
        mapping = dict(WEEKDAY_CHOICES)
        return [mapping.get(c, c) for c in codes]

    def student_count(self):
        return self.enrollments.filter(status="approved").count()

    def is_full(self):
        return self.student_count() >= self.capacity

    def total_sessions_target(self):
        """تعداد کل جلساتی که این کلاس باید داشته باشد: جلسات پیش‌فرض دوره + جلسات
        اضافه‌ی این کلاس (اگر دوره‌ای انتخاب نشده باشد، فقط همان جلسات اضافه)."""
        base = self.course.sessions_count if self.course_id else 0
        return base + self.extra_sessions

    def scheduled_sessions_count(self):
        """تعداد جلساتی که واقعاً ساخته شده‌اند (جلسات لغوشده/تعطیل حساب نمی‌شوند) —
        همان معیاری که ساخت خودکار جلسات برای رسیدن به هدف استفاده می‌کند."""
        return self.sessions.exclude(is_canceled=True).count()

    def remaining_capacity(self):
        return max(0, self.capacity - self.student_count())

    def weekday_slots(self):
        """
        دیکشنری {کد روز هفته: (ساعت شروع, ساعت پایان)} برای این کلاس.

        منبع اصلی جدول ClassScheduleSlot است (چون هر روز هفته می‌تواند ساعت
        متفاوتی داشته باشد — مثلاً یک کلاس دوشنبه‌ها ۱۵ تا ۱۶:۳۰ و چهارشنبه‌ها
        ۱۸ تا ۱۹:۳۰ برگزار شود). برای کلاس‌های قدیمی‌تر که هنوز ردیف اسلات ندارند
        (داده‌ی قبل از این قابلیت)، از بازه‌ی مشترک start_time/end_time به‌عنوان
        بازگشتی برای همه‌ی weekdays استفاده می‌شود.
        """
        slots = {s.weekday: (s.start_time, s.end_time) for s in self.schedule_slots.all()}
        if slots:
            return slots
        if self.start_time and self.end_time:
            codes = [c for c in (self.weekdays or "").split(",") if c]
            return {c: (self.start_time, self.end_time) for c in codes}
        return {}

    def schedule_summary(self):
        """نمایش خوانا مثل «دوشنبه ۱۵:۰۰–۱۶:۳۰ · چهارشنبه ۱۸:۰۰–۱۹:۳۰»."""
        mapping = dict(WEEKDAY_CHOICES)
        order = {code: i for i, (code, _) in enumerate(WEEKDAY_CHOICES)}
        slots = self.weekday_slots()
        parts = [
            f"{mapping.get(code, code)} {st.strftime('%H:%M')}–{et.strftime('%H:%M')}"
            for code, (st, et) in sorted(slots.items(), key=lambda kv: order.get(kv[0], 99))
        ]
        return " · ".join(parts)


class ClassScheduleSlot(models.Model):
    """
    ساعت برگزاری کلاس در یک روز مشخص از هفته. هر کلاس می‌تواند در روزهای مختلف
    ساعت‌های متفاوتی داشته باشد (مثلاً دوشنبه ۱۵–۱۶:۳۰ و چهارشنبه ۱۸–۱۹:۳۰ برای
    همان یک کلاس) — قبل از این مدل، کل کلاس فقط یک ساعت مشترک برای همه‌ی
    weekdays داشت و چنین برنامه‌هایی اصلاً قابل ثبت نبودند.
    """
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="schedule_slots")
    weekday = models.CharField(max_length=3, choices=WEEKDAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        unique_together = ("school_class", "weekday")
        verbose_name = "بازه‌ی زمانی هفتگی کلاس"
        verbose_name_plural = "بازه‌های زمانی هفتگی کلاس"

    def __str__(self):
        return f"{self.school_class} - {self.get_weekday_display()} {self.start_time}-{self.end_time}"


class Enrollment(DraftModel):
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="enrollments")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="enrollments")
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("student", "school_class")
        verbose_name = "ثبت‌نام"
        verbose_name_plural = "ثبت‌نام‌ها"

    def __str__(self):
        return f"{self.student} → {self.school_class}"


class ClassSession(models.Model):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="sessions")
    date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    topic = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    homework = models.TextField(blank=True)
    material_file = models.FileField(upload_to="sessions/materials/", blank=True, null=True)
    is_held = models.BooleanField(default=False)
    is_canceled = models.BooleanField(default=False)
    is_makeup = models.BooleanField(default=False, help_text="جلسه جبرانی")
    rescheduled_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="rescheduled_from",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    # دسترسی حضور و غیاب معمولاً فقط در بازه‌ی زمانی خود جلسه باز است (در
    # classes.services.session_attendance_status محاسبه می‌شود)؛ اگر جلسه‌ای
    # از این بازه گذشت و منتور/استاد گزارشی ثبت نکرد، مدیر می‌تواند از اینجا
    # دسترسی را دوباره برایش باز کند.
    attendance_unlocked = models.BooleanField(default=False)
    attendance_unlocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    attendance_unlocked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "جلسه کلاس"
        verbose_name_plural = "جلسات کلاس"
        ordering = ["-date"]

    def __str__(self):
        return f"{self.school_class} - {self.date}"

    def duration_minutes(self):
        """مدت این جلسه به دقیقه — از ساعت شروع/پایان خودِ جلسه، وگرنه مدت پیش‌فرض تنظیمات."""
        import datetime as _dt
        if self.start_time and self.end_time:
            delta = _dt.datetime.combine(self.date, self.end_time) - _dt.datetime.combine(self.date, self.start_time)
            return max(0, int(delta.total_seconds() // 60))
        from core.models import SchoolSettings
        return SchoolSettings.load().default_session_minutes


class ClassFile(models.Model):
    class FileType(models.TextChoices):
        NOTE = "note", "جزوه"
        EXERCISE = "exercise", "تمرین"
        PROJECT = "project", "پروژه"
        CODE = "code", "فایل کدنویسی"
        LINK = "link", "لینک آموزشی"

    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="files")
    file_type = models.CharField(max_length=10, choices=FileType.choices)
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="class_files/", blank=True, null=True)
    link = models.URLField(blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "فایل آموزشی"
        verbose_name_plural = "فایل‌های آموزشی"

    def __str__(self):
        return self.title


class TeacherAvailability(models.Model):
    """زمان‌های آزاد هفتگی هر استاد — برای پیشنهاد زمان تشکیل کلاس."""
    teacher = models.ForeignKey("accounts.TeacherProfile", on_delete=models.CASCADE, related_name="availabilities")
    weekday = models.CharField(max_length=3, choices=WEEKDAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        verbose_name = "زمان آزاد استاد"
        verbose_name_plural = "زمان‌های آزاد اساتید"
        ordering = ["weekday", "start_time"]

    def __str__(self):
        return f"{self.teacher} - {self.get_weekday_display()} {self.start_time}-{self.end_time}"


class MentorAvailability(models.Model):
    """زمان‌های آزاد هفتگی هر منتور — برای پیشنهاد زمان تشکیل کلاس."""
    mentor = models.ForeignKey("accounts.MentorProfile", on_delete=models.CASCADE, related_name="availabilities")
    weekday = models.CharField(max_length=3, choices=WEEKDAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        verbose_name = "زمان آزاد منتور"
        verbose_name_plural = "زمان‌های آزاد منتورها"
        ordering = ["weekday", "start_time"]

    def __str__(self):
        return f"{self.mentor} - {self.get_weekday_display()} {self.start_time}-{self.end_time}"
