"""GitHub App user authorization, repository grants and signed push routing."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from urllib.parse import urlencode

import httpx2
from cryptography.fernet import InvalidToken
from fastapi import BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import ForeignKey, select, delete
from sqlalchemy.orm import Mapped, mapped_column
from starlette.concurrency import run_in_threadpool

from . import accounts, credentials, hooks
from .database import Base, transaction

SITE = 'https://firstfail.vercel.app'
CALLBACK = SITE + '/api/github/callback'
API = 'https://api.github.com'
OAUTH = 'https://github.com/login/oauth/'


class Registration(Base):
    __tablename__ = 'ff_github_app'
    id: Mapped[int] = mapped_column(primary_key=True)
    config: Mapped[bytes]


class Identity(Base):
    __tablename__ = 'ff_github_identity'
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'), primary_key=True)
    github_id: Mapped[str] = mapped_column(unique=True)
    login: Mapped[str]
    grant: Mapped[bytes]


class Binding(Base):
    __tablename__ = 'ff_github_binding'
    slug: Mapped[str] = mapped_column(ForeignKey('ff_projects.slug'), primary_key=True)
    installation: Mapped[str]
    repo_id: Mapped[str] = mapped_column(index=True)
    username: Mapped[str] = mapped_column(ForeignKey('ff_github_identity.username'))


def seal(data):
    return credentials.vault().encrypt(json.dumps(data).encode())


def read(data, ttl=None):
    try:
        return json.loads(credentials.vault().decrypt(data, ttl=ttl))
    except (InvalidToken, ValueError):
        raise HTTPException(403, 'GitHub authorization expired. Sign in again.') from None


def config(db):
    row = db.get(Registration, 1)
    if not row:
        raise HTTPException(503, 'GitHub App setup is pending.')
    return read(row.config)


def call(path, token='', data=None):
    headers = {'Accept':'application/json','User-Agent':'FirstFail'}
    if token:
        headers['Authorization'] = 'Bearer '+token
    try:
        r = httpx2.request('POST' if data is not None else 'GET',path,headers=headers,
                           json=data,timeout=12,follow_redirects=False,trust_env=False)
        if r.status_code in (401,403,404):
            raise HTTPException(403,'GitHub access unavailable. Sign in and check repository access.')
        if r.status_code not in (200,201):
            raise HTTPException(502,'GitHub request failed. Try again.')
        result = r.json()
        if 'error' in result:
            raise HTTPException(403,'GitHub authorization expired. Sign in again.')
        return result
    except (httpx2.HTTPError,ValueError):
        raise HTTPException(502,'GitHub unavailable. Try again.') from None


def exchange(cfg, **params):
    result = call(OAUTH+'access_token',data=dict(client_id=cfg['client_id'],
                  client_secret=cfg['client_secret'],**params))
    return dict(token=result['access_token'], refresh=result.get('refresh_token'),
                until=int(time.time())+result.get('expires_in', 10**9))


def access(engine, username):
    with transaction(engine,write=True) as db:
        row = db.get(Identity,username,with_for_update=True)
        if not row or not row.grant:
            raise HTTPException(403,'Sign in with GitHub to connect repositories.')
        grant = read(row.grant)
        if grant['until'] < time.time()+120:
            if not grant['refresh']:
                raise HTTPException(403,'Sign in to GitHub again.')
            grant = exchange(config(db),grant_type='refresh_token',refresh_token=grant['refresh'])
            row.grant = seal(grant)
        return grant['token']


def repositories(token, installation, page):
    result = call(f'{API}/user/installations/{int(installation)}/repositories?per_page=100&page={page}', token)
    return [dict(id=str(r['id']),repo=r['full_name'],private=r['private'],
                 installation=str(installation),page=page) for r in result['repositories']]


def resolve(engine,user,body):
    token = access(engine,user)
    for item in repositories(token,body.installation,body.page):
        if item['id']==body.repo_id and item['repo']==body.repo:
            return token
    raise HTTPException(403,'Repository access changed. Refresh your repository list.')


def token_for(engine,binding,repo):
    token = access(engine,binding.username)
    metadata = call(API+'/repositories/'+binding.repo_id,token)
    if metadata['full_name'].lower()!=repo.lower() or str(metadata['id'])!=binding.repo_id:
        raise HTTPException(409,'Repository changed. Reconnect it from GitHub.')
    return token


def bind(db,slug,user,body):
    db.add(Binding(slug=slug,username=user,installation=body.installation,repo_id=body.repo_id))
    db.add(hooks.Hook(slug=slug,key=b'',generation=secrets.token_hex(16),confirmed=True))


def begin(engine, username=None, session=None):
    with transaction(engine) as db:
        cfg = config(db)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    params = dict(client_id=cfg['client_id'],redirect_uri=CALLBACK,state=state,
                  code_challenge=challenge,code_challenge_method='S256',scope='offline_access')
    response = RedirectResponse(OAUTH+'authorize?'+urlencode(params),303)
    value = seal(dict(state=state,verifier=verifier,user=username,session=session)).decode()
    response.set_cookie('__Host-ff-oauth',value,secure=True,httponly=True,samesite='lax',max_age=600)
    return response


def finish(engine,request,code,state):
    flow = read(request.cookies.get('__Host-ff-oauth','').encode(),600)
    if not hmac.compare_digest(flow['state'].encode(),state.encode()):
        raise HTTPException(403,'Invalid GitHub login state.')
    with transaction(engine) as db:
        cfg = config(db)
    grant = exchange(cfg,code=code,redirect_uri=CALLBACK,code_verifier=flow['verifier'])
    profile = call(API+'/user',grant['token'])
    github_id = str(profile['id'])
    with transaction(engine,write=True) as db:
        identity = db.scalar(select(Identity).where(Identity.github_id==github_id).with_for_update())
        user = flow['user']
        if user:
            session = db.get(accounts.Login,flow['session'])
            if not session or session.username!=user or session.expires<=time.time():
                raise HTTPException(403,'Session expired.')
            if (identity and identity.username!=user) or (not identity and db.get(Identity,user)):
                raise HTTPException(409,'GitHub is already linked to a different account.')
        elif identity:
            user = identity.username
        else:
            user = 'gh-'+secrets.token_hex(10)
            db.add(accounts.Account(username=user,salt=secrets.token_hex(16),digest='github-only'))
            db.flush()
        if not identity:
            identity = Identity(username=user,github_id=github_id)
            db.add(identity)
        identity.login,identity.grant = profile['login'],seal(grant)
        response = RedirectResponse('/?github=connected',303)
        accounts.start_session(db,user,request,response)
        response.delete_cookie('__Host-ff-oauth',secure=True,httponly=True,samesite='lax')
        return response


def events(engine,source,raw,signature,event):
    with transaction(engine,write=True) as db:
        secret = config(db)['webhook_secret'].encode()
        expected = 'sha256='+hmac.digest(secret,raw,'sha256').hex()
        if not hmac.compare_digest(expected.encode(),signature.encode()):
            raise HTTPException(403,'Invalid signature.')
        data = json.loads(raw)
        if event=='github_app_authorization' and data.get('action')=='revoked':
            row = db.scalar(select(Identity).where(Identity.github_id==str(data['sender']['id'])))
            if row:
                row.grant = b''
                db.execute(delete(accounts.Login).where(accounts.Login.username==row.username))
            return []
        if event!='push' or data.get('deleted'):
            return []
        install_id = str(data['installation']['id'])
        repo_id = str(data['repository']['id'])
        links = db.scalars(select(Binding).where(Binding.installation==install_id,
                                                  Binding.repo_id==repo_id)).all()
    jobs = []
    for link in links:
        try:
            uid = hooks.receive(engine,source,link.slug,raw,signature,event,
                                app_binding=(install_id,repo_id))
            if uid:
                jobs.append(uid)
        except HTTPException as exc:
            if exc.status_code not in (404,429):
                raise
    return jobs


def install(app,engine,current,source):
    @app.get('/github/status')
    def status():
        with transaction(engine) as db:
            return {'ready':bool(db.get(Registration,1))}

    @app.get('/github/register')
    def register(state:str,code:str):
        if not hmac.compare_digest(hashlib.sha256(state.encode()).hexdigest(),
                                   '77f68ebfb65aa015fe389300d82ac980b762733a44f9965b4628dfe44e1d964e') or not re.fullmatch('[a-zA-Z0-9_-]{8,256}',code):
            raise HTTPException(403)
        with transaction(engine,write=True) as db:
            if db.get(Registration,1):
                raise HTTPException(409)
            data = call(API+'/app-manifests/'+code+'/conversions',data={})
            if data['owner']['login']!='anshika7427-droid' or not data.get('webhook_secret'):
                raise HTTPException(403)
            db.add(Registration(id=1,config=seal({k:data[k] for k in
                ('slug','client_id','client_secret','webhook_secret')})))
        return RedirectResponse('/',303)

    @app.get('/github/login')
    def login():
        return begin(engine)

    @app.get('/github/link')
    def link(request:Request,user=Depends(current)):
        if request.headers.get('sec-fetch-site')!='same-origin':
            raise HTTPException(403)
        return begin(engine,user,accounts.token_id(request))

    @app.get('/github/callback')
    def callback(request:Request,code:str='',state:str=''):
        if not code:
            return RedirectResponse('/?github=cancelled',303)
        return finish(engine,request,code,state)

    @app.get('/github/repos')
    def list_repos(installation:int=0,page:int=1,user=Depends(current)):
        accounts.throttle(engine,'github',user,60)
        with transaction(engine) as db:
            cfg = config(db)
            identity = db.get(Identity,user)
            if not identity or not identity.grant:
                return {'linked':False}
        token = access(engine,user)
        if installation:
            if not 1<=page<=10000 or installation<1:
                raise HTTPException(422)
            return {'repos':repositories(token,installation,page)}
        items = call(API+'/user/installations?per_page=100',token)['installations']
        return dict(linked=True,login=identity.login,
                    install='https://github.com/apps/'+cfg['slug']+'/installations/new',
                    installations=[dict(id=str(i['id']),name=i['account']['login'])
                                   for i in items if not i.get('suspended_at')])

    @app.post('/hooks/app',status_code=202)
    async def push(request:Request,background:BackgroundTasks):
        jobs = await run_in_threadpool(events,engine,source,await request.body(),
            request.headers.get('x-hub-signature-256',''),request.headers.get('x-github-event',''))
        for uid in jobs:
            hooks.dispatch(engine,uid,background)
        return {'accepted':True}
