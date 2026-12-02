from __future__ import annotations

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from app.game.settlement import (
    GameError,
    close_prediction,
    extend_prediction_deadline,
    load_event_predictions,
    resolve_prediction,
    undo_prediction_result,
    void_prediction,
)
from app.services.auth import verify_access_pin

judge_bp = Blueprint("judge", __name__)


def _load_judge_context(token: str) -> tuple[dict, dict]:
    token_row = g.db.execute(
        """
        SELECT * FROM event_access_tokens
        WHERE token = %s AND role = 'judge' AND active = TRUE
        """,
        (token,),
    ).fetchone()
    if not token_row:
        abort(404, "Ez a bírói link érvénytelen vagy vissza lett vonva.")
    event = g.db.execute("SELECT * FROM events WHERE id = %s", (token_row["event_id"],)).fetchone()
    if not event:
        abort(404)
    g.db.execute("UPDATE event_access_tokens SET last_used_at = now() WHERE id = %s", (token_row["id"],))
    return token_row, event


@judge_bp.route("/biro/<token>", methods=["GET", "POST"])
def judge_panel(token: str):
    token_row, event = _load_judge_context(token)

    unlocked = session.get("judge_unlocked") or []
    needs_pin = bool(token_row.get("pin_hash")) and (str(token_row["id"]) not in unlocked)

    if needs_pin:
        if request.method == "POST" and request.form.get("action") == "unlock":
            pin = request.form.get("pin", "")
            if verify_access_pin(token_row, pin):
                unlocked = list(set(unlocked + [str(token_row["id"])]))
                session["judge_unlocked"] = unlocked
                return redirect(url_for("judge.judge_panel", token=token))
            flash("Hibás PIN-kód.", "error")
        return render_template("judge/pin_gate.html", event=event, token_row=token_row)

    if request.method == "POST":
        action = request.form.get("action", "")
        prediction_id = request.form.get("prediction_id", "")
        actor = f"Bíró: {token_row['label']}"
        try:
            if action == "close":
                close_prediction(g.db, event["id"], prediction_id)
                flash("Tippelés lezárva!", "success")
            elif action == "extend":
                extend_prediction_deadline(g.db, event["id"], prediction_id, minutes=15)
                flash("Határidő +15 perccel meghosszabbítva.", "success")
            elif action == "resolve":
                outcome_id = request.form.get("winning_outcome_id", "")
                res = resolve_prediction(g.db, event["id"], prediction_id, outcome_id, actor_label=actor)
                top_note = f" (legnagyobb: {res['top_winner_name']} +{res['top_points']} pont)" if res.get("top_winner_name") else ""
                flash(
                    f"Rögzítve: {res['winning_label_hu']} · {res['winners_count']} telitalálat{top_note}!",
                    "success",
                )
            elif action == "void":
                refunded = void_prediction(g.db, event["id"], prediction_id, actor_label=actor)
                flash(f"Kérdés érvénytelenítve — {refunded} tipp zsetonjai visszakerültek a vendégek keretébe.", "success")
            elif action == "undo":
                reverted = undo_prediction_result(g.db, event["id"], prediction_id, actor_label=actor)
                flash(f"Kiértékelés visszavonva ({reverted} tipp visszaállítva).", "success")
        except GameError as exc:
            flash(str(exc), "error")
        return redirect(url_for("judge.judge_panel", token=token))

    predictions = load_event_predictions(g.db, event["id"], include_finished=True)
    counts = {
        "open": sum(1 for p in predictions if p["status"] == "open"),
        "closed": sum(1 for p in predictions if p["status"] == "closed"),
        "resolved": sum(1 for p in predictions if p["status"] == "resolved"),
    }
    return render_template(
        "judge/panel.html",
        event=event,
        token_row=token_row,
        predictions=predictions,
        counts=counts,
    )
