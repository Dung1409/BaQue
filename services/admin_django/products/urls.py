from django.urls import path

from . import views

urlpatterns = [
    path("search", views.search_products, name="search_products"),
    path("cart/items", views.add_to_cart, name="add_to_cart"),
    path("cart/items/remove", views.remove_from_cart, name="remove_from_cart"),
    path("cart/<str:user_id>", views.get_cart, name="get_cart"),
]
