-- =============================================================================
-- Esküvői Tippjáték Platform – Multi-tenant PostgreSQL séma (v1)
-- =============================================================================
-- Tervezési elvek:
--   1. Minden játékadat event_id-hoz kötött (szigorú tenant-izoláció).
--   2. Zsetonkönyvelés egész számokkal (BIGINT) + immutable token_ledger napló
--      a hibakereséshez és a visszavonások (undo) auditálhatóságához.
--   3. Valódi pénz SOHA nem keveredik a zsetonokkal: a fizetés az orders táblán
--      keresztül történik, esemény-csomag szinten.
--   4. GDPR: minden eseményhez tartozik purge_after határidő.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. Szervezők (párok, vőfélyek, partnerek) és hitelesítés
-- -----------------------------------------------------------------------------

CREATE TABLE organizers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT NOT NULL,
    email_verified  BOOLEAN NOT NULL DEFAULT FALSE,
    password_hash   TEXT,                       -- NULL, ha csak Google / Magic Link
    google_sub      TEXT UNIQUE,
    display_name    TEXT NOT NULL DEFAULT '',
    account_type    TEXT NOT NULL DEFAULT 'couple'
                    CHECK (account_type IN ('couple', 'partner', 'admin')),
    preferred_lang  TEXT NOT NULL DEFAULT 'hu' CHECK (preferred_lang IN ('hu', 'en')),
    marketing_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX organizers_email_lower_uidx ON organizers ((lower(email)));

