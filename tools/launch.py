"""Local PostgreSQL and FirstFail in one process group."""
from pathlib import Path
import os
import secrets
import shutil
import subprocess
import sys

import threading
import time
import psycopg
import uvicorn
from sqlalchemy import URL
from firstfail_api.main import create_app
from tools import gateway

home = Path(__file__).resolve().parents[1] / 'firstfail_api' / '.local'
data = home / 'pgdata'
key = home / 'pg.secret'
port = 55432


def postgres():
    home.mkdir(parents=True, exist_ok=True)
    binary = shutil.which('pg_ctl')
    folder = Path(binary).parent if binary else Path(r'C:\Program Files\PostgreSQL\19\bin')
    ctl = [folder / 'pg_ctl', '-D', data]
    if 'stop' in sys.argv:
        subprocess.run(ctl + ['stop', '-m', 'fast'], check=True)
        sys.exit()
    if not data.exists():
        if not key.exists():
            key.write_text(secrets.token_urlsafe(36), encoding='ascii')
        subprocess.run([folder / 'initdb', '-D', data, '-U', 'ff_admin', '-A',
                        'scram-sha-256', '--pwfile', key, '-E', 'UTF8', '--locale=C'], check=True)
    secret = key.read_text(encoding='ascii').strip()
    if subprocess.run(ctl + ['status'], stdout=subprocess.DEVNULL).returncode:
        subprocess.run(ctl + ['-l', home / 'postgres.log', '-o',
                              f'-p {port} -h 127.0.0.1', '-w', 'start'], check=True)
    params = dict(host='127.0.0.1', port=port, user='ff_admin', password=secret)
    with psycopg.connect(**params, dbname='postgres', autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_database WHERE datname='firstfail'").fetchone():
            db.execute('CREATE DATABASE firstfail')
    app_key = home / 'app.secret'
    if not app_key.exists():
        app_key.write_text(secrets.token_urlsafe(36), encoding='ascii')
    password = app_key.read_text(encoding='ascii').strip()
    with psycopg.connect(**params, dbname='firstfail', autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='ff_app'").fetchone():
            db.execute(psycopg.sql.SQL('CREATE ROLE ff_app LOGIN PASSWORD {}').format(
                psycopg.sql.Literal(password)))
        db.execute('GRANT CREATE, USAGE ON SCHEMA public TO ff_app')
    return URL.create('postgresql+psycopg', username='ff_app', password=password,
                      host='127.0.0.1', port=port, database='firstfail')


if __name__ == '__main__':
    if os.getenv('FIRSTFAIL_ORIGIN'):
        from firstfail_api.credentials import vault
        if not os.getenv('FIRSTFAIL_DATABASE_URL','').startswith(('postgresql://','postgresql+psycopg://')):
            sys.exit('Hosted deployments require PostgreSQL.')
        vault()
        from firstfail_api.limits import runner_target
        runner_target()
    url = os.environ.get('FIRSTFAIL_DATABASE_URL') or postgres()
    if sys.argv[1:2] == ['assign']:
        from firstfail_api.accounts import Account, Owner
        from firstfail_api.database import Project, engine_for, transaction
        _, _, project, user = sys.argv
        with transaction(engine_for(url), write=True) as db:
            if not db.get(Project, project) or not db.get(Account, user) or db.get(Owner, project):
                sys.exit('Provide an unassigned project and an existing username.')
            db.add(Owner(slug=project, username=user))
        sys.exit()
    backend = create_app(url)
    server = uvicorn.Server(uvicorn.Config(backend, host='127.0.0.1', port=8000))
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        while not server.started:
            if not worker.is_alive():
                sys.exit('API failed to start. Check port 8000 and PostgreSQL.')
            time.sleep(.1)
        uvicorn.run(gateway.create_app(), host='127.0.0.1', port=5173)
    finally:
        server.should_exit = True
        worker.join(timeout=5)
