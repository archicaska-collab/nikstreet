"""Авторизация администратора: логин/пароль из переменных окружения, токен хранится в SQLite."""
import hmac
import os
import secrets
import sqlite3

from fastapi import Depends, Header, HTTPException

from .db import get_db

ADMIN_LOGIN = os.environ.get("ADMIN_LOGIN", "admin_nikstreet")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin.ns.ps")
SESSION_HOURS = 12


def check_credentials(login: str, password: str) -> bool:
    ok_l = hmac.compare_digest(login.encode(), ADMIN_LOGIN.encode())
    ok_p = hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode())
    return ok_l and ok_p


def create_session(conn: sqlite3.Connection) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM admin_sessions WHERE created_at < datetime('now', ?)", (f"-{SESSION_HOURS} hours",))
    conn.execute("INSERT INTO admin_sessions (token) VALUES (?)", (token,))
    return token


def require_admin(authorization: str | None = Header(default=None), conn: sqlite3.Connection = Depends(get_db)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Требуется вход")
    token = authorization[7:].strip()
    row = conn.execute(
        "SELECT token FROM admin_sessions WHERE token = ? AND created_at >= datetime('now', ?)",
        (token, f"-{SESSION_HOURS} hours"),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Сессия истекла, войдите снова")
    return token
