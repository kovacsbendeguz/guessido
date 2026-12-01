from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from uuid import UUID

from psycopg.types.json import Jsonb

from app.game.logic import (
    cashout_for,
    estimated_pool_odds,
    payout_for,
    pool_payouts,
)


class GameError(ValueError):
    """Domain validation error safe to show directly to users."""


def _bump_live_version(db, event_id) -> None:
    db.execute(
        "UPDATE events SET live_version = live_version + 1, updated_at = now() WHERE id = %s",
        (event_id,),
    )


def _record_ledger(db, event_id, player_id, delta: int, reason: str, balance_after: int, pick_id=None, actor_label: str = "") -> None:
    db.execute(
        """
        INSERT INTO token_ledger (event_id, player_id, pick_id, delta, reason, balance_after, actor_label)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (event_id, player_id, pick_id, delta, reason, balance_after, actor_label),
    )


def _announce(db, event_id, kind: str, payload: dict) -> None:
    db.execute(
        """
        INSERT INTO projector_announcements (event_id, kind, payload_json)
        VALUES (%s, %s, %s)
        """,
        (event_id, kind, Jsonb(payload)),
    )


def sync_dynamic_guest_outcomes(db, event_id, player_id, display_name: str) -> None:
    """When a guest joins via QR, add them as an outcome on dynamic guest-picker pool questions."""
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
            INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, odds, linked_player_id, sort_order)
            VALUES (%s, %s, %s, %s, NULL, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            (event_id, pred["id"], display_name, display_name, player_id, next_order),
        )


def load_event_predictions(db, event_id, include_finished: bool = False) -> list[dict]:
    now = datetime.now(timezone.utc)
    if include_finished:
        preds = db.execute(
            """
            SELECT p.*,
                   COALESCE(pl.display_name, 'Pár') AS creator_name,
                   (SELECT count(*) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result NOT IN ('cancelled', 'cashed_out')) AS pick_count,
                   (SELECT COALESCE(sum(pk.stake), 0) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result NOT IN ('cancelled', 'cashed_out')) AS tokens_in_play
            FROM predictions p
            LEFT JOIN players pl ON pl.id = p.created_by_player_id
            WHERE p.event_id = %s
            ORDER BY
                CASE p.status WHEN 'open' THEN 0 WHEN 'closed' THEN 1 WHEN 'resolved' THEN 2 ELSE 3 END,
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
                   COALESCE(pl.display_name, 'Pár') AS creator_name,
                   (SELECT count(*) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result NOT IN ('cancelled', 'cashed_out')) AS pick_count,
                   (SELECT COALESCE(sum(pk.stake), 0) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result NOT IN ('cancelled', 'cashed_out')) AS tokens_in_play
            FROM predictions p
            LEFT JOIN players pl ON pl.id = p.created_by_player_id
            WHERE p.event_id = %s AND p.status IN ('open', 'closed')
            ORDER BY
                CASE WHEN p.status = 'open' AND p.closes_at > now() THEN 0 ELSE 1 END,
                p.featured DESC,
                p.closes_at ASC,
                p.sort_order ASC
            """,
            (event_id,),
        ).fetchall()

    if not preds:
        return []

    pred_ids = [p["id"] for p in preds]
    outcomes = db.execute(
        """
        SELECT o.*,
               COALESCE(sum(pk.stake) FILTER (WHERE pk.result NOT IN ('cancelled', 'cashed_out')), 0) AS pool_stake,
               count(pk.id) FILTER (WHERE pk.result NOT IN ('cancelled', 'cashed_out')) AS pick_count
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
        by_pred.setdefault(o["prediction_id"], []).append(o)

    for p in preds:
        p_outcomes = by_pred.get(p["id"], [])
        total_pool = sum(o["pool_stake"] for o in p_outcomes)
        for o in p_outcomes:
            o["pool_odds"] = (
                estimated_pool_odds(total_pool, o["pool_stake"])
                if p["pricing_model"] == "pool"
                else None
            )
            o["pool_share_pct"] = (
                round((o["pool_stake"] / total_pool) * 100) if total_pool > 0 else 0
            )
        p["outcomes"] = p_outcomes
        p["total_pool"] = total_pool
        p["accepting_picks"] = p["status"] == "open" and p["closes_at"] > now
    return preds


def load_single_prediction(db, event_id, prediction_id) -> dict | None:
    pred = db.execute(
        """
        SELECT p.*,
               COALESCE(pl.display_name, 'Pár') AS creator_name,
               (SELECT count(*) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result NOT IN ('cancelled', 'cashed_out')) AS pick_count,
               (SELECT COALESCE(sum(pk.stake), 0) FROM picks pk WHERE pk.prediction_id = p.id AND pk.result NOT IN ('cancelled', 'cashed_out')) AS tokens_in_play
        FROM predictions p
        LEFT JOIN players pl ON pl.id = p.created_by_player_id
        WHERE p.event_id = %s AND p.id = %s
        """,
        (event_id, prediction_id),
    ).fetchone()
    if not pred:
        return None
    outcomes = db.execute(
        """
        SELECT o.*,
               COALESCE(sum(pk.stake) FILTER (WHERE pk.result NOT IN ('cancelled', 'cashed_out')), 0) AS pool_stake,
               count(pk.id) FILTER (WHERE pk.result NOT IN ('cancelled', 'cashed_out')) AS pick_count
        FROM outcomes o
        LEFT JOIN picks pk ON pk.outcome_id = o.id
        WHERE o.prediction_id = %s
        GROUP BY o.id
        ORDER BY o.sort_order ASC, o.label_hu ASC
        """,
        (pred["id"],),
    ).fetchall()
    total_pool = sum(o["pool_stake"] for o in outcomes)
    for o in outcomes:
        o["pool_odds"] = (
            estimated_pool_odds(total_pool, o["pool_stake"])
            if pred["pricing_model"] == "pool"
            else None
        )
        o["pool_share_pct"] = round((o["pool_stake"] / total_pool) * 100) if total_pool > 0 else 0
    pred["outcomes"] = outcomes
    pred["total_pool"] = total_pool
    pred["accepting_picks"] = pred["status"] == "open" and pred["closes_at"] > datetime.now(timezone.utc)
    return pred


def place_pick(
    db,
    event: dict,
    player_id,
    prediction_id,
    outcome_id,
    stake: int,
    client_request_id: str | None = None,
) -> dict:
    min_stake = int(event["min_stake"])
    if stake < min_stake:
        raise GameError(f"A minimum tét {min_stake} zseton.")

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
            "SELECT id, display_name, balance, active FROM players WHERE id = %s AND event_id = %s FOR UPDATE",
            (player_id, event["id"]),
        ).fetchone()
        if not player or not player["active"]:
            raise GameError("Ez a játékosfiók nem aktív.")
        if player["balance"] < stake:
            raise GameError("Nincs elég zsetonod ehhez a tipphez.")

        pred = db.execute(
            """
            SELECT id, status, closes_at, pricing_model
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
            SELECT id, odds
            FROM outcomes
            WHERE id = %s AND prediction_id = %s AND event_id = %s
            """,
            (outcome_id, prediction_id, event["id"]),
        ).fetchone()
        if not outcome:
            raise GameError("Érvénytelen kimenetel.")

        if pred["pricing_model"] == "pool":
            totals = db.execute(
                """
                SELECT
                    COALESCE(sum(stake), 0) AS total_pool,
                    COALESCE(sum(stake) FILTER (WHERE outcome_id = %s), 0) AS side_pool
                FROM picks
                WHERE prediction_id = %s AND result = 'pending'
                """,
                (outcome_id, prediction_id),
            ).fetchone()
            locked_odds = estimated_pool_odds(totals["total_pool"], totals["side_pool"], stake) or Decimal("1.00")
        else:
            if outcome["odds"] is None:
                raise GameError("Ehhez a kimenetelhez nincs szorzó beállítva.")
            locked_odds = outcome["odds"]

        new_balance = player["balance"] - stake
        db.execute("UPDATE players SET balance = %s, last_seen_at = now() WHERE id = %s", (new_balance, player_id))
        pick = db.execute(
            """
            INSERT INTO picks (event_id, player_id, prediction_id, outcome_id, stake, locked_odds, client_request_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (event["id"], player_id, prediction_id, outcome_id, stake, locked_odds, req_uuid),
        ).fetchone()
        _record_ledger(
            db,
            event["id"],
            player_id,
            -stake,
            "pick_placed",
            new_balance,
            pick_id=pick["id"],
            actor_label=player["display_name"],
        )
        _bump_live_version(db, event["id"])
        return pick


def create_community_prediction(
    db,
    event: dict,
    player_id,
    question: str,
    resolution_rule: str,
    closes_at: datetime,
    backing_side: str,
    stake: int,
) -> dict:
    if not event["allow_community_picks"]:
        raise GameError("Ennél az esküvőnél a vendég-tippek létrehozása ki van kapcsolva.")
    question = question.strip()
    resolution_rule = resolution_rule.strip()
    if len(question) < 5 or len(question) > 180:
        raise GameError("A kérdés 5 és 180 karakter között legyen.")
    if len(resolution_rule) < 5 or len(resolution_rule) > 500:
        raise GameError("Az eldöntési szabály 5 és 500 karakter között legyen.")
    if closes_at <= datetime.now(timezone.utc):
        raise GameError("A lezárási időpontnak a jövőben kell lennie.")
    if backing_side not in ("Igen", "Nem"):
        raise GameError("Válaszd ki, melyik oldalt támogatod (Igen vagy Nem).")
    min_stake = int(event["min_stake"])
    if stake < min_stake:
        raise GameError(f"Az induló tét legalább {min_stake} zseton.")

    with db.transaction():
        player = db.execute(
            "SELECT id, display_name, balance, active FROM players WHERE id = %s AND event_id = %s FOR UPDATE",
            (player_id, event["id"]),
        ).fetchone()
        if not player or not player["active"]:
            raise GameError("Ez a játékosfiók nem aktív.")
        if player["balance"] < stake:
            raise GameError("Nincs elég zsetonod az induló téthez.")

        pred = db.execute(
            """
            INSERT INTO predictions (
                event_id, category, question_type, question_hu, question_en,
                resolution_rule_hu, resolution_rule_en, pricing_model, outcome_display,
                closes_at, is_community, created_by_player_id
            )
            VALUES (%s, 'vicces', 'yes_no', %s, %s, %s, %s, 'pool', 'cards', %s, TRUE, %s)
            RETURNING *
            """,
            (event["id"], question, question, resolution_rule, resolution_rule, closes_at, player_id),
        ).fetchone()

        yes_out = db.execute(
            """
            INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, odds, sort_order)
            VALUES (%s, %s, 'Igen', 'Yes', NULL, 1)
            RETURNING id
            """,
            (event["id"], pred["id"]),
        ).fetchone()
        no_out = db.execute(
            """
            INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, odds, sort_order)
            VALUES (%s, %s, 'Nem', 'No', NULL, 2)
            RETURNING id
            """,
            (event["id"], pred["id"]),
        ).fetchone()

        chosen_outcome_id = yes_out["id"] if backing_side == "Igen" else no_out["id"]
        new_balance = player["balance"] - stake
        db.execute("UPDATE players SET balance = %s, last_seen_at = now() WHERE id = %s", (new_balance, player_id))
        pick = db.execute(
            """
            INSERT INTO picks (event_id, player_id, prediction_id, outcome_id, stake, locked_odds)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (event["id"], player_id, pred["id"], chosen_outcome_id, stake, Decimal("1.00")),
        ).fetchone()
        _record_ledger(
            db,
            event["id"],
            player_id,
            -stake,
            "pick_placed",
            new_balance,
            pick_id=pick["id"],
            actor_label=player["display_name"],
        )
        _announce(
            db,
            event["id"],
            "new_pick",
            {
                "question_hu": question,
                "creator": player["display_name"],
                "stake": stake,
            },
        )
        _bump_live_version(db, event["id"])
        return pred


