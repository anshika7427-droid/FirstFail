"""Local accounts. Only digests of browser session tokens are stored."""
import hashlib
import re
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


class Recovery(Base):
    __tablename__ = 'ff_recovery'
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'), primary_key=True)
    digest: Mapped[str]


class Password(BaseModel):
    password: str = Field(min_length=12, max_length=256)


class Credentials(Password):
    username: str = Field(min_length=3, max_length=254)


class Reset(Credentials):
    code: str = Field(min_length=1, max_length=128)


def identifier(value):
    value = value.strip().lower()
    if re.fullmatch(r'[a-z0-9_-]{3,40}',value):
        return value
    # An email is a login name only. Never infer ownership or link accounts by it.
    if not re.fullmatch(r"[a-z0-9_+.'%~-]{1,64}@[a-z0-9-]+(?:[.][a-z0-9-]+)+",value):
        raise HTTPException(422, 'Enter an email address or a username of 3–40 letters, digits, hyphens or underscores.')
    return 'e.' + hashlib.sha256(value.encode()).hexdigest()[:38]


def code_digest(code):
    return hashlib.sha256(code.strip().encode()).hexdigest()


def issue_code(db,user):
    code = secrets.token_urlsafe(24)
    db.merge(Recovery(username=user,digest=code_digest(code)))
    return code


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
        user = identifier(body.username)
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
            account = db.get(Account, user, with_for_update=True)
            salt = account.salt if account else secrets.token_hex(16)
            if not capacity.acquire(blocking=False):
                raise HTTPException(429, 'Login service busy. Retry shortly.')
            try:
                digest = derive(body.password, salt)
            finally:
                capacity.release()
            result = {'username':user}
            if request.url.path.endswith('/signup'):
                if account:
                    raise HTTPException(409, 'This login is already registered. Try logging in.')
                db.add(Account(username=user, salt=salt, digest=digest))
                db.flush()
                result["recovery"] = issue_code(db,user)
            elif not account or not secrets.compare_digest(account.digest, digest):
                raise HTTPException(401, 'Check your email or username and password.')
            start_session(db,user,request,response)
        return result

    @app.post('/auth/recovery')
    def replace_code(body: Password, request: Request):
        user = current(request)
        throttle(engine,'recovery',user,5)
        with transaction(engine,write=True) as db:
            account = db.get(Account,user,with_for_update=True)
            if not secrets.compare_digest(account.digest, derive(body.password,account.salt)):
                raise HTTPException(403,'Check your current password. GitHub-only accounts can sign in through GitHub.')
            return {'recovery':issue_code(db,user)}

    @app.post('/auth/reset')
    def reset(body: Reset, request: Request, response: Response):
        user = identifier(body.username)
        ip = request.headers.get('x-vercel-forwarded-for') or request.headers.get('x-forwarded-for','')
        throttle(engine,'reset-ip',ip.split(',')[0].strip(),15)
        throttle(engine,'reset-user',user,5)
        with transaction(engine,write=True) as db:
            account = db.get(Account,user,with_for_update=True)
            record = db.get(Recovery,user,with_for_update=True)
            if not secrets.compare_digest(record.digest if record else 'x'*64,code_digest(body.code)):
                raise HTTPException(400,'Check the login and recovery code. Each code can only be used once.')
            return change_password(db,account,body.password,request,response)

    return current


def change_password(db,account,password,request,response):
    from .identity import Challenge
    user=account.username
    account.salt = secrets.token_hex(16)
    account.digest = derive(password,account.salt)
    db.execute(delete(Challenge).where(Challenge.username==user))
    db.execute(delete(Login).where(Login.username==user))
    code = issue_code(db,user)
    start_session(db,user,request,response)
    return {'username':user,'recovery':code}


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
