# Archívum: Régi játékmotor — Fix szorzós, Közösségi Alap (Pool), Cashout és Zseton Főkönyv

> **Státusz:** Archív / kivezetve (az egyszerűsített `1–3 zseton × 1–3 pont` rendszer váltotta fel).  
> **Cél:** Ez a dokumentum teljes pontossággal rögzíti a korábbi játékmotor szabályait, képleteit, adatbázis-sémáját, tranzakciós garanciáit és kliensoldali kalkulátorát, hogy a kód törlése után is bármikor újratervezés nélkül, 1:1-ben újraépíthető legyen.

---

## 1. Miért került archiválásra?

Az eredeti v1 rendszer teljes értékű tippjáték-motorként működött:
- **Fix szorzós (`fixed`)** és **közösségi alapú (`pool`, parimutuel)** árazási modellek egymás mellett
- **Dinamikus személyválasztós** (`dynamic_guest_list`, pool alapú) kérdések
- **Vendégek által indítható** közösségi Igen/Nem tippek (`is_community`)
- **2 perces teljes visszavonási ablak** (`cancel_window_seconds = 120`)
- **Dinamikus korai kiszállás** (`cashout`)
- **Nagy összegű egyenleg-gazdálkodás** (`starting_balance = 1000`, `min_stake = 10`, felső korlát nélkül)

**Üzleti / UX okok a kivezetésre:**
1. A vendégek többsége esküvőn nem akar decimális szorzókkal (pl. `3,45×` × `315 zseton`) fejszámolni, és zavaró volt, hogy a pool-szorzó a tipp leadása után változott.
2. Korlátlan tét mellett egyetlen „all-in” találat eldönthette az egész estét.
3. Fix szorzós kérdéseknél a párnak manuálisan kellett volna esélyeket becsülnie, az automatikus szorzók pedig nem ismerik az adott esküvő vendégeit.

---

## 2. Árazási modellek és matematikai képletek

Minden számítás `Decimal` típussal történt (lebegőpontos kerekítési hibák elkerülésére), a zsetonok egész számok (`BIGINT`).

### 2.1 Fix szorzós nyeremény (`payout_for`)

Leadáskor a kimenetel aktuális szorzója (`outcomes.odds`) rögzítésre került a `picks.locked_odds` mezőben. Nyertes tippnél a kifizetés lefelé kerekítve:

$$\text{payout} = \left\lfloor \text{stake} \times \text{locked\_odds} \right\rfloor$$

- Validáció: `stake > 0`, `1.01 <= odds <= 100.00` (2 tizedesjegyre kvantálva).
- Kerekítés: `ROUND_FLOOR`.

### 2.2 Közösségi alap (Pool / Parimutuel) becsült szorzó (`estimated_pool_odds`)

A kérdés nyitott állapotában élőben mutatott becsült szorzó (amelybe egy új tipp leadása előtt a játékos saját `stake`-je is beleszámítható):

$$\text{odds}_{\text{est}} = \text{round}_{0.01}\left(\frac{\text{total\_pool} + \text{stake}}{\text{side\_pool} + \text{stake}}\right)$$

- `total_pool`: a kérdésre leadott összes aktív (`result NOT IN ('cancelled', 'cashed_out')`, leadáskor `result = 'pending'`) tipp tétjének összege.
- `side_pool`: az adott kimenetelre (`outcome_id`) tett tétek összege.
- Ha `side_pool + stake <= 0`, a függvény `None`-t ad vissza.
- Kerekítés: `ROUND_HALF_UP`, 2 tizedesjegyre.
- A leadás pillanatában kiszámolt érték bekerült a `picks.locked_odds` mezőbe (elsősorban a későbbi cashout-számításhoz; a végső pool kifizetést a záráskori tényleges arányok határozták meg!).

### 2.3 Maradékvesztés-mentes pool szétosztás (`pool_payouts`)

Kiértékeléskor a teljes `total_pool` szétosztásra kerül a nyertes tippek között **egyetlen zseton elvesztése nélkül** (Largest Remainder / Hamilton-módszer):

1. Ha **senki nem tippelt a nyertes oldalra** (`winning_ids` üres): minden `pending` tipp teljes visszatérítést (`result = 'refunded'`, `payout = stake`) kap.
2. Ha van legalább 1 nyertes tipp:
   - $\text{total\_pool} = \sum_{\text{all } i} \text{stake}_i$
   - $\text{winning\_pool} = \sum_{i \in \text{winners}} \text{stake}_i$
   - Minden $i$ nyertes tippre kiszámoljuk a pontos hányadost:
     $$\text{exact}_i = \frac{\text{total\_pool} \times \text{stake}_i}{\text{winning\_pool}}$$
   - Alap kifizetés: $\text{base}_i = \lfloor \text{exact}_i \rfloor$, törtrész: $f_i = \text{exact}_i - \text{base}_i$.
   - Maradék zsetonok: $R = \text{total\_pool} - \sum_{i \in \text{winners}} \text{base}_i$.
   - A nyerteseket csökkenő $f_i$, egyezés esetén növekvő `str(pick_id)` szerint rendezzük, és az első $R$ tipp kap `+1` zsetont.
   - **Invariáns:** $\sum_{i \in \text{winners}} \text{payout}_i = \text{total\_pool}$.

