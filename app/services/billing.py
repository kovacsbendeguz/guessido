from __future__ import annotations

from datetime import date, datetime, timezone
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from uuid import UUID
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from app.config import PLANS

logger = logging.getLogger(__name__)

BARION_LIVE_API = "https://api.barion.com"
BARION_TEST_API = "https://api.test.barion.com"
SZAMLAZZ_AGENT_URL = "https://www.szamlazz.hu/szamla/"
SZAMLAZZ_XML_NS = "http://www.szamlazz.hu/xmlszamla"
SZAMLAZZ_XSD_LOC = "http://www.szamlazz.hu/xmlszamla https://www.szamlazz.hu/szamla/docs/xsds/agent/xmlszamla.xsd"


class BillingError(RuntimeError):
    """Fizetési vagy számlázási integrációs hiba."""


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


def set_order_provider_payment_id(db, order_id, provider_payment_id: str) -> None:
    with db.transaction():
        db.execute(
            "UPDATE orders SET provider_payment_id = %s WHERE id = %s",
            (provider_payment_id, order_id),
        )


def mark_order_paid(db, order_id, provider_payment_id: str | None = None) -> dict | None:
    with db.transaction():
        order = db.execute("SELECT * FROM orders WHERE id = %s FOR UPDATE", (order_id,)).fetchone()
        if not order:
            return None
        if provider_payment_id and not order.get("provider_payment_id"):
            db.execute("UPDATE orders SET provider_payment_id = %s WHERE id = %s", (provider_payment_id, order_id))
        if order["status"] != "paid":
            _activate_paid_order_in_tx(db, order)
        return db.execute("SELECT * FROM orders WHERE id = %s", (order_id,)).fetchone()


def mark_order_failed(db, order_id, provider_payment_id: str | None = None) -> dict | None:
    with db.transaction():
        order = db.execute("SELECT * FROM orders WHERE id = %s FOR UPDATE", (order_id,)).fetchone()
        if not order:
            return None
        if provider_payment_id and not order.get("provider_payment_id"):
            db.execute("UPDATE orders SET provider_payment_id = %s WHERE id = %s", (provider_payment_id, order_id))
        if order["status"] == "pending":
            db.execute("UPDATE orders SET status = 'failed' WHERE id = %s", (order_id,))
        return db.execute("SELECT * FROM orders WHERE id = %s", (order_id,)).fetchone()


# -----------------------------------------------------------------------------
# Barion Smart Gateway (v2 Payment/Start + v4 paymentstate)
# -----------------------------------------------------------------------------

def barion_api_base(barion_env: str) -> str:
    return BARION_LIVE_API if (barion_env or "").strip().lower() == "live" else BARION_TEST_API


def _order_reference_code(order_id) -> str:
    return f"GID-{str(order_id).replace('-', '')[:8].upper()}"


def build_barion_start_payload(
    config: dict,
    order: dict,
    event: dict,
    organizer: dict,
    redirect_url: str,
    callback_url: str,
) -> dict:
    pos_key = (config.get("BARION_POS_KEY") or "").strip()
    if not pos_key:
        raise BillingError("A Barion POSKey nincs beállítva.")

    payee = (config.get("BARION_PAYEE_EMAIL") or config.get("SUPPORT_EMAIL") or "").strip()
    if not payee:
        raise BillingError("A Barion kereskedői e-mail cím (BARION_PAYEE_EMAIL) nincs beállítva.")

    total = int(order["total_amount"])
    if total <= 0:
        raise BillingError("Nulla forintos rendeléshez nem indítható Barion fizetés.")

    plan = PLANS[order["plan_tier"]]
    brand_name = config.get("BRAND_NAME", "Guess I Do")
    order_ref = _order_reference_code(order["id"])
    event_title = (event.get("title") or "").strip()
    item_name = f"{brand_name} – {plan['name_hu']}"
    item_desc = f"{plan['name_hu']} ({event_title})" if event_title else plan["name_hu"]
    locale = "en-US" if (organizer.get("preferred_lang") or "hu") == "en" else "hu-HU"

    return {
        "POSKey": pos_key,
        "PaymentType": "Immediate",
        "GuestCheckOut": True,
        "FundingSources": ["All"],
        "PaymentRequestId": str(order["id"]),
        "OrderNumber": order_ref,
        "PayerHint": (organizer.get("email") or "").strip(),
        "RedirectUrl": redirect_url,
        "CallbackUrl": callback_url,
        "Currency": (order.get("currency") or "HUF").upper(),
        "Locale": locale,
        "Transactions": [
            {
                "POSTransactionId": f"TR-{order_ref}",
                "Payee": payee,
                "Total": total,
                "Comment": item_desc[:250],
                "Items": [
                    {
                        "Name": item_name[:250],
                        "Description": item_desc[:500],
                        "Quantity": 1,
                        "Unit": "db",
                        "UnitPrice": total,
                        "ItemTotal": total,
                        "SKU": order["plan_tier"],
                    }
                ],
            }
        ],
    }


