from django.urls import path
from . import views

app_name = "courses"

urlpatterns = [
    path("", views.course_list, name="list"),
    path("new/", views.course_form_view, name="create"),
    path("<int:pk>/edit/", views.course_form_view, name="edit"),
    path("<int:pk>/toggle/", views.course_toggle_status, name="toggle"),
    path("<int:pk>/delete/", views.course_delete, name="delete"),
]
