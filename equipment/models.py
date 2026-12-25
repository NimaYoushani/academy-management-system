from django.conf import settings
from django.db import models


class EquipmentCategory(models.Model):
    name = models.CharField(max_length=255)

    class Meta:
        verbose_name = "دسته‌بندی تجهیزات"
        verbose_name_plural = "دسته‌بندی‌های تجهیزات"

    def __str__(self):
        return self.name


class Equipment(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "available", "موجود"
        OUT = "out", "خارج شده"
        BROKEN = "broken", "خراب"

    name = models.CharField(max_length=255)
    category = models.ForeignKey(EquipmentCategory, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="items")
    total_count = models.PositiveIntegerField(default=1)
    available_count = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.AVAILABLE)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "تجهیز"
        verbose_name_plural = "تجهیزات"

    def __str__(self):
        return self.name


class EquipmentRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار"
        APPROVED = "approved", "تاییدشده"
        REJECTED = "rejected", "رد شده"

    school_class = models.ForeignKey("classes.SchoolClass", on_delete=models.CASCADE, related_name="equipment_requests")
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name="requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    quantity = models.PositiveIntegerField(default=1)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "درخواست تجهیزات"
        verbose_name_plural = "درخواست‌های تجهیزات"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.equipment} × {self.quantity} - {self.school_class}"


class EquipmentLog(models.Model):
    class Action(models.TextChoices):
        CHECK_OUT = "check_out", "خروج"
        RETURN = "return", "بازگشت"
        BROKEN = "broken", "اعلام خرابی"
        REPAIRED = "repaired", "تعمیر شد"

    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name="logs")
    school_class = models.ForeignKey("classes.SchoolClass", null=True, blank=True,
                                      on_delete=models.SET_NULL, related_name="equipment_logs")
    action = models.CharField(max_length=10, choices=Action.choices)
    quantity = models.PositiveIntegerField(default=1)
    condition_note = models.TextField(blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "تاریخچه تجهیزات"
        verbose_name_plural = "تاریخچه تجهیزات"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_action_display()} - {self.equipment}"
