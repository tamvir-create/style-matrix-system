"""FastAPI application factory for the Style Matrix System."""
from __future__ import annotations

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import BRAND, load_settings
from .database import StyleDB
from .routers import admin, public
from .security import LoginThrottle
from .services.ai import OllamaClient
from .services.chat import ChatService
from .services.images import ImageStore
from .services.seed import seed_samples
from .services.styles import StyleService


def build_context(settings):
    db = StyleDB(settings.db_path)
    images = ImageStore(settings.upload_dir, settings.max_upload_mb)
    styles = StyleService(db, images)
    ollama = OllamaClient(settings.ollama_host, settings.ollama_model,
                          settings.ollama_timeout, settings.ai_enabled)
    chat = ChatService(styles, ollama, settings)
    if settings.seed_sample_data and db.count() == 0:
        added = seed_samples(styles, settings.base_dir)
        print(f"[Style Matrix] Loaded {added} sample styles (set SEED_SAMPLE_DATA=false to stop this).")
    return SimpleNamespace(settings=settings, db=db, images=images, styles=styles,
                           ollama=ollama, chat=chat, throttle=LoginThrottle())


def create_app(settings=None):
    settings = settings or load_settings()
    app = FastAPI(title=BRAND, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = build_context(settings)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.include_router(public.router)
    app.include_router(admin.router)

    frontend = settings.frontend_dir
    app.mount("/static", StaticFiles(directory=str(frontend / "static")), name="static")
    app.mount("/uploads", StaticFiles(directory=str(settings.upload_dir)), name="uploads")

    @app.get("/", include_in_schema=False)
    def chatbot_page():
        return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/admin", include_in_schema=False)
    def admin_page():
        return FileResponse(frontend / "admin.html", headers={"Cache-Control": "no-cache"})

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(frontend / "static" / "favicon.svg", media_type="image/svg+xml")

    return app
