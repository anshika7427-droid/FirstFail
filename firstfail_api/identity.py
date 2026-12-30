"""Google sign-in and opt-in, verified recovery mail. Never trust a client-supplied identity."""
import hashlib
import logging
import os
import re
import secrets
import time
from functools import lru_cache

import httpx2
from fastapi import BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from . import accounts
from .database import Base, transaction


class Mailbox(Base):
    __tablename__ = 'ff_verified_mail'
    login: Mapped[str] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'), unique=True)


class Challenge(Base):
    __tablename__ = 'ff_email_proof'
    digest: Mapped[str] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(index=True)
    username: Mapped[str]
    setup: Mapped[bool]
    expires: Mapped[int]


class Google(BaseModel):
    token: str = Field(min_length=20, max_length=6800)


class Address(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class Confirm(accounts.Password, Address):
    code: str = Field(default='',max_length=1024)
    ticket: str = Field(min_length=30, max_length=80)


# Temporary cutover support for previously issued links and existing recovery access.
def legacy_key():
    return os.getenv('FIRSTFAIL_FIREBASE_WEB_KEY','')


def settings():
    client = os.getenv('FIRSTFAIL_GOOGLE_CLIENT_ID', '')
    return dict(clientId=client, mail=bool(legacy_key() or brevo_enabled()))


@lru_cache(maxsize=1)
def keys():
    import jwt
    return jwt.PyJWKClient('https://www.googleapis.com/oauth2/v3/certs', timeout=6)


def google_id(token, nonce):
    import jwt
    client = settings()['clientId']
    try:
        key = keys().get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=['RS256'], audience=client,
            issuer=['https://accounts.google.com', 'accounts.google.com'],
            options={'require':['exp','iat','sub','email_verified','nonce'], 'strict_aud': True})
        subject = claims['sub']
        if (nonce and secrets.compare_digest(claims['nonce'], nonce)
                and claims['email_verified'] is True and claims.get('azp', client) == client
                and 0 <= time.time()-claims['iat'] <= 300 and isinstance(subject,str) and subject):
            # Keep the original Google subject mapping even when an email address changes.
            return 'g.'+hashlib.sha256(subject.encode()).hexdigest()[:38]
    except (jwt.PyJWTError,KeyError,ValueError,TypeError,IndexError):
        pass
    raise HTTPException(401,'Google sign-in could not be verified. Refresh and try again.')


def mail_digest(ticket):
    return accounts.code_digest('mail-v2:'+ticket)


def brevo_enabled():
    return os.getenv('FIRSTFAIL_BREVO_KEY') and os.getenv('FIRSTFAIL_MAIL_FROM')


def firebase(action, **body):
    try:
        response = httpx2.post('https://identitytoolkit.googleapis.com/v1/accounts:'+action,
            params={'key':legacy_key()},json=body,timeout=10,follow_redirects=False)
        if response.status_code == 200:
            return response.json()
        if action=='signInWithEmailLink' and response.status_code==400:
            raise HTTPException(400,'The email link is invalid or expired. Request another one.')
    except (httpx2.HTTPError,ValueError):
        pass
    raise HTTPException(503,'Email service unavailable. Please try again later or use a recovery code.')


def old_send(email,ticket,setup):
    purpose='enable' if setup else 'reset'
    firebase('sendOobCode',requestType='EMAIL_SIGNIN',email=email,canHandleCodeInApp=True,
             continueUrl=os.environ['FIRSTFAIL_ORIGIN']+'/?mail='+purpose+'&ticket='+ticket)


def send(email,ticket,setup):
    if not brevo_enabled():
        return old_send(email,ticket,setup)
    purpose = 'enable' if setup else 'reset'
    action = 'Verify your FirstFail recovery email' if setup else 'Reset your FirstFail password'
    link = os.environ['FIRSTFAIL_ORIGIN']+'/#mail='+purpose+'&ticket='+ticket
    try:
        response = httpx2.post('https://api.brevo.com/v3/smtp/email',
            headers={'api-key':os.environ['FIRSTFAIL_BREVO_KEY']}, timeout=10, follow_redirects=False,
            json={'sender':{'name':'FirstFail','email':os.environ['FIRSTFAIL_MAIL_FROM']},
                  'to':[{'email':email}], 'subject':action,
                  'textContent':f'{action} within 30 minutes using this single-use link:\n\n{link}\n\n'
                                'If you did not request this, ignore this message. Never share this link.'})
        if response.status_code == 201:
            return
    except httpx2.HTTPError:
        pass
    raise HTTPException(503,'Email service unavailable. Please try again later or use a recovery code.')


def deliver(email,ticket,setup):
    try:
        send(email,ticket,setup)
    except HTTPException:
        # Do not expose addresses or reset credentials through response errors or logs.
        logging.warning('Recovery email delivery unavailable. Check provider configuration and quota.')