def _barion_error_summary(data: dict) -> str:
    errors = data.get("Errors") or []
    if not errors:
        return ""
    parts = []
    for err in errors:
        if isinstance(err, dict):
            code = err.get("ErrorCode") or ""
            title = err.get("Title") or err.get("Description") or ""
            parts.append(f"{code}: {title}".strip(": "))
        else:
            parts.append(str(err))
    return "; ".join(p for p in parts if p)


def _http_json_request(url: str, method: str = "GET", payload: dict | None = None, headers: dict | None = None) -> dict:
    req_headers = {"Accept": "application/json", "User-Agent": "GuessIDo/1.0"}
    if headers:
        req_headers.update(headers)
    data_bytes = None
    if payload is not None:
        data_bytes = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        detail = err_body[:400]
        try:
            parsed = json.loads(err_body)
            summary = _barion_error_summary(parsed)
            if summary:
                detail = summary
        except Exception:
            pass
        logger.error("Barion HTTP %s (%s): %s", exc.code, url, detail)
        raise BillingError(f"Barion hiba ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        logger.error("Barion hálózati hiba (%s): %s", url, exc)
        raise BillingError("A Barion fizetési szolgáltató jelenleg nem elérhető. Próbáld újra pár perc múlva.") from exc
    except json.JSONDecodeError as exc:
        logger.error("Barion érvénytelen JSON válasz (%s): %s", url, exc)
        raise BillingError("Érvénytelen válasz érkezett a Barion szervertől.") from exc


def start_barion_payment(
    config: dict,
    order: dict,
    event: dict,
    organizer: dict,
    redirect_url: str,
    callback_url: str,
) -> dict:
    payload = build_barion_start_payload(config, order, event, organizer, redirect_url, callback_url)
    url = f"{barion_api_base(config.get('BARION_ENV', 'test'))}/v2/Payment/Start"
    data = _http_json_request(url, method="POST", payload=payload)

    err_msg = _barion_error_summary(data)
    if err_msg:
        raise BillingError(f"Barion fizetés indítási hiba: {err_msg}")

    payment_id = (data.get("PaymentId") or "").strip()
    gateway_url = (data.get("GatewayUrl") or "").strip()
    if not payment_id or not gateway_url:
        raise BillingError("A Barion nem adott vissza fizetési azonosítót vagy átirányítási linket.")

    return {
        "payment_id": payment_id,
        "gateway_url": gateway_url,
        "status": data.get("Status", ""),
    }


def get_barion_payment_state(config: dict, payment_id: str) -> dict:
    pos_key = (config.get("BARION_POS_KEY") or "").strip()
    if not pos_key:
        raise BillingError("A Barion POSKey nincs beállítva.")
    clean_id = (payment_id or "").strip()
    if not clean_id:
        raise BillingError("Hiányzó Barion paymentId.")

    quoted_id = urllib.parse.quote(clean_id, safe="")
    url = f"{barion_api_base(config.get('BARION_ENV', 'test'))}/v4/payment/{quoted_id}/paymentstate"
    data = _http_json_request(url, method="GET", headers={"x-pos-key": pos_key})

    err_msg = _barion_error_summary(data)
    if err_msg:
        raise BillingError(f"Barion állapotlekérdezési hiba: {err_msg}")
    return data


def _find_barion_order(db, payment_id: str, payment_request_id: str | None = None) -> dict | None:
    order = db.execute(
        "SELECT * FROM orders WHERE provider_payment_id = %s AND provider = 'barion'",
        (payment_id,),
    ).fetchone()
    if order:
        return order
    if payment_request_id:
        try:
            UUID(str(payment_request_id))
        except ValueError:
            return None
        return db.execute(
            "SELECT * FROM orders WHERE id = %s AND provider = 'barion'",
            (str(payment_request_id),),
        ).fetchone()
    return None


def sync_barion_payment(db, config: dict, payment_id: str) -> dict | None:
    """Szerveroldali Barion állapot-ellenőrzés, idempotens aktiválás és számlakiállítás."""
    state = get_barion_payment_state(config, payment_id)
    barion_status = (state.get("Status") or "").strip()
    order = _find_barion_order(db, payment_id, state.get("PaymentRequestId"))
    if not order:
        logger.warning("Barion callback ismeretlen rendeléshez: paymentId=%s", payment_id)
        return None

    if barion_status == "Succeeded":
        state_currency = (state.get("Currency") or "").upper()
        order_currency = (order.get("currency") or "HUF").upper()
        if state_currency and state_currency != order_currency:
            logger.error(
                "Barion deviza eltérés (order=%s): várt=%s, kapott=%s",
                order["id"],
                order_currency,
                state_currency,
            )
            raise BillingError("Barion fizetési deviza eltérés.")

        try:
            paid_total = int(round(float(state.get("Total", 0))))
        except (TypeError, ValueError) as exc:
            raise BillingError("Érvénytelen összeg a Barion válaszban.") from exc

        if paid_total != int(order["total_amount"]):
            logger.error(
                "Barion összeg eltérés (order=%s): várt=%s, kapott=%s",
                order["id"],
                order["total_amount"],
                paid_total,
            )
            raise BillingError("Barion fizetési összeg eltérés.")

        updated = mark_order_paid(db, order["id"], provider_payment_id=payment_id)
        if updated and not updated.get("invoice_number"):
            issue_and_record_szamlazz_invoice(db, updated["id"], config)
            updated = db.execute("SELECT * FROM orders WHERE id = %s", (updated["id"],)).fetchone()
        return updated

    if barion_status in ("Canceled", "Failed", "Expired"):
        return mark_order_failed(db, order["id"], provider_payment_id=payment_id)

    if not order.get("provider_payment_id"):
        set_order_provider_payment_id(db, order["id"], payment_id)
        order = db.execute("SELECT * FROM orders WHERE id = %s", (order["id"],)).fetchone()
    return order


# -----------------------------------------------------------------------------
# Számlázz.hu Számla Agent (XML API)
# -----------------------------------------------------------------------------

def _compute_vat_breakdown(gross_amount: int, vat_key: str) -> tuple[str, str, str]:
    """Visszaadja a (netto, afa, brutto) értékeket Számlázz.hu formátumban."""
    gross = float(gross_amount)
    key = (vat_key or "AAM").strip().upper()
    if key.isdigit():
        rate = int(key)
        net = round(gross / (1.0 + rate / 100.0), 2)
        vat = round(gross - net, 2)
        return f"{net:.2f}", f"{vat:.2f}", f"{gross:.2f}"
    # Speciális áfakulcsok (AAM, TAM, EU, stb.) → 0 ÁFA, nettó = bruttó
    return f"{gross:.2f}", "0.00", f"{gross:.2f}"


def _sub(parent: ET.Element, tag: str, text: str) -> ET.Element:
    el = ET.SubElement(parent, tag)
    el.text = text
    return el


def build_szamlazz_invoice_xml(
    order: dict,
    agent_key: str,
    organizer_email: str = "",
    config: dict | None = None,
    event_title: str = "",
    today: date | None = None,
) -> bytes:
    """Szigorú xmlszamla.xsd sorrendű Számla Agent XML összeállítása."""
    cfg = config or {}
    if today is None:
        tz = ZoneInfo(cfg.get("APP_TIMEZONE", "Europe/Budapest"))
        today = datetime.now(tz).date()
    date_str = today.isoformat()

    eszamla = bool(cfg.get("SZAMLAZZ_ESZAMLA", True))
    vat_key = (cfg.get("SZAMLAZZ_VAT_KEY") or "AAM").strip()
    prefix = (cfg.get("SZAMLAZZ_PREFIX") or "").strip()
    brand_name = cfg.get("BRAND_NAME", "Guess I Do")

    plan = PLANS.get(order["plan_tier"], {"name_hu": order["plan_tier"]})
    order_ref = _order_reference_code(order["id"])
    total = int(order["total_amount"])
    net_str, vat_str, gross_str = _compute_vat_breakdown(total, vat_key)

    provider = (order.get("provider") or "manual").lower()
    fizmod = "Barion" if provider == "barion" else "bankkártya"

    root = ET.Element(
        "xmlszamla",
        {
            "xmlns": SZAMLAZZ_XML_NS,
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
            "xsi:schemaLocation": SZAMLAZZ_XSD_LOC,
        },
    )

    # 1. <beallitasok> — kötött sorrend
    beallitasok = ET.SubElement(root, "beallitasok")
    _sub(beallitasok, "szamlaagentkulcs", agent_key.strip())
    _sub(beallitasok, "eszamla", "true" if eszamla else "false")
    _sub(beallitasok, "szamlaLetoltes", "false")
    _sub(beallitasok, "valaszVerzio", "2")
    _sub(beallitasok, "szamlaKulsoAzon", str(order["id"]))

    # 2. <fejlec> — kötött sorrend
    fejlec = ET.SubElement(root, "fejlec")
    _sub(fejlec, "keltDatum", date_str)
    _sub(fejlec, "teljesitesDatum", date_str)
    _sub(fejlec, "fizetesiHataridoDatum", date_str)
    _sub(fejlec, "fizmod", fizmod)
    _sub(fejlec, "penznem", (order.get("currency") or "HUF").upper())
    _sub(fejlec, "szamlaNyelve", "hu")
    comment = f"Köszönjük a megrendelést! ({brand_name} – {order_ref})"
    if order.get("provider_payment_id"):
        comment += f" | Fizetés azonosító: {order['provider_payment_id']}"
    _sub(fejlec, "megjegyzes", comment)
    _sub(fejlec, "rendelesSzam", order_ref)
    if prefix:
        _sub(fejlec, "szamlaszamElotag", prefix)
    _sub(fejlec, "fizetve", "true")

    # 3. <elado> — a Számlázz.hu fiók alapértelmezett eladói adatait használja
    ET.SubElement(root, "elado")

    # 4. <vevo> — kötött sorrend
    vevo = ET.SubElement(root, "vevo")
    tax_number = (order.get("billing_tax_number") or "").strip()
    clean_email = (organizer_email or "").strip()
    _sub(vevo, "nev", (order.get("billing_name") or "").strip() or clean_email or "Megrendelő")
    _sub(vevo, "orszag", "Magyarország")
    _sub(vevo, "irsz", (order.get("billing_zip") or "").strip())
    _sub(vevo, "telepules", (order.get("billing_city") or "").strip())
    _sub(vevo, "cim", (order.get("billing_address") or "").strip())
    if clean_email:
        _sub(vevo, "email", clean_email)
        _sub(vevo, "sendEmail", "true")
    else:
        _sub(vevo, "sendEmail", "false")
    _sub(vevo, "adoalany", "1" if tax_number else "-1")
    if tax_number:
        _sub(vevo, "adoszam", tax_number)

    # 5. <tetelek>
    tetelek = ET.SubElement(root, "tetelek")
    tetel = ET.SubElement(tetelek, "tetel")
    item_label = f"{brand_name} – {plan['name_hu']}"
    if event_title:
        item_label = f"{item_label} ({event_title})"
    _sub(tetel, "megnevezes", item_label)
    _sub(tetel, "mennyiseg", "1")
    _sub(tetel, "mennyisegiEgyseg", "db")
    _sub(tetel, "nettoEgysegar", net_str)
    _sub(tetel, "afakulcs", vat_key)
    _sub(tetel, "nettoErtek", net_str)
    _sub(tetel, "afaErtek", vat_str)
    _sub(tetel, "bruttoErtek", gross_str)
    _sub(tetel, "megjegyzes", "Egyszeri esemény-hozzáférés (digitális szoftverszolgáltatás)")

    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _encode_multipart_xml(field_name: str, filename: str, xml_bytes: bytes) -> tuple[bytes, str]:
    boundary = "----GuessIDoSzamlazzBoundary7MA4YWxkTrZu0gW"
    parts = [
        f"--{boundary}\r\n".encode("ascii"),
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("ascii"),
        b"Content-Type: application/xml; charset=utf-8\r\n\r\n",
        xml_bytes,
        f"\r\n--{boundary}--\r\n".encode("ascii"),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _parse_szamlazz_response(headers: dict, body_bytes: bytes) -> tuple[str | None, str | None]:
    lower_headers = {k.lower(): v for k, v in headers.items()}
    invoice_num = (lower_headers.get("szlahu_szamlaszam") or "").strip() or None
    err_code = (lower_headers.get("szlahu_error_code") or "").strip()
    err_msg = urllib.parse.unquote_plus(lower_headers.get("szlahu_error") or "").strip()

    if body_bytes and (not invoice_num or not err_code):
        try:
            xml_root = ET.fromstring(body_bytes)
            for el in xml_root.iter():
                local = el.tag.split("}", 1)[-1]
                text = (el.text or "").strip()
                if local == "szamlaszam" and text and not invoice_num:
                    invoice_num = text
                elif local == "hibakod" and text and not err_code:
                    err_code = text
                elif local == "hibauzenet" and text and not err_msg:
                    err_msg = text
        except ET.ParseError:
            pass

    error = f"[{err_code}] {err_msg}".strip() if (err_code or err_msg) else None
    return invoice_num, error


def issue_szamlazz_invoice(
    order: dict,
    agent_key: str,
    organizer_email: str = "",
    config: dict | None = None,
    event_title: str = "",
) -> str | None:
    """Számlázz.hu Számla Agent XML számlakiállítás. Sikeres kiállításkor a számlaszámot adja vissza."""
    clean_key = (agent_key or "").strip()
    if not clean_key:
        logger.info("Számlázz.hu kulcs nincs beállítva — számlakiállítás kihagyva (order=%s)", order["id"])
        return None
    if int(order.get("total_amount", 0)) <= 0:
        logger.info("0 Ft-os rendelés — számlakiállítás kihagyva (order=%s)", order["id"])
        return None

    xml_bytes = build_szamlazz_invoice_xml(
        order,
        agent_key=clean_key,
        organizer_email=organizer_email,
        config=config,
        event_title=event_title,
    )
    body, content_type = _encode_multipart_xml("action-xmlagentxmlfile", "szamla.xml", xml_bytes)
    req = urllib.request.Request(
        SZAMLAZZ_AGENT_URL,
        data=body,
        headers={"Content-Type": content_type, "User-Agent": "GuessIDo/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            resp_body = resp.read()
            invoice_num, err = _parse_szamlazz_response(dict(resp.headers.items()), resp_body)
            if err:
                logger.error("Számlázz.hu hiba (order=%s): %s", order["id"], err)
                return None
            if invoice_num:
                logger.info("Számlázz.hu számla kiállítva: %s (order=%s)", invoice_num, order["id"])
                return invoice_num
            logger.error("Számlázz.hu válaszban nem szerepelt számlaszám (order=%s)", order["id"])
            return None
    except Exception as exc:
        logger.error("Számlázz.hu hálózati/HTTP hiba (order=%s): %s", order["id"], exc)
        return None


def issue_and_record_szamlazz_invoice(db, order_id, config: dict) -> str | None:
    """Idempotens számlakiállítás és a számlaszám rögzítése az orders táblában."""
    agent_key = (config.get("SZAMLAZZ_AGENT_KEY") or "").strip()
    if not agent_key:
        return None

    row = db.execute(
        """
        SELECT o.*, org.email AS organizer_email, e.title AS event_title
        FROM orders o
        JOIN organizers org ON org.id = o.organizer_id
        JOIN events e ON e.id = o.event_id
        WHERE o.id = %s
        """,
        (order_id,),
    ).fetchone()
    if not row:
        return None
    if row.get("invoice_number"):
        return row["invoice_number"]
    if row["status"] != "paid" or int(row["total_amount"]) <= 0:
        return None

    invoice_num = issue_szamlazz_invoice(
        row,
        agent_key=agent_key,
        organizer_email=row.get("organizer_email") or "",
        config=config,
        event_title=row.get("event_title") or "",
    )
    if invoice_num:
        with db.transaction():
            db.execute(
                """
                UPDATE orders
                SET invoice_number = COALESCE(invoice_number, %s),
                    invoiced_at = COALESCE(invoiced_at, now())
                WHERE id = %s
                """,
                (invoice_num, order_id),
            )
    return invoice_num
