"""Import Python projects and score isolated runs in the existing cycle model."""
import base64
import binascii
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import logging
from threading import Event, Lock, Thread
import zipfile

from fastapi import Depends, HTTPException
import httpx2
from urllib.parse import urlsplit
from pydantic import SecretStr, BaseModel, Field, ValidationError
from sqlalchemy import ForeignKey, JSON, select
from sqlalchemy.orm import Mapped, mapped_column

from . import service, credentials, toolchain, limits, hooks, uploads, github_app
from .accounts import Owner, throttle
from .database import Base, Project, Cycle, transaction
from .schemas import Slug, PlanIn, ResultsIn, Mode

MAX = uploads.MAX
lock = Lock()


class Source(Base):
    __tablename__ = 'ff_sources'
    slug: Mapped[str] = mapped_column(ForeignKey('ff_projects.slug'), primary_key=True)
    archive: Mapped[bytes]
    repo: Mapped[str]
    revision: Mapped[str]
    auto: Mapped[bool]
    mode: Mapped[str]
    last: Mapped[int]
    failures: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str] = mapped_column(default='')


class ImportBody(BaseModel):
    slug: Slug
    token: SecretStr = SecretStr("")
    installation: str = Field(default='',pattern=r'^[1-9][0-9]{0,19}$')
    repo_id: str = Field(default='',pattern=r'^[1-9][0-9]{0,19}$')
    page: int = Field(default=1, ge=1, le=10000)
    ticket: str = Field(default="", max_length=64)
    archive: str = Field(default='', max_length=6700000)
    repo: str = Field(default='', max_length=190)
    auto: bool = False
    mode: Mode = 'any'


class AccessCheck(BaseModel):
    repo: str = Field(min_length=1,max_length=190)
    token: SecretStr


class Watch(BaseModel):
    auto: bool


def reject(message):
    raise HTTPException(422, message)


def repository(value):
    match = re.fullmatch(r'(?:https://github\.com/)?([a-zA-Z0-9_-]{1,39})/([a-zA-Z0-9_.-]{1,100})/?', value.strip())
    if not match or not match[2].removesuffix('.git').strip('.'):
        reject('Enter a GitHub repository as owner/repo.')
    return match[1] + '/' + match[2].removesuffix('.git')


def github(url, token=''):
    headers={'User-Agent':'FirstFail','Accept-Encoding':'identity'}
    if token:
        if not url.startswith('https://api.github.com/'):
            reject('Invalid GitHub API host.')
        headers['Authorization']='Bearer '+token
    try:
        with httpx2.stream('GET', url, follow_redirects=False, timeout=15, trust_env=False,
                           headers=headers) as response:
            if token and response.status_code==302 and '/zipball/' in url:
                location=response.headers.get('location','')
                dest=urlsplit(location)
                if dest.scheme!='https' or dest.netloc!='codeload.github.com':
                    reject('Unexpected GitHub download location.')
                return github(location)
            if response.status_code != 200:
                if response.status_code in (403, 408, 429) or response.status_code >= 500:
                    raise HTTPException(503,'GitHub is unavailable or rate limited. Retrying later.')
                reject(f'GitHub returned {response.status_code}. Check repository permissions, token expiry and rate limits.')
            raw = bytearray()
            for chunk in response.iter_raw():
                raw.extend(chunk)
                if len(raw) > MAX:
                    reject('Repository archive exceeds 15 MB.')
            return bytes(raw)
    except httpx2.HTTPError:
        raise HTTPException(503,'Cannot reach GitHub. Try again later.')


def latest(repo,token=""):
    url=f'https://api.github.com/repos/{repo}/commits/HEAD'
    data = json.loads(github(url,token) if token else github(url))
    sha = data.get('sha', '')
    if not re.fullmatch('[a-f0-9]{40}', sha):
        reject('Unable to resolve the default branch.')
    return sha


