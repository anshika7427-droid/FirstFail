"""Rank a planned test list using only the results of earlier completed cycles.

Run python prioritize.py for an offline demo. See PHASE5.md for custom CSV input.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
MODES = ('any', 'change')
INPUTS = ['Cycle', 'Name', 'last_verdict', 'execution_count',
          'failure_rate_5', 'failure_rate_10', 'estimated_duration']


def rank(features, mode='any', method='recent5'):
    """One deterministic queue per cycle. A higher score goes first within a group."""
    if mode not in MODES or method not in ('recent5', 'recent10', 'shortest'):
        raise ValueError('Invalid goal or ranking method.')
    # Explicit allowlist. Current results, actual cost and row ID never enter the queue.
    x = features[INPUTS].copy()
    if x.empty or x[['Cycle', 'Name']].isna().any().any() or x.duplicated(['Cycle', 'Name']).any():
        raise ValueError('Each planned test needs a unique name within its cycle.')
    known = x.execution_count.gt(0)
    estimated = x.estimated_duration
    if (x.execution_count.isna().any() or (x.execution_count < 0).any()
            or not x.last_verdict[known].isin([0, 1]).all()
            or not (estimated[known].gt(0) & np.isfinite(estimated[known])).all()
            or x.last_verdict[~known].notna().any() or estimated[~known].notna().any()):
        raise ValueError('Check previous outcomes, counts and positive durations.')
    first_group = 1 if mode == 'any' else 0
    x['group'] = np.where(known, (x.last_verdict != first_group).fillna(True).astype(int), 2)
    x['previous'] = x.last_verdict.map({1: 'fail', 0: 'pass'}).fillna('unknown')
    window = 10 if method == 'recent10' else 5
    x['runs'] = x.execution_count.clip(upper=window).astype(int)
    rates = x['failure_rate_' + str(window)]
    if not rates[known].between(0, 1).all():
        raise ValueError('Check the recent failure rates.')
    x['failures'] = (rates.fillna(0) * x.runs).round().astype(int)
    # Add one virtual pass and one virtual failure to soften very short histories.
    x['smoothed_rate'] = ((x.failures + 1) / (x.runs + 2)).where(known)
    x['priority'] = (1.0 if method == 'shortest' else x.smoothed_rate) / estimated
    x = x.sort_values(['Cycle', 'group', 'priority', 'estimated_duration', 'Name'],
                      ascending=[True, True, False, True, True], na_position='last')
    x['position'] = x.groupby('Cycle').cumcount() + 1
    return x[['Cycle', 'position', 'Name', 'previous', 'runs', 'failures',
              'smoothed_rate', 'estimated_duration', 'priority']].reset_index(drop=True)


def make_inputs(history, planned, cycle):
    """Convert completed runs and a name-only manifest into the same pre-run inputs."""
    if set(planned.columns) != {'Name'}:
        raise ValueError('Provide a planned CSV containing just the Name column.')
    needed = ['Cycle', 'Name', 'Duration', 'Verdict']
    if not set(needed).issubset(history):
        raise ValueError('History must contain Cycle, Name, Duration and Verdict.')
    h = history[needed].copy()
    m = planned.copy()
    for frame in (m, h):
        frame['Name'] = frame.Name.astype('string').str.strip()
        if frame.Name.isna().any() or frame.Name.eq('').any():
            raise ValueError('Blank test name.')
    if m.empty or m.Name.duplicated().any():
        raise ValueError('The plan needs at least one test and no repeated names.')
    for col in ['Cycle', 'Verdict', 'Duration']:
        h[col] = pd.to_numeric(h[col], errors='raise')
    if cycle < 1 or h.isna().any().any() or not h.Cycle.between(1, cycle - 1).all() or (h.Cycle % 1 != 0).any():
        raise ValueError('Include only complete earlier cycles in history.')
    if not h.Verdict.isin([0, 1]).all() or not (np.isfinite(h.Duration) & h.Duration.gt(0)).all():
        raise ValueError('Use binary verdicts and positive finite durations.')
    h = h.sort_values('Cycle', kind='stable').drop_duplicates(['Cycle', 'Name'], keep='first')
    groups = {name: group for name, group in h.groupby('Name')}
    inputs = []
    for name in m.Name:
        g = groups.get(name)
        inputs.append(dict(Cycle=cycle, Name=name, execution_count=0 if g is None else len(g),
                           last_verdict=np.nan if g is None else g.Verdict.iloc[-1],
                           estimated_duration=np.nan if g is None else g.Duration.iloc[-1],
                           failure_rate_5=np.nan if g is None else g.Verdict.tail(5).mean(),
                           failure_rate_10=np.nan if g is None else g.Verdict.tail(10).mean()))
    return pd.DataFrame(inputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=MODES, default='any')
    parser.add_argument('--history', type=Path)
    parser.add_argument('--tests', type=Path)
    parser.add_argument('--cycle', type=int)
    parser.add_argument('--out', type=Path, help='Optional new JSON path. Existing files are kept.')
    args = parser.parse_args()
    supplied = [v is not None for v in (args.history, args.tests, args.cycle)]
    if any(supplied) and not all(supplied):
        parser.error('Use --history, --tests and --cycle together, or omit all three for the demo.')
    if not any(supplied):
        args.history = ROOT / 'phase5_example' / 'history.csv'
        args.tests = ROOT / 'phase5_example' / 'tests.csv'
        args.cycle = 6
        print('Demo with sample history')
    try:
        history, tests = [pd.read_csv(p, dtype={'Name': 'string'}, keep_default_na=False)
                          for p in (args.history, args.tests)]
        queue = rank(make_inputs(history, tests, args.cycle), args.mode)
        print('Mode:', args.mode, '| Cycle:', args.cycle)
        print(queue[['position', 'Name', 'previous', 'failures', 'runs', 'estimated_duration']]
              .to_string(index=False, na_rep='unknown'))
        if args.out:
            rows = json.loads(queue.to_json(orient='records', double_precision=15))
            with args.out.open('x', encoding='utf-8') as out:
                json.dump(rows, out, indent=2, allow_nan=False)
            print('Saved', args.out)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
