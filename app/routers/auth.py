import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import auth, crypto, keys, ratelimit
from app.types import Text

router = APIRouter(prefix="/api")


class Register(BaseModel):
    name: Text(80)
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)
    household: Text(80) = "Familjen"
    invite_code: str | None = Field(default=None, max_length=40)


class NewMember(BaseModel):
    name: Text(80)
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)


class ColorIn(BaseModel):
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _limit(*checks: tuple[str, tuple[int, int]]) -> None:
    """429 at the first (key, (attempts, seconds)) that is used up; later checks are then not counted."""
    for key, rule in checks:
        if not ratelimit.allow(key, *rule):
            raise HTTPException(status_code=429, detail=ratelimit.TOO_MANY)


# The same answer whatever the reason, so registering does not tell which addresses have an account.
NOT_CREATED = "Kunde inte skapa kontot. Har du redan ett konto? Logga in i stället."

# Accent colours from the HealthChat palette, handed out in order to new family members.
PALETTE = ["#3B82F6", "#F472B6", "#10B981", "#F5A524", "#A78BFA", "#38BDF8", "#22E5C7", "#FF6B6B"]


def without_key(user: dict) -> dict:
    return {k: v for k, v in user.items() if k != "dek"}


def _start_session(request: Request, response: Response, user_id: int, dek: bytes) -> None:
    token = auth.create_session(request.app.state.db, user_id, dek)
    response.set_cookie(auth.cookie_name(request), token, path="/", httponly=True, samesite="lax",
                        secure=request.app.state.secure_cookies,
                        max_age=auth.SESSION_DAYS * 86400)


def _prepare_user(data, dek: bytes) -> dict:
    """The slow part of a new login (Argon2id), done before any transaction."""
    salt, wrapped = keys.lock_for_password(dek, data.password)
    return {"name": crypto.enc(dek, data.name), "email": data.email.strip(),
            "password_hash": auth.hash_password(data.password), "key_salt": salt, "wrapped_key": wrapped}


def _insert_user(db, household_id: int, prepared: dict, role: str = "member") -> int:
    """A new login linked to the household; the household key is locked with the member's password.
    Call inside a transaction."""
    count = db.execute("SELECT COUNT(*) FROM users WHERE household_id = ?", (household_id,)).fetchone()[0]
    try:
        return db.execute(
            "INSERT INTO users (household_id, name, email, password_hash, color, role, key_salt, wrapped_key) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (household_id, prepared["name"], prepared["email"], prepared["password_hash"],
             PALETTE[count % len(PALETTE)], role, prepared["key_salt"], prepared["wrapped_key"]),
        ).lastrowid
    except sqlite3.IntegrityError:  # the email is taken
        raise HTTPException(status_code=409, detail=NOT_CREATED)


def _user_row(db, user_id: int):
    return db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


@router.post("/auth/register", status_code=201)
def register(data: Register, request: Request, response: Response):
    _limit((f"register-ip:{_client_ip(request)}", ratelimit.REGISTER_PER_IP))
    db = request.app.state.db
    # No early "is the email taken?" check: a taken email is found by the INSERT, after the same slow
    # Argon2 work as a new account, so neither the answer nor its timing tells that an account exists.
    if data.invite_code and data.invite_code.strip():
        # Join an existing household: the invite code unlocks the household key.
        found = keys.unlock_with_invite(db, data.invite_code)
        if found is None:
            raise HTTPException(status_code=422, detail="Ogiltig inbjudningskod")
        household_id, dek = found
        prepared = _prepare_user(data, dek)
        with db.transaction():
            user_id = _insert_user(db, household_id, prepared, role="member")
    else:
        # Create a new household with its own key; whoever creates it is its first admin. All of it
        # or nothing, so a failed step leaves no household without members.
        dek = crypto.new_key()
        prepared = _prepare_user(data, dek)
        invite = keys.new_invite(db, dek)
        with db.transaction():
            household_id = db.execute("INSERT INTO households (name) VALUES (?)",
                                      (crypto.enc(dek, data.household),)).lastrowid
            keys.save_invite(db, household_id, invite)
            user_id = _insert_user(db, household_id, prepared, role="admin")
    _start_session(request, response, user_id, dek)
    return {"user": auth.public_user(_user_row(db, user_id), dek)}


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response):
    ip = _client_ip(request)
    _limit((f"login-ip:{ip}", ratelimit.LOGIN_PER_IP))
    email = data.email.strip().lower()
    # Only failed attempts count per email: per (email, IP), so a stranger elsewhere cannot lock a
    # member out, and per email from anywhere, so guessing from many addresses is stopped too.
    fails = ((f"login-fail:{email}|{ip}", ratelimit.LOGIN_PER_EMAIL),
             (f"login-fail:{email}", ratelimit.LOGIN_FAILS_PER_EMAIL))
    if any(ratelimit.is_blocked(key, *rule) for key, rule in fails):
        raise HTTPException(status_code=429, detail=ratelimit.TOO_MANY)
    row = auth.authenticate(request.app.state.db, data.email, data.password)
    if row is None:
        for key, (_, window) in fails:
            ratelimit.hit(key, window)
        raise HTTPException(status_code=401, detail="Fel e-post eller lösenord")
    dek = keys.unlock_with_password(row, data.password)
    _start_session(request, response, row["id"], dek)
    return {"user": auth.public_user(row, dek)}


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(auth.cookie_name(request))
    if token:
        auth.delete_session(request.app.state.db, token)
    response.delete_cookie(auth.cookie_name(request), path="/", secure=request.app.state.secure_cookies)


