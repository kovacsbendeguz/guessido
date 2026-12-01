from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import secrets
from pathlib import Path

from psycopg.types.json import Jsonb
from werkzeug.security import generate_password_hash

from app.config import DATA_DIR
from app.game.logic import generate_recovery_code
from app.game.settlement import place_pick, resolve_prediction


def seed_question_bank(db, bank_path: Path | None = None) -> int:
    path = bank_path or (DATA_DIR / "question_bank.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload.get("questions", [])
    with db.transaction():
        for idx, q in enumerate(questions, start=1):
            db.execute(
                """
                INSERT INTO question_templates (
                    id, category, question_type, default_pricing_model,
                    default_outcome_display, suggested_close_phase,
                    question_hu, question_en, resolution_rule_hu, resolution_rule_en,
                    default_outcomes_json, tags, sort_order, active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                ON CONFLICT (id) DO UPDATE SET
                    category = EXCLUDED.category,
                    question_type = EXCLUDED.question_type,
                    default_pricing_model = EXCLUDED.default_pricing_model,
                    default_outcome_display = EXCLUDED.default_outcome_display,
                    suggested_close_phase = EXCLUDED.suggested_close_phase,
                    question_hu = EXCLUDED.question_hu,
                    question_en = EXCLUDED.question_en,
                    resolution_rule_hu = EXCLUDED.resolution_rule_hu,
                    resolution_rule_en = EXCLUDED.resolution_rule_en,
                    default_outcomes_json = EXCLUDED.default_outcomes_json,
                    tags = EXCLUDED.tags,
                    sort_order = EXCLUDED.sort_order,
                    active = TRUE
                """,
                (
                    q["id"],
                    q["category"],
                    q["question_type"],
                    q["default_pricing_model"],
                    q["default_outcome_display"],
                    q["suggested_close_phase"],
                    q["question_hu"],
                    q["question_en"],
                    q["resolution_rule_hu"],
                    q["resolution_rule_en"],
                    Jsonb(q["default_outcomes"]),
                    q.get("tags", []),
                    idx,
                ),
            )
    return len(questions)


def seed_demo_event(db) -> dict | None:
    """Create a rich, public no-signup demo wedding at /e/demo-eskuvo if absent."""
    existing = db.execute("SELECT * FROM events WHERE lower(slug) = 'demo-eskuvo'").fetchone()
    if existing:
        return existing

    with db.transaction():
        demo_org = db.execute(
            "SELECT * FROM organizers WHERE lower(email) = 'demo@guessido.com'"
        ).fetchone()
        if not demo_org:
            demo_org = db.execute(
                """
                INSERT INTO organizers (email, email_verified, password_hash, display_name, account_type)
                VALUES ('demo@guessido.com', TRUE, %s, 'Anna & Bence (Demó)', 'couple')
                RETURNING *
                """,
                (generate_password_hash("demo-eskuvo-2027"),),
            ).fetchone()

        event = db.execute(
            """
            INSERT INTO events (
                organizer_id, slug, title, partner_a_name, partner_b_name,
                event_date, venue_name, expected_guests, schedule_json,
                theme_key, welcome_message_hu, welcome_message_en,
                starting_balance, min_stake, allow_community_picks, allow_cashout,
                embed_enabled, status, plan_tier, max_guests, is_public_demo
            )
            VALUES (
                %s, 'demo-eskuvo', 'Anna & Bence', 'Anna', 'Bence',
                %s, 'Napfény Pajta · Balatonfelvidék', 120, %s,
                'terracotta',
                'Üdv az élő demó esküvőn! Tippelj bátran ingyenes játékzsetonokkal.',
                'Welcome to the live demo wedding! Make predictions with free play tokens.',
                1000, 10, TRUE, TRUE,
                TRUE, 'live', 'plus', 1000, TRUE
            )
            RETURNING *
            """,
            (
                demo_org["id"],
                date.today() + timedelta(days=30),
                Jsonb(
                    {
                        "ceremony_start": "16:00",
                        "dinner_start": "18:30",
                        "speeches_start": "19:15",
                        "first_dance": "21:00",
                        "cake_cutting": "22:30",
                        "midnight_dance": "23:55",
                    }
                ),
            ),
        ).fetchone()

        # Predictable demo tokens for judge and projector showcase
        db.execute(
            """
            INSERT INTO event_access_tokens (event_id, role, label, token)
            VALUES
                (%s, 'judge', 'Demó Bíró (Tanú)', 'demo-biro-2027'),
                (%s, 'projector', 'Demó Kivetítő', 'demo-kivetito-2027')
            ON CONFLICT (token) DO NOTHING
            """,
            (event["id"], event["id"]),
        )

        # Pick 7 crowd-favorite templates for the demo wedding
        selected_ids = [
            "szertartas_01",
            "beszedek_01",
            "etel_01",
            "menyasszonytanc_01",
            "ejfeli_menu_01",
            "zene_02",
            "vicces_01",
        ]
        templates = db.execute(
            "SELECT * FROM question_templates WHERE id = ANY(%s)",
            (selected_ids,),
        ).fetchall()
        tpl_by_id = {t["id"]: t for t in templates}

        now = datetime.now(timezone.utc)
        created_preds: list[tuple[dict, list[dict]]] = []
        for idx, tid in enumerate(selected_ids):
            tpl = tpl_by_id.get(tid)
            if not tpl:
                continue
            closes_at = now + timedelta(days=30, hours=idx)
            pred = db.execute(
                """
                INSERT INTO predictions (
                    event_id, template_id, category, question_type,
                    question_hu, question_en, resolution_rule_hu, resolution_rule_en,
                    pricing_model, outcome_display, closes_at, featured, sort_order
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    event["id"],
                    tpl["id"],
                    tpl["category"],
                    tpl["question_type"],
                    tpl["question_hu"],
                    tpl["question_en"],
                    tpl["resolution_rule_hu"],
                    tpl["resolution_rule_en"],
                    tpl["default_pricing_model"],
                    tpl["default_outcome_display"],
                    closes_at,
                    idx == 0,
                    idx + 1,
                ),
            ).fetchone()
            outs = []
            for o_idx, o in enumerate(tpl["default_outcomes_json"], start=1):
                odds_val = o["odds"] if tpl["default_pricing_model"] == "fixed" else None
                row = db.execute(
                    """
                    INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, odds, sort_order)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (event["id"], pred["id"], o["label_hu"], o["label_en"], odds_val, o_idx),
                ).fetchone()
                outs.append(row)
            created_preds.append((pred, outs))

        # Seed realistic demo players
        demo_names = [
            "Szabó Eszter",
            "Kovács Marci",
            "Tóth Zsófia",
            "Nagy Gábor (Tanú)",
            "Horváth Dóri",
            "Varga Bálint",
        ]
        demo_players = []
        for name in demo_names:
            rec_token = secrets.token_urlsafe(18)
            token_hash = hashlib.sha256(rec_token.encode()).hexdigest()
            pl = db.execute(
                """
                INSERT INTO players (event_id, display_name, recovery_code, recovery_token_hash, balance, is_demo_player)
                VALUES (%s, %s, %s, %s, 1000, TRUE)
                RETURNING *
                """,
                (event["id"], name, generate_recovery_code(), token_hash),
            ).fetchone()
            demo_players.append(pl)

    # Place realistic picks outside the initial transaction using the actual game engine!
    if created_preds and demo_players:
        # Resolve the last question's sibling or 1st question? Keep 1st open, resolve #6 (Reptér) for live summary/projector flavor
        for p_idx, (pred, outs) in enumerate(created_preds):
            for pl_idx, pl in enumerate(demo_players):
                chosen = outs[(p_idx + pl_idx) % len(outs)]
                stake = 100 + ((pl_idx * 50) % 250)
                try:
                    place_pick(db, event, pl["id"], pred["id"], chosen["id"], stake)
                except Exception:
                    pass
        if len(created_preds) >= 6:
            pred_repter, outs_repter = created_preds[5]
            try:
                resolve_prediction(db, event["id"], pred_repter["id"], outs_repter[0]["id"], actor_label="Bíró: Gábor")
            except Exception:
                pass

    return event
