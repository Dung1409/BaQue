from __future__ import annotations

import secrets
from typing import Dict

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="auth-service", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

users: Dict[str, str] = {}
tokens: Dict[str, str] = {}


class RegisterRequest(BaseModel):
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "auth"}


@app.post("/auth/register")
def register(payload: RegisterRequest) -> dict:
    if "@" not in payload.email:
        raise HTTPException(status_code=400, detail="Invalid email format")

    if payload.email in users:
        raise HTTPException(status_code=409, detail="Email already exists")

    # MVP only: plain text password storage for local demo.
    users[payload.email] = payload.password
    return {"message": "registered", "email": payload.email}


@app.post("/auth/login")
def login(payload: LoginRequest) -> dict:
    if "@" not in payload.email:
        raise HTTPException(status_code=400, detail="Invalid email format")

    if payload.email not in users or users[payload.email] != payload.password:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = secrets.token_urlsafe(24)
    tokens[token] = payload.email
    return {"access_token": token, "token_type": "bearer"}


@app.get("/auth/me")
def me(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")

    token = authorization.split(" ", maxsplit=1)[1].strip()
    email = tokens.get(token)
    if not email:
        raise HTTPException(status_code=401, detail="Invalid token")

    return {"email": email}
