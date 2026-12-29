"""Tests for out-of-sample probability calibration diagnostics."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "model"))
from calibration_metrics import multiclass_brier, reliability


class CalibrationMetricsTests(unittest.TestCase):
    def test_perfect_binary_forecasts_have_zero_brier_and_ece(self):
        result = reliability([0.0, 1.0, 0.0, 1.0], [0, 1, 0, 1])
        self.assertEqual(result["brier"], 0.0)
        self.assertEqual(result["ece"], 0.0)
        self.assertEqual(result["mean_probability"], 0.5)
        self.assertEqual(result["observed_rate"], 0.5)

    def test_reliability_reports_forecast_and_observed_rate(self):
        result = reliability([0.2, 0.3, 0.8, 0.9], [0, 1, 1, 1], bins=2)
        self.assertAlmostEqual(result["mean_probability"], 0.55)
        self.assertAlmostEqual(result["observed_rate"], 0.75)
        self.assertGreaterEqual(result["ece"], 0.0)
        self.assertLessEqual(result["ece"], 1.0)

    def test_multiclass_brier_score(self):
        score = multiclass_brier(
            [[0.8, 0.1, 0.1], [0.2, 0.6, 0.2]],
            [0, 1],
        )
        self.assertAlmostEqual(score, 0.15)

    def test_invalid_probability_rows_are_rejected(self):
        with self.assertRaises(ValueError):
            multiclass_brier([[0.2, 0.2, 0.2]], [0])
        with self.assertRaises(ValueError):
            reliability([1.2], [1])
        with self.assertRaises(ValueError):
            reliability([0.5], [2])


if __name__ == "__main__":
    unittest.main()
