# Testdriven utveckling (TDD) i Familjeliv

All ny kod, varje buggfix och varje beteendeändring görs test-först – för människor och AI-agenter lika.

## Järnlagen

> Ingen produktionskod utan ett test som först har misslyckats.

## Cykeln: röd → grön → refaktorera

1. **Röd** – skriv *ett* litet test för *ett* beteende. Namnet beskriver beteendet
   (`test_weekly_event_appears_every_week`, inte `test_events2`).
2. **Verifiera röd** – kör testet och se det falla av *rätt* anledning (funktionen saknas eller gör fel).
3. **Grön** – skriv den enklaste koden som får testet att gå igenom.
4. **Verifiera grön** – kör testfilen och sedan hela sviten.
5. **Refaktorera** – städa medan allt är grönt. Inget nytt beteende.

## Buggar

En bugg rättas aldrig utan ett test som återskapar den. Exempel: `tests/test_concurrency.py`
återskapar kraschen när flera anrop samtidigt delade en SQLite-anslutning.

## Var testerna bor

| Vad | Var | Kör |
|---|---|---|
| API och domänlogik | `tests/test_*.py` | `pytest` |
| Ren frontendlogik (datum, snabbsortering) | `static/lib/*.test.js` | `node --test static/lib/*.test.js` |

Logik i frontend som går att testa ska ligga som rena funktioner i `static/lib/` – inte inne i `static/js/app.js`.

## Fixturer

`tests/conftest.py` ger `client` (FastAPI TestClient mot en tom databas i en temporär mapp) och
`user` (en registrerad och inloggad användare).
