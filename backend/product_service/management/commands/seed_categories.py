from django.core.management.base import BaseCommand
from django.utils.text import slugify

from product_service.models import Category


DEFAULT_CATEGORIES = [
    "Electronics",
    "Fashion",
    "Cosmetics",
    "Home Appliances",
    "Books",
    "Sports",
    "Toys",
    "Groceries",
    "Health",
    "Automotive",
]


class Command(BaseCommand):
    help = "Seed the default 10 product categories."

    def handle(self, *args, **options):
        created = 0
        for name in DEFAULT_CATEGORIES:
            _, is_created = Category.objects.get_or_create(
                name=name,
                defaults={"slug": slugify(name), "description": f"Default category: {name}"},
            )
            if is_created:
                created += 1

        self.stdout.write(
            self.style.SUCCESS(f"Categories seeded. New categories created: {created}")
        )
