# AGENTS.md — Guess I Do (guessido.com)

Útmutató AI kódoló agenteknek (Claude Code, Codex, Cursor stb.) és új fejlesztőknek.
Termékleírás és helyi indítás: [README.md](README.md). Éles üzemeltetés: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Projekt röviden

Magyar + angol nyelvű, önkiszolgáló esküvői tippjáték platform (multi-tenant SaaS).
Stack: Python 3.13, Flask, gunicorn, PostgreSQL 16, Jinja sablonok, vanilla JS, Docker Compose.
Élesben: https://guessido.com — Hetzner VPS, Caddy, Cloudflare mögött.

## Kódstruktúra

- `app/routes/` — Flask blueprintek: `guest.py` (QR vendégfelület), `couple.py` (szervezői felület, belépés, csomagvásárlás), `judge.py` (Bíró mód), `projector.py` (Kivetítő + SSE), `embed.py`, `marketing.py`
- `app/game/` — játéklogika (fix szorzó, pool, cashout, kiértékelés)
- `app/services/` — `auth.py`, `billing.py`, `mailer.py`, `pdf_cards.py`, `i18n.py`
- `app/i18n/`, `app/templates/`, `app/static/` — fordítások, sablonok, statikus fájlok
- `data/question_bank.json` — 90 kétnyelvű kérdés
- `migrations/` — SQL migrációk; `docs/schema.sql` — teljes séma
- `scripts/` — `deploy.sh`, `backup.sh`, `purge_expired_events.py`
- `deploy/Caddyfile.platform` — a szerver Caddy konfigurációjának forrása

## Parancsok

```bash
make test           # unit + kérdésbank + i18n + sablon tesztek (DB nélkül is fut)
make test-docker    # teljes tesztek a konténerben, Postgres integrációval
make up / make logs # helyi Docker stack (http://127.0.0.1:8020)
node --check app/static/js/app.js
```

Változtatás után legalább `make test` fusson le zölden.

## Deploy — fontos szabályok

- **A `main` ágra pusholt minden commit automatikusan élesbe megy** (GitHub Actions → SSH → `git pull --ff-only && ./scripts/deploy.sh`). Csak tesztelt kódot pusholj `main`-re.
- A szerveren a munkakönyvtárat ne módosítsd kézzel, mert a `git pull --ff-only` elhasal.
- A Caddy `flush_interval -1` beállítását ne vedd ki: enélkül a Kivetítő SSE streamje pufferelődik.
- Új környezeti változónál frissítsd a `.env.example`-t, és jelezd, hogy a szerver `.env`-jébe is fel kell venni (azt nem a deploy kezeli).
- Részletek, szerverfelépítés, Cloudflare és teendőlista: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Biztonság és adatvédelem

- A repó **publikus**. Soha ne commitolj `.env`-et, kulcsot, jelszót, szerver IP-t vagy személyes adatot.
- Privát üzemeltetési adatok: helyben a gitignore-olt `.local/` mappában.
- `MAIL_PROVIDER=console` és `BILLING_PROVIDER=manual` csak fejlesztéshez való: az előbbi a belépési oldalon megjeleníti a magic linket, az utóbbi fizetés nélkül aktiválja a csomagot. Élesben ezeket le kell cserélni (lásd a teendőket a DEPLOYMENT.md-ben).

## Szóhasználat (jogi okból kötelező)

A felületen a termék **játék / tipp / jóslat / kvíz**, nem szerencsejáték. Kerülendő: „fogadás”, „Tippmix”, „Fogadásaim”, „szorzó” marketing szövegben, valódi pénz utalása. A zsetonok ingyenes játékzsetonok. Erre teszt is figyel.

## Nyelv

A felhasználói szövegek magyarul és angolul is kellenek (`t(...)` kulcsok mindkét nyelvi fájlban). A kódkommentek és commit üzenetek lehetnek magyarul vagy angolul.
