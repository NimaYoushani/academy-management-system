from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone


class DraftStatus(models.TextChoices):
    DRAFT = "draft", "پیش‌نویس"
    APPROVED = "approved", "تاییدشده"
    REJECTED = "rejected", "رد شده"


class DraftModel(models.Model):
    """Shared پیش‌نویس/تایید workflow used by Student, SchoolClass, Enrollment."""
    status = models.CharField(max_length=10, choices=DraftStatus.choices, default=DraftStatus.DRAFT)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.TextField(blank=True)

    class Meta:
        abstract = True

    def approve(self, user):
        self.status = DraftStatus.APPROVED
        self.reviewed_by = user
        self.reviewed_at = timezone.now()
        self.save(update_fields=["status", "reviewed_by", "reviewed_at"])

    def reject(self, user, reason=""):
        self.status = DraftStatus.REJECTED
        self.reviewed_by = user
        self.reviewed_at = timezone.now()
        self.reject_reason = reason
        self.save(update_fields=["status", "reviewed_by", "reviewed_at", "reject_reason"])


class SchoolSettings(models.Model):
    """تنظیمات آموزشگاه — singleton row (pk=1)."""
    name = models.CharField(max_length=255, default="آموزشگاه برنامه‌نویسی")
    logo = models.ImageField(upload_to="settings/", blank=True, null=True)
    manager_name = models.CharField(
        max_length=255, blank=True, verbose_name="نام مدیر آموزشگاه",
        help_text="در کارنامه‌ی دانش‌آموزان نمایش داده می‌شود.",
    )
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=500, blank=True)
    email = models.EmailField(blank=True)
    description = models.TextField(blank=True)
    internal_rules = models.TextField(blank=True)

    # وزن ارزیابی پیش‌فرض (fallback for courses without overrides) — پیش‌فرض
    # وزن حضور و غیاب صفر است چون طبق درخواست آموزشگاه، حضور و غیاب در کارنامه
    # به‌صورت نمره لحاظ نمی‌شود (فقط ساعت حضور/تعداد غیبت نمایش داده می‌شود)؛
    # مدیر می‌تواند در صورت نیاز از تنظیمات دوباره وزن بدهد.
    passing_grade = models.DecimalField(max_digits=4, decimal_places=2, default=60)
    exam_weight = models.PositiveIntegerField(default=50)
    teacher_weight = models.PositiveIntegerField(default=30)
    mentor_weight = models.PositiveIntegerField(default=20)
    attendance_weight = models.PositiveIntegerField(default=0)

    # قوانین هشدار افت/رشد
    mild_decline_weeks = models.PositiveIntegerField(default=3)
    severe_decline_weeks = models.PositiveIntegerField(default=8)
    mild_growth_weeks = models.PositiveIntegerField(default=3)
    strong_growth_weeks = models.PositiveIntegerField(default=8)
    decline_growth_threshold = models.DecimalField(max_digits=4, decimal_places=2, default=5)

    ATTENDANCE_OWNER_CHOICES = [("teacher", "استاد"), ("mentor", "منتور")]
    attendance_managed_by = models.CharField(max_length=10, choices=ATTENDANCE_OWNER_CHOICES, default="mentor")
    attendance_window_minutes = models.PositiveIntegerField(
        default=20,
        verbose_name="بازه‌ی مجاز ثبت حضور و غیاب (دقیقه)",
        help_text="چند دقیقه قبل از شروع و بعد از پایان هر جلسه، ثبت/ویرایش حضور و غیاب برای منتور/استاد باز باشد",
    )
    default_session_minutes = models.PositiveIntegerField(
        default=90,
        verbose_name="مدت پیش‌فرض هر جلسه (دقیقه)",
        help_text="برای محاسبه‌ی دقایق حضور واقعی هر دانش‌آموز استفاده می‌شود؛ فقط برای جلساتی که ساعت شروع/پایان مشخصی ندارند، به‌جای آن به کار می‌رود.",
    )

    # حداقل/حداکثر ظرفیت کلاس، مدت جلسه پیش‌فرض
    min_class_capacity = models.PositiveIntegerField(default=4)
    max_class_capacity = models.PositiveIntegerField(default=20)
    default_sessions_count = models.PositiveIntegerField(default=20)

    # امنیت
    max_login_attempts = models.PositiveIntegerField(default=5, verbose_name="حداکثر تلاش ورود ناموفق")

    # ---------------------------------------------------------------
    # پیامک (کاوه‌نگار) — کارنامه، غیبت/تاخیر و اطلاعیه‌ها از همین تنظیمات
    # استفاده می‌کنند (نگاه کنید به core/sms.py).
    # ---------------------------------------------------------------
    sms_enabled = models.BooleanField(default=False, verbose_name="ارسال پیامک فعال است")
    sms_api_key = models.CharField(max_length=100, blank=True, verbose_name="کلید API کاوه‌نگار")
    sms_sender = models.CharField(max_length=20, blank=True, verbose_name="شماره خط ارسال‌کننده")

    sms_tpl_report_card = models.TextField(
        blank=True,
        default="{school}\n\nکارنامه {student} در دوره {course} ثبت شد.\nنمره نهایی: {final_score} از ۱۰۰\nمشاهده کارنامه: {link}",
        verbose_name="متن پیامک کارنامه",
        help_text="متغیرهای قابل استفاده: {school} {student} {course} {class} {final_score} {link}",
    )
    sms_tpl_attendance_absent = models.TextField(
        blank=True,
        default="{school}\n\nغیبت {student} در کلاس {class} در تاریخ {date} ثبت شد.",
        verbose_name="متن پیامک غیبت",
        help_text="متغیرهای قابل استفاده: {school} {student} {class} {date}",
    )
    sms_tpl_attendance_late = models.TextField(
        blank=True,
        default="{school}\n\nتاخیر {student} در کلاس {class} در تاریخ {date} ثبت شد.",
        verbose_name="متن پیامک تاخیر",
        help_text="متغیرهای قابل استفاده: {school} {student} {class} {date}",
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "تنظیمات آموزشگاه"
        verbose_name_plural = "تنظیمات آموزشگاه"

    def __str__(self):
        return self.name

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class AuditLog(models.Model):
    """ثبت فعالیت کاربران — read-only history, never edited or deleted from the UI."""
    STATUS_CHOICES = [("success", "موفق"), ("failed", "ناموفق")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="audit_logs")
    role_at_time = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=50)
    section = models.CharField(max_length=100, blank=True)
    object_repr = models.CharField(max_length=255, blank=True)
    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    description = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="success")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "لاگ فعالیت"
        verbose_name_plural = "لاگ‌های فعالیت"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"{self.user} - {self.action} - {self.section}"

    def changed_fields(self):
        """لیست (نام فیلد، قبل، بعد) برای فیلدهایی که واقعاً تغییر کرده‌اند."""
        if not isinstance(self.before, dict) or not isinstance(self.after, dict):
            return []
        keys = sorted(set(self.before) | set(self.after))
        return [(k, self.before.get(k), self.after.get(k)) for k in keys if self.before.get(k) != self.after.get(k)]


