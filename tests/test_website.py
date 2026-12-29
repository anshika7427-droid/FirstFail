import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import URL
from firstfail_api.main import create_app


class WebsiteTests(unittest.TestCase):
    def test_private_run(self):
        with tempfile.TemporaryDirectory() as folder:
            app = create_app(URL.create('sqlite', database=str(Path(folder)/'web.db')))
            with TestClient(app) as c:
                self.assertEqual(c.get('/projects').status_code, 401)
                creds = dict(username='runner', password='private-test-only')
                self.assertEqual(c.post('/auth/signup', json=creds).status_code, 200)
                c.post('/projects', json={'slug':'suite'}).raise_for_status()
                path = '/projects/suite'
                tests = c.get('/runner/tests').json()
                name = next(n for n in tests if n.endswith('.test_unknown_history'))
                fixture = next(n for n in tests if n.endswith('.test_chronological_split') and n.startswith('test_phase3.'))
                c.post(path+'/plans', json=dict(cycle=1, tests=[name, fixture])).raise_for_status()
                run = path+'/cycles/1/run'
                result = c.post(run, json={}).json()
                self.assertEqual([r['verdict'] for r in result['results']], [0, 0])
                self.assertEqual(c.post(run, json={}).status_code, 409)
                c.post(path+'/plans', json=dict(cycle=2, tests=['unknown'])).raise_for_status()
                self.assertEqual(c.post(path+'/cycles/2/run', json={}).status_code, 422)
                c.post('/auth/logout', json={}).raise_for_status()
                self.assertEqual(c.get('/auth/me').status_code, 401)
                c.post('/auth/signup', json=dict(creds, username='other')).raise_for_status()
                self.assertEqual(c.get('/projects').json(), [])
                self.assertEqual(c.get(path+'/cycles').status_code, 404)
                self.assertEqual(c.post(run, json={}).status_code, 404)
                c.post('/auth/login', json=creds).raise_for_status()
                self.assertEqual(c.get(path+'/cycles/1').json(), result)
