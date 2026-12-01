from __future__ import annotations

from datetime import date
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from app.game.logic import (
    cashout_for,
    estimated_pool_odds,
    format_recovery_code,
    generate_recovery_code,
    generate_slug,
    normalize_recovery_code,
    payout_for,
    pool_payouts,
    resolve_schedule_close_time,
    validate_outcomes,
    validate_pool_outcomes,
)


class GameLogicTests(unittest.TestCase):
    def test_fixed_payout_floors_decimal_odds(self):
        self.assertEqual(payout_for(100, Decimal("1.60")), 160)
        self.assertEqual(payout_for(15, Decimal("1.33")), 19)
        with self.assertRaises(ValueError):
            payout_for(0, Decimal("2.00"))

    def test_pool_odds_track_crowd_stakes(self):
        self.assertEqual(estimated_pool_odds(900, 800), Decimal("1.13"))
        self.assertEqual(estimated_pool_odds(900, 100), Decimal("9.00"))
        self.assertEqual(estimated_pool_odds(900, 800, 100), Decimal("1.11"))
        self.assertIsNone(estimated_pool_odds(0, 0))

    def test_cashout_bounds_five_to_eighty_five_percent(self):
        self.assertEqual(cashout_for(100, "2.00", "2.00"), 85)
        self.assertEqual(cashout_for(100, "2.00", "4.00"), 42)
        self.assertEqual(cashout_for(100, "1.00", "31.00"), 5)
        self.assertEqual(cashout_for(100, "2.00", "1.25"), 85)

    def test_pool_payouts_conserve_every_token_with_uuid_ids(self):
        picks = [("a1", 101), ("b2", 99), ("c3", 50)]
        payouts = pool_payouts(picks, {"a1", "b2"})
        self.assertEqual(sum(payouts.values()), 250)
        self.assertGreater(payouts["a1"], payouts["b2"])
        self.assertEqual(pool_payouts(picks, set()), {})

    def test_validate_outcomes_and_pool_outcomes(self):
        res = validate_outcomes(["Igen", "Nem"], ["1,85", "2.10"])
        self.assertEqual(res, [("Igen", Decimal("1.85")), ("Nem", Decimal("2.10"))])
        with self.assertRaises(ValueError):
            validate_outcomes(["Igen", "igen"], ["1.50", "2.00"])
        for bad in ("NaN", "Infinity", "0.99", "101"):
            with self.assertRaises(ValueError):
                validate_outcomes(["A", "B"], [bad, "2.00"])

        self.assertEqual(validate_pool_outcomes(["  Anna ", "Bence"]), ["Anna", "Bence"])
        with self.assertRaises(ValueError):
            validate_pool_outcomes(["Csak egy"])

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
