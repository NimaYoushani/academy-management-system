from django.contrib import admin
from .models import EquipmentCategory, Equipment, EquipmentRequest, EquipmentLog


admin.site.register(EquipmentCategory)


@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "total_count", "available_count", "status"]
    list_filter = ["status", "category"]


@admin.register(EquipmentRequest)
class EquipmentRequestAdmin(admin.ModelAdmin):
    list_display = ["equipment", "school_class", "quantity", "status", "created_at"]
    list_filter = ["status"]


admin.site.register(EquipmentLog)
