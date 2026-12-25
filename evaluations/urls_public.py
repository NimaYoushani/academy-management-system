from django.urls import path
from . import views_public as views

app_name = "evaluations_public"

urlpatterns = [
    path("<uuid:token>/", views.report_card_public, name="report_card"),
    path("<uuid:token>/pdf/", views.report_card_public_pdf, name="report_card_pdf"),
]
