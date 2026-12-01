# Esküvői Tippjáték Platform – Technikai Architektúra és Terv

> **Állapot:** Tervezési fázis (még stack-választás előtt)  
> **Forrásalap:** `eskuvoinemfuggoseg` (`logic.py`, `app.py`, `wedding-theme.css`) + [roadmap.md](./roadmap.md)  
> **Munkakönyvtár:** `platform/` (teljesen független, később egyetlen `mv` + `git init` lépéssel új repóba költöztethető)

---

## 1. Termék- és rendszerkép

A rendszer egy **több-esküvős (multi-tenant) webes platform**, ahol jegyespárok önkiszolgáló módon létrehozzák az esküvői játékukat, a vendégek pedig **app-letöltés és regisztráció nélkül**, QR-kóddal csatlakozva játszanak ingyenes játékzsetonokkal.

### Szereplők és felületek

| Szereplő | Belépés módja | Fő útvonalak | Mit csinál |
| --- | --- | --- | --- |
| **Látogató** | Nyilvános | `/`, `/demo`, `/partnerek`, `/arak` | Megismeri a terméket, regisztráció nélkül kipróbálja az élő demó esküvőt |
| **Pár (Szervező)** | E-mail + jelszó / Magic Link / Google OAuth | `/app/`, `/app/uj`, `/app/e/<slug>/*` | Varázslóval beállítja az esküvőt, kérdéseket választ, testreszab, PDF QR-kártyát nyomtat, fizet, próbálja vendégként |
| **Vendég** | QR-kód / link → csak név megadása (+ visszaállító kód) | `/e/<slug>`, `/e/<slug>/tippjeim`, `/e/<slug>/ranglista` | Tippeket tesz (fix / közösségi), közösségi tippet indít, cashoutol / visszavon, ranglistát néz (HU/EN) |
| **Bíró (Tanú / Vőfély)** | Egyedi titkos link + opcionális 4–6 jegyű PIN | `/biro/<token>` | Telefonról 1 kattintással lezár, eredményt rögzít, visszavon vagy érvénytelenít |
| **Kivetítő / TV** | Olvasási tokenes teljes képernyős link | `/kivetito/<token>` | Projektorra optimalizált élő ranglista, nyitott kérdések, friss kiértékelési animáció, sarok QR-kód |
| **Beágyazott modul** | Iframe-barát útvonal | `/embed/<slug>` | Bármely külső esküvői weboldalba (Wix, WordPress, Canva) 1 sor `<iframe>`-mel betehető |
| **Esküvő utáni összefoglaló** | Publikus vagy linkkel megosztható | `/e/<slug>/osszefoglalo` | Dobogó, statisztikák, legjobb/legőrültebb tippek, megosztható OG/Story kép, vírus-lábléc |
| **Partner (Vőfély / DJ)** | Szervezői fiók `partner` státusszal | `/app/partner` | Saját bemutató esküvő, egyedi kuponkód, hivatkozott vásárlások és jutalék követése |

### Jog- és hirdetésbiztos szóhasználat (kötelező szótár)

A meglévő kódban még több helyen „fogadás” szerepel (`Fogadásaim`, `Fogadás lezárása`, `Fogadás elküldése`). A Meta/Google hirdetési irányelvei és a magyar szerencsejáték-jog miatt a teljes új felületen és kódban egységes, játékos terminológiát vezetünk be:

