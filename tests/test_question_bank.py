from __future__ import annotations

from collections import Counter
from decimal import Decimal
import json
import unittest

from app.config import DATA_DIR


class QuestionBankTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((DATA_DIR / "question_bank.json").read_text(encoding="utf-8"))
        self.questions = self.data["questions"]
        self.categories = {c["id"] for c in self.data["categories"]}

    def test_at_least_80_questions_and_all_9_categories_covered(self):
        self.assertGreaterEqual(len(self.questions), 80)
        self.assertEqual(len(self.categories), 9)
        by_cat = Counter(q["category"] for q in self.questions)
        for cat in self.categories:
            self.assertGreaterEqual(by_cat[cat], 8, f"Too few questions in {cat}")

    def test_all_five_question_types_present(self):
        types = {q["question_type"] for q in self.questions}
        self.assertEqual(types, {"yes_no", "time", "number", "choice", "guest_name"})

    def test_each_question_is_valid_bilingual_and_has_valid_odds(self):
        ids = set()
        for q in self.questions:
            self.assertNotIn(q["id"], ids)
            ids.add(q["id"])
            self.assertTrue(q["question_hu"].strip())
            self.assertTrue(q["question_en"].strip())
            self.assertTrue(q["resolution_rule_hu"].strip())
            self.assertTrue(q["resolution_rule_en"].strip())
            outcomes = q["default_outcomes"]
            self.assertGreaterEqual(len(outcomes), 2)
            labels = [o["label_hu"].casefold() for o in outcomes]
            self.assertEqual(len(labels), len(set(labels)), q["id"])
            for o in outcomes:
                self.assertTrue(o["label_hu"].strip())
                self.assertTrue(o["label_en"].strip())
                d = Decimal(str(o["odds"]))
                self.assertGreaterEqual(d, Decimal("1.01"))
                self.assertLessEqual(d, Decimal("100.00"))


if __name__ == "__main__":
    unittest.main()
