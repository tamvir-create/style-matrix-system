"""Application settings, read from the .env file and environment variables."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
BRAND = "Style Matrix System"


def _bool(value, default):
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _int(value, default, minimum=None):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    if minimum is not None and number < minimum:
        return default
    return number


def _path(value, default):
    p = Path((value or default).strip())
    return p if p.is_absolute() else BASE_DIR / p


@dataclass
class Settings:
    host: str
    port: int
    open_browser: bool
    admin_username: str
    admin_password: str
    secret_key: str
    session_hours: int
    cookie_secure: bool
    ai_enabled: bool
    ollama_host: str
    ollama_model: str
    ollama_timeout: int
    ai_query_extraction: bool
    ai_summary: bool
    db_path: Path
    upload_dir: Path
    max_upload_mb: int
    seed_sample_data: bool
    working_hours_per_day: int
    working_days_per_month: int
    base_dir: Path = BASE_DIR
    frontend_dir: Path = FRONTEND_DIR

    @property
    def data_dir(self) -> Path:
        return self.db_path.parent


def _load_secret(configured, data_dir):
    if configured:
        return configured
    data_dir.mkdir(parents=True, exist_ok=True)
    key_file = data_dir / ".secret_key"
    if key_file.exists():
        existing = key_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


def load_settings(env_file=None):
    load_dotenv(env_file or BASE_DIR / ".env", override=False, encoding="utf-8-sig")
    g = os.environ.get
    db_path = _path(g("DB_PATH"), "data/style_matrix_db.json")
    settings = Settings(
        host=(g("HOST") or "127.0.0.1").strip(),
        port=_int(g("PORT"), 8000, 1),
        open_browser=_bool(g("OPEN_BROWSER"), True),
        admin_username=(g("ADMIN_USERNAME") or "admin").strip(),
        admin_password=g("ADMIN_PASSWORD") or "Admin@12345",
        secret_key="",
        session_hours=_int(g("SESSION_HOURS"), 12, 1),
        cookie_secure=_bool(g("COOKIE_SECURE"), False),
        ai_enabled=_bool(g("AI_ENABLED"), True),
        ollama_host=(g("OLLAMA_HOST") or "http://localhost:11434").strip().rstrip("/"),
        ollama_model=(g("OLLAMA_MODEL") or "qwen3:0.6b").strip(),
        ollama_timeout=_int(g("OLLAMA_TIMEOUT"), 60, 1),
        ai_query_extraction=_bool(g("AI_QUERY_EXTRACTION"), True),
        ai_summary=_bool(g("AI_SUMMARY"), True),
        db_path=db_path,
        upload_dir=_path(g("UPLOAD_DIR"), "data/uploads"),
        max_upload_mb=_int(g("MAX_UPLOAD_MB"), 5, 1),
        seed_sample_data=_bool(g("SEED_SAMPLE_DATA"), True),
        working_hours_per_day=_int(g("WORKING_HOURS_PER_DAY"), 8, 1),
        working_days_per_month=_int(g("WORKING_DAYS_PER_MONTH"), 26, 1),
    )
    settings.secret_key = _load_secret((g("SECRET_KEY") or "").strip(), settings.data_dir)
    return settings
