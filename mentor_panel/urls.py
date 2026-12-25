from django.urls import path
from . import views

app_name = "mentor_panel"

urlpatterns = [
    path("", views.index, name="index"),
    path("classes/", views.class_list, name="class_list"),
    path("classes/<int:pk>/", views.class_detail, name="class_detail"),
    path("students/<int:pk>/", views.student_detail, name="student_detail"),
    path("classes/<int:class_pk>/reports/", views.weekly_report_weeks, name="weekly_report_weeks"),
    path("classes/<int:class_pk>/reports/<int:week_index>/", views.weekly_report_week, name="weekly_report_week"),
    path("classes/<int:class_pk>/attendance/", views.attendance_form, name="attendance_form"),
    path("classes/<int:class_pk>/attendance/send-sms/", views.send_attendance_sms, name="send_attendance_sms"),
    path("students/<int:student_pk>/issue/", views.issue_create, name="issue_create"),
    path("equipment/", views.equipment_list, name="equipment_list"),
    path("availability/", views.availability_list, name="availability_list"),
    path("availability/<int:pk>/delete/", views.availability_delete, name="availability_delete"),
]
