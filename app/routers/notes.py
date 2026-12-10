from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app import crypto
from app.auth import current_user

router = APIRouter(prefix="/api/notes")
Kind = Literal["note", "idea", "message"]


class NoteIn(BaseModel):
    kind: Kind
    text: str = Field(max_length=5000)
    to: str = Field(default="", max_length=80)

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Texten får inte vara tom")
        return v.strip()


class NotePatch(BaseModel):
    done: bool


def _select(db, where: str, args: tuple):
    return db.execute(
        "SELECT n.id, n.kind, n.text, n.recipient AS \"to\", n.done, n.created_at, u.name AS author "
        "FROM notes n LEFT JOIN users u ON u.id = n.author_id WHERE " + where, args).fetchall()


def to_dict(row, dek: bytes) -> dict:
    d = dict(row)
    d["done"] = bool(d["done"])
    for k in ("text", "to", "author"):
        d[k] = crypto.dec(dek, d[k])
    return d


def _owned(db, nid: int, household_id: int):
    if not db.execute("SELECT 1 FROM notes WHERE id = ? AND household_id = ?",
                      (nid, household_id)).fetchone():
        raise HTTPException(status_code=404, detail="Anteckningen finns inte")


@router.get("")
def list_notes(kind: Kind, request: Request, user=Depends(current_user)):
    rows = _select(request.app.state.db, "n.household_id = ? AND n.kind = ? ORDER BY n.id DESC",
                   (user["household_id"], kind))
    return {"notes": [to_dict(r, user["dek"]) for r in rows]}


@router.post("", status_code=201)
def create_note(data: NoteIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    nid = db.execute(
        "INSERT INTO notes (household_id, kind, text, author_id, recipient) VALUES (?, ?, ?, ?, ?)",
        (user["household_id"], data.kind, crypto.enc(user["dek"], data.text), user["id"],
         crypto.enc(user["dek"], data.to.strip()))).lastrowid
    return to_dict(_select(db, "n.id = ?", (nid,))[0], user["dek"])


@router.patch("/{nid}")
def update_note(nid: int, data: NotePatch, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    _owned(db, nid, user["household_id"])
    db.execute("UPDATE notes SET done = ? WHERE id = ?", (int(data.done), nid))
    return to_dict(_select(db, "n.id = ?", (nid,))[0], user["dek"])


@router.delete("/{nid}", status_code=204)
def delete_note(nid: int, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    _owned(db, nid, user["household_id"])
    db.execute("DELETE FROM notes WHERE id = ?", (nid,))
    return Response(status_code=204)
