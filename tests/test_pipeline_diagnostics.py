"""Regression tests for production history and club-resolution diagnostics."""
import datetime as dt
import json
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
