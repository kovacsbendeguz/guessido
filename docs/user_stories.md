# Guess I Do — Termék-specifikáció és User Storyk

> **Vezérelv:** *„A vendég egy pohár pezsgővel a kezében, 30 másodperc alatt értse meg a játékot, ne kelljen számolnia, és egész este legyen kedve figyelni a történéseket.”*

Ez a dokumentum rögzíti a Guess I Do egyszerűsített, egyetlen tiszta játékmechanikára épülő működését és a 4 szereplő user storyjait.  
*(A korábbi, kivezetett fix szorzós / pool / cashout motor archív dokumentációja: [legacy_odds_and_pool_engine.md](archive/legacy_odds_and_pool_engine.md).)*

---

## 1. Az új játékszabály (3 mondatos „pezsgő-teszt”)

1. **Zsetonkeret az estére:** Minden vendég fix számú ingyenes **játékzsetont** kap az esküvőre (alapértelmezés: a kérdések számának `1,5×`-ese, felfelé kerekítve — pl. 12 kérdésnél **18 zseton**, 15 kérdésnél **23 zseton**; a pár felülírhatja).
2. **1, 2 vagy 3 zseton kérdésenként:** Minden nyitott kérdésre kiválaszthatod a tippedet, és rátehetsz **1, 2 vagy 3 zsetont** attól függően, mennyire vagy biztos benne (vagy kihagyhatod `0`-val). Amíg a kérdés nyitva van, bármikor szabadon módosíthatod a tippedet vagy átteheted máshova a zsetonjaidat.
3. **Pontok = Zseton × Kérdés szintje:** Minden kérdés 3 érthető nehézségi szint egyikébe tartozik:
   - `⭐` **1 pont / zseton** — Könnyű (pl. Igen / Nem: *„Elsírja magát a vőlegény?”*)
   - `⭐⭐` **2 pont / zseton** — Közepes (pl. 3–5 választási lehetőség: *„Mennyit késik a szertartás?”*)
   - `⭐⭐⭐` **3 pont / zseton** — Jackpot (pl. „Ki lesz az?” vendégválasztós: *„Ki táncol először?”*)

**Példa (mindenki tudja fejben):**
- `1 zseton` egy `⭐` kérdésre → **+1 pont**
- `2 zseton` egy `⭐⭐` kérdésre → **+4 pont**
- `3 zseton` egy `⭐⭐⭐` Jackpot kérdésre → **+9 pont**

### Miért működik ez jobban minden szereplőnek?
- **Nincs szorzó, nincs tizedestört, nincs fejszámolás:** minden nyeremény 1 és 9 pont közötti egész szám.
- **Zseton ≠ Pont:** a jó tippek **pontot** érnek a ranglistán, a zseton pedig a **tét-kereted** az estére. Így aki az első kérdésen nyer, nem hógolyózik el behozhatatlanul, és egyetlen „all-in” sem dönti el az estét.
- **Nincs 2 perces visszavonás és nincs cashout:** amíg a kérdés nyitva van, bármikor 1 koppintással átírhatod a tipped vagy a 1/2/3 zsetont.
- **A párnak nem kell esélyeket kitalálnia:** a `1 / 2 / 3` pontszintet a kérdés típusa alapján automatikusan, pontosan kitölti a kérdésbank (és 1 kattintással átállítható).

### Holtverseny (Tie-breaker) és tipp-láthatóság
- **Ranglista sorrend:**
  1. Összpontszám (`points DESC`)
  2. Helyes tippek száma (`correct_picks DESC`)
  3. Jackpot (`⭐⭐⭐`) találatok száma (`jackpot_wins DESC`)
  4. Egyezés esetén megosztott helyezés (ABC sorrendben megjelenítve)
- **Tipp-láthatóság (feszültség + asztali nevetés):**
  - **Nyitott kérdésnél (`open`):** mások konkrét tippjei rejtettek (legfeljebb annyi látszik, hogy *„24-en már tippeltek”*).
  - **Lezárt kérdésnél (`closed`) és kiértékelés után (`resolved`):** a tippek nyilvánosak! Mindenki megnézheti, ki mire hány zsetont rakott — így pl. az első tánc előtt már lehet nevetni azon, hogy Pista 3 zsetont tett Józsira.
- **Érvénytelenítés (`void`) és visszavonás (`undo`):**
  - **Void:** ha egy kérdés elmarad, a rátett zsetonok automatikusan visszakerülnek a vendégek zsetonkeretébe (újra elhelyezhetők más nyitott kérdésekre).
  - **Undo:** ha a bíró félrenyomta az eredményt, 1 koppintással visszavonhatja → a kiosztott pontok törlődnek, a kérdés visszakerül `closed` állapotba, és újra kiértékelhető.

---

## 2. User Storyk szereplőnként

### A. Vendég (QR-kód → Mobil böngésző)

