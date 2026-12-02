#!/usr/bin/env python3
"""GDPR automatikus adat-törlő szkript: az esküvő után 90 nappal törli a vendégek személyes adatait."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import connect
from app.game.summary import build_event_summary
from psycopg.types.json import Jsonb


def purge_expired_events(database_url: str | None = None) -> int:
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL szükséges.")

    purged_count = 0
    with connect(url) as db:
        expired = db.execute(
            """
            SELECT * FROM events
            WHERE purge_after IS NOT NULL
              AND purge_after <= now()
              AND purged_at IS NULL
              AND is_public_demo = FALSE
            """
        ).fetchall()

        for ev in expired:
            summary = build_event_summary(db, ev)
            # Anonimizáljuk a neveket a megőrzött aggregált összefoglalóban is
            summary["podium"] = []
            summary["biggest_hit"] = None
            summary["most_accurate"] = None
            summary["most_active"] = None

            with db.transaction():
                db.execute(
                    """
                    INSERT INTO event_summaries (event_id, summary_json)
                    VALUES (%s, %s)
                    ON CONFLICT (event_id) DO UPDATE SET summary_json = EXCLUDED.summary_json
                    """,
                    (ev["id"], Jsonb(summary)),
                )
                # Minden vendég- és tippadat végleges törlése az eseménynél
                db.execute("DELETE FROM projector_announcements WHERE event_id = %s", (ev["id"],))
                db.execute("DELETE FROM players WHERE event_id = %s", (ev["id"],))
                db.execute(
                    """
                    UPDATE events
                    SET status = 'archived', purged_at = now(), updated_at = now()
                    WHERE id = %s
                    """,
                    (ev["id"],),
                )
            purged_count += 1
    return purged_count


if __name__ == "__main__":
    count = purge_expired_events()
    print(f"GDPR törlés kész: {count} lejárt esküvő vendégadatai törölve.")
