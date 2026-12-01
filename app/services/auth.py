from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import wraps
import hashlib
import secrets
import threading
import time

from flask import abort, current_app, flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.game.logic import generate_recovery_code, normalize_recovery_code

_ATTEMPTS = defaultdict(deque)
_ATTEMPTS_LOCK = threading.Lock()


def rate_limited(bucket: str, key: str, limit: int = 12, window_seconds: int = 300) -> bool:
    now = time.monotonic()
    full_key = f"{bucket}:{key}"
    with _ATTEMPTS_LOCK:
        entries = _ATTEMPTS[full_key]
        while entries and now - entries[0] > window_seconds:
            entries.popleft()
        return len(entries) >= limit


def record_attempt(bucket: str, key: str) -> None:
    full_key = f"{bucket}:{key}"
    with _ATTEMPTS_LOCK:
        _ATTEMPTS[full_key].append(time.monotonic())


def clear_attempts(bucket: str, key: str) -> None:
    full_key = f"{bucket}:{key}"
    with _ATTEMPTS_LOCK:
        _ATTEMPTS.pop(full_key, None)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def csrf_token() -> str:
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def register_security(app) -> None:
    @app.before_request
    def load_context_and_verify_csrf():
        g.organizer = None
        if (org_id := session.get("organizer_id")) and "db" in g:
            g.organizer = g.db.execute(
                "SELECT * FROM organizers WHERE id = %s",
                (org_id,),
            ).fetchone()
            if not g.organizer:
                session.pop("organizer_id", None)

        # Skip CSRF for webhook endpoints
        if request.method == "POST" and not request.path.startswith("/webhooks/"):
            token = request.form.get("_csrf", "") or request.headers.get("X-CSRF-Token", "")
            if not token or not secrets.compare_digest(token, session.get("_csrf", "")):
                abort(400, "Az űrlap lejárt. Frissítsd az oldalt, majd próbáld újra.")

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"

        embed_origins = getattr(g, "embed_frame_ancestors", None)
        if embed_origins:
            ancestors = " ".join(embed_origins)
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'; "
                f"img-src 'self' data: blob:; form-action 'self'; frame-ancestors {ancestors}"
            )
        else:
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; form-action 'self'; frame-ancestors 'none'"
            )
        return response


