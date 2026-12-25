from django.urls import path
from . import views_notifications as views

app_name = "notifications"

urlpatterns = [
    path("", views.notification_list, name="list"),
    path("compose/", views.notification_compose, name="compose"),
    path("<int:pk>/open/", views.notification_open, name="open"),
    path("<int:pk>/delete/", views.notification_delete, name="delete"),
    path("mark-all-read/", views.notification_mark_all_read, name="mark_all_read"),
    path("push/vapid-key/", views.push_vapid_key, name="push_vapid_key"),
    path("push/subscribe/", views.push_subscribe, name="push_subscribe"),
    path("push/unsubscribe/", views.push_unsubscribe, name="push_unsubscribe"),
]
