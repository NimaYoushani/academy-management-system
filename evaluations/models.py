import uuid

from django.conf import settings
from django.db import models


class EvaluationForm(models.Model):
    class FormFor(models.TextChoices):
        MENTOR_REPORT = "mentor_report", "گزارش منتور"
        TEACHER_REPORT = "teacher_report", "گزارش استاد"
        SURVEY = "survey", "نظرسنجی"

    title = models.CharField(max_length=255)
    form_for = models.CharField(max_length=20, choices=FormFor.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "فرم ارزیابی"
        verbose_name_plural = "فرم‌های ارزیابی"

    def __str__(self):
        return self.title


class EvaluationQuestion(models.Model):
    class QType(models.TextChoices):
        SCORE = "score", "امتیازی 0 تا 10"
        TEXT = "text", "متن"
        CHOICE = "choice", "انتخابی"

    form = models.ForeignKey(EvaluationForm, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=500)
    question_type = models.CharField(max_length=10, choices=QType.choices, default=QType.SCORE)
    choices = models.CharField(max_length=500, blank=True, help_text="گزینه‌ها را با , از هم جدا کنید")
    skill_label = models.CharField(
        max_length=40, blank=True,
        help_text="برچسب کوتاه این مهارت برای نمایش در نمودار روند پیشرفت (مثلاً «حل مسئله»)؛ خالی بماند تا از متن سوال ساخته شود.",
    )
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "سوال ارزیابی"
        verbose_name_plural = "سوالات ارزیابی"

    def __str__(self):
        return self.text[:60]

    def display_label(self):
        """برچسب برای نمایش در نمودارها و کارت‌های مهارت: skill_label دستی، وگرنه متن کامل سوال."""
        if self.skill_label:
            return self.skill_label
        return self.text.strip()


class Exam(models.Model):
    class ExamType(models.TextChoices):
        MIDTERM = "midterm", "میان‌ترم"
        FINAL = "final", "پایان‌ترم"
        PROJECT = "project", "پروژه"
        PRACTICAL = "practical", "عملی"

    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="exams")
    title = models.CharField(max_length=255)
    exam_type = models.CharField(max_length=15, choices=ExamType.choices)
    exam_date = models.DateField(null=True, blank=True)
    max_score = models.DecimalField(max_digits=5, decimal_places=2, default=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "امتحان"
        verbose_name_plural = "امتحانات"
        ordering = ["-exam_date"]

    def __str__(self):
        return f"{self.title} - {self.school_class}"


class Grade(models.Model):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="grades")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="grades")
    score = models.DecimalField(max_digits=5, decimal_places=2)
    description = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("exam", "student")
        verbose_name = "نمره"
        verbose_name_plural = "نمرات"

    def __str__(self):
        return f"{self.student} - {self.exam}: {self.score}"


class TeacherReport(models.Model):
    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="teacher_reports")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="teacher_reports")
    teacher = models.ForeignKey("accounts.TeacherProfile", on_delete=models.CASCADE, related_name="reports")
    week_start = models.DateField()
    notes = models.TextField(blank=True)
    suggestions = models.TextField(blank=True)
    average_score = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "گزارش استاد"
        verbose_name_plural = "گزارش‌های استاد"
        ordering = ["-week_start"]

    def __str__(self):
        return f"{self.student} - {self.week_start}"


class TeacherReportAnswer(models.Model):
    report = models.ForeignKey(TeacherReport, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(EvaluationQuestion, on_delete=models.CASCADE, related_name="+")
    score = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)

    class Meta:
        unique_together = ("report", "question")
        verbose_name = "پاسخ گزارش استاد"
        verbose_name_plural = "پاسخ‌های گزارش استاد"

    def __str__(self):
        return f"{self.report} - {self.question}"


class MentorReport(models.Model):
    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="mentor_reports")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="mentor_reports")
    mentor = models.ForeignKey("accounts.MentorProfile", on_delete=models.CASCADE, related_name="reports")
    week_start = models.DateField()
    notes = models.TextField(blank=True)
    average_score = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "گزارش منتور"
        verbose_name_plural = "گزارش‌های منتور"
        ordering = ["-week_start"]

    def __str__(self):
        return f"{self.student} - {self.week_start}"


