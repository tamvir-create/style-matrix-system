"""Style records: field definitions, validation, derived values, duplicates, statistics.

Design rule: the chatbot never invents data. A value is either stored in the database
(entered by the admin / imported from Excel) or it is reported as missing.
Only "days left" is calculated, directly from the stored delivery date.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime, timedelta

# key, label, type, max length (text only)
FIELDS = [
    ("style_name", "Style Name", "text", 80),
    ("smv", "SMV", "float", None),
    ("category", "Style Category", "text", 60),
    ("buyer", "Buyer Name", "text", 80),
    ("pcd", "PCD", "date", None),
    ("delivery_date", "Delivery Date", "date", None),
    ("order_qty", "Order Quantity (PCS)", "int", None),
    ("fabric_type", "Fabric Type", "text", 120),
    ("hourly_output", "Approx. Hourly Output (PCS)", "int", None),
    ("daily_target", "Daily Production Target (PCS)", "int", None),
    ("monthly_target", "Monthly Production Target (PCS)", "int", None),
    ("balance_qty", "Balance Quantity (PCS)", "int", None),
    ("notes", "Additional Notes", "text", 2000),
]
FIELD_KEYS = [f[0] for f in FIELDS]
LABELS = {f[0]: f[1] for f in FIELDS}
LABELS["image"] = "Style Image"
TYPES = {f[0]: f[2] for f in FIELDS}
MAX_LEN = {f[0]: f[3] for f in FIELDS}

# Fields reported as "missing" when empty (notes are optional and not counted).
TRACKED_KEYS = [k for k in FIELD_KEYS if k not in ("style_name", "notes")] + ["image"]

MAX_NUMBER = 100_000_000


class ValidationError(Exception):
    def __init__(self, errors):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


class DuplicateError(Exception):
    def __init__(self, existing):
        super().__init__(f"Style '{existing.get('style_name')}' already exists")
        self.existing = existing


# ----------------------------------------------------------------- normalising
_KEY_RE = re.compile(r"[\W_]+", re.UNICODE)


def normalize_key(text) -> str:
    """'Polo-2041', 'polo 2041' and 'POLO2041' all become 'polo2041'."""
    return _KEY_RE.sub("", str(text or "").casefold())


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


_DATE_FORMATS = (
    "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d-%B-%Y",
    "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%Y/%m/%d", "%d-%b-%y", "%d/%m/%y",
)


def parse_date(value):
    """Return an ISO date string (YYYY-MM-DD) or raise ValueError. Day-first for dd/mm/yyyy."""
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    else:
        text = str(value).strip()
        if text.endswith(" 00:00:00"):
            text = text[:-9]
        parsed = None
        for fmt in _DATE_FORMATS:
            try:
                parsed = datetime.strptime(text, fmt).date()
                break
            except ValueError:
                continue
        if parsed is None:
            raise ValueError("Use a date like 2026-12-31 or 31/12/2026")
    if not 2000 <= parsed.year <= 2100:
        raise ValueError("Year must be between 2000 and 2100")
    return parsed.isoformat()


def _parse_number(value):
    if isinstance(value, bool):
        raise ValueError("Enter a number")
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(",", "").replace(" ", "")
        try:
            number = float(text)
        except ValueError:
            raise ValueError("Enter a number") from None
    if math.isnan(number) or math.isinf(number):
        raise ValueError("Enter a valid number")
    if number < 0:
        raise ValueError("Cannot be negative")
    if number > MAX_NUMBER:
        raise ValueError("Number is too large")
    return number


def parse_value(key, value):
    """Convert one raw value to its stored form. Blank becomes None."""
    if _blank(value):
        return None
    kind = TYPES[key]
    if kind == "text":
        text = re.sub(r"[ \t]+", " ", str(value).replace("\r", "")).strip()
        limit = MAX_LEN[key]
        if limit and len(text) > limit:
            raise ValueError(f"Maximum {limit} characters")
        return text
    if kind == "float":
        return round(_parse_number(value), 2)
    if kind == "int":
        return int(round(_parse_number(value)))
    if kind == "date":
        return parse_date(value)
    raise ValueError("Unsupported field type")


def clean_payload(raw, require_name=True):
    """Validate a dict of raw values. Returns the cleaned dict (only known fields)."""
    cleaned, errors = {}, {}
    for key in FIELD_KEYS:
        if key not in raw:
            continue
        try:
            cleaned[key] = parse_value(key, raw[key])
        except ValueError as exc:
            errors[key] = str(exc)
    if require_name and not cleaned.get("style_name") and "style_name" not in errors:
        errors["style_name"] = "Style name is required"
    if "style_name" in cleaned and cleaned["style_name"] is None and "style_name" not in errors:
        errors["style_name"] = "Style name is required"
    if errors:
        raise ValidationError(errors)
    return cleaned


# ---------------------------------------------------------------- derived data
def days_left(delivery_iso, today=None):
    if not delivery_iso:
        return None
    today = today or date.today()
    return (date.fromisoformat(delivery_iso) - today).days


def days_label(n):
    if n is None:
        return None
    if n == 0:
        return "Due today"
    if n == 1:
        return "1 day left"
    if n > 1:
        return f"{n} days left"
    if n == -1:
        return "Overdue by 1 day"
    return f"Overdue by {-n} days"


def delivery_status(n):
    if n is None:
        return "unknown"
    if n < 0:
        return "overdue"
    if n <= 7:
        return "urgent"
    if n <= 14:
        return "soon"
    return "ok"


def missing_fields(record):
    out = []
    for key in TRACKED_KEYS:
        if _blank(record.get(key)):
            out.append(LABELS[key])
    return out


def present(record, today=None):
    """Public/API view of a record, including derived values. Missing stays None."""
    n = days_left(record.get("delivery_date"), today)
    out = {"id": record["id"]}
    for key in FIELD_KEYS:
        out[key] = record.get(key)
    image = record.get("image")
    out["image_url"] = f"/uploads/{image}" if image else None
    out["days_left"] = n
    out["days_label"] = days_label(n)
    out["delivery_status"] = delivery_status(n)
    out["missing"] = missing_fields(record)
    out["is_sample"] = bool(record.get("is_sample"))
    out["updated_at"] = record.get("updated_at")
    return out


def auto_targets(hourly_output, hours_per_day, days_per_month):
    """Helper for the admin form only: suggests daily/monthly targets from hourly output."""
    if not hourly_output:
        return None, None
    daily = int(round(hourly_output * hours_per_day))
    return daily, int(round(daily * days_per_month))


# ------------------------------------------------------------------ repository
def _now():
    return datetime.now().isoformat(timespec="seconds")


class StyleService:
    """CRUD + duplicate detection + statistics on top of StyleDB."""

    def __init__(self, db, images=None):
        self.db = db
        self.images = images  # ImageStore or None

    # ---- lookups
    def find_by_key(self, key, ignore_id=None):
        if not key:
            return None
        for record in self.db.all():
            if record["id"] != ignore_id and normalize_key(record.get("style_name")) == key:
                return record
        return None

    def get(self, record_id):
        return self.db.get(record_id)

    def list(self, query="", page=1, page_size=15, sort="style_name", descending=False):
        records = self.db.all()
        q = normalize_key(query)
        raw_q = (query or "").strip().casefold()
        if q or raw_q:
            def matches(r):
                hay = " ".join(str(r.get(k) or "") for k in ("style_name", "buyer", "category", "fabric_type"))
                return (q and q in normalize_key(hay)) or (raw_q and raw_q in hay.casefold())
            records = [r for r in records if matches(r)]

        def sort_key(r):
            if sort == "days_left":
                n = days_left(r.get("delivery_date"))
                return (n is None, n if n is not None else 0)
            value = r.get(sort)
            if value is None:
                return (True, 0)
            if isinstance(value, str):
                return (False, value.casefold())
            return (False, value)

        if sort not in set(FIELD_KEYS) | {"days_left", "updated_at"}:
            sort = "style_name"
        records.sort(key=sort_key, reverse=descending)
        total = len(records)
        page_size = max(1, min(int(page_size), 100))
        pages = max(1, math.ceil(total / page_size))
        page = max(1, min(int(page), pages))
        window = records[(page - 1) * page_size: page * page_size]
        return {
            "items": [present(r) for r in window],
            "total": total,
            "page": page,
            "pages": pages,
            "page_size": page_size,
        }

    # ---- writes
    def create(self, raw, is_sample=False):
        data = clean_payload(raw, require_name=True)
        existing = self.find_by_key(normalize_key(data["style_name"]))
        if existing:
            raise DuplicateError(existing)
        record = {k: data.get(k) for k in FIELD_KEYS}
        record["image"] = None
        record["created_at"] = record["updated_at"] = _now()
        if is_sample:
            record["is_sample"] = True
        new_id = self.db.insert(record)
        return self.db.get(new_id)

    def update(self, record_id, raw):
        current = self.db.get(record_id)
        if current is None:
            return None
        data = clean_payload(raw, require_name="style_name" in raw)
        if "style_name" in data:
            existing = self.find_by_key(normalize_key(data["style_name"]), ignore_id=current["id"])
            if existing:
                raise DuplicateError(existing)
        data["updated_at"] = _now()
        data["is_sample"] = False  # once edited, it is the admin's own record
        self.db.update(record_id, data)
        return self.db.get(record_id)

    def delete(self, record_id):
        current = self.db.get(record_id)
        if current is None:
            return False
        self.db.delete(record_id)
        if self.images and current.get("image"):
            self.images.delete(current["image"])
        return True

    def set_image(self, record_id, filename):
        current = self.db.get(record_id)
        if current is None:
            return None
        old = current.get("image")
        self.db.update(record_id, {"image": filename, "updated_at": _now()})
        if self.images and old and old != filename:
            self.images.delete(old)
        return self.db.get(record_id)

    def remove_samples(self):
        self.db.backup("before-sample-removal")
        removed = 0
        for record in self.db.all():
            if record.get("is_sample"):
                self.delete(record["id"])
                removed += 1
        return removed

    # ---- duplicates
    def duplicate_groups(self):
        groups = {}
        for record in self.db.all():
            key = normalize_key(record.get("style_name"))
            if key:
                groups.setdefault(key, []).append(record)
        out = []
        for key, items in groups.items():
            if len(items) > 1:
                items.sort(key=lambda r: r["id"])
                out.append({"key": key, "styles": [present(r) for r in items]})
        out.sort(key=lambda g: g["key"])
        return out

    # ---- statistics
    def stats(self, today=None):
        today = today or date.today()
        records = self.db.all()
        total = len(records)
        buyers = Counter(r["buyer"] for r in records if r.get("buyer"))
        categories = Counter(r["category"] for r in records if r.get("category"))
        order_total = sum(r.get("order_qty") or 0 for r in records)
        balance_total = sum(r.get("balance_qty") or 0 for r in records)
        due14 = overdue = 0
        upcoming = []
        incomplete = 0
        filled = possible = 0
        for r in records:
            n = days_left(r.get("delivery_date"), today)
            if n is not None:
                if n < 0:
                    overdue += 1
                elif n <= 14:
                    due14 += 1
                if n >= 0:
                    upcoming.append((n, r))
            miss = missing_fields(r)
            if miss:
                incomplete += 1
            possible += len(TRACKED_KEYS)
            filled += len(TRACKED_KEYS) - len(miss)
        upcoming.sort(key=lambda t: t[0])
        return {
            "total_styles": total,
            "total_order_qty": order_total,
            "total_balance_qty": balance_total,
            "buyer_count": len(buyers),
            "due_within_14_days": due14,
            "overdue": overdue,
            "incomplete_records": incomplete,
            "completeness_percent": round(100 * filled / possible) if possible else 100,
            "duplicate_groups": len(self.duplicate_groups()),
            "sample_count": sum(1 for r in records if r.get("is_sample")),
            "by_category": [{"name": k, "count": v} for k, v in categories.most_common(8)],
            "by_buyer": [{"name": k, "count": v} for k, v in buyers.most_common(8)],
            "upcoming": [present(r, today) for _, r in upcoming[:6]],
        }

    def suggestions(self, query="", limit=8):
        records = self.db.all()
        q = normalize_key(query)
        names = [r for r in records if r.get("style_name")]
        if q:
            names = [r for r in names if q in normalize_key(r["style_name"])]
            names.sort(key=lambda r: (not normalize_key(r["style_name"]).startswith(q), r["style_name"].casefold()))
        else:
            names.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
        return [{"id": r["id"], "style_name": r["style_name"]} for r in names[:limit]]


def parse_iso(value):
    return date.fromisoformat(value)


def days_from_today(offset):
    return (date.today() + timedelta(days=offset)).isoformat()
