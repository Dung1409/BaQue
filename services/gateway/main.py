from __future__ import annotations

from typing import Any, Dict

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

AUTH_URL = "http://auth:8000"
DJANGO_URL = "http://django_admin:8000"
DJANGO_PROXY_HOST = "localhost"

app = FastAPI(title="gateway-service", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CartItemRequest(BaseModel):
    user_id: str
    product_id: str
    quantity: int = 1


class ChatRequest(BaseModel):
    user_id: str
    message: str
    thread_id: str | None = None
    context_product_ids: list[str] = Field(default_factory=list)


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str


class RecommendRequest(BaseModel):
    user_id: str
    query: str = ""
    recent_actions: list[str] = Field(default_factory=list)
    context_product_ids: list[str] = Field(default_factory=list)
    observed_action: str = ""
    observed_product_id: str = ""
    limit: int = 6


async def proxy_get(url: str, params: Dict[str, Any] | None = None) -> Dict[str, Any]:
    headers = {"Host": DJANGO_PROXY_HOST} if url.startswith(DJANGO_URL) else None
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, params=params, headers=headers)
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=response.text)
    return response.json()


async def proxy_post(url: str, body: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Host": DJANGO_PROXY_HOST} if url.startswith(DJANGO_URL) else None
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, json=body, headers=headers)
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=response.text)
    return response.json()


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "gateway",
        "routes": [
            "/api/products/search",
            "/api/recommend",
            "/api/cart/{user_id}",
            "/api/cart/items",
            "/api/cart/items/remove",
            "/api/chat/messages",
            "/api/chat/threads/{thread_id}",
            "/api/ai/analytics",
            "/api/auth/register",
            "/api/auth/login",
        ],
    }


@app.get("/api/products/search")
async def search_products(
    q: str = Query(default=""), category: str = Query(default=""), limit: int = Query(default=20)
) -> Dict[str, Any]:
    return await proxy_get(
        f"{DJANGO_URL}/search",
        params={"q": q, "category": category, "limit": limit},
    )


@app.post("/api/recommend")
async def recommend(payload: RecommendRequest) -> Dict[str, Any]:
    return await proxy_post(f"{DJANGO_URL}/recommend", payload.model_dump())


@app.get("/api/cart/{user_id}")
async def get_cart(user_id: str) -> Dict[str, Any]:
    return await proxy_get(f"{DJANGO_URL}/cart/{user_id}")


@app.post("/api/cart/items")
async def add_to_cart(payload: CartItemRequest) -> Dict[str, Any]:
    return await proxy_post(f"{DJANGO_URL}/cart/items", payload.model_dump())


@app.post("/api/cart/items/remove")
async def remove_from_cart(payload: CartItemRequest) -> Dict[str, Any]:
    return await proxy_post(f"{DJANGO_URL}/cart/items/remove", payload.model_dump())


@app.post("/api/chat/messages")
async def chat_message(payload: ChatRequest) -> Dict[str, Any]:
    return await proxy_post(f"{DJANGO_URL}/chat", payload.model_dump())


@app.get("/api/chat/threads/{thread_id}")
async def chat_thread(thread_id: str) -> Dict[str, Any]:
    return await proxy_get(f"{DJANGO_URL}/chat/threads/{thread_id}")


@app.get("/api/ai/analytics")
async def ai_analytics() -> Dict[str, Any]:
    return await proxy_get(f"{DJANGO_URL}/ai/analytics")


@app.post("/api/auth/register")
async def auth_register(payload: RegisterRequest) -> Dict[str, Any]:
    return await proxy_post(f"{AUTH_URL}/auth/register", payload.model_dump())


@app.post("/api/auth/login")
async def auth_login(payload: LoginRequest) -> Dict[str, Any]:
    return await proxy_post(f"{AUTH_URL}/auth/login", payload.model_dump())
