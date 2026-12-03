"""Admin routes. Every route except /login needs a valid admin session."""
from __future__ import annotations

import hmac
from datetime import date

from fastapi import APIRouter, Body, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from .. import security
from ..services import excel
from ..services.images import ImageError
from ..services.styles import (
    DuplicateError, ValidationError, auto_targets, present,
)
from .common import client_key, ctx, error, require_admin

router = APIRouter(prefix="/api/admin")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _session_info(c, username):
    return {
        "username": username,
        "default_password": security.is_default_password(c.settings.admin_password),
        "working_hours_per_day": c.settings.working_hours_per_day,
        "working_days_per_month": c.settings.working_days_per_month,
    }


# ---------------------------------------------------------------- session
@router.post("/login")
def login(request: Request, payload: dict = Body(...)):
    c = ctx(request)
    key = client_key(request)
    locked = c.throttle.seconds_locked(key)
    if locked:
        raise error(429, f"Too many wrong attempts. Try again in {max(1, locked // 60 + 1)} minute(s).")
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")
    user_ok = hmac.compare_digest(username.encode("utf-8"), c.settings.admin_username.encode("utf-8"))
    pass_ok = security.verify_password(password, c.settings.admin_password)
    if not (user_ok and pass_ok):
        c.throttle.record_failure(key)
        raise error(401, "Wrong username or password.")
    c.throttle.record_success(key)
    ttl = c.settings.session_hours * 3600
    token = security.make_token(c.settings.secret_key, c.settings.admin_username, ttl)
    response = JSONResponse(_session_info(c, c.settings.admin_username))
    response.set_cookie(security.COOKIE_NAME, token, max_age=ttl, httponly=True, samesite="strict",
                        secure=c.settings.cookie_secure, path="/")
    return response


@router.post("/logout")
def logout(request: Request):
    response = JSONResponse({"ok": True})
    response.delete_cookie(security.COOKIE_NAME, path="/")
    return response


@router.get("/me")
def me(request: Request):
    user = require_admin(request)
    return _session_info(ctx(request), user)


# ----------------------------------------------------------------- styles
@router.get("/styles")
def list_styles(request: Request, q: str = "", page: int = 1, page_size: int = 15,
                sort: str = "style_name", desc: bool = False):
    require_admin(request)
    return ctx(request).styles.list(q, page, page_size, sort, desc)


@router.get("/styles/{style_id}")
def get_style(request: Request, style_id: int):
    require_admin(request)
    record = ctx(request).styles.get(style_id)
    if record is None:
        raise error(404, "Style not found.")
    return present(record)


def _handle_write(action):
    try:
        return action()
    except ValidationError as exc:
        raise error(422, "Please fix the highlighted fields.", exc.errors) from None
    except DuplicateError as exc:
        detail = {"message": f"A style named '{exc.existing.get('style_name')}' already exists "
                             "(names are compared ignoring capitals, spaces and dashes).",
                  "existing": {"id": exc.existing["id"], "style_name": exc.existing.get("style_name")}}
        raise HTTPException(status_code=409, detail=detail) from None


@router.post("/styles", status_code=201)
def create_style(request: Request, payload: dict = Body(...)):
    require_admin(request)
    record = _handle_write(lambda: ctx(request).styles.create(payload))
    return present(record)


@router.put("/styles/{style_id}")
def update_style(request: Request, style_id: int, payload: dict = Body(...)):
    require_admin(request)
    record = _handle_write(lambda: ctx(request).styles.update(style_id, payload))
    if record is None:
        raise error(404, "Style not found.")
    return present(record)


@router.delete("/styles/{style_id}")
def delete_style(request: Request, style_id: int):
    require_admin(request)
    if not ctx(request).styles.delete(style_id):
        raise error(404, "Style not found.")
    return {"ok": True}


@router.post("/styles/{style_id}/image")
def upload_image(request: Request, style_id: int, file: UploadFile = File(...)):
    require_admin(request)
    c = ctx(request)
    if c.styles.get(style_id) is None:
        raise error(404, "Style not found.")
    data = file.file.read(c.images.max_bytes + 1)
    try:
        filename = c.images.save(data)
    except ImageError as exc:
        raise error(422, str(exc)) from None
    return present(c.styles.set_image(style_id, filename))


@router.delete("/styles/{style_id}/image")
def remove_image(request: Request, style_id: int):
    require_admin(request)
    record = ctx(request).styles.set_image(style_id, None)
    if record is None:
        raise error(404, "Style not found.")
    return present(record)


@router.post("/targets")
def suggest_targets(request: Request, payload: dict = Body(...)):
    """Admin form helper: suggest daily / monthly targets from an hourly output."""
    require_admin(request)
    c = ctx(request)
    try:
        hourly = float(payload.get("hourly_output"))
    except (TypeError, ValueError):
        raise error(422, "Enter the hourly output first.") from None
    daily, monthly = auto_targets(hourly, c.settings.working_hours_per_day, c.settings.working_days_per_month)
    return {"daily_target": daily, "monthly_target": monthly}


# ------------------------------------------------------------ dashboard etc.
@router.get("/stats")
def stats(request: Request):
    require_admin(request)
    return ctx(request).styles.stats()


@router.get("/duplicates")
def duplicates(request: Request):
    require_admin(request)
    return {"groups": ctx(request).styles.duplicate_groups()}


@router.delete("/samples")
def remove_samples(request: Request):
    require_admin(request)
    return {"removed": ctx(request).styles.remove_samples()}


# ------------------------------------------------------------------ excel
@router.get("/export")
def export_excel(request: Request):
    require_admin(request)
    data = excel.export_styles(ctx(request).db.all())
    name = f"style-matrix-export-{date.today().isoformat()}.xlsx"
    return Response(content=data, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/template")
def template(request: Request):
    require_admin(request)
    return Response(content=excel.build_template(), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="style-matrix-import-template.xlsx"'})


@router.post("/import")
def import_excel(request: Request, mode: str = "skip", file: UploadFile = File(...)):
    require_admin(request)
    data = file.file.read(excel.MAX_IMPORT_BYTES + 1)
    try:
        return excel.import_styles(ctx(request).styles, data, mode)
    except excel.ImportFileError as exc:
        raise error(422, str(exc)) from None
