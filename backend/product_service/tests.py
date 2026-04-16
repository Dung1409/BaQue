from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from product_service.models import Category, Product


class ProductServiceAPITests(APITestCase):
    def setUp(self):
        self.category_electronics = Category.objects.create(name="Electronics", slug="electronics")
        self.category_books = Category.objects.create(name="Books", slug="books")

        self.product_1 = Product.objects.create(
            category=self.category_electronics,
            name="AI Laptop",
            description="Laptop for machine learning",
            price="1499.00",
            cached_rating="4.70",
            review_count=10,
        )
        self.product_2 = Product.objects.create(
            category=self.category_books,
            name="Django in Practice",
            description="Backend engineering handbook",
            price="49.00",
            cached_rating="4.10",
            review_count=3,
        )

    def test_category_list(self):
        response = self.client.get("/api/products/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 2)

    def test_product_create_with_nested_inventory_images(self):
        payload = {
            "category": self.category_electronics.id,
            "name": "Noise Cancelling Headphones",
            "description": "Over-ear ANC headphones",
            "price": "199.00",
            "images": [
                {
                    "image_url": "https://example.com/headphones.jpg",
                    "alt_text": "Headphones",
                    "is_primary": True,
                    "sort_order": 0,
                }
            ],
            "inventory": {
                "sku": "ELEC-AUD-001",
                "quantity": 50,
                "reserved_quantity": 5,
                "restock_threshold": 10,
            },
        }

        response = self.client.post("/api/products/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], payload["name"])

    def test_product_filter_by_category_and_min_rating(self):
        response = self.client.get(
            f"/api/products/?category={self.category_electronics.id}&min_rating=4.5"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.product_1.id)

    def test_product_search(self):
        response = self.client.get("/api/products/?search=django")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.product_2.id)

    def test_product_retrieve(self):
        response = self.client.get(f"/api/products/{self.product_1.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.product_1.id)