### 2.4 Dinamikus korai kiszállás (`cashout_for` & `compute_cashout_amount`)

A 2 perces ingyenes visszavonási ablak lejárta után, de még a kérdés lezárása előtt a játékos „kiszállhatott” a tippből egy dinamikus összegért:

$$\text{rate} = \text{clamp}\left(0.85 \times \frac{\text{placed\_odds}}{\text{current\_odds}},\ 0.05,\ 0.85\right)$$

$$\text{cashout} = \max\left(1,\ \left\lfloor \text{stake} \times \text{rate} \right\rfloor\right)$$

- `placed_odds`: a tipp leadásakor rögzített `picks.locked_odds`.
- `current_odds`:
  - `pool` esetén: a pillanatnyi `estimated_pool_odds(total_pool, side_pool)` a `result = 'pending'` tippekből.
  - `fixed` esetén: `outcomes.odds` (vagy ha nem változott, `locked_odds`, ilyenkor pontosan `0.85 × stake`).
- **Intuíció:** Ha a játékos által választott oldal időközben népszerűbb lett (`current_odds < placed_odds`), a ráta eléri a `0.85` plafont; ha más oldalak erősödtek (`current_odds > placed_odds`), a kiszállási érték csökken, minimum `0.05` rátáig (és min. `1` zsetonig).
- Cashout után a tipp `result = 'cashed_out'`, így kikerül a pool-ból, és a kiértékeléskor sem számít.

### 2.5 Kimenetel-arány százalék (`pool_share_pct`)

Minden kimenetelhez kijelzésre került:

$$\text{pool\_share\_pct} = \begin{cases} \text{round}\left(\frac{\text{side\_pool}}{\text{total\_pool}} \times 100\right) & \text{ha } \text{total\_pool} > 0 \\ 0 & \text{különben} \end{cases}$$

---

## 3. Adatbázis-séma (v1 játékspecifikus elemek)

### `events` játékspecifikus oszlopai
```sql
starting_balance        BIGINT NOT NULL DEFAULT 1000 CHECK (starting_balance >= 100),
min_stake               BIGINT NOT NULL DEFAULT 10 CHECK (min_stake >= 1),
allow_community_picks   BOOLEAN NOT NULL DEFAULT TRUE,
allow_cashout           BOOLEAN NOT NULL DEFAULT TRUE,
cancel_window_seconds   INTEGER NOT NULL DEFAULT 120 CHECK (cancel_window_seconds >= 0),
```

### `players` egyenleg oszlopa és ranglista-indexe
```sql
balance BIGINT NOT NULL,
-- Index:
CREATE INDEX players_event_leaderboard_idx ON players (event_id, active, balance DESC);
```

### `question_templates` árazási oszlopai
```sql
default_pricing_model   TEXT NOT NULL DEFAULT 'pool' CHECK (default_pricing_model IN ('fixed', 'pool')),
default_outcome_display TEXT NOT NULL DEFAULT 'cards' CHECK (default_outcome_display IN ('cards', 'dropdown')),
default_outcomes_json   JSONB NOT NULL, -- [{"label_hu":"Igen","label_en":"Yes","odds":"1.85"}, ...]
```

### `predictions` árazási oszlopai
```sql
pricing_model       TEXT NOT NULL DEFAULT 'pool' CHECK (pricing_model IN ('fixed', 'pool')),
outcome_display     TEXT NOT NULL DEFAULT 'cards' CHECK (outcome_display IN ('cards', 'dropdown')),
dynamic_guest_list  BOOLEAN NOT NULL DEFAULT FALSE,
is_community        BOOLEAN NOT NULL DEFAULT FALSE,
created_by_player_id UUID REFERENCES players(id) ON DELETE SET NULL,
```

### `outcomes` szorzó és dinamikus játékos-hivatkozás
```sql
odds             NUMERIC(8, 2) CHECK (odds IS NULL OR (odds >= 1.01 AND odds <= 100)),
linked_player_id UUID REFERENCES players(id) ON DELETE SET NULL,
```

