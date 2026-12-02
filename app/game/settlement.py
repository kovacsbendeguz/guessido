from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from psycopg.types.json import Jsonb

from app.game.logic import (
    DEFAULT_MAX_TOKENS_PER_PICK,
    effective_token_budget,
    points_for,
)


class GameError(ValueError):
    """Domain validation error safe to show directly to users."""


def _bump_live_version(db, event_id) -> None:
    db.execute(
        "UPDATE events SET live_version = live_version + 1, updated_at = now() WHERE id = %s",
        (event_id,),
    )


def _announce(db, event_id, kind: str, payload: dict) -> None:
    db.execute(
        """
        INSERT INTO projector_announcements (event_id, kind, payload_json)
        VALUES (%s, %s, %s)
        """,
        (event_id, kind, Jsonb(payload)),
    )


def get_event_token_budget(db, event: dict) -> int:
    pred_count = db.execute(
        "SELECT count(*) AS count FROM predictions WHERE event_id = %s AND status != 'void'",
        (event["id"],),
    ).fetchone()["count"]
    return effective_token_budget(event, pred_count)


def get_player_token_stats(db, event: dict, player_id) -> dict:
    budget = get_event_token_budget(db, event)
    spent = db.execute(
        """
        SELECT COALESCE(sum(tokens), 0) AS spent
        FROM picks
        WHERE event_id = %s AND player_id = %s AND result != 'void'
        """,
        (event["id"], player_id),
    ).fetchone()["spent"]
    spent_int = int(spent or 0)
    return {
        "budget": budget,
        "spent": spent_int,
        "remaining": max(0, budget - spent_int),
    }


