from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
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
from psycopg.types.json import Jsonb

from app.config import DATA_DIR, PLANS, SCHEDULE_PHASES, THEMES
from app.game.logic import (
    generate_slug,
    recommended_token_budget,
    resolve_schedule_close_time,
    validate_outcome_labels,
    validate_points_per_token,
)
from app.game.settlement import (
    GameError,
    close_prediction,
    extend_prediction_deadline,
    get_event_token_budget,
    leaderboard_rows,
    load_event_predictions,
    load_single_prediction,
    resolve_prediction,
    undo_prediction_result,
    void_prediction,
)
from app.game.summary import build_event_summary
from app.services.auth import (
    bind_player_session,
    clear_attempts,
    consume_magic_link,
    create_access_token,
    create_magic_link,
    create_organizer,
    join_event_as_guest,
    organizer_required,
    rate_limited,
    record_attempt,
    verify_organizer_login,
)
from app.services.billing import (
    BillingError,
    calculate_order_pricing,
    create_order_and_apply_plan,
    issue_and_record_szamlazz_invoice,
    mark_order_failed,
    set_order_provider_payment_id,
    start_barion_payment,
    sync_barion_payment,
    validate_coupon,
)
from app.services.mailer import send_email
from app.services.pdf_cards import build_a4_poster_pdf, build_a6_table_cards_pdf, generate_qr_svg

couple_bp = Blueprint("couple", __name__)


def _parse_local_dt(raw: str) -> datetime:
    tz = ZoneInfo(current_app.config.get("APP_TIMEZONE", "Europe/Budapest"))
    try:
        dt = datetime.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValueError("Adj meg érvényes lezárási dátumot és időpontot.") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(timezone.utc)


def _owned_event_or_404(slug: str) -> dict:
    event = g.db.execute(
        "SELECT * FROM events WHERE lower(slug) = lower(%s) AND organizer_id = %s",
        (slug, g.organizer["id"]),
    ).fetchone()
    if not event:
        abort(404, "Ez az esküvő nem található vagy nincs hozzá jogosultságod.")
    return event


def _load_categories() -> list[dict]:
    payload = json.loads((DATA_DIR / "question_bank.json").read_text(encoding="utf-8"))
    return payload.get("categories", [])


# -----------------------------------------------------------------------------
# Szervezői belépés / regisztráció / magic link
# -----------------------------------------------------------------------------

@couple_bp.route("/regisztracio", methods=["GET", "POST"])
def register():
    if g.organizer:
        return redirect(url_for("couple.dashboard"))
    if request.method == "POST":
        ip = request.remote_addr or "unknown"
        if rate_limited("register", ip, limit=10, window_seconds=600):
            flash("Túl sok próbálkozás. Próbáld újra pár perc múlva.", "error")
            return render_template("couple/register.html"), 429
        record_attempt("register", ip)
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        display_name = request.form.get("display_name", "")
        account_type = "partner" if request.form.get("account_type") == "partner" else "couple"
        try:
            org = create_organizer(g.db, email, password, display_name, account_type=account_type)
            if account_type == "partner":
                company = request.form.get("company_name", "").strip() or org["display_name"]
                role = request.form.get("partner_role", "vofely")
                if role not in ("vofely", "dj", "planner", "venue", "other"):
                    role = "vofely"
                with g.db.transaction():
                    partner = g.db.execute(
                        """
                        INSERT INTO partners (organizer_id, company_or_brand, partner_role)
                        VALUES (%s, %s, %s)
                        RETURNING *
                        """,
                        (org["id"], company, role),
                    ).fetchone()
                    code = f"PARTNER{secrets.token_hex(2).upper()}"
                    g.db.execute(
                        """
                        INSERT INTO coupons (code, partner_id, discount_type, discount_value)
                        VALUES (%s, %s, 'percent', 15)
                        """,
                        (code, partner["id"]),
                    )
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("couple/register.html", form=request.form), 400

        session["organizer_id"] = str(org["id"])
        session.permanent = True
        flash("Sikeres regisztráció! Hozzuk létre az első esküvői játékot.", "success")
        return redirect(url_for("couple.wizard_step1"))
    return render_template("couple/register.html", form={})