### `picks` tábla (több tipp/kérdés engedélyezett volt, immutable tételekkel)
```sql
CREATE TABLE picks (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id            UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    player_id           UUID NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    prediction_id       UUID NOT NULL REFERENCES predictions(id) ON DELETE CASCADE,
    outcome_id          UUID NOT NULL REFERENCES outcomes(id) ON DELETE CASCADE,
    stake               BIGINT NOT NULL CHECK (stake > 0),
    locked_odds         NUMERIC(8, 2) NOT NULL,
    result              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (result IN (
                            'pending', 'won', 'lost', 'refunded', 'cancelled', 'cashed_out'
                        )),
    payout              BIGINT,
    client_request_id   UUID,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    settled_at          TIMESTAMPTZ
);

CREATE UNIQUE INDEX picks_idempotency_uidx
    ON picks (event_id, player_id, client_request_id)
    WHERE client_request_id IS NOT NULL;
```

### `token_ledger` (immutable könyvelési napló)
Minden egyenlegváltozásról rekord készült:
```sql
CREATE TABLE token_ledger (
    id              BIGSERIAL PRIMARY KEY,
    event_id        UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    player_id       UUID NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    pick_id         UUID REFERENCES picks(id) ON DELETE SET NULL,
    delta           BIGINT NOT NULL,
    reason          TEXT NOT NULL
                    CHECK (reason IN (
                        'initial_grant', 'pick_placed', 'pick_cancelled',
                        'pick_cashed_out', 'pick_won', 'pick_refunded',
                        'result_undone', 'admin_adjustment'
                    )),
    balance_after   BIGINT NOT NULL,
    actor_label     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

---

## 4. Üzleti műveletek, állapotgép és tranzakciós garanciák

Minden író művelet egyetlen PostgreSQL tranzakcióban futott, sorzárakkal (`FOR UPDATE`) a race condition elkerülésére, és a végén növelte az `events.live_version` számlálót a Kivetítő SSE/ETag frissítéséhez.

### 4.1 Tipp leadása (`place_pick`)
1. Validálja: `stake >= event.min_stake`.
2. Ha van érvényes UUID `client_request_id`, megnézi, létezik-e már ilyen `(event_id, player_id, client_request_id)` rekord; ha igen, idempotensen visszaadja (dupla kattintás / gyenge mobilnet védelem).
3. `SELECT ... FROM players WHERE id = %s AND event_id = %s FOR UPDATE` → ellenőrzi `active == TRUE` és `balance >= stake`.
4. `SELECT ... FROM predictions WHERE id = %s AND event_id = %s FOR UPDATE` → ellenőrzi `status == 'open'` és `closes_at > now()`.
5. Ellenőrzi, hogy `outcome_id` tartozik-e a kérdéshez.
6. Kiszámolja a `locked_odds`-ot (`pool` esetén az aktuális `pending` pool + `stake` alapján; `fixed` esetén `outcome.odds`).
7. Levonja a `stake`-et a `players.balance`-ból, beszúrja a `picks` sort, bejegyez `-stake` (`pick_placed`) sort a `token_ledger`-be, és növeli a `live_version`-t.

### 4.2 2 perces teljes visszavonás (`cancel_pick`)
- Feltételek: `pick.result == 'pending'`, `prediction.status == 'open'`, `closes_at > now()`, és `now() - pick.created_at <= cancel_window_seconds`.
- Művelet: `players.balance += stake`, `picks.result = 'cancelled'`, `picks.payout = stake`, `settled_at = now()`, ledger bejegyzés: `+stake` (`pick_cancelled`).

### 4.3 Korai kiszállás (`cashout_pick`)
- Feltételek: `event.allow_cashout == TRUE`, `pick.result == 'pending'`, `prediction.status == 'open'`, `closes_at > now()`.
- UI szabály: a 2 perces visszavonási ablak alatt csak a `cancel` gomb látszott, a `cashout` gomb csak annak lejárta után jelent meg.
- Művelet: `amount = compute_cashout_amount(db, pick)`, `players.balance += amount`, `picks.result = 'cashed_out'`, `picks.payout = amount`, ledger bejegyzés: `+amount` (`pick_cashed_out`).

### 4.4 Vendég által indított közösségi tipp (`create_community_prediction`)
- Feltétel: `event.allow_community_picks == TRUE`, `stake >= min_stake`, `balance >= stake`, `closes_at > now()`, `backing_side in ('Igen', 'Nem')`.
- Létrehoz egy új `pool` árazású, `yes_no` típusú kérdést (`is_community = TRUE`, `created_by_player_id = player_id`), két kimenetellel (`Igen` / `Nem`, `odds = NULL`).
- Rögtön leadja az indító játékos kezdőtippjét `locked_odds = 1.00`-val, levonja a tétet, ledger bejegyzést ír, és `new_pick` típusú `projector_announcements` értesítést küld.

### 4.5 Kiértékelés (`resolve_prediction`)
- Feltétel: `prediction.status in ('open', 'closed')`.
- Zárja a kérdést és a `result = 'pending'` tippeket (`FOR UPDATE`).
- `pool` esetén: ha nincs nyertes tipp → mindenki `refunded` (`+stake`, `pick_refunded`); különben `pool_payouts` szerint minden nyertes `won` (`+amount`, `pick_won`), vesztesek `lost` (`payout = 0`).
- `fixed` esetén: nyertesek `payout_for(stake, locked_odds)` (`won`, `pick_won`), vesztesek `lost` (`payout = 0`).
- Kérdés frissítése: `status = 'resolved'`, `resolved_outcome_id`, `resolved_at = now()`, `resolved_by_label`, `closes_at = LEAST(closes_at, now())`.
- Kivetítő értesítés (`resolved`): tartalmazza a `winners_count`, `total_picks`, `top_winner_name`, `top_payout` mezőket.

### 4.6 Érvénytelenítés (`void_prediction`)
- Feltétel: `prediction.status in ('open', 'closed')`.
- Minden `pending` tipp `result = 'refunded'`, `payout = stake`, `players.balance += stake`, ledger: `+stake` (`pick_refunded`).
- Kérdés `status = 'void'`.

### 4.7 Kiértékelés visszavonása (`undo_prediction_result`)
- Feltétel: `prediction.status in ('resolved', 'void')`.
- Minden `result IN ('won', 'lost', 'refunded')` tippre:
  - Ha `won` vagy `refunded` és `payout` nem 0: `players.balance -= payout`, ledger: `-payout` (`result_undone`).
  - Tipp visszaállítása: `result = 'pending'`, `payout = NULL`, `settled_at = NULL`.
- Kérdés visszaállítása: `status = 'closed'`, `resolved_outcome_id = NULL`, `resolved_at = NULL`.
- *Megjegyzés:* A korábban `cancelled` vagy `cashed_out` tippeket az undo nem módosította.

### 4.8 Dinamikus vendéglista szinkronizálása (`sync_dynamic_guest_outcomes`)
- Minden vendég QR-belépéskor az összes `dynamic_guest_list = TRUE AND status = 'open'` kérdéshez automatikusan beszúrt egy új `outcomes` sort (`label_hu = display_name`, `odds = NULL`, `linked_player_id = player_id`).
- *(Ez a mechanika v2-ben is megmarad a „Ki lesz az?” kérdésekhez, csak szorzó nélkül!)*

---

## 5. Ranglista, Összefoglaló és Kliensoldali kalkulátor

### 5.1 Ranglista sorrend (`leaderboard_rows`)
```sql
DENSE_RANK() OVER (
    ORDER BY pl.balance DESC,
             count(pk.id) FILTER (WHERE pk.result = 'won') DESC
) AS rank
```
Oszlopok: `balance`, `wins`, `total_picks` (`result NOT IN ('cancelled', 'cashed_out')`), `in_play` (`SUM(stake)` a `pending` tippekre).

### 5.2 Esküvő utáni összefoglaló metrikái (`summary.py`)
- `total_tokens_wagered`: összes megjátszott zseton.
- `biggest_win`: legnagyobb `payout` egyetlen nyertes tippen.
- `biggest_upset`: legnagyobb megvalósult szorzó: `ROUND(payout / stake, 2)`.

### 5.3 Kliensoldali élő kalkulátor (`app.js`)
Minden `[data-pick-form]` űrlap `input` / `change` eseményre újraszámolta a várható kifizetést:
- `data-pricing-model="pool"` esetén: `odds = (totalPool + stake) / (sidePool + stake)`
- `data-pricing-model="fixed"` esetén: `odds = Number(selected.dataset.odds)`
- Kijelzett érték: `Math.floor(stake * odds)` + zseton mértékegység.
- Form-betöltéskor generált egy `crypto.randomUUID()` értéket a `client_request_id` hidden mezőbe, és submitkor letiltotta a küldés gombot.

---

## 6. Ellenőrizendő invariánsok újraépítés esetén

Ha a motort a jövőben újra bevezetjük, ezeket a teszteseteket érdemes ismét megírni:
1. `payout_for` lefelé kerekít (`100 × 1.85 = 185`, `33 × 1.50 = 49`).
2. `pool_payouts` 3 egyenlő nyertesnél 100 zsetonos pool-ra `[34, 33, 33]`-at ad (összeg mindig pontosan `total_pool`).
3. Nullás nyertes oldal esetén `resolve_prediction` minden `pending` tippet `refunded`-re állít és visszatérít.
4. `cashout_for` soha nem megy `0.05` alá és `0.85` fölé, és mindig `>= 1`.
5. `resolve` → `undo` → `resolve` után minden játékos egyenlege és a `token_ledger` összege pontosan megegyezik a tiszta `resolve` állapotával.
6. Idempotens dupla POST azonos `client_request_id`-vel csak egyszer von le tétet.
