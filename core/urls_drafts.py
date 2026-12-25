from django.urls import path
from . import views_drafts as views

app_name = "core"

urlpatterns = [
    path("", views.draft_inbox, name="draft_inbox"),
    path("student/<int:pk>/<str:decision>/", views.draft_review_student, name="review_student"),
    path("class/<int:pk>/<str:decision>/", views.draft_review_class, name="review_class"),
    path("approve-all/<str:kind>/", views.draft_approve_all, name="draft_approve_all"),
]
