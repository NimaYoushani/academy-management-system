from django.contrib import admin
from .models import SchoolSettings, AuditLog, Notification, ClassNote


@admin.register(SchoolSettings)
class SchoolSettingsAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "email", "updated_at"]

    def has_add_permission(self, request):
        return not SchoolSettings.objects.exists()


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["created_at", "user", "action", "section", "object_repr", "status", "ip_address"]
    list_filter = ["action", "section", "status"]
    search_fields = ["user__username", "object_repr", "description"]
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "recipient", "level", "is_read", "created_at"]
    list_filter = ["level", "is_read"]


@admin.register(ClassNote)
class ClassNoteAdmin(admin.ModelAdmin):
    list_display = ["school_class", "author", "audience", "subject", "created_at"]
    list_filter = ["audience"]
