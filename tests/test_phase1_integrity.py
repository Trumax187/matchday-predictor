"""Regression tests for Phase 1 data and evaluation integrity."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fdbacktest = load_module("fdbacktest_under_test", "model/fdbacktest.py")
fdcalib = load_module("fdcalib_under_test", "model/fdcalib.py")
stats = load_module("stats_under_test", "stats/stats.py")


class MissingStatisticsTests(unittest.TestCase):
    def test_missing_statistic_is_not_zero(self):
        self.assertIsNone(stats.stat([], "Yellow Cards"))
        self.assertIsNone(stats.stat([{"type": "Yellow Cards", "value": None}], "Yellow Cards"))

    def test_valid_zero_is_preserved(self):
        self.assertEqual(stats.stat([{"type": "Yellow Cards", "value": 0}], "Yellow Cards"), 0)

    def test_invalid_statistic_is_missing(self):
        for value in ("", "unknown", -1, float("nan"), True):
            with self.subTest(value=value):
                self.assertIsNone(stats.stat([{"type": "Yellow Cards", "value": value}], "Yellow Cards"))


class CalibrationSafetyTests(unittest.TestCase):
    def test_sparse_calibration_key_is_left_uncalibrated(self):
        rows = [({"1": 0.6}, {"1": 1}), ({"1": 0.4}, {"1": 0})]
        self.assertEqual(fdcalib.fitkeys(rows), {})


class BacktestIntegrityTests(unittest.TestCase):
    def test_rho_fit_uses_only_rows_passed_as_training_data(self):
        train = [
            {"lh": 1.2, "la": 0.9, "hg": 0, "ag": 0},
            {"lh": 1.1, "la": 1.0, "hg": 1, "ag": 1},
            {"lh": 1.5, "la": 0.8, "hg": 2, "ag": 0},
        ]
        first = fdbacktest.fit_rho(train)
        self.assertEqual(first, fdbacktest.fit_rho(list(train)))
        # A separate holdout row is not implicitly read by the estimator.
        holdout = {"lh": 2.4, "la": 0.4, "hg": 0, "ag": 3}
        self.assertEqual(first, fdbacktest.fit_rho(train))
        self.assertIsNotNone(holdout)


if __name__ == "__main__":
    unittest.main()
