"""Admin authentication: password check, signed session cookie, login throttling."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import threading

COOKIE_NAME = "sms_session"
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "StyleMatrix"
DEFAULT_PASSWORDS = {"Admin@12345", "admin", "admin123", "password"}

MAX_FAILS = 5
LOCK_SECONDS = 300


def hash_password(password: str, iterations: int = 200_000) -> str:
    """Return 'pbkdf2$iterations$salt_hex$hash_hex' (use scripts/hash_password.py)."""
    import os

    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2${iterations}${salt.hex()}${digest.hex()}"


def verify_password(supplied: str, stored: str) -> bool:
    """Compare a supplied password with the configured one (plain text or pbkdf2 hash)."""
    supplied = supplied or ""
    if stored.startswith("pbkdf2$"):
        try:
            _, iterations, salt_hex, hash_hex = stored.split("$")
            digest = hashlib.pbkdf2_hmac(
                "sha256", supplied.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
            )
            return hmac.compare_digest(digest.hex(), hash_hex)
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(supplied.encode("utf-8"), stored.encode("utf-8"))


def is_default_password(stored: str) -> bool:
    return stored in DEFAULT_PASSWORDS


def _sign(secret: str, body: str) -> str:
    return hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()


def make_token(secret: str, username: str, ttl_seconds: int) -> str:
    payload = json.dumps({"u": username, "exp": int(time.time()) + ttl_seconds}, separators=(",", ":"))
    body = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    return f"{body}.{_sign(secret, body)}"


def read_token(secret: str, token: str | None):
    """Return the username if the token is valid and not expired, otherwise None."""
    if not token or "." not in token:
        return None
    body, _, signature = token.rpartition(".")
    if not hmac.compare_digest(_sign(secret, body), signature):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if int(payload.get("exp", 0)) < time.time():
        return None
    return payload.get("u")


class LoginThrottle:
    """Lock an address for a few minutes after repeated wrong passwords."""

    def __init__(self, max_fails=MAX_FAILS, lock_seconds=LOCK_SECONDS):
        self.max_fails = max_fails
        self.lock_seconds = lock_seconds
        self._fails = {}
        self._locked_until = {}
        self._lock = threading.Lock()

    def seconds_locked(self, key: str) -> int:
        with self._lock:
            until = self._locked_until.get(key, 0)
            remaining = int(until - time.time())
            if remaining <= 0:
                self._locked_until.pop(key, None)
                return 0
            return remaining

    def record_failure(self, key: str) -> None:
        with self._lock:
            count = self._fails.get(key, 0) + 1
            if count >= self.max_fails:
                self._locked_until[key] = time.time() + self.lock_seconds
                count = 0
            self._fails[key] = count

    def record_success(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)
            self._locked_until.pop(key, None)
