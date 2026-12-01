from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from zoneinfo import ZoneInfo

RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RECOVERY_LENGTH = 6

DEFAULT_PHASE_TIMES = {
    "ceremony_start": "16:00",
    "dinner_start": "18:30",
    "speeches_start": "19:15",
    "first_dance": "21:00",
    "cake_cutting": "22:30",
    "midnight_dance": "23:55",
}


def payout_for(stake: int, odds: Decimal | str) -> int:
    if stake <= 0:
        raise ValueError("A tétnek pozitívnak kell lennie.")
    return int((Decimal(stake) * Decimal(odds)).quantize(Decimal("1"), rounding=ROUND_FLOOR))


def estimated_pool_odds(total_pool: int, side_pool: int, stake: int = 0) -> Decimal | None:
    side_total = side_pool + stake
    if side_total <= 0:
        return None
    return (Decimal(total_pool + stake) / Decimal(side_total)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def cashout_for(
    stake: int, placed_odds: Decimal | str, current_odds: Decimal | str
) -> int:
    current = Decimal(current_odds)
    if current <= 0:
        raise ValueError("A jelenlegi szorzónak pozitívnak kell lennie.")
    rate = Decimal("0.85") * Decimal(placed_odds) / current
    rate = max(Decimal("0.05"), min(Decimal("0.85"), rate))
    return max(
        1,
        int((Decimal(stake) * rate).quantize(Decimal("1"), rounding=ROUND_FLOOR)),
    )


def pool_payouts(
    picks: list[tuple[str | int, int]], winning_pick_ids: set[str | int]
) -> dict[str | int, int]:
    winners = [(pick_id, stake) for pick_id, stake in picks if pick_id in winning_pick_ids]
    if not winners:
        return {}

    total_pool = sum(stake for _, stake in picks)
    winning_pool = sum(stake for _, stake in winners)
    payouts: dict[str | int, int] = {}
    fractions: list[tuple[Decimal, str | int]] = []
    for pick_id, stake in winners:
        exact = Decimal(total_pool * stake) / Decimal(winning_pool)
        base = int(exact.quantize(Decimal("1"), rounding=ROUND_FLOOR))
        payouts[pick_id] = base
        fractions.append((exact - base, pick_id))

    remainder = total_pool - sum(payouts.values())
    for _, pick_id in sorted(fractions, key=lambda item: (-item[0], str(item[1])))[:remainder]:
        payouts[pick_id] += 1
    return payouts


def validate_outcomes(labels: list[str], odds: list[str]) -> list[tuple[str, Decimal]]:
    if len(labels) != len(odds):
        raise ValueError("Minden kimenetelhez adj meg szorzót.")

    outcomes: list[tuple[str, Decimal]] = []
    for label, raw_odds in zip(labels, odds, strict=True):
        label = label.strip()
        if not label:
            raise ValueError("A kimenetel neve nem lehet üres.")
        try:
            value = Decimal(str(raw_odds).replace(",", "."))
        except Exception as exc:
            raise ValueError("A szorzó csak szám lehet.") from exc
        if not value.is_finite() or value < Decimal("1.01") or value > Decimal("100"):
            raise ValueError("A szorzó 1,01 és 100 között lehet.")
        outcomes.append((label, value.quantize(Decimal("0.01"))))

    if len(outcomes) < 2:
        raise ValueError("Adj meg legalább két kimenetelt.")
    if len({label.casefold() for label, _ in outcomes}) != len(outcomes):
        raise ValueError("A kimenetelek neve legyen egyedi.")
    return outcomes


def validate_pool_outcomes(labels: list[str]) -> list[str]:
    cleaned = [label.strip() for label in labels if label.strip()]
    if len(cleaned) < 2:
        raise ValueError("Adj meg legalább két kimenetelt.")
    if len({label.casefold() for label in cleaned}) != len(cleaned):
        raise ValueError("A kimenetelek neve legyen egyedi.")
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
