"""Provision FirstFail's x86_64 or ARM64 Linux runner under the current user."""
import platform
import base64, hashlib, json, tarfile, urllib.request, tempfile, shutil
from pathlib import Path

tools = Path.home()/'.local/share/firstfail/tools'
tools.mkdir(exist_ok=True, parents=True)

def metadata(url):
    with urllib.request.urlopen(url,timeout=60) as r:
        return json.load(r)

arch = {'x86_64':'x64','aarch64':'arm64','arm64':'arm64'}.get(platform.machine().lower())
if not arch or platform.system()!='Linux':
    raise SystemExit('Requires x86-64 or ARM64 Linux')
for package,version,folder in [('node-linux-'+arch,'24.14.0','node'),('npm','11.11.0','npm')]:
    dist=metadata('https://registry.npmjs.org/'+package+'/'+version)['dist']
    with tempfile.TemporaryFile() as f:
        with urllib.request.urlopen(dist['tarball'],timeout=120) as r:
            shutil.copyfileobj(r,f)
        f.seek(0)
        digest=base64.b64encode(hashlib.file_digest(f,'sha512').digest()).decode()
        if 'sha512-'+digest!=dist['integrity']:
            raise RuntimeError('Tool checksum mismatch')
        f.seek(0)
        with tarfile.open(fileobj=f,mode='r:gz') as tar:
            tar.extractall(tools/folder,filter='data')
wheel=next(x for x in metadata('https://pypi.org/pypi/pip/26.0.1/json')['urls'] if x['filename'].endswith('.whl'))
data=urllib.request.urlopen(wheel['url'],timeout=60).read()
if hashlib.sha256(data).hexdigest()!=wheel['digests']['sha256']:
    raise RuntimeError('Pip checksum mismatch')
(tools/'pip.whl').write_bytes(data)
print('Runner tools installed',tools)
