import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import auth, crypto, keys

router = APIRouter(prefix="/api")


class Register(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)
    household: str = Field(default="Familjen", min_length=1, max_length=80)
    invite_code: str | None = Field(default=None, max_length=40)


class NewMember(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)


class ColorIn(BaseModel):
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class Login(BaseModel):
    email: str
    password: str


# Accent colours from the HealthChat palette, handed out in order to new family members.
PALETTE = ["#3B82F6", "#F472B6", "#10B981", "#F5A524", "#A78BFA", "#38BDF8", "#22E5C7", "#FF6B6B"]


def without_key(user: dict) -> dict:
    return {k: v for k, v in user.items() if k != "dek"}


def _start_session(request: Request, response: Response, user_id: int, dek: bytes) -> None:
    token = auth.create_session(request.app.state.db, user_id, dek)
    response.set_cookie(auth.COOKIE, token, httponly=True, samesite="lax",
                        secure=request.app.state.secure_cookies,
                        max_age=auth.SESSION_DAYS * 86400)


def _insert_user(db, household_id: int, data, dek: bytes, role: str = "member") -> int:
    """A new login linked to the household. The household key is locked with the member's password."""
    count = db.execute("SELECT COUNT(*) FROM users WHERE household_id = ?", (household_id,)).fetchone()[0]
    salt, wrapped = keys.lock_for_password(dek, data.password)
    try:
        return db.execute(
            "INSERT INTO users (household_id, name, email, password_hash, color, role, key_salt, wrapped_key) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (household_id, crypto.enc(dek, data.name.strip()), data.email.strip(),
             auth.hash_password(data.password), PALETTE[count % len(PALETTE)], role, salt, wrapped),
        ).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="E-postadressen används redan")


def _user_row(db, user_id: int):
    return db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


@router.post("/auth/register", status_code=201)
def register(data: Register, request: Request, response: Response):
    db = request.app.state.db
    if db.execute("SELECT 1 FROM users WHERE email = ?", (data.email.strip(),)).fetchone():
        raise HTTPException(status_code=409, detail="E-postadressen används redan")
    if data.invite_code and data.invite_code.strip():
        # Join an existing household: the invite code unlocks the household key.
        found = keys.unlock_with_invite(db, data.invite_code)
        if found is None:
            raise HTTPException(status_code=422, detail="Ogiltig inbjudningskod")
        household_id, dek = found
        user_id = _insert_user(db, household_id, data, dek, role="member")
    else:
        # Create a new household with its own key; whoever creates it is its first admin.
        dek = crypto.new_key()
        household_id = db.execute("INSERT INTO households (name) VALUES (?)",
                                  (crypto.enc(dek, data.household.strip()),)).lastrowid
        keys.save_invite(db, household_id, keys.new_invite(db, dek))
        user_id = _insert_user(db, household_id, data, dek, role="admin")
    _start_session(request, response, user_id, dek)
    return {"user": auth.public_user(_user_row(db, user_id), dek)}


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response):
    row = auth.authenticate(request.app.state.db, data.email, data.password)
    if row is None:
        raise HTTPException(status_code=401, detail="Fel e-post eller lösenord")
    dek = keys.unlock_with_password(row, data.password)
    _start_session(request, response, row["id"], dek)
    return {"user": auth.public_user(row, dek)}


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(auth.COOKIE)
    if token:
        auth.delete_session(request.app.state.db, token)
    response.delete_cookie(auth.COOKIE)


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
    db = request.app.state.db
    user_id = _insert_user(db, user["household_id"], data, user["dek"])
    return {"user": auth.public_user(_user_row(db, user_id), user["dek"])}


@router.patch("/users/me")
def update_me(data: ColorIn, request: Request, user=Depends(auth.current_user)):
    db = request.app.state.db
    db.execute("UPDATE users SET color = ? WHERE id = ?", (data.color.upper(), user["id"]))
    return {"user": auth.public_user(_user_row(db, user["id"]), user["dek"])}
