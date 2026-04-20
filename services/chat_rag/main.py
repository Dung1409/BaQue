from __future__ import annotations

import csv
import os
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Dict, List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from neo4j import GraphDatabase
from pydantic import BaseModel, Field

app = FastAPI(title="chat-rag-service", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PRODUCT_FILE = Path("/app/data/raw/products_seed.csv")
if not PRODUCT_FILE.exists():
    PRODUCT_FILE = Path("data/raw/products_seed.csv")

products: List[Dict[str, str]] = []
threads: Dict[str, List[Dict[str, str]]] = {}
neo4j_driver = None


class ChatRequest(BaseModel):
    user_id: str
    message: str
    thread_id: str | None = None
    context_product_ids: List[str] = Field(default_factory=list)


def load_products() -> None:
    global products
    if not PRODUCT_FILE.exists():
        products = []
        return

    with PRODUCT_FILE.open("r", encoding="utf-8") as f:
        products = list(csv.DictReader(f))


def connect_neo4j() -> None:
    global neo4j_driver
    uri = os.getenv("NEO4J_URI", "").strip()
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "neo4jpassword")

    if not uri:
        neo4j_driver = None
        return

    try:
        candidate = GraphDatabase.driver(uri, auth=(user, password))
        candidate.verify_connectivity()
        neo4j_driver = candidate
    except Exception:
        neo4j_driver = None


def normalize_text(text: str) -> str:
    text = (text or "").strip().lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text


def message_tokens(message: str) -> List[str]:
    normalized = normalize_text(message)
    tokens = re.findall(r"[a-z0-9_]{2,}", normalized)
    return list(dict.fromkeys(tokens))[:6]


def is_compare_intent(message: str) -> bool:
    normalized = normalize_text(message)
    keywords = [
        "so sanh",
        "so voi",
        "khac nhau",
        "phan biet",
        "compare",
    ]
    return any(keyword in normalized for keyword in keywords)


def parse_price(raw_price: str) -> int:
    digits = re.sub(r"[^0-9]", "", raw_price or "")
    return int(digits) if digits else 0


def format_vnd(value: int) -> str:
    return f"{value:,}".replace(",", ".") + " VND"


def prioritize_context_products(
    contexts: List[Dict[str, str]], context_product_ids: List[str]
) -> List[Dict[str, str]]:
    if not context_product_ids:
        return contexts

    by_id = {p.get("product_id", ""): p for p in contexts}
    prioritized: List[Dict[str, str]] = []
    for pid in context_product_ids:
        product = by_id.get(pid)
        if product:
            prioritized.append(product)

    if prioritized:
        return prioritized
    return contexts


def retrieve_context_from_graph(
    message: str, context_product_ids: List[str]
) -> List[Dict[str, str]]:
    if neo4j_driver is None:
        connect_neo4j()

    if neo4j_driver is None:
        return []

    tokens = message_tokens(message)
    try:
        with neo4j_driver.session() as session:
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
                    ORDER BY CASE WHEN p.product_id IN $context_ids THEN 0 ELSE 1 END ASC,
                             score DESC
                    LIMIT 3
                    """,
                    tokens=tokens,
                    context_ids=context_product_ids,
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
                    LIMIT 3
                    """
                )

            return [
                {
                    "product_id": record["product_id"] or "",
                    "name": record["name"] or "Unknown",
                    "category": record["category"] or "Unknown",
                    "price": record["price"] or "0",
                }
                for record in records
            ]
    except Exception:
        return []


def retrieve_context(message: str, context_product_ids: List[str]) -> List[Dict[str, str]]:
    tokens = message_tokens(message)
    contexts: List[Dict[str, str]] = []

    by_id = {p["product_id"]: p for p in products}
    for pid in context_product_ids:
        if pid in by_id:
            contexts.append(by_id[pid])

    for p in products:
        if p in contexts:
            continue
        name = normalize_text(p.get("name") or "")
        category = normalize_text(p.get("category") or "")
        if any(token in name or token in category for token in tokens):
            contexts.append(p)
        if len(contexts) >= 3:
            break

    return contexts[:3]


def generate_answer(message: str, contexts: List[Dict[str, str]], source: str) -> str:
    if not contexts:
        return (
            "Mình chưa tìm thấy sản phẩm phù hợp trong ngữ cảnh hiện tại. "
            "Bạn có thể nêu rõ tên sản phẩm hoặc danh mục bạn muốn tìm."
        )

    if is_compare_intent(message):
        if len(contexts) < 2:
            p = contexts[0]
            return (
                f"Hiện tại mình mới có 1 sản phẩm trong ngữ cảnh: {p['name']} ({p['product_id']}). "
                "Bạn thêm 1-2 sản phẩm vào giỏ hoặc nêu tên sản phẩm cần so sánh, mình sẽ so sánh chi tiết ngay."
            )

        compared = contexts[:3]
        compared_with_price = [
            {**p, "price_num": parse_price(p.get("price", "0"))} for p in compared
        ]
        sorted_by_price = sorted(compared_with_price, key=lambda item: item["price_num"])
        cheapest = sorted_by_price[0]
        most_expensive = sorted_by_price[-1]
        diff = most_expensive["price_num"] - cheapest["price_num"]

        details = "; ".join(
            f"{p['name']} ({p['product_id']}): {format_vnd(p['price_num'])}, danh mục {p.get('category', 'N/A')}"
            for p in sorted_by_price
        )
        return (
            f"Mình so sánh nhanh các sản phẩm bạn đang quan tâm: {details}. "
            f"Rẻ nhất là {cheapest['name']}, cao nhất là {most_expensive['name']}, chênh lệch khoảng {format_vnd(diff)}. "
            f"Nguồn truy xuất: {source}."
        )

    short_list = ", ".join(f"{p['name']} ({p['product_id']})" for p in contexts)
    return (
        f"Theo ngữ cảnh sản phẩm hiện có, bạn có thể tham khảo: {short_list}. "
        f"Nguồn truy xuất: {source}. "
        "Nếu bạn muốn, mình có thể gợi ý thêm sản phẩm tương tự theo mức giá."
    )


@app.on_event("startup")
def on_startup() -> None:
    load_products()
    connect_neo4j()


@app.get("/health")
def health() -> dict:
    if neo4j_driver is None:
        connect_neo4j()

    return {
        "status": "ok",
        "service": "chat_rag",
        "products": len(products),
        "neo4j_connected": neo4j_driver is not None,
    }


@app.post("/chat/messages")
def chat(payload: ChatRequest) -> dict:
    thread_id = payload.thread_id or str(uuid.uuid4())
    context_nodes = retrieve_context_from_graph(payload.message, payload.context_product_ids)
    source = "neo4j_graph"
    if not context_nodes:
        context_nodes = retrieve_context(payload.message, payload.context_product_ids)
        source = "csv_fallback"

    if is_compare_intent(payload.message):
        context_nodes = prioritize_context_products(
            context_nodes, payload.context_product_ids
        )[:3]

    answer = generate_answer(payload.message, context_nodes, source)

    history = threads.setdefault(thread_id, [])
    history.append({"role": "user", "content": payload.message})
    history.append({"role": "assistant", "content": answer})

    return {
        "thread_id": thread_id,
        "answer": answer,
        "source": source,
        "related_products": [
            {
                "product_id": p["product_id"],
                "name": p["name"],
                "category": p["category"],
                "price": p["price"],
            }
            for p in context_nodes
        ],
    }


@app.get("/chat/threads/{thread_id}")
def get_thread(thread_id: str) -> dict:
    return {"thread_id": thread_id, "messages": threads.get(thread_id, [])}
