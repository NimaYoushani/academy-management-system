from django.urls import path
from . import views_search as views

app_name = "search"

urlpatterns = [
    path("", views.global_search, name="results"),
]