@router.post("/auth/password", status_code=204)
def change_password(data: PasswordChange, request: Request, user=Depends(auth.current_user)):
    """A new password. The household key is locked again with it, and every other session (other
    devices) is logged out; this one stays."""
    _limit((f"password-user:{user['id']}", ratelimit.PASSWORD_CHANGE_PER_USER),
           (f"password-ip:{_client_ip(request)}", ratelimit.LOGIN_PER_IP))
    db = request.app.state.db
    row = _user_row(db, user["id"])
    fails = f"password-fail:{user['id']}"
    if not auth.verify_password(row["password_hash"], data.current_password):
        # Someone with a stolen session guessing the real password: end every session.
        if ratelimit.hit(fails, ratelimit.PASSWORD_CHANGE_PER_USER[1]) >= ratelimit.PASSWORD_FAILS_BEFORE_LOGOUT:
            ratelimit.forget(fails)
            auth.delete_user_sessions(db, user["id"])
        raise HTTPException(status_code=401, detail="Fel nuvarande lösenord")
    ratelimit.forget(fails)
    salt, wrapped = keys.lock_for_password(user["dek"], data.new_password)
    password_hash = auth.hash_password(data.new_password)
    with db.transaction():
        db.execute("UPDATE users SET password_hash = ?, key_salt = ?, wrapped_key = ? WHERE id = ?",
                   (password_hash, salt, wrapped, user["id"]))
        auth.delete_user_sessions(db, user["id"], keep_token=request.cookies.get(auth.cookie_name(request)))
    return Response(status_code=204)


@router.post("/auth/logout-all", status_code=204)
def logout_all(request: Request, response: Response, user=Depends(auth.current_user)):
    """Ends every session of the user, on all devices (e.g. after losing a phone)."""
    auth.delete_user_sessions(request.app.state.db, user["id"])
    response.delete_cookie(auth.cookie_name(request), path="/", secure=request.app.state.secure_cookies)


@router.get("/auth/me")
def me(user=Depends(auth.current_user)):
    return {"user": without_key(user)}


@router.get("/users")
def list_users(request: Request, user=Depends(auth.current_user)):
    rows = request.app.state.db.execute(
        "SELECT * FROM users WHERE household_id = ? ORDER BY id", (user["household_id"],)).fetchall()
    return {"users": [auth.public_user(r, user["dek"]) for r in rows]}


@router.post("/users", status_code=201)
def add_member(data: NewMember, request: Request, user=Depends(auth.require_admin)):
    _limit((f"add-member:{user['id']}", ratelimit.ADD_MEMBER_PER_USER))
    db = request.app.state.db
    # Admins only, so checking first tells a stranger nothing; it saves two Argon2 runs. The INSERT
    # still catches the race.
    if db.execute("SELECT 1 FROM users WHERE email = ?", (data.email.strip(),)).fetchone():
        raise HTTPException(status_code=409, detail=NOT_CREATED)
    prepared = _prepare_user(data, user["dek"])
    with db.transaction():
        user_id = _insert_user(db, user["household_id"], prepared)
    return {"user": auth.public_user(_user_row(db, user_id), user["dek"])}


@router.patch("/users/me")
def update_me(data: ColorIn, request: Request, user=Depends(auth.current_user)):
    db = request.app.state.db
    db.execute("UPDATE users SET color = ? WHERE id = ?", (data.color.upper(), user["id"]))
    return {"user": auth.public_user(_user_row(db, user["id"]), user["dek"])}
