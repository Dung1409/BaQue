from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health, name="health"),
    path("seed-products", views.seed_products, name="seed_products"),
]
