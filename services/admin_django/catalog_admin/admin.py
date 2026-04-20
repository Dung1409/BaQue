from django.contrib import admin
from .models import Category, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
	list_display = ("id", "name")
	search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
	list_display = ("product_id", "name", "category", "price", "updated_at")
	search_fields = ("product_id", "name", "description")
	list_filter = ("category",)
