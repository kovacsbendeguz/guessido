from __future__ import annotations

import os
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
        import re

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

        # Demo projector state JSON works
        r_proj = self.client.get("/kivetito/demo-kivetito-2027/state.json")
        self.assertEqual(r_proj.status_code, 200)
        state = r_proj.get_json()
        self.assertGreaterEqual(state["guests_count"], 1)

        # Demo summary Story card PNG renders
        r_png = self.client.get("/e/demo-eskuvo/osszefoglalo/kartya.png?format=story")
        self.assertEqual(r_png.status_code, 200)
        self.assertTrue(r_png.data.startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