def unpack(raw, root):
    if len(raw) > MAX:
        reject('ZIP exceeds 15 MB.')
    try:
        with zipfile.ZipFile(BytesIO(raw)) as z:
            entries = z.infolist()
            if any(e.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                   or (e.external_attr >> 16) & 0o170000 == 0o120000
                   or e.flag_bits & 1 for e in entries):
                reject('Only unencrypted, regular ZIP entries using store or deflate are supported.')
            if len(entries) > 2000 or sum(e.file_size for e in entries) > 40000000:
                reject('ZIP exceeds 2,000 entries or 40 MB expanded.')
            files = []
            for e in entries:
                parts = e.filename.split('/')
                if '..' in parts or '\\' in e.filename or e.filename.startswith('/') or ':' in e.filename:
                    reject('Unsafe ZIP path.')
                if e.is_dir() or any(p.startswith('.') or p in ('venv','node_modules','__pycache__') for p in parts):
                    continue
                if not e.filename.endswith(('.py','.txt','.json','.csv','.toml','.yaml','.yml','.js','.cjs','.mjs','.ts','.cts','.mts','.tsx','.jsx','.css','.html','.svg','.md')):
                    continue
                if len(e.filename)>190 or any(not re.fullmatch(r'[a-zA-Z0-9_ -][a-zA-Z0-9_. -]*', p)
                        or p.endswith((' ','.')) or re.fullmatch(r'(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])', p.split('.')[0].strip())
                        for p in parts):
                    reject('Unsupported file name in ZIP.')
                files.append((e,parts))
            if not files:
                reject('No supported files in ZIP.')
            strip = int(all(len(parts)>1 and parts[0]==files[0][1][0] for _,parts in files)
                        and files[0][1][0] not in ('src','tests','test'))
            for entry, parts in files:
                path = root.joinpath(*parts[strip:])
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as out, z.open(entry) as src:
                    while block := src.read(65536):
                        out.write(block)
    except (zipfile.BadZipFile, RuntimeError, OSError, ValueError):
        reject('Invalid, encrypted or duplicate ZIP entries.')


def guest(root, order=None):
    if limits.hosted():
        raise HTTPException(503,'Hosted execution requires the separate runner.')
    try:
        proc = subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('isolated.py')), str(root)],
                              input=json.dumps(order), capture_output=True, text=True, timeout=90, check=True)
        value = json.loads(proc.stdout)
    except (ValueError, OSError, subprocess.SubprocessError):
        reject('Isolated runner unavailable or timed out. Check the WASI installation.')
    if isinstance(value, dict):
        reject(str(value.get('error','Runner failed'))[-900:].replace(chr(0),''))
    if not isinstance(value, list) or len(value)>500 or any(not isinstance(x,str) for x in value) and order is None:
        reject('Invalid test output.')
    return value


