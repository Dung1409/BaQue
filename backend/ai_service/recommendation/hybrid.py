from __future__ import annotations

from collections import defaultdict

from django.db.models import Count

from ai_service.graph.neo4j_client import Neo4jGraphClient
from ai_service.models import BehaviorEvent
from product_service.models import Product


class HybridRecommender:
    def __init__(self, weights: tuple[float, float, float] = (0.45, 0.30, 0.25)):
        self.weights = weights

    def recommend(self, user_id: str, top_k: int = 10) -> list[dict]:
        history = list(
            BehaviorEvent.objects.filter(user_id=user_id)
            .order_by("-occurred_at")
            .values_list("product_id", flat=True)[:40]
        )

        lstm_scores = self._lstm_scores(history, top_k=top_k * 4)
        graph_scores = self._graph_scores(user_id, top_k=top_k * 4)
        collaborative_scores = self._collaborative_and_content_scores(
            user_id=user_id,
            history_product_ids=history,
            top_k=top_k * 4,
        )
        prior_scores = self._cold_start_scores(top_k=top_k * 4)

        score_map = defaultdict(lambda: {"lstm": 0.0, "graph": 0.0, "hybrid": 0.0, "prior": 0.0})
        for product_id, score in lstm_scores.items():
            score_map[product_id]["lstm"] = score
        for product_id, score in graph_scores.items():
            score_map[product_id]["graph"] = score
        for product_id, score in collaborative_scores.items():
            score_map[product_id]["hybrid"] = score
        for product_id, score in prior_scores.items():
            score_map[product_id]["prior"] = score

        w_lstm, w_graph, w_hybrid = self.weights
        has_personal_signal = bool(lstm_scores or graph_scores or collaborative_scores)
        final_scores = {}
        for product_id, parts in score_map.items():
            if has_personal_signal:
                final_scores[product_id] = (
                    w_lstm * parts["lstm"]
                    + w_graph * parts["graph"]
                    + w_hybrid * parts["hybrid"]
                    + 0.10 * parts["prior"]
                )
            else:
                final_scores[product_id] = parts["prior"]

        ranked_ids = sorted(final_scores.keys(), key=lambda x: final_scores[x], reverse=True)
        ranked_ids = ranked_ids[:top_k]

        products = Product.objects.filter(id__in=ranked_ids, is_active=True).select_related("category")
        product_map = {product.id: product for product in products}

        results = []
        for product_id in ranked_ids:
            product = product_map.get(product_id)
            if not product:
                continue
            parts = score_map[product_id]
            results.append(
                {
                    "product_id": product.id,
                    "name": product.name,
                    "category": product.category.name,
                    "price": str(product.price),
                    "cached_rating": float(product.cached_rating),
                    "score": round(final_scores[product_id], 6),
                    "score_breakdown": {
                        "lstm": round(parts["lstm"], 6),
                        "graph": round(parts["graph"], 6),
                        "content_collaborative": round(parts["hybrid"], 6),
                        "cold_start_prior": round(parts["prior"], 6),
                    },
                }
            )
        return results

    def _cold_start_scores(self, top_k: int) -> dict[int, float]:
        popularity = defaultdict(float)

        # Bias toward products with stronger global interactions.
        event_weights = [
            (BehaviorEvent.EVENT_PURCHASE, 3.0),
            (BehaviorEvent.EVENT_CLICK, 1.5),
            (BehaviorEvent.EVENT_VIEW, 1.0),
        ]
        for event_type, weight in event_weights:
            rows = (
                BehaviorEvent.objects.filter(event_type=event_type)
                .values("product_id")
                .annotate(count=Count("id"))
                .order_by("-count")[: top_k * 4]
            )
            for row in rows:
                popularity[int(row["product_id"])] += float(row["count"]) * weight

        # Add a quality prior so new users still get sensible results.
        quality_products = Product.objects.filter(is_active=True).order_by(
            "-cached_rating", "-review_count", "-created_at"
        )[: top_k * 4]
        for index, product in enumerate(quality_products):
            rank_bonus = float(max(top_k * 4 - index, 1)) * 0.15
            popularity[product.id] += float(product.cached_rating) + rank_bonus

        return self._normalize(dict(popularity))

    def _normalize(self, score_map: dict[int, float]) -> dict[int, float]:
        if not score_map:
            return {}
        max_score = max(score_map.values())
        if max_score <= 0:
            return {key: 0.0 for key in score_map}
        return {key: value / max_score for key, value in score_map.items()}

    def _lstm_scores(self, history_product_ids: list[int], top_k: int) -> dict[int, float]:
        try:
            from ai_service.lstm.train import predict_next_products

            predictions = predict_next_products(product_history=history_product_ids[::-1], top_k=top_k)
            return self._normalize({item["product_id"]: item["score"] for item in predictions})
        except Exception:
            return {}

    def _graph_scores(self, user_id: str, top_k: int) -> dict[int, float]:
        client = Neo4jGraphClient()
        try:
            rows = client.get_personalized_recommendations(user_id=user_id, limit=top_k)
            return self._normalize({int(row["product_id"]): float(row["score"]) for row in rows})
        finally:
            client.close()

    def _collaborative_and_content_scores(
        self,
        user_id: str,
        history_product_ids: list[int],
        top_k: int,
    ) -> dict[int, float]:
        collaborative = defaultdict(float)

        similar_users = list(
            BehaviorEvent.objects.filter(
                event_type=BehaviorEvent.EVENT_PURCHASE,
                product_id__in=history_product_ids,
            )
            .exclude(user_id=user_id)
            .values_list("user_id", flat=True)
            .distinct()[:500]
        )

        if similar_users:
            rows = (
                BehaviorEvent.objects.filter(
                    user_id__in=similar_users,
                    event_type=BehaviorEvent.EVENT_PURCHASE,
                )
                .exclude(product_id__in=history_product_ids)
                .values("product_id")
                .annotate(score=Count("id"))
                .order_by("-score")[:top_k]
            )
            for row in rows:
                collaborative[row["product_id"]] += float(row["score"])

        category_ids = list(
            Product.objects.filter(id__in=history_product_ids).values_list("category_id", flat=True)
        )
        if category_ids:
            content_products = (
                Product.objects.filter(category_id__in=category_ids, is_active=True)
                .exclude(id__in=history_product_ids)
                .order_by("-cached_rating", "-review_count")[: top_k * 2]
            )
            for product in content_products:
                collaborative[product.id] += float(product.cached_rating) + 1.0

        return self._normalize(dict(collaborative))
