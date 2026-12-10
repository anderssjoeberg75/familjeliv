"""The household key and the ways it is unlocked: member passwords and the invite code."""
import secrets

from app import crypto

# No 0/O, 1/I/L, so a code read aloud or copied by hand is not misread.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
ID_LEN, SECRET_LEN = 4, 10


def _random(n: int) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(n))


def lock_for_password(dek: bytes, password: str) -> tuple[bytes, bytes]:
    """(salt, wrapped key) to store on the member's row."""
    salt = crypto.new_salt()
    return salt, crypto.wrap(crypto.kek_from_secret(password, salt), dek)


def unlock_with_password(row, password: str) -> bytes:
    return crypto.unwrap(crypto.kek_from_secret(password, row["key_salt"]), row["wrapped_key"])


def new_invite(db, dek: bytes) -> dict:
    """A fresh invite code "ABCD-EFGHJKMNPQ". The first part finds the household, the secret part
    unlocks the household key; only the code encrypted with the household key is stored."""
    while True:
        invite_id = _random(ID_LEN)
        if not db.execute("SELECT 1 FROM households WHERE invite_id = ?", (invite_id,)).fetchone():
            break
    secret = _random(SECRET_LEN)
    code = f"{invite_id}-{secret}"
    salt = crypto.new_salt()
    return {"code": code, "invite_id": invite_id, "invite_salt": salt,
            "invite_wrapped_key": crypto.wrap(crypto.kek_from_secret(secret, salt), dek),
            "invite_code_enc": crypto.enc(dek, code)}


def save_invite(db, household_id: int, invite: dict) -> None:
    db.execute("UPDATE households SET invite_id = ?, invite_salt = ?, invite_wrapped_key = ?, invite_code_enc = ? "
               "WHERE id = ?", (invite["invite_id"], invite["invite_salt"], invite["invite_wrapped_key"],
                                invite["invite_code_enc"], household_id))


def parse_invite(code: str) -> tuple[str, str] | None:
    clean = "".join(ch for ch in code.upper() if ch.isalnum())
    if len(clean) != ID_LEN + SECRET_LEN:
        return None
    return clean[:ID_LEN], clean[ID_LEN:]


def unlock_with_invite(db, code: str):
    """(household_id, household key) for a valid invite code, else None."""
    parts = parse_invite(code)
    if parts is None:
        return None
    row = db.execute("SELECT id, invite_salt, invite_wrapped_key FROM households WHERE invite_id = ? AND system = 0",
                     (parts[0],)).fetchone()
    if row is None:
        return None
    try:
        return row["id"], crypto.unwrap(crypto.kek_from_secret(parts[1], row["invite_salt"]), row["invite_wrapped_key"])
    except Exception:
        return None
