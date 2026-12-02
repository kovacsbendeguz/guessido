from __future__ import annotations

import ast
import json
import re
import unittest

from app.config import BASE_DIR, I18N_DIR
from app.game.summary import render_share_card_png
from app.services.billing import calculate_order_pricing
from app.services.i18n import localized, translate


class I18nTemplatesAndAssetsTests(unittest.TestCase):
    def test_hu_and_en_i18n_keys_match_exactly(self):
        hu = json.loads((I18N_DIR / "hu.json").read_text(encoding="utf-8"))
        en = json.loads((I18N_DIR / "en.json").read_text(encoding="utf-8"))
        self.assertEqual(set(hu.keys()), set(en.keys()))
        for k in hu:
            self.assertTrue(hu[k].strip(), f"Empty HU key: {k}")
            self.assertTrue(en[k].strip(), f"Empty EN key: {k}")
        self.assertEqual(translate("nav_picks", "hu"), "Tippek")
        self.assertEqual(translate("nav_picks", "en"), "Predictions")
        self.assertEqual(localized({"question_hu": "Szia", "question_en": "Hello"}, "question", "en"), "Hello")
        self.assertEqual(localized({"question_hu": "Szia", "question_en": ""}, "question", "en"), "Szia")

    def test_every_template_i18n_key_exists(self):
        hu = json.loads((I18N_DIR / "hu.json").read_text(encoding="utf-8"))
        t_re = re.compile(r"\bt\(\s*['\"]([a-z0-9_]+)['\"]\s*[,)]")
        for tpl in (BASE_DIR / "app" / "templates").rglob("*.html"):
            for key in t_re.findall(tpl.read_text(encoding="utf-8")):
                self.assertIn(key, hu, f"Missing i18n key '{key}' in {tpl}")
        for status in ("pending", "won", "lost", "void"):
            self.assertIn(f"status_{status}", hu)
        for level in (1, 2, 3):
            self.assertIn(f"level_{level}", hu)

    def test_no_forbidden_trademark_or_gambling_wording_in_ui(self):
        forbidden = ["tippmix", "fogadásaim", "fogadás elküldése", "fogadás lezárása"]
        files_to_check = list((BASE_DIR / "app" / "templates").rglob("*.html")) + list(I18N_DIR.glob("*.json"))
        for path in files_to_check:
            text = path.read_text(encoding="utf-8").casefold()
            for term in forbidden:
                self.assertNotIn(term, text, f"Forbidden term '{term}' found in {path}")

    def test_all_python_files_compile_cleanly(self):
        py_files = list((BASE_DIR / "app").rglob("*.py")) + list((BASE_DIR / "scripts").rglob("*.py"))
        self.assertGreater(len(py_files), 10)
        for path in py_files:
            source = path.read_text(encoding="utf-8")
            ast.parse(source, filename=str(path))

    def test_all_template_extends_static_files_csrf_and_endpoints(self):
        templates_dir = BASE_DIR / "app" / "templates"
        static_dir = BASE_DIR / "app" / "static"

        defined_endpoints = {"static"}
        routes_dir = BASE_DIR / "app" / "routes"
        for py in routes_dir.glob("*.py"):
            if py.name == "__init__.py":
                continue
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            bp_name = None
            for node in tree.body:
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                    if getattr(node.value.func, "id", "") == "Blueprint" and node.value.args:
                        bp_name = ast.literal_eval(node.value.args[0])
            for node in tree.body:
                if isinstance(node, ast.FunctionDef):
                    for dec in node.decorator_list:
                        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "route":
                            defined_endpoints.add(f"{bp_name}.{node.name}")

        url_for_re = re.compile(r"url_for\(\s*['\"]([^'\"]+)['\"]")
        extends_re = re.compile(r"\{%\s*extends\s+['\"]([^'\"]+)['\"]\s*%\}")
        static_re = re.compile(r"url_for\(\s*['\"]static['\"]\s*,\s*filename\s*=\s*['\"]([^'\"]+)['\"]")
        post_form_re = re.compile(r"<form\b[^>]*method\s*=\s*['\"]post['\"][^>]*>(.*?)</form>", re.IGNORECASE | re.DOTALL)

        for tpl in templates_dir.rglob("*.html"):
            content = tpl.read_text(encoding="utf-8")
            for ep in url_for_re.findall(content):
                self.assertIn(ep, defined_endpoints, f"Unknown endpoint '{ep}' referenced in {tpl}")
            for parent in extends_re.findall(content):
                self.assertTrue((templates_dir / parent).exists(), f"Missing parent template '{parent}' in {tpl}")
            for asset in static_re.findall(content):
                self.assertTrue((static_dir / asset).exists(), f"Missing static asset '{asset}' in {tpl}")
            for form_body in post_form_re.findall(content):
                self.assertIn('name="_csrf"', form_body, f"POST form missing CSRF input in {tpl}")

    def test_billing_pricing_and_coupons(self):
        self.assertEqual(calculate_order_pricing("standard"), (9990, 0, 9990))
        self.assertEqual(calculate_order_pricing("plus"), (14990, 0, 14990))
        self.assertEqual(
            calculate_order_pricing("standard", {"discount_type": "percent", "discount_value": 15}),
            (9990, 1498, 8492),
        )
        self.assertEqual(
            calculate_order_pricing("standard", {"discount_type": "fixed_huf", "discount_value": 50000}),
            (9990, 9990, 0),
        )
        with self.assertRaises(ValueError):
            calculate_order_pricing("free")

    def test_share_card_png_generation_story_and_og(self):
        sample_summary = {
            "event_title": "Anna & Bence",
            "event_date": "2027-06-12",
            "venue_name": "Napfény Pajta",
            "guests_count": 94,
            "total_picks": 412,
            "total_tokens_played": 780,
            "podium": [
                {"rank": 1, "name": "Szabó Eszter", "points": 22, "wins": 6, "total_picks": 8},
                {"rank": 2, "name": "Kovács Marci", "points": 18, "wins": 5, "total_picks": 9},
                {"rank": 3, "name": "Nagy Gábor", "points": 15, "wins": 4, "total_picks": 7},
            ],
            "biggest_hit": {
                "name": "Szabó Eszter",
                "points": 9,
                "tokens": 3,
                "points_per_token": 3,
                "question_hu": "Ki táncol először?",
                "outcome_hu": "Józsi",
            },
        }
        for fmt in ("story", "og"):
            for theme in ("terracotta", "botanical", "classic", "midnight"):
                png = render_share_card_png(sample_summary, theme_key=theme, format_kind=fmt)
                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(png), 5000)


if __name__ == "__main__":
    unittest.main()
