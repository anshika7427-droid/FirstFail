"""Phase 3 checks, including replay invariants and leakage prevention."""
import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import phase3 as ff


class Phase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.val = ff.split_cycles(ff.read_data())
        cls.model = ff.fit_model(cls.train)
        cls.scores = ff.predict(cls.model, cls.val)
        cls.cycles, cls.summary = ff.replay(cls.scores)

    def test_chronological_split(self):
        self.assertEqual(len(self.train), 12606)
        self.assertEqual(len(self.val), 4751)
        self.assertEqual(set(self.train.Cycle), set(range(1, 212)))
        self.assertEqual(set(self.val.Cycle), set(range(212, 282)))
        with self.assertRaises(ValueError):
            ff.split_cycles(pd.concat([self.train, self.val, self.val.iloc[:1].assign(Cycle=282)]))
        with self.assertRaises(ValueError):
            ff.fit_model(self.val)

    def test_preprocessing_learns_from_training_only(self):
        imputer = self.model["impute"]
        self.assertEqual(list(imputer.feature_names_in_), ff.FEATURES)
        self.assertEqual(len(ff.FEATURES), 7)
        self.assertTrue(set(ff.FEATURES).isdisjoint({"Name", "Cycle", "Duration", "Verdict", "Id", "split"}))
        np.testing.assert_allclose(imputer.statistics_, self.train[ff.FEATURES].median().to_numpy())
        self.assertEqual(self.model["scale"].n_samples_seen_, len(self.train))

    def test_future_data_cannot_change_development_features(self):
        raw = ff.phase1.load_runs()
        raw.loc[raw.Cycle >= 282, "Verdict"] = 1 - raw.loc[raw.Cycle >= 282, "Verdict"]
        with patch.object(ff.phase1, "load_runs", return_value=raw):
            train, val = ff.split_cycles(ff.read_data())
        pd.testing.assert_frame_equal(train, self.train)
        pd.testing.assert_frame_equal(val, self.val)

    def test_current_outcome_cannot_determine_order(self):
        # Alter all outcomes in one cycle, then rebuild the features.
        raw = ff.phase1.load_runs()
        raw.loc[raw.Cycle == 220, "Verdict"] = 1 - raw.loc[raw.Cycle == 220, "Verdict"]
        raw.loc[raw.Cycle == 220, "Duration"] = 999
        features = ff.phase2.make_features(raw)
        changed = ff.predict(self.model, features[features.Cycle == 220].astype(
            {"last_verdict": "float64", "cycles_since_failure": "float64"}))
        before = self.scores[self.scores.Cycle == 220]
        for policy in [ff.RISK, ff.PER_COST]:
            self.assertEqual(ff.order(before, policy).Name.tolist(), ff.order(changed, policy).Name.tolist())

    def test_unknown_test_uses_training_median_duration(self):
        new = self.scores[self.scores.estimated_duration.isna()]
        self.assertGreater(len(new), 0)
        np.testing.assert_allclose(new.per_cost, new.probability / self.train.estimated_duration.median())
        self.assertTrue(self.scores.probability.between(0, 1).all())

    def test_portable_json_reproduces_model(self):
        params = json.loads(json.dumps(ff.export_model(self.model), allow_nan=False))
        other = ff.predict_from_export(params, self.val)
        np.testing.assert_allclose(other, self.scores.probability, rtol=1e-10, atol=1e-12)

    def test_schedules_preserve_every_test(self):
        for policy in ff.NAMES:
            scheduled = ff.order(self.scores, policy)
            self.assertEqual(sorted(scheduled.Id), sorted(self.scores.Id))
        self.assertEqual(len(self.cycles), 350)
        self.assertTrue((self.cycles.groupby("Cycle").total_cost.nunique() == 1).all())

    def test_all_pass_cycles_have_no_first_failure(self):
        passing = self.cycles[self.cycles.failures == 0]
        self.assertEqual(set(passing.Cycle), {212, 243})
        self.assertTrue(passing.first_pct.isna().all())
        self.assertTrue((self.summary.failing_cycles == 68).all())
        self.assertTrue((self.summary[["earlier", "tied", "later"]].sum(axis=1) == 68).all())

    def test_model_comparison_on_fixed_data(self):
        self.assertEqual(self.summary.loc[ff.RISK, "first_test_failed"], 62)
        self.assertEqual(self.summary.loc[ff.BASELINE, "first_test_failed"], 42)
        self.assertAlmostEqual(self.summary.loc[ff.BASELINE, "mean_pct"], 3.60326504, places=5)
        self.assertAlmostEqual(self.summary.loc[ff.PER_COST, "mean_pct"], 4.23492661, places=5)
        self.assertAlmostEqual(self.summary.loc[ff.RISK, "mean_pct"], 6.77984241, places=5)

    def test_failure_is_the_positive_class(self):
        metrics = ff.classification(self.scores)
        self.assertEqual(metrics["true_positives"] + metrics["false_negatives"], 1244)
        self.assertEqual(metrics["true_negatives"] + metrics["false_positives"], 3507)
        self.assertAlmostEqual(metrics["precision"], 573/796)
        self.assertAlmostEqual(metrics["recall"], 573/1244)


if __name__ == "__main__":
    unittest.main()
