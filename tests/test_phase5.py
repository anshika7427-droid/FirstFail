"""Queue logic, time boundaries and paired comparisons for Phase 5."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

import phase5 as f
import prioritize as p


class PlannerTests(unittest.TestCase):
    def setUp(self):
        demo = p.ROOT / 'phase5_example'
        self.history = pd.read_csv(demo / 'history.csv')
        self.tests = pd.read_csv(demo / 'tests.csv')
        self.x = p.make_inputs(self.history, self.tests, 6)

    def test_goals_change_the_queue_but_preserve_the_suite(self):
        a, b = p.rank(self.x, 'any'), p.rank(self.x, 'change')
        self.assertEqual(a.Name.tolist(), ['checkout', 'login', 'search', 'profile', 'new_feature'])
        self.assertEqual(b.Name.tolist(), ['search', 'profile', 'checkout', 'login', 'new_feature'])
        self.assertAlmostEqual(a.priority.iloc[0], (5+1) / (5+2) / 4)
        self.assertAlmostEqual(a.priority.iloc[1], (1+1) / (5+2) / 2)
        self.assertTrue(pd.isna(a.priority.iloc[-1]))

    def test_rank_ignores_label_and_duration_columns(self):
        y = self.x.assign(Verdict=1, Duration=99999, Id=4)
        for mode in p.MODES:
            pd.testing.assert_frame_equal(p.rank(self.x, mode), p.rank(y, mode))

    def test_unknown_history_and_ties(self):
        x = p.make_inputs(self.history.iloc[:0], self.tests, 1)
        q = p.rank(x)
        self.assertTrue(q.previous.eq('unknown').all())
        self.assertTrue(q.priority.isna().all())
        self.assertEqual(q.Name.tolist(), sorted(self.tests.Name))
        x = p.make_inputs(self.history.assign(Duration=1, Verdict=0), self.tests, 6)
        self.assertEqual(p.rank(x).Name.tolist()[:-1], sorted(set(self.history.Name)))

    def test_manifest_and_cutoff_checks(self):
        for bad in [self.tests.assign(Verdict=1), self.tests.assign(Name='duplicate'),
                    self.tests.iloc[:0], self.tests.assign(Name=' ')]:
            with self.assertRaises(ValueError):
                p.make_inputs(self.history, bad, 6)
        for bad in [self.history.assign(Cycle=6), self.history.assign(Cycle=7),
                    self.history.assign(Duration=0), self.history.assign(Verdict=2)]:
            with self.assertRaises(ValueError):
                p.make_inputs(bad, self.tests, 6)

    def test_only_the_first_attempt_and_last_five_appearances(self):
        h = pd.DataFrame(dict(Name=['A']*8, Verdict=[0, 1, 0, 1, 0, 0, 1, 1],
                              Cycle=[1, 1, 3, 4, 5, 6, 7, 9], Duration=[1, 7, 3, 4, 5, 6, 7, 9]))
        x = p.make_inputs(h, pd.DataFrame({'Name': ['A']}), 10)
        self.assertEqual(x.execution_count.iloc[0], 7)
        self.assertEqual(p.rank(x).failures.iloc[0], 3)
        self.assertEqual(p.rank(x, method='recent10').failures.iloc[0], 3)
        self.assertEqual(p.rank(x).estimated_duration.iloc[0], 9)

    def test_cli_json_is_a_plan_without_labels(self):
        with TemporaryDirectory() as directory:
            out = Path(directory) / 'queue.json'
            command = [sys.executable, str(p.ROOT / 'prioritize.py'), '--mode', 'change', '--out', str(out)]
            subprocess.run(command, check=True, capture_output=True)
            rows = json.loads(out.read_text(encoding='utf-8'))
            self.assertEqual(rows[0]['Name'], 'search')
            self.assertIsNone(rows[-1]['priority'])
            self.assertTrue(all('Verdict' not in row and 'Duration' not in row for row in rows))
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.val = f.phase3.split_cycles(f.phase3.read_data())
        cls.orders, cls.plans = f.queues(cls.train, cls.val)
        cls.actual = f.outcomes(cls.val)
        cls.cycles = f.evaluate(cls.orders, cls.actual)
        cls.stats, cls.checks = f.summarize(cls.cycles)

    def test_split_guard_blocks_holdout(self):
        with self.assertRaises(ValueError):
            f.queues(self.train, self.val.iloc[:1].assign(Cycle=282))
        self.assertEqual(set(self.cycles.Cycle), set(range(212, 282)))

    def test_pass_to_fail_excludes_unknown_and_repeat(self):
        self.assertEqual(self.actual['any'].sum(), 1244)
        self.assertEqual(self.actual.change.sum(), 438)
        self.assertTrue(self.actual.loc[self.actual.change.eq(1), 'last_verdict'].eq(0).all())
        self.assertEqual(self.actual.loc[self.actual.last_verdict.isna(), 'any'].sum(), 3)
        self.assertEqual(self.actual.loc[self.actual.last_verdict.eq(1), 'any'].sum(), 803)

    def test_delayed_change_includes_prior_failures_and_all_other_costs(self):
        a = pd.DataFrame({'Cycle': [1]*4, 'Name': [1, 2, 3, 4], 'Duration': [1, 2, 3, 4],
                          'Verdict': [1, 1, 1, 0], 'last_verdict': [None, 1, 0, 1]})
        c = f.evaluate({'demo': a[f.KEY]}, f.outcomes(a)).set_index('target')
        self.assertEqual(c.at['any', 'first_pct'], 10)
        self.assertEqual(c.at['change', 'first_pct'], 60)
        with self.assertRaises(ValueError):
            f.evaluate({'bad': a[f.KEY].iloc[:-1]}, f.outcomes(a))

    def test_all_eleven_schedules_preserve_work(self):
        self.assertEqual(len(self.cycles), 11 * 70 * 2)
        self.assertTrue(self.cycles.groupby('Cycle').total_cost.nunique().eq(1).all())
        self.assertTrue(self.cycles.groupby('policy').tests.sum().eq(len(self.val)*2).all())
        self.assertTrue(self.cycles.first_pct.isna().equals(self.cycles.qualifying_failures.eq(0)))
        self.assertEqual(set(self.stats.cycles), {68, 36})

    def test_original_baseline_and_reference_means(self):
        s = self.stats.set_index(['target', 'policy'])
        for mode, base, plan in [('any', 3.603, 3.192), ('change', 8.925, 7.207)]:
            self.assertAlmostEqual(s.loc[(mode, f.BASE[mode]), 'mean_pct'], base, places=3)
            self.assertAlmostEqual(s.loc[(mode, f.PICK[mode]), 'mean_pct'], plan, places=3)
        baseline = self.val.assign(previous=self.val.last_verdict, estimate=self.val.estimated_duration)
        expected = f.phase1.choose_order(baseline, f.BASE['any'])
        self.assertEqual(self.orders[f.BASE['any']].Name.tolist(), expected.Name.tolist())

    def test_each_exclusion_matches_direct_calculation(self):
        for mode in p.MODES:
            d = self.checks[self.checks.target.eq(mode)].set_index('Cycle')
            for number, row in d.iterrows():
                self.assertAlmostEqual(row.gain_without_points, d.drop(number).gain_points.mean())
            self.assertGreater(d.gain_without_points.min(), 0)

    def test_second_half_tradeoff_is_visible(self):
        for mode in p.MODES:
            s = self.stats[self.stats.target.eq(mode)].set_index('policy')
            faster = s.at[f.PICK[mode], 'second_half_pct'] < s.at[f.BASE[mode], 'second_half_pct']
            self.assertEqual(bool(faster), mode == 'any')

    def test_custom_history_matches_the_replay_for_cycle_252(self):
        before = pd.concat([self.train, self.val[self.val.Cycle < 252]])
        inputs = p.make_inputs(before, self.val.loc[self.val.Cycle.eq(252), ['Name']], 252)
        for mode in p.MODES:
            expected = self.plans[mode].query('Cycle == 252')
            self.assertEqual(p.rank(inputs, mode).Name.tolist(), expected.Name.astype(str).tolist())


if __name__ == '__main__':
    unittest.main()
