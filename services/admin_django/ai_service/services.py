from __future__ import annotations

import json
import os
import re
import unicodedata
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

from django.db.models import Count, Q
from neo4j import GraphDatabase

from catalog_admin.models import Product

from .models import ChatMessage, ChatThread, UserBehaviorEvent

DEFAULT_ACTIONS = [
    "view",
    "click",
    "add_to_cart",
    "remove_from_cart",
    "wishlist",
    "compare",
    "checkout",
    "purchase",
]
META_FILE_CANDIDATES = (
    Path("/app/data/processed/sequence_meta.json"),
    Path("data/processed/sequence_meta.json"),
)
METRICS_FILE_CANDIDATES = (
    Path("/app/artifacts/ml/metrics_summary.json"),
    Path("artifacts/ml/metrics_summary.json"),
)
MODEL_FILE_CANDIDATES = (
    Path("/app/artifacts/ml/model_best.keras"),
    Path("artifacts/ml/model_best.keras"),
)

_NEO4J_DRIVER = None


def normalize_text(text: str) -> str:
    text = (text or "").strip().lower()
    text = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


def message_tokens(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_]{2,}", normalize_text(text))
    return list(dict.fromkeys(tokens))[:8]


def is_compare_intent(message: str) -> bool:
    normalized = normalize_text(message)
    keywords = ["so sanh", "so voi", "khac nhau", "phan biet", "compare"]
    return any(keyword in normalized for keyword in keywords)


def parse_price(raw_price: str) -> int:
    digits = re.sub(r"[^0-9]", "", raw_price or "")
    return int(digits) if digits else 0


def format_vnd(value: int) -> str:
    return f"{value:,}".replace(",", ".") + " VND"


