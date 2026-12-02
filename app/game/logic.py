from __future__ import annotations

import math
import re
import secrets
import unicodedata
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RECOVERY_LENGTH = 6

DEFAULT_MAX_TOKENS_PER_PICK = 3
VALID_POINT_LEVELS = (1, 2, 3)

DEFAULT_PHASE_TIMES = {
    "ceremony_start": "16:00",
    "dinner_start": "18:30",
    "speeches_start": "19:15",
    "first_dance": "21:00",
    "cake_cutting": "22:30",
    "midnight_dance": "23:55",
}


def recommended_token_budget(prediction_count: int) -> int:
    """Default evening token budget: ~1.5 tokens per question, at least 6."""
    count = max(0, int(prediction_count))
    return max(6, math.ceil(count * 1.5))


def effective_token_budget(event: dict, prediction_count: int) -> int:
    custom = event.get("token_budget")
    if custom is not None:
        return max(3, int(custom))
    return recommended_token_budget(prediction_count)


def points_for(tokens: int, points_per_token: int) -> int:
    if tokens < 1:
        raise ValueError("Legalább 1 zsetont kell feltenni.")
    if points_per_token not in VALID_POINT_LEVELS:
        raise ValueError("A kérdés pontértéke 1, 2 vagy 3 lehet.")
    return int(tokens) * int(points_per_token)


def difficulty_stars(points_per_token: int) -> str:
    lvl = max(1, min(3, int(points_per_token or 1)))
    return "★" * lvl


def validate_points_per_token(raw) -> int:
    try:
        value = int(raw)
    except Exception as exc:
        raise ValueError("A kérdés nehézségi szintje 1, 2 vagy 3 lehet.") from exc
    if value not in VALID_POINT_LEVELS:
        raise ValueError("A kérdés nehézségi szintje 1, 2 vagy 3 lehet.")
    return value


def validate_outcome_labels(labels: list[str]) -> list[str]:
    cleaned = [label.strip() for label in labels if label.strip()]
    if len(cleaned) < 2:
        raise ValueError("Adj meg legalább két válaszlehetőséget.")
    if len({label.casefold() for label in cleaned}) != len(cleaned):
        raise ValueError("A válaszlehetőségek neve legyen egyedi.")
    return cleaned


def generate_recovery_code() -> str:
    return "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_LENGTH))


def format_recovery_code(code: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", code).upper()
    if len(clean) == 6:
        return f"{clean[:3]}-{clean[3:]}"
    return clean


def normalize_recovery_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", code or "").upper()


def generate_slug(title: str, suffix: str | None = None) -> str:
    normalized = unicodedata.normalize("NFKD", title or "eskuvo")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    slug = slug[:42].strip("-") or "eskuvo"
    if suffix is None:
        suffix = secrets.token_hex(2)
    return f"{slug}-{suffix}" if suffix else slug


def resolve_schedule_close_time(
    event_date: date | None,
    schedule: dict[str, str] | None,
    phase: str,
    tz_name: str = "Europe/Budapest",
    fallback_now: datetime | None = None,
) -> datetime:
    """Compute a timezone-aware closing timestamp from wedding date + schedule phase."""
    tz = ZoneInfo(tz_name)
    base_now = (fallback_now or datetime.now(tz)).astimezone(tz)
    target_date = event_date or (base_now.date() + timedelta(days=14))
    raw_hhmm = (schedule or {}).get(phase) or DEFAULT_PHASE_TIMES.get(phase, "18:00")
    try:
        hour_str, minute_str = raw_hhmm.strip().split(":")
        hour, minute = int(hour_str), int(minute_str)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except Exception:
        hour, minute = 18, 0

    dt = datetime.combine(target_date, time(hour, minute), tzinfo=tz)
    # After-midnight phases like 00:15 or 01:00 belong to the morning after the wedding date
    if hour < 6:
        dt += timedelta(days=1)
    return dt