def install(app,engine,current):
    @app.get('/auth/providers')
    def providers(request:Request,response:Response):
        result = settings()
        response.headers['Cache-Control'] = 'private, no-store'
        if result['clientId']:
            cookie = request.cookies.get('__Host-ff-google','')
            if not re.fullmatch('[A-Za-z0-9_-]{43}',cookie):
                cookie = secrets.token_urlsafe(32)
            response.set_cookie('__Host-ff-google', cookie, secure=True, httponly=True, samesite='strict', max_age=3600)
            result['nonce'] = hashlib.sha256(cookie.encode()).hexdigest()
        return result

    def guard(request: Request):
        provider = 'clientId' if request.url.path.endswith('/google') else 'mail'
        if not os.getenv('FIRSTFAIL_ORIGIN') or not settings()[provider]:
            raise HTTPException(503,'Sign-in provider is not connected.')
        if request.headers.get('origin') != os.environ['FIRSTFAIL_ORIGIN']:
            raise HTTPException(403,'Invalid origin.')
        ip=request.headers.get('x-vercel-forwarded-for') or request.headers.get('x-forwarded-for','')
        accounts.throttle(engine,'provider',ip.split(',')[0].strip(),20)

    @app.post('/auth/google',dependencies=[Depends(guard)])
    def google(body:Google,request:Request,response:Response):
        cookie=request.cookies.get('__Host-ff-google')
        if not cookie:
            raise HTTPException(401,'Refresh and try Google sign-in again.')
        user=google_id(body.token,hashlib.sha256(cookie.encode()).hexdigest())
        response.delete_cookie('__Host-ff-google',secure=True,httponly=True,samesite='strict')
        with transaction(engine,write=True) as db:
            existing = db.get(accounts.Account,user) is not None
            if not existing:
                db.add(accounts.Account(username=user,salt=secrets.token_hex(16),digest='google-only'))
                db.flush()
            accounts.start_session(db,user,request,response)
        return {'username':user, 'returning':existing}

    def prepare(body,owner=None):
        email=body.email.strip().lower()
        login=accounts.identifier(email)
        if not login.startswith('e.'):
            raise HTTPException(422,'Enter an email address.')
        accounts.throttle(engine,'mail',login,2)
        now=int(time.time())
        with transaction(engine,write=True) as db:
            db.execute(delete(Challenge).where(Challenge.expires<=now))
            verified=db.get(Mailbox,login)
            if owner:
                if owner.startswith('g.') or db.get(accounts.Account,owner).digest=='github-only':
                    raise HTTPException(400,'Use your sign-in provider to recover this account.')
                if owner.startswith('e.') and owner != login:
                    raise HTTPException(400,'Use the email address you signed up with.')
                if verified or db.scalar(select(Mailbox.login).where(Mailbox.username==owner)):
                    raise HTTPException(409,'Email recovery is already configured.')
            elif not verified:
                return None
            ticket=secrets.token_urlsafe(32)
            db.add(Challenge(digest=mail_digest(ticket) if brevo_enabled() else accounts.code_digest(ticket),login=login,
                username=owner or verified.username,setup=bool(owner),expires=now+1800))
        return email,ticket,bool(owner)

    @app.post('/auth/enable-mail',dependencies=[Depends(guard)])
    def enable(body:Address,user=Depends(current)):
        accounts.throttle(engine,'setup',user,3)
        send(*prepare(body,user))
        return {'ok':True}

    @app.post('/auth/forgot',dependencies=[Depends(guard)])
    def forgot(body:Address,background:BackgroundTasks):
        job=prepare(body)
        if job:
            background.add_task(deliver,*job)
        return {'ok':True}

    @app.post('/auth/mail-confirm',dependencies=[Depends(guard)])
    def confirm(body:Confirm,request:Request,response:Response):
        digest=accounts.code_digest(body.ticket) if body.code else mail_digest(body.ticket)
        invalid=HTTPException(400,'Invalid or expired link. Request a new email.')
        with transaction(engine) as db:
            item=db.get(Challenge,digest)
            if not item or item.expires<=time.time():
                raise invalid
            email=body.email.strip().lower()
            if accounts.identifier(email)!=item.login:
                raise invalid
            account=db.get(accounts.Account,item.username)
            before=account.digest
            if item.setup and not secrets.compare_digest(before,accounts.derive(body.password,account.salt)):
                raise HTTPException(400,'Enter the current password for this workspace.')
        if body.code:
            if not legacy_key():
                raise invalid
            result=firebase('signInWithEmailLink',oobCode=body.code,email=email)
            if not result.get('idToken') or accounts.identifier(result.get('email',''))!=item.login:
                raise invalid
        with transaction(engine,write=True) as db:
            account=db.get(accounts.Account,item.username,with_for_update=True)
            item=db.get(Challenge,digest,with_for_update=True)
            if not item or item.expires<=time.time() or account.digest!=before:
                raise invalid
            db.execute(delete(Challenge).where(Challenge.username==account.username))
            if item.setup:
                db.add(Mailbox(username=account.username,login=item.login))
                return {'enabled':True}
            link=db.get(Mailbox,item.login)
            if not link or link.username!=account.username:
                raise invalid
            return accounts.change_password(db,account,body.password,request,response)
