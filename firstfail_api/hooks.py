"""Signed GitHub push deliveries. Persist verified pushes before dispatching a background run."""
import hashlib
import hmac
import json
import re
import secrets
import time

from fastapi import BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import ForeignKey, select, delete, func, or_, BigInteger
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


class Lease(Base):
    # Separate table so deployed databases need no alteration to existing deliveries.
    __tablename__ = 'ff_delivery_leases'
    uid: Mapped[str] = mapped_column(ForeignKey('ff_deliveries.uid', ondelete='CASCADE'), primary_key=True)
    until: Mapped[int]
    attempts: Mapped[int]
    received: Mapped[int] = mapped_column(BigInteger, default=time.time_ns)


def invalidate(db, slug):
    db.execute(delete(Hook).where(Hook.slug == slug))
    db.execute(delete(Delivery).where(Delivery.slug == slug))


def status(db, slug):
    hook = db.get(Hook, slug)
    if not hook:
        return None
    last = db.scalar(select(Delivery).outerjoin(Lease).where(Delivery.slug == slug).order_by(
        Delivery.created.desc(), Lease.received.desc().nulls_last()).limit(1))
    waiting = db.scalar(select(func.count()).select_from(Delivery).where(
        Delivery.slug == slug, Delivery.cycle == 0, Delivery.state != 'failed'))
    return dict(waiting=waiting, confirmed=hook.confirmed, state=last.state if last else '',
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
        if old:
            # Permit explicit redelivery of a failed or abandoned run.
            if old.state == 'failed':
                old.state = 'pending'
                db.execute(delete(Lease).where(Lease.uid == uid))
            else:
                return None
        if not old:
            db.add(Delivery(uid=uid, slug=slug, generation=hook.generation, revision=revision,
                            state='pending', created=int(time.time())))
        db.flush()
        db.add(Lease(uid=uid, until=0, attempts=0))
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

    @app.get('/hooks/recover')
    def recover(background: BackgroundTasks):
        # A wake-up can only claim due, previously authenticated deliveries.
        background.add_task(drain, engine)
        return {'ok': True}


def claim(engine, slug=None):
    from .imports import Source
    now = int(time.time())
    with transaction(engine, write=True) as db:
        # Lock the project hook before examining the queue. Other instances
        # skip that lock and can work on unrelated projects.
        due = select(Delivery.slug).outerjoin(Lease).where(
            Delivery.cycle == 0, Delivery.state != 'failed',
            or_(Lease.until.is_(None), Lease.until <= now))
        busy = select(Delivery.slug).join(Lease).where(
            Delivery.state == 'running', Lease.until > now)
        query = select(Hook).join(Source, Source.slug == Hook.slug).where(
            Source.auto.is_(True), Hook.slug.in_(due), Hook.slug.not_in(busy))
        if slug:
            query = query.where(Hook.slug == slug)
        hook = db.scalar(query.order_by(Hook.slug).limit(1).with_for_update(of=Hook, skip_locked=True))
        if not hook or db.scalar(busy.where(Delivery.slug == hook.slug).limit(1)):
            return None
        job = db.scalar(select(Delivery).outerjoin(Lease).where(
            Delivery.slug == hook.slug, Delivery.generation == hook.generation,
            Delivery.cycle == 0, Delivery.state != 'failed',
            or_(Lease.until.is_(None), Lease.until <= now)
        ).order_by(Delivery.created, Lease.received.asc().nulls_first(), Delivery.uid).limit(1).with_for_update(of=Delivery))
        if not job:
            return None
        lease = db.get(Lease, job.uid)
        if not lease:
            lease = Lease(uid=job.uid, attempts=0)
            db.add(lease)
        lease.until = now + 300
        lease.attempts += 1
        job.state = 'running'
        return job.uid, job.slug, lease.attempts


def drain(engine, slug=None):
    from .imports import run, Source
    deadline = time.monotonic() + 155
    while time.monotonic() < deadline:
        item = claim(engine, slug)
        if not item:
            return
        uid, project, attempt = item
        try:
            run(engine, project, scheduled=True, delivery=uid)
            detail = 'Project paused or changed.'
            permanent = False
        except Exception as exc:
            detail = exc.detail if isinstance(exc, HTTPException) else 'Runner interrupted.'
            permanent = isinstance(exc, HTTPException) and exc.status_code in (400, 413, 422) and 'open cycle' not in str(detail)
        with transaction(engine, write=True) as db:
            row = db.get(Delivery, uid, with_for_update=True)
            lease = db.get(Lease, uid)
            if not row or not lease or lease.attempts != attempt:
                continue
            if row.cycle:
                lease.until = 0
                continue
            row.state = 'failed' if permanent else 'retrying'
            lease.until = int(time.time()) + min(3600, 15 * 2**min(attempt, 8))
            src = db.get(Source, project)
            if src:
                src.error = 'Push '+row.revision[:8]+': '+str(detail)[:240]


def process(engine, uid):
    with transaction(engine) as db:
        job = db.get(Delivery, uid)
        if not job:
            return
    drain(engine, job.slug)


def dispatch(engine, uid, background):
    background.add_task(process, engine, uid)
