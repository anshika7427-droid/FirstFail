"""Run from FirstFail with python -m unittest discover -s tests -v."""
import unittest
import pandas as pd
from phase1 import POLICIES, choose_order, compare, load_runs, prepare, score


def example():
    # Test 10 passes, test 20 fails, then test 20 passes on a repeat.
    return pd.DataFrame([
        (1, 10, 4, 0, 1), (2, 20, 7, 1, 1), (3, 20, 5, 0, 1),
        (4, 10, 3, 0, 2), (5, 20, 9, 1, 2), (6, 30, 1, 0, 2),
        (7, 20, 8, 0, 3), (8, 10, 2, 0, 3),
    ], columns=['Id', 'Name', 'Duration', 'Verdict', 'Cycle'])


class ReplayTests(unittest.TestCase):
    def test_first_record_per_test_per_cycle(self):
        filtered = prepare(example().iloc[::-1])
        self.assertEqual(filtered.Id.tolist(), [1, 2, 4, 5, 6, 7, 8])
        self.assertEqual(filtered.loc[filtered.Id == 5, 'previous'].item(), 1)

    def test_unknown_history(self):
        prepared = prepare(example())
        new = prepared[prepared.Id == 6]
        self.assertTrue(new.estimate.isna().all())
        self.assertTrue(new.previous.isna().all())

    def test_order_is_independent_of_current_verdict_and_duration(self):
        original = example()
        altered = original.copy()
        altered.loc[altered.Cycle == 2, 'Verdict'] = [1, 0, 1]
        altered.loc[altered.Cycle == 2, 'Duration'] = [1000, 1, 2]
        for policy in POLICIES:
            before = choose_order(prepare(original), policy)
            after = choose_order(prepare(altered), policy)
            self.assertEqual(before[before.Cycle == 2].Id.tolist(),
                             after[after.Cycle == 2].Id.tolist())

    def test_shortest_and_previous_failure_disagree(self):
        cycle = prepare(example()).query('Cycle == 2')
        self.assertEqual(choose_order(cycle, POLICIES[1]).Name.tolist(), [10, 20, 30])
        self.assertEqual(choose_order(cycle, POLICIES[2]).Name.tolist(), [20, 10, 30])

    def test_includes_time_of_failing_test(self):
        t = prepare(example())
        r = score(choose_order(t, POLICIES[2])).set_index('Cycle')
        self.assertEqual(r.at[2,'first_position'], 1)
        self.assertEqual(r.at[2,'first_cost'], 9)
        self.assertAlmostEqual(r.at[2,'first_pct'], 100*9/13)
        self.assertEqual(r.at[1,'first_pct'], 100)

    def test_all_pass_is_not_zero(self):
        r, summary = compare(prepare(example()))
        self.assertTrue(r[r.Cycle == 3].first_pct.isna().all())
        self.assertTrue((summary.failing_cycles == 2).all())

    def test_changing_the_order_preserves_work(self):
        r, _ = compare(prepare(example()))
        for column in ['total_cost', 'tests', 'failures']:
            self.assertTrue((r.groupby('Cycle')[column].nunique() == 1).all())

    def test_future_cycles_are_reserved(self):
        self.assertEqual(set(prepare(example(), cutoff=2).Cycle), {1, 2})

    def test_dataset_reproduction(self):
        runs = load_runs()
        self.assertEqual((len(runs), runs.Name.nunique(), runs.Cycle.nunique()), (25594,89,352))
        t = prepare(runs)
        self.assertEqual((t.Cycle.max(), len(t)), (281, 17357))
        r, summary = compare(t)
        self.assertEqual(len(r), 843)
        self.assertEqual(summary.failing_cycles.tolist(), [194,194,194])
        self.assertEqual(summary.median_first_pct.round(2).tolist(), [10.90,4.30,2.18])
        self.assertEqual(r.loc[r.Cycle==33,'first_position'].tolist(), [29,16,1])
        self.assertEqual(r.loc[r.Cycle==41,'first_position'].tolist(), [1,45,12])


if __name__ == '__main__':
    unittest.main()