@couple_bp.route("/belepes", methods=["GET", "POST"])
def login():
    if g.organizer:
        return redirect(url_for("couple.dashboard"))
    if request.method == "POST":
        ip = request.remote_addr or "unknown"
        if rate_limited("login", ip, limit=15, window_seconds=300):
            flash("Túl sok sikertelen próbálkozás. Várj 5 percet.", "error")
            return render_template("couple/login.html"), 429

        mode = request.form.get("mode", "password")
        email = request.form.get("email", "").strip()
        if mode == "magic":
            if "@" not in email:
                flash("Adj meg érvényes e-mail címet.", "error")
                return render_template("couple/login.html"), 400
            raw_token, _ = create_magic_link(g.db, email)
            magic_url = f"{current_app.config['BASE_URL']}{url_for('couple.verify_magic_link', token=raw_token)}"
            send_email(
                current_app.config,
                email,
                f"Belépési link · {current_app.config['BRAND_NAME']}",
                f"Szia!\n\nKattints ide a jelszó nélküli belépéshez (20 percig érvényes):\n{magic_url}\n",
            )
            flash("Elküldtük az egyszer használatos belépési linket az e-mail címedre!", "success")
            return render_template("couple/login.html", magic_sent=True, dev_magic_url=magic_url if current_app.config["MAIL_PROVIDER"] == "console" else None)

        password = request.form.get("password", "")
        org = verify_organizer_login(g.db, email, password)
        if not org:
            record_attempt("login", ip)
            flash("Hibás e-mail cím vagy jelszó.", "error")
            return render_template("couple/login.html", email=email), 401
        clear_attempts("login", ip)
        session["organizer_id"] = str(org["id"])
        session.permanent = True
        next_url = request.args.get("next") or url_for("couple.dashboard")
        return redirect(next_url if next_url.startswith("/") else url_for("couple.dashboard"))
    return render_template("couple/login.html")


@couple_bp.route("/belepes/magic/<token>")
def verify_magic_link(token: str):
    org = consume_magic_link(g.db, token)
    if not org:
        flash("A belépési link lejárt vagy már fel lett használva.", "error")
        return redirect(url_for("couple.login"))
    session["organizer_id"] = str(org["id"])
    session.permanent = True
    flash("Sikeres belépés!", "success")
    return redirect(url_for("couple.dashboard"))


@couple_bp.route("/kilepes", methods=["POST"])
def logout():
    session.pop("organizer_id", None)
    flash("Kiléptél a fiókodból.", "success")
    return redirect(url_for("marketing.landing"))


# -----------------------------------------------------------------------------
# Pár / Partner Dashboard
# -----------------------------------------------------------------------------

@couple_bp.route("/app/")
@organizer_required
def dashboard():
    events = g.db.execute(
        """
        SELECT e.*,
               (SELECT count(*) FROM players pl WHERE pl.event_id = e.id AND pl.active = TRUE) AS guest_count,
               (SELECT count(*) FROM predictions pr WHERE pr.event_id = e.id) AS prediction_count,
               (SELECT count(*) FROM picks pk WHERE pk.event_id = e.id AND pk.result != 'void') AS pick_count
        FROM events e
        WHERE e.organizer_id = %s
        ORDER BY e.created_at DESC
        """,
        (g.organizer["id"],),
    ).fetchall()

    partner_info = None
    partner_coupons = []
    partner_commissions = []
    if g.organizer["account_type"] == "partner":
        partner_info = g.db.execute(
            "SELECT * FROM partners WHERE organizer_id = %s",
            (g.organizer["id"],),
        ).fetchone()
        if partner_info:
            partner_coupons = g.db.execute(
                "SELECT * FROM coupons WHERE partner_id = %s ORDER BY created_at DESC",
                (partner_info["id"],),
            ).fetchall()
            partner_commissions = g.db.execute(
                """
                SELECT pc.*, o.total_amount, o.plan_tier, o.created_at AS order_date
                FROM partner_commissions pc
                JOIN orders o ON o.id = pc.order_id
                WHERE pc.partner_id = %s
                ORDER BY pc.created_at DESC
                """,
                (partner_info["id"],),
            ).fetchall()

    return render_template(
        "couple/dashboard.html",
        events=events,
        partner_info=partner_info,
        partner_coupons=partner_coupons,
        partner_commissions=partner_commissions,
    )


# -----------------------------------------------------------------------------
# 4 lépéses önkiszolgáló beállító varázsló
# -----------------------------------------------------------------------------

