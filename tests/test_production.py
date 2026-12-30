from pathlib import Path
from contextlib import contextmanager
import os
import tempfile
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from firstfail_api.main import create_app
from firstfail_api import imports
from firstfail_api.credentials import Credential
from firstfail_api.database import transaction
from tools.gateway import create_app as gateway


class Production(unittest.TestCase):
    def test_private_repository(self):
        token = 'github_pat_'+'x'*35
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{'FIRSTFAIL_TOKEN_KEY':Fernet.generate_key().decode()}), patch.object(imports,'monitor') as monitor:
            with TestClient(create_app('sqlite:///'+folder+'/app.db')) as c:
                engine = monitor.call_args.args[0]
                c.post('/auth/signup',json=dict(username='tester',password='private-test-only')).raise_for_status()
                self.assertNotIn(token,c.post('/imports',json=dict(token=token)).text)
                with patch.object(imports,'latest',return_value='a'*40) as head, patch.object(imports,'github',return_value=(Path(__file__).resolve().parents[1]/'examples'/'example-project.zip').read_bytes()) as get, patch.object(imports,'guest',side_effect=[['test'],[dict(name='test',duration_ms=1,verdict=0)]]):
                    response=c.post('/imports',json=dict(repo='owner/private',slug='test',token=token,auto=True))
                    self.assertEqual(response.status_code,200,response.text)
                    self.assertEqual(get.call_args.args[1],token)
                    self.assertNotIn(token,c.get('/projects/test/source').text)
                    with transaction(engine) as db:
                        self.assertNotIn(token.encode(),db.get(Credential,'test').ciphertext)
                    imports.run(engine,'test',scheduled=True)
                    head.assert_called_with('owner/private',token)
                    c.post('/projects/test/source/disconnect',json={}).raise_for_status()
                    with transaction(engine) as db:
                        self.assertIsNone(db.get(Credential,'test'))
                    c.get('/projects/test/cycles/1').raise_for_status()

    def test_signed_download(self):
        seen=[]
        @contextmanager
        def stream(method,url,**kw):
            seen.append(kw['headers'])
            class Response:
                status_code=302 if len(seen)==1 else 200
                headers={'location':'https://codeload.github.com/owner/repo/zip/sha'}
                def iter_raw(self):
                    yield b'archive'
            yield Response()
        with patch.object(imports.httpx2,'stream',stream):
            self.assertEqual(imports.github('https://api.github.com/repos/owner/repo/zipball/sha','secret'),b'archive')
        self.assertIn('Authorization',seen[0])
        self.assertNotIn('Authorization',seen[1])

    def test_hosted_mode(self):
        with patch.dict(os.environ,{'FIRSTFAIL_ORIGIN':'https://tests.example.org'}):
            with TestClient(gateway(),base_url='https://tests.example.org') as client:
                self.assertEqual(client.get('/config').json()['docs'],'')
                self.assertEqual(client.get('/api/runner/tests').status_code,403)
                self.assertEqual(client.get('/',headers={'Origin':'https://wrong.example.org'}).status_code,403)
                self.assertIn('strict-transport-security',client.get('/').headers)
            with tempfile.TemporaryDirectory() as folder, TestClient(create_app('sqlite:///'+folder+'/auth.db')) as c:
                response=c.post('/auth/signup',json=dict(username='test',password='only-for-testing'))
                self.assertIn('Secure',response.headers['set-cookie'])
