"""Integrity tests for production 1X2 probability calculations."""
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "model"))
from probabilities import probs


class ProbabilityIntegrityTests(unittest.TestCase):
    def test_probabilities_are_bounded_and_sum_to_one(self):
        for lh, la in ((0.05, 0.08), (0.7, 1.2), (1.4, 1.1), (4.5, 0.4), (8.0, 8.0)):
            with self.subTest(lh=lh, la=la):
                result = probs(lh, la)
                self.assertEqual(len(result), 3)
                self.assertTrue(all(math.isfinite(p) for p in result))
                self.assertTrue(all(0.0 <= p <= 1.0 for p in result))
                self.assertAlmostEqual(sum(result), 1.0, places=12)

    def test_symmetric_rates_produce_symmetric_home_and_away_probabilities(self):
        for rate in (0.2, 1.0, 2.7, 7.5):
            with self.subTest(rate=rate):
                home, draw, away = probs(rate, rate)
                self.assertAlmostEqual(home, away, places=12)
                self.assertGreater(draw, 0.0)

    def test_higher_home_rate_increases_home_win_probability(self):
        low_home = probs(0.8, 1.2)[0]
        high_home = probs(2.0, 1.2)[0]
        self.assertGreater(high_home, low_home)

    def test_invalid_expected_goal_rates_are_rejected(self):
        for lh, la in ((0, 1), (-0.1, 1), (float("nan"), 1),
                       (float("inf"), 1), (1, 101), (None, 1),
                       ("not-a-number", 1), (True, 1)):
            with self.subTest(lh=lh, la=la):
                with self.assertRaises(ValueError):
                    probs(lh, la)


if __name__ == "__main__":
    unittest.main()