| Régi kifejezés | Új kifejezés (HU) | Új kifejezés (EN) |
| --- | --- | --- |
| Fogadás / Fogadásaim | **Tipp / Tippjeim** (vagy **Jóslat**) | **Prediction / My Picks** |
| Fogadás elküldése | **Tipp beküldése** | **Lock in pick** |
| Fogadás lezárása | **Tippelés lezárása** | **Predictions close** |
| Nyeremény | **Várható zseton / Pontszám** | **Estimated tokens** |
| Tét | **Zseton / Feltett zseton** | **Tokens** |
| Tippmix | *(új, saját márkanév — Roadmap #2)* | *(same brand)* |

> A rendszerben **soha** nincs valódi pénzes zsetonvásárlás, kifizetés vagy alkalmazáson belüli nyereménykezelés — kizárólag a pár fizet szoftver-hozzáférésért (egyszeri eseménycsomag).

---

## 2. Technológiai stack összehasonlítás és javaslat (Roadmap #9)

A döntést az alábbi valós szempontok alapján érdemes meghozni: **szóló fejlesztői sebesség** (2027. februári céldátum!), **gyenge térerejű esküvői termekben való megbízhatóság**, **alacsony fix üzemeltetési költség** (szezonális piac), és **a meglévő tesztelt kód újrahasznosítása**.

| Szempont | **A opció: Python + Flask + HTMX/SSE + PostgreSQL** *(Javasolt)* | **B opció: Next.js (App Router, TS) + Drizzle/Prisma + PostgreSQL** | **C opció: FastAPI (Python) + React/Next.js (TS) + PostgreSQL** |
| --- | --- | --- | --- |
| **Meglévő kód újrahasznosítása** | **~85%** — `logic.py`, SQL-minták, tesztek, `wedding-theme.css`, Docker/Hetzner/Caddy setup egy az egyben jön | **~20%** — `logic.py` teljes átírása TS-be (vigyázva a `Decimal` kerekítésekre!), sablonok újraírása Reactbe | **~50%** — `logic.py` marad, de a teljes frontend és API réteg nulláról épül |
| **Fejlesztési sebesség MVP-ig** | **Leggyorsabb (3–5 hét)** — 1 nyelv, nincs külön API + kliens állapot-szinkron | Közepes (5–8 hét) — erős UI ökoszisztéma (`shadcn/ui`), de dupla logika/átírás | Leglassabb (7–10 hét) — két külön kódalap, CORS, típus-szinkron |
| **Teljesítmény gyenge mobilneten** | **Kiváló** — kis HTML-válaszok (<15 KB), nincs 300 KB+ JS bundle, azonnali első betöltés | Jó, de nagyobb JS hidratációs csomag gyenge 3G/Edge-en | Közepes — SPA betöltési overhead |
| **Komplex UI (varázsló, kivetítő)** | **HTMX + Alpine.js** (vagy kicsi Vanilla JS) + **SSE** kivetítőhöz bőven elég, nagyon tiszta | **Kiváló** — nagyon gördülékeny kliensoldali varázsló és animációk | Kiváló, de túlbonyolított egy egyszemélyes MVP-hez |
| **PDF QR-kártya & OG kép** | **WeasyPrint / ReportLab + Pillow** natívan Pythonban (nagyon egyszerű) | Playwright/Puppeteer vagy `@vercel/og` (extra memória vagy Vercel-függés) | Natív Pythonban jó, de két runtime kell |
| **Üzemeltetés és havi költség** | **~5–8 €/hó** a meglévő Hetzner VPS-en (Docker + Caddy, már bevált!) | Vercel + Neon/Supabase (ingyenes sáv → 20–45 $/hó amint nő) vagy saját VPS | 2 konténer + nagyobb RAM a VPS-en |
| **Későbbi bővíthetőség (3. fázis)** | Nagyon jó; tiszta JSON API végpontok bármikor adhatók mellé, ha később kell | Kiváló, ha később frontend csapat csatlakozik | Jó nagy csapatnak, szólóban túlméretezett |

### Összegzett ajánlás

- **Válaszd az A opciót (Flask + Blueprints + PostgreSQL + HTMX/Alpine + SSE)**, ha a legfontosabb a **2027. februári élesítés**, az **alacsony költség** a meglévő Hetzner VPS-en, és a `logic.py` (fix, pool, cashout, remainder-megőrző elosztás) kockázatmentes újrahasznosítása. A kivetítő élő frissítése Server-Sent Events-szel (`text/event-stream`) + polling fallbackkel megoldható Redis nélkül is (PostgreSQL `LISTEN/NOTIFY` vagy könnyű 5 mp-es JSON polling).
- **Válaszd a B opciót (Next.js + TypeScript + Postgres)**, ha hosszú távon kifejezetten TypeScript/React alapú SaaS-t szeretnél építeni (pl. drag-and-drop esküvői weboldal-építővel a 3. fázisban), és szívesebben fejlesztesz TS-ben, mint Python/Jinja-ban.
- A **C opciót** szóló MVP-hez nem javaslom, mert feleslegesen duplázza a karbantartási terhet.

> **Fontos:** Az alábbi adatbázis-séma (`schema.sql`), a 90 kérdéses bank (`question_bank.json`) és az üzleti folyamatok **stack-függetlenek** — mind az A, mind a B opcióval azonnal használhatók.

---

## 3. Játékmechanika és új SaaS kihívások megoldása

Minden meglévő mechanika **alapból aktív** marad (A3 döntés alapján):

1. **Fix szorzós tippek (`fixed`):** beküldéskor rögzített decimális szorzó (`1.01–100.00`), kifizetés `floor(stake × odds)`.
2. **Közösségi alap / Pool tippek (`pool`):** dinamikus becsült szorzó `total_pool / side_pool`, nyertesek a teljes alapot arányosan osztják fel maradék-vesztés nélkül (`pool_payouts` largest-remainder algoritmus), 0 nyertes esetén teljes visszatérítés.
3. **Közösségi vendég-tippek:** vendégek is indíthatnak Igen/Nem pool tippet kezdőtéttel (eseményenként kikapcsolható opcióval, alapból BE).
4. **2 perces visszavonás + Cashout:** nyitott tippnél 2 percen belül teljes visszavonás; azután (és zárás előtt) dinamikus cashout (`85% × placed_odds / current_odds`, `5%–85%` sávban).
5. **Érvénytelenítés (`void`) és eredmény-visszavonás (`undo`):** teljes visszatérítés vagy kifizetések pontos visszagörgetése, tranzakciós könyvelési naplóval.

### 3 kritikus újítás a jelenlegi appból a SaaS-ba lépéskor

#### A) „Vendég neve” (személyválasztós) kérdések előzetes vendéglista nélkül
A jelenlegi `admin.html` az előre felvett `users` táblából építi a személyválasztós kérdés kimeneteleit. Egy **QR-kódos önregisztrációs** esküvőn viszont a vendégek csak a helyszínen csatlakoznak!
- **Megoldás:** Kétféle személyválasztós mód a varázslóban:
  1. **Kurált névsor (ajánlott fix és pool módban is):** a pár beír 4–12 jelöltet (pl. tanúk, koszorúslányok, szülők, „Más vendég”), ezekből lesznek az `outcomes` sorok (gyors, vicces, nem lesz 140 soros a legördülő).
  2. **Dinamikus vendéglista (csak `pool` módban):** minden QR-ral belépett vendég automatikusan választható jelöltként jelenik meg (vagy a pár bepipálhatja kik kerüljenek bele), így nem kell előre mindenkit szorzózni.

#### B) Határidők egyszerű beállítása (esküvői idővonal)
Ha egy pár 15 kérdést választ a bankból, kényelmetlen 15-ször külön dátumot és órát bepötyögni.
- **Megoldás:** A varázsló 1. lépésében a pár megadhat opcionális **menetrend-időpontokat** (`ceremony_at`, `dinner_at`, `speeches_at`, `first_dance_at`, `cake_at`, `midnight_dance_at`). Minden kérdésbank-sablonhoz tartozik egy `suggested_close_phase` — a rendszer automatikusan kitölti a zárási időket, amit a pár kérdésenként felülírhat, a bíró pedig élőben is lezárhat/kinyithat 1 érintéssel.

#### C) Gyenge térerő / 200 egyidejű vendég (terem-állóság)
- **Idempotencia kulcs** (`client_request_id` UUID) minden tipp-beküldésen: ha a vendég gyenge Wi-Fin kétszer koppint a „Tipp beküldése” gombra, nem von le kétszer zsetont.
- **Pesszimista sorzár (`SELECT ... FOR UPDATE`)** a játékos egyenlegén és a predikció során minden tét-elhelyezésnél, cashoutnál és kiértékelésnél — nulla race condition.
- **Kivetítő nézet:** SSE (`EventSource`) alapú, automatikus újracsatlakozással + 5–10 mp-es polling fallbackkel, könnyű JSON payloaddal (`ETag` / `version` mezővel), hogy 500 ms alatt frissüljön és ne terhelje a szervert.

---

## 4. Hitelesítés, szerepkörök és biztonság

### 4.1 Pár / Szervező (`organizers`)
- E-mail + jelszó (Argon2id/scrypt) **ÉS** jelszó nélküli **e-mail Magic Link** + **Google OAuth** (Authlib / NextAuth).
- Egy szervező több eseményt is birtokolhat (hasznos a saját teszt-esküvőhöz és a partnerek/vőfélyek bemutató fiókjához is!).

### 4.2 Vendég QR-belépés (`players`)
1. Vendég beszkenneli az asztali QR-kódot → `/e/<slug>` (ha angolul akarja: 1 gombos HU/EN váltó a fejlécben).
2. Beírja a nevét (pl. „Kovács Peti” — névütközésnél barátságos jelzés vagy „Te vagy már bent? Add meg a 4 jegyű kódod”).
3. A rendszer létrehozza a `players` rekordot az esemény `starting_balance` egyenlegével, beállít egy `HttpOnly`, 30 napos aláírt sütit **ÉS** ad egy **6 karakteres visszatérési kódot** (pl. `K7M-4P2`) + másolható **visszatérési linket** (`/e/<slug>/vissza/<recovery_token>`), ha lemerül a telefon vagy böngészőt vált.
4. **Próbamód (`preview`):** a pár 1 kattintással beléphet saját eseményébe vendégként (megjelölve `is_demo_player = true`), majd 1 kattintással nullázhatja a próbaadatokat élesítés előtt.

### 4.3 Bíró mód (`event_access_tokens`, `role = 'judge'`)
- A pár generálhat 1 vagy több bírói linket (pl. „Tanú – Gábor”, „Vőfély”), opcionális 4 jegyű PIN-kóddal.
- Jelszó és fiók nélkül nyitható meg telefonon (`/biro/<token>`).
- Mobilra tervezett, nagy gombos felület:
  - Nyitott tippek: **[Lezárás most]** / **[+15 perc]**
  - Lezárt tippek: kimenetel kiválasztása → **[Eredmény rögzítése és kifizetés]** (1 megerősítéssel)
  - Kiértékelt tippek: **[Visszavonás]** (ha elütötte)
  - Közösségi vendég-tippek moderálása (ha illetlen kérdést írt valaki: **[Törlés + visszatérítés]**).

### 4.4 Kivetítő mód (`event_access_tokens`, `role = 'projector'`)
- Teljes képernyős, magas kontrasztú, 16:9 TV/projektor elrendezés (3–10 méterről olvasható betűméretek, `tabular-nums`):
  - **Bal oldal:** Élő Top 10 ranglista (helyezésváltozás nyilakkal, arany/ezüst/bronz kiemeléssel).
  - **Jobb oldal:** Épp nyitott/hamarosan záródó tippek közösségi arány-sávval **VAGY** frissen kiértékelt eredmény animált bejelentő kártyája (pl. 15 másodpercre felugrik: *„Sír-e a vőlegény? → IGEN! 18 vendég eltalálta, legnagyobb nyeremény: Anna +1 450 zseton”*).
  - **Sarok:** Csatlakozási QR-kód + rövid URL + diszkrét márka-lábléc (*„Ti is ilyet szeretnétek? → [domain]”*).

### 4.5 Multi-tenant izoláció, Iframe és GDPR
- **Tenant izoláció:** minden lekérdezés kötelezően `WHERE event_id = :event_id` szűréssel fut (kompozit kulcsok/indexek támogatják).
- **Beágyazható modul (`/embed/<slug>`):** míg a normál oldalak `X-Frame-Options: DENY` és `frame-ancestors 'none'` fejléccel védettek, az `/embed/<slug>` útvonal csak akkor engedi a beágyazást (`frame-ancestors *` vagy a pár által megadott domain), ha az eseményen be van kapcsolva az `embed_enabled` opció, és `SameSite=None; Secure` sütit vagy URL-alapú vendégtokent használ (Safari/iOS iframe cookie-korlátozás miatt a beágyazott módnál **localStorage + Bearer/header token** vagy új lapon megnyitó CTA fallback is kell!).
- **GDPR automatikus törlés:** minden eseménynél `purge_after = event_date + 90 nap` (alapértelmezett, a pár kérheti előbb is). Napi cron job anonimizálja/törli a vendégneveket és tippeket, az anonimizált összesített statisztikát megtarthatja, vagy teljes törlést végez.

---

## 5. Nyomtatható QR-kártya, i18n, összefoglaló és vírus-terjedés

- **Nyomtatható PDF-ek (Pár adminból 1 kattintással):**
  - A6 asztali kártya (2 db / A4 lap vágójellel) a pár neveivel, a választott téma színeivel, QR-kóddal és rövid 3 lépéses magyar+angol útmutatóval.
  - A4 bejárati/bárpult poszter.
- **Kétnyelvű vendégfelület (HU + EN):**
  - Statikus UI szövegek `i18n/hu.json` és `i18n/en.json` szótárakban; nyelv választása `Accept-Language` alapján + kézi HU/EN kapcsoló.
  - A kérdésbank minden kérdése tartalmaz `hu` és `en` szöveget is; a pár saját kérdéseinél opcionális az angol fordítás (ha nincs, a magyar szöveg jelenik meg).
- **Esküvő utáni összefoglaló (`/e/<slug>/osszefoglalo`):**
  - Dobogósok (1–3. hely), összes vendég, összes tipp, legnépszerűbb kérdés, legnagyobb egyszeri találat, „legnagyobb meglepetés” (legmagasabb eltalált szorzó), „legtöbbet tippelő”.
  - **Letölthető / megosztható 9:16 (Instagram Story) és 1200×630 (OG/Facebook) kártya** a pár neveivel, a top 3-mal és diszkrét márkanévvel.
  - Automatikus e-mail a párnak az esküvő után 2 nappal az összefoglaló linkjével + értékelés kéréssel + ajánló kuponnal vendégeknek.

---

## 6. Fizetés, számlázás és partnerprogram (6–7., 12. döntésre felkészítve)

Az MVP kódját úgy szervezzük, hogy **fizetési szolgáltatótól független `BillingProvider` interfész** mögé kerüljön a fizetés — így akár Stripe, akár Barion mellett döntesz, nem kell átírni az alkalmazáslogikát.

### Csomag- és keretlogika (Freemium)
- `plan`: `free` (max **20 csatlakozott vendég**, minden alapfunkció + próbamód), `standard` (pl. 9 990 Ft, korlátlan vendég, kivetítő, PDF, összefoglaló), `plus` (pl. 14 990 Ft, saját fotó/téma, angol nyelv, iframe beágyazás, kiemelt szombati támogatás) — a pontos árak és határok konfigurációból jönnek!
- **Kritikus esküvő-napi UX szabály:** Ha egy ingyenes esemény az esküvő közepén éri el a 20 vendéget, a 21. vendég csatlakozásánál a vendég barátságos üzenetet lát, a pár pedig 1 kattintással (akár telefonról, Apple Pay / Google Pay-jel) feloldhatja a limitet adatvesztés nélkül — a már bent lévő 20 vendég játéka közben nem áll le.

### Számlázás és partnerek
- Sikeres fizetési webhook (`orders.status = 'paid'`) → háttérfeladat kiállítja a számlát **Számlázz.hu Agent API**-n keresztül, elmenti a számlaszámot (`invoice_number`), és elküldi a párnak.
- **Kuponkódok (`coupons`):** százalékos vagy fix Ft kedvezmény; ha `partner_id`-hoz tartozik, a sikeres fizetés automatikusan rögzíti a partner jutalékát (`partner_commissions`), amit a partner a saját fiókjában lát.

---

## 7. Javasolt mappaszerkezet (későbbi új repóhoz)

Ha az **A opciót (Flask + PostgreSQL + HTMX/SSE)** választjuk, a `platform/` mappa már eleve úgy épül fel, hogy később egyetlen mozdulattal saját Git repóvá alakítható:

```text
platform/
├── docs/
│   ├── roadmap.md              # Termék roadmap (átmásolva)
│   ├── architecture.md         # Ez a dokumentum
│   └── schema.sql              # Teljes multi-tenant PostgreSQL séma
├── data/
│   └── question_bank.json      # 90 magyar + angol esküvői kérdés (seed adat)
├── app/
│   ├── __init__.py             # create_app(), config, blueprint regisztráció
│   ├── config.py               # Környezeti változók, csomag-limitek
│   ├── db.py                   # Psycopg pool, tranzakciós segédek, migráció futtató
│   ├── game/
│   │   ├── logic.py            # Átemelve és bővítve a meglévő logic.py-ból
│   │   ├── settlement.py       # Kiértékelés, void, undo, cashout tranzakciók
│   │   └── summary.py          # Esküvő utáni statisztikák + megosztható kép
│   ├── services/
│   │   ├── auth.py             # Pár auth (password/magic-link/Google) + guest recovery
│   │   ├── pdf_cards.py        # Nyomtatható A6 QR-kártya & A4 poszter PDF
│   │   ├── billing.py          # Stripe / Barion adapter + kuponok
│   │   ├── invoicing.py        # Számlázz.hu integráció
│   │   ├── mailer.py           # Tranzakciós e-mailek (magic link, összefoglaló)
│   │   └── i18n.py             # HU / EN fordítási motor
│   ├── routes/
│   │   ├── marketing.py        # Landing, árak, partnerek, regisztráció nélküli demó
│   │   ├── couple.py           # Pár dashboard, 4 lépéses varázsló, kérdésbank, témák
│   │   ├── guest.py            # /e/<slug> QR belépés, tippek, tippjeim, ranglista
│   │   ├── judge.py            # /biro/<token> 1 kattintásos bírói felület
│   │   ├── projector.py        # /kivetito/<token> + SSE stream
│   │   ├── embed.py            # /embed/<slug> iframe-kompatibilis nézet
│   │   └── webhooks.py         # Fizetési webhookok
│   ├── templates/              # Jinja2 sablonok (themes: terracotta, botanical, midnight, classic)
│   └── static/                 # CSS témák, HTMX/Alpine/app.js, SVG ikonok
├── migrations/                 # Számozott SQL migrációk (001_init.sql, ...)
├── tests/                      # Unit + integrációs + terhelésteszt (200 párhuzamos vendég)
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

*(Ha a B opciót — Next.js + TypeScript — választod, ugyanezt a domain-bontást alkalmazzuk `src/app/`, `src/lib/game/`, `src/db/schema.ts` szerkezetben.)*

---

## 8. Megvalósítási ütemterv (MVP bontás)

1. **Mérföldkő 1 – Alap és játék-mag:** Projekt váz, migrációk (`schema.sql`), kérdésbank seed (`question_bank.json`), `logic.py` + `settlement.py` multi-tenant átírás és teljes unit/integrációs tesztsor.
2. **Mérföldkő 2 – Pár önkiszolgáló felület:** Regisztráció/belépés, 4 lépéses varázsló (adatok & menetrend → kérdésbank + saját kérdések → játékbeállítások & téma → előnézet/próbamód), 3–4 vizuális téma, nyomtatható QR-kártya PDF.
3. **Mérföldkő 3 – Élő esküvői élmény:** QR-kódos vendégbelépés + visszatérési kód (HU/EN), teljes játékkör (fix, pool, cashout, közösségi tipp, 2 perces visszavonás), mobil bíró mód, élő kivetítő nézet.
4. **Mérföldkő 4 – Esküvő után + Beágyazás + Demó:** Összefoglaló oldal + megosztható kártya, iframe embed mód, regisztráció nélküli interaktív demó esküvő, 200 fős terhelésteszt, GDPR automatikus törlő job.
5. **Mérföldkő 5 – Fizetés, Számlázás, Landing:** Stripe/Barion + Számlázz.hu, kuponkódok & partner-attribúció, nyilvános landing oldal, jogi oldalak (ÁSZF, adatkezelés, sütik).
