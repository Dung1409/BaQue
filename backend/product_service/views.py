from django.views.decorators.cache import cache_page
from django.utils.decorators import method_decorator
from rest_framework import generics

from .filters import ProductFilter
from .models import Category, Product, Review
from .search import apply_full_text_search
from .serializers import CategorySerializer, ProductSerializer, ReviewSerializer


class CategoryListAPIView(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer


@method_decorator(cache_page(30), name="get")
class ProductListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    filterset_class = ProductFilter
    ordering_fields = ["price", "created_at", "cached_rating"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = (
            Product.objects.select_related("category")
            .prefetch_related("images", "reviews", "inventory")
            .all()
        )
        params = self.request.query_params

        if params.get("category"):
            queryset = queryset.filter(category_id=params.get("category"))
        if params.get("category_slug"):
            queryset = queryset.filter(category__slug__iexact=params.get("category_slug"))
        if params.get("min_price"):
            queryset = queryset.filter(price__gte=params.get("min_price"))
        if params.get("max_price"):
            queryset = queryset.filter(price__lte=params.get("max_price"))
        if params.get("min_rating"):
            queryset = queryset.filter(cached_rating__gte=params.get("min_rating"))

        search_term = params.get("search")
        queryset = apply_full_text_search(queryset, search_term)
        return queryset


class ProductRetrieveUpdateDestroyAPIView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProductSerializer

    def get_queryset(self):
        return Product.objects.select_related("category").prefetch_related("images", "reviews", "inventory")


class ProductReviewListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = ReviewSerializer

    def get_queryset(self):
        return Review.objects.filter(product_id=self.kwargs["product_id"])

    def perform_create(self, serializer):
        product = generics.get_object_or_404(Product, id=self.kwargs["product_id"])
        serializer.save(product=product)
