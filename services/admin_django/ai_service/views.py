from __future__ import annotations

import json
from typing import Any

from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import services


def _parse_json_body(request: HttpRequest) -> dict[str, Any]:
    if not request.body:
        return {}

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except Exception:
        return {}

    return payload if isinstance(payload, dict) else {}


def _to_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except Exception:
        number = default
    return max(low, min(number, high))


@csrf_exempt
@require_POST
def recommend(request: HttpRequest):
    payload = _parse_json_body(request)

    user_id = str(payload.get("user_id") or "anonymous")
    query = str(payload.get("query") or "")
    recent_actions = payload.get("recent_actions") or []
    context_product_ids = payload.get("context_product_ids") or []

    if not isinstance(recent_actions, list):
        recent_actions = []
    if not isinstance(context_product_ids, list):
        context_product_ids = []

    limit = _to_int(payload.get("limit", 6), default=6, low=1, high=20)

    observed_action = str(payload.get("observed_action") or "").strip()
    observed_product_id = str(payload.get("observed_product_id") or "").strip()
    if observed_action:
        services.record_behavior_event(
            user_id=user_id,
            action=observed_action,
            product_id=observed_product_id,
            event_source="recommend_api",
            metadata={"query": query},
        )

    prediction = services.predict_next_action(user_id=user_id, recent_actions=recent_actions)
    products, retrieval_source = services.recommend_products(
        user_id=user_id,
        query=query,
        context_product_ids=[str(item) for item in context_product_ids],
        predicted_action=prediction["predicted_action"],
        limit=limit,
    )

    return JsonResponse(
        {
            "user_id": user_id,
            "predicted_action": prediction["predicted_action"],
            "confidence": prediction["confidence"],
            "prediction_source": prediction["source"],
            "model_ready": prediction["model_ready"],
            "model_reason": prediction["model_reason"],
            "model_best": services.get_model_best_name(),
            "retrieval_source": retrieval_source,
            "items": products,
            "count": len(products),
        }
    )


@csrf_exempt
@require_POST
def chat(request: HttpRequest):
    payload = _parse_json_body(request)

    user_id = str(payload.get("user_id") or "anonymous")
    message = str(payload.get("message") or "").strip()
    thread_id = payload.get("thread_id")
    context_product_ids = payload.get("context_product_ids") or []

    if not message:
        return JsonResponse(
            {"status": "error", "message": "message is required"},
            status=400,
        )

    if not isinstance(context_product_ids, list):
        context_product_ids = []

    contexts, source = services.retrieve_chat_context(
        message=message,
        context_product_ids=[str(item) for item in context_product_ids],
        limit=3,
    )

    if services.is_compare_intent(message):
        contexts = services.prioritize_context_products(
            contexts=contexts,
            context_product_ids=[str(item) for item in context_product_ids],
        )[:3]

    answer = services.generate_chat_answer(
        message=message,
        contexts=contexts,
        source=source,
    )

    thread = services.get_or_create_thread(user_id=user_id, thread_id=thread_id)
    services.store_chat_message(thread, "user", message, source="")
    services.store_chat_message(thread, "assistant", answer, source=source)

    return JsonResponse(
        {
            "thread_id": thread.thread_id,
            "answer": answer,
            "source": source,
            "related_products": contexts,
        }
    )


@require_GET
def get_chat_thread(_request: HttpRequest, thread_id: str):
    return JsonResponse(services.get_thread_history(thread_id))


@require_GET
def health(_request: HttpRequest):
    runtime = services.get_model_runtime()
    return JsonResponse(
        {
            "status": "ok",
            "service": "ai_service",
            "model_best": services.get_model_best_name(),
            "model_ready": runtime.get("ready", False),
            "model_reason": runtime.get("reason", ""),
        }
    )


@require_GET
def analytics(_request: HttpRequest):
    return JsonResponse(services.get_analytics_summary())
