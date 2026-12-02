from __future__ import annotations

from datetime import date
import unittest
from zoneinfo import ZoneInfo

from app.game.logic import (
    difficulty_stars,
    effective_token_budget,
    format_recovery_code,
    generate_recovery_code,
    generate_slug,
    normalize_recovery_code,
    points_for,
    recommended_token_budget,
    resolve_schedule_close_time,
    validate_outcome_labels,
    validate_points_per_token,
)


class GameLogicTests(unittest.TestCase):
    def test_points_for_tokens_and_levels(self):
        self.assertEqual(points_for(1, 1), 1)
        self.assertEqual(points_for(2, 2), 4)
        self.assertEqual(points_for(3, 3), 9)
        with self.assertRaises(ValueError):
            points_for(0, 1)
        with self.assertRaises(ValueError):
            points_for(2, 4)

    def test_token_budget_recommendations_and_override(self):
        self.assertEqual(recommended_token_budget(0), 6)
        self.assertEqual(recommended_token_budget(7), 11)
        self.assertEqual(recommended_token_budget(12), 18)
        self.assertEqual(recommended_token_budget(15), 23)
        self.assertEqual(effective_token_budget({"token_budget": None}, 12), 18)
        self.assertEqual(effective_token_budget({"token_budget": 25}, 12), 25)

    def test_difficulty_stars_and_validation(self):
        self.assertEqual(difficulty_stars(1), "★")
        self.assertEqual(difficulty_stars(2), "★★")
        self.assertEqual(difficulty_stars(3), "★★★")
        self.assertEqual(validate_points_per_token("2"), 2)
        for bad in (0, 4, "abc", None):
            with self.assertRaises(ValueError):
                validate_points_per_token(bad)

    def test_validate_outcome_labels(self):
        self.assertEqual(validate_outcome_labels(["  Anna ", "Bence"]), ["Anna", "Bence"])
        with self.assertRaises(ValueError):
            validate_outcome_labels(["Igen", "igen"])
        with self.assertRaises(ValueError):
            validate_outcome_labels(["Csak egy"])

    def test_recovery_code_and_slug_helpers(self):
        code = generate_recovery_code()
        self.assertEqual(len(code), 6)
        formatted = format_recovery_code(code)
        self.assertEqual(len(formatted), 7)
        self.assertEqual(formatted[3], "-")
        self.assertEqual(normalize_recovery_code(formatted.lower()), code)

        slug = generate_slug("Ágnes & Gábor Esküvője!", suffix="ab12")
        self.assertEqual(slug, "agnes-gabor-eskuvoje-ab12")

    def test_schedule_close_time_handles_after_midnight_rollover(self):
        wed_date = date(2027, 6, 12)
        dt_ceremony = resolve_schedule_close_time(wed_date, {"ceremony_start": "16:30"}, "ceremony_start")
        self.assertEqual(dt_ceremony.astimezone(ZoneInfo("Europe/Budapest")).date(), date(2027, 6, 12))
        self.assertEqual(dt_ceremony.astimezone(ZoneInfo("Europe/Budapest")).hour, 16)

        dt_late = resolve_schedule_close_time(wed_date, {"midnight_dance": "00:15"}, "midnight_dance")
        self.assertEqual(dt_late.astimezone(ZoneInfo("Europe/Budapest")).date(), date(2027, 6, 13))
        self.assertEqual(dt_late.astimezone(ZoneInfo("Europe/Budapest")).minute, 15)


if __name__ == "__main__":
    unittest.main()
