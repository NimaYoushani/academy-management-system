from django.urls import path
from . import views_scheduling as views

app_name = "scheduling"

urlpatterns = [
    path("dashboard/", views.scheduling_dashboard, name="dashboard"),
    path("calendar/", views.calendar_view, name="calendar"),
    path("holidays/", views.holiday_list, name="holiday_list"),
    path("holidays/<int:pk>/delete/", views.holiday_delete, name="holiday_delete"),
    path("sessions/<int:pk>/cancel/", views.session_cancel, name="session_cancel"),
    path("sessions/<int:pk>/edit/", views.session_edit, name="session_edit"),
    path("sessions/<int:pk>/reschedule/", views.session_reschedule, name="session_reschedule"),
    path("sessions/<int:pk>/attendance-unlock/", views.session_attendance_toggle_unlock, name="session_attendance_toggle_unlock"),
    path("classes/<int:class_pk>/attendance-unlock-all/", views.sessions_attendance_bulk_unlock, name="sessions_attendance_bulk_unlock"),
    path("classes/<int:class_pk>/attendance-lock-all/", views.sessions_attendance_bulk_lock, name="sessions_attendance_bulk_lock"),
    path("classes/<int:class_pk>/makeup/", views.session_makeup_create, name="session_makeup_create"),
]
