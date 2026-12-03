"""TinyDB wrapper. All records live in one JSON file inside the project (data/)."""
from __future__ import annotations

import shutil
import threading
from datetime import datetime
from pathlib import Path

from tinydb import TinyDB

TABLE = "styles"
KEEP_BACKUPS = 10


class StyleDB:
    """Thread-safe access to the 'styles' table.

    Records are plain dicts. The record id is TinyDB's doc_id (an integer)
    and is returned in the "id" key.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = TinyDB(self.path, encoding="utf-8", ensure_ascii=False, indent=2)
        self._table = self._db.table(TABLE)

    @staticmethod
    def _to_dict(doc):
        record = dict(doc)
        record["id"] = doc.doc_id
        return record

    def all(self):
        with self._lock:
            return [self._to_dict(d) for d in self._table.all()]

    def get(self, record_id):
        with self._lock:
            doc = self._table.get(doc_id=int(record_id))
            return self._to_dict(doc) if doc is not None else None

    def insert(self, data):
        with self._lock:
            return self._table.insert(dict(data))

    def insert_many(self, items):
        items = [dict(i) for i in items]
        if not items:
            return []
        with self._lock:
            return list(self._table.insert_multiple(items))

    def update(self, record_id, data):
        with self._lock:
            changed = self._table.update(dict(data), doc_ids=[int(record_id)])
            return bool(changed)

    def delete(self, record_id):
        with self._lock:
            removed = self._table.remove(doc_ids=[int(record_id)])
            return bool(removed)

    def count(self):
        with self._lock:
            return len(self._table)

    def backup(self, label="manual"):
        """Copy the database file to data/backups/. Returns the backup path or None."""
        with self._lock:
            if not self.path.exists():
                return None
            folder = self.path.parent / "backups"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            target = folder / f"{self.path.stem}-{label}-{stamp}.json"
            shutil.copy2(self.path, target)
            backups = sorted(folder.glob(f"{self.path.stem}-*.json"))
            for old in backups[:-KEEP_BACKUPS]:
                try:
                    old.unlink()
                except OSError:
                    pass
            return target

    def close(self):
        with self._lock:
            self._db.close()
