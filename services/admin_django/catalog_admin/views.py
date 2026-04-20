import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import Category, Product


def _seed_file_path() -> Path:
	in_container = Path("/app/data/raw/products_seed.csv")
	if in_container.exists():
		return in_container

	# services/admin_django/catalog_admin/views.py -> repo root
	repo_root = Path(__file__).resolve().parents[3]
	return repo_root / "data" / "raw" / "products_seed.csv"


@require_GET
def health(request):
	return JsonResponse(
		{
			"status": "ok",
			"service": "django_admin",
			"categories": Category.objects.count(),
			"products": Product.objects.count(),
		}
	)


@csrf_exempt
@require_POST
def seed_products(request):
	seed_file = _seed_file_path()
	if not seed_file.exists():
		return JsonResponse(
			{"status": "error", "message": f"Missing seed file: {seed_file}"},
			status=404,
		)

	imported = 0
	with seed_file.open("r", encoding="utf-8") as f:
		for row in csv.DictReader(f):
			category, _ = Category.objects.get_or_create(name=row.get("category", "Unknown"))

			raw_price = row.get("price", "0")
			try:
				price = Decimal(raw_price)
			except InvalidOperation:
				price = Decimal("0")

			_, created = Product.objects.update_or_create(
				product_id=row.get("product_id", ""),
				defaults={
					"name": row.get("name", ""),
					"category": category,
					"price": price,
					"description": row.get("description", ""),
				},
			)
			if created:
				imported += 1

	return JsonResponse(
		{
			"status": "ok",
			"message": "Seed completed",
			"new_products": imported,
			"total_products": Product.objects.count(),
		}
	)
