# Familjeliv 🏡

En gemensam tavla för familjens vardag: veckans middagar, recept och recepttips, inköpslistan,
en egen familjekalender, anteckningar, idéer och meddelanden – med inloggning och data per hushåll.
Färgsättningen kommer från HealthChats "Athletic"-tema (mörk utomhusbakgrund, glaskort,
blå→violett gradient).

## Hushåll och inloggning

- **Skapa hushåll** – den som skapar hushållet blir administratör och får en inbjudningskod
  (t.ex. `C22Z-YSUPBH82WN`) och en länk.
- **Gå med** – övriga i familjen skapar sin egen inloggning med koden/länken och kopplas till hushållet.
- Administratören kan byta hushållets namn, ta fram en ny kod (den gamla slutar fungera), lägga till
  medlemmar direkt, göra medlemmar till administratörer och ta bort medlemmar.

## Kryptering

All hushållsdata krypteras så att bara hushållets medlemmar kan läsa den (kuvertkryptering,
samma modell som HealthChat):

- Varje hushåll har en egen slumpad **datanyckel**. Allt innehåll – recept, middagar, inköpslista,
  händelser, anteckningar, meddelanden, medlemmarnas namn och hushållets namn – krypteras med den
  (AES-256-GCM).
- Datanyckeln lagras aldrig i klartext, bara inlåst: med varje medlems **lösenord** (Argon2id),
  med den hemliga delen av **inbjudningskoden** (Argon2id), och under en inloggning med
  **sessionscookien** (servern sparar bara en hash av cookien). En kopia av databasen räcker
  alltså inte för att läsa något.
- Det som *inte* krypteras: e-postadresser (behövs för att hitta kontot vid inloggning), datum,
  tider, upprepningsregler och avbockningar (behövs för att söka i kalendern), samt recept som
  medvetet delats i den gemensamma **receptbanken**.
- **Byt lösenord** under *Hushåll → Ditt konto*; då loggas alla andra enheter ut. Där finns också
  *Logga ut från alla enheter* (t.ex. efter en borttappad telefon). Utgångna sessioner raderas.
- **Glömt lösenord kan inte återställas** – då går nyckeln inte att låsa upp. En administratör kan
  i stället lägga till personen igen. När en medlem tas bort raderas dennes inlåsta nyckel och
  inbjudningskoden byts, så att personen inte kan gå med igen. Bara administratörer ser koden.
  Hushållsnyckeln byts inte: den som en gång varit medlem skulle i teorin kunna läsa en läckt
  kopia av databasen.
- **Inbjudningslänken** har koden efter `#` (`/login#kod=...`). Den delen skickas aldrig till
  servern och hamnar därför inte i serverns loggar. Äldre länkar med `?kod=` fungerar fortfarande,
  men har kunnat hamna i loggar – har ni delat en sådan, tryck *Ny kod* under *Hushåll*.
- **Begränsade försök:** högst 5 misslyckade inloggningar per e-postadress och IP-adress på 5
  minuter, 50 misslyckade per e-postadress och timme och 20 försök per IP-adress och minut. Lyckade
  inloggningar räknas inte, så ingen kan låsa ute en familjemedlem från en annan adress. Högst 10
  registreringar per IP-adress på 10 minuter, 5 lösenordsbyten per kvart (5 fel nuvarande lösenord
  i rad loggar ut alla enheter) och 10 nya medlemmar per timme (sedan svar 429). Högst fyra
  Argon2id-beräkningar körs samtidigt; den som väntar mer än 10 sekunder får 503.
- **Storleksgräns:** en förfrågan får vara högst 1 MiB, även utan `Content-Length` (chunked).
  Sätt gärna samma gräns i den omvända proxyn (`client_max_body_size 1m;` i nginx).
  Förfrågningar större än 1 MB avvisas. Bakom en omvänd proxy: starta uvicorn med
  `--proxy-headers --forwarded-allow-ips=<proxyns adress>` så att begränsningen gäller besökarens
  IP-adress och inte proxyns.
- Databaser skapade före krypteringen kan inte uppgraderas: radera `data/familjeliv.db` och skapa
  hushållet på nytt.

## Funktioner

- **Översikt** – dagens datum, veckonummer, nedräkning till nästa högtid, ikvällens middag,
  **väder** (nu + tre dagar) och **elpris** (nu, dagens spann och billigaste timme kvar), dagens
  händelser, veckans middagar och kommande veckan.
- **Väder och elpris** – en administratör väljer ort och elområde (SE1–SE4) under *Hushåll*; orten
  sparas krypterad. Väder från [Open-Meteo](https://open-meteo.com) (samma källa som HealthChat),
  elpris från [elprisetjustnu.se](https://www.elprisetjustnu.se) (spotpris inkl. 25 % moms, utan
  nätavgift och påslag). Båda är gratis utan API-nyckel; svaren cachas 15 resp. 30 minuter.
  Servern behöver nå `api.open-meteo.com`, `geocoding-api.open-meteo.com` och `www.elprisetjustnu.se`.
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
FAMILJELIV_SECURE_COOKIES=0 python -m app
```

Öppna http://localhost:8765, välj **Skapa ett hushåll** och lägg sedan till resten av familjen
under *Användare*. (`FAMILJELIV_SECURE_COOKIES=0` behövs bara lokalt över vanlig http.)

Under utveckling, med omstart vid ändringar och API-dokumentationen på `/docs`:

```bash
FAMILJELIV_SECURE_COOKIES=0 FAMILJELIV_API_DOCS=1 uvicorn app.main:create_app --factory --reload --port 8765
```

Inställningar (miljövariabler):

| Variabel | Standard | Betydelse |
|---|---|---|
| `FAMILJELIV_PORT` | `8765` | Port som `python -m app` lyssnar på |
| `FAMILJELIV_HOST` | `127.0.0.1` | Adress som `python -m app` lyssnar på (`0.0.0.0` för hela nätverket) |
| `FAMILJELIV_DB` | `data/familjeliv.db` | Sökväg till SQLite-databasen |
| `FAMILJELIV_SECURE_COOKIES` | `1` | Sessionscookien är `Secure` (med `__Host-`-prefix) och HSTS skickas. Sätt `0` för vanlig http lokalt |
| `FAMILJELIV_API_DOCS` | `0` | Sätt `1` för att visa API-dokumentationen på `/docs` |

## Tester (TDD)

```bash
pytest --cov
node --test static/lib/*.test.js
```

Projektet skrivs test-först – se [document/TDD.md](document/TDD.md) och [CLAUDE.md](CLAUDE.md).

## Teknik

FastAPI · SQLite (stdlib `sqlite3`, migreringar i `app/db.py`) · Argon2id-hashade lösenord ·
AES-256-GCM-krypterad hushållsdata · httpx för väder/elpris · serversessioner i httpOnly-cookie · ramverksfri HTML/CSS/JS.
