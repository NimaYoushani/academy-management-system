from django.contrib import admin
from .models import SchoolClass, Enrollment, ClassSession, ClassFile


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ["name", "course", "teacher", "mentor", "class_status", "status", "created_at"]
    list_filter = ["class_status", "status"]
    search_fields = ["name"]


admin.site.register(Enrollment)
admin.site.register(ClassSession)
admin.site.register(ClassFile)