class Holiday(models.Model):
    """تعطیلات رسمی آموزشگاه — برای تقویم آموزشی و هشدار همپوشانی با جلسات."""
    date = models.DateField()
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "تعطیلی"
        verbose_name_plural = "تعطیلات"
        ordering = ["date"]

    def __str__(self):
        return f"{self.title} ({self.date})"


class SystemErrorLog(models.Model):
    """ثبت خطاهای پیش‌بینی‌نشده‌ی سیستم (سطح ERROR/CRITICAL logging)."""
    LEVEL_CHOICES = [("error", "خطا"), ("critical", "بحرانی")]

    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default="error")
    message = models.TextField()
    path = models.CharField(max_length=500, blank=True)
    method = models.CharField(max_length=10, blank=True)
    traceback = models.TextField(blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "خطای سیستم"
        verbose_name_plural = "خطاهای سیستم"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.level} — {self.message[:60]}"


class Notification(models.Model):
    LEVEL_CHOICES = [
        ("info", "اطلاع"), ("warning", "هشدار"), ("danger", "بحرانی"), ("success", "موفقیت"),
    ]
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=255)
    message = models.TextField(blank=True)
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default="info")
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "اعلان"
        verbose_name_plural = "اعلان‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class ClassNote(models.Model):
    """یادداشت/پیام بین منتور، استاد و مدیر — به یک کلاس مشخص متصل است."""
    class Audience(models.TextChoices):
        TEACHER = "teacher", "استاد"
        MENTOR = "mentor", "منتور"
        ADMIN = "admin", "مدیر"

    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    audience = models.CharField(max_length=10, choices=Audience.choices)
    subject = models.CharField(max_length=255, blank=True)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "یادداشت کلاس"
        verbose_name_plural = "یادداشت‌های کلاس"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.author} → {self.get_audience_display()} ({self.school_class})"


def notify_admins(title, message="", level="info", link=""):
    """برای همه کاربران مدیر یک اعلان می‌سازد."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
        Notification.objects.create(recipient=admin, title=title, message=message, level=level, link=link)


class Announcement(models.Model):
    """اطلاعیه گروهی — برای یک یا چند کلاس (یا همه‌ی دانش‌آموزان) پیامک متنی دلخواه ارسال می‌کند."""
    title = models.CharField(max_length=255, verbose_name="عنوان")
    body = models.TextField(verbose_name="متن اطلاعیه")
    classes = models.ManyToManyField("classes.SchoolClass", blank=True, related_name="announcements", verbose_name="کلاس‌ها")
    send_to_all = models.BooleanField(default=False, verbose_name="ارسال به همه دانش‌آموزان")
    sent_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "اطلاعیه"
        verbose_name_plural = "اطلاعیه‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class PushSubscription(models.Model):
    """اشتراک اعلان فوری مرورگر (Web Push) برای یک کاربر روی یک دستگاه/مرورگر مشخص."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "اشتراک اعلان فوری"
        verbose_name_plural = "اشتراک‌های اعلان فوری"

    def __str__(self):
        return f"{self.user} — {self.endpoint[:40]}…"
