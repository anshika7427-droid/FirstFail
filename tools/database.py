"""FirstFail Phase 7. Run the sample, start the local API, or prepare PostgreSQL."""
from argparse import ArgumentParser
import csv
from getpass import getpass
import os
from pathlib import Path
from uuid import uuid4

import httpx2 as httpx
from fastapi.testclient import TestClient
from sqlalchemy import URL
from sqlalchemy.exc import SQLAlchemyError
import uvicorn

from firstfail_api.main import create_app

SAMPLE = Path(__file__).resolve().parents[1] / 'research' / 'phase5_example'


def pg_url(user, port):
    return URL.create('postgresql+psycopg', username=user,
                      password=getpass(f'PostgreSQL password for {user}: '),
                      host='127.0.0.1', port=port, database='firstfail')


def init_postgres(url):
    """Create just the dedicated local database if missing. Leave existing databases intact."""
    import psycopg
    with psycopg.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                         dbname='postgres', connect_timeout=6, autocommit=True) as db:
        if db.execute('SELECT 1 FROM pg_database WHERE datname = %s', ('firstfail',)).fetchone():
            print('Database firstfail already exists. No changes made.')
        else:
            db.execute('CREATE DATABASE firstfail')
            print('Created the local firstfail database.')


def sample_csv(name):
    with (SAMPLE / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def demo(client):
    """Use the same HTTP routes as a frontend. Keep demo data in a fresh project."""
    def request(method, path, **kwargs):
        reply = client.request(method, path, **kwargs)
        reply.raise_for_status()
        return reply.json()

    print('Database:', request('GET', '/health')['database'])
    slug = 'demo-' + uuid4().hex[:10]
    request('POST', '/projects', json={'slug': slug})
    base = '/projects/' + slug
    print('Project:', slug)
    history = sample_csv('history.csv')
    for cycle in sorted({int(row['Cycle']) for row in history}):
        data = [dict(name=r['Name'], duration_ms=int(r['Duration']), verdict=int(r['Verdict']))
                for r in history if int(r['Cycle']) == cycle]
        request('PUT', f'{base}/cycles/{cycle}/results', json={'results': data})
    names = [row['Name'] for row in sample_csv('tests.csv')]
    for mode in ('any', 'change'):
        result = request('POST', base + '/plans', json={'cycle': 6, 'mode': mode, 'tests': names})
        print(mode.upper(), '->', ' > '.join(row['name'] for row in result['queue']))

    # Invented outcomes for the example only. They enter after both queues are saved.
    rows = [dict(name=n, duration_ms=d, verdict=v) for n, d, v in [
        ('checkout', 4, 1), ('login', 2, 0), ('search', 3, 1),
        ('profile', 5, 0), ('new_feature', 6, 0)]]
    detail = request('PUT', base + '/cycles/6/results', json={'results': rows})
    for mode in ('any', 'change'):
        value = detail['replay'][mode]
        print(f"{mode.upper()} first match: {value['first_test']} at "
              f"{value['elapsed_ms']} ms ({value['runtime_pct']:.2f}%)")
    print('Stored cycle:', base + '/cycles/6')
    return slug


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['demo', 'serve', 'init-postgres'], nargs='?', default='demo')
    parser.add_argument('--postgres', action='store_true', help='Prompt for a local PostgreSQL password')
    parser.add_argument('--pg-user', default='postgres')
    parser.add_argument('--pg-port', type=int, default=5432)
    parser.add_argument('--port', type=int, default=8000, help='Local FastAPI port')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.pg_port <= 65535:
        parser.error('Port numbers must be between 1 and 65535.')
    explicit_pg = args.postgres or args.action == 'init-postgres'
    if explicit_pg and 'FIRSTFAIL_DATABASE_URL' in os.environ:
        parser.error('Remove FIRSTFAIL_DATABASE_URL to use interactive PostgreSQL settings.')
    url = pg_url(args.pg_user, args.pg_port) if explicit_pg else None
    if args.action == 'init-postgres':
        import psycopg
        try:
            init_postgres(url)
        except psycopg.Error as exc:
            parser.error(f'{type(exc).__name__}. Check PostgreSQL, credentials and CREATE DATABASE permission.')
        return
    try:
        app = create_app(url)
        if args.action == 'serve':
            print(f'FirstFail docs: http://127.0.0.1:{args.port}/docs')
            uvicorn.run(app, host='127.0.0.1', port=args.port)
        else:
            with TestClient(app) as client:
                username = input('FirstFail username: ')
                password = getpass('FirstFail password: ')
                client.post('/auth/login', json=dict(username=username, password=password)).raise_for_status()
                demo(client)
            print('Demo complete. Start the server separately to use /docs.')
    except (SQLAlchemyError, ValueError, httpx.HTTPError) as exc:
        parser.error(f'{type(exc).__name__}. Check the database settings and the Phase 5 example files.')


if __name__ == '__main__':
    main()
