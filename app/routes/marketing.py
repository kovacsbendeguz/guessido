from __future__ import annotations

from pathlib import Path
from flask import Blueprint, abort, current_app, g, jsonify, redirect, render_template, send_from_directory, url_for

from app.config import PLANS, THEMES

marketing_bp = Blueprint("marketing", __name__)


@marketing_bp.route("/health")
def health():
    g.db.execute("SELECT 1")
    return jsonify({"status": "ok"})


@marketing_bp.route("/")
def landing():
    sample_questions = g.db.execute(
        """
        SELECT id, category, question_hu, question_type, default_pricing_model
        FROM question_templates
        WHERE 'crowd_favorite' = ANY(tags)
        ORDER BY sort_order ASC
        LIMIT 8
        """
    ).fetchall()
    total_templates = g.db.execute("SELECT count(*) AS count FROM question_templates WHERE active = TRUE").fetchone()["count"]
    return render_template(
        "marketing/landing.html",
        sample_questions=sample_questions,
        total_templates=total_templates,
        plans=PLANS,
        themes=THEMES,
    )


@marketing_bp.route("/demo")
def demo_entry():
    demo_event = g.db.execute("SELECT slug FROM events WHERE lower(slug) = 'demo-eskuvo'").fetchone()
    if not demo_event:
        abort(404, "A demó esküvő jelenleg nem elérhető.")
    return redirect(url_for("guest.event_home", slug=demo_event["slug"]))


@marketing_bp.route("/partnerek")
def partners_page():
    return render_template("marketing/partners.html")


@marketing_bp.route("/jogi/<doc_name>")
def legal_page(doc_name: str):
    if doc_name not in ("aszf", "adatkezeles", "sutik"):
        abort(404)
    return render_template("marketing/legal.html", doc_name=doc_name)


@marketing_bp.route("/uploads/<path:filename>")
def uploaded_file(filename: str):
    upload_dir = Path(current_app.config["UPLOAD_DIR"]).resolve()
    if not upload_dir.exists():
        abort(404)
    return send_from_directory(upload_dir, filename)