@couple_bp.route("/app/uj", methods=["GET", "POST"])
@organizer_required
def wizard_step1():
    if request.method == "POST":
        partner_a = request.form.get("partner_a_name", "").strip()
        partner_b = request.form.get("partner_b_name", "").strip()
        title = request.form.get("title", "").strip() or (f"{partner_a} & {partner_b}" if partner_a and partner_b else "")
        if len(title) < 2:
            flash("Add meg a pár neveit (pl. Anna & Bence).", "error")
            return render_template("couple/wizard_step1.html", form=request.form), 400

        raw_date = request.form.get("event_date", "").strip()
        event_date_val = None
        if raw_date:
            try:
                event_date_val = date.fromisoformat(raw_date)
            except ValueError:
                flash("Érvénytelen esküvői dátum.", "error")
                return render_template("couple/wizard_step1.html", form=request.form), 400

        venue = request.form.get("venue_name", "").strip()
        expected_raw = request.form.get("expected_guests", "").strip()
        expected_guests = int(expected_raw) if expected_raw.isdigit() and int(expected_raw) > 0 else None

        schedule = {}
        for phase_key, _, _, default_hhmm in SCHEDULE_PHASES:
            val = request.form.get(f"schedule_{phase_key}", "").strip() or default_hhmm
            schedule[phase_key] = val

        slug = generate_slug(title)
        for _ in range(10):
            if not g.db.execute("SELECT 1 FROM events WHERE lower(slug) = lower(%s)", (slug,)).fetchone():
                break
            slug = generate_slug(title)

        retention_days = int(current_app.config.get("GDPR_RETENTION_DAYS", 90))
        purge_base = event_date_val or (date.today() + timedelta(days=90))
        purge_after = datetime.combine(purge_base + timedelta(days=retention_days), datetime.min.time(), tzinfo=timezone.utc)

        is_partner = g.organizer["account_type"] == "partner"
        plan_tier = "partner_demo" if is_partner else "free"
        max_guests = PLANS[plan_tier]["max_guests"]

        with g.db.transaction():
            event = g.db.execute(
                """
                INSERT INTO events (
                    organizer_id, slug, title, partner_a_name, partner_b_name,
                    event_date, venue_name, expected_guests, schedule_json,
                    status, plan_tier, max_guests, purge_after
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft', %s, %s, %s)
                RETURNING *
                """,
                (
                    g.organizer["id"],
                    slug,
                    title,
                    partner_a,
                    partner_b,
                    event_date_val,
                    venue,
                    expected_guests,
                    Jsonb(schedule),
                    plan_tier,
                    max_guests,
                    purge_after,
                ),
            ).fetchone()
            # Auto-create default judge & projector tokens immediately
            create_access_token(g.db, event["id"], "judge", "Fő bíró (Tanú / Vőfély)")
            create_access_token(g.db, event["id"], "projector", "Terem kivetítő")

        return redirect(url_for("couple.wizard_step2", slug=event["slug"]))
    return render_template("couple/wizard_step1.html", form={})


@couple_bp.route("/app/e/<slug>/varazslo/2", methods=["GET", "POST"])
@organizer_required
def wizard_step2(slug: str):
    event = _owned_event_or_404(slug)
    templates = g.db.execute(
        "SELECT * FROM question_templates WHERE active = TRUE ORDER BY category ASC, sort_order ASC"
    ).fetchall()
    existing_template_ids = {
        r["template_id"]
        for r in g.db.execute(
            "SELECT template_id FROM predictions WHERE event_id = %s AND template_id IS NOT NULL",
            (event["id"],),
        ).fetchall()
    }

    if request.method == "POST":
        chosen_ids = request.form.getlist("template_ids")
        custom_question = request.form.get("custom_question", "").strip()
        custom_rule = request.form.get("custom_rule", "").strip() or "A pár vagy a bíró döntése alapján."

        tpl_map = {t["id"]: t for t in templates}
        tz_name = event.get("timezone") or "Europe/Budapest"
        added = 0

        with g.db.transaction():
            for idx, tid in enumerate(chosen_ids, start=1):
                if tid in existing_template_ids or tid not in tpl_map:
                    continue
                tpl = tpl_map[tid]
                closes_at = resolve_schedule_close_time(
                    event["event_date"],
                    event.get("schedule_json"),
                    tpl["suggested_close_phase"],
                    tz_name=tz_name,
                )
                pred = g.db.execute(
                    """
                    INSERT INTO predictions (
                        event_id, template_id, category, question_type,
                        question_hu, question_en, resolution_rule_hu, resolution_rule_en,
                        points_per_token, outcome_display, closes_at, featured, sort_order
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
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
                        added == 0 and not existing_template_ids,
                        idx,
                    ),
                ).fetchone()
                for o_idx, o in enumerate(tpl["default_outcomes_json"], start=1):
                    g.db.execute(
                        """
                        INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, sort_order)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (event["id"], pred["id"], o["label_hu"], o["label_en"], o_idx),
                    )
                added += 1

            if custom_question:
                try:
                    custom_level = validate_points_per_token(request.form.get("custom_points_per_token", "1"))
                except ValueError:
                    custom_level = 1
                closes_at = resolve_schedule_close_time(
                    event["event_date"],
                    event.get("schedule_json"),
                    "dinner_start",
                    tz_name=tz_name,
                )
                pred = g.db.execute(
                    """
                    INSERT INTO predictions (
                        event_id, category, question_type,
                        question_hu, question_en, resolution_rule_hu, resolution_rule_en,
                        points_per_token, outcome_display, closes_at, sort_order
                    )
                    VALUES (%s, 'vicces', 'yes_no', %s, %s, %s, %s, %s, 'cards', %s, 999)
                    RETURNING id
                    """,
                    (event["id"], custom_question, custom_question, custom_rule, custom_rule, custom_level, closes_at),
                ).fetchone()
                g.db.execute(
                    """
                    INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, sort_order)
                    VALUES (%s, %s, 'Igen', 'Yes', 1), (%s, %s, 'Nem', 'No', 2)
                    """,
                    (event["id"], pred["id"], event["id"], pred["id"]),
                )
                added += 1

        if added:
            flash(f"{added} kérdés hozzáadva az esküvőhöz!", "success")
        return redirect(url_for("couple.wizard_step3", slug=event["slug"]))

    return render_template(
        "couple/wizard_step2.html",
        event=event,
        categories=_load_categories(),
        templates=templates,
        existing_template_ids=existing_template_ids,
    )


