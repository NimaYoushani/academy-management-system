from django.db import models


class Course(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "فعال"
        INACTIVE = "inactive", "غیرفعال"

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100, blank=True)
    level = models.CharField(max_length=100, blank=True)
    sessions_count = models.PositiveIntegerField(default=20)
    duration_weeks = models.PositiveIntegerField(default=10)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    # وزن نمرات مخصوص این دوره — اگر خالی باشد از تنظیمات کلی آموزشگاه استفاده می‌شود
    exam_weight = models.PositiveIntegerField(null=True, blank=True)
    teacher_weight = models.PositiveIntegerField(null=True, blank=True)
    mentor_weight = models.PositiveIntegerField(null=True, blank=True)
    attendance_weight = models.PositiveIntegerField(null=True, blank=True)

    teacher_eval_form = models.ForeignKey(
        "evaluations.EvaluationForm", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
        limit_choices_to={"form_for": "teacher_report"},
    )
    mentor_eval_form = models.ForeignKey(
        "evaluations.EvaluationForm", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
        limit_choices_to={"form_for": "mentor_report"},
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "دوره"
        verbose_name_plural = "دوره‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def weights(self, school_settings):
        return {
            "exam": self.exam_weight if self.exam_weight is not None else school_settings.exam_weight,
            "teacher": self.teacher_weight if self.teacher_weight is not None else school_settings.teacher_weight,
            "mentor": self.mentor_weight if self.mentor_weight is not None else school_settings.mentor_weight,
            "attendance": self.attendance_weight if self.attendance_weight is not None else school_settings.attendance_weight,
        }
