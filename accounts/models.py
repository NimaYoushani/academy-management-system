from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "مدیر"
        TEACHER = "teacher", "استاد"
        MENTOR = "mentor", "منتور"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.ADMIN)
    phone = models.CharField(max_length=20, blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)
    failed_login_attempts = models.PositiveIntegerField(default=0)
    is_locked = models.BooleanField(default=False)

    def is_admin(self):
        return self.role == self.Role.ADMIN

    def is_teacher(self):
        return self.role == self.Role.TEACHER

    def is_mentor(self):
        return self.role == self.Role.MENTOR

    def display_name(self):
        full = self.get_full_name()
        return full if full else self.username

    def __str__(self):
        return self.display_name()


class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="teacher_profile")
    specialty = models.CharField(max_length=255, blank=True)
    experience = models.TextField(blank=True)
    resume = models.FileField(upload_to="resumes/teachers/", blank=True, null=True)
    photo = models.ImageField(upload_to="teachers/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "استاد"
        verbose_name_plural = "اساتید"

    def __str__(self):
        return self.user.display_name()


class MentorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="mentor_profile")
    specialty = models.CharField(max_length=255, blank=True)
    experience = models.TextField(blank=True)
    photo = models.ImageField(upload_to="mentors/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "منتور"
        verbose_name_plural = "منتورها"

    def __str__(self):
        return self.user.display_name()
