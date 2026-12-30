"""Compare test queues against two distinct objectives on development data only."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import phase1
import phase3
import phase4
import prioritize

OUT = phase1.REPORTS / 'phase5'
BASE = {'any': 'Previous failures first', 'change': 'Previous passes first'}
PICK = {'any': 'FirstFail / any', 'change': 'FirstFail / change'}
KEY = ['Cycle', 'Name']
TARGETS = ['any', 'change']


def queues(train, validation):
    """Keep comparisons on the same rows. None of the policies sees today's outcomes."""
    if (not validation.Cycle.between(212, 281).all()
            or not validation.split.eq('validation').all()):
        raise ValueError('Validation must stay within cycles 212-281.')
    x = validation[prioritize.INPUTS].copy()
    orders, plans = {}, {}
    for mode in TARGETS:
        plans[mode] = prioritize.rank(x, mode)
        orders[PICK[mode]] = plans[mode][KEY]
        orders[BASE[mode]] = prioritize.rank(x, mode, 'shortest')[KEY]
        orders['Ten runs / ' + mode] = prioritize.rank(x, mode, 'recent10')[KEY]
    orders['File order'] = validation.sort_values(['Cycle', 'Id'])[KEY]
    orders['Shortest first'] = x.sort_values(['Cycle', 'estimated_duration', 'Name'])[KEY]
    # The same three classifiers as in Phase 4. Refit on cycles 1-211 only.
    models = phase4.fit_models(train)
    for name, model in models.items():
        scored = phase3.predict(model, validation[['Cycle', 'Name', *phase3.FEATURES]])
        orders[name + ' / duration'] = phase3.order(scored, phase3.PER_COST)[KEY]
    return orders, plans


def outcomes(validation):
    """A change here means that a previously passing test now fails."""
    actual = validation[KEY + ['Duration', 'Verdict', 'last_verdict']].copy()
    actual['any'] = actual.Verdict.eq(1).astype(int)
    actual['change'] = (actual.last_verdict.eq(0).fillna(False) & actual.Verdict.eq(1)).astype(int)
    return actual


def evaluate(orders, actual):
    """Score BOTH goals for every queue, keeping the cost of every intervening test."""
    tables = []
    for name, order in orders.items():
        revealed = order[KEY].merge(actual, on=KEY, validate='one_to_one', how='left', sort=False)
        if len(revealed) != len(actual) or revealed.Duration.isna().any():
            raise ValueError('The schedule must include each original test exactly once.')
        for target in TARGETS:
            runs = revealed[KEY + ['Duration']].assign(Verdict=revealed[target])
            result = phase1.score(runs).rename(columns={'failures': 'qualifying_failures'})
            result['policy'], result['target'] = name, target
            tables.append(result)
    return pd.concat(tables, ignore_index=True)


def summarize(cycles):
    """Paired differences use equal weight per qualifying cycle."""
    stats, omitted = [], []
    for goal in TARGETS:
        wide = cycles.loc[cycles.target.eq(goal)].pivot(index='Cycle', columns='policy',
                                                       values='first_pct')
        wide = wide.dropna(how='all')
        if wide.isna().any().any() or len(wide) < 2:
            raise ValueError('Every policy must see the same qualifying cycles.')
        base = wide[BASE[goal]]
        for name, values in wide.items():
            advantage = base - values
            removed = (advantage.sum() - advantage) / (len(wide) - 1)
            stats.append(dict(target=goal, policy=name, cycles=len(values),
                              mean_pct=values.mean(), median_pct=values.median(),
                              earlier=int((advantage > 0).sum()), tied=int((advantage == 0).sum()),
                              later=int((advantage < 0).sum()), gain_points=advantage.mean(),
                              min_gain_after_one_omission=removed.min(),
                              first_half_pct=values[values.index <= 246].mean(),
                              second_half_pct=values[values.index > 246].mean()))
            if name == PICK[goal]:
                for cycle in wide.index:
                    omitted.append(dict(target=goal, Cycle=cycle, rule_pct=base[cycle],
                                        planner_pct=values[cycle], gain_points=advantage[cycle],
                                        gain_without_points=removed[cycle]))
    return pd.DataFrame(stats), pd.DataFrame(omitted)