def run(engine, slug, body=None, scheduled=False, creator=None, delivery=None, staged=None, app_user=None):
    if not lock.acquire(timeout=25 if delivery else 0):
        raise HTTPException(409,'Import runner busy. Try again shortly.')
    try:
        with transaction(engine) as db:
            source = db.get(Source, slug)
            if scheduled and (not source or not source.auto):
                return
            if delivery:
                job = db.get(hooks.Delivery, delivery)
                hook = db.get(hooks.Hook, slug)
                if not job or job.cycle or not hook or job.generation != hook.generation:
                    return
            if scheduled and not delivery and db.get(hooks.Hook,slug):
                return
            binding = db.get(github_app.Binding,slug)
            saved = db.get(credentials.Credential,slug)
            if body:
                token=body.token.get_secret_value().strip()
                if token and (not body.repo or not re.fullmatch('[A-Za-z0-9_]{20,255}',token)):
                    reject('Provide a valid GitHub access token for a repository.')
                if sum(map(bool,(body.repo,body.archive,staged))) != 1:
                    reject('Choose one ZIP or GitHub repository.')
                repo = repository(body.repo) if body.repo else ''
                mode, auto = body.mode, bool(repo and body.auto)
                try:
                    raw = staged or base64.b64decode(body.archive, validate=True)
                except (binascii.Error, ValueError):
                    reject('Invalid ZIP encoding.')
            else:
                if not source:
                    reject('No source linked.')
                token=credentials.read(saved,source.repo)
                repo, raw, mode, auto = source.repo, source.archive, source.mode, source.auto
            previous = source.revision if source else ''
        if body and body.installation:
            if not app_user or not body.repo_id or not repo or token:
                reject('Choose a repository from GitHub.')
            token = github_app.resolve(engine,app_user,body)
            auto = True
        elif not body and binding:
            token = github_app.token_for(engine,binding,repo)
        limits.check_runner()
        revision = job.revision if delivery else latest(repo,token) if token else latest(repo) if repo else ''
        if scheduled and not delivery and previous == revision:
            if source.error:
                with transaction(engine, write=True) as db:
                    db.get(Source,slug).error = ''
            return
        if repo:
            raw = (github(f'https://api.github.com/repos/{repo}/zipball/{revision}',token) if token
                   else github(f'https://codeload.github.com/{repo}/zip/{revision}'))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            unpack(raw, root)
            manifest = toolchain.manifest(root)
            names = manifest or guest(root)
            with transaction(engine) as db:
                last = db.scalar(select(Cycle).where(Cycle.project==slug).order_by(Cycle.number.desc()).limit(1))
                if last and last.status == 'planned':
                    reject('Finish or cancel the open cycle before importing.')
                number = last.number+1 if last else 1
                try:
                    plan = PlanIn(cycle=number,tests=names,mode=mode)
                except ValidationError:
                    reject('Expected 1–500 unique test names of at most 240 characters.')
                order = [t['name'] for t in service.build_queue(db,slug,plan)]
            rows = toolchain.execute(root,order) if manifest else guest(root, order)
            if any(not isinstance(row,dict) for row in rows):
                reject('Invalid runner data.')
            messages = [str(row.pop('message',''))[-900:].replace(chr(0),'') for row in rows]
            try:
                batch = ResultsIn(results=rows)
            except ValidationError:
                reject('Invalid execution data.')
            if [r.name for r in batch.results] != order:
                reject('Test discovery changed during execution.')
        with transaction(engine,write=True) as db:
            if creator:
                if db.get(Project,slug):
                    raise HTTPException(409,'Project already exists.')
                limits.project_slot(db,creator)
                db.add(Project(slug=slug))
                db.flush()
                db.add(Owner(slug=slug,username=creator))
            service.project(db,slug,lock=True)
            if delivery:
                job = db.get(hooks.Delivery, delivery, with_for_update=True)
                current = db.get(Source, slug)
                if not job or job.cycle or not current or not current.auto or current.repo != repo:
                    return
                job.state, job.cycle = 'completed', number
            if not body and not db.get(Source,slug):
                raise HTTPException(409,'Source disconnected.')
            if db.get(Cycle,(slug,number)):
                raise HTTPException(409,'Cycle changed during execution. Retry.')
            service.plan(db,slug,plan)
            service.complete(db,slug,number,batch)
            source = db.get(Source,slug)
            if body:
                hooks.invalidate(db, slug)
                old = db.get(github_app.Binding,slug)
                if old:
                    db.delete(old)
                    db.flush()
            if source is None:
                source = Source(slug=slug)
                db.add(source)
            if not repo and body:
                with db.no_autoflush:
                    uploads.capacity(db, len(raw), Source, slug)
            source.repo,source.revision,source.archive = repo,revision,raw if not repo else b''
            source.mode,source.last,source.error = mode,number,''
            source.failures = {r.name:m for r,m in zip(batch.results,messages) if r.verdict}
            if body:
                source.auto = auto
                if body.installation:
                    github_app.bind(db,slug,app_user,body)
                    if saved:
                        db.delete(db.get(credentials.Credential,slug))
                elif token:
                    db.merge(credentials.Credential(slug=slug,ciphertext=credentials.seal(slug,repo,token)))
                elif saved:
                    db.delete(db.get(credentials.Credential,slug))
        return {'cycle':number}
    finally:
        lock.release()


