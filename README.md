# Guess I Do (`guessido.com`)

Önkiszolgáló, magyar + angol nyelvű esküvői tippjáték platform ingyenes játékzsetonokkal, QR-kódos vendégbelépéssel, mobil bíró móddal, élő kivetítő nézettel és 90 kérdéses esküvői bankkal.

## Mi van már készen az MVP-ben

- **Multi-tenant architektúra** (`migrations/001_init.sql`): minden adat `event_id`-hoz kötött, `token_ledger` könyvelési naplóval és 90 napos GDPR törlő szkripttel (`scripts/purge_expired_events.py`).
- **Önkiszolgáló Pár felület & 4 lépéses varázsló:**
  1. Alapadatok és esküvői menetrend (automatikus kérdés-határidőkkel)
  2. **90 kérdéses kétnyelvű (HU/EN) kérdésbank** (`data/question_bank.json`) 9 kategóriával, 1 kattintásos „Ajánlott 12 kérdés” előválasztással + saját kérdésekkel
  3. 4 kész esküvői színséma (`terracotta`, `botanical`, `classic`, `midnight`), borítókép feltöltés, játékbeállítások
  4. Próbamód (belépés vendégként + 1 kattintásos nullázás), nyomtatható **A6 asztali kártya PDF** & **A4 poszter PDF**, bíró és kivetítő linkek, iframe beágyazó kód
- **Egyszerű, mindenki számára érthető játékmechanika:**
  - Fix zsetonkeret az estére (alapból a kérdések számának `1,5×`-ese)
  - Kérdésenként **1, 2 vagy 3 zseton** választható egy koppintással, zárásig szabadon módosítható vagy visszavehető
  - 3 átlátható nehézségi szint: `★` (1 pt/zseton), `★★` (2 pt/zseton), `★★★` (3 pt/zseton · Jackpot)
  - Személyválasztós tippek (kurált névsorral VAGY QR-ral belépett dinamikus vendéglistával)
  - Tipp-felfedés lezárás után („Ki mire tippelt?”) és kattintható **Sztori-ranglista** játékosonkénti pontbontással
  - Érvénytelenítés (void — felszabadítja a zsetonokat) és kiértékelés visszavonása (undo)
- **QR vendégfelület (HU + EN):** név megadásával belépés letöltés nélkül, 6 karakteres visszatérési kód más telefonhoz, dupla küldés elleni idempotencia gyenge térerőhöz.
- **Mobil Bíró mód (`/biro/<token>`):** opcionális PIN-nel, 1 kattintásos lezárás / +15 perc / kiértékelés / visszavonás.
- **Teljes képernyős 16:9 Kivetítő nézet (`/kivetito/<token>`):** élő SSE stream + polling fallback, Top 10 ranglista, nyitott kérdések arány-sávval, animált eredmény-bejelentő overlay, sarok QR-kód.
- **Esküvő utáni összefoglaló (`/e/<slug>/osszefoglalo`):** dobogó, díjak, letölthető 9:16 Instagram Story és 16:9 OG PNG kártya.
- **Beágyazható iframe modul (`/embed/<slug>`)** + **Regisztráció nélküli élő demó (`/demo`)** + **Partner fiók** (vőfélyeknek/DJ-knek saját kuponkóddal és 20% jutalékkövetéssel).

## Indítás helyben (Dockerrel)

```bash
cp .env.example .env
# (opcionálisan cseréld ki a SECRET_KEY és POSTGRES_PASSWORD értékeket)
docker compose up -d --build
```

Megnyitás:
- **Landing oldal:** `http://127.0.0.1:8020/`
- **Élő demó esküvő (regisztráció nélkül):** `http://127.0.0.1:8020/demo`
- **Demó Kivetítő:** `http://127.0.0.1:8020/kivetito/demo-kivetito-2027`
- **Demó Bíró mód:** `http://127.0.0.1:8020/biro/demo-biro-2027`

## Tesztek és 200 fős terhelésteszt

```bash
# Gyors unit + kérdésbank + i18n + sablon + Story-kártya tesztek (DB nélkül is fut!)
make test

# Teljes tesztek konténerben (Postgres integrációval)
make test-docker

# 200 párhuzamos vendég szimulálása
make loadtest
```

## Dokumentáció

- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Éles üzemeltetés: Hetzner, Caddy, Cloudflare, automatikus deploy, teendők
- [AGENTS.md](AGENTS.md) — Útmutató AI kódoló agenteknek
- [docs/roadmap.md](docs/roadmap.md) — Termék roadmap és a 13 üzleti döntés
- [docs/architecture.md](docs/architecture.md) — Technikai architektúra és stack-indoklás
- [docs/schema.sql](docs/schema.sql) — Teljes multi-tenant PostgreSQL adatbázis-séma
