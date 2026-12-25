from django.urls import path
from . import views

app_name = "evaluations"

urlpatterns = [
    path("", views.form_list, name="form_list"),
    path("new/", views.form_edit, name="form_create"),
    path("<int:pk>/", views.form_detail, name="form_detail"),
    path("<int:pk>/edit/", views.form_edit, name="form_edit"),
    path("<int:pk>/delete/", views.form_delete, name="form_delete"),
    path("<int:pk>/toggle/", views.form_toggle_active, name="form_toggle"),
    path("<int:form_pk>/questions/new/", views.question_create, name="question_create"),
    path("questions/<int:pk>/edit/", views.question_edit, name="question_edit"),
    path("questions/<int:pk>/delete/", views.question_delete, name="question_delete"),
    path("questions/<int:pk>/move/<str:direction>/", views.question_move, name="question_move"),
    path("alerts/", views.alerts_list, name="alerts_list"),

    path("classes/<int:class_pk>/exams/new/", views.exam_create, name="exam_create"),
    path("exams/<int:pk>/edit/", views.exam_edit, name="exam_edit"),
    path("exams/<int:pk>/delete/", views.exam_delete, name="exam_delete"),
    path("exams/<int:exam_pk>/grades/", views.grade_entry, name="grade_entry"),

    path("report-card/<int:student_pk>/<int:class_pk>/", views.report_card_detail, name="report_card_detail"),
    path("report-card/<int:student_pk>/<int:class_pk>/pdf/", views.report_card_pdf, name="report_card_pdf"),
    path("report-card/<int:student_pk>/<int:class_pk>/send-sms/", views.report_card_send_sms, name="report_card_send_sms"),
    path("report-charts/", views.report_charts, name="report_charts"),
    path("management-reports/", views.management_reports, name="management_reports"),
    path("management-reports/export/", views.management_reports_export, name="management_reports_export"),
    path("attendance-report/", views.attendance_report, name="attendance_report"),
    path("mentor-performance/", views.mentor_performance, name="mentor_performance"),
]
