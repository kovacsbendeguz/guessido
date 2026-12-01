from __future__ import annotations

from flask import Blueprint, abort, g, render_template, request, url_for

from app.game.settlement import leaderboard_rows, load_event_predictions, player_position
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

    if not player:
        return render_template("guest/join.html", event=event, lang=lang, embed_mode=True)

    predictions = load_event_predictions(g.db, event["id"], include_finished=False)
    leaders = leaderboard_rows(g.db, event["id"], limit=5)
    position = player_position(g.db, event["id"], player["id"])
    return render_template(
        "guest/predictions.html",
        event=event,
        player=player,
        lang=lang,
        predictions=predictions,
        leaders=leaders,
        position=position,
        just_joined=False,
        embed_mode=True,
    )