*Kontextus: asztalnál ül, zene szól, egyik kezében pohár, max 30 mp türelme van belépni és megérteni.*

| # | User Story | Elfogadási kritérium (Done) |
|---|---|---|
| **G1** | **Villámgyors belépés:** Vendégként beolvasom a QR-t, beírom a nevem, és azonnal a kérdéseknél vagyok. | 1 mező (név) + 1 gomb. Belépéskor **nem** ugrik az arcomba recovery kód banner; a visszatérési kód a felső menüben / profilban elérhető (*„Másik telefonon folytatod?”*). |
| **G2** | **Azonnali megértés:** Első látogatáskor 1 rövid dobozból (max 2 sor, bezárható) megértem a szabályt. | Kiírja: *„Van X zsetonod az estére. Kérdésenként 1–3 zsetont rakhatsz. Minél nehezebb a kérdés (⭐–⭐⭐⭐), annál több pontot ér!”* |
| **G3** | **2 koppintásos tippelés:** Egy kérdésnél rákoppintok a válaszomra, kiválasztom az `1` / `2` / `3` zseton gombot, és kész. | Nincs kézi számbeírás (`<input type="number">` törölve). Egyértelműen kiírja: *„Ha bejön: +6 pont”*. A kártyán csak a kérdés, a csillag-szint (`⭐` / `⭐⭐` / `⭐⭐⭐`), a válaszok és az 1-2-3 tétgombok látszanak; az eldöntési szabály apró, másodlagos sor. |
| **G4** | **Szabad módosítás zárásig:** Ha meggondolom magam vagy elfogyott a zsetonom, bármelyik nyitott kérdésnél átállíthatom a tippemet vagy levehetem a zsetont (`0`). | A kártyán látszik a jelenlegi tippem (pl. zöld jelölés: *„Tipped: Józsi · 2 zseton”*). Bármikor módosítható/törölhető zárásig, a maradék zsetonkeretem azonnal frissül a fejlécben (*„12 / 18 zseton szabad”*). |
| **G5** | **Sztori-ranglista (pontbontás):** A ranglistán 1 kattintással megnézhetem bárki (és a saját) pontbontását, hogy lássam, ki mivel szerezte a pontjait. | A ranglista sorai lenyithatók/kattinthatók: minden lezárt/kiértékelt kérdésnél látszik a játékos tippje, a zsetonszáma és a nyert pont (pl. `✓ Ki táncol először: Józsi · 3×⭐⭐⭐ = +9 pt`, `⏳ Első tánc: 2 zseton (lezárva)`). |
| **G6** | **Kérdésenkénti „Ki mire tippelt?”:** Egy lezárt vagy kiértékelt kérdést megnyitva látom, kik tippeltek az egyes opciókra és hány zsetonnal. | Nyitott kérdésnél nem látszik, lezárt/kiértékelt kérdésnél opcionként csoportosítva listázza a vendégeket (pl. `Józsi: Pista (3), Anna (1)`). |
| **G7** | **Átlátható „Tippjeim” nézet:** Egy helyen látom, mire mennyit tettem, mi van még nyitva, és eddig mennyi pontot szereztem. | Nincs cashout gomb, nincs 2 perces visszaszámláló; nyitott kérdésnél közvetlen „Módosítás” / „Visszavétel” gomb van. |

---

### B. Pár / Szervező (Varázsló & Kezelőfelület)

*Kontextus: esküvő előtt 1–4 héttel, este laptopon vagy mobilon, 10 perc alatt kész akar lenni, nem akar matekozni.*

| # | User Story | Elfogadási kritérium (Done) |
|---|---|---|
| **C1** | **5 perces beállítás (4 lépéses varázsló):** Megadom az alapadatokat és menetrendet, 1 kattintással kiválasztom az ajánlott 12 kérdést, témát választok, és kész. | A kérdésbankban minden kérdésnél **csillag-szint (`⭐` / `⭐⭐` / `⭐⭐⭐`)** látszik `Közösségi / Fix` címke helyett. |
| **C2** | **Saját belsős kérdés 20 mp alatt:** Hozzáadhatok saját kérdést (Igen/Nem, több válasz, vagy „Ki lesz az?” vendégválasztós), és csak a szintet (`⭐` / `⭐⭐` / `⭐⭐⭐`) kell kiválasztanom. | **Nincs szorzó-mező, nincs pricing model választó.** Csak: Kérdés, Válaszok (vagy „Vendéglista” kapcsoló), Szint (`1 / 2 / 3`), Zárási idő, Eldöntési szabály (opcionális / rövid). |
| **C3** | **Automatikus, érthető zsetonkeret:** Nem kell kitalálnom, hány zsetont adjak a vendégeknek — a rendszer a kérdéseim száma alapján ajánl egyet, de átírhatom. | A 3. lépésben eltűnik a `starting_balance = 1000`, `min_stake`, `allow_cashout`, `allow_community_picks` kapcsoló-erdő. Helyette 1 tiszta beállítás: **Zsetonkeret vendégenként** (alapból automatikus `ceil(kérdések × 1,5)`, vagy egyedi szám) + opcionális vendég-kérdés kapcsoló (alapból **KI**). |
| **C4** | **Próbamód + nyomtatható anyagok:** Kipróbálhatom a játékot vendégként, 1 kattintással nullázhatom a tesztadatokat, és letölthetem a PDF asztali kártyát/posztert. | A PDF kártyán az új 3 mondatos szabály szerepel (zseton + csillag pontok, nem régi szorzós/ezres zseton szöveg). |

