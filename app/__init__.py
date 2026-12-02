from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import PLANS, SCHEDULE_PHASES, THEMES, load_config
from app.game.logic import difficulty_stars, format_recovery_code
from app.services.i18n import localized, translate


def create_app(config_override: dict | None = None, init_db: bool = True):
    from flask import Flask
    from werkzeug.middleware.proxy_fix import ProxyFix

    from app.db import connect, register_database, run_migrations
    from app.seed import seed_demo_event, seed_question_bank
    from app.services.auth import csrf_token, register_security

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(load_config())
    if config_override:
        app.config.update(config_override)

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    register_database(app)
    register_security(app)
    register_template_helpers(app, csrf_token)
    register_blueprints(app)

    if init_db and app.config.get("DATABASE_URL"):
        with app.app_context():
            run_migrations(app.config["DATABASE_URL"])
            with connect(app.config["DATABASE_URL"]) as db:
                seed_question_bank(db)
                if app.config.get("SEED_DEMO_EVENT"):
                    seed_demo_event(db)

    return app


def register_blueprints(app) -> None:
    from app.routes.couple import couple_bp
    from app.routes.embed import embed_bp
    from app.routes.guest import guest_bp
    from app.routes.judge import judge_bp
    from app.routes.marketing import marketing_bp
    from app.routes.projector import projector_bp

    app.register_blueprint(marketing_bp)
    app.register_blueprint(couple_bp)
    app.register_blueprint(guest_bp)
    app.register_blueprint(judge_bp)
    app.register_blueprint(projector_bp)
    app.register_blueprint(embed_bp)


def register_template_helpers(app, csrf_token_fn) -> None:
    @app.template_filter("tokens")
    def format_tokens(value) -> str:
        return f"{int(value or 0):,}".replace(",", " ")

    @app.template_filter("huf")
    def format_huf(value) -> str:
        return f"{int(value or 0):,} Ft".replace(",", " ")

    @app.template_filter("recovery")
    def fmt_recovery(value) -> str:
        return format_recovery_code(str(value or ""))

    @app.template_filter("stars")
    def fmt_stars(value) -> str:
        return difficulty_stars(int(value or 1))

    @app.template_filter("hu_status")
    def hu_status(value: str) -> str:
        return {
            "open": "Nyitott",
            "closed": "Lezárva",
            "resolved": "Kiértékelve",
            "void": "Érvénytelen",
            "draft": "Piszkozat",
            "preview": "Próbamód",
            "live": "Éles",
            "finished": "Lezárult",
            "archived": "Archivált",
            "pending": "Folyamatban",
            "paid": "Fizetve",
            "failed": "Sikertelen",
            "refunded": "Visszatérítve",
        }.get(value, value)

    @app.template_filter("localtime")
    def localtime(value: datetime | None, fmt: str = "%Y. %m. %d., %H:%M") -> str:
        if not value:
            return "—"
        tz = ZoneInfo(app.config.get("APP_TIMEZONE", "Europe/Budapest"))
        return value.astimezone(tz).strftime(fmt)

    @app.template_filter("datetime_input")
    def datetime_input(value: datetime | None) -> str:
        if not value:
            return ""
        tz = ZoneInfo(app.config.get("APP_TIMEZONE", "Europe/Budapest"))
        return value.astimezone(tz).strftime("%Y-%m-%dT%H:%M")

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": csrf_token_fn,
            "t": translate,
            "loc": localized,
            "PLANS": PLANS,
            "THEMES": THEMES,
            "SCHEDULE_PHASES": SCHEDULE_PHASES,
            "BRAND_NAME": app.config["BRAND_NAME"],
            "BRAND_DOMAIN": app.config["BRAND_DOMAIN"],
            "SUPPORT_EMAIL": app.config["SUPPORT_EMAIL"],
            "SUPPORT_PHONE": app.config["SUPPORT_PHONE"],
            "BILLING_PROVIDER": app.config["BILLING_PROVIDER"],
            "BARION_PIXEL_ID": app.config["BARION_PIXEL_ID"],
        }
