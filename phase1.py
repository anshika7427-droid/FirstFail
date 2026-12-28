"""FirstFail, lesson 1. Learn from earlier CI cycles, then replay three rules."""

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data' / 'paintcontrol.csv'
REPORTS = ROOT / 'reports'
# Reserve the last 71 cycles for a future evaluation.
LAST_DEVELOPMENT_CYCLE = 281
POLICIES = ('File order', 'Shortest first', 'Previous failures first')


def load_runs(path=DATA):
    """One row represents an execution. Verdict 1 means that it failed."""
    runs = pd.read_csv(path, sep=';')
    required = ['Cycle', 'Id', 'Name', 'Duration', 'Verdict']
    if not set(required).issubset(runs):
        raise ValueError('Missing columns. Check the dataset and semicolon separator.')
    if runs[required].isna().any().any() or not runs.Id.is_unique:
        raise ValueError('Expected complete rows and a unique execution ID.')
    if (runs.Duration <= 0).any() or not runs.Verdict.isin([0, 1]).all():
        raise ValueError('Expected positive durations and binary verdicts.')
    return runs


def inspect_data(runs):
    """Start here. Id identifies one execution, Name identifies a recurring test."""
    print('Raw data (before filtering)')
    print(runs[['Cycle', 'Id', 'Name', 'Duration', 'Verdict']].head().to_string(index=False))
    print(f'{len(runs):,} rows | {runs.Name.nunique()} tests | {runs.Cycle.nunique()} cycles')
    print(f'{runs.Verdict.sum():,} failed executions ({runs.Verdict.mean():.2%})')
    print('Missing values per column:', runs.isna().sum().to_dict())
    print('Repeated executions within a cycle:', runs.duplicated(['Cycle', 'Name']).sum())


def prepare(runs, cutoff=LAST_DEVELOPMENT_CYCLE):
    """A cycle starts without knowledge of any outcome in that cycle."""
    # Limit the experiment before building any history. Keep the original CSV intact.
    earlier = runs.loc[runs.Cycle <= cutoff].sort_values(['Cycle', 'Id'])
    # Repeats might be retries. They need not have been scheduled at cycle start.
    tests = earlier.drop_duplicates(['Cycle', 'Name'], keep='first').copy()

    # shift(1) moves the previous retained result into the current row for each test.
    # Do not read LastResults here. Its history can include runs from this same cycle.
    history = tests.groupby('Name')
    tests['previous'] = history['Verdict'].shift(1)
    tests['estimate'] = history['Duration'].shift(1)
    # A new test has no history. Keep its unknown value and sort it last.
    return tests


def choose_order(tests, policy):
    """Use only the test list, row IDs and information available before the run."""
    if policy == 'File order':
        return tests.sort_values(['Cycle', 'Id'])
    if policy == 'Shortest first':
        return tests.sort_values(['Cycle', 'estimate', 'Name'], na_position='last')
    if policy == 'Previous failures first':
        return tests.sort_values(
            ['Cycle', 'previous', 'estimate', 'Name'],
            ascending=[True, False, True, True], na_position='last')
    raise ValueError(f'Unknown policy: {policy}')


def score(ordered):
    """Reveal labels AFTER deciding the order. Count the entire first failing test."""
    # Reset the row labels so sums and counts follow the new order.
    rows = ordered.reset_index(drop=True).copy()
    cycles = rows.groupby('Cycle', sort=False)
    rows['position'] = cycles.cumcount() + 1
    rows['elapsed'] = cycles.Duration.cumsum()
    totals = cycles.agg(tests=('Name', 'size'), failures=('Verdict', 'sum'),
                        total_cost=('Duration', 'sum'))
    first = rows[rows.Verdict == 1].drop_duplicates('Cycle').set_index('Cycle')
    # Joining onto all cycles preserves all-pass cycles with a missing first failure.
    totals['first_test'] = first.Name.astype('Int64')
    totals['first_position'] = first.position.astype('Int64')
    totals['first_cost'] = first.elapsed.astype('Int64')
    totals['first_pct'] = 100 * totals.first_cost.astype('float64') / totals.total_cost
    return totals.reset_index()


def compare(tests):
    """Summarise each policy on exactly the same set of tests."""
    tables = []
    for policy in POLICIES:
        ordered = choose_order(tests, policy)
        table = score(ordered)
        table['policy'] = policy
        tables.append(table)
    results = pd.concat(tables, ignore_index=True)
    # An all-pass cycle has no time to first failure. It must not count as zero.
    failing = results[results.failures > 0]
    summary = failing.groupby('policy', sort=False).agg(
        failing_cycles=('Cycle', 'size'),
        median_first_pct=('first_pct', 'median'),
        mean_first_pct=('first_pct', 'mean'),
        first_test_failed=('first_position', lambda positions: (positions == 1).sum()),
    )
    return results, summary


def main():
    runs = load_runs()
    inspect_data(runs)
    tests = prepare(runs)
    results, summary = compare(tests)
    print(f'\nReplay: cycles 1 to {LAST_DEVELOPMENT_CYCLE}, {len(tests):,} first executions')
    print('Lower percentages mean earlier feedback. These are rules, before ML.')
    print(summary.round(2).to_string())
    REPORTS.mkdir(exist_ok=True)
    results.to_csv(REPORTS / 'by_cycle.csv', index=False, float_format='%.8f')
    summary.to_csv(REPORTS / 'summary.csv', float_format='%.8f')
    from make_report import write_report
    write_report(tests, summary, REPORTS / 'FirstFail_Replay.html')
    print('\nOpen reports/FirstFail_Replay.html in a browser.')


if __name__ == '__main__':
    main()
