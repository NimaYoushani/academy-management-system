from django.conf import settings
from django.db import models


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "حاضر"
        ABSENT = "absent", "غایب"
        EXCUSED = "excused", "غیبت موجه"
        LATE = "late", "تاخیر"
        EARLY_LEAVE = "early_leave", "خروج زودهنگام"

    session = models.ForeignKey("classes.ClassSession", on_delete=models.CASCADE, related_name="attendance_records")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="attendance_records")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PRESENT)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    late_minutes = models.PositiveIntegerField(default=0)
    early_leave_minutes = models.PositiveIntegerField(default=0)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    sms_sent = models.BooleanField(default=False, help_text="پیامک غیبت/تاخیر برای این رکورد ارسال شده است.")

    class Meta:
        unique_together = ("session", "student")
        verbose_name = "حضور و غیاب"
        verbose_name_plural = "حضور و غیاب"

    def __str__(self):
        return f"{self.student} - {self.session} - {self.get_status_display()}"
