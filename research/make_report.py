"""Render a local, offline report. The Python ranking functions supply every order."""

import json
from html import escape
from pathlib import Path
from phase1 import POLICIES, choose_order


def write_report(tests, summary, destination):
    # A compact lookup table keeps the entire experiment in one portable file.
    data = {}
    for cycle, block in tests.groupby('Cycle'):
        columns = ['Name', 'Duration', 'Verdict', 'previous', 'estimate']
        rows = block[columns].fillna(-1).astype(int).values.tolist()
        positions = {row[0]: i for i, row in enumerate(rows)}
        data[int(cycle)] = {'rows': rows, 'orders': []}
        for policy in POLICIES:
            ordered = choose_order(block, policy)
            data[int(cycle)]['orders'].append([positions[name] for name in ordered.Name])

    payload = {
        'cycles': data, 'names': list(POLICIES),
        'summary': json.loads(summary.to_json(orient='records')),
    }
    template = Path(__file__).with_name('replay_template.html').read_text(encoding='utf-8')
    contents = template.replace('/*REPLAY_DATA*/null', json.dumps(payload, separators=(',', ':')))
    licence = (Path(__file__).parent / 'data' / 'LICENSE').read_text(encoding='utf-8')
    contents = contents.replace('__DATA_LICENSE__', escape(licence))
    destination.write_text(contents, encoding='utf-8')
