"""Signed GitHub push deliveries. Persist verified pushes before dispatching a background run."""
import hashlib
import hmac
import json
import re
import secrets
import time

from fastapi import BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import ForeignKey, select, delete
from sqlalchemy.orm import Mapped, mapped_column
from starlette.concurrency import run_in_threadpool

from . import credentials
from .database import Base, transaction, Project
from .schemas import Slug


class Hook(Base):
    __tablename__ = 'ff_hooks'
    slug: Mapped[str] = mapped_column(ForeignKey('ff_projects.slug'), primary_key=True)
    key: Mapped[bytes]
    generation: Mapped[str]
    confirmed: Mapped[bool] = mapped_column(default=False)


class Delivery(Base):
    __tablename__ = 'ff_deliveries'
    uid: Mapped[str] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(index=True)
    generation: Mapped[str]
    revision: Mapped[str]
    state: Mapped[str]
    created: Mapped[int]
    cycle: Mapped[int] = mapped_column(default=0)


def invalidate(db, slug):
    db.execute(delete(Hook).where(Hook.slug == slug))
    db.execute(delete(Delivery).where(Delivery.slug == slug))


def status(db, slug):
    hook = db.get(Hook, slug)
    if not hook:
        return None
    last = db.scalar(select(Delivery).where(Delivery.slug == slug).order_by(Delivery.created.desc()))
    return dict(confirmed=hook.confirmed, state=last.state if last else '',
                revision=last.revision if last else '', cycle=last.cycle if last else 0)


def receive(engine, source, slug, raw, signature, event, app_binding=None):
    with transaction(engine, write=True) as db:
        hook = db.get(Hook, slug, with_for_update=True)
        src = db.get(source, slug)
        if not hook or not src or not src.auto:
            raise HTTPException(404, 'Inactive webhook.')
        if app_binding:
            from .github_app import Binding
            linked = db.get(Binding,slug)
            if hook.key or not linked or (linked.installation,linked.repo_id)!=app_binding:
                raise HTTPException(404)
        else:
            if not hook.key:
                raise HTTPException(403)
            key = credentials.vault().decrypt(hook.key)
            expected = 'sha256=' + hmac.digest(key, raw, 'sha256').hex()
            if not hmac.compare_digest(expected.encode(), signature.encode()):
                raise HTTPException(403, 'Invalid signature.')
        try:
            payload = json.loads(raw)
            if payload['repository']['full_name'].lower() != src.repo.lower():
                raise HTTPException(403, 'Repository mismatch.')
        except (ValueError, TypeError, KeyError, AttributeError):
            raise HTTPException(400, 'Invalid event.')
        hook.confirmed = True
        if event != 'push' or payload.get('deleted'):
            return None
        revision = payload.get('after')
        if not isinstance(revision,str) or not re.fullmatch('[a-f0-9]{40}', revision):
            raise HTTPException(422, 'Invalid revision.')
        # Hash the signed payload, since the delivery header itself is unsigned.
        uid = hashlib.sha256(hook.generation.encode()+raw).hexdigest()
        old = db.get(Delivery, uid)
        if not old:
            from sqlalchemy import func
            recent = db.scalar(select(func.count()).select_from(Delivery).where(
                Delivery.slug == slug, Delivery.created > int(time.time())-3600))
            if recent >= 12:
                raise HTTPException(429, 'Push quota reached. Redeliver next hour.')
        if old:
            # Permit explicit redelivery of a failed or abandoned run.
            if old.state == 'failed' or (not old.cycle and time.time()-old.created > 300):
                old.state, old.created = 'pending', int(time.time())
            else:
                return None
        if not old:
            db.add(Delivery(uid=uid, slug=slug, generation=hook.generation, revision=revision,
                            state='pending', created=int(time.time())))
        return uid


def install(app, engine, current, source):
    @app.post('/projects/{slug}/source/webhook')
    def issue(slug: Slug, user=Depends(current)):
        with transaction(engine, write=True) as db:
            db.get(Project, slug, with_for_update=True)
            src = db.get(source, slug)
            from .github_app import Binding
            if db.get(Binding,slug):
                raise HTTPException(409,'GitHub App manages this webhook.')
            if not src or not src.repo:
                raise HTTPException(409, 'Connect GitHub first.')
            invalidate(db, slug)
            key = secrets.token_urlsafe(32)
            db.add(Hook(slug=slug, key=credentials.vault().encrypt(key.encode()),
                        generation=secrets.token_hex(16)))
            src.auto = True
            return {'secret': key}

    @app.post('/hooks/github/{slug}', status_code=202)
    async def github_event(slug: Slug, request: Request, background: BackgroundTasks):
        raw = await request.body()
        uid = await run_in_threadpool(receive, engine, source, slug, raw,
                                    request.headers.get('x-hub-signature-256',''),
                                    request.headers.get('x-github-event',''))
        if uid:
            dispatch(engine,uid,background)
        return {'accepted': True}


def process(engine, uid):
    from .imports import run, Source
    with transaction(engine, write=True) as db:
        job = db.get(Delivery, uid, with_for_update=True)
        if not job or job.state in ('completed','failed'):
            return
        job.state = 'running'
    try:
        run(engine, job.slug, scheduled=True, delivery=uid)
    except Exception as exc:
        detail = exc.detail if isinstance(exc,HTTPException) else 'Run interrupted. Redeliver from GitHub.'
        with transaction(engine, write=True) as db:
            row = db.get(Delivery, uid, with_for_update=True)
            src = db.get(Source, job.slug)
            if row and src and not row.cycle:
                row.state = 'failed'
                src.error = 'Push '+job.revision[:8]+': '+str(detail)[:240]


def dispatch(engine,uid,background):
    with transaction(engine, write=True) as db:
        row = db.get(Delivery, uid, with_for_update=True)
        if row and row.state == 'pending':
            row.state = 'queued'
            background.add_task(process, engine, uid)
