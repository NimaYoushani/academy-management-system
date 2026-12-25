from django.urls import path
from . import views

app_name = "teacher_panel"

urlpatterns = [
    path("", views.index, name="index"),
    path("classes/", views.class_list, name="class_list"),
    path("classes/<int:pk>/", views.class_detail, name="class_detail"),
    path("students/<int:pk>/", views.student_detail, name="student_detail"),
    path("classes/<int:class_pk>/students/<int:student_pk>/report/", views.weekly_report_create, name="weekly_report_create"),
    path("classes/<int:class_pk>/students/<int:student_pk>/comment/", views.teacher_comment_edit, name="teacher_comment_edit"),
    path("classes/<int:class_pk>/attendance/", views.attendance_form, name="attendance_form"),
    path("classes/<int:class_pk>/attendance/send-sms/", views.send_attendance_sms, name="send_attendance_sms"),
    path("classes/<int:class_pk>/session/", views.session_form, name="session_form"),
    path("exams/<int:exam_pk>/grades/", views.grade_entry, name="grade_entry"),
    path("classes/<int:pk>/performance/", views.class_performance, name="class_performance"),
    path("classes/<int:pk>/files/", views.file_list, name="file_list"),
    path("classes/<int:pk>/files/<int:file_pk>/delete/", views.file_delete, name="file_delete"),
    path("availability/", views.availability_list, name="availability_list"),
    path("availability/<int:pk>/delete/", views.availability_delete, name="availability_delete"),
]
