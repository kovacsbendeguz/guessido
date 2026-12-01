from __future__ import annotations

from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

from app.config import THEMES


def build_event_summary(db, event: dict) -> dict:
    from app.game.settlement import leaderboard_rows

    leaders = leaderboard_rows(db, event["id"])
    podium = [
        {
            "rank": int(r["rank"]),
            "name": r["display_name"],
            "balance": int(r["balance"]),
            "wins": int(r["wins"]),
            "total_picks": int(r["total_picks"]),
        }
        for r in leaders[:5]
    ]

    totals = db.execute(
        """
        SELECT
            (SELECT count(*) FROM players WHERE event_id = %s AND active = TRUE) AS guests_count,
            (SELECT count(*) FROM predictions WHERE event_id = %s) AS predictions_count,
            (SELECT count(*) FROM predictions WHERE event_id = %s AND status = 'resolved') AS resolved_count,
            (SELECT count(*) FROM picks WHERE event_id = %s AND result NOT IN ('cancelled', 'cashed_out')) AS total_picks,
            (SELECT COALESCE(sum(stake), 0) FROM picks WHERE event_id = %s AND result NOT IN ('cancelled', 'cashed_out')) AS total_tokens_wagered
        """,
        (event["id"], event["id"], event["id"], event["id"], event["id"]),
    ).fetchone()

    popular = db.execute(
        """
        SELECT p.question_hu, p.question_en, count(pk.id) AS pick_count, COALESCE(sum(pk.stake), 0) AS total_tokens
        FROM predictions p
        JOIN picks pk ON pk.prediction_id = p.id
        WHERE p.event_id = %s AND pk.result NOT IN ('cancelled', 'cashed_out')
        GROUP BY p.id
        ORDER BY pick_count DESC, total_tokens DESC
        LIMIT 1
        """,
        (event["id"],),
    ).fetchone()

    biggest_win = db.execute(
        """
        SELECT pl.display_name, pk.stake, pk.payout, pk.locked_odds, p.question_hu, o.label_hu
        FROM picks pk
        JOIN players pl ON pl.id = pk.player_id
        JOIN predictions p ON p.id = pk.prediction_id
        JOIN outcomes o ON o.id = pk.outcome_id
        WHERE pk.event_id = %s AND pk.result = 'won' AND pk.payout IS NOT NULL
        ORDER BY pk.payout DESC
        LIMIT 1
        """,
        (event["id"],),
    ).fetchone()

    biggest_upset = db.execute(
        """
        SELECT pl.display_name, pk.stake, pk.payout,
               ROUND((pk.payout::numeric / NULLIF(pk.stake, 0)), 2) AS realized_odds,
               p.question_hu, o.label_hu
        FROM picks pk
        JOIN players pl ON pl.id = pk.player_id
        JOIN predictions p ON p.id = pk.prediction_id
        JOIN outcomes o ON o.id = pk.outcome_id
        WHERE pk.event_id = %s AND pk.result = 'won' AND pk.payout IS NOT NULL AND pk.stake > 0
        ORDER BY realized_odds DESC, pk.payout DESC
        LIMIT 1
        """,
        (event["id"],),
    ).fetchone()

    most_active = db.execute(
        """
        SELECT pl.display_name, count(pk.id) AS picks_count
        FROM players pl
        JOIN picks pk ON pk.player_id = pl.id
        WHERE pl.event_id = %s AND pk.result NOT IN ('cancelled', 'cashed_out')
        GROUP BY pl.id
        ORDER BY picks_count DESC
        LIMIT 1
        """,
        (event["id"],),
    ).fetchone()

    return {
        "event_title": event["title"],
        "event_date": event["event_date"].isoformat() if event.get("event_date") else None,
        "venue_name": event.get("venue_name", ""),
        "podium": podium,
        "guests_count": int(totals["guests_count"]),
        "predictions_count": int(totals["predictions_count"]),
        "resolved_count": int(totals["resolved_count"]),
        "total_picks": int(totals["total_picks"]),
        "total_tokens_wagered": int(totals["total_tokens_wagered"]),
        "most_popular": dict(popular) if popular else None,
        "biggest_win": {
            "name": biggest_win["display_name"],
            "stake": int(biggest_win["stake"]),
            "payout": int(biggest_win["payout"]),
            "question_hu": biggest_win["question_hu"],
            "outcome_hu": biggest_win["label_hu"],
        }
        if biggest_win
        else None,
        "biggest_upset": {
            "name": biggest_upset["display_name"],
            "realized_odds": str(biggest_upset["realized_odds"]),
            "stake": int(biggest_upset["stake"]),
            "payout": int(biggest_upset["payout"]),
            "question_hu": biggest_upset["question_hu"],
            "outcome_hu": biggest_upset["label_hu"],
        }
        if biggest_upset
        else None,
        "most_active": {
            "name": most_active["display_name"],
            "picks_count": int(most_active["picks_count"]),
        }
        if most_active
        else None,
    }