---

### C. Bíró (Vőfély / Tanú — `/biro/<token>`)

*Kontextus: sötét terem, zaj, mobiltelefon, 1 kézzel használja a programpontok között.*

| # | User Story | Elfogadási kritérium (Done) |
|---|---|---|
| **J1** | **1 koppintásos lezárás / +15 perc:** Amikor kezdődik a szertartás vagy a beszéd, 1 gombbal lezárom a kérdést (vagy +15 percet adok, ha csúszik a menetrend). | Nagy, mobilon könnyen eltalálható gombok. Lezáráskor azonnal látszik, hányan tippeltek és ki mire rakott 3 zsetont. |
| **J2** | **Gyors kiértékelés és hiba-biztos visszavonás:** Amint megtörténik az esemény, kiválasztom a győztes választ, jóváhagyom, és ha félrenyomtam, 1 gombbal visszavonom. | Eredményhirdetés után visszajelzés: *„Rögzítve: Józsi · 6 telitalálat (legnagyobb: Pista +9 pt)”*. Az `Undo` és `Void` továbbra is 1 koppintással működik. |

---

### D. Kivetítő (16:9 Projektor — `/kivetito/<token>`)

*Kontextus: teremben kivetítve, 10 méterről nézik 3 másodpercre, hangulatot csinál.*

| # | User Story | Elfogadási kritérium (Done) |
|---|---|---|
| **P1** | **Ránézésből érthető Top 10 ranglista:** Nagy betűkkel látszik a Top 10 név, a **pontszámuk** (pl. `14 pt`) és a telitalálataik száma (`4/6 ✓`). | Kicsi, emberi számok, amiket 10 méterről is mindenki össze tud hasonlítani (*„Csak 2 ponttal vezet Pista!”*). |
| **P2** | **Ünneplő eredmény-bejelentés:** Amikor a bíró kihirdet egy eredményt, felugrik a győztes válasz és a legnagyobb nyertesek (pl. *„Pista, Anna (+9 pt — 3 zsetonnal telibe!)”*). | Azonnal reakciót vált ki a teremben. |
| **P3** | **Nyitott / épp lezárt kérdések + sarok QR:** Látszik, mely kérdések nyitottak még (`⭐`–`⭐⭐⭐` jelzéssel és tippszámmal), a sarokban pedig a QR-kód az új belépőknek. | Nincs zavaros odds-oszlop vagy zseton-pot a kivetítőn. |

---

## 3. Mi kerül ki a jelenlegi kódbázisból? (Takarítási lista)

A tiszta architektúra érdekében az alábbiak **teljesen kikerülnek** a kódból (dokumentálva a [legacy_odds_and_pool_engine.md](archive/legacy_odds_and_pool_engine.md) fájlban):

- `pricing_model` (`fixed` / `pool`) minden rétegben (DB, kérdésbank, route-ok, sablonok, JS)
- `outcomes.odds`, `picks.locked_odds`, `picks.payout`, `token_ledger` tábla (minden szám determinisztikusan, egyszerűen számolható a `picks` + `predictions.points_per_token` alapján, és a `players.points` / szabad zsetonkeret mindig konzisztens!)
- `cancel_window_seconds`, 2 perces visszavonási logika és `/cancel` végpont
- `allow_cashout`, `cashout_for`, `compute_cashout_amount`, `/cashout` végpont
- `starting_balance` (1000), `min_stake` (10), szabad szöveges zseton-input és a kliensoldali pool-szorzó kalkulátor
- Vendég-indított közösségi tipp és a hozzá tartozó drawer
- Belépéskori felugró recovery-kód sáv (a láblécben érhető el)

---

## 4. Adatmodell összefoglaló

- `events`: `token_budget` (`INTEGER`, `NULL` = automatikus `ceil(kérdések × 1,5)`), `max_tokens_per_pick` (`DEFAULT 3`).
- `predictions` & `question_templates`: `points_per_token` (`SMALLINT CHECK (points_per_token IN (1, 2, 3))`).
- `picks`: `UNIQUE (player_id, prediction_id)` (1 aktív tipp/kérdés, zárásig szabadon módosítható vagy törölhető), `tokens SMALLINT`, `points_awarded SMALLINT`, `result IN ('pending', 'won', 'lost', 'void')`.
- `players`: `points INTEGER NOT NULL DEFAULT 0`.
