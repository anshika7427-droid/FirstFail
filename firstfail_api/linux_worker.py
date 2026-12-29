"""Linux-only relay. The sandbox may request public registry objects during setup."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import urllib.error
import urllib.parse

TOOLS = Path.home()/'.local/share/firstfail/tools'
LIMIT = 150_000_000


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(target, remaining):
    prefix, _, path = target.lstrip('/').partition('/')
    hosts = {'pypi':'pypi.org','wheels':'files.pythonhosted.org','npm':'registry.npmjs.org'}
    if not path.isascii() or any(ord(c)<33 or ord(c)==127 for c in path) or prefix not in hosts or not path or len(path)>2000 or '\\' in path or '..' in path.split('/'):
        raise ValueError('Unknown registry')
    headers = {'User-Agent':'FirstFail/1.0'}
    if prefix=='pypi':
        if not path.startswith('simple/'):
            raise ValueError('Invalid index path')
        headers['Accept']='application/vnd.pypi.simple.v1+json'
    elif prefix=='npm' and not path.endswith('.tgz'):
        headers['Accept']='application/vnd.npm.install-v1+json'
    url='https://'+hosts[prefix]+'/'+path
    req=urllib.request.Request(url,headers=headers)
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with client.open(req,timeout=20) as res:
        data=res.read(min(remaining,50000000)+1)
        if len(data)>min(remaining,50000000):
            raise ValueError('Dependency download limit reached')
        return data,res.headers.get('Content-Type','application/octet-stream')


def run():
    with tempfile.TemporaryDirectory() as tmp:
        job=Path(tmp)/'job'
        payload=sys.stdin.buffer.read(32000001)
        if len(payload)>32000000:
            raise ValueError('Job too large')
        job.write_bytes(payload)
        cmd=['systemd-run','--user','--quiet','--scope','-p','MemoryMax=1024M','-p','TasksMax=96',
             '-p','CPUQuota=180%','timeout','-k','3','165','bwrap','--unshare-all','--unshare-user','--die-with-parent',
             '--new-session','--disable-userns','--cap-drop','ALL','--clearenv',
             '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
             '--symlink','usr/lib64','/lib64','--proc','/proc','--dev','/dev','--tmpfs','/tmp',
             '--ro-bind',str(TOOLS),'/tools','--ro-bind',str(job),'/job',
             '--ro-bind',str(Path(__file__).with_name('inside.py')),'/inside.py',
             '--setenv','PATH','/tools/node/package/bin:/usr/bin','--setenv','HOME','/tmp',
             '--setenv','LANG','C.UTF-8','--chdir','/tmp','python3','-I','/inside.py']
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            remaining=LIMIT
            for _ in range(501):
                line=proc.stdout.readline(1600000)
                if not line:
                    raise RuntimeError('Sandbox exited before reporting results.')
                obj=json.loads(line)
                if 'ready' in obj:
                    proc.stdin.write(b'go\n')
                    proc.stdin.flush()
                    proc.stdin.close()
                    result=json.loads(proc.stdout.readline(1600000))
                    print(json.dumps(result['result']))
                    return
                if 'result' in obj:
                    print(json.dumps(obj['result']))
                    return
                try:
                    data,kind=download(obj['get'],remaining)
                    remaining-=len(data)
                    reply={'body':base64.b64encode(data).decode(),'type':kind}
                except (ValueError,OSError,urllib.error.URLError):
                    reply={'error':True}
                proc.stdin.write(json.dumps(reply).encode()+b'\n')
                proc.stdin.flush()
            proc.kill()
            raise RuntimeError('Too many downloads')


if __name__=='__main__':
    run()