def _load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def render_share_card_png(
    summary: dict,
    theme_key: str = "terracotta",
    brand_name: str = "Guess I Do",
    brand_domain: str = "guessido.com",
    format_kind: str = "story",
) -> bytes:
    """Render a clean 1080x1920 Story or 1200x630 OG PNG summary card with Pillow."""
    theme = THEMES.get(theme_key, THEMES["terracotta"])
    width, height = (1080, 1920) if format_kind == "story" else (1200, 630)
    img = Image.new("RGB", (width, height), theme["paper"])
    draw = ImageDraw.Draw(img)

    ink = theme["ink"]
    accent = theme["accent"]
    surface = theme["surface"]

    # Outer subtle frame
    pad = 60 if format_kind == "story" else 36
    draw.rounded_rectangle(
        [pad, pad, width - pad, height - pad],
        radius=36,
        fill=surface,
        outline=accent,
        width=3,
    )

    if format_kind == "story":
        title_font = _load_font(76, bold=True)
        sub_font = _load_font(36, bold=False)
        h2_font = _load_font(44, bold=True)
        body_font = _load_font(38, bold=False)
        small_font = _load_font(30, bold=False)

        draw.text((width // 2, 160), "ESKÜVŐI TIPPJÁTÉK · ÖSSZEFOGLALÓ", fill=accent, font=small_font, anchor="mm")
        draw.text((width // 2, 265), summary["event_title"], fill=ink, font=title_font, anchor="mm")
        meta = " · ".join(x for x in [summary.get("event_date"), summary.get("venue_name")] if x)
        if meta:
            draw.text((width // 2, 345), meta, fill=ink, font=sub_font, anchor="mm")

        # Stat strip
        stats = [
            (str(summary["guests_count"]), "vendég"),
            (str(summary["total_picks"]), "tipp"),
            (f"{summary['total_tokens_wagered']:,}".replace(",", " "), "zseton"),
        ]
        col_w = (width - pad * 2 - 80) // 3
        y_stat = 450
        for idx, (val, lbl) in enumerate(stats):
            x0 = pad + 40 + idx * col_w
            cx = x0 + col_w // 2
            draw.rounded_rectangle([x0 + 10, y_stat, x0 + col_w - 10, y_stat + 170], radius=24, fill=theme["paper"])
            draw.text((cx, y_stat + 64), val, fill=accent, font=h2_font, anchor="mm")
            draw.text((cx, y_stat + 126), lbl, fill=ink, font=small_font, anchor="mm")

        # Podium
        draw.text((width // 2, 720), "A DOBOGÓ", fill=accent, font=h2_font, anchor="mm")
        medals = ["1.", "2.", "3."]
        y = 800
        for idx, row in enumerate(summary.get("podium", [])[:3]):
            draw.rounded_rectangle([pad + 50, y, width - pad - 50, y + 130], radius=24, fill=theme["paper"])
            draw.text((pad + 105, y + 65), medals[idx], fill=accent, font=h2_font, anchor="lm")
            draw.text((pad + 185, y + 65), row["name"][:24], fill=ink, font=body_font, anchor="lm")
            bal_txt = f"{row['balance']:,} zseton".replace(",", " ")
            draw.text((width - pad - 90, y + 65), bal_txt, fill=accent, font=h2_font, anchor="rm")
            y += 155

        if summary.get("biggest_win"):
            bw = summary["biggest_win"]
            draw.rounded_rectangle([pad + 50, y + 40, width - pad - 50, y + 230], radius=24, fill=theme["paper"])
            draw.text((width // 2, y + 95), "LEGNAGYOBB TALÁLAT", fill=accent, font=small_font, anchor="mm")
            draw.text(
                (width // 2, y + 155),
                f"{bw['name']} · +{bw['payout']:,} zseton".replace(",", " "),
                fill=ink,
                font=h2_font,
                anchor="mm",
            )

        draw.text((width // 2, height - 150), f"Ti is ilyet szeretnétek?  →  {brand_domain}", fill=accent, font=sub_font, anchor="mm")
        draw.text((width // 2, height - 100), brand_name, fill=ink, font=small_font, anchor="mm")
    else:
        title_font = _load_font(54, bold=True)
        h2_font = _load_font(30, bold=True)
        body_font = _load_font(26, bold=False)
        small_font = _load_font(22, bold=False)

        draw.text((90, 95), "ESKÜVŐI TIPPJÁTÉK · EREDMÉNYEK", fill=accent, font=small_font)
        draw.text((90, 145), summary["event_title"], fill=ink, font=title_font)
        draw.text(
            (90, 225),
            f"{summary['guests_count']} vendég · {summary['total_picks']} tipp · {summary['total_tokens_wagered']:,} zseton".replace(",", " "),
            fill=ink,
            font=body_font,
        )

        y = 295
        for idx, row in enumerate(summary.get("podium", [])[:3]):
            bal_txt = f"{row['balance']:,} zseton".replace(",", " ")
            draw.text((90, y), f"{idx + 1}.  {row['name'][:26]}", fill=ink, font=h2_font)
            draw.text((width - 90, y), bal_txt, fill=accent, font=h2_font, anchor="ra")
            y += 62

        draw.text((90, height - 92), f"{brand_name} · {brand_domain}", fill=accent, font=small_font)

    out = BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
