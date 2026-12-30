import hashlib
import os
import tempfile
import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from firstfail_api import identity, imports
from firstfail_api.main import create_app
from firstfail_api.database import transaction


class IdentityTests(TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.origin='https://localhost'
        self.enterContext(patch.dict(os.environ,FIRSTFAIL_ORIGIN=self.origin,
            FIRSTFAIL_GOOGLE_CLIENT_ID='firstfail-test',FIRSTFAIL_BREVO_KEY='test-only',FIRSTFAIL_MAIL_FROM='test@example.org'))
        self.enterContext(patch.object(imports,'monitor'))
        self.c=self.enterContext(TestClient(create_app('sqlite:///'+folder+'/db'),
            base_url=self.origin,headers={'origin':self.origin}))
        self.email='sample@example.org'
        self.login=dict(username=self.email,password='sample-password1')
        created=self.post('signup',self.login).raise_for_status().json()
        self.user=created['username']
        self.backup=created['recovery']
        self.real_send=identity.send
        self.send=self.enterContext(patch.object(identity,'send'))

    def post(self,route,data):
        return self.c.post('/auth/'+route,json=data)

    def request(self,route):
        self.post(route,dict(email=self.email)).raise_for_status()
        return dict(email=self.email,ticket=self.send.call_args.args[1],password=self.login['password'])

    def test_setup_and_reset(self):
        self.post('forgot',dict(email=self.email)).raise_for_status()
        self.send.assert_not_called()
        proof=self.request('enable-mail')
        self.assertEqual(self.post('mail-confirm',dict(proof,password='wrong-password')).status_code,400)
        self.assertEqual(self.post('mail-confirm',dict(proof,email='other@example.org')).status_code,400)
        self.assertTrue(self.post('mail-confirm',proof).raise_for_status().json()['enabled'])
        previous=self.c.cookies.get('ff_session')
        reset=self.request('forgot')
        reset['password']='updated-password'
        self.assertEqual(self.post('mail-confirm',dict(reset,ticket='x'*43)).status_code,400)
        self.assertEqual(self.post('mail-confirm',reset).raise_for_status().json()['username'],self.user)
        self.assertEqual(self.post('mail-confirm',reset).status_code,400)
        self.c.cookies.clear()
        self.assertEqual(self.c.get('/auth/me',headers={'cookie':'ff_session='+previous}).status_code,401)
        self.assertEqual(self.post('login',self.login).status_code,401)
        self.post('login',dict(self.login,password=reset['password'])).raise_for_status()

    def test_expired_and_disabled(self):
        proof=self.request('enable-mail')
        with transaction(self.c.app.state.engine,write=True) as db:
            db.get(identity.Challenge,identity.mail_digest(proof['ticket'])).expires=0
        self.assertEqual(self.post('mail-confirm',proof).status_code,400)
        with patch.dict(os.environ,FIRSTFAIL_BREVO_KEY=''):
            self.assertFalse(self.c.get('/auth/providers').json()['mail'])
            self.assertEqual(self.post('forgot',dict(email=self.email)).status_code,503)

    def test_google_separate_identity(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        keys=self.enterContext(patch.object(identity,'keys'))
        keys.return_value.get_signing_key_from_jwt.return_value=SimpleNamespace(key=key.public_key())
        now=int(time.time())
        nonce=self.c.get('/auth/providers').json()['nonce']
        claims=dict(aud='firstfail-test',sub='subject',email=self.email,email_verified=True,
            iss='https://accounts.google.com',iat=now,exp=now+3600,nonce=nonce)
        def login(**changes):
            token=jwt.encode(dict(claims,**changes),key,algorithm='RS256')
            return self.post('google',dict(token=token))
        for change in (dict(aud='other'),dict(email_verified=False),dict(iat=now-600),
                       dict(nonce='other'),dict(iss='other'),dict(azp='other')):
            self.assertEqual(login(**change).status_code,401)
        original='g.'+hashlib.sha256(b'subject').hexdigest()[:38]
        with transaction(self.c.app.state.engine,write=True) as db:
            db.add(identity.accounts.Account(username=original,salt='original',digest='google-only'))
        result=login().raise_for_status().json()
        self.assertTrue(result['returning'])
        user=result['username']
        self.assertNotEqual(user,self.user)
        self.assertEqual(user,original)
        self.assertEqual(login().status_code,401)
        claims['nonce']=self.c.get('/auth/providers').json()['nonce']
        self.assertEqual(login().json()['username'],user)

    def test_brevo_request(self):
        with patch.object(identity.httpx2,'post') as post:
            post.return_value.status_code=201
            with patch.object(identity,'send',self.real_send):
                self.post('enable-mail',dict(email=self.email)).raise_for_status()
            request=post.call_args.kwargs
            self.assertFalse(request['follow_redirects'])
            self.assertEqual(request['json']['to'],[{'email':self.email}])
            self.assertIn(self.origin+'/#mail=enable&ticket=',request['json']['textContent'])
            self.assertNotIn('test-only',str(request['json']))

    def test_old_session_password_and_recovery_are_independent_of_providers(self):
        with patch.dict(os.environ,FIRSTFAIL_BREVO_KEY='',FIRSTFAIL_GOOGLE_CLIENT_ID=''):
            self.assertEqual(self.c.get('/auth/me').json()['username'],self.user)
            self.post('logout',{}).raise_for_status()
            self.post('login',self.login).raise_for_status()
            self.post('logout',{}).raise_for_status()
            data=dict(username=self.email,password='new-sample-password',code=self.backup)
            self.assertEqual(self.post('reset',data).raise_for_status().json()['username'],self.user)