@couple_bp.route("/app/e/<slug>/varazslo/3", methods=["GET", "POST"])
@organizer_required
def wizard_step3(slug: str):
    event = _owned_event_or_404(slug)
    pred_count = g.db.execute(
        "SELECT count(*) AS count FROM predictions WHERE event_id = %s AND status != 'void'",
        (event["id"],),
    ).fetchone()["count"]
    auto_budget = recommended_token_budget(pred_count)

    if request.method == "POST":
        theme_key = request.form.get("theme_key", "terracotta")
        if theme_key not in THEMES:
            theme_key = "terracotta"
        raw_budget = request.form.get("token_budget", "").strip()
        token_budget = None
        if raw_budget:
            try:
                token_budget = max(3, min(200, int(raw_budget)))
            except ValueError:
                flash("A zsetonkeret csak egész szám lehet (vagy hagyd üresen az automatikushoz).", "error")
                return render_template(
                    "couple/wizard_step3.html",
                    event=event,
                    pred_count=pred_count,
                    auto_budget=auto_budget,
                ), 400

        welcome_hu = request.form.get("welcome_message_hu", "").strip()[:280]
        welcome_en = request.form.get("welcome_message_en", "").strip()[:280]
        embed_enabled = request.form.get("embed_enabled") == "1"

        cover_url = event.get("cover_image_url")
        file = request.files.get("cover_image")
        if file and file.filename:
            ext = Path(file.filename).suffix.lower()
            if ext in (".jpg", ".jpeg", ".png", ".webp"):
                upload_dir = Path(current_app.config["UPLOAD_DIR"])
                upload_dir.mkdir(parents=True, exist_ok=True)
                fname = f"cover_{event['slug']}_{secrets.token_hex(4)}{ext}"
                file.save(upload_dir / fname)
                cover_url = url_for("marketing.uploaded_file", filename=fname)

        g.db.execute(
            """
            UPDATE events
            SET theme_key = %s,
                token_budget = %s,
                welcome_message_hu = %s,
                welcome_message_en = %s,
                cover_image_url = %s,
                embed_enabled = %s,
                status = CASE WHEN status = 'draft' THEN 'preview' ELSE status END,
                updated_at = now()
            WHERE id = %s
            """,
            (
                theme_key,
                token_budget,
                welcome_hu,
                welcome_en,
                cover_url,
                embed_enabled,
                event["id"],
            ),
        )
        flash("Megjelenés és játékbeállítások elmentve!", "success")
        return redirect(url_for("couple.wizard_step4", slug=event["slug"]))

    return render_template(
        "couple/wizard_step3.html",
        event=event,
        pred_count=pred_count,
        auto_budget=auto_budget,
    )


