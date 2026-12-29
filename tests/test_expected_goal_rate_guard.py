"""Tests for guarding fitted expected-goal rates."""
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "model"))
from expected_goals import rates_from_log


class ExpectedGoalRateGuardTests(unittest.TestCase):
    def test_valid_log_rates_are_converted(self):
        home, away = rates_from_log(math.log(1.7), math.log(0.9))
        self.assertAlmostEqual(home, 1.7)
        self.assertAlmostEqual(away, 0.9)

    def test_rate_at_upper_limit_is_allowed(self):
        home, away = rates_from_log(math.log(100), math.log(1.0))
        self.assertAlmostEqual(home, 100.0)
        self.assertAlmostEqual(away, 1.0)

    def test_non_finite_or_excessive_log_rates_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf"), math.log(101)):
            with self.subTest(value=value):
                with self.assertRaises(ArithmeticError):
                    rates_from_log(value, 0.0)

    def test_underflow_to_zero_is_rejected(self):
        with self.assertRaises(ArithmeticError):
            rates_from_log(-1000.0, 0.0)

    def test_non_numeric_and_boolean_inputs_are_rejected(self):
        for value in (None, "bad", True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    rates_from_log(value, 0.0)


if __name__ == "__main__":
    unittest.main()