def organizer_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.organizer:
            flash("A folytatáshoz jelentkezz be.", "error")
            return redirect(url_for("couple.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def create_organizer(db, email: str, password: str, display_name: str, account_type: str = "couple") -> dict:
    clean_email = email.strip().lower()
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise ValueError("Érvényes e-mail címet adj meg.")
    if len(password) < 8:
        raise ValueError("A jelszó legyen legalább 8 karakter hosszú.")
    existing = db.execute("SELECT id FROM organizers WHERE lower(email) = %s", (clean_email,)).fetchone()
    if existing:
        raise ValueError("Ezzel az e-mail címmel már van fiók. Jelentkezz be!")
    return db.execute(
        """
        INSERT INTO organizers (email, password_hash, display_name, account_type)
        VALUES (%s, %s, %s, %s)
        RETURNING *
        """,
        (clean_email, generate_password_hash(password), display_name.strip() or clean_email.split("@")[0], account_type),
    ).fetchone()


def verify_organizer_login(db, email: str, password: str) -> dict | None:
    clean_email = email.strip().lower()
    org = db.execute("SELECT * FROM organizers WHERE lower(email) = %s", (clean_email,)).fetchone()
    if not org or not org["password_hash"]:
        return None
    if not check_password_hash(org["password_hash"], password):
        return None
    return org


def create_magic_link(db, email: str) -> tuple[str, dict | None]:
    clean_email = email.strip().lower()
    org = db.execute("SELECT * FROM organizers WHERE lower(email) = %s", (clean_email,)).fetchone()
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=20)
    db.execute(
        """
        INSERT INTO organizer_magic_links (organizer_id, email, token_hash, expires_at)
        VALUES (%s, %s, %s, %s)
        """,
        (org["id"] if org else None, clean_email, hash_token(raw_token), expires_at),
    )
    return raw_token, org


def consume_magic_link(db, raw_token: str) -> dict | None:
    now = datetime.now(timezone.utc)
    with db.transaction():
        row = db.execute(
            """
            SELECT * FROM organizer_magic_links
            WHERE token_hash = %s AND used_at IS NULL AND expires_at > %s
            FOR UPDATE
            """,
            (hash_token(raw_token), now),
        ).fetchone()
        if not row:
            return None
        db.execute("UPDATE organizer_magic_links SET used_at = now() WHERE id = %s", (row["id"],))
        if row["organizer_id"]:
            org = db.execute(
                "UPDATE organizers SET email_verified = TRUE WHERE id = %s RETURNING *",
                (row["organizer_id"],),
            ).fetchone()
        else:
            org = db.execute(
                "SELECT * FROM organizers WHERE lower(email) = %s",
                (row["email"].lower(),),
            ).fetchone()
            if not org:
                org = db.execute(
                    """
                    INSERT INTO organizers (email, email_verified, display_name)
                    VALUES (%s, TRUE, %s)
                    RETURNING *
                    """,
                    (row["email"].lower(), row["email"].split("@")[0]),
                ).fetchone()
        return org


def current_event_player(db, event_id) -> dict | None:
    tokens = session.get("player_tokens") or {}
    raw_token = tokens.get(str(event_id))
    if not raw_token:
        return None
    player = db.execute(
        """
        SELECT * FROM players
        WHERE event_id = %s AND recovery_token_hash = %s AND active = TRUE
        """,
        (event_id, hash_token(raw_token)),
    ).fetchone()
    if not player:
        tokens.pop(str(event_id), None)
        session["player_tokens"] = tokens
        return None
    return player


def bind_player_session(event_id, raw_token: str) -> None:
    tokens = dict(session.get("player_tokens") or {})
    tokens[str(event_id)] = raw_token
    session["player_tokens"] = tokens
    session.permanent = True


def clear_player_session(event_id) -> None:
    tokens = dict(session.get("player_tokens") or {})
    tokens.pop(str(event_id), None)
    session["player_tokens"] = tokens


def join_event_as_guest(
    db,
    event: dict,
    display_name: str,
    lang: str = "hu",
    is_demo_player: bool = False,
) -> tuple[dict, str]:
    clean_name = " ".join((display_name or "").strip().split())
    if len(clean_name) < 2 or len(clean_name) > 50:
        raise ValueError("A neved 2 és 50 karakter között legyen.")

    with db.transaction():
        # Lock event row to safely enforce guest limit
        locked_event = db.execute(
            "SELECT id, max_guests, starting_balance, is_public_demo FROM events WHERE id = %s FOR UPDATE",
            (event["id"],),
        ).fetchone()
        existing = db.execute(
            "SELECT id FROM players WHERE event_id = %s AND lower(display_name) = lower(%s)",
            (event["id"], clean_name),
        ).fetchone()
        if existing:
            raise ValueError(
                "Ezzel a névvel már csatlakozott valaki. Adj meg pl. vezetéknevet is, vagy lépj vissza a kódoddal!"
            )

        if not is_demo_player and not locked_event["is_public_demo"]:
            active_count = db.execute(
                "SELECT count(*) AS count FROM players WHERE event_id = %s AND is_demo_player = FALSE",
                (event["id"],),
            ).fetchone()["count"]
            if active_count >= locked_event["max_guests"]:
                raise PermissionError("GUEST_LIMIT_REACHED")

        raw_token = secrets.token_urlsafe(24)
        token_hash = hash_token(raw_token)
        rec_code = generate_recovery_code()
        for _ in range(10):
            if not db.execute(
                "SELECT 1 FROM players WHERE event_id = %s AND recovery_code = %s",
                (event["id"], rec_code),
            ).fetchone():
                break
            rec_code = generate_recovery_code()

        player = db.execute(
            """
            INSERT INTO players (
                event_id, display_name, recovery_code, recovery_token_hash,
                preferred_lang, balance, is_demo_player
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                event["id"],
                clean_name,
                rec_code,
                token_hash,
                "en" if lang == "en" else "hu",
                locked_event["starting_balance"],
                is_demo_player,
            ),
        ).fetchone()
        db.execute(
            """
            INSERT INTO token_ledger (event_id, player_id, delta, reason, balance_after, actor_label)
            VALUES (%s, %s, %s, 'initial_grant', %s, %s)
            """,
            (event["id"], player["id"], locked_event["starting_balance"], locked_event["starting_balance"], clean_name),
        )
        return player, raw_token


def resume_guest_by_code(db, event_id, recovery_code: str) -> tuple[dict, str] | None:
    code = normalize_recovery_code(recovery_code)
    if len(code) != 6:
        return None
    with db.transaction():
        player = db.execute(
            """
            SELECT * FROM players
            WHERE event_id = %s AND recovery_code = %s AND active = TRUE
            FOR UPDATE
            """,
            (event_id, code),
        ).fetchone()
        if not player:
            return None
        # Rotate session token so the new device gets a valid cookie
        raw_token = secrets.token_urlsafe(24)
        db.execute(
            "UPDATE players SET recovery_token_hash = %s, last_seen_at = now() WHERE id = %s",
            (hash_token(raw_token), player["id"]),
        )
        return player, raw_token


def create_access_token(db, event_id, role: str, label: str, pin: str = "") -> dict:
    raw = secrets.token_urlsafe(12)
    pin_clean = (pin or "").strip()
    pin_hash = generate_password_hash(pin_clean) if pin_clean else None
    return db.execute(
        """
        INSERT INTO event_access_tokens (event_id, role, label, token, pin_hash)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *
        """,
        (event_id, role, label.strip() or ("Bíró" if role == "judge" else "Kivetítő"), raw, pin_hash),
    ).fetchone()


def verify_access_pin(token_row: dict, pin: str) -> bool:
    if not token_row.get("pin_hash"):
        return True
    return check_password_hash(token_row["pin_hash"], (pin or "").strip())
