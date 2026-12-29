"""Phase 6 checks. Reproduction uses the unchanged, documented evaluation plan."""
from pathlib import Path
import tempfile
import unittest

import pandas as pd

import phase6_replay as r


class ChronologyTests(unittest.TestCase):
    def setUp(self):
        self.raw = pd.DataFrame([
            [280, 1, 10, 1, 4], [281, 2, 10, 0, 5], [281, 3, 10, 1, 50],
            [281, 4, 20, 1, 2], [282, 5, 20, 1, 12], [282, 6, 10, 1, 11],
            [282, 7, 30, 1, 8], [284, 8, 10, 0, 21]],
            columns=['Cycle', 'Id', 'Name', 'Verdict', 'Duration'])

    def test_windows_cross_the_boundary_and_ignore_retries(self):
        x = r.features(self.raw, 352).set_index(r.KEY)
        a = x.loc[(282, 10)]
        self.assertEqual((a.last_verdict, a.estimated_duration, a.execution_count), (0, 5, 2))
        self.assertAlmostEqual(a.failure_rate_5, .5)
        self.assertEqual(a.cycles_since_failure, 2)
        self.assertEqual(x.loc[(284, 10), 'estimated_duration'], 11)
        self.assertEqual(x.loc[(284, 10), 'cycles_since_failure'], 2)
        self.assertTrue(pd.isna(x.loc[(282, 30), 'last_verdict']))

    def test_current_and_future_changes_leave_first_queue_unchanged(self):
        changed = self.raw.copy()
        changed.loc[changed.Cycle >= 282, ['Verdict', 'Duration']] = [0, 999]
        a, b = [r.features(rows, 352).query('Cycle==282')[r.KEY + ['Id'] + r.phase2.FEATURES]
                for rows in (self.raw, changed)]
        pd.testing.assert_frame_equal(a, b)
        left, right = r.schedules(a, {})[0], r.schedules(b, {})[0]
        for policy in left:
            pd.testing.assert_frame_equal(left[policy], right[policy])

    def test_future_labels_are_rejected_at_ranking_boundary(self):
        frame = r.features(self.raw, 352)
        with self.assertRaises(ValueError):
            r.schedules(frame, {})
        with self.assertRaises(ValueError):
            r.schedules(frame.drop(columns='Verdict'), {})

    def test_period_must_be_complete(self):
        frame = r.features(self.raw, 352)
        for part in ['validation', 'final']:
            with self.assertRaises(ValueError):
                r.assess(frame, {}, part)
        with self.assertRaises(ValueError):
            r.features(self.raw, 353)

    def test_normalized_fingerprints_allow_windows_line_endings(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'test.txt'
            p.write_bytes(b'a\nb\n')
            expected = r.fingerprint(p)
            p.write_bytes(b'a\r\nb\r\n')
            self.assertEqual(r.fingerprint(p), expected)
            p.write_bytes(b'b\r\na\r\n')
            self.assertNotEqual(r.fingerprint(p), expected)


class FinalReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = r.run()
        cls.stats = cls.tables['comparison'].set_index(['period', 'target', 'policy'])

    def test_two_periods_are_disjoint(self):
        counts = self.tables['counts'].set_index('period')
        self.assertEqual(counts.at['validation', 'end'], 281)
        self.assertEqual(counts.at['final', 'start'], 282)
        self.assertEqual(counts.at['final', 'end'], 352)
        self.assertEqual(counts.at['final', 'cycles'], 71)
        self.assertEqual(counts.at['final', 'rows'], 4903)
        self.assertEqual(counts.at['final', 'failures'], 266)
        for row in counts.itertuples():
            self.assertEqual(row.failures, row.repeat_failures+row.changes+row.first_seen_failures)

    def test_every_test_stays_in_all_nine_orders(self):
        cycles = self.tables['cycles']
        self.assertEqual(len(cycles), (70+71)*9*2)
        self.assertTrue(cycles.groupby('Cycle').tests.nunique().eq(1).all())
        self.assertTrue(cycles.groupby('Cycle').total_cost.nunique().eq(1).all())
        self.assertTrue(cycles.groupby(['Cycle', 'target']).policy.nunique().eq(9).all())
        self.assertTrue(cycles.first_pct.isna().equals(cycles.qualifying_failures.eq(0)))

    def test_primary_and_secondary_reference_results(self):
        for goal, n, base, plan, record in [('any', 54, 11.963, 11.244, (7, 44, 3)),
                                           ('change', 22, 25.528, 16.957, (7, 11, 4))]:
            row = self.stats.loc[('final', goal, r.PICK[goal])]
            self.assertEqual(row.eligible, n)
            self.assertEqual(row.excluded, 71-n)
            self.assertEqual((row.earlier, row.tied, row.later), record)
            self.assertAlmostEqual(row.mean_pct, plan, places=3)
            self.assertAlmostEqual(self.stats.loc[('final', goal, r.BASE[goal]), 'mean_pct'],
                                   base, places=3)

    def test_exclusions_only_affect_the_summary(self):
        for (_, _), group in self.tables['paired'].groupby(['target', 'period']):
            for i, row in group.iterrows():
                if pd.isna(row.gain_points):
                    self.assertTrue(pd.isna(row.gain_without_points))
                else:
                    self.assertAlmostEqual(group.drop(i).gain_points.mean(), row.gain_without_points)

    def test_classification_keeps_all_rows(self):
        counts = self.tables['counts'].set_index('period')
        scores = self.tables['classification']
        self.assertEqual(len(scores), 6)
        for row in scores.itertuples():
            self.assertEqual(row.threshold, .5)
            self.assertEqual(row.true_positives+row.false_negatives, counts.at[row.period, 'failures'])
            self.assertEqual(row.true_positives+row.false_negatives+row.true_negatives+row.false_positives,
                             counts.at[row.period, 'rows'])


if __name__ == '__main__':
    unittest.main()
