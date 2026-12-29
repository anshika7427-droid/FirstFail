import base64
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from fastapi.testclient import TestClient
from fastapi import HTTPException
from firstfail_api import imports
from firstfail_api.main import create_app


def archive(name, data):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        z.writestr(name,data)
    return buffer.getvalue()


class Imports(unittest.TestCase):
    def test_archive_paths_and_repository_scope(self):
        for filename in ['../escape.py', '/bad.py', 'C:/temp.py','bad:secret.py','CON.py']:
            with tempfile.TemporaryDirectory() as folder, self.assertRaises(HTTPException):
                imports.unpack(archive(filename,'x'),Path(folder))
        for name in ['file:///bad','https://other.org/foo/bar','owner/..','owner/repo?x']:
            with self.assertRaises(HTTPException):
                imports.repository(name)
        self.assertEqual(imports.repository('https://github.com/owner/name.git'),'owner/name')

    def test_import_and_sync(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(imports,'monitor') as monitor:
            with TestClient(create_app('sqlite:///'+folder+'/test.db')) as client:
                engine=monitor.call_args.args[0]
                client.post('/auth/signup',json=dict(username='local',password='local-testing-only')).raise_for_status()
                self.assertEqual(client.post('/imports',json={'slug':'bad','archive':'AA=='}).status_code,422)
                self.assertEqual(client.get('/projects').json(),[])
                data=archive('root/tests/test_sample.py','def test_a(): assert 2+2==4\ndef test_b(): assert False, "example failure"')
                client.post('/imports',json={'slug':'demo','archive':base64.b64encode(data).decode()}).raise_for_status()
                info=client.get('/projects/demo/source').json()
                self.assertIn('example failure',str(info['failures']))
                with patch.object(imports,'latest',return_value='a'*40) as head, patch.object(imports,'github',return_value=data) as fetch:
                    client.post('/imports',json={'slug':'demo','repo':'local/example','auto':True}).raise_for_status()
                    imports.run(engine,'demo',scheduled=True)
                    self.assertEqual(fetch.call_count,1)
                    head.return_value='b'*40
                    imports.run(engine,'demo',scheduled=True)
                    self.assertEqual(client.get('/projects/demo/source').json()['cycle'],3)
                    client.post('/projects/demo/source/watch',json={'auto':False}).raise_for_status()
                    imports.run(engine,'demo',scheduled=True)
                    self.assertEqual(fetch.call_count,2)
