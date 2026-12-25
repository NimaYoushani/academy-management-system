from django.urls import path
from . import views

app_name = "equipment"

urlpatterns = [
    path("", views.equipment_list, name="list"),
    path("new/", views.equipment_create, name="create"),
    path("<int:pk>/", views.equipment_detail, name="detail"),
    path("<int:pk>/edit/", views.equipment_edit, name="edit"),
    path("<int:pk>/check-out/", views.equipment_check_out, name="check_out"),
    path("<int:pk>/return/", views.equipment_return, name="return"),
    path("<int:pk>/broken/", views.equipment_mark_broken, name="mark_broken"),
    path("<int:pk>/repaired/", views.equipment_mark_repaired, name="mark_repaired"),

    path("requests/", views.request_list, name="request_list"),
    path("requests/<int:pk>/<str:decision>/", views.request_review, name="request_review"),
]
