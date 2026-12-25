from django.urls import path
from . import views

app_name = "classes"

urlpatterns = [
    path("", views.class_list, name="list"),
    path("new/", views.class_wizard, name="create"),
    path("<int:pk>/", views.class_detail, name="detail"),
    path("<int:pk>/edit/", views.class_wizard, name="edit"),
    path("<int:pk>/status/<str:new_status>/", views.class_set_status, name="set_status"),
    path("<int:pk>/delete/", views.class_delete, name="delete"),
    path("<int:pk>/sync-sessions/", views.sync_sessions, name="sync_sessions"),
    path("<int:pk>/mentor-weeks/", views.mentor_weeks, name="mentor_weeks"),
    path("<int:pk>/mentor-weeks/<int:week_index>/toggle-unlock/", views.mentor_week_toggle_unlock, name="mentor_week_toggle_unlock"),
    path("<int:pk>/mentor-weeks/unlock-all/", views.mentor_weeks_bulk_unlock, name="mentor_weeks_bulk_unlock"),
    path("<int:pk>/mentor-weeks/lock-all/", views.mentor_weeks_bulk_lock, name="mentor_weeks_bulk_lock"),
    path("suggest-times/", views.suggest_times_api, name="suggest_times_api"),
]
