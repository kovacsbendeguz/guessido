from __future__ import annotations

import os
import re
import unittest
from uuid import uuid4

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")


@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL / DATABASE_URL nincs beállítva (futtasd Dockerben: make test-docker)")
class PostgresIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import create_app

        cls.app = create_app(
            {
                "DATABASE_URL": TEST_DATABASE_URL,
                "SECRET_KEY": "integration-test-secret",
                "TESTING": True,
                "SEED_DEMO_EVENT": True,
            },
            init_db=True,
        )

    def setUp(self):
        self.client = self.app.test_client()

    def _get_csrf(self, html: bytes) -> str:
        m = re.search(rb'name="_csrf"\s+value="([^"]+)"', html)
        self.assertIsNotNone(m, "CSRF token not found in response")
        return m.group(1).decode()

    def test_health_landing_and_demo_flow(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "ok")

        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Ingyenes kipróbálás".encode(), r.data)

        r = self.client.get("/demo", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        csrf = self._get_csrf(r.data)

        guest_name = f"Teszt Vendég {uuid4().hex[:6]}"
        r = self.client.post(
            "/e/demo-eskuvo",
            data={"_csrf": csrf, "action": "join", "display_name": guest_name},
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn(guest_name.encode(), r.data)

        # Place a 2-token pick, update to 3 tokens, then remove it
        pred_m = re.search(rb'name="prediction_id"\s+value="([^"]+)"', r.data)
        out_m = re.search(rb'name="outcome_id"\s+value="([^"]+)"', r.data)
        self.assertIsNotNone(pred_m)
        self.assertIsNotNone(out_m)
        pred_id = pred_m.group(1).decode()
        out_id = out_m.group(1).decode()
        csrf2 = self._get_csrf(r.data)

        r_pick = self.client.post(
            "/e/demo-eskuvo/tipp",
            data={"_csrf": csrf2, "prediction_id": pred_id, "outcome_id": out_id, "tokens": "2"},
            follow_redirects=True,
        )
        self.assertEqual(r_pick.status_code, 200)
        self.assertIn("Tipp elmentve (2 zseton)".encode(), r_pick.data)

        r_upd = self.client.post(
            "/e/demo-eskuvo/tipp",
            data={"_csrf": csrf2, "prediction_id": pred_id, "outcome_id": out_id, "tokens": "3"},
            follow_redirects=True,
        )
        self.assertEqual(r_upd.status_code, 200)
        self.assertIn("Tipp elmentve (3 zseton)".encode(), r_upd.data)

        r_del = self.client.post(
            "/e/demo-eskuvo/tipp/torles",
            data={"_csrf": csrf2, "prediction_id": pred_id},
            follow_redirects=True,
        )
        self.assertEqual(r_del.status_code, 200)
        self.assertIn("+3 zseton".encode(), r_del.data)

        # Story leaderboard renders
        r_lb = self.client.get("/e/demo-eskuvo/ranglista")
        self.assertEqual(r_lb.status_code, 200)
        self.assertIn(guest_name.encode(), r_lb.data)

        # Demo projector state JSON works
        r_proj = self.client.get("/kivetito/demo-kivetito-2027/state.json")
        self.assertEqual(r_proj.status_code, 200)
        state = r_proj.get_json()
        self.assertGreaterEqual(state["guests_count"], 1)
        self.assertIn("token_budget", state)

        # Demo summary Story card PNG renders
        r_png = self.client.get("/e/demo-eskuvo/osszefoglalo/kartya.png?format=story")
        self.assertEqual(r_png.status_code, 200)
        self.assertTrue(r_png.data.startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
