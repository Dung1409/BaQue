import logging

from celery import shared_task

from .graph.neo4j_client import Neo4jGraphClient
from .models import BehaviorEvent
from .rag.pipeline import RAGPipeline

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def train_behavior_lstm(self):
    try:
        from .lstm.train import train_lstm_from_behavior_events
    except Exception:
        metrics = {
            "status": "skipped",
            "reason": "ai_dependencies_missing",
        }
        logger.warning("LSTM training skipped due to missing AI dependencies")
        return metrics

    metrics = train_lstm_from_behavior_events()
    logger.info("LSTM training completed", extra={"metrics": metrics})
    return metrics


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def rebuild_embeddings(self):
    rag = RAGPipeline()
    stats = rag.rebuild_index()
    logger.info("RAG index rebuild completed", extra={"stats": stats})
    return stats


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def sync_behavior_event_to_graph(self, event_id: int):
    event = BehaviorEvent.objects.select_related("product", "category").get(id=event_id)
    client = Neo4jGraphClient()
    try:
        client.sync_behavior_event(event)
    finally:
        client.close()
    logger.info("Behavior event synced to graph", extra={"event_id": event_id})
    return {"event_id": event_id}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def sync_catalog_to_graph(self):
    client = Neo4jGraphClient()
    try:
        stats = client.sync_catalog()
    finally:
        client.close()
    logger.info("Catalog synced to graph", extra={"stats": stats})
    return stats
