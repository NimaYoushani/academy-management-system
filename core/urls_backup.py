from django.urls import path
from . import views_backup as views

app_name = "backup"

urlpatterns = [
    path("", views.backup_restore, name="restore"),
    path("download/", views.backup_download, name="download"),
]
