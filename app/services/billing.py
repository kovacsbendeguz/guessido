from __future__ import annotations

from datetime import datetime, timezone
import logging

from app.config import PLANS

logger = logging.getLogger(__name__)


def validate_coupon(db, raw_code: str) -> dict | None:
    code = (raw_code or "").strip().upper()
    if not code:
        return None
    now = datetime.now(timezone.utc)
    coupon = db.execute(
        """
        SELECT * FROM coupons
        WHERE upper(code) = %s
          AND active = TRUE
          AND valid_from <= %s
          AND (valid_until IS NULL OR valid_until >= %s)
          AND (max_redemptions IS NULL OR redemptions_count < max_redemptions)
        """,
        (code, now, now),
    ).fetchone()
    return coupon


def calculate_order_pricing(plan_tier: str, coupon: dict | None = None) -> tuple[int, int, int]:
    if plan_tier not in ("standard", "plus"):
        raise ValueError("Érvénytelen csomag.")
    subtotal = int(PLANS[plan_tier]["price_huf"])
    discount = 0
    if coupon:
        if coupon["discount_type"] == "percent":
            discount = round(subtotal * int(coupon["discount_value"]) / 100)
        else:
            discount = int(coupon["discount_value"])
        discount = min(subtotal, max(0, discount))
    total = max(0, subtotal - discount)
    return subtotal, discount, total


def create_order_and_apply_plan(
    db,
    event: dict,
    organizer: dict,
    plan_tier: str,
    provider: str,
    billing: dict,
    coupon_code: str = "",
    auto_mark_paid: bool = False,
) -> dict:
    coupon = validate_coupon(db, coupon_code)
    subtotal, discount, total = calculate_order_pricing(plan_tier, coupon)

    with db.transaction():
        order = db.execute(
            """
            INSERT INTO orders (
                event_id, organizer_id, plan_tier, provider,
                subtotal_amount, discount_amount, total_amount, coupon_id,
                status, billing_name, billing_zip, billing_city, billing_address, billing_tax_number
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                event["id"],
                organizer["id"],
                plan_tier,
                provider,
                subtotal,
                discount,
                total,
                coupon["id"] if coupon else None,
                "paid" if (auto_mark_paid or total == 0) else "pending",
                (billing.get("name") or "").strip(),
                (billing.get("zip") or "").strip(),
                (billing.get("city") or "").strip(),
                (billing.get("address") or "").strip(),
                (billing.get("tax_number") or "").strip(),
            ),
        ).fetchone()

        if order["status"] == "paid":
            _activate_paid_order_in_tx(db, order, coupon)
        return order


def _activate_paid_order_in_tx(db, order: dict, coupon: dict | None = None) -> None:
    plan = PLANS[order["plan_tier"]]
    db.execute(
        """
        UPDATE orders SET status = 'paid', paid_at = COALESCE(paid_at, now())
        WHERE id = %s
        """,
        (order["id"],),
    )
    db.execute(
        """
        UPDATE events
        SET plan_tier = %s,
            max_guests = %s,
            embed_enabled = CASE WHEN %s THEN TRUE ELSE embed_enabled END,
            updated_at = now()
        WHERE id = %s
        """,
        (order["plan_tier"], plan["max_guests"], plan["allow_embed"], order["event_id"]),
    )
    if order.get("coupon_id"):
        if not coupon:
            coupon = db.execute("SELECT * FROM coupons WHERE id = %s", (order["coupon_id"],)).fetchone()
        db.execute(
            "UPDATE coupons SET redemptions_count = redemptions_count + 1 WHERE id = %s",
            (order["coupon_id"],),
        )
        if coupon and coupon.get("partner_id"):
            partner = db.execute("SELECT * FROM partners WHERE id = %s", (coupon["partner_id"],)).fetchone()
            if partner and partner["active"]:
                commission = round(int(order["total_amount"]) * int(partner["commission_bps"]) / 10000)
                db.execute(
                    """
                    INSERT INTO partner_commissions (partner_id, order_id, commission_amount)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (order_id) DO NOTHING
                    """,
                    (partner["id"], order["id"], commission),
                )


def mark_order_paid(db, order_id, provider_payment_id: str | None = None) -> dict | None:
    with db.transaction():
        order = db.execute("SELECT * FROM orders WHERE id = %s FOR UPDATE", (order_id,)).fetchone()
        if not order:
            return None
        if provider_payment_id:
            db.execute("UPDATE orders SET provider_payment_id = %s WHERE id = %s", (provider_payment_id, order_id))
        if order["status"] != "paid":
            _activate_paid_order_in_tx(db, order)
        return db.execute("SELECT * FROM orders WHERE id = %s", (order_id,)).fetchone()


def issue_szamlazz_invoice(order: dict, agent_key: str) -> str | None:
    """Stub adapter for Számlázz.hu Agent API (XML upload). Activated once SZAMLAZZ_AGENT_KEY is set."""
    if not agent_key:
        logger.info("Számlázz.hu kulcs nincs beállítva — számlakiállítás kihagyva (order=%s)", order["id"])
        return None
    # Ready for Számlázz.hu Agent XML POST to https://www.szamlazz.hu/szamla/
    logger.info("Számlázz.hu számla kiállítás indítása (order=%s, total=%s HUF)", order["id"], order["total_amount"])
    return None
