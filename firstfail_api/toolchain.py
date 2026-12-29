"""Launch the same isolated runner from Windows or Linux."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from fastapi import HTTPException
from threading import Timer
from . import limits

ROOT = Path(__file__).resolve().parents[1]


def manifest(root):
    files = sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())
    js = [p for p in files if re.search(r'(?:^|/)(?:test[s]?/.*|__tests__/.*|test|.*\.(?:test|spec))\.[cm]?[jt]sx?$',p)]
    py = [p for p in files if re.search(r'(?:^|/)(?:test[^/]*|[^/]+_test)\.py$',p)]
    if not limits.hosted() and not js and 'requirements.txt' not in files and not any(b'pytest' in (root/p).read_bytes() for p in py):
        return None
    if not js and not py:
        raise HTTPException(422,'No test files found.')
    return js+py


def remote(payload):
    host, directory = limits.runner_target()
    cmd = ['/usr/bin/ssh','-F','/dev/null','-T','-o','BatchMode=yes',
           '-o','StrictHostKeyChecking=yes','-o','IdentitiesOnly=yes',
           '-o','ForwardAgent=no','-o','ClearAllForwardings=yes',
           '-o','GlobalKnownHostsFile=/dev/null','-o','ConnectTimeout=10',
           '-o','UserKnownHostsFile='+str(directory/'runner_hosts'),
           '-i',str(directory/'runner_key'),'ffrunner@'+host,'firstfail-job']
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin'}) as proc:
        deadline = Timer(195,proc.kill)
        deadline.start()
        try:
            proc.stdin.write(payload)
            proc.stdin.close()
            output=proc.stdout.read(1600001)
            if len(output)>1600000 or proc.wait()!=0:
                raise ValueError('Worker failed')
            return json.loads(output)
        finally:
            deadline.cancel()
            if proc.poll() is None:
                proc.kill()


def execute(root,order):
    if os.getenv('FIRSTFAIL_VERCEL'):
        from .cloud_runner import execute_cloud
        return execute_cloud(root,order)
    files = {p.relative_to(root).as_posix():base64.b64encode(p.read_bytes()).decode()
             for p in root.rglob('*') if p.is_file()}
    cmd = [sys.executable,'-I','firstfail_api/linux_worker.py']
    if os.name=='nt':
        cmd = ['wsl.exe','-d','Ubuntu','--exec','python3','-I','firstfail_api/linux_worker.py']
    try:
        payload = json.dumps(dict(files=files,order=order)).encode()
        if limits.hosted():
            rows=remote(payload)
        else:
            proc = subprocess.run(cmd,cwd=ROOT,input=payload,capture_output=True,timeout=185,check=True)
            rows = json.loads(proc.stdout)
    except (subprocess.SubprocessError,OSError,ValueError):
        raise HTTPException(503,'Linux runner unavailable or timed out. Check the worker installation.')
    if isinstance(rows,dict):
        raise HTTPException(422,str(rows.get('error','Setup failed'))[-1100:])
    if not isinstance(rows,list) or len(rows)!=len(order):
        raise HTTPException(422,'Incomplete runner result.')
    return rows
