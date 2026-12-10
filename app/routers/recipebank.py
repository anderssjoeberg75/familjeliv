"""The shared recipe bank: every logged-in user can browse recipes that any household has shared,
and save a copy to their own household (encrypted with that household's key). Only the owning
household can change a shared recipe (through /api/recipes)."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.auth import current_user
from app.routers.recipes import read_fields, stored_fields, to_dict

router = APIRouter(prefix="/api/recipebank")
MAX_TAGS = 100


@router.get("")
def list_bank(request: Request, q: str = "", tag: str = "", limit: int = Query(60, ge=1, le=200),
              offset: int = Query(0, ge=0), user=Depends(current_user)):
    """One page of the bank. Shared recipes are stored readable, so searching happens in SQL."""
    db = request.app.state.db
    where, params = ["r.shared = 1"], []
    needle, wanted = q.strip().lower(), tag.strip().lower()
    if needle:
        where.append("instr(fl_lower(r.name || ' ' || r.ingredients || ' ' || r.tags), ?) > 0")
        params.append(needle)
    if wanted:
        where.append("EXISTS (SELECT 1 FROM json_each(r.tags) WHERE fl_lower(json_each.value) = ?)")
        params.append(wanted)
    cond = " AND ".join(where)
    total = db.execute(f"SELECT COUNT(*) FROM recipes r WHERE {cond}", params).fetchone()[0]
    rows = db.execute(f"SELECT r.*, h.system FROM recipes r JOIN households h ON h.id = r.household_id "
                      f"WHERE {cond} ORDER BY fl_lower(r.name), r.id LIMIT ? OFFSET ?",
                      (*params, limit, offset)).fetchall()
    saved = {r["source_id"] for r in db.execute(
        "SELECT source_id FROM recipes WHERE household_id = ? AND source_id IS NOT NULL", (user["household_id"],))}
    out = []
    for r in rows:
        d = to_dict(r, None)
        d["author"] = "Familjeliv" if r["system"] else (r["author_name"] or "Okänd")
        d["mine"] = r["household_id"] == user["household_id"]
        d["saved"] = r["id"] in saved
        out.append(d)
    return {"recipes": out, "total": total, "limit": limit, "offset": offset}


@router.get("/tags")
def bank_tags(request: Request, user=Depends(current_user)):
    """The most used tags in the bank (at most MAX_TAGS, case-insensitively distinct, A–Ö), and how
    many recipes the bank holds – so the page does not have to download the whole bank."""
    db = request.app.state.db
    rows = db.execute(
        "SELECT MIN(json_each.value) AS tag FROM recipes r, json_each(r.tags) WHERE r.shared = 1 "
        "GROUP BY fl_lower(json_each.value) ORDER BY COUNT(*) DESC, fl_lower(json_each.value) LIMIT ?",
        (MAX_TAGS,)).fetchall()
    count = db.execute("SELECT COUNT(*) FROM recipes WHERE shared = 1").fetchone()[0]
    return {"tags": sorted((r["tag"] for r in rows), key=str.lower), "count": count}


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
