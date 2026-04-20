from django.contrib import admin

from .models import CartItem


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ("user_id", "product", "quantity", "updated_at")
    list_filter = ("updated_at",)
    search_fields = ("user_id", "product__product_id", "product__name")
