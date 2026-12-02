from __future__ import annotations

from datetime import date
import json
import unittest
from unittest.mock import patch
from uuid import uuid4
import xml.etree.ElementTree as ET

from app.services.billing import (
    BARION_LIVE_API,
    BARION_TEST_API,
    BillingError,
    SZAMLAZZ_XML_NS,
    barion_api_base,
    build_barion_start_payload,
    build_szamlazz_invoice_xml,
    get_barion_payment_state,
    issue_szamlazz_invoice,
    start_barion_payment,
    sync_barion_payment,
)


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200, headers: dict | None = None):
        self._body = body
        self.status = status
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeCursor:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeTx:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeBillingDB:
    """Egyszerű in-memory DB stub a Barion sync + Számlázz.hu idempotencia teszteléséhez."""

    def __init__(self, order: dict, organizer_email: str = "par@example.com", event_title: str = "Anna & Bence"):
        self.order = dict(order)
        self.organizer_email = organizer_email
        self.event_title = event_title
        self.event_updates: list[tuple] = []

    def transaction(self):
        return _FakeTx()

    def execute(self, sql: str, params=()):
        q = " ".join(sql.split()).lower()
        if "from orders o join organizers" in q:
            if str(params[0]) == str(self.order["id"]):
                row = dict(self.order)
                row["organizer_email"] = self.organizer_email
                row["event_title"] = self.event_title
                return _FakeCursor(row)
            return _FakeCursor(None)
        if "select * from orders where provider_payment_id" in q:
            if self.order.get("provider_payment_id") == params[0] and self.order.get("provider") == "barion":
                return _FakeCursor(dict(self.order))
            return _FakeCursor(None)
        if "select * from orders where id = %s" in q:
            if str(self.order["id"]) == str(params[0]):
                return _FakeCursor(dict(self.order))
            return _FakeCursor(None)
        if q.startswith("update orders set provider_payment_id"):
            self.order["provider_payment_id"] = params[0]
            return _FakeCursor(None)
        if q.startswith("update orders set status = 'paid'"):
            self.order["status"] = "paid"
            return _FakeCursor(None)
        if q.startswith("update orders set status = 'failed'"):
            self.order["status"] = "failed"
            return _FakeCursor(None)
        if q.startswith("update orders set invoice_number"):
            if not self.order.get("invoice_number"):
                self.order["invoice_number"] = params[0]
            return _FakeCursor(None)
        if q.startswith("update events set plan_tier"):
            self.event_updates.append(params)
            return _FakeCursor(None)
        return _FakeCursor(None)


