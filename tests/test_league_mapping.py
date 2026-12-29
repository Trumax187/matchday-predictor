"""Regression tests for historical league membership boundaries."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("league_mapping_under_test", ROOT / "model/league_mapping.py")
league_mapping = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(league_mapping)


class HistoricalLeagueMappingTests(unittest.TestCase):
    def test_uses_latest_domestic_league_in_supplied_training_rows(self):
        training = [
            ("2024-09-01", "en.1", "Club A", "Club B", 1, 0),
            ("2025-02-01", "en.1", "Club C", "Club A", 0, 1),
        ]
        self.assertEqual(league_mapping.league_map_asof(training),
                         {"Club A": "en.1", "Club B": "en.1", "Club C": "en.1"})

    def test_future_global_assignment_cannot_override_training_assignment(self):
        training = [("2025-05-01", "en.2", "Club A", "Club B", 2, 0)]
        current_global_map = {"Club A": ("2026-27", "en.1"), "Club B": ("2026-27", "en.2")}
        assignments = league_mapping.fit_league_assignments(
            training, ["Club A", "Club C"], current_global_map
        )
        self.assertEqual(assignments["Club A"], "en.2")
        self.assertEqual(assignments["Club B"], "en.2")
        self.assertEqual(assignments["Club C"], "other")

    def test_today_only_team_can_use_current_assignment(self):
        current = {"New Club": ("2026-27", "en.1")}
        assignments = league_mapping.fit_league_assignments([], ["New Club"], current)
        self.assertEqual(assignments["New Club"], "en.1")

    def test_later_promotion_is_not_visible_before_it_occurs(self):
        training_before_promotion = [("2025-05-01", "en.2", "Club A", "Club B", 2, 0)]
        later_history = training_before_promotion + [("2026-08-01", "en.1", "Club A", "Club C", 1, 0)]
        self.assertEqual(league_mapping.league_map_asof(training_before_promotion)["Club A"], "en.2")
        self.assertEqual(league_mapping.league_map_asof(later_history)["Club A"], "en.1")

    def test_uefa_fixture_does_not_overwrite_domestic_league(self):
        rows = [
            ("2025-01-01", "en.1", "Club A", "Club B", 1, 0),
            ("2025-02-01", "uefa.cl", "Club A", "Club C", 2, 1),
        ]
        self.assertEqual(league_mapping.league_map_asof(rows)["Club A"], "en.1")
        self.assertNotIn("Club C", league_mapping.league_map_asof(rows))


if __name__ == "__main__":
    unittest.main()
