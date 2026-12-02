from __future__ import annotations

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.game.settlement import (
    GameError,
    get_event_token_budget,
    get_player_token_stats,
    leaderboard_rows,
    load_event_predictions,
    player_position,
    remove_pick,
    save_pick,
    sync_dynamic_guest_outcomes,
)
from app.game.summary import build_event_summary, render_share_card_png
from app.services.auth import (
    bind_player_session,
    clear_player_session,
    current_event_player,
    join_event_as_guest,
    rate_limited,
    record_attempt,
    resume_guest_by_code,
)
from app.services.i18n import translate

guest_bp = Blueprint("guest", __name__)


def _event_or_404(slug: str) -> dict:
    event = g.db.execute("SELECT * FROM events WHERE lower(slug) = lower(%s)", (slug,)).fetchone()
    if not event or event["status"] == "archived":
        abort(404, "Ez az esküvő nem található.")
    return event


def _guest_lang(event: dict, player: dict | None = None) -> str:
    requested = request.args.get("lang")
    if requested in ("hu", "en"):
        session["guest_lang"] = requested
        if player:
            g.db.execute("UPDATE players SET preferred_lang = %s WHERE id = %s", (requested, player["id"]))
        return requested
    if session.get("guest_lang") in ("hu", "en"):
        return session["guest_lang"]
    if player and player.get("preferred_lang") in ("hu", "en"):
        return player["preferred_lang"]
    if request.accept_languages.best_match(["hu", "en"]) == "en":
        return "en"
    return "hu"


@guest_bp.route("/e/<slug>", methods=["GET", "POST"])
def event_home(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    lang = _guest_lang(event, player)
    token_budget = get_event_token_budget(g.db, event)

    if request.method == "POST":
        ip = request.remote_addr or "unknown"
        if rate_limited("guest_join", ip, limit=25, window_seconds=300):
            flash("Túl sok próbálkozás. Várj egy percet!", "error")
            return redirect(url_for("guest.event_home", slug=slug))
        record_attempt("guest_join", ip)

        action = request.form.get("action", "join")
        if action == "resume":
            code = request.form.get("recovery_code", "")
            resumed = resume_guest_by_code(g.db, event["id"], code)
            if not resumed:
                flash(
                    "Nem találtunk játékost ezzel a kóddal." if lang == "hu" else "No player found with that code.",
                    "error",
                )
                return render_template(
                    "guest/join.html",
                    event=event,
                    lang=lang,
                    token_budget=token_budget,
                    show_resume=True,
                ), 404
            pl, raw_token = resumed
            bind_player_session(event["id"], raw_token)
            flash(
                f"Üdv újra, {pl['display_name']}!" if lang == "hu" else f"Welcome back, {pl['display_name']}!",
                "success",
            )
            return redirect(url_for("guest.event_home", slug=slug))

        display_name = request.form.get("display_name", "")
        try:
            pl, raw_token = join_event_as_guest(g.db, event, display_name, lang=lang)
            sync_dynamic_guest_outcomes(g.db, event["id"], pl["id"], pl["display_name"])
            bind_player_session(event["id"], raw_token)
            session[f"just_joined_{event['id']}"] = True
            return redirect(url_for("guest.event_home", slug=slug))
        except PermissionError:
            flash(translate("guest_limit_reached", lang), "error")
            return render_template(
                "guest/join.html",
                event=event,
                lang=lang,
                token_budget=token_budget,
                limit_reached=True,
            ), 403
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template(
                "guest/join.html",
                event=event,
                lang=lang,
                token_budget=token_budget,
                display_name=display_name,
            ), 400

    if not player:
        return render_template(
            "guest/join.html",
            event=event,
            lang=lang,
            token_budget=token_budget,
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
    leaders = leaderboard_rows(g.db, event["id"], limit=6)
    position = player_position(g.db, event["id"], player["id"])
    just_joined = bool(session.pop(f"just_joined_{event['id']}", False))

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
        just_joined=just_joined,
        embed_mode=False,
    )


@guest_bp.route("/e/<slug>/tipp", methods=["POST"])
def submit_pick(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))
    lang = _guest_lang(event, player)

    prediction_id = request.form.get("prediction_id", "")
    outcome_id = request.form.get("outcome_id", "")
    client_request_id = request.form.get("client_request_id", "")
    try:
        tokens = int(request.form.get("tokens", "0"))
    except ValueError:
        flash("Válassz 1, 2 vagy 3 zsetont." if lang == "hu" else "Please choose 1, 2, or 3 tokens.", "error")
        return redirect(request.referrer or url_for("guest.event_home", slug=slug))

    try:
        save_pick(
            g.db,
            event,
            player["id"],
            prediction_id,
            outcome_id,
            tokens,
            client_request_id=client_request_id,
        )
        flash(
            f"Tipp elmentve ({tokens} zseton)!" if lang == "hu" else f"Pick saved ({tokens} tokens)!",
            "success",
        )
    except GameError as exc:
        flash(str(exc), "error")

    return redirect(request.referrer or url_for("guest.event_home", slug=slug))


