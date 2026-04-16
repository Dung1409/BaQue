from django.contrib import admin

from .models import Category, Inventory, Product, ProductImage, Review


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "created_at")
    search_fields = ("name", "slug")


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0


class InventoryInline(admin.StackedInline):
    model = Inventory
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "category", "price", "cached_rating", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("name", "description")
    inlines = [ProductImageInline, InventoryInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "user_identifier", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("user_identifier", "product__name")
