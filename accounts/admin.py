from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, TeacherProfile, MentorProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ["username", "first_name", "last_name", "role", "phone", "is_active", "is_locked"]
    list_filter = ["role", "is_active", "is_locked"]
    fieldsets = UserAdmin.fieldsets + (
        ("اطلاعات نقش", {"fields": ("role", "phone", "avatar", "is_locked", "failed_login_attempts")}),
    )


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "specialty", "is_active", "created_at"]


@admin.register(MentorProfile)
class MentorProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "specialty", "is_active", "created_at"]
