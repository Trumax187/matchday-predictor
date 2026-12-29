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


if __name__ == "__main__":
    unittest.main()
