import base64
import hmac
import json
import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from firstfail_api import hooks, imports, uploads
from firstfail_api.main import create_app


class CloudTests(TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, FIRSTFAIL_TOKEN_KEY=Fernet.generate_key().decode()))
        self.enterContext(patch.object(imports, 'monitor'))
        self.c = self.enterContext(TestClient(create_app('sqlite:///'+root+'/db')))
        self.engine = self.c.app.state.engine
        self.login('owner')

    def login(self, name):
        self.c.post('/auth/signup',json=dict(username=name,password='test-only-123456')).raise_for_status()

    def test_account_binding(self):
        data = base64.b64encode(b'PK\x03\x04'+bytes(uploads.PART-4)).decode()
        ticket = self.c.post('/uploads',json=dict(number=0,data=data)).json()['ticket']
        self.login('second')
        self.assertEqual(self.c.post('/uploads',json=dict(number=1,data='YWJj',ticket=ticket)).status_code,409)
        self.assertEqual(self.c.post('/imports',json=dict(slug='test',ticket=ticket)).status_code,409)
        self.assertEqual(len(uploads.consume(self.engine,'owner',ticket)),uploads.PART)

    def test_delivery(self):
        rev = 'a'*40
        repo = 'owner/repo'
        self.enterContext(patch.object(imports,'latest',return_value='b'*40))
        get = self.enterContext(patch.object(imports,'github',return_value=Path('example-project.zip').read_bytes()))
        self.enterContext(patch.object(imports,'guest',side_effect=[['test'],[dict(name='test',duration_ms=1,verdict=0)]]*2))
        self.c.post('/imports',json=dict(slug='demo',repo=repo)).raise_for_status()
        path = '/projects/demo/source'
        key = self.c.post(path+'/webhook').json()['secret'].encode()
        raw = json.dumps(dict(repository=dict(full_name=repo),after=rev)).encode()
        signature = 'sha256='+hmac.digest(key,raw,'sha256').hex()
        def accept():
            return hooks.receive(self.engine,imports.Source,'demo',raw,signature,'push')
        self.assertEqual(self.c.post('/hooks/github/demo',content=raw).status_code,403)
        uid = accept()
        hooks.process(self.engine,uid)
        self.assertIsNone(accept())
        self.assertIn(rev,get.call_args.args[0])
        self.assertEqual(self.c.get(path).json()['webhook']['cycle'],2)
        self.c.post(path+'/disconnect').raise_for_status()
        hooks.process(self.engine,uid)
        self.assertIsNone(self.c.get(path).json())
