"""Chatbot brain: finds styles in the database and builds the reply.

Order of work for each message:
  1. a stored style name written inside the sentence (exact match)
  2. the whole message / the message without filler words (exact, then partial)
  3. small talk (greeting, help, list)
  4. the local AI picks the style name out of the sentence (only if 1-3 failed)
  5. "did you mean" suggestions
The reply text is written here from verified records. The AI never supplies data.
"""
from __future__ import annotations

import re

from . import ai as ai_mod
from . import search as search_mod
from .styles import present

MAX_CARDS = 5
GREETING_RE = re.compile(r"^\s*(hi|hello|hey|hii+|good\s+(morning|afternoon|evening)|salam|assalamu\s*alaikum)\b[\s!.?]*$", re.I)
HELP_RE = re.compile(r"^\s*(help|\?|what can you do|how (do|to) (i )?use( this)?|commands?)\W*$", re.I)
LIST_RE = re.compile(r"\b(list|all)\b.*\bstyles?\b|\bstyles?\b.*\b(list|available)\b|^\s*list\s*$", re.I)
COUNT_RE = re.compile(r"how many\b.*\bstyles?", re.I)


class ChatService:
    def __init__(self, style_service, ollama, settings):
        self.styles = style_service
        self.ollama = ollama
        self.settings = settings

    # ------------------------------------------------------------------
    def reply(self, message: str):
        message = " ".join((message or "").split())[:200]
        if not message:
            return self._text("Type or say a style name, for example a code like the ones in your plan.", kind="help")

        records = self.styles.db.all()
        if not records:
            return self._text(
                "The style database is empty. Ask the admin to add styles or import an Excel file.",
                kind="empty")

        # 1. a known style name inside the sentence
        inside = search_mod.find_name_inside_message(records, message)
        if inside:
            return self._styles(inside, message, "exact")

        # 2. whole message, then message without filler words
        for query in (message, search_mod.strip_filler(message)):
            if not query:
                continue
            result = search_mod.search(records, query, min_partial=2)
            if result["mode"] == "exact":
                return self._styles(result["matches"], query, "exact")
        cleaned = search_mod.strip_filler(message)

        # 3. small talk (before partial search, so "hi" does not match "shirt")
        small = self._small_talk(message, cleaned, records)
        if small:
            return small

        for query in (message, cleaned):
            if query:
                result = search_mod.search(records, query, min_partial=2)
                if result["mode"] == "partial":
                    return self._styles(result["matches"], query, "partial")

        # 4. local AI helps find the name in a long sentence
        if self.settings.ai_query_extraction and len(message.split()) >= 3:
            candidate = ai_mod.extract_style_name(self.ollama, message)
            if candidate:
                result = search_mod.search(records, candidate, min_partial=2)
                if result["mode"] in ("exact", "partial"):
                    return self._styles(result["matches"], candidate, result["mode"])

        # 5. not found
        return self._not_found(records, cleaned or message)

    # ------------------------------------------------------------------
    def _small_talk(self, message, cleaned, records):
        if GREETING_RE.match(message):
            return self._text("Hello! Type or say a style name and I will show its full details. "
                              "Partial names work too.", kind="greeting")
        if HELP_RE.match(message) or (not cleaned and not LIST_RE.search(message)):
            return self._text(
                "Type or say a style name (full or partial). Capitals, spaces and dashes do not matter: "
                "'polo 2041' finds 'POLO-2041'. Try 'list styles' to see what is available.", kind="help")
        if COUNT_RE.search(message):
            n = len(records)
            return self._text(f"There {'is' if n == 1 else 'are'} {n} style{'' if n == 1 else 's'} in the database.",
                              kind="count")
        if LIST_RE.search(message):
            names = sorted((r["style_name"] for r in records if r.get("style_name")), key=str.casefold)
            shown = names[:12]
            extra = len(names) - len(shown)
            text = f"{len(names)} style{'' if len(names) == 1 else 's'} in the database. Tap one to open it."
            if extra > 0:
                text += f" Showing the first {len(shown)}."
            return {"type": "list", "reply": text, "styles": [], "suggestions": shown}
        return None

    def _text(self, text, kind="text"):
        return {"type": kind, "reply": text, "styles": [], "suggestions": []}

    def _styles(self, matches, query, mode):
        shown = matches[:MAX_CARDS]
        cards = [present(r) for r in shown]
        if len(matches) == 1:
            text = f"Here is the record for {cards[0]['style_name']}."
        elif mode == "exact":
            text = f"{len(matches)} records share the name '{query}'. Please ask the admin to merge them."
        else:
            text = f"I found {len(matches)} styles matching '{query}'."
            if len(matches) > MAX_CARDS:
                text += f" Showing the first {MAX_CARDS} - type more of the name to narrow it down."
        return {"type": "styles", "reply": text, "styles": cards, "suggestions": [], "match_mode": mode}

    def _not_found(self, records, query):
        similar = search_mod.suggest_similar(records, query)
        text = f"I could not find a style called '{query}' in the database. I will not guess - "
        if similar:
            text += "did you mean one of these?"
        else:
            text += ("check the spelling, try fewer characters, or ask the admin to add it. "
                     "Say 'list styles' to see what is available.")
        return {"type": "not_found", "reply": text, "styles": [], "suggestions": similar}

    # ------------------------------------------------------------------
    def summary_for(self, record_id):
        record = self.styles.get(record_id)
        if record is None:
            return None
        card = present(record)
        if not self.settings.ai_summary:
            return {"summary": ai_mod.template_summary(card), "source": "template"}
        text, source = ai_mod.summarize(self.ollama, card)
        return {"summary": text, "source": source}
