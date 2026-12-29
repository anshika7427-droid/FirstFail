"""Run uploaded code only in a new disposable Vercel Sandbox."""
import asyncio
import io
import logging
import re
import tarfile
import time
from fastapi import HTTPException


def execute_cloud(root, order):
    try:
        return asyncio.run(asyncio.wait_for(run(root, order), timeout=175))
    except HTTPException:
        raise
    except Exception as exc:
        logging.error("Sandbox failed: %s", type(exc).__name__)
        raise HTTPException(503, "Sandbox unavailable, timed out or free usage exhausted.") from None


async def run(root, order):
    from vercel.sandbox import create_sandbox, NetworkPolicy
    packages = ['pytest']
    python = any(t.endswith('.py') for t in order)
    for filename in ('requirements.txt', 'requirements-dev.txt', 'requirements-test.txt'):
        req = root / filename
        if not python or not req.is_file():
            continue
        for line in req.read_text(errors='replace').splitlines():
            spec = line.partition('#')[0].strip()
            if spec in ('-r requirements.txt', '--requirement requirements.txt'):
                continue
            if spec:
                if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._,+!~<>=*\[\] -]*', spec):
                    raise HTTPException(422, 'Only public Python wheel requirements are supported.')
                packages.append(spec)
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w:gz') as archive:
        archive.add(root, arcname='work')
    policy = NetworkPolicy.custom(allow={host: [] for host in
        ['registry.npmjs.org', 'pypi.org', 'files.pythonhosted.org']})
    async with create_sandbox(execution_time_limit=180, network_policy=policy) as box:
        await box.fs.write_bytes('/tmp/upload.tar.gz', data.getvalue())
        async def command(script, args=(), setup=False):
            # Keep project paths out of shell syntax and bound returned logs.
            result = await box.run_command('bash', ['-c',
                'set -o pipefail; ( ' + script + ' ) 2>&1 | tail -c 900', 'firstfail', *args],
                capture_output=True, kill_after=65 if setup else 25)
            message = (result.stdout or b'').decode(errors='replace')
            if setup and result.returncode:
                raise HTTPException(422, 'Setup failed. ' + message)
            return result.returncode, message

        await command('cd /tmp && tar xzf upload.tar.gz', setup=True)
        if python:
            await command('python3 -m pip install --disable-pip-version-check --only-binary=:all: '
                          '--target /tmp/deps "$@"', packages, setup=True)
        if any(not t.endswith('.py') for t in order) and (root/'package.json').is_file():
            method = 'ci' if (root/'package-lock.json').is_file() else 'install'
            await command('cd /tmp/work && npm '+method+
                          ' --ignore-scripts --no-audit --no-fund --fetch-retries=0', setup=True)
        await box.update_network_policy(NetworkPolicy.deny_all())
        rows = []
        for name in order:
            start = time.monotonic()
            test = ('PYTHONPATH=/tmp/deps:.:src python3 -m pytest -q --disable-warnings --tb=short -- "$1"'
                    if name.endswith('.py') else
                    'if [ -x node_modules/.bin/vitest ]; then node_modules/.bin/vitest run "$1"; '
                    'elif [ -x node_modules/.bin/jest ]; then node_modules/.bin/jest --runInBand '
                    '--runTestsByPath "$1"; else node --test "$1"; fi')
            status, output = await command('cd /tmp/work && '+test, ['./'+name])
            rows.append(dict(name=name, verdict=int(status!=0), message=output if status else '',
                             duration_ms=max(1,round((time.monotonic()-start)*1000))))
        return rows