@couple_bp.route("/app/e/<slug>/varazslo/4", methods=["GET", "POST"])
@organizer_required
def wizard_step4(slug: str):
    event = _owned_event_or_404(slug)
    if request.method == "POST":
        action = request.form.get("action", "go_live")
        if action == "go_live":
            g.db.execute("UPDATE events SET status = 'live', updated_at = now() WHERE id = %s", (event["id"],))
            flash("Az esküvői játék élesítve! A vendégek már csatlakozhatnak a QR-kóddal.", "success")
            return redirect(url_for("couple.event_manage", slug=event["slug"]))
        if action == "reset_preview":
            with g.db.transaction():
                g.db.execute("DELETE FROM players WHERE event_id = %s AND is_demo_player = TRUE", (event["id"],))
                g.db.execute("DELETE FROM projector_announcements WHERE event_id = %s", (event["id"],))
            flash("A próba-játékosok és próba-tippek törölve.", "success")
            return redirect(url_for("couple.wizard_step4", slug=event["slug"]))

    tokens = g.db.execute(
        "SELECT * FROM event_access_tokens WHERE event_id = %s AND active = TRUE ORDER BY role, created_at",
        (event["id"],),
    ).fetchall()
    join_url = f"{current_app.config['BASE_URL']}{url_for('guest.event_home', slug=event['slug'])}"
    embed_url = f"{current_app.config['BASE_URL']}{url_for('embed.embed_event', slug=event['slug'])}"
    pred_count = g.db.execute("SELECT count(*) AS count FROM predictions WHERE event_id = %s", (event["id"],)).fetchone()["count"]
    demo_count = g.db.execute(
        "SELECT count(*) AS count FROM players WHERE event_id = %s AND is_demo_player = TRUE",
        (event["id"],),
    ).fetchone()["count"]

    return render_template(
        "couple/wizard_step4.html",
        event=event,
        tokens=tokens,
        join_url=join_url,
        embed_url=embed_url,
        pred_count=pred_count,
        demo_count=demo_count,
    )


# -----------------------------------------------------------------------------
# Esemény vezérlőpult, kérdések, vendégek, PDF, upgrade
# -----------------------------------------------------------------------------

@couple_bp.route("/app/e/<slug>")
@organizer_required
def event_manage(slug: str):
    event = _owned_event_or_404(slug)
    predictions = load_event_predictions(g.db, event["id"], include_finished=True)
    players = g.db.execute(
        """
        SELECT pl.*,
               count(pk.id) FILTER (WHERE pk.result != 'void') AS picks_count
        FROM players pl
        LEFT JOIN picks pk ON pk.player_id = pl.id
        WHERE pl.event_id = %s
        GROUP BY pl.id
        ORDER BY pl.points DESC, pl.joined_at DESC
        """,
        (event["id"],),
    ).fetchall()
    tokens = g.db.execute(
        "SELECT * FROM event_access_tokens WHERE event_id = %s AND active = TRUE ORDER BY role, created_at",
        (event["id"],),
    ).fetchall()
    join_url = f"{current_app.config['BASE_URL']}{url_for('guest.event_home', slug=event['slug'])}"
    embed_url = f"{current_app.config['BASE_URL']}{url_for('embed.embed_event', slug=event['slug'])}"
    metrics = {
        "guests": len([p for p in players if p["active"]]),
        "open_predictions": sum(1 for p in predictions if p["accepting_picks"]),
        "total_picks": sum(p["pick_count"] for p in predictions),
        "token_budget": get_event_token_budget(g.db, event),
    }
    return render_template(
        "couple/event_manage.html",
        event=event,
        predictions=predictions,
        players=players,
        tokens=tokens,
        join_url=join_url,
        embed_url=embed_url,
        metrics=metrics,
    )


@couple_bp.route("/app/e/<slug>/proba-belepes", methods=["POST"])
@organizer_required
def enter_preview_as_guest(slug: str):
    event = _owned_event_or_404(slug)
    try:
        player, raw_token = join_event_as_guest(
            g.db,
            event,
            f"Próba ({g.organizer['display_name'][:18]} #{secrets.token_hex(1)})",
            is_demo_player=True,
        )
        bind_player_session(event["id"], raw_token)
        flash("Próbamódban beléptél vendégként! Később egy kattintással nullázhatod a próbaadatokat.", "success")
    except Exception as exc:
        flash(str(exc), "error")
    return redirect(url_for("guest.event_home", slug=event["slug"]))


