
import unittest
import model
import backtest

SAMPLE = {
    "match": "Home vs Away",
    "home_avg_scored_home": 1.2,
    "away_avg_scored_away": 0.9,
    "home_last5": ["H 2:1", "A 0:0", "H 1:2", "A 3:1", "H 1:0"],
    "away_last5": ["A 0:1", "H 2:2", "A 1:0", "H 0:0", "A 2:1"],
    "home_season_ppg": 1.4,
    "away_season_ppg": 1.2,
}

class ModelTests(unittest.TestCase):

    def test_xg_is_finite_and_capped(self):
        home, away = model.xg(SAMPLE)
        self.assertGreaterEqual(home, 0)
        self.assertGreaterEqual(away, 0)
        self.assertLessEqual(home, model.XG_CAP)
        self.assertLessEqual(away, model.XG_CAP)

    def test_score_grid_sums_to_one(self):
        self.assertAlmostEqual(
            sum(model.score_grid(1.2, 0.9).values()), 1.0, places=10
        )

    def test_market_probabilities_are_bounded(self):
        result = model.predict(SAMPLE)
        self.assertTrue(result["markets"])
        for row in result["markets"]:
            self.assertGreaterEqual(row["prob"], 0)
            self.assertLessEqual(row["prob"], 1)

    def test_rejects_wrong_last5_length(self):
        bad = dict(SAMPLE, home_last5=["H 1:0"])
        with self.assertRaisesRegex(ValueError, "exactly five"):
            model.predict(bad)

    def test_rejects_missing_required_field(self):
        bad = dict(SAMPLE)
        del bad["home_season_ppg"]
        with self.assertRaisesRegex(ValueError, "Missing required field"):
            model.predict(bad)

    def test_fold_league_average_excludes_held_out_match(self):
        training = [dict(SAMPLE), dict(SAMPLE)]
        held_out = dict(SAMPLE)
        held_out["home_last5"] = ["H 9:0"] * 5
        held_out["away_last5"] = ["A 9:0"] * 5
        baseline = backtest.league_avg_from_matches(training)
        self.assertNotEqual(
            baseline,
            backtest.league_avg_from_matches(training + [held_out])
        )

    def test_league_average_uses_training_fold(self):
        training = [dict(SAMPLE)]
        baseline = backtest.league_avg_from_matches(training)
        self.assertAlmostEqual(
            baseline, model.league_avg_from("matches.json"), places=1
        )

if __name__ == "__main__":
    unittest.main()