@guest_bp.route("/e/<slug>/tipp/torles", methods=["POST"])
def delete_pick(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))
    lang = _guest_lang(event, player)

    prediction_id = request.form.get("prediction_id", "")
    try:
        freed = remove_pick(g.db, event, player["id"], prediction_id)
        flash(
            f"Tipp törölve — +{freed} zseton visszakerült a keretedbe."
            if lang == "hu"
            else f"Pick removed — +{freed} tokens returned to your stash.",
            "success",
        )
    except GameError as exc:
        flash(str(exc), "error")

    return redirect(request.referrer or url_for("guest.event_home", slug=slug))


@guest_bp.route("/e/<slug>/tippjeim")
def my_picks(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))
    lang = _guest_lang(event, player)
    token_stats = get_player_token_stats(g.db, event, player["id"])

    rows = g.db.execute(
        """
        SELECT pk.*,
               p.question_hu, p.question_en, p.status AS pred_status, p.closes_at, p.points_per_token,
               o.label_hu AS outcome_hu, o.label_en AS outcome_en
        FROM picks pk
        JOIN predictions p ON p.id = pk.prediction_id
        JOIN outcomes o ON o.id = pk.outcome_id
        WHERE pk.event_id = %s AND pk.player_id = %s
        ORDER BY
            CASE pk.result WHEN 'pending' THEN 0 WHEN 'won' THEN 1 WHEN 'lost' THEN 2 ELSE 3 END,
            pk.updated_at DESC
        """,
        (event["id"], player["id"]),
    ).fetchall()

    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    for r in rows:
        r["can_edit"] = r["result"] == "pending" and r["pred_status"] == "open" and r["closes_at"] > now

    return render_template(
        "guest/my_picks.html",
        event=event,
        player=player,
        token_stats=token_stats,
        lang=lang,
        picks=rows,
    )


@guest_bp.route("/e/<slug>/ranglista")
def leaderboard(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    lang = _guest_lang(event, player)
    token_stats = get_player_token_stats(g.db, event, player["id"]) if player else None
    leaders = leaderboard_rows(g.db, event["id"], include_breakdown=True)
    position = player_position(g.db, event["id"], player["id"]) if player else None
    return render_template(
        "guest/leaderboard.html",
        event=event,
        player=player,
        token_stats=token_stats,
        lang=lang,
        leaders=leaders,
        position=position,
    )


@guest_bp.route("/e/<slug>/kilepes", methods=["POST"])
def guest_logout(slug: str):
    event = _event_or_404(slug)
    clear_player_session(event["id"])
    return redirect(url_for("guest.event_home", slug=slug))


@guest_bp.route("/e/<slug>/osszefoglalo")
def event_summary(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    lang = _guest_lang(event, player)
    token_stats = get_player_token_stats(g.db, event, player["id"]) if player else None
    summary = build_event_summary(g.db, event)
    return render_template(
        "guest/summary.html",
        event=event,
        player=player,
        token_stats=token_stats,
        lang=lang,
        summary=summary,
    )


@guest_bp.route("/e/<slug>/osszefoglalo/kartya.png")
def download_summary_card(slug: str):
    event = _event_or_404(slug)
    fmt = "og" if request.args.get("format") == "og" else "story"
    summary = build_event_summary(g.db, event)
    png = render_share_card_png(
        summary,
        theme_key=event.get("theme_key") or "terracotta",
        brand_name=current_app.config["BRAND_NAME"],
        brand_domain=current_app.config["BRAND_DOMAIN"],
        format_kind=fmt,
    )
    return Response(
        png,
        mimetype="image/png",
        headers={"Content-Disposition": f'inline; filename="osszefoglalo-{event["slug"]}-{fmt}.png"'},
    )
