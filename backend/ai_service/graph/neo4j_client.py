from __future__ import annotations

import logging

from django.conf import settings

try:
    from neo4j import GraphDatabase
except Exception:  # pragma: no cover - optional dependency
    GraphDatabase = None

from ai_service.models import BehaviorEvent
from product_service.models import Product

logger = logging.getLogger(__name__)


class Neo4jGraphClient:
    def __init__(self):
        self.enabled = bool(settings.NEO4J_URI) and GraphDatabase is not None
        self.driver = None
        if self.enabled:
            self.driver = GraphDatabase.driver(
                settings.NEO4J_URI,
                auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
            )

    def close(self) -> None:
        if self.driver:
            self.driver.close()

    def sync_behavior_event(self, event: BehaviorEvent) -> None:
        if not self.driver:
            return

        relation = "VIEWED"
        if event.event_type == BehaviorEvent.EVENT_PURCHASE:
            relation = "BOUGHT"

        product_name = event.product.name
        category_name = event.category.name if event.category else event.product.category.name

        query = f"""
        MERGE (u:User {{user_id: $user_id}})
        MERGE (p:Product {{product_id: $product_id}})
        SET p.name = $product_name
        MERGE (c:Category {{name: $category_name}})
        MERGE (p)-[:BELONGS_TO]->(c)
        MERGE (u)-[r:{relation}]->(p)
        ON CREATE SET r.count = 1, r.last_seen = datetime($occurred_at)
        ON MATCH SET r.count = coalesce(r.count, 0) + 1, r.last_seen = datetime($occurred_at)
        """
        params = {
            "user_id": event.user_id,
            "product_id": event.product_id,
            "product_name": product_name,
            "category_name": category_name,
            "occurred_at": event.occurred_at.isoformat(),
        }
        with self.driver.session() as session:
            session.run(query, params)

    def sync_catalog(self) -> dict:
        if not self.driver:
            return {"products": 0, "categories": 0, "similarity_edges": 0}

        products = Product.objects.select_related("category").filter(is_active=True)
        categories_seen = set()

        with self.driver.session() as session:
            for product in products:
                categories_seen.add(product.category.name)
                session.run(
                    """
                    MERGE (p:Product {product_id: $product_id})
                    SET p.name = $name, p.price = $price
                    MERGE (c:Category {name: $category_name})
                    MERGE (p)-[:BELONGS_TO]->(c)
                    """,
                    {
                        "product_id": product.id,
                        "name": product.name,
                        "price": float(product.price),
                        "category_name": product.category.name,
                    },
                )

            # Connect products in the same category to support SIMILAR_TO graph traversal.
            edge_result = session.run(
                """
                MATCH (p1:Product)-[:BELONGS_TO]->(c:Category)<-[:BELONGS_TO]-(p2:Product)
                WHERE p1.product_id < p2.product_id
                MERGE (p1)-[:SIMILAR_TO]->(p2)
                MERGE (p2)-[:SIMILAR_TO]->(p1)
                RETURN count(*) AS edges
                """
            ).single()

        return {
            "products": products.count(),
            "categories": len(categories_seen),
            "similarity_edges": int(edge_result["edges"]) if edge_result else 0,
        }

    def get_personalized_recommendations(self, user_id: str, limit: int = 20) -> list[dict]:
        if not self.driver:
            return []

        query = """
        MATCH (u:User {user_id: $user_id})-[:VIEWED|BOUGHT]->(p:Product)
        OPTIONAL MATCH (p)-[:SIMILAR_TO]->(candidate1:Product)
        OPTIONAL MATCH (p)-[:BELONGS_TO]->(c:Category)<-[:BELONGS_TO]-(candidate2:Product)
        WITH u, collect(candidate1) + collect(candidate2) AS candidates
        UNWIND candidates AS candidate
        WITH u, candidate
        WHERE NOT (u)-[:BOUGHT]->(candidate)
        WITH candidate, count(*) AS score
        RETURN candidate.product_id AS product_id, toFloat(score) AS score
        ORDER BY score DESC
        LIMIT $limit
        """

        with self.driver.session() as session:
            rows = session.run(query, {"user_id": user_id, "limit": limit})
            return [dict(row) for row in rows]