class BillingIntegrationUnitTests(unittest.TestCase):
    def setUp(self):
        self.order_id = str(uuid4())
        self.event_id = str(uuid4())
        self.organizer_id = str(uuid4())
        self.order = {
            "id": self.order_id,
            "event_id": self.event_id,
            "organizer_id": self.organizer_id,
            "plan_tier": "standard",
            "provider": "barion",
            "provider_payment_id": None,
            "currency": "HUF",
            "subtotal_amount": 9990,
            "discount_amount": 0,
            "total_amount": 9990,
            "coupon_id": None,
            "status": "pending",
            "billing_name": "Kovács Anna",
            "billing_zip": "1051",
            "billing_city": "Budapest",
            "billing_address": "Példa utca 12.",
            "billing_tax_number": "",
            "invoice_number": None,
        }
        self.event = {"id": self.event_id, "slug": "anna-es-bence", "title": "Anna & Bence"}
        self.organizer = {"id": self.organizer_id, "email": "anna@example.com", "preferred_lang": "hu"}
        self.config = {
            "BRAND_NAME": "Guess I Do",
            "SUPPORT_EMAIL": "hello@guessido.com",
            "APP_TIMEZONE": "Europe/Budapest",
            "BARION_POS_KEY": "test-pos-key-1234",
            "BARION_PAYEE_EMAIL": "barion@guessido.com",
            "BARION_ENV": "test",
            "SZAMLAZZ_AGENT_KEY": "szamlazz-test-agent-key",
            "SZAMLAZZ_ESZAMLA": True,
            "SZAMLAZZ_VAT_KEY": "AAM",
            "SZAMLAZZ_PREFIX": "",
        }

    def test_barion_api_base(self):
        self.assertEqual(barion_api_base("live"), BARION_LIVE_API)
        self.assertEqual(barion_api_base("LIVE"), BARION_LIVE_API)
        self.assertEqual(barion_api_base("test"), BARION_TEST_API)
        self.assertEqual(barion_api_base(""), BARION_TEST_API)

    def test_build_barion_start_payload(self):
        payload = build_barion_start_payload(
            self.config,
            self.order,
            self.event,
            self.organizer,
            redirect_url="https://guessido.com/app/e/anna-es-bence/upgrade/barion-return",
            callback_url="https://guessido.com/webhooks/barion",
        )
        self.assertEqual(payload["POSKey"], "test-pos-key-1234")
        self.assertEqual(payload["PaymentType"], "Immediate")
        self.assertEqual(payload["PaymentRequestId"], self.order_id)
        self.assertEqual(payload["Currency"], "HUF")
        self.assertEqual(payload["Locale"], "hu-HU")
        self.assertEqual(payload["Transactions"][0]["Payee"], "barion@guessido.com")
        self.assertEqual(payload["Transactions"][0]["Total"], 9990)
        self.assertEqual(payload["Transactions"][0]["Items"][0]["ItemTotal"], 9990)

    def test_start_barion_payment_success_and_error(self):
        fake_resp = _FakeHTTPResponse(
            json.dumps(
                {
                    "PaymentId": "barion-pay-001",
                    "GatewayUrl": "https://secure.test.barion.com/Pay?Id=barion-pay-001",
                    "Status": "Prepared",
                    "Errors": [],
                }
            ).encode("utf-8")
        )
        with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
            res = start_barion_payment(
                self.config,
                self.order,
                self.event,
                self.organizer,
                redirect_url="https://guessido.com/return",
                callback_url="https://guessido.com/webhooks/barion",
            )
            self.assertEqual(res["payment_id"], "barion-pay-001")
            self.assertIn("secure.test.barion.com", res["gateway_url"])
            req = mock_open.call_args[0][0]
            self.assertEqual(req.full_url, f"{BARION_TEST_API}/v2/Payment/Start")

        err_resp = _FakeHTTPResponse(
            json.dumps({"Errors": [{"ErrorCode": "InvalidPOSKey", "Title": "Hibás POSKey"}]}).encode("utf-8")
        )
        with patch("urllib.request.urlopen", return_value=err_resp):
            with self.assertRaises(BillingError):
                start_barion_payment(
                    self.config,
                    self.order,
                    self.event,
                    self.organizer,
                    redirect_url="https://guessido.com/return",
                    callback_url="https://guessido.com/webhooks/barion",
                )

    def test_get_barion_payment_state_uses_v4_header(self):
        fake_resp = _FakeHTTPResponse(
            json.dumps({"PaymentId": "pay-1", "Status": "Succeeded", "Total": 9990, "Currency": "HUF"}).encode("utf-8")
        )
        with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
            state = get_barion_payment_state(self.config, "pay-1")
            self.assertEqual(state["Status"], "Succeeded")
            req = mock_open.call_args[0][0]
            self.assertEqual(req.full_url, f"{BARION_TEST_API}/v4/payment/pay-1/paymentstate")
            self.assertEqual(req.get_header("X-pos-key"), "test-pos-key-1234")

    def test_szamlazz_xml_aam_consumer_strict_element_order(self):
        xml_bytes = build_szamlazz_invoice_xml(
            self.order,
            agent_key="agent-secret-key",
            organizer_email="anna@example.com",
            config=self.config,
            event_title="Anna & Bence",
            today=date(2026, 6, 12),
        )
        root = ET.fromstring(xml_bytes)
        ns = {"s": SZAMLAZZ_XML_NS}
        self.assertEqual([c.tag.split("}")[-1] for c in root], ["beallitasok", "fejlec", "elado", "vevo", "tetelek"])

        beall = root.find("s:beallitasok", ns)
        self.assertEqual(
            [c.tag.split("}")[-1] for c in beall],
            ["szamlaagentkulcs", "eszamla", "szamlaLetoltes", "valaszVerzio", "szamlaKulsoAzon"],
        )
        self.assertEqual(beall.findtext("s:szamlaKulsoAzon", namespaces=ns), self.order_id)
        self.assertEqual(beall.findtext("s:eszamla", namespaces=ns), "true")

        fejlec = root.find("s:fejlec", ns)
        self.assertEqual(
            [c.tag.split("}")[-1] for c in fejlec],
            [
                "keltDatum",
                "teljesitesDatum",
                "fizetesiHataridoDatum",
                "fizmod",
                "penznem",
                "szamlaNyelve",
                "megjegyzes",
                "rendelesSzam",
                "fizetve",
            ],
        )
        self.assertEqual(fejlec.findtext("s:keltDatum", namespaces=ns), "2026-06-12")
        self.assertEqual(fejlec.findtext("s:fizmod", namespaces=ns), "Barion")

        vevo = root.find("s:vevo", ns)
        self.assertEqual(vevo.findtext("s:adoalany", namespaces=ns), "-1")
        self.assertIsNone(vevo.find("s:adoszam", ns))

        tetel = root.find("s:tetelek/s:tetel", ns)
        self.assertEqual(tetel.findtext("s:afakulcs", namespaces=ns), "AAM")
        self.assertEqual(tetel.findtext("s:nettoErtek", namespaces=ns), "9990.00")
        self.assertEqual(tetel.findtext("s:afaErtek", namespaces=ns), "0.00")
        self.assertEqual(tetel.findtext("s:bruttoErtek", namespaces=ns), "9990.00")

    def test_szamlazz_xml_b2b_with_27_vat_and_prefix(self):
        b2b_order = dict(self.order, billing_tax_number="12345678-2-41", total_amount=12700)
        cfg = dict(self.config, SZAMLAZZ_VAT_KEY="27", SZAMLAZZ_PREFIX="GID", SZAMLAZZ_ESZAMLA=False)
        xml_bytes = build_szamlazz_invoice_xml(
            b2b_order,
            agent_key="agent-key",
            organizer_email="ceg@example.com",
            config=cfg,
            today=date(2026, 6, 12),
        )
        root = ET.fromstring(xml_bytes)
        ns = {"s": SZAMLAZZ_XML_NS}
        self.assertEqual(root.findtext("s:beallitasok/s:eszamla", namespaces=ns), "false")
        self.assertEqual(root.findtext("s:fejlec/s:szamlaszamElotag", namespaces=ns), "GID")
        self.assertEqual(root.findtext("s:vevo/s:adoalany", namespaces=ns), "1")
        self.assertEqual(root.findtext("s:vevo/s:adoszam", namespaces=ns), "12345678-2-41")
        self.assertEqual(root.findtext("s:tetelek/s:tetel/s:nettoErtek", namespaces=ns), "10000.00")
        self.assertEqual(root.findtext("s:tetelek/s:tetel/s:afaErtek", namespaces=ns), "2700.00")
        self.assertEqual(root.findtext("s:tetelek/s:tetel/s:bruttoErtek", namespaces=ns), "12700.00")

    def test_issue_szamlazz_invoice_parses_header_and_skips_zero(self):
        zero_order = dict(self.order, total_amount=0)
        self.assertIsNone(issue_szamlazz_invoice(zero_order, "agent-key"))
        self.assertIsNone(issue_szamlazz_invoice(self.order, ""))

        fake_resp = _FakeHTTPResponse(
            b"<xmlszamlavalasz><sikeres>true</sikeres><szamlaszam>E-GID-2026-1</szamlaszam></xmlszamlavalasz>",
            headers={"szlahu_szamlaszam": "E-GID-2026-1"},
        )
        with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
            inv = issue_szamlazz_invoice(self.order, "agent-key", organizer_email="anna@example.com", config=self.config)
            self.assertEqual(inv, "E-GID-2026-1")
            req = mock_open.call_args[0][0]
            self.assertIn(b'name="action-xmlagentxmlfile"', req.data)

    def test_sync_barion_payment_succeeded_is_idempotent_and_rejects_mismatch(self):
        db = _FakeBillingDB(self.order)
        barion_ok = {
            "PaymentId": "pay-ok-1",
            "PaymentRequestId": self.order_id,
            "Status": "Succeeded",
            "Currency": "HUF",
            "Total": 9990,
        }
        with (
            patch("app.services.billing.get_barion_payment_state", return_value=barion_ok),
            patch("app.services.billing.issue_szamlazz_invoice", return_value="E-2026-42") as mock_inv,
        ):
            res1 = sync_barion_payment(db, self.config, "pay-ok-1")
            self.assertEqual(res1["status"], "paid")
            self.assertEqual(res1["invoice_number"], "E-2026-42")
            self.assertEqual(len(db.event_updates), 1)
            self.assertEqual(mock_inv.call_count, 1)

            # Második (dupla) callback nem aktivál és nem számláz újra!
            res2 = sync_barion_payment(db, self.config, "pay-ok-1")
            self.assertEqual(res2["status"], "paid")
            self.assertEqual(len(db.event_updates), 1)
            self.assertEqual(mock_inv.call_count, 1)

        # Összeg-eltérés elutasítása
        db_bad = _FakeBillingDB(self.order)
        barion_tampered = dict(barion_ok, Total=100)
        with patch("app.services.billing.get_barion_payment_state", return_value=barion_tampered):
            with self.assertRaises(BillingError):
                sync_barion_payment(db_bad, self.config, "pay-ok-1")
            self.assertEqual(db_bad.order["status"], "pending")

        # Megszakított fizetés -> failed
        db_cancel = _FakeBillingDB(self.order)
        barion_cancel = dict(barion_ok, Status="Canceled")
        with patch("app.services.billing.get_barion_payment_state", return_value=barion_cancel):
            res_c = sync_barion_payment(db_cancel, self.config, "pay-ok-1")
            self.assertEqual(res_c["status"], "failed")


if __name__ == "__main__":
    unittest.main()