@couple_bp.route("/app/e/<slug>/predictions", methods=["POST"])
@organizer_required
def create_prediction(slug: str):
    event = _owned_event_or_404(slug)
    question_hu = request.form.get("question_hu", "").strip()
    question_en = request.form.get("question_en", "").strip()
    rule_hu = request.form.get("resolution_rule_hu", "").strip() or "A pár vagy a bíró döntése alapján."
    rule_en = request.form.get("resolution_rule_en", "").strip()
    answer_mode = request.form.get("answer_mode", "options")
    raw_close = request.form.get("closes_at", "")
    dynamic_guest_list = False
    outcome_display = "cards"
    question_type = "choice"

    if answer_mode == "people_curated":
        outcome_display = "dropdown"
        question_type = "guest_name"
    elif answer_mode == "people_dynamic":
        outcome_display = "dropdown"
        question_type = "guest_name"
        dynamic_guest_list = True

    try:
        if len(question_hu) < 3 or len(question_hu) > 180:
            raise ValueError("A kérdés 3 és 180 karakter között legyen.")
        if len(rule_hu) > 500:
            raise ValueError("Az eldöntési szabály legfeljebb 500 karakter lehet.")
        points_per_token = validate_points_per_token(request.form.get("points_per_token", "1"))
        closes_at = _parse_local_dt(raw_close)

        labels = request.form.getlist("outcome_label")
        if dynamic_guest_list:
            current_players = g.db.execute(
                "SELECT id, display_name FROM players WHERE event_id = %s AND active = TRUE ORDER BY joined_at ASC",
                (event["id"],),
            ).fetchall()
            prepared_outcomes = [(p["display_name"], p["id"]) for p in current_players]
        else:
            validated_labels = validate_outcome_labels(labels)
            prepared_outcomes = [(lbl, None) for lbl in validated_labels]
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("couple.event_manage", slug=event["slug"]))

    with g.db.transaction():
        pred = g.db.execute(
            """
            INSERT INTO predictions (
                event_id, question_type, question_hu, question_en,
                resolution_rule_hu, resolution_rule_en,
                points_per_token, outcome_display, dynamic_guest_list, closes_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                event["id"],
                question_type,
                question_hu,
                question_en or question_hu,
                rule_hu,
                rule_en or rule_hu,
                points_per_token,
                outcome_display,
                dynamic_guest_list,
                closes_at,
            ),
        ).fetchone()
        for idx, (lbl, linked_pid) in enumerate(prepared_outcomes, start=1):
            g.db.execute(
                """
                INSERT INTO outcomes (event_id, prediction_id, label_hu, label_en, linked_player_id, sort_order)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (event["id"], pred["id"], lbl, lbl, linked_pid, idx),
            )
        g.db.execute("UPDATE events SET live_version = live_version + 1 WHERE id = %s", (event["id"],))

    flash("Új kérdés létrehozva!", "success")
    return redirect(url_for("couple.event_manage", slug=event["slug"]))


@couple_bp.route("/app/e/<slug>/predictions/<prediction_id>", methods=["GET", "POST"])
@organizer_required
def edit_prediction(slug: str, prediction_id: str):
    event = _owned_event_or_404(slug)
    pred = load_single_prediction(g.db, event["id"], prediction_id)
    if not pred:
        abort(404)

    if request.method == "POST":
        action = request.form.get("action", "update")
        try:
            if action == "close":
                close_prediction(g.db, event["id"], pred["id"])
                flash("Tippelés lezárva.", "success")
            elif action == "extend":
                extend_prediction_deadline(g.db, event["id"], pred["id"], minutes=15)
                flash("Határidő +15 perccel meghosszabbítva.", "success")
            elif action == "resolve":
                outcome_id = request.form.get("winning_outcome_id", "")
                res = resolve_prediction(g.db, event["id"], pred["id"], outcome_id, actor_label="Pár")
                flash(f"Kiértékelve: {res['winning_label_hu']} ({res['winners_count']} telitalálat)!", "success")
            elif action == "void":
                refunded = void_prediction(g.db, event["id"], pred["id"], actor_label="Pár")
                flash(f"Érvénytelenítve — {refunded} tipp zsetonjai visszakerültek a keretbe.", "success")
            elif action == "undo":
                reverted = undo_prediction_result(g.db, event["id"], pred["id"], actor_label="Pár")
                flash(f"Eredmény visszavonva ({reverted} tipp visszaállítva).", "success")
            else:
                question_hu = request.form.get("question_hu", "").strip()
                rule_hu = request.form.get("resolution_rule_hu", "").strip()
                closes_at = _parse_local_dt(request.form.get("closes_at", ""))
                featured = request.form.get("featured") == "1"
                points_per_token = validate_points_per_token(
                    request.form.get("points_per_token", str(pred["points_per_token"]))
                )
                g.db.execute(
                    """
                    UPDATE predictions
                    SET question_hu = %s, resolution_rule_hu = %s, points_per_token = %s,
                        closes_at = %s, featured = %s, updated_at = now()
                    WHERE id = %s AND event_id = %s
                    """,
                    (question_hu, rule_hu, points_per_token, closes_at, featured, pred["id"], event["id"]),
                )
                flash("Kérdés frissítve.", "success")
        except (GameError, ValueError) as exc:
            flash(str(exc), "error")
        return redirect(url_for("couple.edit_prediction", slug=event["slug"], prediction_id=pred["id"]))

    return render_template("couple/edit_prediction.html", event=event, prediction=pred)


@couple_bp.route("/app/e/<slug>/tokens", methods=["POST"])
@organizer_required
def manage_tokens(slug: str):
    event = _owned_event_or_404(slug)
    action = request.form.get("action", "create")
    if action == "revoke":
        token_id = request.form.get("token_id", "")
        g.db.execute(
            "UPDATE event_access_tokens SET active = FALSE WHERE id = %s AND event_id = %s",
            (token_id, event["id"]),
        )
        flash("Hozzáférési link visszavonva.", "success")
    else:
        role = "projector" if request.form.get("role") == "projector" else "judge"
        label = request.form.get("label", "")
        pin = request.form.get("pin", "")
        create_access_token(g.db, event["id"], role, label, pin=pin)
        flash("Új hozzáférési link létrehozva!", "success")
    return redirect(url_for("couple.event_manage", slug=event["slug"]))


