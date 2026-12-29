"""Regression tests for incomplete bookmaker market coverage in reports."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "model"))
import fdbacktest


class BacktestReportTests(unittest.TestCase):
    def test_report_skips_over_under_metrics_when_holdout_has_no_totals_odds(self):
        rows = []
        scores = [(1, 0), (0, 0), (2, 1), (1, 2), (0, 1), (3, 1)]
        for index, (hg, ag) in enumerate(scores):
            rows.append({
                "d": f"2025-01-{index + 1:02d}",
                "lh": 1.35 + index * 0.03,
                "la": 1.05 + index * 0.02,
                "hg": hg,
                "ag": ag,
                "po": [2.1, 3.2, 3.6],
                "pc": [2.0, 3.3, 3.8],
                "ouo": None,
                "ouc": None,
                "b365": [2.0, 3.2, 3.7],
                "mx": [2.05, 3.3, 3.9],
            })

        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "predictions.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                fdbacktest.report(str(path))

        self.assertIn(
            "Over 2.5 comparison skipped: no holdout matches have both opening and closing totals odds.",
            output.getvalue(),
        )
        self.assertIn("Calibration diagnostics", output.getvalue())


    def test_report_skips_bet365_margin_when_holdout_has_no_bet365_odds(self):
        rows = []
        scores = [(1, 0), (0, 0), (2, 1), (1, 2), (0, 1), (3, 1)]
        for index, (hg, ag) in enumerate(scores):
            rows.append({
                "d": f"2025-02-{index + 1:02d}",
                "lh": 1.35 + index * 0.03,
                "la": 1.05 + index * 0.02,
                "hg": hg,
                "ag": ag,
                "po": [2.1, 3.2, 3.6],
                "pc": [2.0, 3.3, 3.8],
                "ouo": None,
                "ouc": None,
                "b365": None,
                "mx": [2.05, 3.3, 3.9],
            })

        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "predictions.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                fdbacktest.report(str(path))

        self.assertIn(
            "Bet365 margin analysis skipped: no holdout matches have complete Bet365 1X2 odds.",
            output.getvalue(),
        )
        self.assertNotIn("nan%", output.getvalue())
        self.assertIn("Calibration diagnostics", output.getvalue())


    def test_predict_cli_fails_clearly_when_history_folder_is_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            output_path = pathlib.Path(directory) / "predictions.json"
            result = __import__("subprocess").run(
                [sys.executable, str(pathlib.Path(fdbacktest.__file__)), "predict", directory, str(output_path)],
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No usable historical matches found", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(output_path.exists())

    def test_fit_rejects_empty_training_matches(self):
        with self.assertRaisesRegex(ValueError, "without training matches"):
            fdbacktest.fit([], __import__("datetime").date(2025, 1, 1))


    def test_loader_skips_invalid_or_incomplete_full_time_results(self):
        csv_text = (
            "Date,Div,HomeTeam,AwayTeam,FTHG,FTAG\n"
            "01/08/2024,E0,Alpha,Beta,2,1\n"
            "02/08/2024,E0,Gamma,Delta,1.5,0\n"
            "03/08/2024,E0,Epsilon,Zeta,-1,0\n"
            "04/08/2024,E0,Eta,,1,0\n"
            "05/08/2024,E0,Theta,Iota,nan,1\n"
            "06/08/2024,E0,Kappa,Lambda,0,0\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "2425_E0.csv"
            path.write_text(csv_text, encoding="utf-8")
            rows = fdbacktest.load(directory)

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            [(row["h"], row["a"], row["hg"], row["ag"]) for row in rows],
            [("Alpha", "Beta", 2, 1), ("Kappa", "Lambda", 0, 0)],
        )


    def test_loader_sanitizes_optional_stats_and_non_finite_odds(self):
        csv_text = (
            "Date,Div,HomeTeam,AwayTeam,FTHG,FTAG,PSH,PSD,PSA,HTHG,HTAG,HST,AST\\n"
            "01/08/2024,E0,Alpha,Beta,2,1,2.1,inf,3.6,1.5,1,-2,2\\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "2425_E0.csv"
            path.write_text(csv_text, encoding="utf-8")
            rows = fdbacktest.load(directory)

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertIsNone(row["po"])
        self.assertIsNone(row["hh"])
        self.assertEqual(row["ha"], 1)
        self.assertIsNone(row["hst"])
        self.assertEqual(row["ast"], 2)

    def test_fnum_rejects_non_finite_and_invalid_odds_values(self):
        self.assertIsNone(fdbacktest.fnum({"odd": "nan"}, "odd"))
        self.assertIsNone(fdbacktest.fnum({"odd": "inf"}, "odd"))
        self.assertIsNone(fdbacktest.fnum({"odd": None}, "odd"))
        self.assertEqual(fdbacktest.fnum({"odd": "2.25"}, "odd"), 2.25)


if __name__ == "__main__":
    unittest.main()