def cancel_pick(db, event: dict, player_id, pick_id) -> int:
    cancel_window = timedelta(seconds=int(event["cancel_window_seconds"]))
    now = datetime.now(timezone.utc)
    with db.transaction():
        pick = db.execute(
            """
            SELECT pk.*, p.status AS pred_status, p.closes_at
            FROM picks pk
            JOIN predictions p ON p.id = pk.prediction_id
            WHERE pk.id = %s AND pk.event_id = %s AND pk.player_id = %s
            FOR UPDATE OF pk
            """,
            (pick_id, event["id"], player_id),
        ).fetchone()
        if not pick:
            raise GameError("A tipp nem található.")
        if pick["result"] != "pending":
            raise GameError("Ezt a tippet már nem lehet visszavonni.")
        if pick["pred_status"] != "open" or pick["closes_at"] <= now:
            raise GameError("A kérdés lezárult, már nem vonható vissza.")
        if now - pick["created_at"] > cancel_window:
            raise GameError("Lejárt a 2 perces visszavonási időablak — használd a kiszállást (cashout).")

        player = db.execute(
            "SELECT id, display_name, balance FROM players WHERE id = %s FOR UPDATE",
            (player_id,),
        ).fetchone()
        new_balance = player["balance"] + pick["stake"]
        db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_balance, player_id))
        db.execute(
            "UPDATE picks SET result = 'cancelled', payout = %s, settled_at = now() WHERE id = %s",
            (pick["stake"], pick_id),
        )
        _record_ledger(
            db,
            event["id"],
            player_id,
            pick["stake"],
            "pick_cancelled",
            new_balance,
            pick_id=pick_id,
            actor_label=player["display_name"],
        )
        _bump_live_version(db, event["id"])
        return pick["stake"]