@couple_bp.route("/app/e/<slug>/players/<player_id>/toggle", methods=["POST"])
@organizer_required
def toggle_player(slug: str, player_id: str):
    event = _owned_event_or_404(slug)
    g.db.execute(
        "UPDATE players SET active = NOT active WHERE id = %s AND event_id = %s",
        (player_id, event["id"]),
    )
    flash("Vendég állapota frissítve.", "success")
    return redirect(url_for("couple.event_manage", slug=event["slug"]))


# -----------------------------------------------------------------------------
# QR-kód SVG + Nyomtatható A6 / A4 PDF-ek
# -----------------------------------------------------------------------------

@couple_bp.route("/app/e/<slug>/qr.svg")
@organizer_required
def event_qr_svg(slug: str):
    event = _owned_event_or_404(slug)
    join_url = f"{current_app.config['BASE_URL']}{url_for('guest.event_home', slug=event['slug'])}"
    svg = generate_qr_svg(join_url)
    return Response(svg, mimetype="image/svg+xml")


@couple_bp.route("/app/e/<slug>/qr-kartya.pdf")
@organizer_required
def download_table_cards_pdf(slug: str):
    event = _owned_event_or_404(slug)
    join_url = f"{current_app.config['BASE_URL']}{url_for('guest.event_home', slug=event['slug'])}"
    budget = get_event_token_budget(g.db, event)
    pdf_bytes = build_a6_table_cards_pdf(
        event,
        join_url,
        brand_domain=current_app.config["BRAND_DOMAIN"],
        token_budget=budget,
    )
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="asztali-kartyak-{event["slug"]}.pdf"'},
    )


@couple_bp.route("/app/e/<slug>/poszter.pdf")
@organizer_required
def download_poster_pdf(slug: str):
    event = _owned_event_or_404(slug)
    join_url = f"{current_app.config['BASE_URL']}{url_for('guest.event_home', slug=event['slug'])}"
    budget = get_event_token_budget(g.db, event)
    pdf_bytes = build_a4_poster_pdf(
        event,
        join_url,
        brand_domain=current_app.config["BRAND_DOMAIN"],
        token_budget=budget,
    )
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="poszter-{event["slug"]}.pdf"'},
    )


# -----------------------------------------------------------------------------
# Csomagváltás / Fizetés / Kuponkód
# -----------------------------------------------------------------------------

@couple_bp.route("/app/e/<slug>/upgrade", methods=["GET", "POST"])
@organizer_required
def upgrade_event(slug: str):
    event = _owned_event_or_404(slug)

    def _load_orders():
        return g.db.execute(
            "SELECT * FROM orders WHERE event_id = %s ORDER BY created_at DESC",
            (event["id"],),
        ).fetchall()

    if request.method == "POST":
        plan_tier = request.form.get("plan_tier", "standard")
        coupon_code = request.form.get("coupon_code", "").strip()
        accept_terms = request.form.get("accept_terms") == "1"
        accept_immediate = request.form.get("accept_immediate_service") == "1"
        billing = {
            "name": request.form.get("billing_name", "").strip(),
            "zip": request.form.get("billing_zip", "").strip(),
            "city": request.form.get("billing_city", "").strip(),
            "address": request.form.get("billing_address", "").strip(),
            "tax_number": request.form.get("billing_tax_number", "").strip(),
        }

        if not accept_terms or not accept_immediate:
            flash("A megrendeléshez fogadd el az ÁSZF-et, az Adatkezelési tájékoztatót és a digitális teljesítési nyilatkozatot.", "error")
            return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 400

        if not (billing["name"] and billing["zip"] and billing["city"] and billing["address"]):
            flash("Add meg a teljes számlázási nevet és címet az elektronikus számlához.", "error")
            return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 400

        coupon = None
        if coupon_code:
            coupon = validate_coupon(g.db, coupon_code)
            if not coupon:
                flash("A megadott kuponkód érvénytelen vagy lejárt.", "error")
                return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 400

        try:
            _, _, preview_total = calculate_order_pricing(plan_tier, coupon)
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 400

        provider = (current_app.config.get("BILLING_PROVIDER") or "manual").strip().lower()
        if provider == "barion" and preview_total > 0 and not (current_app.config.get("BARION_POS_KEY") or "").strip():
            flash("A Barion online fizetés jelenleg nincs beállítva. Kérjük, írj a támogatásnak!", "error")
            return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 503

        auto_paid = provider == "manual"
        try:
            order = create_order_and_apply_plan(
                g.db,
                event,
                g.organizer,
                plan_tier=plan_tier,
                provider=provider if provider in ("stripe", "barion", "manual") else "manual",
                billing=billing,
                coupon_code=coupon_code,
                auto_mark_paid=auto_paid,
            )
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 400

        if order["status"] == "paid":
            invoice_num = issue_and_record_szamlazz_invoice(g.db, order["id"], current_app.config)
            extra = f" A számlát ({invoice_num}) elküldtük e-mailben." if invoice_num else ""
            flash(f"Sikeres csomagaktiválás! Az új csomagod: {PLANS[plan_tier]['name_hu']}.{extra}", "success")
            return redirect(url_for("couple.event_manage", slug=event["slug"]))

        if provider == "barion":
            base_url = current_app.config["BASE_URL"].rstrip("/")
            redirect_url = f"{base_url}{url_for('couple.barion_return', slug=event['slug'])}"
            callback_url = f"{base_url}{url_for('couple.barion_webhook')}"
            try:
                barion_res = start_barion_payment(
                    current_app.config,
                    order,
                    event,
                    g.organizer,
                    redirect_url=redirect_url,
                    callback_url=callback_url,
                )
            except BillingError as exc:
                mark_order_failed(g.db, order["id"])
                flash(str(exc), "error")
                return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form=request.form), 502

            set_order_provider_payment_id(g.db, order["id"], barion_res["payment_id"])
            return redirect(barion_res["gateway_url"])

        flash("Rendelés rögzítve — a fizetési átirányítás a választott szolgáltató kulcsával élesedik.", "success")
        return redirect(url_for("couple.event_manage", slug=event["slug"]))

    return render_template("couple/upgrade.html", event=event, orders=_load_orders(), form={})


