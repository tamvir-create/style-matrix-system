"""Helpers shared by the route modules."""
from __future__ import annotations

from fastapi import HTTPException, Request

from .. import security


def ctx(request: Request):
    return request.app.state.ctx


def error(status: int, message: str, errors=None):
    detail = {"message": message}
    if errors:
        detail["errors"] = errors
    return HTTPException(status_code=status, detail=detail)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def require_admin(request: Request) -> str:
    """Raise 401 unless the request carries a valid admin session cookie.

    Changing requests (POST/PUT/DELETE) must also send the X-Requested-With header,
    which a foreign website cannot add (extra protection against CSRF).
    """
    c = ctx(request)
    user = security.read_token(c.settings.secret_key, request.cookies.get(security.COOKIE_NAME))
    if not user:
        raise error(401, "Please sign in as admin.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get(security.CSRF_HEADER) != security.CSRF_VALUE:
            raise error(403, "Request blocked (missing security header).")
    return user