def report(plans, actual, cycles, summary, destination):
    """Keep HTML fully offline. Each queue includes only inputs for display until reveal."""
    detail, total = {}, {}
    for goal in TARGETS:
        base_rows = cycles[(cycles.policy == BASE[goal]) & (cycles.target == goal)].set_index('Cycle')
        ours = cycles[(cycles.policy == PICK[goal]) & (cycles.target == goal)].set_index('Cycle')
        schedule = plans[goal].merge(actual[KEY + ['Verdict', 'Duration', goal]], on=KEY,
                                     validate='one_to_one', sort=False)
        detail[goal] = {}
        for cycle, group in schedule.groupby('Cycle'):
            def number(v):
                return None if pd.isna(v) else float(v)
            fields = ['Name', 'previous', 'failures', 'runs', 'estimated_duration',
                      'Verdict', 'Duration', goal]
            detail[goal][int(cycle)] = dict(
                base=number(base_rows.at[cycle, 'first_pct']),
                ours=number(ours.at[cycle, 'first_pct']),
                rank=number(ours.at[cycle, 'first_position']),
                rows=json.loads(group[fields].to_json(orient='values')))
        total[goal] = int(actual[goal].sum())
    data = dict(stats=json.loads(summary.to_json(orient='records')), base=BASE, pick=PICK,
                total=total, runs=len(actual), detail=detail)
    source = Path(__file__).with_name('phase5_report.template').read_text(encoding='utf-8')
    destination.write_text(source.replace('/*DATA*/null', json.dumps(data, allow_nan=False,
                           separators=(',', ':'))), encoding='utf-8')


def main():
    train, validation = phase3.split_cycles(phase3.read_data())
    orders, plans = queues(train, validation)
    actual = outcomes(validation)
    cycles = evaluate(orders, actual)
    stats, checks = summarize(cycles)
    OUT.mkdir(exist_ok=True, parents=True)
    stats.to_csv(OUT / 'comparison.csv', index=False)
    cycles.to_csv(OUT / 'cycles.csv', index=False)
    checks.to_csv(OUT / 'sensitivity.csv', index=False)
    for goal, plan in plans.items():
        plan.to_csv(OUT / ('queue_' + goal + '.csv'), index=False)
    page = OUT / 'FirstFail_Planner.html'
    report(plans, actual, cycles, stats, page)
    print('Validation cycles 212-281 | Cycles 282-352 remain reserved.')
    print(f'{int(actual["any"].sum()):,} failures, including {int(actual["change"].sum())} after a pass.')
    print('Mean share of runtime until the selected failure. Lower is better.')
    for goal in TARGETS:
        rows = stats[stats.target == goal].set_index('policy')
        rule, plan = rows.loc[BASE[goal]], rows.loc[PICK[goal]]
        print(f'\n{goal.upper()} | {int(plan.cycles)} qualifying cycles')
        print(f'{BASE[goal]}: {rule.mean_pct:.3f}% | {PICK[goal]}: {plan.mean_pct:.3f}%')
        print(f'Earlier {int(plan.earlier)} | Tied {int(plan.tied)} | Later {int(plan.later)}')
        print(f'Smallest mean gain after leaving out one cycle: {plan.min_gain_after_one_omission:.3f} points')
        print(f'Cycles 212-246: {rule.first_half_pct:.3f}% -> {plan.first_half_pct:.3f}%')
        print(f'Cycles 247-281: {rule.second_half_pct:.3f}% -> {plan.second_half_pct:.3f}%')
    print('\nExploratory validation. Every planned test still runs.')
    print('Open', page)


if __name__ == '__main__':
    main()