def monitor(engine):
    stop = Event()
    def poll():
        while not stop.wait(300):
            try:
                hooks.drain(engine)
                with transaction(engine) as db:
                    slugs = db.scalars(select(Source.slug).where(Source.auto.is_(True))).all()
            except Exception:
                logging.warning('Source monitor database unavailable. Retrying next interval.')
                continue
            for slug in slugs:
                if stop.is_set():
                    return
                try:
                    run(engine,slug,scheduled=True)
                except Exception as exc:
                    try:
                        with transaction(engine,write=True) as db:
                            source = db.get(Source,slug)
                            if source:
                                source.error = exc.detail if isinstance(exc,HTTPException) else 'Sync failed. Retry manually.'
                    except Exception:
                        logging.warning('Unable to record sync status.')
    Thread(target=poll,daemon=True).start()
    return stop


def install(app, engine, current):
    github_app.install(app,engine,current,Source)
    uploads.install(app,engine,current,Source)
    hooks.install(app,engine,current,Source)
    path = '/projects/{slug}/source'

    @app.post('/github/verify')
    def verify(body: AccessCheck, user=Depends(current)):
        throttle(engine,"verify",user,6)
        repo = repository(body.repo)
        token = body.token.get_secret_value().strip()
        if not re.fullmatch('[A-Za-z0-9_]{20,255}',token):
            reject('Provide a read-only GitHub token.')
        if not lock.acquire(blocking=False):
            raise HTTPException(409,'Runner busy. Try again shortly.')
        try:
            metadata = json.loads(github(f'https://api.github.com/repos/{repo}',token))
            if metadata.get('private') is not True or metadata.get('visibility') != 'private':
                reject('GitHub did not identify this repository as private.')
            if metadata.get('full_name','').lower()!=repo.lower():
                reject('GitHub returned an unexpected repository.')
            revision = latest(repo,token)
            raw = github(f'https://api.github.com/repos/{repo}/zipball/{revision}',token)
            if not zipfile.is_zipfile(BytesIO(raw)):
                reject('GitHub did not return a valid ZIP.')
            return {'repo':repo,'revision':revision,'private':True}
        finally:
            lock.release()

    @app.get(path)
    def info(slug: Slug, user=Depends(current)):
        with transaction(engine) as db:
            s = db.get(Source,slug)
            return None if not s else dict(managed=bool(db.get(github_app.Binding,slug)),webhook=hooks.status(db,slug),authenticated=bool(db.get(credentials.Credential,slug)),repo=s.repo, revision=s.revision, auto=s.auto,
                cycle=s.last, failures=s.failures,error=s.error)

    @app.post('/imports')
    def create(body: ImportBody, user=Depends(current)):
        creator = user
        with transaction(engine) as db:
            if db.get(Project,body.slug):
                creator = None
                owner = db.get(Owner,body.slug)
                if not owner or owner.username!=user:
                    raise HTTPException(409,'Choose a different project name.')
            else:
                limits.project_slot(db,user)
        staged = uploads.consume(engine,user,body.ticket) if body.ticket else None
        return run(engine,body.slug,body,creator=creator,staged=staged,app_user=user)

    @app.post(path+'/disconnect')
    def disconnect(slug: Slug, user=Depends(current)):
        with lock, transaction(engine,write=True) as db:
            db.get(Project,slug,with_for_update=True)
            hooks.invalidate(db,slug)
            for model in (github_app.Binding,credentials.Credential,Source):
                row=db.get(model,slug)
                if row:
                    db.delete(row)
        return {'ok':True}

    @app.post(path+'/run')
    def rerun(slug: Slug, user=Depends(current)):
        return run(engine,slug)

    @app.post(path+'/sync')
    def sync(slug: Slug, user=Depends(current)):
        throttle(engine,"sync",user,12)
        return run(engine,slug,scheduled=True)

    @app.post(path+'/watch')
    def watch(slug: Slug, body: Watch, user=Depends(current)):
        with transaction(engine,write=True) as db:
            s = db.get(Source,slug)
            if not s or not s.repo:
                reject('Connect GitHub first.')
            s.auto = body.auto
            if not body.auto and not db.get(github_app.Binding,slug):
                hooks.invalidate(db,slug)
        return {'auto':body.auto}
