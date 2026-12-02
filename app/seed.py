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
from app.game.settlement import close_prediction, resolve_prediction, save_pick


def seed_question_bank(db, bank_path: Path | None = None) -> int:
    path = bank_path or (DATA_DIR / "question_bank.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload.get("questions", [])
    with db.transaction():
        for idx, q in enumerate(questions, start=1):
            db.execute(
                """
                INSERT INTO question_templates (
                    id, category, question_type, points_per_token,
                    default_outcome_display, suggested_close_phase,
                    question_hu, question_en, resolution_rule_hu, resolution_rule_en,
                    default_outcomes_json, tags, sort_order, active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                ON CONFLICT (id) DO UPDATE SET
                    category = EXCLUDED.category,
                    question_type = EXCLUDED.question_type,
                    points_per_token = EXCLUDED.points_per_token,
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
                    int(q["points_per_token"]),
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
                token_budget, max_tokens_per_pick,
                embed_enabled, status, plan_tier, max_guests, is_public_demo
            )
            VALUES (
                %s, 'demo-eskuvo', 'Anna & Bence', 'Anna', 'Bence',
                %s, 'Napfény Pajta · Balatonfelvidék', 120, %s,
                'terracotta',
                'Üdv az élő demó esküvőn! Tippelj bátran 1–3 ingyenes zsetonnal!',
                'Welcome to the live demo wedding! Place 1–3 free tokens on each question!',
                15, 3,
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

        # Mix of ★ (1pt), ★★ (2pt), and ★★★ (3pt) questions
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
                    points_per_token, outcome_display, closes_at, featured, sort_order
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
                    tpl["points_per_token"],
                    tpl["default_outcome_display"],
                    closes_at,
                    idx == 0,
                    idx + 1,
                ),
            ).fetchone()
            outs = []
            for o_idx, o in enumerate(tpl["default_outcomes_json"], start=1):
                row = db.execute(
                    """
                    INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, sort_order)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (event["id"], pred["id"], o["label_hu"], o["label_en"], o_idx),
                ).fetchone()
                outs.append(row)
            created_preds.append((pred, outs))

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
                INSERT INTO players (event_id, display_name, recovery_code, recovery_token_hash, points, is_demo_player)
                VALUES (%s, %s, %s, %s, 0, TRUE)
                RETURNING *
                """,
                (event["id"], name, generate_recovery_code(), token_hash),
            ).fetchone()
            demo_players.append(pl)

    if created_preds and demo_players:
        for p_idx, (pred, outs) in enumerate(created_preds):
            for pl_idx, pl in enumerate(demo_players):
                chosen = outs[(p_idx + pl_idx) % len(outs)]
                tokens = 1 + ((p_idx + pl_idx) % 3)
                try:
                    save_pick(db, event, pl["id"], pred["id"], chosen["id"], tokens)
                except Exception:
                    pass
        # Close one question (so pick-reveal is visible!) and resolve two for live Story Leaderboard flavor
        if len(created_preds) >= 7:
            try:
                close_prediction(db, event["id"], created_preds[4][0]["id"])
            except Exception:
                pass
            try:
                resolve_prediction(db, event["id"], created_preds[5][0]["id"], created_preds[5][1][0]["id"], actor_label="Bíró: Gábor")
            except Exception:
                pass
            try:
                resolve_prediction(db, event["id"], created_preds[6][0]["id"], created_preds[6][1][0]["id"], actor_label="Bíró: Gábor")
            except Exception:
                pass

    return event
