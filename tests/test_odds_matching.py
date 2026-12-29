"""Regression tests for odds-to-fixture matching."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("odds_under_test", ROOT / "odds" / "odds.py")
odds = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(odds)


def event(home, away, kickoff):
    return {"home_team": home, "away_team": away, "commence_time": kickoff}


class FixtureMatchingTests(unittest.TestCase):
    def test_exact_unambiguous_fixture_matches(self):
        wanted = event("Arsenal", "Chelsea", "2026-12-30T18:00:00Z")
        result = odds.match([wanted], "2026-12-30", "20:00", "Arsenal FC", "Chelsea FC")
        self.assertIs(result, wanted)

    def test_near_tied_candidates_are_rejected(self):
        first = event("Arsenal", "Chelsea", "2026-12-30T18:00:00Z")
        second = event("Arsenal FC", "Chelsea FC", "2026-12-30T18:00:00Z")
        self.assertIsNone(odds.match([first, second], "2026-12-30", "20:00", "Arsenal", "Chelsea"))

    def test_clear_kickoff_time_match_wins(self):
        wrong_time = event("Arsenal", "Chelsea", "2026-12-30T16:00:00Z")
        right_time = event("Arsenal FC", "Chelsea FC", "2026-12-30T18:00:00Z")
        result = odds.match([wrong_time, right_time], "2026-12-30", "20:00", "Arsenal", "Chelsea")
        self.assertIs(result, right_time)

    def test_one_weak_team_match_is_not_enough(self):
        candidate = event("Arsenal", "A completely different club", "2026-12-30T18:00:00Z")
        self.assertIsNone(odds.match([candidate], "2026-12-30", "20:00", "Arsenal", "Chelsea"))

    def test_reversed_home_and_away_are_not_matched(self):
        candidate = event("Chelsea", "Arsenal", "2026-12-30T18:00:00Z")
        self.assertIsNone(odds.match([candidate], "2026-12-30", "20:00", "Arsenal", "Chelsea"))

    def test_different_date_is_not_matched(self):
        candidate = event("Arsenal", "Chelsea", "2026-12-31T18:00:00Z")
        self.assertIsNone(odds.match([candidate], "2026-12-30", "20:00", "Arsenal", "Chelsea"))


if __name__ == "__main__":
    unittest.main()
