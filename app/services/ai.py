"""Local AI through Ollama (default model: qwen3:0.6b).

The AI is only a helper:
  * it can pull a style name out of a long sentence, and
  * it can write one short summary line for a style card.
Every AI answer is checked against the database before it is shown, and the app
works fully (search, cards, admin) when Ollama is stopped.
"""
from __future__ import annotations

import re
import threading
import time

import requests

THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
NUMBER_RE = re.compile(r"\d[\d,]*\.?\d*")
BREAKER_SECONDS = 20


class AIUnavailable(Exception):
    pass


class OllamaClient:
    def __init__(self, host, model, timeout=60, enabled=True):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.enabled = enabled
        self._down_until = 0.0
        self._lock = threading.Lock()  # a 4 GB PC should run one AI request at a time

    # ---- status
    def status(self):
        if not self.enabled:
            return {"enabled": False, "online": False, "model": self.model, "model_installed": False,
                    "message": "AI is switched off (AI_ENABLED=false). Search still works."}
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=3)
            r.raise_for_status()
            names = [m.get("name", "") for m in r.json().get("models", [])]
        except (requests.RequestException, ValueError):
            return {"enabled": True, "online": False, "model": self.model, "model_installed": False,
                    "message": "Ollama is not running. Search still works; start Ollama for AI notes."}
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        installed = wanted in names
        if installed:
            msg = f"AI ready ({self.model})"
        else:
            msg = f"Model not installed. Run: ollama pull {self.model}"
        return {"enabled": True, "online": True, "model": self.model, "model_installed": installed, "message": msg}

    # ---- generation
    def generate(self, system, user, max_tokens=110):
        if not self.enabled:
            raise AIUnavailable("AI disabled")
        if time.time() < self._down_until:
            raise AIUnavailable("AI temporarily unavailable")
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user + "\n/no_think"},
            ],
            "stream": False,
            "think": False,
            "keep_alive": "10m",
            "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 2048},
        }
        with self._lock:
            try:
                r = requests.post(f"{self.host}/api/chat", json=body, timeout=self.timeout)
                r.raise_for_status()
                text = r.json().get("message", {}).get("content", "")
            except (requests.RequestException, ValueError):
                self._down_until = time.time() + BREAKER_SECONDS
                raise AIUnavailable("Ollama request failed") from None
        text = THINK_RE.sub("", text).strip()
        # Unclosed <think> block (output cut off): treat as empty.
        if "<think>" in text.lower():
            text = ""
        return text


# --------------------------------------------------------------------- tasks
EXTRACT_SYSTEM = (
    "You extract a garment style name or style code from a user message. "
    "Reply with ONLY the style name exactly as the user typed it. "
    "If the message has no style name, reply NONE. No explanation."
)

SUMMARY_SYSTEM = (
    "You are a garments production planning assistant. Write ONE short sentence (max 35 words) "
    "that summarises the style record. Use ONLY the facts given. Never estimate, calculate or "
    "invent numbers. Do not mention fields marked MISSING. Plain text only."
)


def _norm(text):
    return re.sub(r"[\W_]+", "", str(text or "").casefold())


def extract_style_name(client, message):
    """Ask the AI for the style name. The answer must literally appear in the message."""
    try:
        reply = client.generate(EXTRACT_SYSTEM, f"Message: {message}", max_tokens=24)
    except AIUnavailable:
        return None
    candidate = reply.strip().strip("\"'`.").splitlines()[0].strip() if reply.strip() else ""
    if not candidate or candidate.upper() == "NONE" or len(candidate) > 60:
        return None
    if _norm(candidate) and _norm(candidate) in _norm(message):
        return candidate
    return None


def record_facts(style):
    """Facts handed to the AI, one per line. Missing values are marked MISSING."""
    def val(key, suffix=""):
        v = style.get(key)
        return "MISSING" if v in (None, "") else f"{v}{suffix}"

    return "\n".join([
        f"Style: {val('style_name')}",
        f"Buyer: {val('buyer')}",
        f"Category: {val('category')}",
        f"Order quantity: {val('order_qty', ' pcs')}",
        f"Balance quantity: {val('balance_qty', ' pcs')}",
        f"Hourly output: {val('hourly_output', ' pcs per hour')}",
        f"Delivery date: {val('delivery_date')}",
        f"Days left: {'MISSING' if style.get('days_left') is None else style['days_left']}",
    ])


def _numbers(text):
    out = set()
    for token in NUMBER_RE.findall(text):
        cleaned = token.replace(",", "").rstrip(".")
        if cleaned:
            out.add(cleaned.lstrip("0") or "0")
    return out


def summary_is_grounded(summary, facts):
    """Reject AI text that contains a number which is not in the record."""
    if not summary or len(summary) > 400:
        return False
    allowed = _numbers(facts)
    # Date parts appear as separate numbers (2026-12-31 -> 2026, 12, 31) - already covered above.
    for n in _numbers(summary):
        if n not in allowed:
            return False
    return True


def template_summary(style):
    """Deterministic summary - used when the AI is off or its answer fails the check."""
    parts = [style["style_name"]]
    category = style.get("category")
    buyer = style.get("buyer")
    if category:
        sentence = f"{parts[0]} is a {category} style" + (f" for {buyer}" if buyer else "")
    elif buyer:
        sentence = f"{parts[0]} is a style for {buyer}"
    else:
        sentence = f"{parts[0]} record"
    bits = []
    if style.get("order_qty") is not None:
        bits.append(f"order {style['order_qty']:,} pcs")
    if style.get("balance_qty") is not None:
        bits.append(f"balance {style['balance_qty']:,} pcs")
    if style.get("hourly_output") is not None:
        bits.append(f"about {style['hourly_output']:,} pcs per hour")
    if style.get("days_label"):
        bits.append(style["days_label"].lower())
    if bits:
        sentence += ": " + ", ".join(bits)
    return sentence + "."


def summarize(client, style):
    """Return (text, source) where source is 'ai' or 'template'."""
    facts = record_facts(style)
    try:
        text = client.generate(SUMMARY_SYSTEM, facts, max_tokens=90)
    except AIUnavailable:
        return template_summary(style), "template"
    text = " ".join(text.split())
    if summary_is_grounded(text, facts):
        return text, "ai"
    return template_summary(style), "template"
