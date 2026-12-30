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
            FIRSTFAIL_FIREBASE_PROJECT='firstfail-test',FIRSTFAIL_FIREBASE_WEB_KEY='test-only'))
        self.enterContext(patch.object(imports,'monitor'))
        self.c=self.enterContext(TestClient(create_app('sqlite:///'+folder+'/db'),
            base_url=self.origin,headers={'origin':self.origin}))
        self.email='sample@example.org'
        self.login=dict(username=self.email,password='sample-password1')
        self.user=self.post('signup',self.login).raise_for_status().json()['username']
        self.send=self.enterContext(patch.object(identity,'send'))
        self.provider=self.enterContext(patch.object(identity,'firebase',
            return_value=dict(idToken='mock-firebase-token',email=self.email)))

    def post(self,route,data):
        return self.c.post('/auth/'+route,json=data)

    def request(self,route):
        self.post(route,dict(email=self.email)).raise_for_status()
        return dict(email=self.email,ticket=self.send.call_args.args[1],code='one-time-example',password=self.login['password'])

    def test_setup_and_reset(self):
        self.post('forgot',dict(email=self.email)).raise_for_status()
        self.send.assert_not_called()
        proof=self.request('enable-mail')
        self.assertEqual(self.post('mail-confirm',dict(proof,password='wrong-password')).status_code,400)
        self.assertEqual(self.post('mail-confirm',dict(proof,email='other@example.org')).status_code,400)
        self.provider.assert_not_called()
        self.assertTrue(self.post('mail-confirm',proof).raise_for_status().json()['enabled'])
        self.provider.assert_called_once_with('signInWithEmailLink',oobCode=proof['code'],email=self.email)
        previous=self.c.cookies.get('ff_session')
        reset=self.request('forgot')
        reset['password']='updated-password'
        self.provider.return_value['email']='wrong@example.org'
        self.assertEqual(self.post('mail-confirm',reset).status_code,400)
        self.provider.return_value['email']=self.email
        self.assertEqual(self.post('mail-confirm',reset).raise_for_status().json()['username'],self.user)
        self.assertEqual(self.post('mail-confirm',reset).status_code,400)
        self.c.cookies.clear()
        self.assertEqual(self.c.get('/auth/me',headers={'cookie':'ff_session='+previous}).status_code,401)
        self.assertEqual(self.post('login',self.login).status_code,401)
        self.post('login',dict(self.login,password=reset['password'])).raise_for_status()

    def test_expired_and_disabled(self):
        proof=self.request('enable-mail')
        with transaction(self.c.app.state.engine,write=True) as db:
            db.get(identity.Challenge,identity.accounts.code_digest(proof['ticket'])).expires=0
        self.assertEqual(self.post('mail-confirm',proof).status_code,400)
        self.provider.assert_not_called()
        with patch.dict(os.environ,FIRSTFAIL_FIREBASE_WEB_KEY=''):
            self.assertEqual(self.c.get('/auth/providers').json(),{})
            self.assertEqual(self.post('forgot',dict(email=self.email)).status_code,503)

    def test_google_separate_identity(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        keys=self.enterContext(patch.object(identity,'keys'))
        keys.return_value.get_signing_key_from_jwt.return_value=SimpleNamespace(key=key.public_key())
        now=int(time.time())
        claims=dict(aud='firstfail-test',sub='firebase-id',email=self.email,email_verified=True,
            iss='https://securetoken.google.com/firstfail-test',iat=now,exp=now+3600,auth_time=now,
            firebase={'sign_in_provider':'google.com','identities':{'google.com':['subject']}})
        def login(**changes):
            token=jwt.encode(dict(claims,**changes),key,algorithm='RS256')
            return self.post('google',dict(token=token))
        for change in (dict(aud='other'),dict(email_verified=False),dict(auth_time=now-600),
                       dict(firebase={'sign_in_provider':'password'})):
            self.assertEqual(login(**change).status_code,401)
        user=login().raise_for_status().json()['username']
        self.assertNotEqual(user,self.user)
        self.assertEqual(login().json()['username'],user)
