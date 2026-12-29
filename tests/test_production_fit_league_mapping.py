"""Exercise the production fit() function without importing its CLI/data loader.

This test compiles the actual function definition to avoid CLI side effects.
"""
import ast
import datetime as dt
import math
import pathlib
import sys
import unittest
from unittest.mock import patch

import numpy as np
from scipy.optimize import minimize

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "model"
sys.path.insert(0, str(MODEL_DIR))
import league_mapping


def load_production_fit():
    """Compile the real fit() definition from model/model.py in isolation."""
    source = (MODEL_DIR / "model.py").read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(MODEL_DIR / "model.py"))
    fit_node = next(
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "fit"
    )
    module = ast.Module(body=[fit_node], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = {
        "np": np,
        "math": math,
        "dt": dt,
        "minimize": minimize,
        "today": [],
        "team_lg": {},
    }
    exec(compile(module, str(MODEL_DIR / "model.py"), "exec"), namespace)
    return namespace["fit"]


class ProductionFitLeagueMappingTests(unittest.TestCase):
    def test_fit_uses_training_leagues_not_conflicting_future_global_map(self):
        # Club A played in the second tier, then moved to the top tier before
        # the cutoff. The global map deliberately contains later assignments
        # that conflict with the training window for every historical club.
        training = [
            ("2025-05-01", "en.2", "Club A", "Club B", 1, 0),
            ("2025-08-10", "en.1", "Club A", "Club C", 2, 0),
            ("2025-08-11", "en.2", "Club D", "Club E", 1, 1),
            ("2025-09-01", "en.1", "Club C", "Club A", 0, 1),
            ("2025-09-02", "en.2", "Club E", "Club D", 0, 1),
            ("2025-10-01", "en.1", "Club A", "Club C", 1, 1),
            ("2025-10-02", "en.2", "Club D", "Club E", 2, 0),
            ("2025-11-01", "en.1", "Club C", "Club A", 1, 2),
        ]
        future_global_map = {
            team: ("2026-27", "en.2")
            for team in ("Club A", "Club B", "Club C", "Club D", "Club E")
        }
        fit = load_production_fit()
        fit.__globals__["team_lg"] = future_global_map

        observed = {}
        original_assignments = league_mapping.fit_league_assignments

        def capture_assignments(matches, today_teams, current_team_lg):
            assignments = original_assignments(matches, today_teams, current_team_lg)
            observed.update(assignments)
            return assignments

        with patch.object(
            league_mapping, "fit_league_assignments", side_effect=capture_assignments
        ):
            lam, info = fit(training, dt.date(2025, 12, 1))

        self.assertEqual(
            observed,
            {
                "Club A": "en.1",
                "Club B": "en.2",
                "Club C": "en.1",
                "Club D": "en.2",
                "Club E": "en.2",
            },
        )
        self.assertEqual(set(info["leagues"]), {"en.1", "en.2"})
        home_xg, away_xg = lam("Club A", "Club C")
        self.assertTrue(math.isfinite(home_xg))
        self.assertTrue(math.isfinite(away_xg))
        self.assertGreater(home_xg, 0)
        self.assertGreater(away_xg, 0)


    def test_walk_forward_fit_changes_league_only_after_promotion_enters_training_window(self):
        # Two genuine chronological training windows: before promotion Club A
        # belongs to en.2; after promotion, its latest observed domestic league
        # is en.1. The global map always contains a conflicting future en.2 value.
        before_promotion = [
            ("2025-01-10", "en.1", "Club C", "Club D", 1, 0),
            ("2025-02-10", "en.2", "Club A", "Club B", 1, 1),
            ("2025-03-10", "en.1", "Club D", "Club C", 0, 0),
            ("2025-04-10", "en.2", "Club B", "Club A", 0, 1),
            ("2025-05-10", "en.1", "Club C", "Club D", 2, 1),
            ("2025-06-10", "en.2", "Club A", "Club B", 2, 0),
            ("2025-07-10", "en.1", "Club D", "Club C", 1, 1),
            ("2025-08-10", "en.2", "Club B", "Club A", 1, 0),
        ]
        after_promotion = before_promotion + [
            ("2025-09-10", "en.1", "Club A", "Club C", 1, 0),
            ("2025-10-10", "en.1", "Club D", "Club A", 0, 1),
            ("2025-11-10", "en.1", "Club A", "Club C", 2, 1),
            ("2025-12-10", "en.1", "Club C", "Club A", 0, 0),
        ]
        future_global_map = {
            team: ("2026-27", "en.2")
            for team in ("Club A", "Club B", "Club C", "Club D")
        }
        observed_by_cutoff = {}
        original_assignments = league_mapping.fit_league_assignments

        def capture_assignments(matches, today_teams, current_team_lg):
            assignments = original_assignments(matches, today_teams, current_team_lg)
            observed_by_cutoff[len(matches)] = dict(assignments)
            return assignments

        with patch.object(
            league_mapping, "fit_league_assignments", side_effect=capture_assignments
        ):
            for training, cutoff in (
                (before_promotion, dt.date(2025, 9, 1)),
                (after_promotion, dt.date(2026, 1, 1)),
            ):
                fit = load_production_fit()
                fit.__globals__["team_lg"] = future_global_map
                lam, info = fit(training, cutoff)
                self.assertEqual(set(info["leagues"]), {"en.1", "en.2"})
                self.assertTrue(all(math.isfinite(value) and value > 0
                                    for value in lam("Club A", "Club C")))

        self.assertEqual(observed_by_cutoff[len(before_promotion)]["Club A"], "en.2")
        self.assertEqual(observed_by_cutoff[len(after_promotion)]["Club A"], "en.1")
        self.assertEqual(observed_by_cutoff[len(before_promotion)]["Club B"], "en.2")
        self.assertEqual(observed_by_cutoff[len(after_promotion)]["Club B"], "en.2")


if __name__ == "__main__":
    unittest.main()
