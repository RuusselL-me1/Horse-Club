"""Авторизация администратора для веб-панели и REST API."""
from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

ADMIN_PASSWORD = os.environ.get("CLUB_ADMIN_PASSWORD", "club2026")
COOKIE_NAME = "uma_staff"


def get_admin_password() -> str:
    return ADMIN_PASSWORD


def get_admin_token() -> str:
    return hmac.new(
        b"uma-horse-club-session",
        get_admin_password().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_password(candidate: str) -> bool:
    if not candidate:
        return False
    return hmac.compare_digest(candidate, get_admin_password())


def verify_token(candidate: str) -> bool:
    if not candidate:
        return False
    return hmac.compare_digest(candidate, get_admin_token())


def is_staff_request(req: Any) -> bool:
    """Проверяет авторизацию по cookie, заголовку Authorization: Bearer или X-Admin-Password."""
    cookie_val = req.cookies.get(COOKIE_NAME, "")
    if cookie_val and verify_token(cookie_val):
        return True

    auth_header = (req.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if verify_token(token):
            return True

    header_pwd = (req.headers.get("X-Admin-Password") or "").strip()
    if header_pwd and verify_password(header_pwd):
        return True

    return False
