from django.contrib import admin
from .models import Student, StudentTimelineEvent, StudentIssue


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["full_name", "phone", "current_level", "status", "is_active", "created_at"]
    list_filter = ["status", "current_level", "is_active"]
    search_fields = ["first_name", "last_name", "phone"]


admin.site.register(StudentTimelineEvent)
admin.site.register(StudentIssue)
