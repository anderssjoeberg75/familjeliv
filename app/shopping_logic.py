"""Pure helpers for the shopping list: store section, quantity parsing and ingredient keys."""
import hashlib
import hmac
import re

# First match wins, so more specific words come before general ones ("fryst" before "spenat",
# "krossade" before "tomat").
CATEGORIES = [
    ("Frys", ["fryst", "frysta", "glass", "fiskpinnar"]),
    ("Mejeri", ["mjölk", "ost", "grädde", "smör", "yoghurt", "fil", "ägg", "crème", "creme", "kvarg"]),
    ("Kött & fisk", ["färs", "kött", "kyckling", "fläsk", "korv", "bacon", "lax", "fisk", "torsk",
                     "räkor", "skinka", "filé"]),
    ("Skafferi", ["pasta", "spaghetti", "ris", "mjöl", "socker", "salt", "peppar", "krossade",
                  "buljong", "olja", "vinäger", "bönor", "linser", "nudlar", "havregryn", "müsli",
                  "kaffe", "te", "lasagneplattor", "kokosmjölk", "currypasta", "tomatpuré",
                  "kryddor", "ketchup", "senap", "sylt"]),
    ("Frukt & grönt", ["banan", "äpple", "äpplen", "päron", "apelsin", "citron", "lime", "lök",
                       "vitlök", "potatis", "morot", "morötter", "tomat", "gurka", "sallad", "paprika",
                       "broccoli", "spenat", "avokado", "druvor", "persilja", "dill", "ingefära",
                       "zucchini", "champinjon", "purjo"]),
    ("Bröd", ["bröd", "limpa", "fralla", "frallor", "tortilla", "tacoskal", "knäcke"]),
    ("Hushåll", ["toapapper", "hushållspapper", "diskmedel", "tvättmedel", "tvål", "schampo",
                 "blöjor", "soppåsar", "folie"]),
]

UNITS = r"(?:kg|g|hg|l|dl|cl|ml|msk|tsk|krm|st|paket|pkt|burk|burkar|förp|påse|påsar|klyftor?|knippe)"
_QTY = re.compile(rf"^\s*(\d+(?:[.,]\d+)?(?:\s*{UNITS}\b)?)\s+(.+)$", re.IGNORECASE)


def categorize(name: str) -> str:
    words = re.findall(r"\w+", name.lower())
    for category, keywords in CATEGORIES:
        for kw in keywords:
            if any(w == kw or (len(kw) >= 4 and kw in w) for w in words):
                return category
    return "Övrigt"


def split_quantity(text: str) -> tuple[str, str]:
    m = _QTY.match(text)
    if not m:
        return "", text.strip()
    return m.group(1).strip(), m.group(2).strip()


# A comma separates items unless it is a decimal comma between two digits ("1,5 dl grädde").
_ITEM_SEP = re.compile(r"(?<!\d),|,(?!\d)")


def split_items(text: str) -> list[str]:
    return [p.strip() for p in _ITEM_SEP.split(text) if p.strip()]


def ingredient_key(dek: bytes, day: str, recipe_id: int, ingredient: str) -> str:
    """Remembers that a planned recipe's ingredient was put on the list. Built from the ingredient's
    text (case and extra spaces ignored), not its position, so editing the recipe keeps it right.
    The key is stored unencrypted (unique index), so the text goes through an HMAC with the
    household key and cannot be read or guessed from the database."""
    norm = " ".join(ingredient.lower().split())
    digest = hmac.new(dek, norm.encode(), hashlib.sha256).hexdigest()[:32]
    return f"meal2:{day}:{recipe_id}:{digest}"
