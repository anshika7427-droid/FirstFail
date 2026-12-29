"""Frozen Phase 6 evaluation. Ranking and scoring reuse Phases 1–5 unchanged."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd

import phase1
import phase2
import phase3
import phase4
import phase5
import prioritize

ROOT = Path(__file__).resolve().parent
PARTS = {'validation': (212, 281), 'final': (282, 352)}
BASE, PICK, KEY = phase5.BASE, phase5.PICK, phase5.KEY
GOALS = ('any', 'change')
FROZEN = ['phase1.py', 'phase2.py', 'phase3.py', 'phase4.py', 'phase5.py',
          'prioritize.py', 'phase6_plan.md', 'phase6_replay.py', 'data/paintcontrol.csv']


def fingerprint(path):
    # Normalize common line endings so Windows and Linux check the same text.
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def verify():
    expected = json.loads((ROOT / 'phase6_lock.json').read_text(encoding='utf-8'))
    changed = [name for name in FROZEN if fingerprint(ROOT / name) != expected.get(name)]
    if changed:
        raise ValueError('Inputs differ from the frozen reference: ' + ', '.join(changed)
                         + '. Use a clean copy of the original packages for reproduction.')
    return expected


def features(raw, through):
    """Extend Phase 2 beyond its development cutoff without changing that module."""
    if not 1 <= through <= 352:
        raise ValueError('Outside the dataset.')
    retained = phase1.prepare(raw, cutoff=through)
    history, streak, last_fail, rows = {}, {}, {}, []
    for r in retained.itertuples(index=False):
        name = r.Name
        past = history.setdefault(name, [])
        gap = r.Cycle - last_fail[name] if name in last_fail else np.nan
        # One appearance per test per cycle. The two shifted inputs are from Phase 1.
        inputs = [r.previous, phase2.recent_rate(past, 5), phase2.recent_rate(past, 10),
                  streak.get(name, 0), gap, len(past), r.estimate]
        rows.append([r.Cycle, name, r.Id, *inputs, r.Duration, r.Verdict])
        past.append(r.Verdict)
        if r.Verdict:
            streak[name] = streak.get(name, 0) + 1
            last_fail[name] = r.Cycle
        else:
            streak[name] = 0
    return pd.DataFrame(rows, columns=[*KEY, 'Id', *phase2.FEATURES, 'Duration', 'Verdict'])


def check_schedule_inputs(x):
    if set(x.columns) != set(KEY + ['Id'] + phase2.FEATURES):
        raise ValueError('Queue input must contain only test identifiers and historical features.')
    if x.duplicated(KEY).any() or x.empty:
        raise ValueError('Expected a nonempty list of distinct tests for each cycle.')


def schedules(x, models):
    check_schedule_inputs(x)
    orders, probabilities = {}, {}
    for goal in GOALS:
        orders[PICK[goal]] = prioritize.rank(x, goal, 'recent5')[KEY]
        orders[BASE[goal]] = prioritize.rank(x, goal, 'shortest')[KEY]
    orders['File order'] = x.sort_values(['Cycle', 'Id'])[KEY]
    orders['Shortest first'] = x.sort_values(['Cycle', 'estimated_duration', 'Name'])[KEY]
    for label, model in models.items():
        scored = phase3.predict(model, x)
        probabilities[label] = scored.probability
        orders[label + ' / duration'] = phase3.order(scored, phase3.PER_COST)[KEY]
    return orders, probabilities


def paired_summary(cycles):
    stats, pairs = [], []
    for goal in GOALS:
        matched = cycles.loc[cycles.target.eq(goal)]
        wide = matched.pivot(index='Cycle', columns='policy', values='first_pct')
        if (wide.isna().any(axis=1) != wide.isna().all(axis=1)).any():
            raise ValueError('Inconsistent target availability for a cycle.')
        relevant = wide.dropna(how='all')
        baseline = relevant[BASE[goal]]
        for policy, times in relevant.items():
            gap = baseline - times
            stats.append(dict(target=goal, policy=policy, eligible=len(times),
                              excluded=len(wide)-len(times), mean_pct=times.mean(),
                              median_pct=times.median(), gain_points=gap.mean(),
                              earlier=int((gap > 0).sum()), tied=int((gap == 0).sum()),
                              later=int((gap < 0).sum())))
        paired = wide[[BASE[goal], PICK[goal]]].copy()
        paired.columns = ['baseline_pct', 'planner_pct']
        paired['gain_points'] = paired.baseline_pct - paired.planner_pct
        n = len(relevant)
        paired['gain_without_points'] = ((paired.gain_points.sum() - paired.gain_points)
                                          / (n - 1) if n > 1 else np.nan)
        paired['target'] = goal
        pairs.append(paired.reset_index())
    return pd.DataFrame(stats), pd.concat(pairs, ignore_index=True)


def assess(frame, models, part):
    start, end = PARTS[part]
    if set(frame.Cycle) != set(range(start, end+1)):
        raise ValueError('Incomplete or mixed chronological period.')
    x = frame[KEY + ['Id'] + phase2.FEATURES]
    orders, probabilities = schedules(x, models)
    # Only after every queue is fixed, reveal the outcomes for this period.
    labels = phase5.outcomes(frame)
    cycles = phase5.evaluate(orders, labels)
    stats, pairs = paired_summary(cycles)
    metrics = [dict(model=label, **phase3.classification(frame[['Verdict']].assign(probability=p)))
               for label, p in probabilities.items()]
    counts = dict(start=start, end=end, cycles=end-start+1, rows=len(frame),
                  failures=int(labels['any'].sum()), changes=int(labels.change.sum()),
                  repeat_failures=int((labels.last_verdict.eq(1) & labels.Verdict.eq(1)).sum()),
                  first_seen_failures=int((labels.last_verdict.isna() & labels.Verdict.eq(1)).sum()))
    return dict(comparison=stats, paired=pairs, cycles=cycles,
                classification=pd.DataFrame(metrics), counts=pd.DataFrame([counts]))


def development(raw):
    """Require matching features and validation numbers before scoring any held-out cycle."""
    dev = raw.loc[raw.Cycle <= 281].copy()
    frame = features(dev, 281)
    original = phase2.make_features(dev)
    cols = KEY + phase2.FEATURES + ['Verdict']
    expected = original[cols].astype({'last_verdict': float, 'cycles_since_failure': float})
    pd.testing.assert_frame_equal(frame[cols], expected, check_dtype=False, check_exact=False,
                                  rtol=1e-10, atol=1e-12)
    train = frame[frame.Cycle <= 211].assign(split='train')
    models = phase4.fit_models(train)
    val = assess(frame[frame.Cycle >= 212], models, 'validation')
    table = val['comparison'].set_index(['target', 'policy'])
    for goal, n, control, candidate in [('any', 68, 3.603, 3.192), ('change', 36, 8.925, 7.207)]:
        row = table.loc[(goal, PICK[goal])]
        if (row.eligible != n or round(row.mean_pct, 3) != candidate
                or round(table.loc[(goal, BASE[goal]), 'mean_pct'], 3) != control):
            raise ValueError('Phase 5 validation results did not reproduce.')
    return models, val


def run():
    verify()
    raw = phase1.load_runs()
    models, validation = development(raw)
    history = features(raw, 352)
    final = assess(history[history.Cycle.between(282, 352)], models, 'final')
    return {name: pd.concat([result[name].assign(period=period)
                             for period, result in [('validation', validation), ('final', final)]],
                            ignore_index=True) for name in validation}
