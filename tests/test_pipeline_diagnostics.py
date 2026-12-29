"""Regression tests for production history and club-resolution diagnostics."""
import datetime as dt
import json
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODEL = ROOT / "model" / "model.py"


class PipelineDiagnosticsTests(unittest.TestCase):
    def run_model(self, data_dir, *args):
        return subprocess.run(
            [sys.executable, str(MODEL), "--data", str(data_dir), *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def season_filename(self, league):
        year = dt.date.today().year - (1 if dt.date.today().month < 7 else 0)
        return f"{year}-{str(year + 1)[2:]}-{league}.json"

    def test_missing_history_files_are_allowed_without_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_model(tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("WARNING:", result.stderr)

    def test_invalid_json_history_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / self.season_filename("en.1")
            path.write_text("{not valid json", encoding="utf-8")
            result = self.run_model(tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("WARNING: cannot read history file", result.stderr)

    def test_malformed_match_record_is_reported_and_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / self.season_filename("en.1")
            path.write_text(json.dumps({"matches": [
                {"date": "2026-08-01", "score": {"ft": [1, 0]}}
            ]}), encoding="utf-8")
            result = self.run_model(tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("WARNING: skipping malformed match 0", result.stderr)

    def test_predict_fails_clearly_when_no_usable_history_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            today = pathlib.Path(tmp) / "today.json"
            today.write_text(json.dumps([
                [1, "12:00", "Mystery FC", "Unknown FC", [30, 30]]
            ]), encoding="utf-8")
            result = self.run_model(tmp, "--today", str(today), "--predict")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no usable historical matches were loaded", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_full_prediction_pipeline_writes_valid_matchday_output(self):
        # Six clubs and a varied round-robin history exercise loading, league
        # assignment, production fitting, fixture resolution and JSON output.
        teams = ["Alpha FC", "Bravo FC", "Charlie FC", "Delta FC", "Echo FC", "Foxtrot FC"]
        scores = [(2, 0), (1, 1), (0, 1), (3, 1), (0, 0), (2, 2),
                  (1, 0), (0, 2), (2, 1), (1, 3), (3, 0), (1, 2),
                  (0, 0), (2, 0), (1, 1)]
        matches = []
        index = 0
        for i in range(len(teams)):
            for j in range(i + 1, len(teams)):
                hg, ag = scores[index % len(scores)]
                day = dt.date(2026, 8, 1) + dt.timedelta(days=index * 5)
                matches.append({
                    "date": day.isoformat(),
                    "team1": teams[i],
                    "team2": teams[j],
                    "score": {"ft": [hg, ag]},
                })
                index += 1

        with tempfile.TemporaryDirectory() as tmp:
            history = pathlib.Path(tmp) / self.season_filename("en.1")
            history.write_text(json.dumps({"matches": matches}), encoding="utf-8")
            today = pathlib.Path(tmp) / "today.json"
            today.write_text(json.dumps([
                [101, "15:00", "Alpha FC", "Bravo FC", [2.10, 3.20, 3.40]],
                [102, "17:30", "Charlie FC", "Delta FC", [2.50, 3.10, 2.80]],
            ]), encoding="utf-8")
            output = pathlib.Path(tmp) / "predictions.json"
            result = self.run_model(
                tmp, "--today", str(today), "--out", str(output), "--predict"
            )

            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertTrue(output.exists(), "prediction output file was not created")
            predictions = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual([p["id"] for p in predictions], [101, 102])
        self.assertEqual(len(predictions), 2)
        for prediction in predictions:
            self.assertGreater(prediction["lh"], 0)
            self.assertGreater(prediction["la"], 0)
            self.assertTrue(math.isfinite(prediction["lh"]))
            self.assertTrue(math.isfinite(prediction["la"]))
            self.assertGreater(prediction["nh"], 0)
            self.assertGreater(prediction["na"], 0)
        self.assertNotIn("UNMATCHED CLUB NAMES:", result.stderr)

    def test_unmatched_today_clubs_are_reported_without_map_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            today = pathlib.Path(tmp) / "today.json"
            today.write_text(json.dumps([
                [1, "12:00", "Mystery FC", "Unknown FC", [30, 30]]
            ]), encoding="utf-8")
            result = self.run_model(tmp, "--today", str(today))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("UNMATCHED CLUB NAMES:", result.stderr)
        self.assertIn("Mystery FC", result.stderr)
        self.assertIn("Unknown FC", result.stderr)


if __name__ == "__main__":
    unittest.main()
