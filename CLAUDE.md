## Testdriven utveckling (obligatoriskt)

Projektet arbetar test-först. Hela guiden: document/TDD.md.

- Ingen produktionskod utan ett test som först har misslyckats. Ett litet test för ett beteende → se det bli rött av rätt anledning → minsta kod som gör det grönt → refaktorera medan allt är grönt.
- Buggfixar börjar med ett test som återskapar buggen (beskriv buggen i testets docstring).
- När beteende medvetet ändras uppdateras de gamla testerna i samma commit, med en förklaring. Sviten får aldrig lämnas röd.
- Python: `tests/test_*.py`, kör med `pytest` (inget nätverk). Frontendlogik: rena funktioner i `static/lib/*.js` med `static/lib/*.test.js`, kör med `node --test static/lib/*.test.js`.
- Innan arbete kallas klart: kör hela sviten (`pytest --cov` och `node --test static/lib/*.test.js`) och rapportera varje fel med namn.
- CI har ett golv för testtäckning (`fail_under` i pyproject.toml, får bara höjas) och en TDD-vakt (`scripts/check_tests_accompany_changes.py`): en ändring av produktionskod måste också ändra ett test.

## Arkitektur

- `app/` – FastAPI. `main.py` (app-fabrik), `db.py` (SQLite + migreringar, trådsäker), `auth.py` (Argon2id + sessioner), `routers/` (ett API per område), rena hjälpmoduler (`recurrence.py`, `shopping_logic.py`, `dates.py`, `catalog.py`).
- All data är knuten till ett hushåll (`household_id`). Varje endpoint filtrerar på inloggad användares hushåll – skriv ett isoleringstest för nya tabeller.
- Allt innehåll krypteras med hushållets nyckel: `user["dek"]` från `current_user`, `crypto.enc`/`crypto.dec`. Lägg nya textfält i `tests/test_encryption.py` (de får inte synas i databasen). Bara sådant som måste sökas/sorteras i SQL (datum, tider, flaggor) och delade receptbanksrecept lagras okrypterat. `dek` får aldrig skickas till webbläsaren.
- Nyckelhantering: `app/crypto.py` (AES-GCM, Argon2id, HKDF) och `app/keys.py` (lösenord, inbjudningskod).
- Ny tabell/kolumn = ny post sist i `MIGRATIONS` i `app/db.py`. Ändra aldrig en befintlig migrering.
- `static/` – ramverksfri frontend. All användartext går genom `esc()` innan den hamnar i `innerHTML`.