def sync_dynamic_guest_outcomes(db, event_id, player_id, display_name: str) -> None:
    """When a guest joins via QR, add them as an option on dynamic guest-picker questions."""
    dynamic_preds = db.execute(
        """
        SELECT id
        FROM predictions
        WHERE event_id = %s AND dynamic_guest_list = TRUE AND status = 'open'
        """,
        (event_id,),
    ).fetchall()
    for pred in dynamic_preds:
        existing = db.execute(
            "SELECT 1 FROM outcomes WHERE prediction_id = %s AND (linked_player_id = %s OR lower(label_hu) = lower(%s))",
            (pred["id"], player_id, display_name),
        ).fetchone()
        if existing:
            continue
        next_order = db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 AS next_order FROM outcomes WHERE prediction_id = %s",
            (pred["id"],),
        ).fetchone()["next_order"]
        db.execute(
            """
            INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, linked_player_id, sort_order)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            (event_id, pred["id"], display_name, display_name, player_id, next_order),
        )


def _attach_prediction_details(
    db,
    preds: list[dict],
    player_id=None,
    include_closed_picks: bool = True,
) -> list[dict]:
    if not preds:
        return []

    now = datetime.now(timezone.utc)
    pred_ids = [p["id"] for p in preds]

    outcomes = db.execute(
        """
        SELECT o.*,
               COALESCE(sum(pk.tokens) FILTER (WHERE pk.result != 'void'), 0) AS tokens_total,
               count(pk.id) FILTER (WHERE pk.result != 'void') AS pick_count
        FROM outcomes o
        LEFT JOIN picks pk ON pk.outcome_id = o.id
        WHERE o.prediction_id = ANY(%s)
        GROUP BY o.id
        ORDER BY o.sort_order ASC, o.label_hu ASC
        """,
        (pred_ids,),
    ).fetchall()

    by_pred: dict = {}
    for o in outcomes:
        o["backers"] = []
        by_pred.setdefault(o["prediction_id"], []).append(o)

    my_picks_by_pred: dict = {}
    if player_id:
        my_rows = db.execute(
            """
            SELECT pk.prediction_id, pk.outcome_id, pk.tokens, pk.result, pk.points_awarded,
                   o.label_hu AS outcome_hu, o.label_en AS outcome_en
            FROM picks pk
            JOIN outcomes o ON o.id = pk.outcome_id
            WHERE pk.player_id = %s AND pk.prediction_id = ANY(%s)
            """,
            (player_id, pred_ids),
        ).fetchall()
        my_picks_by_pred = {r["prediction_id"]: r for r in my_rows}

    revealed_pred_ids = [
        p["id"]
        for p in preds
        if not (p["status"] == "open" and p["closes_at"] > now)
    ]
    if include_closed_picks and revealed_pred_ids:
        backer_rows = db.execute(
            """
            SELECT pk.prediction_id, pk.outcome_id, pk.player_id, pk.tokens,
                   pk.result, pk.points_awarded, pl.display_name
            FROM picks pk
            JOIN players pl ON pl.id = pk.player_id
            WHERE pk.prediction_id = ANY(%s) AND pk.result != 'void' AND pl.active = TRUE
            ORDER BY pk.tokens DESC, lower(pl.display_name) ASC
            """,
            (revealed_pred_ids,),
        ).fetchall()
        by_outcome: dict = {}
        for row in backer_rows:
            by_outcome.setdefault(row["outcome_id"], []).append(
                {
                    "player_id": row["player_id"],
                    "name": row["display_name"],
                    "tokens": int(row["tokens"]),
                    "result": row["result"],
                    "points_awarded": row["points_awarded"],
                }
            )
        for o in outcomes:
            o["backers"] = by_outcome.get(o["id"], [])

    for p in preds:
        p_outcomes = by_pred.get(p["id"], [])
        p["outcomes"] = p_outcomes
        p["accepting_picks"] = p["status"] == "open" and p["closes_at"] > now
        p["my_pick"] = my_picks_by_pred.get(p["id"])
        p["winning_outcome"] = next(
            (o for o in p_outcomes if o["id"] == p.get("resolved_outcome_id")),
            None,
        )
    return preds


def load_event_predictions(
    db,
    event_id,
    include_finished: bool = False,
    player_id=None,
    include_closed_picks: bool = True,
) -> list[dict]:
    if include_finished:
        preds = db.execute(
            """
            SELECT p.*,
                   (SELECT count(*) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result != 'void') AS pick_count,
                   (SELECT COALESCE(sum(pk.tokens), 0) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result != 'void') AS tokens_in_play
            FROM predictions p
            WHERE p.event_id = %s
            ORDER BY
                CASE
                    WHEN p.status = 'open' AND p.closes_at > now() THEN 0
                    WHEN p.status IN ('open', 'closed') THEN 1
                    WHEN p.status = 'resolved' THEN 2
                    ELSE 3
                END,
                p.featured DESC,
                p.closes_at ASC,
                p.sort_order ASC
            """,
            (event_id,),
        ).fetchall()
    else:
        preds = db.execute(
            """
            SELECT p.*,
                   (SELECT count(*) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result != 'void') AS pick_count,
                   (SELECT COALESCE(sum(pk.tokens), 0) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result != 'void') AS tokens_in_play
            FROM predictions p
            WHERE p.event_id = %s AND p.status IN ('open', 'closed')
            ORDER BY
                CASE WHEN p.status = 'open' AND p.closes_at > now() THEN 0 ELSE 1 END,
                p.featured DESC,
                p.closes_at ASC,
                p.sort_order ASC
            """,
            (event_id,),
        ).fetchall()

    return _attach_prediction_details(
        db,
        preds,
        player_id=player_id,
        include_closed_picks=include_closed_picks,
    )


def load_single_prediction(db, event_id, prediction_id, player_id=None) -> dict | None:
    pred = db.execute(
        """
        SELECT p.*,
               (SELECT count(*) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result != 'void') AS pick_count,
               (SELECT COALESCE(sum(pk.tokens), 0) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result != 'void') AS tokens_in_play
        FROM predictions p
        WHERE p.event_id = %s AND p.id = %s
        """,
        (event_id, prediction_id),
    ).fetchone()
    if not pred:
        return None
    return _attach_prediction_details(db, [pred], player_id=player_id, include_closed_picks=True)[0]


def save_pick(
    db,
    event: dict,
    player_id,
    prediction_id,
    outcome_id,
    tokens: int,
    client_request_id: str | None = None,
) -> dict:
    max_tokens = int(event.get("max_tokens_per_pick") or DEFAULT_MAX_TOKENS_PER_PICK)
    if tokens < 1 or tokens > max_tokens:
        raise GameError(f"Kérdésenként 1 és {max_tokens} közötti zsetont tehetsz fel.")

    req_uuid = None
    if client_request_id:
        try:
            req_uuid = str(UUID(client_request_id))
        except ValueError:
            req_uuid = None

    with db.transaction():
        if req_uuid:
            duplicate = db.execute(
                """
                SELECT * FROM picks
                WHERE event_id = %s AND player_id = %s AND client_request_id = %s
                """,
                (event["id"], player_id, req_uuid),
            ).fetchone()
            if duplicate:
                return duplicate

        player = db.execute(
            "SELECT id, display_name, active FROM players WHERE id = %s AND event_id = %s FOR UPDATE",
            (player_id, event["id"]),
        ).fetchone()
        if not player or not player["active"]:
            raise GameError("Ez a játékosfiók nem aktív.")

        pred = db.execute(
            """
            SELECT id, status, closes_at, points_per_token
            FROM predictions
            WHERE id = %s AND event_id = %s
            FOR UPDATE
            """,
            (prediction_id, event["id"]),
        ).fetchone()
        if not pred:
            raise GameError("A kérdés nem található.")
        if pred["status"] != "open" or pred["closes_at"] <= datetime.now(timezone.utc):
            raise GameError("Erre a kérdésre már lezárult a tippelés.")

        outcome = db.execute(
            """
            SELECT id
            FROM outcomes
            WHERE id = %s AND prediction_id = %s AND event_id = %s
            """,
            (outcome_id, prediction_id, event["id"]),
        ).fetchone()
        if not outcome:
            raise GameError("Érvénytelen válaszlehetőség.")

        budget = get_event_token_budget(db, event)
        spent_other = db.execute(
            """
            SELECT COALESCE(sum(tokens), 0) AS spent
            FROM picks
            WHERE event_id = %s AND player_id = %s AND result != 'void' AND prediction_id != %s
            """,
            (event["id"], player_id, prediction_id),
        ).fetchone()["spent"]
        available = budget - int(spent_other or 0)
        if tokens > available:
            raise GameError(
                f"Nincs elég szabad zsetonod (jelenleg {max(0, available)} szabad). "
                "Vegyél vissza zsetont egy másik nyitott kérdésről, vagy válassz kisebb tétet!"
            )

        pick = db.execute(
            """
            INSERT INTO picks (event_id, player_id, prediction_id, outcome_id, tokens, client_request_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (player_id, prediction_id) DO UPDATE SET
                outcome_id = EXCLUDED.outcome_id,
                tokens = EXCLUDED.tokens,
                result = 'pending',
                points_awarded = NULL,
                client_request_id = EXCLUDED.client_request_id,
                updated_at = now(),
                settled_at = NULL
            RETURNING *
            """,
            (event["id"], player_id, prediction_id, outcome_id, tokens, req_uuid),
        ).fetchone()
        db.execute("UPDATE players SET last_seen_at = now() WHERE id = %s", (player_id,))
        _bump_live_version(db, event["id"])
        return pick


def remove_pick(db, event: dict, player_id, prediction_id) -> int:
    with db.transaction():
        pred = db.execute(
            "SELECT id, status, closes_at FROM predictions WHERE id = %s AND event_id = %s FOR UPDATE",
            (prediction_id, event["id"]),
        ).fetchone()
        if not pred:
            raise GameError("A kérdés nem található.")
        if pred["status"] != "open" or pred["closes_at"] <= datetime.now(timezone.utc):
            raise GameError("A kérdés már lezárult, a tipp nem módosítható.")

        deleted = db.execute(
            """
            DELETE FROM picks
            WHERE event_id = %s AND player_id = %s AND prediction_id = %s AND result = 'pending'
            RETURNING tokens
            """,
            (event["id"], player_id, prediction_id),
        ).fetchone()
        if not deleted:
            raise GameError("Nincs aktív tipped erre a kérdésre.")

        db.execute("UPDATE players SET last_seen_at = now() WHERE id = %s", (player_id,))
        _bump_live_version(db, event["id"])
        return int(deleted["tokens"])


def close_prediction(db, event_id, prediction_id) -> None:
    with db.transaction():
        pred = db.execute(
            "SELECT id, status FROM predictions WHERE id = %s AND event_id = %s FOR UPDATE",
            (prediction_id, event_id),
        ).fetchone()
        if not pred:
            raise GameError("A kérdés nem található.")
        if pred["status"] != "open":
            raise GameError("Csak nyitott kérdés zárható le.")
        db.execute(
            "UPDATE predictions SET status = 'closed', closes_at = LEAST(closes_at, now()), updated_at = now() WHERE id = %s",
            (prediction_id,),
        )
        _bump_live_version(db, event_id)


def extend_prediction_deadline(db, event_id, prediction_id, minutes: int = 15) -> None:
    with db.transaction():
        pred = db.execute(
            "SELECT id, status, closes_at FROM predictions WHERE id = %s AND event_id = %s FOR UPDATE",
            (prediction_id, event_id),
        ).fetchone()
        if not pred or pred["status"] not in ("open", "closed"):
            raise GameError("Ez a kérdés már nem hosszabbítható.")
        base = max(pred["closes_at"], datetime.now(timezone.utc))
        new_close = base + timedelta(minutes=minutes)
        db.execute(
            "UPDATE predictions SET status = 'open', closes_at = %s, updated_at = now() WHERE id = %s",
            (new_close, prediction_id),
        )
        _bump_live_version(db, event_id)


def resolve_prediction(db, event_id, prediction_id, winning_outcome_id, actor_label: str = "Pár") -> dict:
    with db.transaction():
        pred = db.execute(
            """
            SELECT id, question_hu, question_en, status, points_per_token
            FROM predictions
            WHERE id = %s AND event_id = %s
            FOR UPDATE
            """,
            (prediction_id, event_id),
        ).fetchone()
        if not pred:
            raise GameError("A kérdés nem található.")
        if pred["status"] not in ("open", "closed"):
            raise GameError("Ez a kérdés már ki lett értékelve vagy érvénytelenítve.")

        winning_outcome = db.execute(
            "SELECT id, label_hu, label_en FROM outcomes WHERE id = %s AND prediction_id = %s AND event_id = %s",
            (winning_outcome_id, prediction_id, event_id),
        ).fetchone()
        if not winning_outcome:
            raise GameError("Érvénytelen nyertes válaszlehetőség.")

        pending = db.execute(
            """
            SELECT pk.id, pk.player_id, pk.outcome_id, pk.tokens, pl.display_name
            FROM picks pk
            JOIN players pl ON pl.id = pk.player_id
            WHERE pk.prediction_id = %s AND pk.event_id = %s AND pk.result = 'pending'
            ORDER BY pk.created_at ASC
            FOR UPDATE OF pk
            """,
            (prediction_id, event_id),
        ).fetchall()

        winners_count = 0
        top_points = 0
        top_winners: list[str] = []

        for pk in pending:
            if pk["outcome_id"] == winning_outcome_id:
                pts = points_for(int(pk["tokens"]), int(pred["points_per_token"]))
                winners_count += 1
                if pts > top_points:
                    top_points = pts
                    top_winners = [pk["display_name"]]
                elif pts == top_points:
                    top_winners.append(pk["display_name"])

                db.execute(
                    "UPDATE players SET points = points + %s WHERE id = %s",
                    (pts, pk["player_id"]),
                )
                db.execute(
                    "UPDATE picks SET result = 'won', points_awarded = %s, settled_at = now() WHERE id = %s",
                    (pts, pk["id"]),
                )
            else:
                db.execute(
                    "UPDATE picks SET result = 'lost', points_awarded = 0, settled_at = now() WHERE id = %s",
                    (pk["id"],),
                )

        db.execute(
            """
            UPDATE predictions
            SET status = 'resolved',
                resolved_outcome_id = %s,
                resolved_at = now(),
                resolved_by_label = %s,
                closes_at = LEAST(closes_at, now()),
                updated_at = now()
            WHERE id = %s
            """,
            (winning_outcome_id, actor_label, prediction_id),
        )
        announcement = {
            "prediction_id": str(prediction_id),
            "question_hu": pred["question_hu"],
            "question_en": pred["question_en"] or pred["question_hu"],
            "winning_label_hu": winning_outcome["label_hu"],
            "winning_label_en": winning_outcome["label_en"] or winning_outcome["label_hu"],
            "points_per_token": int(pred["points_per_token"]),
            "winners_count": winners_count,
            "total_picks": len(pending),
            "top_winner_name": ", ".join(top_winners[:3]) if top_winners else None,
            "top_points": top_points,
        }
        _announce(db, event_id, "resolved", announcement)
        _bump_live_version(db, event_id)
        return announcement


def void_prediction(db, event_id, prediction_id, actor_label: str = "Pár") -> int:
    with db.transaction():
        pred = db.execute(
            "SELECT id, status FROM predictions WHERE id = %s AND event_id = %s FOR UPDATE",
            (prediction_id, event_id),
        ).fetchone()
        if not pred:
            raise GameError("A kérdés nem található.")
        if pred["status"] not in ("open", "closed"):
            raise GameError("Csak nyitott vagy lezárt kérdés érvényteleníthető.")

        updated = db.execute(
            """
            UPDATE picks
            SET result = 'void', points_awarded = 0, settled_at = now()
            WHERE prediction_id = %s AND event_id = %s AND result = 'pending'
            RETURNING id
            """,
            (prediction_id, event_id),
        ).fetchall()

        db.execute(
            """
            UPDATE predictions
            SET status = 'void',
                resolved_outcome_id = NULL,
                resolved_at = now(),
                resolved_by_label = %s,
                updated_at = now()
            WHERE id = %s
            """,
            (actor_label, prediction_id),
        )
        _bump_live_version(db, event_id)
        return len(updated)


def undo_prediction_result(db, event_id, prediction_id, actor_label: str = "Pár") -> int:
    with db.transaction():
        pred = db.execute(
            "SELECT id, status FROM predictions WHERE id = %s AND event_id = %s FOR UPDATE",
            (prediction_id, event_id),
        ).fetchone()
        if not pred:
            raise GameError("A kérdés nem található.")
        if pred["status"] not in ("resolved", "void"):
            raise GameError("Csak kiértékelt vagy érvénytelenített kérdés vonható vissza.")

        settled = db.execute(
            """
            SELECT id, player_id, result, points_awarded
            FROM picks
            WHERE prediction_id = %s AND event_id = %s AND result IN ('won', 'lost', 'void')
            FOR UPDATE
            """,
            (prediction_id, event_id),
        ).fetchall()

        for pk in settled:
            if pk["result"] == "won" and pk["points_awarded"]:
                db.execute(
                    "UPDATE players SET points = GREATEST(0, points - %s) WHERE id = %s",
                    (pk["points_awarded"], pk["player_id"]),
                )
            db.execute(
                "UPDATE picks SET result = 'pending', points_awarded = NULL, settled_at = NULL WHERE id = %s",
                (pk["id"],),
            )

        db.execute(
            """
            UPDATE predictions
            SET status = 'closed',
                resolved_outcome_id = NULL,
                resolved_at = NULL,
                resolved_by_label = '',
                updated_at = now()
            WHERE id = %s
            """,
            (prediction_id,),
        )
        _bump_live_version(db, event_id)
        return len(settled)


def leaderboard_rows(
    db,
    event_id,
    limit: int | None = None,
    include_breakdown: bool = False,
) -> list[dict]:
    sql = """
        SELECT
            pl.id,
            pl.display_name,
            pl.points,
            pl.is_demo_player,
            count(pk.id) FILTER (WHERE pk.result = 'won') AS wins,
            count(pk.id) FILTER (WHERE pk.result = 'won' AND pr.points_per_token = 3) AS jackpot_wins,
            count(pk.id) FILTER (WHERE pk.result != 'void') AS total_picks,
            COALESCE(sum(pk.tokens) FILTER (WHERE pk.result != 'void'), 0) AS tokens_used,
            DENSE_RANK() OVER (
                ORDER BY
                    pl.points DESC,
                    count(pk.id) FILTER (WHERE pk.result = 'won') DESC,
                    count(pk.id) FILTER (WHERE pk.result = 'won' AND pr.points_per_token = 3) DESC
            ) AS rank
        FROM players pl
        LEFT JOIN picks pk ON pk.player_id = pl.id
        LEFT JOIN predictions pr ON pr.id = pk.prediction_id
        WHERE pl.event_id = %s AND pl.active = TRUE
        GROUP BY pl.id
        ORDER BY pl.points DESC, wins DESC, jackpot_wins DESC, lower(pl.display_name) ASC
    """
    params: list = [event_id]
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)
    rows = db.execute(sql, params).fetchall()

    if include_breakdown and rows:
        player_ids = [r["id"] for r in rows]
        now = datetime.now(timezone.utc)
        detail_rows = db.execute(
            """
            SELECT pk.player_id, pk.tokens, pk.result, pk.points_awarded,
                   pr.question_hu, pr.question_en, pr.points_per_token, pr.status AS pred_status,
                   o.label_hu AS outcome_hu, o.label_en AS outcome_en
            FROM picks pk
            JOIN predictions pr ON pr.id = pk.prediction_id
            JOIN outcomes o ON o.id = pk.outcome_id
            WHERE pk.event_id = %s
              AND pk.player_id = ANY(%s)
              AND pk.result != 'void'
              AND (pr.status IN ('closed', 'resolved') OR pr.closes_at <= %s)
            ORDER BY pr.resolved_at DESC NULLS FIRST, pr.closes_at DESC
            """,
            (event_id, player_ids, now),
        ).fetchall()
        by_player: dict = {}
        for d in detail_rows:
            by_player.setdefault(d["player_id"], []).append(d)
        for r in rows:
            r["breakdown"] = by_player.get(r["id"], [])
    else:
        for r in rows:
            r["breakdown"] = []

    return rows


def player_position(db, event_id, player_id) -> int | None:
    rows = leaderboard_rows(db, event_id)
    for row in rows:
        if row["id"] == player_id:
            return int(row["rank"])
    return None
