from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import DraftModel


class Student(DraftModel):
    class Gender(models.TextChoices):
        MALE = "male", "پسر"
        FEMALE = "female", "دختر"

    class Level(models.TextChoices):
        BEGINNER = "beginner", "مقدماتی"
        INTERMEDIATE = "intermediate", "متوسط"
        ADVANCED = "advanced", "پیشرفته"

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    parent_phone = models.CharField(max_length=20, blank=True)
    father_name = models.CharField(max_length=100, blank=True, verbose_name="نام پدر")
    father_phone = models.CharField(max_length=20, blank=True, verbose_name="شماره تماس پدر")
    mother_phone = models.CharField(max_length=20, blank=True, verbose_name="شماره تماس مادر")
    birth_date = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    address = models.CharField(max_length=500, blank=True)
    photo = models.ImageField(upload_to="students/", blank=True, null=True)

    current_level = models.CharField(max_length=15, choices=Level.choices, blank=True)
    programming_background = models.TextField(blank=True)
    learning_goal = models.TextField(blank=True)
    description = models.TextField(blank=True)

    is_active = models.BooleanField(default=True)  # غیرفعال کردن به‌جای حذف (Soft Delete)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "دانش‌آموز"
        verbose_name_plural = "دانش‌آموزان"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def current_class(self):
        enr = self.enrollments.filter(status="approved").order_by("-enrolled_at").first()
        return enr.school_class if enr else None


class StudentTimelineEvent(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="timeline")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    event_date = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "رویداد تایم‌لاین"
        verbose_name_plural = "تایم‌لاین دانش‌آموز"
        ordering = ["-event_date"]

    def __str__(self):
        return f"{self.title} - {self.student}"


class StudentIssue(models.Model):
    class IssueType(models.TextChoices):
        LEARNING = "learning", "مشکل یادگیری"
        ATTENDANCE = "attendance", "مشکل حضور"
        MOTIVATION = "motivation", "مشکل انگیزه"
        HOMEWORK = "homework", "مشکل انجام تمرین"
        BEHAVIOR = "behavior", "مشکل رفتاری"
        COMMUNICATION = "communication", "مشکل ارتباطی"

    class Severity(models.TextChoices):
        LOW = "low", "کم"
        MEDIUM = "medium", "متوسط"
        HIGH = "high", "زیاد"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="issues")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    issue_type = models.CharField(max_length=15, choices=IssueType.choices)
    description = models.TextField()
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MEDIUM)
    suggestion = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "مشکل دانش‌آموز"
        verbose_name_plural = "مشکلات دانش‌آموزان"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_issue_type_display()} - {self.student}"
