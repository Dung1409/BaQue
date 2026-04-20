from django.urls import path

from . import views

urlpatterns = [
    path("users/health", views.health, name="users_health"),
]
