"""The shared recipe bank: every logged-in user can browse recipes that any household has shared,
and save a copy to their own household (encrypted with that household's key). Only the owning
household can change a shared recipe (through /api/recipes)."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.auth import current_user
from app.routers.recipes import read_fields, stored_fields, to_dict

router = APIRouter(prefix="/api/recipebank")


@router.get("")
def list_bank(request: Request, q: str = "", tag: str = "", user=Depends(current_user)):
    db = request.app.state.db
    rows = db.execute("SELECT r.*, h.system FROM recipes r JOIN households h ON h.id = r.household_id "
                      "WHERE r.shared = 1").fetchall()
    saved = {r["source_id"] for r in db.execute(
        "SELECT source_id FROM recipes WHERE household_id = ? AND source_id IS NOT NULL", (user["household_id"],))}
    out = []
    for r in rows:
        d = to_dict(r, None)
        d["author"] = "Familjeliv" if r["system"] else (r["author_name"] or "Okänd")
        d["mine"] = r["household_id"] == user["household_id"]
        d["saved"] = r["id"] in saved
        out.append(d)
    out.sort(key=lambda d: d["name"].lower())
    needle, wanted = q.strip().lower(), tag.strip().lower()
    if needle:
        out = [d for d in out if needle in d["name"].lower()
               or any(needle in x.lower() for x in d["tags"] + d["ingredients"])]
    if wanted:
        out = [d for d in out if wanted in (t.lower() for t in d["tags"])]
    return {"recipes": out}


@router.post("/{rid}/save", status_code=201)
def save_copy(rid: int, request: Request, response: Response, user=Depends(current_user)):
    db = request.app.state.db
    src = db.execute("SELECT * FROM recipes WHERE id = ? AND shared = 1", (rid,)).fetchone()
    if src is None:
        raise HTTPException(status_code=404, detail="Receptet finns inte i receptbanken")
    existing = db.execute("SELECT * FROM recipes WHERE household_id = ? AND (source_id = ? OR id = ?)",
                          (user["household_id"], rid, rid)).fetchone()
    if existing:
        response.status_code = 200
        return to_dict(existing, user["dek"])
    cid = db.execute(
        "INSERT INTO recipes (household_id, name, emoji, ingredients, instructions, tags, shared, author_id, "
        "source_id) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)",
        (user["household_id"], *stored_fields(read_fields(src, None), False, user["dek"]), user["id"], rid)).lastrowid
    return to_dict(db.execute("SELECT * FROM recipes WHERE id = ?", (cid,)).fetchone(), user["dek"])