def _first_existing(paths: tuple[Path, ...]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


@lru_cache(maxsize=1)
def get_sequence_meta() -> dict[str, Any]:
    meta_path = _first_existing(META_FILE_CANDIDATES)
    if not meta_path:
        return {"window_size": 5, "actions": DEFAULT_ACTIONS}

    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return {"window_size": 5, "actions": DEFAULT_ACTIONS}


@lru_cache(maxsize=1)
def get_metrics_summary() -> dict[str, Any]:
    summary_path = _first_existing(METRICS_FILE_CANDIDATES)
    if not summary_path:
        return {}

    try:
        return json.loads(summary_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_action_vocab() -> list[str]:
    meta = get_sequence_meta()
    actions = meta.get("actions")
    if isinstance(actions, list) and actions:
        return [str(item) for item in actions]
    return DEFAULT_ACTIONS


def get_model_best_name() -> str | None:
    summary = get_metrics_summary()
    model_best = summary.get("model_best")
    return str(model_best) if model_best else None


@lru_cache(maxsize=1)
def get_model_runtime() -> dict[str, Any]:
    model_path = _first_existing(MODEL_FILE_CANDIDATES)
    if not model_path:
        return {"ready": False, "reason": "model_best artifact missing"}

    try:
        import numpy as np
    except Exception as ex:
        return {"ready": False, "reason": f"numpy unavailable: {ex}"}

    try:
        import tensorflow as tf
    except Exception as ex:
        return {"ready": False, "reason": f"tensorflow unavailable: {ex}"}

    try:
        model = tf.keras.models.load_model(model_path)
    except Exception as ex:
        return {"ready": False, "reason": f"failed to load model_best: {ex}"}

    meta = get_sequence_meta()
    actions = get_action_vocab()
    return {
        "ready": True,
        "model": model,
        "np": np,
        "actions": actions,
        "window_size": int(meta.get("window_size", 5)),
        "model_path": str(model_path),
    }


def _get_neo4j_driver():
    global _NEO4J_DRIVER
    if _NEO4J_DRIVER is not None:
        return _NEO4J_DRIVER

    uri = os.getenv("NEO4J_URI", "").strip()
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "neo4jpassword")

    if not uri:
        return None

    try:
        candidate = GraphDatabase.driver(uri, auth=(user, password))
        candidate.verify_connectivity()
        _NEO4J_DRIVER = candidate
        return _NEO4J_DRIVER
    except Exception:
        _NEO4J_DRIVER = None
        return None


def _serialize_product(product: Product) -> dict[str, str]:
    return {
        "product_id": product.product_id,
        "name": product.name,
        "category": product.category.name,
        "price": str(product.price),
        "description": product.description,
    }


def _retrieve_products_from_graph(
    query: str,
    context_product_ids: list[str],
    limit: int,
    prioritize_context: bool = True,
) -> list[dict[str, str]]:
    driver = _get_neo4j_driver()
    if driver is None:
        return []

    tokens = message_tokens(query)
    try:
        with driver.session() as session:
            if tokens or context_product_ids:
                records = session.run(
                    """
                    MATCH (p:Product)
                    WHERE p.product_id IN $context_ids
                       OR any(t IN $tokens WHERE toLower(coalesce(p.name, "")) CONTAINS t)
                       OR any(t IN $tokens WHERE toLower(coalesce(p.category, "")) CONTAINS t)
                       OR any(t IN $tokens WHERE toLower(coalesce(p.description, "")) CONTAINS t)
                    OPTIONAL MATCH (p)<-[r:INTERACTED_WITH]-(:User)
                    RETURN p.product_id AS product_id,
                           p.name AS name,
                           p.category AS category,
                           toString(p.price) AS price,
                           count(r) AS score
                          ORDER BY CASE
                               WHEN $prioritize_context AND p.product_id IN $context_ids THEN 0
                               ELSE 1
                             END ASC,
                             score DESC
                    LIMIT $limit
                    """,
                    tokens=tokens,
                    context_ids=context_product_ids,
                          prioritize_context=prioritize_context,
                    limit=limit,
                )
            else:
                records = session.run(
                    """
                    MATCH (p:Product)
                    OPTIONAL MATCH (p)<-[r:INTERACTED_WITH]-(:User)
                    RETURN p.product_id AS product_id,
                           p.name AS name,
                           p.category AS category,
                           toString(p.price) AS price,
                           count(r) AS score
                    ORDER BY score DESC
                    LIMIT $limit
                    """,
                    limit=limit,
                )

            return [
                {
                    "product_id": record["product_id"] or "",
                    "name": record["name"] or "Unknown",
                    "category": record["category"] or "Unknown",
                    "price": record["price"] or "0",
                    "description": "",
                }
                for record in records
            ]
    except Exception:
        return []


def _retrieve_products_from_db(
    query: str,
    context_product_ids: list[str],
    limit: int,
    prioritize_context: bool = True,
) -> list[dict[str, str]]:
    selected: list[Product] = []
    seen_ids: set[str] = set()

    if context_product_ids and prioritize_context:
        for item in Product.objects.select_related("category").filter(
            product_id__in=context_product_ids
        ):
            if item.product_id in seen_ids:
                continue
            selected.append(item)
            seen_ids.add(item.product_id)

    queryset = Product.objects.select_related("category").all()
    if query.strip():
        queryset = queryset.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(category__name__icontains=query)
        )

    for item in queryset[: limit * 2]:
        if item.product_id in seen_ids:
            continue
        selected.append(item)
        seen_ids.add(item.product_id)
        if len(selected) >= limit:
            break

    if not selected:
        selected = list(Product.objects.select_related("category").all()[:limit])

    return [_serialize_product(item) for item in selected[:limit]]


def _get_user_preferred_categories(user_id: str, top_k: int = 3) -> list[str]:
    events = (
        UserBehaviorEvent.objects.select_related("product__category")
        .filter(user_id=user_id, product__isnull=False)
        .order_by("-created_at")[:200]
    )

    counts: dict[str, int] = {}
    for event in events:
        if not event.product or not event.product.category:
            continue
        category_name = event.product.category.name
        counts[category_name] = counts.get(category_name, 0) + 1

    ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    return [name for name, _ in ranked[:top_k]]