CREATE TABLE organizer_magic_links (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organizer_id    UUID REFERENCES organizers(id) ON DELETE CASCADE,
    email           TEXT NOT NULL,
    token_hash      TEXT NOT NULL UNIQUE,
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX organizer_magic_links_expires_idx ON organizer_magic_links (expires_at);

-- -----------------------------------------------------------------------------
-- 2. Partnerek (vőfélyek, DJ-k, szervezők) és kuponkódok
-- -----------------------------------------------------------------------------

CREATE TABLE partners (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organizer_id        UUID NOT NULL UNIQUE REFERENCES organizers(id) ON DELETE CASCADE,
    company_or_brand    TEXT NOT NULL,
    partner_role        TEXT NOT NULL DEFAULT 'vofely'
                        CHECK (partner_role IN ('vofely', 'dj', 'planner', 'venue', 'other')),
    commission_bps      INTEGER NOT NULL DEFAULT 2000 CHECK (commission_bps BETWEEN 0 AND 5000), -- 2000 = 20%
    payout_details      TEXT NOT NULL DEFAULT '',
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE coupons (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code                TEXT NOT NULL,
    partner_id          UUID REFERENCES partners(id) ON DELETE SET NULL,
    discount_type       TEXT NOT NULL CHECK (discount_type IN ('percent', 'fixed_huf')),
    discount_value      INTEGER NOT NULL CHECK (discount_value > 0),
    max_redemptions     INTEGER CHECK (max_redemptions IS NULL OR max_redemptions > 0),
    redemptions_count   INTEGER NOT NULL DEFAULT 0,
    valid_from          TIMESTAMPTZ NOT NULL DEFAULT now(),
    valid_until         TIMESTAMPTZ,
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX coupons_code_upper_uidx ON coupons ((upper(code)));

-- -----------------------------------------------------------------------------
-- 3. Események (esküvők) – a multi-tenancy gyökere
-- -----------------------------------------------------------------------------

CREATE TABLE events (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organizer_id            UUID NOT NULL REFERENCES organizers(id) ON DELETE CASCADE,
    slug                    TEXT NOT NULL,
    title                   TEXT NOT NULL,              -- pl. "Anna & Bence"
    partner_a_name          TEXT NOT NULL DEFAULT '',
    partner_b_name          TEXT NOT NULL DEFAULT '',
    event_date              DATE,
    venue_name              TEXT NOT NULL DEFAULT '',
    timezone                TEXT NOT NULL DEFAULT 'Europe/Budapest',
    expected_guests         INTEGER CHECK (expected_guests IS NULL OR expected_guests > 0),

    -- Esküvői menetrend a kérdések automatikus határidő-kitöltéséhez
    -- pl. {"ceremony_start":"16:00","dinner_start":"18:30","midnight_dance":"00:00"}
    schedule_json           JSONB NOT NULL DEFAULT '{}'::jsonb,

    -- Megjelenés & testreszabás
    theme_key               TEXT NOT NULL DEFAULT 'terracotta'
                            CHECK (theme_key IN ('terracotta', 'botanical', 'classic', 'midnight')),
    cover_image_url         TEXT,
    welcome_message_hu      TEXT NOT NULL DEFAULT '',
    welcome_message_en      TEXT NOT NULL DEFAULT '',

    -- Játékbeállítások (minden meglévő mechanika alapból aktív!)
    starting_balance        BIGINT NOT NULL DEFAULT 1000 CHECK (starting_balance >= 100),
    min_stake               BIGINT NOT NULL DEFAULT 10 CHECK (min_stake >= 1),
    allow_community_picks   BOOLEAN NOT NULL DEFAULT TRUE,
    allow_cashout           BOOLEAN NOT NULL DEFAULT TRUE,
    cancel_window_seconds   INTEGER NOT NULL DEFAULT 120 CHECK (cancel_window_seconds >= 0),
    guest_languages         TEXT[] NOT NULL DEFAULT ARRAY['hu', 'en'],

    -- Beágyazás (3. fázis / prémium)
    embed_enabled           BOOLEAN NOT NULL DEFAULT FALSE,
    embed_allowed_origins   TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],

    -- Állapot és csomag
    status                  TEXT NOT NULL DEFAULT 'draft'
                            CHECK (status IN ('draft', 'preview', 'live', 'finished', 'archived')),
    plan_tier               TEXT NOT NULL DEFAULT 'free'
                            CHECK (plan_tier IN ('free', 'standard', 'plus', 'partner_demo')),
    max_guests              INTEGER NOT NULL DEFAULT 20 CHECK (max_guests > 0),
    is_public_demo          BOOLEAN NOT NULL DEFAULT FALSE,

    -- Élő frissítés verziószám (kivetítő ETag / polling optimalizálás)
    live_version            BIGINT NOT NULL DEFAULT 1,

    -- GDPR automatikus törlés
    purge_after             TIMESTAMPTZ,
    purged_at               TIMESTAMPTZ,

    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX events_slug_lower_uidx ON events ((lower(slug)));
CREATE INDEX events_organizer_idx ON events (organizer_id, created_at DESC);
CREATE INDEX events_purge_idx ON events (purge_after) WHERE purged_at IS NULL;

-- Hozzáférési tokenek: Bíró mód (/biro/<token>) és Kivetítő (/kivetito/<token>)
CREATE TABLE event_access_tokens (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id        UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('judge', 'projector')),
    label           TEXT NOT NULL DEFAULT '',   -- pl. "Tanú - Gábor", "Terem projektor"
    token           TEXT NOT NULL UNIQUE,       -- URL-barát magas entrópiájú token
    pin_hash        TEXT,                       -- opcionális 4-6 jegyű PIN bíróhoz
    active          BOOLEAN NOT NULL DEFAULT TRUE,
    last_used_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX event_access_tokens_event_idx ON event_access_tokens (event_id, role);

-- -----------------------------------------------------------------------------
-- 4. Vendégek / Játékosok (eseményhez kötve, QR önregisztrációval)
-- -----------------------------------------------------------------------------

CREATE TABLE players (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id            UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    display_name        TEXT NOT NULL,
    recovery_code       TEXT NOT NULL,          -- rövid, olvasható kód pl. "K7M4P2"
    recovery_token_hash TEXT NOT NULL UNIQUE,   -- visszatérési linkhez és cookie-hoz
    preferred_lang      TEXT NOT NULL DEFAULT 'hu' CHECK (preferred_lang IN ('hu', 'en')),
    balance             BIGINT NOT NULL,
    is_demo_player      BOOLEAN NOT NULL DEFAULT FALSE,
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    joined_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (event_id, recovery_code)
);

CREATE UNIQUE INDEX players_event_name_lower_uidx
    ON players (event_id, (lower(display_name)));
CREATE INDEX players_event_leaderboard_idx
    ON players (event_id, active, balance DESC);

-- -----------------------------------------------------------------------------
-- 5. Magyar + angol kérdésbank sablonok (globális törzsadat)
-- -----------------------------------------------------------------------------

CREATE TABLE question_templates (
    id                      TEXT PRIMARY KEY,   -- pl. "szertartas_01"
    category                TEXT NOT NULL
                            CHECK (category IN (
                                'szertartas', 'beszedek', 'menyasszonytanc',
                                'zene', 'etel', 'ital', 'ejfeli_menu',
                                'vofely', 'vicces'
                            )),
    question_type           TEXT NOT NULL
                            CHECK (question_type IN ('yes_no', 'time', 'number', 'choice', 'guest_name')),
    default_pricing_model   TEXT NOT NULL DEFAULT 'pool'
                            CHECK (default_pricing_model IN ('fixed', 'pool')),
    default_outcome_display TEXT NOT NULL DEFAULT 'cards'
                            CHECK (default_outcome_display IN ('cards', 'dropdown')),
    suggested_close_phase   TEXT NOT NULL DEFAULT 'ceremony_start',
    question_hu             TEXT NOT NULL,
    question_en             TEXT NOT NULL,
    resolution_rule_hu      TEXT NOT NULL,
    resolution_rule_en      TEXT NOT NULL,
    default_outcomes_json   JSONB NOT NULL,     -- [{"label_hu":"Igen","label_en":"Yes","odds":"1.85"}, ...]
    tags                    TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    sort_order              INTEGER NOT NULL DEFAULT 100,
    active                  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX question_templates_cat_idx ON question_templates (category, sort_order) WHERE active = TRUE;

-- -----------------------------------------------------------------------------
-- 6. Esemény kérdései (predictions), kimenetelei (outcomes) és tippjei (picks)
-- -----------------------------------------------------------------------------

CREATE TABLE predictions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id            UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    template_id         TEXT REFERENCES question_templates(id) ON DELETE SET NULL,
    category            TEXT NOT NULL DEFAULT 'egyeb',
    question_type       TEXT NOT NULL DEFAULT 'choice'
                        CHECK (question_type IN ('yes_no', 'time', 'number', 'choice', 'guest_name')),
    question_hu         TEXT NOT NULL,
    question_en         TEXT NOT NULL DEFAULT '',
    resolution_rule_hu  TEXT NOT NULL,
    resolution_rule_en  TEXT NOT NULL DEFAULT '',

    pricing_model       TEXT NOT NULL DEFAULT 'pool'
                        CHECK (pricing_model IN ('fixed', 'pool')),
    outcome_display     TEXT NOT NULL DEFAULT 'cards'
                        CHECK (outcome_display IN ('cards', 'dropdown')),
    dynamic_guest_list  BOOLEAN NOT NULL DEFAULT FALSE, -- TRUE: csatlakozott vendégek a válaszopciók

    closes_at           TIMESTAMPTZ NOT NULL,
    status              TEXT NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'closed', 'resolved', 'void')),
    resolved_outcome_id UUID,                           -- FK lentebb hozzáadva
    resolved_at         TIMESTAMPTZ,
    resolved_by_label   TEXT NOT NULL DEFAULT '',       -- pl. "Pár" vagy "Bíró: Gábor"

    is_community        BOOLEAN NOT NULL DEFAULT FALSE,
    created_by_player_id UUID REFERENCES players(id) ON DELETE SET NULL,
    featured            BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order          INTEGER NOT NULL DEFAULT 100,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX predictions_event_status_idx ON predictions (event_id, status, closes_at);

CREATE TABLE outcomes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id        UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    prediction_id   UUID NOT NULL REFERENCES predictions(id) ON DELETE CASCADE,
    label_hu        TEXT NOT NULL,
    label_en        TEXT NOT NULL DEFAULT '',
    odds            NUMERIC(8, 2) CHECK (odds IS NULL OR (odds >= 1.01 AND odds <= 100)),
    linked_player_id UUID REFERENCES players(id) ON DELETE SET NULL, -- dinamikus vendég-választásnál
    sort_order      INTEGER NOT NULL,
    UNIQUE (prediction_id, label_hu),
    UNIQUE (prediction_id, sort_order)
);

CREATE INDEX outcomes_prediction_idx ON outcomes (prediction_id, sort_order);

ALTER TABLE predictions
    ADD CONSTRAINT predictions_resolved_outcome_fk
    FOREIGN KEY (resolved_outcome_id) REFERENCES outcomes(id) ON DELETE SET NULL;

CREATE TABLE picks (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id            UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    player_id           UUID NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    prediction_id       UUID NOT NULL REFERENCES predictions(id) ON DELETE CASCADE,
    outcome_id          UUID NOT NULL REFERENCES outcomes(id) ON DELETE CASCADE,
    stake               BIGINT NOT NULL CHECK (stake > 0),
    locked_odds         NUMERIC(8, 2) NOT NULL,         -- fixed: tényleges; pool: beküldéskori becslés
    result              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (result IN (
                            'pending', 'won', 'lost', 'refunded', 'cancelled', 'cashed_out'
                        )),
    payout              BIGINT,
    client_request_id   UUID,                           -- idempotencia gyenge mobilnethez
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    settled_at          TIMESTAMPTZ
);

CREATE INDEX picks_event_player_idx ON picks (event_id, player_id, created_at DESC);
CREATE INDEX picks_prediction_idx ON picks (prediction_id, result);
CREATE UNIQUE INDEX picks_idempotency_uidx
    ON picks (event_id, player_id, client_request_id)
    WHERE client_request_id IS NOT NULL;

-- Zseton főkönyv (audit napló minden egyenlegváltozásról: kezdő, tét, kifizetés, cashout, undo)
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

CREATE INDEX token_ledger_event_player_idx ON token_ledger (event_id, player_id, id DESC);

-- -----------------------------------------------------------------------------
-- 7. Kivetítő eseményfolyam (friss eredmény animációkhoz)
-- -----------------------------------------------------------------------------

CREATE TABLE projector_announcements (
    id              BIGSERIAL PRIMARY KEY,
    event_id        UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN ('resolved', 'new_pick', 'milestone')),
    payload_json    JSONB NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX projector_announcements_event_idx ON projector_announcements (event_id, id DESC);

-- -----------------------------------------------------------------------------
-- 8. Fizetések, számlák és partnerjutalékok
-- -----------------------------------------------------------------------------

CREATE TABLE orders (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id                UUID NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
    organizer_id            UUID NOT NULL REFERENCES organizers(id) ON DELETE RESTRICT,
    plan_tier               TEXT NOT NULL CHECK (plan_tier IN ('standard', 'plus')),
    provider                TEXT NOT NULL CHECK (provider IN ('stripe', 'barion', 'manual')),
    provider_payment_id     TEXT UNIQUE,
    currency                TEXT NOT NULL DEFAULT 'HUF',
    subtotal_amount         INTEGER NOT NULL CHECK (subtotal_amount >= 0),
    discount_amount         INTEGER NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    total_amount            INTEGER NOT NULL CHECK (total_amount >= 0),
    coupon_id               UUID REFERENCES coupons(id) ON DELETE SET NULL,
    status                  TEXT NOT NULL DEFAULT 'pending'
                            CHECK (status IN ('pending', 'paid', 'failed', 'refunded')),

    -- Számlázási adatok (Számlázz.hu integrációhoz)
    billing_name            TEXT NOT NULL DEFAULT '',
    billing_zip             TEXT NOT NULL DEFAULT '',
    billing_city            TEXT NOT NULL DEFAULT '',
    billing_address         TEXT NOT NULL DEFAULT '',
    billing_tax_number      TEXT NOT NULL DEFAULT '',
    invoice_number          TEXT,
    invoice_pdf_url         TEXT,
    invoiced_at             TIMESTAMPTZ,

    paid_at                 TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX orders_event_idx ON orders (event_id, created_at DESC);
CREATE INDEX orders_organizer_idx ON orders (organizer_id, created_at DESC);

CREATE TABLE partner_commissions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    partner_id          UUID NOT NULL REFERENCES partners(id) ON DELETE CASCADE,
    order_id            UUID NOT NULL UNIQUE REFERENCES orders(id) ON DELETE CASCADE,
    commission_amount   INTEGER NOT NULL CHECK (commission_amount >= 0),
    currency            TEXT NOT NULL DEFAULT 'HUF',
    status              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'approved', 'paid', 'void')),
    paid_at             TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX partner_commissions_partner_idx ON partner_commissions (partner_id, status);

-- -----------------------------------------------------------------------------
-- 9. Esküvő utáni összefoglaló pillanatkép (GDPR törlés után is opcionális meta)
-- -----------------------------------------------------------------------------

CREATE TABLE event_summaries (
    event_id            UUID PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    summary_json        JSONB NOT NULL,     -- dobogó, statisztikák, legnagyobb meglepetés
    share_card_url      TEXT,
    emailed_at          TIMESTAMPTZ,
    couple_rating       SMALLINT CHECK (couple_rating BETWEEN 1 AND 5),
    couple_testimonial  TEXT,
    testimonial_public  BOOLEAN NOT NULL DEFAULT FALSE,
    generated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
