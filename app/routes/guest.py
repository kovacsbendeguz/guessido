from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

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
    cancel_pick,
    cashout_pick,
    compute_cashout_amount,
    create_community_prediction,
    leaderboard_rows,
    load_event_predictions,
    place_pick,
    player_position,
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
                return render_template("guest/join.html", event=event, lang=lang, show_resume=True), 404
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
            return render_template("guest/join.html", event=event, lang=lang, limit_reached=True), 403
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("guest/join.html", event=event, lang=lang, display_name=display_name), 400

    if not player:
        return render_template("guest/join.html", event=event, lang=lang)

    predictions = load_event_predictions(g.db, event["id"], include_finished=False)
    leaders = leaderboard_rows(g.db, event["id"], limit=6)
    position = player_position(g.db, event["id"], player["id"])
    just_joined = bool(session.pop(f"just_joined_{event['id']}", False))

    return render_template(
        "guest/predictions.html",
        event=event,
        player=player,
        lang=lang,
        predictions=predictions,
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
        stake = int(request.form.get("stake", "0"))
    except ValueError:
        flash("Érvényes zseton mennyiséget adj meg." if lang == "hu" else "Please enter a valid token amount.", "error")
        return redirect(request.referrer or url_for("guest.event_home", slug=slug))

    try:
        place_pick(g.db, event, player["id"], prediction_id, outcome_id, stake, client_request_id=client_request_id)
        flash(
            f"Tipp rögzítve ({stake} zseton)!" if lang == "hu" else f"Pick locked in ({stake} tokens)!",
            "success",
        )
    except GameError as exc:
        flash(str(exc), "error")

    return redirect(request.referrer or url_for("guest.event_home", slug=slug))


@guest_bp.route("/e/<slug>/kozossegi-tipp", methods=["POST"])
def submit_community_pick(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))

    question = request.form.get("question", "")
    rule = request.form.get("resolution_rule", "")
    backing_side = request.form.get("backing_side", "Igen")
    raw_close = request.form.get("closes_at", "")
    tz = ZoneInfo(event.get("timezone") or "Europe/Budapest")
    try:
        stake = int(request.form.get("stake", "0"))
        dt = datetime.fromisoformat(raw_close.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        closes_at = dt.astimezone(timezone.utc)
        create_community_prediction(g.db, event, player["id"], question, rule, closes_at, backing_side, stake)
        flash("Közösségi tipp létrehozva és elindítva!", "success")
    except (GameError, ValueError) as exc:
        flash(str(exc), "error")

    return redirect(request.referrer or url_for("guest.event_home", slug=slug))


@guest_bp.route("/e/<slug>/tippjeim")
def my_picks(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))
    lang = _guest_lang(event, player)

    rows = g.db.execute(
        """
        SELECT pk.*,
               p.question_hu, p.question_en, p.status AS pred_status, p.closes_at, p.pricing_model,
               o.label_hu AS outcome_hu, o.label_en AS outcome_en, o.odds AS current_outcome_odds
        FROM picks pk
        JOIN predictions p ON p.id = pk.prediction_id
        JOIN outcomes o ON o.id = pk.outcome_id
        WHERE pk.event_id = %s AND pk.player_id = %s
        ORDER BY pk.created_at DESC
        """,
        (event["id"], player["id"]),
    ).fetchall()

    now = datetime.now(timezone.utc)
    cancel_window = timedelta(seconds=int(event["cancel_window_seconds"]))
    for r in rows:
        is_open = r["result"] == "pending" and r["pred_status"] == "open" and r["closes_at"] > now
        r["can_cancel"] = is_open and (now - r["created_at"] <= cancel_window)
        r["cashout_amount"] = (
            compute_cashout_amount(g.db, r)
            if (is_open and event["allow_cashout"] and not r["can_cancel"])
            else None
        )

    return render_template(
        "guest/my_picks.html",
        event=event,
        player=player,
        lang=lang,
        picks=rows,
    )


@guest_bp.route("/e/<slug>/tippjeim/<pick_id>/cancel", methods=["POST"])
def cancel_my_pick(slug: str, pick_id: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))
    try:
        refunded = cancel_pick(g.db, event, player["id"], pick_id)
        flash(f"Tipp visszavonva — {refunded} zseton visszakerült az egyenlegedre.", "success")
    except GameError as exc:
        flash(str(exc), "error")
    return redirect(url_for("guest.my_picks", slug=slug))


@guest_bp.route("/e/<slug>/tippjeim/<pick_id>/cashout", methods=["POST"])
def cashout_my_pick(slug: str, pick_id: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    if not player:
        return redirect(url_for("guest.event_home", slug=slug))
    try:
        amount = cashout_pick(g.db, event, player["id"], pick_id)
        flash(f"Sikeres kiszállás — {amount} zseton jóváírva!", "success")
    except GameError as exc:
        flash(str(exc), "error")
    return redirect(url_for("guest.my_picks", slug=slug))


@guest_bp.route("/e/<slug>/ranglista")
def leaderboard(slug: str):
    event = _event_or_404(slug)
    player = current_event_player(g.db, event["id"])
    lang = _guest_lang(event, player)
    leaders = leaderboard_rows(g.db, event["id"])
    position = player_position(g.db, event["id"], player["id"]) if player else None
    return render_template(
        "guest/leaderboard.html",
        event=event,
        player=player,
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
    summary = build_event_summary(g.db, event)
    return render_template(
        "guest/summary.html",
        event=event,
        player=player,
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