def _rank_recommendations(
    items: list[dict[str, str]],
    user_id: str,
    predicted_action: str,
    context_product_ids: list[str],
    limit: int,
) -> list[dict[str, str]]:
    if not items:
        return []

    preferred_categories = set(_get_user_preferred_categories(user_id=user_id))
    context_ids = set(context_product_ids)

    scored_items: list[tuple[float, dict[str, str]]] = []
    for index, item in enumerate(items):
        score = max(0.0, 10.0 - float(index))
        product_id = item.get("product_id", "")
        category = item.get("category", "")
        price_num = parse_price(item.get("price", "0"))

        if product_id in context_ids:
            score += 1.5

        if category in preferred_categories:
            score += 3.0

        if predicted_action in {"purchase", "checkout", "add_to_cart"}:
            if category in preferred_categories:
                score += 2.0
            if price_num > 0:
                score += 0.5
        elif predicted_action in {"view", "click", "wishlist"}:
            score += 1.0
            if product_id in context_ids:
                score -= 1.25
        elif predicted_action == "compare":
            if price_num > 0:
                score += 1.5
        elif predicted_action == "remove_from_cart":
            if product_id in context_ids:
                score -= 2.5

        scored_items.append((score, item))

    scored_items.sort(
        key=lambda pair: (pair[0], pair[1].get("name", ""), pair[1].get("product_id", "")),
        reverse=True,
    )

    ranked_items = [item for _, item in scored_items]
    fresh_items = [item for item in ranked_items if item.get("product_id", "") not in context_ids]
    context_items = [item for item in ranked_items if item.get("product_id", "") in context_ids]

    # Prefer introducing unseen products; only reuse context items as fill-ins.
    if fresh_items:
        result = fresh_items[:limit]
        if len(result) < limit and context_items:
            result.extend(context_items[: limit - len(result)])
        return result

    return context_items[:limit]


def _prefer_fresh_contexts(
    items: list[dict[str, str]],
    context_product_ids: list[str],
) -> list[dict[str, str]]:
    if not items or not context_product_ids:
        return items

    context_ids = set(context_product_ids)
    fresh = [item for item in items if item.get("product_id", "") not in context_ids]
    if fresh:
        return fresh
    return items


def _extract_anchor_product_ids(message: str, max_items: int = 3) -> list[str]:
    if not message.strip() or max_items <= 0:
        return []

    normalized_message = normalize_text(message)
    anchor_ids: list[str] = []
    seen_ids: set[str] = set()

    for raw_id in re.findall(r"\b[pP]\d{4}\b", message):
        normalized_id = raw_id.upper()
        if normalized_id in seen_ids:
            continue
        seen_ids.add(normalized_id)
        anchor_ids.append(normalized_id)
        if len(anchor_ids) >= max_items:
            return anchor_ids

    if not normalized_message:
        return anchor_ids

    for product in Product.objects.only("product_id", "name").all()[:500]:
        normalized_name = normalize_text(product.name)
        if len(normalized_name) < 4:
            continue
        if normalized_name not in normalized_message:
            continue

        product_id = str(product.product_id)
        if product_id in seen_ids:
            continue

        seen_ids.add(product_id)
        anchor_ids.append(product_id)
        if len(anchor_ids) >= max_items:
            break

    return anchor_ids


def _append_unique_products(
    target: list[dict[str, str]],
    source: list[dict[str, str]],
    seen_ids: set[str],
    limit: int,
) -> None:
    if limit <= 0:
        return

    for item in source:
        product_id = str(item.get("product_id", ""))
        if not product_id or product_id in seen_ids:
            continue

        target.append(item)
        seen_ids.add(product_id)
        if len(target) >= limit:
            return


def _expand_chat_candidates(
    message: str,
    excluded_product_ids: list[str],
    limit: int,
) -> list[dict[str, str]]:
    if limit <= 0:
        return []

    excluded_ids = {item for item in excluded_product_ids if item}
    fallback_items: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    # Prefer products in the same categories as context products, excluding current context ids.
    category_ids = list(
        Product.objects.filter(product_id__in=list(excluded_ids)).values_list("category_id", flat=True)
    )
    if category_ids:
        similar_products = Product.objects.select_related("category").filter(
            category_id__in=category_ids
        )
        if excluded_ids:
            similar_products = similar_products.exclude(product_id__in=list(excluded_ids))
        _append_unique_products(
            fallback_items,
            [_serialize_product(item) for item in similar_products[: max(limit * 3, 12)]],
            seen_ids,
            limit,
        )

    if len(fallback_items) < limit:
        query_items = _retrieve_products_from_db(
            message,
            [],
            max(limit * 3, 12),
            prioritize_context=False,
        )
        query_items = [
            item
            for item in query_items
            if str(item.get("product_id", "")) not in excluded_ids
        ]
        _append_unique_products(fallback_items, query_items, seen_ids, limit)

    if len(fallback_items) < limit:
        global_products = Product.objects.select_related("category").all()
        if excluded_ids:
            global_products = global_products.exclude(product_id__in=list(excluded_ids))
        _append_unique_products(
            fallback_items,
            [_serialize_product(item) for item in global_products[: max(limit * 4, 20)]],
            seen_ids,
            limit,
        )

    return fallback_items[:limit]


