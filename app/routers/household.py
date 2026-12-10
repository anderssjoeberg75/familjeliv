"""The household: its name, its invite code and its members (the logins linked to it)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import crypto, keys
from app.auth import current_user, public_user, require_admin

router = APIRouter(prefix="/api/household")


class HouseholdPatch(BaseModel):
    name: str = Field(min_length=1, max_length=80)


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
    return {"name": crypto.dec(dek, h["name"]), "invite_code": crypto.dec(dek, h["invite_code_enc"]),
            "role": user["role"], "members": [public_user(m, dek) for m in members]}


@router.patch("")
def rename(data: HouseholdPatch, request: Request, user=Depends(require_admin)):
    request.app.state.db.execute("UPDATE households SET name = ? WHERE id = ?",
                                 (crypto.enc(user["dek"], data.name.strip()), user["household_id"]))
    return {"name": data.name.strip()}


@router.post("/invite-code")
def renew_invite_code(request: Request, user=Depends(require_admin)):
    """A new code; the old one stops working (e.g. if it was shared with the wrong person)."""
    db = request.app.state.db
    invite = keys.new_invite(db, user["dek"])
    keys.save_invite(db, user["household_id"], invite)
    return {"invite_code": invite["code"]}


@router.patch("/members/{member_id}")
def change_role(member_id: int, data: MemberPatch, request: Request, user=Depends(require_admin)):
    db = request.app.state.db
    _member(db, member_id, user["household_id"])
    if data.role == "member":
        admins = db.execute("SELECT COUNT(*) FROM users WHERE household_id = ? AND role = 'admin' AND id != ?",
                            (user["household_id"], member_id)).fetchone()[0]
        if admins == 0:
            raise HTTPException(status_code=422, detail="Hushållet måste ha minst en administratör")
    db.execute("UPDATE users SET role = ? WHERE id = ?", (data.role, member_id))
    return public_user(_member(db, member_id, user["household_id"]), user["dek"])


@router.delete("/members/{member_id}", status_code=204)
def remove_member(member_id: int, request: Request, user=Depends(require_admin)):
    """Removes the login and its copy of the household key. What the member wrote stays."""
    db = request.app.state.db
    if member_id == user["id"]:
        raise HTTPException(status_code=422, detail="Du kan inte ta bort dig själv")
    _member(db, member_id, user["household_id"])
    db.execute("DELETE FROM users WHERE id = ?", (member_id,))
    return Response(status_code=204)
