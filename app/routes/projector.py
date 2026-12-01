from __future__ import annotations

import json
import time

from flask import Blueprint, Response, abort, current_app, g, jsonify, render_template, stream_with_context, url_for

from app.db import connect
from app.game.settlement import leaderboard_rows, load_event_predictions
from app.services.pdf_cards import generate_qr_svg

projector_bp = Blueprint("projector", __name__)


def _projector_event_or_404(token: str) -> tuple[dict, dict]:
    token_row = g.db.execute(
        "SELECT * FROM event_access_tokens WHERE token = %s AND role = 'projector' AND active = TRUE",
        (token,),
    ).fetchone()
    if not token_row:
        abort(404, "Ez a kivetítő link érvénytelen vagy vissza lett vonva.")
    event = g.db.execute("SELECT * FROM events WHERE id = %s", (token_row["event_id"],)).fetchone()
    if not event:
        abort(404)
    return token_row, event


def _build_projector_state(db, event: dict) -> dict:
    leaders = leaderboard_rows(db, event["id"], limit=10)
    preds = load_event_predictions(db, event["id"], include_finished=False)
    open_preds = [p for p in preds if p["accepting_picks"]][:4]
    recent_ann = db.execute(
        """
        SELECT id, kind, payload_json, created_at
        FROM projector_announcements
        WHERE event_id = %s
        ORDER BY id DESC
        LIMIT 3
        """,
        (event["id"],),
    ).fetchall()
    totals = db.execute(
        """
        SELECT
            (SELECT count(*) FROM players WHERE event_id = %s AND active = TRUE) AS guests_count,
            (SELECT count(*) FROM picks WHERE event_id = %s AND result NOT IN ('cancelled', 'cashed_out')) AS picks_count
        """,
        (event["id"], event["id"]),
    ).fetchone()

    return {
        "live_version": int(event["live_version"]),
        "event_title": event["title"],
        "guests_count": int(totals["guests_count"]),
        "picks_count": int(totals["picks_count"]),
        "leaders": [
            {
                "rank": int(r["rank"]),
                "name": r["display_name"],
                "balance": int(r["balance"]),
                "wins": int(r["wins"]),
            }
            for r in leaders
        ],
        "open_predictions": [
            {
                "id": str(p["id"]),
                "question_hu": p["question_hu"],
                "pricing_model": p["pricing_model"],
                "tokens_in_play": int(p["tokens_in_play"]),
                "outcomes": [
                    {
                        "label_hu": o["label_hu"],
                        "odds": str(o["pool_odds"] or o["odds"] or "—"),
                        "share_pct": int(o["pool_share_pct"]),
                    }
                    for o in p["outcomes"][:4]
                ],
            }
            for p in open_preds
        ],
        "announcements": [
            {
                "id": int(a["id"]),
                "kind": a["kind"],
                "payload": a["payload_json"],
                "created_at": a["created_at"].isoformat(),
            }
            for a in recent_ann
        ],
    }


@projector_bp.route("/kivetito/<token>")
def projector_view(token: str):
    token_row, event = _projector_event_or_404(token)
    state = _build_projector_state(g.db, event)
    join_url = f"{current_app.config['BASE_URL']}{url_for('guest.event_home', slug=event['slug'])}"
    qr_svg = generate_qr_svg(join_url)
    return render_template(
        "projector/screen.html",
        event=event,
        token_row=token_row,
        state=state,
        join_url=join_url,
        qr_svg=qr_svg,
    )


@projector_bp.route("/kivetito/<token>/state.json")
def projector_state_json(token: str):
    _, event = _projector_event_or_404(token)
    state = _build_projector_state(g.db, event)
    resp = jsonify(state)
    resp.set_etag(f"v{state['live_version']}")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@projector_bp.route("/kivetito/<token>/stream")
def projector_sse(token: str):
    _, event = _projector_event_or_404(token)
    event_id = event["id"]
    db_url = current_app.config["DATABASE_URL"]

    @stream_with_context
    def generate():
        last_version = -1
        # Keep SSE stream alive for 25s bursts so Gunicorn worker threads recycle cleanly;
        # EventSource reconnects automatically in the browser.
        deadline = time.monotonic() + 25.0
        with connect(db_url) as db:
            while time.monotonic() < deadline:
                ev = db.execute("SELECT * FROM events WHERE id = %s", (event_id,)).fetchone()
                if not ev:
                    break
                cur_version = int(ev["live_version"])
                if cur_version != last_version:
                    last_version = cur_version
                    payload = _build_projector_state(db, ev)
                    yield f"event: state\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                else:
                    yield ": ping\n\n"
                time.sleep(2.5)

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
