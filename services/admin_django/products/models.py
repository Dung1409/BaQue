from django.db import models

from catalog_admin.models import Product


class CartItem(models.Model):
    user_id = models.CharField(max_length=64, db_index=True)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user_id", "product"], name="uniq_user_product_cart")
        ]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.product.product_id} x {self.quantity}"
