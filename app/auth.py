"""Passwords (Argon2id) and server-side sessions. The cookie holds a random token; the server keeps
only its hash, plus the household key locked with a key derived from the token."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import HTTPException, Request

from app import crypto

COOKIE = "fl_session"
# Over HTTPS the cookie gets the __Host- prefix: the browser then only accepts it with Secure, for
# this exact host and path /, so a sibling subdomain cannot plant or overwrite it.
SECURE_COOKIE = "__Host-" + COOKIE


def cookie_name(request: Request) -> str:
    return SECURE_COOKIE if request.app.state.secure_cookies else COOKIE
SESSION_DAYS = 30
_hasher = PasswordHasher()
# Verified against when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash("dummy-password")


def hash_password(password: str) -> str:
    with crypto.argon2_slot():
        return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        with crypto.argon2_slot():
            return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db, user_id: int, dek: bytes) -> str:
    """A new session. Expired ones are deleted at the same time, so the table does not grow forever."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=SESSION_DAYS)
    db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now.isoformat(),))
    db.execute("INSERT INTO sessions (token_hash, user_id, expires_at, wrapped_key) VALUES (?, ?, ?, ?)",
               (_digest(token), user_id, expires.isoformat(), crypto.wrap(crypto.key_from_token(token), dek)))
    return token


def delete_session(db, token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (_digest(token),))


def delete_user_sessions(db, user_id: int, keep_token: str | None = None) -> None:
    """Logs the user out everywhere (except, if given, the session with keep_token)."""
    db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
               (user_id, _digest(keep_token) if keep_token else ""))


def authenticate(db, email: str, password: str):
    row = db.execute("SELECT * FROM users WHERE email = ?", (email.strip(),)).fetchone()
    if row is None:
        verify_password(_DUMMY_HASH, password)
        return None
    return row if verify_password(row["password_hash"], password) else None


def public_user(row, dek: bytes) -> dict:
    """What the browser may see about a member (never the key)."""
    return {"id": row["id"], "household_id": row["household_id"], "name": crypto.dec(dek, row["name"]),
            "email": row["email"], "color": row["color"], "role": row["role"]}


def current_user(request: Request) -> dict:
    """FastAPI dependency: the logged-in user, or 401. user["dek"] is the household key, unlocked
    with the session cookie; it stays on the server."""
    token = request.cookies.get(cookie_name(request))
    db = request.app.state.db
    if token:
        row = db.execute(
            "SELECT u.*, h.name AS household_name, s.wrapped_key AS session_key "
            "FROM sessions s JOIN users u ON u.id = s.user_id JOIN households h ON h.id = u.household_id "
            "WHERE s.token_hash = ? AND s.expires_at > ?",
            (_digest(token), datetime.now(timezone.utc).isoformat()),
        ).fetchone()
        if row:
            try:
                dek = crypto.unwrap(crypto.key_from_token(token), row["session_key"])
            except Exception:
                raise HTTPException(status_code=401, detail="Inte inloggad")
            user = public_user(row, dek)
            user["household_name"] = crypto.dec(dek, row["household_name"])
            user["dek"] = dek
            return user
    raise HTTPException(status_code=401, detail="Inte inloggad")


def require_admin(request: Request) -> dict:
    """FastAPI dependency: the logged-in user, who must be an admin of their household."""
    user = current_user(request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Bara hushållets administratörer kan göra det")
    return user
