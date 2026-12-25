from django.contrib import admin
from .models import (
    EvaluationForm, EvaluationQuestion, Exam, Grade, TeacherReport, TeacherReportAnswer,
    MentorReport, MentorReportAnswer, MentorReportWeek, ReportCard,
)


class QuestionInline(admin.TabularInline):
    model = EvaluationQuestion
    extra = 1


@admin.register(EvaluationForm)
class EvaluationFormAdmin(admin.ModelAdmin):
    list_display = ["title", "form_for", "is_active", "created_at"]
    inlines = [QuestionInline]


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ["title", "school_class", "exam_type", "exam_date", "max_score"]
    list_filter = ["exam_type"]


admin.site.register(Grade)
admin.site.register(TeacherReport)
admin.site.register(TeacherReportAnswer)
admin.site.register(MentorReport)
admin.site.register(MentorReportAnswer)
admin.site.register(ReportCard)


@admin.register(MentorReportWeek)
class MentorReportWeekAdmin(admin.ModelAdmin):
    list_display = ["school_class", "week_index", "is_completed", "admin_unlocked", "unlocked_at"]
    list_filter = ["is_completed", "admin_unlocked"]
    autocomplete_fields = ["school_class"]
