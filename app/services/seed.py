"""Load the demo styles (data/sample_styles.json) into an empty database."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path


def load_sample_records(sample_file, today=None):
    today = today or date.today()
    items = json.loads(Path(sample_file).read_text(encoding="utf-8"))
    out = []
    for item in items:
        item = dict(item)
        for src, dst in (("pcd_in_days", "pcd"), ("delivery_in_days", "delivery_date")):
            offset = item.pop(src, None)
            item[dst] = None if offset is None else (today + timedelta(days=offset)).isoformat()
        out.append(item)
    return out


def seed_samples(service, base_dir, today=None):
    """Insert the samples (flagged is_sample). Returns how many were added."""
    base = Path(base_dir)
    records = load_sample_records(base / "data" / "sample_styles.json", today)
    added = 0
    for item in records:
        image = item.pop("image", None)
        try:
            created = service.create(item, is_sample=True)
        except Exception:
            continue
        added += 1
        if image and service.images:
            source = base / "data" / "sample_assets" / image
            stored = f"sample-{image}"
            if service.images.copy_in(source, stored):
                service.set_image(created["id"], stored)
    return added
