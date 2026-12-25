from django.urls import path
from . import views

app_name = "students"

urlpatterns = [
    path("", views.student_list, name="list"),
    path("new/", views.student_create, name="create"),
    path("<int:pk>/", views.student_detail, name="detail"),
    path("<int:pk>/edit/", views.student_edit, name="edit"),
    path("<int:pk>/toggle/", views.student_toggle_active, name="toggle"),
    path("<int:pk>/delete/", views.student_delete, name="delete"),
    path("export/csv/", views.student_export_csv, name="export_csv"),
    path("export/excel/", views.student_export_excel, name="export_excel"),
    path("import/", views.student_import, name="import"),
    path("import/template/", views.student_import_template, name="import_template"),
]