def recommend_products(
    user_id: str,
    query: str,
    context_product_ids: list[str],
    predicted_action: str,
    limit: int,
) -> tuple[list[dict[str, str]], str]:
    action_hint_map = {
        "purchase": "sale",
        "checkout": "gio hang",
        "compare": "so sanh",
        "wishlist": "yeu thich",
        "add_to_cart": "mua",
    }
    query_with_hint = query.strip() or action_hint_map.get(predicted_action, "")

    graph_items = _retrieve_products_from_graph(
        query_with_hint,
        context_product_ids,
        max(limit * 4, 12),
        prioritize_context=False,
    )
    if graph_items:
        return (
            _rank_recommendations(
                items=graph_items,
                user_id=user_id,
                predicted_action=predicted_action,
                context_product_ids=context_product_ids,
                limit=limit,
            ),
            "neo4j_graph",
        )

    db_items = _retrieve_products_from_db(
        query_with_hint,
        context_product_ids,
        max(limit * 4, 12),
        prioritize_context=False,
    )
    return (
        _rank_recommendations(
            items=db_items,
            user_id=user_id,
            predicted_action=predicted_action,
            context_product_ids=context_product_ids,
            limit=limit,
        ),
        "orm_fallback",
    )


def _predict_next_action_from_graph(last_action: str) -> str | None:
    if not last_action:
        return None

    driver = _get_neo4j_driver()
    if driver is None:
        return None

    try:
        with driver.session() as session:
            record = session.run(
                """
                MATCH (a:ActionType {name: $current})-[r:NEXT_ACTION]->(n:ActionType)
                RETURN n.name AS next_action, r.count AS score
                ORDER BY score DESC
                LIMIT 1
                """,
                current=last_action,
            ).single()
            if not record:
                return None
            return str(record["next_action"])
    except Exception:
        return None


def _predict_next_action_from_events(last_action: str) -> str | None:
    actions = list(
        UserBehaviorEvent.objects.order_by("created_at").values_list("action", flat=True)[:5000]
    )
    if not actions:
        return None

    if last_action:
        transition_counts: dict[str, int] = {}
        for current, nxt in zip(actions, actions[1:]):
            if current != last_action:
                continue
            transition_counts[nxt] = transition_counts.get(nxt, 0) + 1
        if transition_counts:
            return max(transition_counts, key=transition_counts.get)

    overall_counts: dict[str, int] = {}
    for action in actions:
        overall_counts[action] = overall_counts.get(action, 0) + 1
    return max(overall_counts, key=overall_counts.get)


def predict_next_action(user_id: str, recent_actions: list[str]) -> dict[str, Any]:
    del user_id
    actions = get_action_vocab()
    action_to_idx = {action: idx for idx, action in enumerate(actions)}

    normalized_actions = [action for action in recent_actions if action in action_to_idx]
    last_action = normalized_actions[-1] if normalized_actions else ""

    runtime = get_model_runtime()
    if runtime.get("ready"):
        np = runtime["np"]
        model_actions = runtime["actions"]
        model_action_to_idx = {action: idx for idx, action in enumerate(model_actions)}
        window_size = runtime["window_size"]

        seq_ids = [model_action_to_idx[a] for a in normalized_actions if a in model_action_to_idx]
        seq_ids = seq_ids[-window_size:]

        if not seq_ids:
            seq_ids = [0]

        if len(seq_ids) < window_size:
            seq_ids = [0] * (window_size - len(seq_ids)) + seq_ids

        features = np.array([seq_ids], dtype=np.int32)
        probabilities = runtime["model"].predict(features, verbose=0)[0]

        best_idx = int(np.argmax(probabilities))
        predicted_action = model_actions[best_idx]
        confidence = float(probabilities[best_idx])

        return {
            "predicted_action": predicted_action,
            "confidence": confidence,
            "source": "model_best",
            "model_ready": True,
            "model_reason": "",
        }

    graph_guess = _predict_next_action_from_graph(last_action)
    if graph_guess:
        return {
            "predicted_action": graph_guess,
            "confidence": 0.5,
            "source": "graph_transition_fallback",
            "model_ready": False,
            "model_reason": runtime.get("reason", ""),
        }

    event_guess = _predict_next_action_from_events(last_action)
    if event_guess:
        return {
            "predicted_action": event_guess,
            "confidence": 0.4,
            "source": "event_transition_fallback",
            "model_ready": False,
            "model_reason": runtime.get("reason", ""),
        }

    return {
        "predicted_action": actions[0],
        "confidence": 0.25,
        "source": "default_fallback",
        "model_ready": False,
        "model_reason": runtime.get("reason", ""),
    }


