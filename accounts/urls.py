from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("password/", views.password_change_view, name="password_change"),

    path("users/", views.user_list, name="user_list"),
    path("users/<int:pk>/unlock/", views.user_unlock, name="user_unlock"),
    path("permissions/", views.permission_matrix, name="permission_matrix"),

    path("teachers/", views.teacher_list, name="teacher_list"),
    path("teachers/new/", views.teacher_form_view, name="teacher_create"),
    path("teachers/<int:pk>/edit/", views.teacher_form_view, name="teacher_edit"),
    path("teachers/<int:pk>/toggle/", views.teacher_toggle_active, name="teacher_toggle"),

    path("mentors/", views.mentor_list, name="mentor_list"),
    path("mentors/new/", views.mentor_form_view, name="mentor_create"),
    path("mentors/<int:pk>/edit/", views.mentor_form_view, name="mentor_edit"),
    path("mentors/<int:pk>/toggle/", views.mentor_toggle_active, name="mentor_toggle"),
]
