"""Project-scoped cycle lifecycle and a thin adapter to the original planner."""
from fastapi import HTTPException
import os
from sqlalchemy import select, func

from .limits import cycle_slot
from .database import Project, Cycle, Result

STRATEGY = 'recent5'


def project(db, slug, lock=False):
    stmt = select(Project).where(Project.slug == slug)
    # Serialize writes to a single project on PostgreSQL.
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, 'Unknown project. Create it first.')
    return row


def cycle_record(db, slug, number):
    row = db.get(Cycle, (slug, number))
    if row is None:
        raise HTTPException(404, 'Unknown cycle.')
    return row


def open_cycle(db, slug, number):
    project(db, slug, lock=True)
    existing = db.get(Cycle, (slug, number))
    if existing is not None:
        return existing
    latest = db.scalar(select(Cycle).where(Cycle.project == slug)
                       .order_by(Cycle.number.desc()).limit(1))
    if latest and latest.number >= number:
        raise HTTPException(409, 'Cannot insert an earlier cycle into recorded history.')
    if latest and latest.status == 'planned':
        raise HTTPException(409, f'Complete or cancel cycle {latest.number} first.')
    cycle_slot(db,slug)
    row = Cycle(project=slug, number=number, status='planned', plans={})
    db.add(row)
    db.flush()
    return row


def build_queue(db, slug, request):
    # Read only earlier results for the requested names. The planner uses at most
    # five prior observations. Fetch ten to preserve both Phase 5 feature windows.
    past = select(
        Result.cycle, Result.name, Result.duration_ms, Result.verdict,
        func.row_number().over(partition_by=Result.name,
                               order_by=Result.cycle.desc()).label('row_num')
    ).where(Result.project == slug, Result.cycle < request.cycle,
            Result.name.in_(request.tests)).subquery()
    rows = db.execute(select(past.c.cycle, past.c.name, past.c.duration_ms, past.c.verdict)
                      .where(past.c.row_num <= 10)).all()
    if os.getenv('FIRSTFAIL_VERCEL'):
        by_name = {name: [] for name in request.tests}
        for row in sorted(rows, key=lambda r: -r.cycle):
            by_name[row.name].append(row)
        queue = []
        for name, history in by_name.items():
            recent = history[:5]
            n = len(recent)
            failures = sum(r.verdict for r in recent)
            ms = recent[0].duration_ms if n else None
            queue.append(dict(name=name, runs=n, failures=failures, estimated_ms=ms,
                previous=('fail' if recent[0].verdict else 'pass') if n else 'unknown',
                priority=(failures+1)/(n+2)/ms if n else None))
        preferred = 'fail' if request.mode == 'any' else 'pass'
        queue.sort(key=lambda t: (t['previous']=='unknown', t['previous']!=preferred,
                                  -(t['priority'] or 0), t['estimated_ms'] or 0, t['name']))
        return [dict(item,position=i) for i,item in enumerate(queue,1)]
    import pandas as pd
    import prioritize
    history = pd.DataFrame(rows, columns=['Cycle', 'Name', 'Duration', 'Verdict'])
    names = pd.DataFrame({'Name': request.tests})
    inputs = prioritize.make_inputs(history, names, request.cycle)
    ranked = prioritize.rank(inputs, request.mode, STRATEGY)
    return [dict(position=int(r.position), name=r.Name, previous=r.previous,
                 runs=int(r.runs), failures=int(r.failures),
                 estimated_ms=None if pd.isna(r.estimated_duration) else int(r.estimated_duration),
                 priority=None if pd.isna(r.priority) else float(r.priority))
            for r in ranked.itertuples(index=False)]


def require_manifest(row, names):
    if row.plans:
        snapshot = next(iter(row.plans.values()))
        if {item['name'] for item in snapshot} != set(names):
            raise HTTPException(409, 'Test names must match the saved plan exactly.')


def plan(db, slug, request):
    row = open_cycle(db, slug, request.cycle)
    require_manifest(row, request.tests)
    if row.status == 'cancelled':
        raise HTTPException(409, 'This cycle was cancelled.')
    if request.mode not in row.plans:
        if row.status != 'planned':
            raise HTTPException(409, 'Cannot generate a new plan after results are known.')
        row.plans = {**row.plans, request.mode: build_queue(db, slug, request)}
    return dict(project=slug, cycle=row.number, mode=request.mode, strategy=STRATEGY,
                queue=row.plans[request.mode])


def results_for(db, row):
    if row.status != 'completed':
        return []
    rows = db.scalars(select(Result).where(Result.project == row.project,
                                         Result.cycle == row.number).order_by(Result.name))
    return [dict(name=r.name, duration_ms=r.duration_ms, verdict=r.verdict) for r in rows]


def replay(queue, results, mode):
    by_name = {item['name']: item for item in results}
    total = sum(item['duration_ms'] for item in results)
    elapsed = 0
    for item in queue:
        value = by_name[item['name']]
        elapsed += value['duration_ms']
        if value['verdict'] == 1 and (mode == 'any' or item['previous'] == 'pass'):
            return dict(total_ms=total, first_test=item['name'], position=item['position'],
                        elapsed_ms=elapsed, runtime_pct=100 * elapsed / total)
    return dict(total_ms=total, first_test=None, position=None, elapsed_ms=None, runtime_pct=None)


def summary(row):
    return dict(project=row.project, cycle=row.number, status=row.status, modes=sorted(row.plans))


def detail(db, row):
    results = results_for(db, row)
    scores = {mode: replay(queue, results, mode) for mode, queue in row.plans.items()} if results else {}
    return dict(**summary(row), plans=row.plans, results=results, replay=scores)


def complete(db, slug, number, request):
    row = open_cycle(db, slug, number)
    if row.status == 'cancelled':
        raise HTTPException(409, 'A cancelled cycle cannot receive results.')
    data = {r.name: r.model_dump() for r in request.results}
    require_manifest(row, data)
    if row.status == 'completed':
        if {r['name']: r for r in results_for(db, row)} != data:
            raise HTTPException(409, 'Completed history cannot be changed.')
    else:
        db.add_all(Result(project=slug, cycle=number, **r) for r in data.values())
        row.status = 'completed'
        db.flush()
    return detail(db, row)


def cancel(db, slug, number):
    project(db, slug, lock=True)
    row = cycle_record(db, slug, number)
    if row.status == 'completed':
        raise HTTPException(409, 'A completed cycle cannot be cancelled.')
    row.status = 'cancelled'
    return summary(row)
