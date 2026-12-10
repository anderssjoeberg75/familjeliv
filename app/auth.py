"""Passwords (Argon2id) and server-side sessions (random token, only its hash is stored)."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import HTTPException, Request

COOKIE = "fl_session"
SESSION_DAYS = 30
_hasher = PasswordHasher()
# Verified against when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash("dummy-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    db.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
               (_digest(token), user_id, expires.isoformat()))
    return token


def delete_session(db, token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (_digest(token),))


def authenticate(db, email: str, password: str):
    row = db.execute("SELECT * FROM users WHERE email = ?", (email.strip(),)).fetchone()
    if row is None:
        verify_password(_DUMMY_HASH, password)
        return None
    return row if verify_password(row["password_hash"], password) else None


def current_user(request: Request) -> dict:
    """FastAPI dependency: the logged-in user, or 401."""
    token = request.cookies.get(COOKIE)
    db = request.app.state.db
    if token:
        row = db.execute(
            "SELECT u.id, u.household_id, u.name, u.email, u.color, u.role, h.name AS household_name "
            "FROM sessions s JOIN users u ON u.id = s.user_id JOIN households h ON h.id = u.household_id "
            "WHERE s.token_hash = ? AND s.expires_at > ?",
            (_digest(token), datetime.now(timezone.utc).isoformat()),
        ).fetchone()
        if row:
            return dict(row)
    raise HTTPException(status_code=401, detail="Inte inloggad")


def require_admin(request: Request) -> dict:
    """FastAPI dependency: the logged-in user, who must be an admin of their household."""
    user = current_user(request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Bara hushållets administratörer kan göra det")
    return user
