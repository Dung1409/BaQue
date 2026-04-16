from unittest.mock import patch

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from product_service.models import Category, Product


class AIServiceAPITests(APITestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        self.product = Product.objects.create(
            category=self.category,
            name="Smartphone X",
            description="Flagship phone",
            price="999.00",
            is_active=True,
        )

    @patch("ai_service.views.sync_behavior_event_to_graph.delay")
    def test_user_behavior_create(self, mock_delay):
        payload = {
            "user_id": "u-100",
            "event_type": "view",
            "product": self.product.id,
            "category": self.category.id,
            "metadata": {"source": "home"},
            "occurred_at": timezone.now().isoformat(),
        }
        response = self.client.post("/api/user-behavior/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        mock_delay.assert_called_once()

    @patch("ai_service.views.HybridRecommender.recommend")
    def test_recommend_endpoint(self, mock_recommend):
        mock_recommend.return_value = [
            {
                "product_id": self.product.id,
                "name": self.product.name,
                "category": self.category.name,
                "price": str(self.product.price),
                "cached_rating": 0.0,
                "score": 0.82,
                "score_breakdown": {
                    "lstm": 0.5,
                    "graph": 0.2,
                    "content_collaborative": 0.12,
                },
            }
        ]

        response = self.client.post(
            "/api/recommend/", {"user_id": "u-100", "top_k": 5}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["product_id"], self.product.id)

    @patch("ai_service.views.rebuild_embeddings.delay")
    @patch("ai_service.views.HybridRecommender.recommend")
    @patch("ai_service.views.RAGPipeline.answer_query")
    def test_chat_endpoint(self, mock_answer_query, mock_recommend, mock_rebuild_delay):
        mock_answer_query.return_value = {
            "answer": "Ban co the tham khao Smartphone X.",
            "contexts": [{"text": "Product: Smartphone X"}],
            "index_stale": False,
        }
        mock_recommend.return_value = [
            {
                "product_id": self.product.id,
                "name": self.product.name,
                "category": self.category.name,
                "price": str(self.product.price),
                "cached_rating": 0.0,
                "score": 0.7,
                "score_breakdown": {
                    "lstm": 0.3,
                    "graph": 0.2,
                    "content_collaborative": 0.2,
                },
            }
        ]

        response = self.client.post(
            "/api/chat/",
            {"user_id": "u-100", "question": "Dien thoai nao tot?", "top_k": 5},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("answer", response.data)
        self.assertEqual(len(response.data["suggested_products"]), 1)
        mock_rebuild_delay.assert_not_called()
