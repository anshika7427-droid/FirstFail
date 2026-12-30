"""Check phase 2 with small examples and the original Paint Control data."""
import unittest
import pandas as pd
from phase1 import load_runs
from phase2 import FEATURES, make_features


def example():
    # Fields: cycle, row number, test ID, runtime, result. Test 7 repeats in cycle 1.
    return pd.DataFrame([
        (1, 1, 7, 12, 1), (1, 2, 7, 99, 0), (1, 3, 9, 3, 0),
        (3, 4, 7, 14, 1), (3, 5, 9, 6, 0), (4, 6, 7, 8, 0),
        (6, 7, 7, 18, 0), (282, 8, 7, 5, 1)
    ], columns=["Cycle", "Id", "Name", "Duration", "Verdict"])


class FeatureTests(unittest.TestCase):
    def test_unknown_history_is_distinct_from_a_pass(self):
        first = make_features(example()).iloc[0]
        for key in ["last_verdict", "failure_rate_5", "failure_rate_10",
                    "cycles_since_failure", "estimated_duration"]:
            self.assertTrue(pd.isna(first[key]))
        self.assertEqual(first.execution_count, 0)
        self.assertEqual(first.consecutive_failures, 0)

    def test_per_test_history_and_repeat_handling(self):
        data = make_features(example().iloc[::-1]).set_index(["Cycle", "Name"])
        self.assertEqual(len(data), 6)
        self.assertEqual(data.loc[(3,7), "last_verdict"], 1)
        self.assertEqual(data.loc[(3,7), "estimated_duration"], 12)
        self.assertEqual(data.loc[(3,7), "execution_count"], 1)
        self.assertEqual(data.loc[(3,9), "failure_rate_5"], 0)
        self.assertTrue(pd.isna(data.loc[(3,9), "cycles_since_failure"]))

    def test_streak_resets_and_cycle_gaps_are_real(self):
        data = make_features(example()).set_index(["Cycle", "Name"])
        self.assertEqual(data.loc[(3,7), "cycles_since_failure"], 2)
        self.assertEqual(data.loc[(4,7), "consecutive_failures"], 2)
        self.assertEqual(data.loc[(6,7), "consecutive_failures"], 0)
        self.assertEqual(data.loc[(6,7), "cycles_since_failure"], 3)
        self.assertAlmostEqual(data.loc[(6,7), "failure_rate_5"], 2/3)

    def test_different_rolling_windows(self):
        outcomes = [1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 1]
        n = len(outcomes)
        runs = pd.DataFrame(dict(Cycle=range(1,n+1), Id=range(n),
                                 Name=8, Duration=42, Verdict=outcomes))
        last = make_features(runs).iloc[-1]
        self.assertEqual(last.failure_rate_5, 0)
        self.assertEqual(last.failure_rate_10, 0.5)
        self.assertEqual(last.execution_count, 11)

    def test_current_and_future_labels_do_not_leak(self):
        runs = example()
        changed = runs.copy()
        changed.loc[changed.Cycle >= 3, "Verdict"] = 1 - changed.loc[changed.Cycle >= 3, "Verdict"]
        changed.loc[changed.Cycle >= 3, "Duration"] = 5000
        a, b = make_features(runs), make_features(changed)
        pd.testing.assert_frame_equal(a.loc[a.Cycle <= 3, FEATURES],
                                      b.loc[b.Cycle <= 3, FEATURES])
        self.assertNotIn("Verdict", FEATURES)
        self.assertNotIn("Duration", FEATURES)

    def test_data_and_split(self):
        frame = make_features(load_runs())
        self.assertEqual(len(frame), 17357)
        self.assertFalse(frame.duplicated(["Cycle","Name"]).any())
        self.assertEqual(frame[frame.split == "train"].Cycle.max(), 211)
        self.assertEqual(frame[frame.split == "validation"].Cycle.min(), 212)
        self.assertEqual(frame.Cycle.max(), 281)
        self.assertEqual(frame.split.value_counts().to_dict(), {"train":12606,"validation":4751})
        trace = frame[(frame.Cycle == 33) & (frame.Name == 115189)].iloc[0]
        self.assertEqual(trace.execution_count, 2)
        self.assertEqual(trace.failure_rate_5, .5)
        self.assertEqual(trace.last_verdict, 1)
        self.assertEqual(trace.Verdict, 1)


if __name__ == "__main__":
    unittest.main()
