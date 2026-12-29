"""Local accounts. Only digests of browser session tokens are stored."""
import hashlib
import os
import secrets
import time
from threading import Lock, BoundedSemaphore

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, delete, String, select
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base, transaction


class Account(Base):
    __tablename__ = 'ff_accounts'
    username: Mapped[str] = mapped_column(String(40), primary_key=True)
    salt: Mapped[str]
    digest: Mapped[str]


class Login(Base):
    __tablename__ = 'ff_sessions'
    digest: Mapped[str] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'))
    expires: Mapped[int]


class Owner(Base):
    __tablename__ = 'ff_owners'
    slug: Mapped[str] = mapped_column(ForeignKey('ff_projects.slug'), primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'), index=True)


class Throttle(Base):
    __tablename__ = 'ff_throttle'
    bucket: Mapped[str] = mapped_column(primary_key=True)
    minute: Mapped[int] = mapped_column(index=True)
    count: Mapped[int]


def throttle(engine, scope, key, cap):
    if not os.getenv('FIRSTFAIL_VERCEL'):
        return
    from sqlalchemy.dialects.postgresql import insert
    minute = int(time.time()//60)
    bucket = hashlib.sha256(f'{scope}:{minute}:{key}'.encode()).hexdigest()
    with transaction(engine,write=True) as db:
        db.execute(delete(Throttle).where(Throttle.minute < minute-1))
        stmt = insert(Throttle).values(bucket=bucket,minute=minute,count=1)
        attempts = db.scalar(stmt.on_conflict_do_update(
            index_elements=[Throttle.bucket],set_={'count':Throttle.count+1}).returning(Throttle.count))
    if attempts>cap:
        raise HTTPException(429,'Too many requests. Try again in a minute.')


class Credentials(BaseModel):
    username: str = Field(pattern=r'^[a-zA-Z0-9_-]{3,40}$')
    password: str = Field(min_length=12, max_length=256)


def token_id(request):
    return hashlib.sha256(request.cookies.get('ff_session', '').encode()).hexdigest()


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768,
                          r=8, p=3, maxmem=67108864).hex()


def install(app, engine):
    lock = Lock()
    attempts = []
    capacity = BoundedSemaphore(3)

    def current(request: Request):
        with transaction(engine) as db:
            session = db.get(Login, token_id(request))
            if not session or session.expires <= time.time():
                raise HTTPException(401, 'Please log in again.')
            slug = request.path_params.get('slug')
            if slug:
                owner = db.get(Owner, slug)
                if not owner or owner.username != session.username:
                    raise HTTPException(404, 'Project not found.')
            return session.username

    @app.get('/auth/me')
    def me(request: Request):
        return {'username': current(request)}

    @app.post('/auth/logout')
    def logout(request: Request, response: Response):
        with transaction(engine, write=True) as db:
            db.execute(delete(Login).where(Login.digest == token_id(request)))
        response.delete_cookie('ff_session', httponly=True, secure=bool(os.getenv('FIRSTFAIL_ORIGIN')), samesite='strict')
        return {'ok': True}

    @app.post('/auth/login')
    @app.post('/auth/signup')
    def authenticate(body: Credentials, request: Request, response: Response):
        user = body.username.lower()
        now = int(time.time())
        ip = request.headers.get('x-vercel-forwarded-for') or request.headers.get('x-forwarded-for','')
        throttle(engine,'auth-ip',ip.split(',')[0].strip(),30)
        throttle(engine,'auth-user',user,10)
        with lock:
            attempts[:] = [(name,t) for name,t in attempts if t > now - 60]
            if len(attempts) >= 180 or sum(name==user for name,_ in attempts)>=10:
                raise HTTPException(429, 'Too many attempts. Try again in a minute.')
            attempts.append((user,now))
        with transaction(engine, write=True) as db:
            account = db.get(Account, user)
            salt = account.salt if account else secrets.token_hex(16)
            if not capacity.acquire(blocking=False):
                raise HTTPException(429, 'Login service busy. Retry shortly.')
            try:
                digest = derive(body.password, salt)
            finally:
                capacity.release()
            if request.url.path.endswith('/signup'):
                if account:
                    raise HTTPException(409, 'Username already taken.')
                db.add(Account(username=user, salt=salt, digest=digest))
                db.flush()
            elif not account or not secrets.compare_digest(account.digest, digest):
                raise HTTPException(401, 'Invalid username or password.')
            start_session(db,user,request,response)
        return {'username': user}

    return current


def start_session(db,user,request,response):
    now = int(time.time())
    previous = list(db.scalars(select(Login.digest).where(Login.username==user)
                           .order_by(Login.expires.desc()).offset(4)))
    if previous:
        db.execute(delete(Login).where(Login.digest.in_(previous)))
    token = secrets.token_urlsafe(32)
    db.execute(delete(Login).where((Login.expires <= now) | (Login.digest == token_id(request))))
    db.add(Login(username=user, digest=hashlib.sha256(token.encode()).hexdigest(),
                 expires=now + 86400))
    response.set_cookie('ff_session', token, max_age=86400, httponly=True, secure=bool(os.getenv('FIRSTFAIL_ORIGIN')), samesite='strict')
