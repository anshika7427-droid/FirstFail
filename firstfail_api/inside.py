"""Trusted entry point inside disposable, network-isolated Linux namespace."""
import base64
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import re

BASE='http://127.0.0.1:8123'
WORK=Path('/tmp/work')


class Registry(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        prefix='/npm' if self.server.server_port==8124 else ''
        print(json.dumps({'get':prefix+self.path}),flush=True)
        reply=json.loads(input())
        if 'error' in reply:
            self.send_error(404)
            return
        data=base64.b64decode(reply['body'])
        if 'json' in reply['type']:
            data=data.replace(b'https://files.pythonhosted.org/',(BASE+'/wheels/').encode())
            data=data.replace(b'https://registry.npmjs.org/',b'http://127.0.0.1:8124/')
        self.send_response(200)
        self.send_header('Content-Type',reply['type'])
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def invoke(cmd, cwd, env):
    with open('/tmp/command.log','w+b') as log:
        result=subprocess.run(cmd,cwd=cwd,stdin=subprocess.DEVNULL,stdout=log,stderr=log,env=env,timeout=100)
        log.seek(max(0,log.tell()-1100))
        return result.returncode,log.read().decode(errors='replace')


def install(cmd,port,cwd,env):
    with http.server.HTTPServer(('127.0.0.1',port),Registry) as proxy:
        threading.Thread(target=proxy.serve_forever,daemon=True).start()
        try:
            status,msg=invoke(cmd,cwd,env)
            if status:
                raise ValueError('Dependency setup failed: '+msg)
        finally:
            proxy.shutdown()


def run():
    job=json.loads(Path('/job').read_bytes())
    env=dict(os.environ)
    WORK.mkdir()
    for path,data in job['files'].items():
        file=WORK/path
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(base64.b64decode(data))
    tests=job['order']
    py=any(t.endswith('.py') for t in tests)
    js=any(not t.endswith('.py') for t in tests)
    if py:
        req=WORK/'requirements.txt'
        packages=['pytest']
        if req.exists():
            for line in req.read_text().splitlines():
                spec=line.partition('#')[0].strip()
                if spec:
                    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._,+!~<>=*\[\] -]*',spec):
                        raise ValueError('Only public PyPI requirement specifiers are accepted.')
                    packages.append(spec)
        install(['python3','-m','pip','install','--no-cache-dir','--disable-pip-version-check',
                 '--index-url',BASE+'/pypi/simple/','--trusted-host','127.0.0.1','--only-binary=:all:',
                 '--target','/tmp/site',*packages],8123,'/tmp',dict(env,PYTHONPATH='/tools/pip.whl'))
        env['PYTHONPATH']='/tmp/site:/tmp/work:/tmp/work/src'
    if js and (WORK/'package.json').exists():
        npm=['node','/tools/npm/package/bin/npm-cli.js']
        method='ci' if (WORK/'package-lock.json').exists() else 'install'
        install(npm+[method,'--registry=http://127.0.0.1:8124/','--ignore-scripts','--no-fund',
                     '--no-audit','--fetch-retries=0','--no-update-notifier'],8124,WORK,env)
    print(json.dumps({'ready':True}),flush=True)
    if input()!='go':
        raise ValueError('Relay shutdown failed')
    rows=[]
    for name in tests:
        start=time.monotonic()
        if name.endswith('.py'):
            cmd=['python3','-m','pytest','-q','--tb=short','--',name]
        elif (WORK/'node_modules/.bin/vitest').exists():
            cmd=['node_modules/.bin/vitest','run',name]
        elif (WORK/'node_modules/.bin/jest').exists():
            cmd=['node_modules/.bin/jest','--runInBand','--runTestsByPath',name]
        else:
            cmd=['node','--test','./'+name]
        status,msg=invoke(cmd,WORK,env)
        rows.append({'name':name,'verdict':int(status!=0),'duration_ms':max(1,round((time.monotonic()-start)*1000)),
                     'message':msg[-500:] if status else ''})
    return rows


try:
    result=run()
except Exception as exc:
    result={'error':str(exc)[-1100:]}
print(json.dumps({'result':result}),flush=True)
