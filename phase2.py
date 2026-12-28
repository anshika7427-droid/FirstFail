"""FirstFail phase 2. Turn previous test runs into seven predictors."""
from argparse import ArgumentParser

import pandas as pd

from phase1 import LAST_DEVELOPMENT_CYCLE, REPORTS, load_runs, prepare

# A chronological split. Phase 1 already reserves cycles 282–352 for final testing.
TRAIN_THROUGH = 211
FEATURES = [
    "last_verdict", "failure_rate_5", "failure_rate_10",
    "consecutive_failures", "cycles_since_failure",
    "execution_count", "estimated_duration",
]
OUTPUT = REPORTS / "phase2" / "features.csv"


def recent_rate(results, window):
    """Use only the available history. No observations means an unknown rate."""
    recent = results[-window:]
    return sum(recent) / len(recent) if recent else None


def make_features(runs):
    """One row per test per development cycle, in cycle and file order."""
    # Phase 1 sorts the CSV, keeps the first attempt per test per cycle and
    # computes 'previous' and 'estimate' by shifting past observations.
    tests = prepare(runs, cutoff=LAST_DEVELOPMENT_CYCLE)

    # Each test has its own record. Never mix the history of different tests.
    history = {}
    streak = {}
    last_failure = {}
    rows = []

    for row in tests.itertuples(index=False):
        test = row.Name
        past = history.setdefault(test, [])
        gap = row.Cycle - last_failure[test] if test in last_failure else None

        # STEP 1. Freeze the inputs while only past information is available.
        features = {
            "last_verdict": row.previous,
            "failure_rate_5": recent_rate(past, 5),
            "failure_rate_10": recent_rate(past, 10),
            "consecutive_failures": streak.get(test, 0),
            "cycles_since_failure": gap,
            "execution_count": len(past),
            "estimated_duration": row.estimate,
        }

        # STEP 2. Attach today's result as the answer for training, never an input.
        split = "train" if row.Cycle <= TRAIN_THROUGH else "validation"
        rows.append({"Cycle": row.Cycle, "Name": test, "split": split,
                     **features, "Verdict": row.Verdict})

        # STEP 3. Remember this result for the next appearance of the same test.
        past.append(row.Verdict)
        if row.Verdict == 1:
            streak[test] = streak.get(test, 0) + 1
            last_failure[test] = row.Cycle
        else:
            streak[test] = 0

    result = pd.DataFrame(rows)
    for field in ["last_verdict", "cycles_since_failure"]:
        result[field] = result[field].astype("Int64")
    return result


def trace(frame, cycle, test):
    """Explain a single prediction opportunity with the current label held back."""
    current = frame[(frame.Name == test) & (frame.Cycle == cycle)]
    if current.empty:
        print(f"No retained row for test {test} in development cycle {cycle}.")
        return
    prior = frame[(frame.Name == test) & (frame.Cycle < cycle)].tail(10)
    print(f"\nBefore cycle {cycle}, test {test}")
    outcomes = ["C" + str(r.Cycle) + "=" + ("fail" if r.Verdict else "pass")
                for r in prior.itertuples()]
    print("Earlier runs (up to 10):", ", ".join(outcomes) or "none")
    row = current.iloc[0]
    for key in FEATURES:
        value = row[key]
        if pd.isna(value):
            display = "unknown"
        elif key.startswith("failure_rate"):
            display = f"{value:.2%}"
        else:
            display = f"{value:,g}" if key == "estimated_duration" else str(value)
        print(f"  {key:24} {display}")
    print("Actual outcome, revealed after the features:", "FAIL" if row.Verdict else "PASS")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cycle", type=int, default=33)
    parser.add_argument("--test-id", type=int, default=115189)
    args = parser.parse_args()
    if not 1 <= args.cycle <= LAST_DEVELOPMENT_CYCLE:
        parser.error(f"Choose a development cycle from 1 to {LAST_DEVELOPMENT_CYCLE}.")
    frame = make_features(load_runs())
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    frame.to_csv(OUTPUT, index=False)
    print(f"{len(frame):,} rows | {len(FEATURES)} features | target = Verdict")
    for name, part in frame.groupby("split", sort=False):
        print(f"{name:11} cycles {part.Cycle.min()}-{part.Cycle.max()} | {len(part):,} rows")
    print("Cycles 282-352 are reserved. No model has been trained.")
    trace(frame, args.cycle, args.test_id)
    print("\nSaved", OUTPUT)


if __name__ == "__main__":
    main()
