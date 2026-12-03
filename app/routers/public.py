"""Public routes: chatbot, suggestions, AI status. Read-only - nothing here can change data."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from ..config import BRAND
from .common import ctx, error

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request):
    c = ctx(request)
    return {"status": "ok", "brand": BRAND, "styles": c.db.count()}


@router.get("/ai/status")
def ai_status(request: Request):
    return ctx(request).ollama.status()


@router.post("/chat")
def chat(request: Request, payload: dict = Body(...)):
    message = payload.get("message")
    if not isinstance(message, str):
        raise error(422, "Send a text message.")
    return ctx(request).chat.reply(message)


@router.post("/chat/summary")
def chat_summary(request: Request, payload: dict = Body(...)):
    try:
        record_id = int(payload.get("style_id"))
    except (TypeError, ValueError):
        raise error(422, "style_id must be a number.") from None
    result = ctx(request).chat.summary_for(record_id)
    if result is None:
        raise error(404, "Style not found.")
    return result


@router.get("/styles/suggest")
def suggest(request: Request, q: str = "", limit: int = 8):
    limit = max(1, min(int(limit), 20))
    return {"items": ctx(request).styles.suggestions(q, limit)}