def compute_cashout_amount(db, pick: dict) -> int | None:
    if pick["result"] != "pending":
        return None
    if pick["pricing_model"] == "pool":
        totals = db.execute(
            """
            SELECT
                COALESCE(sum(stake), 0) AS total_pool,
                COALESCE(sum(stake) FILTER (WHERE outcome_id = %s), 0) AS side_pool
            FROM picks
            WHERE prediction_id = %s AND result = 'pending'
            """,
            (pick["outcome_id"], pick["prediction_id"]),
        ).fetchone()
        current_odds = estimated_pool_odds(totals["total_pool"], totals["side_pool"])
        if not current_odds:
            return None
        return cashout_for(pick["stake"], pick["locked_odds"], current_odds)
    current_odds = pick.get("current_outcome_odds") or pick["locked_odds"]
    return cashout_for(pick["stake"], pick["locked_odds"], current_odds)


def cashout_pick(db, event: dict, player_id, pick_id) -> int:
    if not event["allow_cashout"]:
        raise GameError("A korai kiszállás (cashout) ennél az esküvőnél ki van kapcsolva.")
    now = datetime.now(timezone.utc)
    with db.transaction():
        pick = db.execute(
            """
            SELECT pk.*, p.status AS pred_status, p.closes_at, p.pricing_model, o.odds AS current_outcome_odds
            FROM picks pk
            JOIN predictions p ON p.id = pk.prediction_id
            JOIN outcomes o ON o.id = pk.outcome_id
            WHERE pk.id = %s AND pk.event_id = %s AND pk.player_id = %s
            FOR UPDATE OF pk
            """,
            (pick_id, event["id"], player_id),
        ).fetchone()
        if not pick:
            raise GameError("A tipp nem található.")
        if pick["result"] != "pending":
            raise GameError("Ez a tipp már lezárult.")
        if pick["pred_status"] != "open" or pick["closes_at"] <= now:
            raise GameError("A kérdés lezárult, már nem lehet kiszállni.")

        amount = compute_cashout_amount(db, pick)
        if not amount:
            raise GameError("Jelenleg nem számolható kiszállási összeg.")

        player = db.execute(
            "SELECT id, display_name, balance FROM players WHERE id = %s FOR UPDATE",
            (player_id,),
        ).fetchone()
        new_balance = player["balance"] + amount
        db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_balance, player_id))
        db.execute(
            "UPDATE picks SET result = 'cashed_out', payout = %s, settled_at = now() WHERE id = %s",
            (amount, pick_id),
        )
        _record_ledger(
            db,
            event["id"],
            player_id,
            amount,
            "pick_cashed_out",
            new_balance,
            pick_id=pick_id,
            actor_label=player["display_name"],
        )
        _bump_live_version(db, event["id"])
        return amount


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
            SELECT id, question_hu, question_en, status, pricing_model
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
            raise GameError("Érvénytelen nyertes kimenetel.")

        pending = db.execute(
            """
            SELECT pk.id, pk.player_id, pk.outcome_id, pk.stake, pk.locked_odds, pl.display_name
            FROM picks pk
            JOIN players pl ON pl.id = pk.player_id
            WHERE pk.prediction_id = %s AND pk.event_id = %s AND pk.result = 'pending'
            ORDER BY pk.created_at ASC
            FOR UPDATE OF pk
            """,
            (prediction_id, event_id),
        ).fetchall()

        winners_count = 0
        top_winner_name = None
        top_payout = 0

        if pred["pricing_model"] == "pool":
            winning_ids = {pk["id"] for pk in pending if pk["outcome_id"] == winning_outcome_id}
            if not winning_ids:
                # Nobody backed the winning side -> refund every stake
                for pk in pending:
                    player = db.execute(
                        "SELECT balance FROM players WHERE id = %s FOR UPDATE",
                        (pk["player_id"],),
                    ).fetchone()
                    new_bal = player["balance"] + pk["stake"]
                    db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_bal, pk["player_id"]))
                    db.execute(
                        "UPDATE picks SET result = 'refunded', payout = %s, settled_at = now() WHERE id = %s",
                        (pk["stake"], pk["id"]),
                    )
                    _record_ledger(
                        db, event_id, pk["player_id"], pk["stake"], "pick_refunded", new_bal, pk["id"], actor_label
                    )
            else:
                payout_map = pool_payouts([(pk["id"], pk["stake"]) for pk in pending], winning_ids)
                for pk in pending:
                    if pk["id"] in winning_ids:
                        amount = payout_map[pk["id"]]
                        winners_count += 1
                        if amount > top_payout:
                            top_payout = amount
                            top_winner_name = pk["display_name"]
                        player = db.execute(
                            "SELECT balance FROM players WHERE id = %s FOR UPDATE",
                            (pk["player_id"],),
                        ).fetchone()
                        new_bal = player["balance"] + amount
                        db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_bal, pk["player_id"]))
                        db.execute(
                            "UPDATE picks SET result = 'won', payout = %s, settled_at = now() WHERE id = %s",
                            (amount, pk["id"]),
                        )
                        _record_ledger(
                            db, event_id, pk["player_id"], amount, "pick_won", new_bal, pk["id"], actor_label
                        )
                    else:
                        db.execute(
                            "UPDATE picks SET result = 'lost', payout = 0, settled_at = now() WHERE id = %s",
                            (pk["id"],),
                        )
        else:
            for pk in pending:
                if pk["outcome_id"] == winning_outcome_id:
                    amount = payout_for(pk["stake"], pk["locked_odds"])
                    winners_count += 1
                    if amount > top_payout:
                        top_payout = amount
                        top_winner_name = pk["display_name"]
                    player = db.execute(
                        "SELECT balance FROM players WHERE id = %s FOR UPDATE",
                        (pk["player_id"],),
                    ).fetchone()
                    new_bal = player["balance"] + amount
                    db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_bal, pk["player_id"]))
                    db.execute(
                        "UPDATE picks SET result = 'won', payout = %s, settled_at = now() WHERE id = %s",
                        (amount, pk["id"]),
                    )
                    _record_ledger(
                        db, event_id, pk["player_id"], amount, "pick_won", new_bal, pk["id"], actor_label
                    )
                else:
                    db.execute(
                        "UPDATE picks SET result = 'lost', payout = 0, settled_at = now() WHERE id = %s",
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
            "winners_count": winners_count,
            "total_picks": len(pending),
            "top_winner_name": top_winner_name,
            "top_payout": top_payout,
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

        pending = db.execute(
            """
            SELECT id, player_id, stake
            FROM picks
            WHERE prediction_id = %s AND event_id = %s AND result = 'pending'
            FOR UPDATE
            """,
            (prediction_id, event_id),
        ).fetchall()

        for pk in pending:
            player = db.execute(
                "SELECT balance FROM players WHERE id = %s FOR UPDATE",
                (pk["player_id"],),
            ).fetchone()
            new_bal = player["balance"] + pk["stake"]
            db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_bal, pk["player_id"]))
            db.execute(
                "UPDATE picks SET result = 'refunded', payout = %s, settled_at = now() WHERE id = %s",
                (pk["stake"], pk["id"]),
            )
            _record_ledger(
                db, event_id, pk["player_id"], pk["stake"], "pick_refunded", new_bal, pk["id"], actor_label
            )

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
        return len(pending)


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
            SELECT id, player_id, result, payout
            FROM picks
            WHERE prediction_id = %s AND event_id = %s AND result IN ('won', 'lost', 'refunded')
            FOR UPDATE
            """,
            (prediction_id, event_id),
        ).fetchall()

        for pk in settled:
            if pk["result"] in ("won", "refunded") and pk["payout"]:
                player = db.execute(
                    "SELECT balance FROM players WHERE id = %s FOR UPDATE",
                    (pk["player_id"],),
                ).fetchone()
                new_bal = player["balance"] - pk["payout"]
                db.execute("UPDATE players SET balance = %s WHERE id = %s", (new_bal, pk["player_id"]))
                _record_ledger(
                    db, event_id, pk["player_id"], -pk["payout"], "result_undone", new_bal, pk["id"], actor_label
                )
            db.execute(
                "UPDATE picks SET result = 'pending', payout = NULL, settled_at = NULL WHERE id = %s",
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


def leaderboard_rows(db, event_id, limit: int | None = None) -> list[dict]:
    sql = """
        SELECT
            pl.id,
            pl.display_name,
            pl.balance,
            pl.is_demo_player,
            count(pk.id) FILTER (WHERE pk.result = 'won') AS wins,
            count(pk.id) FILTER (WHERE pk.result NOT IN ('cancelled', 'cashed_out')) AS total_picks,
            COALESCE(sum(pk.stake) FILTER (WHERE pk.result = 'pending'), 0) AS in_play,
            DENSE_RANK() OVER (
                ORDER BY pl.balance DESC, count(pk.id) FILTER (WHERE pk.result = 'won') DESC
            ) AS rank
        FROM players pl
        LEFT JOIN picks pk ON pk.player_id = pl.id
        WHERE pl.event_id = %s AND pl.active = TRUE
        GROUP BY pl.id
        ORDER BY pl.balance DESC, wins DESC, lower(pl.display_name) ASC
    """
    params: list = [event_id]
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)
    return db.execute(sql, params).fetchall()


def player_position(db, event_id, player_id) -> int | None:
    rows = leaderboard_rows(db, event_id)
    for row in rows:
        if row["id"] == player_id:
            return int(row["rank"])
    return None
