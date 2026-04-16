from django.core.management.base import BaseCommand

from product_service.models import Category, Inventory, Product, ProductImage


SAMPLE_PRODUCTS = [
    {
        "category": "Electronics",
        "name": "AuroraBook Pro 14",
        "description": "Lightweight laptop for coding, AI experiments, and daily productivity.",
        "price": "1299.00",
        "sku": "ELEC-LAP-001",
        "image_url": "https://example.com/images/aurorabook-pro-14.jpg",
    },
    {
        "category": "Home Appliances",
        "name": "AeroClean X2",
        "description": "Smart vacuum cleaner with mapping and app-based scheduling.",
        "price": "349.00",
        "sku": "HOME-VAC-002",
        "image_url": "https://example.com/images/aeroclean-x2.jpg",
    },
    {
        "category": "Books",
        "name": "Hands-On Recommender Systems",
        "description": "Practical guide for building recommendation models in production.",
        "price": "39.00",
        "sku": "BOOK-REC-003",
        "image_url": "https://example.com/images/recommender-systems-book.jpg",
    },
    {
        "category": "Sports",
        "name": "PulseRunner Watch",
        "description": "GPS fitness watch with VO2 max and interval coaching.",
        "price": "219.00",
        "sku": "SPRT-WCH-004",
        "image_url": "https://example.com/images/pulserunner-watch.jpg",
    },
    {
        "category": "Health",
        "name": "SleepSense Ring",
        "description": "Sleep and recovery tracker with overnight health insights.",
        "price": "179.00",
        "sku": "HLTH-RNG-005",
        "image_url": "https://example.com/images/sleepsense-ring.jpg",
    },
]


class Command(BaseCommand):
    help = "Seed sample products with inventory and primary image for demo/testing."

    def handle(self, *args, **options):
        created_count = 0
        for item in SAMPLE_PRODUCTS:
            category, _ = Category.objects.get_or_create(
                name=item["category"], defaults={"slug": item["category"].lower().replace(" ", "-")}
            )

            product, created = Product.objects.get_or_create(
                category=category,
                name=item["name"],
                defaults={
                    "description": item["description"],
                    "price": item["price"],
                    "is_active": True,
                },
            )

            Inventory.objects.get_or_create(
                product=product,
                defaults={
                    "sku": item["sku"],
                    "quantity": 100,
                    "reserved_quantity": 0,
                    "restock_threshold": 10,
                },
            )

            ProductImage.objects.get_or_create(
                product=product,
                image_url=item["image_url"],
                defaults={
                    "alt_text": item["name"],
                    "is_primary": True,
                    "sort_order": 0,
                },
            )

            if created:
                created_count += 1

        self.stdout.write(self.style.SUCCESS(f"Sample products seeded. New products: {created_count}"))
