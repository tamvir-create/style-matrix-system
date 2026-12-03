"""Style lookup used by the chatbot: exact, partial and 'did you mean' matching."""
from __future__ import annotations

import difflib
import re

from .styles import normalize_key

STOPWORDS = {
    "show", "me", "details", "detail", "of", "for", "style", "styles", "info", "information",
    "about", "please", "the", "find", "search", "give", "tell", "what", "is", "whats", "status",
    "data", "record", "number", "no", "name", "a", "an", "can", "you", "i", "want", "need",
    "to", "see", "get", "display", "check", "look", "up", "on", "and", "my", "with", "all",
    "full", "complete", "summary", "full", "plan", "planning",
}

_TOKEN_RE = re.compile(r"[^\s,;:?!\"'()\[\]{}<>]+")


def tokenize(message: str):
    return [t.strip(".") for t in _TOKEN_RE.findall(message or "") if t.strip(".")]


def strip_filler(message: str) -> str:
    """Remove filler words ('show me details of ...') and return the likely style text."""
    tokens = tokenize(message)
    kept = [t for t in tokens if normalize_key(t) not in STOPWORDS]
    return " ".join(kept)


def _rank(records, query_key):
    """Partial match: query inside the style name. Names that start with it come first."""
    hits = []
    for record in records:
        key = normalize_key(record.get("style_name"))
        if query_key and query_key in key:
            starts = 0 if key.startswith(query_key) else 1
            closeness = len(query_key) / max(len(key), 1)
            hits.append((starts, -closeness, key, record))
    hits.sort(key=lambda h: h[:3])
    return [h[3] for h in hits]


def search(records, query: str, min_partial: int = 2):
    """Return {'mode': 'exact'|'partial'|'none', 'matches': [records]}."""
    key = normalize_key(query)
    if not key:
        return {"mode": "none", "matches": []}
    exact = [r for r in records if normalize_key(r.get("style_name")) == key]
    if exact:
        return {"mode": "exact", "matches": exact}
    if len(key) >= min_partial:
        partial = _rank(records, key)
        if partial:
            return {"mode": "partial", "matches": partial}
    return {"mode": "none", "matches": []}


def find_name_inside_message(records, message: str):
    """Find a stored style name written inside a longer sentence (word-boundary aware)."""
    tokens = tokenize(message)
    keys = {}
    for record in records:
        k = normalize_key(record.get("style_name"))
        if len(k) >= 2:
            keys.setdefault(k, []).append(record)
    best = None
    for start in range(len(tokens)):
        for end in range(start + 1, min(len(tokens), start + 6) + 1):
            candidate = normalize_key("".join(tokens[start:end]))
            if candidate in keys:
                if best is None or len(candidate) > len(best[0]):
                    best = (candidate, keys[candidate])
    return best[1] if best else []


def suggest_similar(records, query: str, limit: int = 4):
    """'Did you mean' names for a query that matched nothing."""
    key = normalize_key(query)
    if not key:
        return []
    by_key = {}
    for record in records:
        k = normalize_key(record.get("style_name"))
        if k:
            by_key.setdefault(k, record["style_name"])
    close = difflib.get_close_matches(key, list(by_key), n=limit, cutoff=0.6)
    return [by_key[k] for k in close]
