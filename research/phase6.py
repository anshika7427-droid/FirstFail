"""Reproduce the fixed Phase 6 evaluation and build a standalone offline report."""
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn

import phase6_replay as replay

OUT = replay.ROOT / 'reports' / 'phase6'


def report(tables, destination):
    source = Path(__file__).with_name('phase6_report.template').read_text(encoding='utf-8')
    data = dict(base=replay.BASE, pick=replay.PICK)
    for key, table in tables.items():
        if key == 'cycles':
            # The pair explorer needs only the two fixed queues for each goal.
            table = table[table.policy.isin([*replay.BASE.values(), *replay.PICK.values()])]
            table = table[table.apply(lambda r: r.policy in (replay.BASE[r.target],
                                                             replay.PICK[r.target]), axis=1)]
        data[key] = json.loads(table.to_json(orient='records', double_precision=12))
    body = json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
    destination.write_text(source.replace('/*DATA*/null', body), encoding='utf-8')


def save(tables, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for key, table in tables.items():
        table.to_csv(folder / (key + '.csv'), index=False)
    versions = dict(python=platform.python_version(), pandas=pd.__version__, numpy=np.__version__,
                    sklearn=sklearn.__version__, plan_digest=replay.fingerprint(replay.ROOT / 'phase6_lock.json'))
    (folder / 'environment.json').write_text(json.dumps(versions, indent=2), encoding='utf-8')
    report(tables, folder / 'FirstFail_Final.html')


def main():
    print('Reproducing the fixed evaluation. No tuning on cycles 282-352.')
    tables = replay.run()
    save(tables, OUT)
    print('Source checks and Phase 5 validation reproduction passed.')
    for row in tables['counts'].itertuples():
        print(f'{row.period.title()} {row.start}-{row.end} | {row.rows:,} tests | '
              f'{row.failures:,} failures ({row.failures / row.rows:.2%})')
    stats = tables['comparison']
    pairs = tables['paired']
    for goal in replay.GOALS:
        group = stats[(stats.period == 'final') & (stats.target == goal)].set_index('policy')
        ours, base = group.loc[replay.PICK[goal]], group.loc[replay.BASE[goal]]
        check = pairs[(pairs.period == 'final') & (pairs.target == goal)].gain_without_points
        print(f'\n{goal.upper()} | {int(ours.eligible)} matching cycles | {int(ours.excluded)} without a match')
        print(f'{replay.BASE[goal]}: {base.mean_pct:.3f}% | {replay.PICK[goal]}: {ours.mean_pct:.3f}%')
        print(f'Baseline minus planner: {ours.gain_points:+.3f} percentage points')
        print(f'Earlier {int(ours.earlier)} | Tied {int(ours.tied)} | Later {int(ours.later)}')
        print(f'Gap after omitting one matching cycle: {check.min():+.3f} to {check.max():+.3f} points')
    print('\nThis period is now evaluated. Use fresh data to assess future changes.')
    print('Open', OUT / 'FirstFail_Final.html')


if __name__ == '__main__':
    main()
