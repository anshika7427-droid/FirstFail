import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
from firstfail_api import toolchain, imports, limits
from firstfail_api.main import create_app
from tools.gateway import create_app as dashboard


class HostedGuards(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,{'FIRSTFAIL_ORIGIN':'https://tests.example.org','FIRSTFAIL_RUNNER_HOST':''}))
        self.folder=Path(self.enterContext(TemporaryDirectory()))
        self.client=self.enterContext(TestClient(create_app('sqlite:///'+str(self.folder/'app.db')),base_url='https://localhost'))
        self.creds=dict(username='secure',password='local-test-only')
        self.client.post('/auth/signup',json=self.creds).raise_for_status()

    def test_fail_closed(self):
        (self.folder/'test_example.py').write_text('def test_ok(): pass')
        names=toolchain.manifest(self.folder)
        self.assertEqual(names,['test_example.py'])
        with patch('subprocess.run') as local:
            with self.assertRaises(HTTPException):
                imports.guest(self.folder)
            with self.assertRaises(HTTPException):
                toolchain.execute(self.folder,names)
            local.assert_not_called()
        self.assertEqual(self.client.get('/runner/tests').status_code,403)
        self.assertEqual(self.client.post('/projects/x/cycles/1/run').status_code,403)
        self.assertEqual(self.client.get('/docs').status_code,403)

    def test_limits(self):
        for i in range(10):
            self.client.post('/projects',json={'slug':'p'+str(i)}).raise_for_status()
        self.assertEqual(self.client.post('/projects',json={'slug':'another'}).status_code,429)
        with patch.object(limits,'runner_target'), patch.object(imports,'latest',side_effect=HTTPException(422,'fail')):
            for _ in range(12):
                self.assertEqual(self.client.post('/imports',json={'slug':'p0','repo':'sample/example'}).status_code,422)
            self.assertEqual(self.client.post('/imports',json={'slug':'p0','repo':'sample/example'}).status_code,422)

    def test_origin_and_size(self):
        with TestClient(dashboard(),base_url='https://tests.example.org') as c:
            self.assertEqual(c.post('/api/auth/signup',json=self.creds).status_code,403)
            self.assertEqual(c.post('/api/auth/signup',headers={'origin':'https://tests.example.org'},
                                    json={'username':'x'*9000}).status_code,413)

    def test_worker_payload_has_no_host_secrets(self):
        root=self.folder/'project'
        root.mkdir()
        (root/'test_example.py').write_text('def test_ok(): pass')
        with patch.dict(os.environ,{'FIRSTFAIL_TOKEN_KEY':'secret-key'}), patch.object(toolchain,'remote',return_value=[{}]) as remote:
            toolchain.execute(root,['test_example.py'])
            self.assertNotIn(b'secret-key',remote.call_args.args[0])
    def test_live_check_contract(self):
        import json
        from firstfail_api.credentials import Credential
        from firstfail_api.database import transaction
        from firstfail_api.imports import Source
        from unittest.mock import patch
        from pathlib import Path
        token='github_pat_'+'z'*35
        data={'repo':'team/demo','token':token}
        with patch('firstfail_api.imports.github',return_value=b'{"private":false}') as fetch:
            result=self.client.post('/github/verify',json=data)
            self.assertEqual(result.status_code,422)
            self.assertEqual(fetch.call_count,1)
            self.assertNotIn(token,result.text)
        responses=[json.dumps(dict(private=True,full_name='team/demo',visibility='private')).encode(),
                   json.dumps(dict(sha='b'*40)).encode(),(Path(__file__).resolve().parents[1]/'examples'/'example-project.zip').read_bytes()]
        with patch('firstfail_api.imports.github',side_effect=responses) as fetch:
            result=self.client.post('/github/verify',json=data)
            self.assertEqual(result.json(),dict(private=True,repo='team/demo',revision='b'*40))
            self.assertTrue(all(call.args[1]==token for call in fetch.call_args_list))
        from firstfail_api.database import engine_for
        engine=engine_for('sqlite:///'+str(self.folder/'app.db'))
        try:
            with transaction(engine) as db:
                self.assertEqual(db.query(Credential).count(),0)
                self.assertEqual(db.query(Source).count(),0)
        finally:
            engine.dispose()
