from django.urls import path
from . import views_audit as views

app_name = "audit"

urlpatterns = [
    path("", views.audit_log_list, name="log_list"),
    path("export/", views.audit_log_export, name="log_export"),
    path("history/<str:app_label>/<str:model_name>/<int:object_id>/", views.entity_history, name="entity_history"),
    path("errors/", views.system_error_list, name="system_error_list"),
    path("errors/<int:pk>/resolve/", views.system_error_resolve, name="system_error_resolve"),
]
