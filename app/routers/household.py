"""The household: its name, its invite code and its members (the logins linked to it)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import crypto, external, keys
from app.electricity import AREAS
from app.weather import GEOCODE_URL, geocode_params, price_area_for
from app.auth import current_user, public_user, require_admin
from app.types import Text

router = APIRouter(prefix="/api/household")


class HouseholdPatch(BaseModel):
    name: Text(80)


class SettingsIn(BaseModel):
    city: str | None = Field(default=None, min_length=1, max_length=100)
    price_area: str | None = Field(default=None, pattern=r"^SE[1-4]$")


def load_settings(db, household_id: int, dek: bytes) -> dict:
    """Place (for weather) and price area (for electricity), stored encrypted."""
    row = db.execute("SELECT settings_enc FROM households WHERE id = ?", (household_id,)).fetchone()
    return crypto.dec_json(dek, row["settings_enc"]) if row["settings_enc"] else {}


def _public_settings(s: dict) -> dict:
    return {"city": s.get("city"), "region": s.get("region"), "price_area": s.get("price_area")}


class MemberPatch(BaseModel):
    role: Literal["admin", "member"]


def _member(db, member_id: int, household_id: int):
    row = db.execute("SELECT * FROM users WHERE id = ? AND household_id = ?", (member_id, household_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Medlemmen finns inte i hushållet")
    return row


@router.get("")
def get_household(request: Request, user=Depends(current_user)):
    db, dek = request.app.state.db, user["dek"]
    h = db.execute("SELECT name, invite_code_enc FROM households WHERE id = ?", (user["household_id"],)).fetchone()
    members = db.execute("SELECT * FROM users WHERE household_id = ? ORDER BY id", (user["household_id"],)).fetchall()
    # Only admins see the invite code: whoever has it can join and read everything.
    invite_code = crypto.dec(dek, h["invite_code_enc"]) if user["role"] == "admin" else None
    return {"name": crypto.dec(dek, h["name"]), "invite_code": invite_code,
            "role": user["role"], "members": [public_user(m, dek) for m in members],
            "settings": _public_settings(load_settings(db, user["household_id"], dek))}


@router.patch("")
def rename(data: HouseholdPatch, request: Request, user=Depends(require_admin)):
    request.app.state.db.execute("UPDATE households SET name = ? WHERE id = ?",
                                 (crypto.enc(user["dek"], data.name.strip()), user["household_id"]))
    return {"name": data.name.strip()}


@router.put("/settings")
def update_settings(data: SettingsIn, request: Request, user=Depends(require_admin)):
    """Set the household's place (looked up in Open-Meteo's place search) and price area. A new
    place suggests a price area unless one is given."""
    db, dek = request.app.state.db, user["dek"]
    settings = load_settings(db, user["household_id"], dek)
    if data.city:
        try:
            found = external.get_json(GEOCODE_URL, geocode_params(data.city.strip())).get("results") or []
        except external.ExternalError:
            raise HTTPException(status_code=502, detail="Platssökningen svarar inte just nu")
        if not found:
            raise HTTPException(status_code=422, detail=f"Hittade ingen ort som heter {data.city.strip()}")
        place = found[0]
        settings.update(city=place["name"], region=place.get("admin1"), lat=place["latitude"],
                        lon=place["longitude"], price_area=price_area_for(place["latitude"]))
    if data.price_area:
        assert data.price_area in AREAS
        settings["price_area"] = data.price_area
    db.execute("UPDATE households SET settings_enc = ? WHERE id = ?",
               (crypto.enc_json(dek, settings), user["household_id"]))
    return _public_settings(settings)


@router.post("/invite-code")
def renew_invite_code(request: Request, user=Depends(require_admin)):
    """A new code; the old one stops working (e.g. if it was shared with the wrong person)."""
    db = request.app.state.db
    invite = keys.new_invite(db, user["dek"])
    keys.save_invite(db, user["household_id"], invite)
    return {"invite_code": invite["code"]}


def _other_admins(db, household_id: int, member_id: int) -> int:
    return db.execute("SELECT COUNT(*) FROM users WHERE household_id = ? AND role = 'admin' AND id != ?",
                      (household_id, member_id)).fetchone()[0]


LAST_ADMIN = "Hushållet måste ha minst en administratör"


@router.patch("/members/{member_id}")
def change_role(member_id: int, data: MemberPatch, request: Request, user=Depends(require_admin)):
    db = request.app.state.db
    # Count and write in one transaction, so two admins cannot demote each other at the same time.
    with db.transaction():
        _member(db, member_id, user["household_id"])
        if data.role == "member" and _other_admins(db, user["household_id"], member_id) == 0:
            raise HTTPException(status_code=422, detail=LAST_ADMIN)
        db.execute("UPDATE users SET role = ? WHERE id = ?", (data.role, member_id))
    return public_user(_member(db, member_id, user["household_id"]), user["dek"])


@router.delete("/members/{member_id}", status_code=204)
def remove_member(member_id: int, request: Request, user=Depends(require_admin)):
    """Removes the login and its copy of the household key. What the member wrote stays. The invite
    code is renewed, since the member may have seen it and could otherwise just join again."""
    db = request.app.state.db
    if member_id == user["id"]:
        raise HTTPException(status_code=422, detail="Du kan inte ta bort dig själv")
    invite = keys.new_invite(db, user["dek"])
    with db.transaction():
        _member(db, member_id, user["household_id"])
        if _other_admins(db, user["household_id"], member_id) == 0:
            raise HTTPException(status_code=422, detail=LAST_ADMIN)
        db.execute("DELETE FROM users WHERE id = ?", (member_id,))
        keys.save_invite(db, user["household_id"], invite)
    return Response(status_code=204)