class MentorReportAnswer(models.Model):
    report = models.ForeignKey(MentorReport, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(EvaluationQuestion, on_delete=models.CASCADE, related_name="+")
    score = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)

    class Meta:
        unique_together = ("report", "question")
        verbose_name = "پاسخ گزارش منتور"
        verbose_name_plural = "پاسخ‌های گزارش منتور"

    def __str__(self):
        return f"{self.report} - {self.question}"


class MentorReportWeek(models.Model):
    """وضعیت هر «باکس هفته»ی گزارش منتور برای یک کلاس.

    بازه‌ی تاریخی هر هفته ذخیره نمی‌شود و همیشه از start_date کلاس + شماره هفته
    محاسبه می‌شود (در evaluations.services) — این مدل فقط وضعیتِ تکمیل‌شدن و
    بازکردن دسترسی توسط مدیر را نگه می‌دارد. اگر منتور هنوز کاری با یک هفته
    نکرده و مدیر هم دسترسی خاصی نداده باشد، اصلاً رکوردی برای آن هفته ساخته
    نمی‌شود (وضعیت پیش‌فرض از نبود رکورد استنتاج می‌شود).
    """
    school_class = models.ForeignKey(
        "classes.SchoolClass", on_delete=models.CASCADE, related_name="mentor_report_weeks",
    )
    week_index = models.PositiveSmallIntegerField(help_text="شماره هفته، از ۱ تا تعداد هفته‌های دوره")

    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )

    admin_unlocked = models.BooleanField(
        default=False, help_text="مدیر دسترسی ثبت/ویرایش این هفته را برای منتور دوباره باز کرده است",
    )
    unlocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    unlocked_at = models.DateTimeField(null=True, blank=True)
    unlock_note = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("school_class", "week_index")
        verbose_name = "هفته گزارش منتور"
        verbose_name_plural = "هفته‌های گزارش منتور"
        ordering = ["school_class", "week_index"]

    def __str__(self):
        return f"{self.school_class} — هفته {self.week_index}"


class ReportCard(models.Model):
    """کارنامه — تولید خودکار بر اساس وزن‌های تعریف‌شده در تنظیمات دوره/آموزشگاه.
    همه‌ی نمرات این مدل روی مبنای ۱۰۰ ذخیره می‌شوند (نه ۲۰)."""
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="report_cards")
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="report_cards")
    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="report_cards")
    exam_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    teacher_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    mentor_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    attendance_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    final_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    generated_at = models.DateTimeField(auto_now_add=True)

    # لینک عمومی (بدون نیاز به ورود) برای مشاهده‌ی کارنامه توسط خانواده —
    # نگاه کنید به evaluations.views_public.
    public_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    sms_sent = models.BooleanField(default=False)
    sms_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "کارنامه"
        verbose_name_plural = "کارنامه‌ها"
        unique_together = ("student", "school_class")

    def __str__(self):
        return f"کارنامه {self.student} - {self.course}"


class TeacherComment(models.Model):
    """نظر استاد برای درج در کارنامه دانش‌آموز — جدا از گزارش هفتگیِ امتیازی
    (TeacherReport)؛ این یک متن آزاد و کلی است که استاد در پایان دوره یا هر
    زمان که بخواهد برای کارنامه‌ی یک دانش‌آموز در یک کلاس مشخص می‌نویسد."""
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="teacher_comments")
    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="teacher_comments")
    teacher = models.ForeignKey("accounts.TeacherProfile", on_delete=models.CASCADE, related_name="student_comments")
    text = models.TextField(verbose_name="نظر استاد")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("student", "school_class")
        verbose_name = "نظر استاد برای کارنامه"
        verbose_name_plural = "نظرات استاد برای کارنامه"

    def __str__(self):
        return f"نظر استاد — {self.student} ({self.school_class})"
