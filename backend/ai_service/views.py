import logging
import re

from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import BehaviorEvent, ChatMessage, RecommendationLog
from .rag.pipeline import RAGPipeline
from .recommendation.hybrid import HybridRecommender
from .serializers import (
    BehaviorEventSerializer,
    ChatRequestSerializer,
    RecommendationRequestSerializer,
)
from .tasks import rebuild_embeddings, sync_behavior_event_to_graph
from product_service.models import Product

logger = logging.getLogger(__name__)


class UserBehaviorAPIView(generics.ListCreateAPIView):
    serializer_class = BehaviorEventSerializer

    def get_queryset(self):
        queryset = BehaviorEvent.objects.select_related("product", "category").all()
        user_id = self.request.query_params.get("user_id")
        if user_id:
            queryset = queryset.filter(user_id=user_id)
        return queryset[:200]

    def perform_create(self, serializer):
        event = serializer.save()
        sync_behavior_event_to_graph.delay(event.id)


class RecommendAPIView(APIView):
    def post(self, request):
        serializer = RecommendationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user_id = serializer.validated_data["user_id"]
        top_k = serializer.validated_data["top_k"]

        recommender = HybridRecommender()
        recommendations = recommender.recommend(user_id=user_id, top_k=top_k)

        log = RecommendationLog.objects.create(
            user_id=user_id,
            context={"top_k": top_k},
            recommendations=recommendations,
        )
        return Response({"request_id": str(log.request_id), "results": recommendations})


class ChatAPIView(APIView):
    _STOPWORDS = {
        "toi",
        "can",
        "hoc",
        "cho",
        "mua",
        "nhu",
        "cau",
        "duoi",
        "tren",
        "gia",
        "ve",
        "mot",
        "san",
        "pham",
    }

    def _question_keywords(self, question: str) -> list[str]:
        normalized = question.lower()
        keywords = {
            token
            for token in re.findall(r"[a-z0-9]{4,}", normalized)
            if token not in self._STOPWORDS
        }
        if any(token in normalized for token in ["laptop", "notebook", "macbook"]):
            keywords.add("laptop")
        return list(keywords)

    def _rerank_products_by_question(self, products: list[dict], question: str) -> list[dict]:
        if not products:
            return products

        keywords = self._question_keywords(question)
        if not keywords:
            return products

        ids = [item.get("product_id") for item in products if item.get("product_id")]
        db_products = Product.objects.filter(id__in=ids).select_related("category")
        blob_map = {
            product.id: " ".join(
                [
                    product.name.lower(),
                    (product.description or "").lower(),
                    product.category.name.lower(),
                ]
            )
            for product in db_products
        }

        ranked = []
        for item in products:
            pid = item.get("product_id")
            blob = blob_map.get(pid, "")
            blob_tokens = set(re.findall(r"[a-z0-9]+", blob))
            bonus = 0.0
            for keyword in keywords:
                if keyword in blob_tokens:
                    bonus += 5.0
            adjusted = dict(item)
            adjusted["score"] = round(float(item.get("score", 0.0)) + bonus, 6)
            ranked.append(adjusted)

        ranked.sort(key=lambda x: float(x.get("score", 0.0)), reverse=True)
        return ranked

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user_id = serializer.validated_data["user_id"]
        question = serializer.validated_data["question"]
        top_k = serializer.validated_data["top_k"]

        rag_pipeline = RAGPipeline()
        rag_result = rag_pipeline.answer_query(question=question, user_id=user_id, top_k=top_k)

        recommender = HybridRecommender()
        suggested_products = recommender.recommend(user_id=user_id, top_k=min(5, top_k))
        if not suggested_products:
            context_product_ids = []
            for context in rag_result["contexts"]:
                product_id = context.get("product_id")
                if product_id and product_id not in context_product_ids:
                    context_product_ids.append(product_id)

            products = Product.objects.filter(id__in=context_product_ids, is_active=True).select_related("category")
            product_map = {product.id: product for product in products}

            fallback_results = []
            for product_id in context_product_ids[: min(5, top_k)]:
                product = product_map.get(product_id)
                if not product:
                    continue
                fallback_results.append(
                    {
                        "product_id": product.id,
                        "name": product.name,
                        "category": product.category.name,
                        "price": str(product.price),
                        "cached_rating": float(product.cached_rating),
                        "score": 0.1,
                        "score_breakdown": {
                            "lstm": 0.0,
                            "graph": 0.0,
                            "content_collaborative": 0.0,
                            "cold_start_prior": 0.0,
                            "rag_context": 1.0,
                        },
                    }
                )
            suggested_products = fallback_results

        suggested_products = self._rerank_products_by_question(suggested_products, question)

        chat_log = ChatMessage.objects.create(
            user_id=user_id,
            question=question,
            answer=rag_result["answer"],
            retrieved_context=rag_result["contexts"],
            suggested_products=suggested_products,
        )

        if rag_result.get("index_stale"):
            rebuild_embeddings.delay()

        payload = {
            "request_id": str(chat_log.request_id),
            "answer": rag_result["answer"],
            "contexts": rag_result["contexts"],
            "suggested_products": suggested_products,
        }
        return Response(payload, status=status.HTTP_200_OK)
