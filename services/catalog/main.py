from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="catalog-service", version="0.1.0")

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
carts: Dict[str, List[Dict[str, int]]] = {}


class CartItemRequest(BaseModel):
    user_id: str
    product_id: str
    quantity: int = 1


def load_products() -> None:
    global products
    if not PRODUCT_FILE.exists():
        products = []
        return

    with PRODUCT_FILE.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        products = [row for row in reader]


@app.on_event("startup")
def on_startup() -> None:
    load_products()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "catalog", "products": len(products)}


@app.get("/products/search")
def search_products(q: str = "", category: str = "", limit: int = 20) -> dict:
    q_norm = q.strip().lower()
    category_norm = category.strip().lower()

    filtered = []
    for p in products:
        name = (p.get("name") or "").lower()
        desc = (p.get("description") or "").lower()
        cat = (p.get("category") or "").lower()

        if q_norm and q_norm not in name and q_norm not in desc:
            continue
        if category_norm and category_norm != cat:
            continue
        filtered.append(p)

    return {"count": len(filtered), "items": filtered[:limit]}


@app.get("/products/{product_id}")
def get_product(product_id: str) -> dict:
    for p in products:
        if p.get("product_id") == product_id:
            return p
    raise HTTPException(status_code=404, detail="Product not found")


@app.post("/cart/items")
def add_to_cart(payload: CartItemRequest) -> dict:
    product_exists = any(p.get("product_id") == payload.product_id for p in products)
    if not product_exists:
        raise HTTPException(status_code=404, detail="Product not found")

    if payload.quantity < 1:
        raise HTTPException(status_code=400, detail="Quantity must be >= 1")

    cart = carts.setdefault(payload.user_id, [])

    for item in cart:
        if item["product_id"] == payload.product_id:
            item["quantity"] += payload.quantity
            return {"message": "updated", "user_id": payload.user_id, "cart": cart}

    cart.append({"product_id": payload.product_id, "quantity": payload.quantity})
    return {"message": "added", "user_id": payload.user_id, "cart": cart}


@app.get("/cart/{user_id}")
def get_cart(user_id: str) -> dict:
    return {"user_id": user_id, "items": carts.get(user_id, [])}