@couple_bp.route("/app/e/<slug>/upgrade/barion-return", methods=["GET"])
@organizer_required
def barion_return(slug: str):
    event = _owned_event_or_404(slug)
    payment_id = (request.args.get("paymentId") or "").strip()
    if not payment_id:
        flash("Hiányzó Barion fizetési azonosító.", "error")
        return redirect(url_for("couple.upgrade_event", slug=event["slug"]))

    try:
        order = sync_barion_payment(g.db, current_app.config, payment_id)
    except BillingError as exc:
        flash(f"A fizetés ellenőrzése során hiba történt: {exc}", "error")
        return redirect(url_for("couple.upgrade_event", slug=event["slug"]))

    if not order or str(order["event_id"]) != str(event["id"]):
        flash("Nem találtuk a fizetéshez tartozó rendelést ennél az esküvőnél.", "error")
        return redirect(url_for("couple.upgrade_event", slug=event["slug"]))

    if order["status"] == "paid":
        plan_name = PLANS[order["plan_tier"]]["name_hu"]
        inv = order.get("invoice_number")
        extra = f" A számlát ({inv}) elküldtük az e-mail címedre." if inv else ""
        flash(f"Sikeres Barion fizetés! Az aktív csomagod: {plan_name}.{extra}", "success")
        return redirect(url_for("couple.event_manage", slug=event["slug"]))

    if order["status"] == "failed":
        flash("A Barion fizetés megszakadt vagy sikertelen volt. Bármikor újra elindíthatod.", "error")
        return redirect(url_for("couple.upgrade_event", slug=event["slug"]))

    flash("A Barion fizetés feldolgozás alatt áll. Amint megérkezik a visszaigazolás, a csomagod automatikusan aktiválódik.", "success")
    return redirect(url_for("couple.upgrade_event", slug=event["slug"]))


@couple_bp.route("/webhooks/barion", methods=["POST", "GET"])
def barion_webhook():
    body_json = request.get_json(silent=True)
    if not isinstance(body_json, dict):
        body_json = {}
    payment_id = str(
        request.args.get("paymentId")
        or request.form.get("paymentId")
        or body_json.get("paymentId")
        or body_json.get("PaymentId")
        or ""
    ).strip()
    if not payment_id:
        return Response("missing paymentId", status=400, mimetype="text/plain")
    if not (current_app.config.get("BARION_POS_KEY") or "").strip():
        return Response("barion not configured", status=503, mimetype="text/plain")

    try:
        sync_barion_payment(g.db, current_app.config, payment_id)
    except BillingError as exc:
        current_app.logger.error("Barion webhook feldolgozási hiba (paymentId=%s): %s", payment_id, exc)
        return Response("error", status=500, mimetype="text/plain")
    return Response("ok", status=200, mimetype="text/plain")
