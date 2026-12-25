from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("coming-soon/", views.coming_soon, name="coming_soon"),
]
