from __future__ import annotations

from flask import Blueprint, abort, g, render_template

from app.game.settlement import (
    get_event_token_budget,
    get_player_token_stats,
    leaderboard_rows,
    load_event_predictions,
    player_position,
)
from app.routes.guest import _guest_lang
from app.services.auth import current_event_player

embed_bp = Blueprint("embed", __name__)


@embed_bp.route("/embed/<slug>")
def embed_event(slug: str):
    event = g.db.execute("SELECT * FROM events WHERE lower(slug) = lower(%s)", (slug,)).fetchone()
    if not event or event["status"] == "archived":
        abort(404)
    if not event["embed_enabled"] and not event["is_public_demo"]:
        abort(403, "A beágyazható modul nincs engedélyezve ennél az esküvőnél.")

    allowed = event.get("embed_allowed_origins") or ["*"]
    g.embed_frame_ancestors = allowed

    player = current_event_player(g.db, event["id"])
    lang = _guest_lang(event, player)
    token_budget = get_event_token_budget(g.db, event)

    if not player:
        return render_template(
            "guest/join.html",
            event=event,
            lang=lang,
            token_budget=token_budget,
            embed_mode=True,
        )

    token_stats = get_player_token_stats(g.db, event, player["id"])
    all_predictions = load_event_predictions(
        g.db,
        event["id"],
        include_finished=True,
        player_id=player["id"],
        include_closed_picks=True,
    )
    active_predictions = [p for p in all_predictions if p["status"] in ("open", "closed")]
    resolved_predictions = [p for p in all_predictions if p["status"] == "resolved"]
    leaders = leaderboard_rows(g.db, event["id"], limit=5)
    position = player_position(g.db, event["id"], player["id"])
    return render_template(
        "guest/predictions.html",
        event=event,
        player=player,
        token_stats=token_stats,
        lang=lang,
        predictions=active_predictions,
        resolved_predictions=resolved_predictions,
        leaders=leaders,
        position=position,
        just_joined=False,
        embed_mode=True,
    )
