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


class Confirm(accounts.Password):
    ticket: str = Field(min_length=30, max_length=80)
    code: str = Field(min_length=10, max_length=1024)


def settings():
    project = os.getenv('FIRSTFAIL_FIREBASE_PROJECT','')
    key = os.getenv('FIRSTFAIL_FIREBASE_WEB_KEY','')
    if not re.fullmatch('[a-z][a-z0-9-]{4,29}',project) or not key:
        return {}
    return dict(projectId=project,apiKey=key,authDomain=project+'.firebaseapp.com')


@lru_cache(maxsize=1)
def keys():
    import jwt
    return jwt.PyJWKClient('https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com',timeout=6)


def google_id(token):
    import jwt
    project = settings()['projectId']
    try:
        key = keys().get_signing_key_from_jwt(token)
        claims = jwt.decode(token,key.key,algorithms=['RS256'],audience=project,
            issuer='https://securetoken.google.com/'+project,
            options={'require':['exp','iat','auth_time','sub','email_verified']})
        provider = claims['firebase']
        subject = provider['identities']['google.com'][0]
        if (claims['email_verified'] is True and provider['sign_in_provider']=='google.com'
                and not provider.get('tenant') and 0 <= time.time()-claims['auth_time'] <= 300
                and isinstance(subject,str) and subject):
            return 'g.'+hashlib.sha256(subject.encode()).hexdigest()[:38]
    except (jwt.PyJWTError,KeyError,ValueError,TypeError,IndexError):
        pass
    raise HTTPException(401,'Google sign-in could not be verified. Please try again.')


def firebase(action, **body):
    try:
        response = httpx2.post('https://identitytoolkit.googleapis.com/v1/accounts:'+action,
            params={'key':settings()['apiKey']},json=body,timeout=10,follow_redirects=False)
        if response.status_code == 200:
            return response.json()
        if action=='signUp' and response.json().get('error',{}).get('message')=='EMAIL_EXISTS':
            return {}
        if action=='resetPassword' and response.status_code==400:
            raise HTTPException(400,'The email link is invalid or expired. Request another one.')
    except (httpx2.HTTPError,ValueError):
        pass
    raise HTTPException(503,'Email service unavailable. Please try again later or use a recovery code.')


def send(email,ticket,setup):
    # The provider holds a random, unused password, never the FirstFail password.
    firebase('signUp',email=email,password=secrets.token_urlsafe(40),returnSecureToken=False)
    purpose='enable' if setup else 'reset'
    firebase('sendOobCode',requestType='PASSWORD_RESET',email=email,
             continueUrl=os.environ['FIRSTFAIL_ORIGIN']+'/?mail='+purpose+'&ticket='+ticket)


def deliver(email,ticket,setup):
    try:
        send(email,ticket,setup)
    except HTTPException:
        # Do not expose addresses or reset credentials through response errors or logs.
        logging.warning('Recovery email delivery unavailable. Check provider configuration and quota.')


def install(app,engine,current):
    @app.get('/auth/providers')
    def providers():
        return settings()

    def guard(request: Request):
        if not settings() or not os.getenv('FIRSTFAIL_ORIGIN'):
            raise HTTPException(503,'Sign-in provider is not connected.')
        if request.headers.get('origin') != os.environ['FIRSTFAIL_ORIGIN']:
            raise HTTPException(403,'Invalid origin.')
        ip=request.headers.get('x-vercel-forwarded-for') or request.headers.get('x-forwarded-for','')
        accounts.throttle(engine,'provider',ip.split(',')[0].strip(),20)

    @app.post('/auth/google',dependencies=[Depends(guard)])
    def google(body:Google,request:Request,response:Response):
        user=google_id(body.token)
        with transaction(engine,write=True) as db:
            if not db.get(accounts.Account,user):
                db.add(accounts.Account(username=user,salt=secrets.token_hex(16),digest='google-only'))
                db.flush()
            accounts.start_session(db,user,request,response)
        return {'username':user}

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
            db.add(Challenge(digest=accounts.code_digest(ticket),login=login,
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
        digest=accounts.code_digest(body.ticket)
        invalid=HTTPException(400,'Invalid or expired link. Request a new email.')
        with transaction(engine) as db:
            item=db.get(Challenge,digest)
            if not item or item.expires<=time.time():
                raise invalid
            account=db.get(accounts.Account,item.username)
            before=account.digest
            if item.setup and not secrets.compare_digest(before,accounts.derive(body.password,account.salt)):
                raise HTTPException(400,'Enter the current password for this workspace.')
        # Only Google's response can establish which address received this one-use code.
        result=firebase('resetPassword',oobCode=body.code,newPassword=secrets.token_urlsafe(40))
        if result.get('requestType','PASSWORD_RESET')!='PASSWORD_RESET' or accounts.identifier(result.get('email',''))!=item.login:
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
