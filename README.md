# Familjeliv 🏡

En gemensam tavla för familjens vardag: veckans middagar, recept och recepttips, inköpslistan,
en egen familjekalender, anteckningar, idéer och meddelanden – med inloggning och data per hushåll.
Färgsättningen kommer från HealthChats "Athletic"-tema (mörk utomhusbakgrund, glaskort,
blå→violett gradient).

## Funktioner

- **Översikt** – dagens datum, veckonummer, nedräkning till nästa högtid, ikvällens middag,
  dagens händelser, veckans middagar och kommande veckan.
- **Skriv vad som helst – jag sorterar det** – fritext delas upp i förslag som du bekräftar:
  - `Glögg och pepparkakor till jul` → två varor på inköpslistan
  - `middag fredag: tacos` → middag på fredag
  - `Sickan dyk tisdag 18`, `Lucia 13/12 kl 10`, `möte imorgon 09:30` → kalenderhändelse
  - `@Tobbe kolla däcken` → meddelande till Tobbe
  - `idé: hylla i garaget` → idé, `anteckning: …` → anteckning
- **Kalender** – månads- och veckovy, återkommande händelser (dag/vecka/varannan vecka/månad/år),
  "ta bort bara detta tillfälle", flerdagarshändelser, sluttid, plats och färg per familjemedlem.
- **Middagar & recept** – planera veckan, egna recept, recepttips (egna rätter ni inte ätit på tre
  veckor först, sedan recept från receptbanken) och "lägg veckans ingredienser på listan".
- **Receptbank** – en gemensam receptdatabas som alla användare, i alla hushåll, kan söka i
  (namn, ingrediens, tagg). Bocka i *Dela i receptbanken* på ett recept för att dela det; bara ert
  hushåll kan ändra eller ta bort det. Andra sparar en egen kopia (som de fritt kan ändra) och kan
  planera den direkt till en middag. Banken startar med 15 klassiska svenska vardagsrätter.
- **Handla** – inköpslista grupperad efter butiksavdelning, mängd tolkas (`2 kg potatis`), avbockning.
- **Anteckningar, Projekt & idéer, Meddelanden, Användare** (lägg till familjemedlemmar).

## Kom igång

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload
```

Öppna http://localhost:8000, välj **Skapa ett hushåll** och lägg sedan till resten av familjen
under *Användare*.

Inställningar (miljövariabler):

| Variabel | Standard | Betydelse |
|---|---|---|
| `FAMILJELIV_DB` | `data/familjeliv.db` | Sökväg till SQLite-databasen |
| `FAMILJELIV_SECURE_COOKIES` | `0` | Sätt `1` bakom HTTPS |

## Tester (TDD)

```bash
pytest --cov
node --test static/lib/*.test.js
```

Projektet skrivs test-först – se [document/TDD.md](document/TDD.md) och [CLAUDE.md](CLAUDE.md).

## Teknik

FastAPI · SQLite (stdlib `sqlite3`, migreringar i `app/db.py`) · Argon2id-hashade lösenord ·
serversessioner i httpOnly-cookie · ramverksfri HTML/CSS/JS.
