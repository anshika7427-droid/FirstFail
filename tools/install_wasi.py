from pathlib import Path
import hashlib
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1] / 'firstfail_api' / '.local'
URL = 'https://github.com/brettcannon/cpython-wasi-build/releases/download/v3.15.3/python-3.15.3-wasi_sdk-33.zip'
DIGEST = '5c16423350e8ea3fc91d197ba17a3bff79e3ff17e4378c8e47f8f69be277ae09'

if __name__ == '__main__':
    ROOT.mkdir(exist_ok=True)
    target = ROOT / 'python.zip'
    if not target.exists():
        urllib.request.urlretrieve(URL,target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != DIGEST:
        raise SystemExit('Unexpected runtime checksum. Check firstfail_api/.local/python.zip.')
    with zipfile.ZipFile(target) as archive:
        archive.extractall(ROOT / 'wasi')
    print('Python WASI installed.')
