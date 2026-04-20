from django.db import models


class Category(models.Model):
	name = models.CharField(max_length=120, unique=True)

	def __str__(self) -> str:
		return self.name


class Product(models.Model):
	product_id = models.CharField(max_length=20, unique=True)
	name = models.CharField(max_length=255)
	category = models.ForeignKey(
		Category,
		on_delete=models.PROTECT,
		related_name="products",
	)
	price = models.DecimalField(max_digits=12, decimal_places=2)
	description = models.TextField(blank=True)
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ["product_id"]

	def __str__(self) -> str:
		return f"{self.product_id} - {self.name}"
