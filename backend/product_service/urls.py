from django.urls import path

from .views import (
    CategoryListAPIView,
    ProductListCreateAPIView,
    ProductRetrieveUpdateDestroyAPIView,
    ProductReviewListCreateAPIView,
)

urlpatterns = [
    path("categories/", CategoryListAPIView.as_view(), name="category-list"),
    path("", ProductListCreateAPIView.as_view(), name="product-list-create"),
    path("<int:pk>/", ProductRetrieveUpdateDestroyAPIView.as_view(), name="product-detail"),
    path("<int:product_id>/reviews/", ProductReviewListCreateAPIView.as_view(), name="product-review-list-create"),
]