def record_behavior_event(
    user_id: str,
    action: str,
    product_id: str = "",
    event_source: str = "api",
    metadata: dict[str, Any] | None = None,
) -> UserBehaviorEvent:
    product = None
    if product_id:
        product = Product.objects.filter(product_id=product_id).first()

    return UserBehaviorEvent.objects.create(
        user_id=user_id,
        action=action,
        product=product,
        event_source=event_source,
        metadata=metadata or {},
    )


def get_or_create_thread(user_id: str, thread_id: str | None) -> ChatThread:
    if thread_id:
        existing = ChatThread.objects.filter(thread_id=thread_id).first()
        if existing:
            return existing
        return ChatThread.objects.create(thread_id=thread_id, user_id=user_id)

    return ChatThread.objects.create(thread_id=str(uuid.uuid4()), user_id=user_id)


def store_chat_message(
    thread: ChatThread,
    role: str,
    content: str,
    source: str = "",
) -> ChatMessage:
    thread.save(update_fields=["updated_at"])
    return ChatMessage.objects.create(
        thread=thread,
        role=role,
        content=content,
        source=source,
    )


def get_thread_history(thread_id: str) -> dict[str, Any]:
    thread = ChatThread.objects.filter(thread_id=thread_id).first()
    if not thread:
        return {"thread_id": thread_id, "messages": []}

    messages = [
        {
            "role": message.role,
            "content": message.content,
            "source": message.source,
            "created_at": message.created_at.isoformat(),
        }
        for message in thread.messages.all()
    ]
    return {"thread_id": thread.thread_id, "messages": messages}


def prioritize_context_products(
    contexts: list[dict[str, str]],
    context_product_ids: list[str],
) -> list[dict[str, str]]:
    if not context_product_ids:
        return contexts

    by_id = {product.get("product_id", ""): product for product in contexts}
    prioritized: list[dict[str, str]] = []
    for pid in context_product_ids:
        product = by_id.get(pid)
        if product:
            prioritized.append(product)

    return prioritized or contexts


def retrieve_chat_context(
    message: str,
    context_product_ids: list[str],
    limit: int = 3,
) -> tuple[list[dict[str, str]], str]:
    compare_mode = is_compare_intent(message)
    anchor_product_ids = [] if compare_mode else _extract_anchor_product_ids(message)
    excluded_ids = list(dict.fromkeys([*context_product_ids, *anchor_product_ids]))
    candidate_limit = max(limit * 4, 12)
    graph_items = _retrieve_products_from_graph(
        message,
        excluded_ids,
        candidate_limit,
        prioritize_context=compare_mode,
    )
    if graph_items:
        contexts = graph_items
        if not compare_mode:
            contexts = _prefer_fresh_contexts(graph_items, excluded_ids)
        source = "neo4j_graph"
    else:
        contexts = _retrieve_products_from_db(
            message,
            excluded_ids,
            candidate_limit,
            prioritize_context=compare_mode,
        )
        if not compare_mode:
            contexts = _prefer_fresh_contexts(contexts, excluded_ids)
        source = "orm_fallback"

    contexts = contexts[:limit]

    if not compare_mode and len(contexts) < limit:
        excluded_set = {item for item in excluded_ids if item}
        needed = limit - len(contexts)
        extras = _expand_chat_candidates(message, excluded_ids, needed)
        existing_ids = {str(item.get("product_id", "")) for item in contexts}
        for item in extras:
            product_id = str(item.get("product_id", ""))
            if not product_id or product_id in existing_ids or product_id in excluded_set:
                continue
            contexts.append(item)
            existing_ids.add(product_id)
            if len(contexts) >= limit:
                break

    if not compare_mode:
        excluded_set = {item for item in excluded_ids if item}
        contexts = [
            item
            for item in contexts
            if str(item.get("product_id", "")) not in excluded_set
        ]

        if len(contexts) < limit:
            needed = limit - len(contexts)
            dynamic_excluded = list(excluded_set) + [
                str(item.get("product_id", "")) for item in contexts
            ]
            extras = _expand_chat_candidates(message, dynamic_excluded, needed)
            seen_ids = {str(item.get("product_id", "")) for item in contexts}
            for item in extras:
                product_id = str(item.get("product_id", ""))
                if not product_id or product_id in seen_ids:
                    continue
                contexts.append(item)
                seen_ids.add(product_id)
                if len(contexts) >= limit:
                    break

    return contexts[:limit], source


