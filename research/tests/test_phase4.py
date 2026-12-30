"""Reproduce the Phase 4 comparison from the local Phase 2 feature table."""
import json
import math
import unittest

import numpy as np
import pandas as pd

import phase4 as f


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.val = f.phase3.split_cycles(f.phase3.read_data())
        cls.models = f.fit_models(cls.train)
        cls.metrics, cls.summary, cls.cycles, cls.predictions = f.compare(cls.models, cls.val)
        cls.ex = f.explain(cls.models, cls.val)

    def test_split_boundaries_are_enforced(self):
        with self.assertRaises(ValueError):
            f.fit_models(self.val)
        with self.assertRaises(ValueError):
            f.compare(self.models, self.train)
        with self.assertRaises(ValueError):
            f.compare(self.models, self.val.iloc[:1].assign(Cycle=282))
        self.assertEqual((len(self.train), len(self.predictions)), (12606, 4751))
        self.assertEqual(set(self.predictions.Cycle), set(range(212, 282)))

    def test_only_historical_features_and_training_medians(self):
        self.assertEqual(len(f.FEATURES), 7)
        self.assertFalse(set(f.FEATURES) & {'Cycle', 'Id', 'Name', 'Duration', 'Verdict'})
        for model in self.models.values():
            self.assertEqual(list(model.feature_names_in_), list(f.FEATURES))
            np.testing.assert_allclose(model['impute'].statistics_, self.train[f.FEATURES].median())

    def test_current_outcomes_do_not_affect_scores(self):
        altered = self.val.assign(Verdict=1 - self.val.Verdict, Duration=1)
        for name, model in self.models.items():
            values = f.phase3.predict(model, altered)
            self.assertTrue(values.probability.between(0, 1).all())
            np.testing.assert_allclose(values.probability, self.predictions[name])
            np.testing.assert_allclose(values.per_cost, self.predictions[name + ' / duration'])

    def test_tree_exports_reproduce_all_predictions(self):
        for name in [f.TREE, f.FOREST]:
            params = json.loads(json.dumps(f.tree_parameters(self.models[name]), allow_nan=False))
            np.testing.assert_allclose(f.score_export(params, self.val), self.predictions[name],
                                       rtol=1e-12, atol=1e-12)

    def test_all_nine_orders_preserve_work_and_all_pass_cycles(self):
        self.assertEqual(len(self.cycles), 9 * 70)
        self.assertTrue(self.cycles.groupby('Cycle').policy.nunique().eq(9).all())
        for col in ['total_cost', 'tests', 'failures']:
            self.assertTrue(self.cycles.groupby('Cycle')[col].nunique().eq(1).all())
        self.assertTrue(self.summary.failing_cycles.eq(68).all())
        blank = self.cycles.first_pct.isna()
        self.assertTrue(blank.equals(self.cycles.Cycle.isin([212, 243])))
        np.testing.assert_allclose(self.cycles.first_pct, 100 * self.cycles.first_cost /
                                   self.cycles.total_cost, equal_nan=True)

    def test_phase3_metrics_and_schedules_are_preserved(self):
        scored = f.phase3.predict(self.models[f.LR], self.val)
        _, old = f.phase3.replay(scored)
        expected = old.rename(index={f.phase3.RISK: f.LR, f.phase3.PER_COST: f.LR + ' / duration'})
        pd.testing.assert_frame_equal(self.summary.loc[expected.index], expected)
        for key, value in f.phase3.classification(scored).items():
            self.assertAlmostEqual(self.metrics.loc[f.LR, key], value)

    def test_logistic_example_reconstructs_probability(self):
        z = self.ex['intercept'] + sum(self.ex['terms'].values())
        self.assertAlmostEqual(1 / (1 + math.exp(-z)), self.ex['probabilities'][f.LR])
        self.assertEqual(self.ex['inputs']['consecutive_failures'], 67)
        self.assertEqual(self.ex['actual'], 1)

    def test_tree_example_matches_training_leaf_and_forest_average(self):
        tree = self.models[f.TREE]
        x = tree['impute'].transform(self.train[f.FEATURES]).astype(np.float32)
        names = list(tree['impute'].get_feature_names_out())
        in_leaf = np.ones(len(x), dtype=bool)
        for step in self.ex['tree_path']:
            self.assertEqual(step['left'], step['value'] <= step['threshold'])
            col = names.index(step['feature'])
            in_leaf &= ((x[:, col] <= step['threshold']) == step['left'])
        self.assertEqual(in_leaf.sum(), self.ex['leaf_size'])
        actual = self.train.loc[in_leaf, 'Verdict'].mean()
        self.assertAlmostEqual(actual, self.ex['probabilities'][f.TREE])
        self.assertEqual(len(self.ex['forest_estimates']), 160)
        self.assertAlmostEqual(np.mean(self.ex['forest_estimates']), self.ex['probabilities'][f.FOREST])

    def test_exclusions_equal_direct_recalculation(self):
        changes = f.sensitivity(self.cycles)
        shares = self.cycles.pivot(index='Cycle', columns='policy', values='first_pct').dropna()
        self.assertEqual(len(changes), 68)
        for number, row in changes.iterrows():
            expected = shares.drop(index=number).mean()
            self.assertAlmostEqual(row.rule_mean_without, expected[f.HISTORY])
            self.assertAlmostEqual(row.forest_mean_without, expected[f.FOREST_TIME])
            self.assertAlmostEqual(row.gain_without_points, expected[f.HISTORY] - expected[f.FOREST_TIME])

    def test_omission_changes_only_the_summary(self):
        before = self.cycles.copy(deep=True)
        changes = f.sensitivity(self.cycles)
        pd.testing.assert_frame_equal(self.cycles, before)
        self.assertAlmostEqual(changes.loc[227, 'rule_pct'], 30.08, delta=0.01)
        with self.assertRaises(ValueError):
            f.sensitivity(self.cycles[self.cycles.Cycle == 227])


if __name__ == '__main__':
    unittest.main()