def generate_chat_answer(
    message: str,
    contexts: list[dict[str, str]],
    source: str,
) -> str:
    if not contexts:
        return (
            "Mình chưa tìm thấy sản phẩm phù hợp trong ngữ cảnh hiện tại. "
            "Bạn có thể nêu rõ tên sản phẩm hoặc danh mục bạn muốn tìm."
        )

    if is_compare_intent(message):
        if len(contexts) < 2:
            item = contexts[0]
            return (
                f"Hiện tại mình mới có 1 sản phẩm trong ngữ cảnh: {item['name']} ({item['product_id']}). "
                "Bạn thêm 1-2 sản phẩm vào giỏ hoặc nêu tên sản phẩm cần so sánh để mình phân tích chi tiết."
            )

        compared = contexts[:3]
        compared_with_prices = [
            {**item, "price_num": parse_price(item.get("price", "0"))} for item in compared
        ]
        sorted_items = sorted(compared_with_prices, key=lambda item: item["price_num"])

        cheapest = sorted_items[0]
        expensive = sorted_items[-1]
        diff = expensive["price_num"] - cheapest["price_num"]

        details = "; ".join(
            (
                f"{item['name']} ({item['product_id']}): {format_vnd(item['price_num'])}, "
                f"danh mục {item.get('category', 'N/A')}"
            )
            for item in sorted_items
        )
        return (
            f"Mình so sánh nhanh: {details}. "
            f"Rẻ nhất là {cheapest['name']}, cao nhất là {expensive['name']}, "
            f"chênh lệch khoảng {format_vnd(diff)}. Nguồn truy xuất: {source}."
        )

    short_list = ", ".join(
        f"{item['name']} ({item['product_id']})" for item in contexts[:3]
    )
    return (
        f"Theo ngữ cảnh hiện tại, bạn có thể tham khảo: {short_list}. "
        f"Nguồn truy xuất: {source}. Nếu cần, mình có thể gợi ý theo tầm giá."
    )


def get_analytics_summary() -> dict[str, Any]:
    runtime = get_model_runtime()
    model_best = get_model_best_name()

    behavior_total = UserBehaviorEvent.objects.count()
    chat_threads_total = ChatThread.objects.count()
    chat_messages_total = ChatMessage.objects.count()

    top_actions = list(
        UserBehaviorEvent.objects.values("action")
        .annotate(total=Count("id"))
        .order_by("-total")[:8]
    )
    top_actions = [
        {"action": row.get("action", ""), "count": int(row.get("total", 0))}
        for row in top_actions
    ]

    chat_source_distribution = list(
        ChatMessage.objects.exclude(source="")
        .values("source")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    chat_source_distribution = [
        {"source": row.get("source", ""), "count": int(row.get("total", 0))}
        for row in chat_source_distribution
    ]

    recommend_events = UserBehaviorEvent.objects.filter(event_source="recommend_api")
    recommend_event_total = recommend_events.count()

    return {
        "service": "ai_service",
        "model": {
            "model_best": model_best,
            "model_ready": bool(runtime.get("ready", False)),
            "model_reason": str(runtime.get("reason", "")),
        },
        "behavior": {
            "total_events": behavior_total,
            "top_actions": top_actions,
            "recommend_events": recommend_event_total,
        },
        "chat": {
            "threads": chat_threads_total,
            "messages": chat_messages_total,
            "source_distribution": chat_source_distribution,
        },
    }
