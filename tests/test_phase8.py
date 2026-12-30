"""Check local hosting, error handling and a complete queue via the Phase 8 gateway."""
import re
import tempfile
import unittest
from pathlib import Path

import httpx2 as httpx
from fastapi.testclient import TestClient
from sqlalchemy import URL

from firstfail_api.main import create_app as backend
from tools.gateway import create_app as dashboard


class DashboardTests(unittest.TestCase):
    def client(self, transport):
        return self.enterContext(TestClient(dashboard(18001, transport),
                                            base_url='http://127.0.0.1:5173'))

    def test_bundled_resources_work_without_node(self):
        client = self.client(None)
        home = client.get('/')
        self.assertIn('FirstFail', home.text)
        self.assertIn('no-store', home.headers['cache-control'])
        assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', home.text)
        self.assertTrue(any(x.endswith('.js') for x in assets))
        self.assertTrue(any(x.endswith('.css') for x in assets))
        for asset in assets:
            output = client.get(asset)
            self.assertEqual(output.status_code, 200)
            self.assertIn('javascript' if asset.endswith('.js') else 'css',
                          output.headers['content-type'])
        self.assertEqual(client.get('/config').json()['docs'], 'http://127.0.0.1:18001/docs')
        self.assertEqual(client.get('/phase7.py').status_code, 404)

    def test_restricted_routes_and_request_origins(self):
        client = self.client(None)
        self.assertEqual(client.get('/api/openapi.json').status_code, 404)
        self.assertEqual(client.get('/api/health', headers={'host':'example.org'}).status_code, 400)
        self.assertEqual(client.post('/api/projects', json={'slug':'x'},
                                     headers={'Origin':'https://example.org'}).status_code, 403)
        self.assertEqual(client.post('/api/projects', content='{}').status_code, 415)
        self.assertEqual(client.post('/api/projects', json={'slug':'x'*1000001}).status_code, 413)

    def test_disconnected_backend_returns_actionable_message(self):
        def missing(request):
            raise httpx.ConnectError('unavailable')
        answer = self.client(httpx.MockTransport(missing)).get('/api/health')
        self.assertEqual(answer.status_code, 502)
        self.assertIn('18001', answer.json()['detail'])

    def test_preserves_pagination_and_api_errors(self):
        def handler(request):
            self.assertEqual(request.url.path, '/projects')
            self.assertEqual(request.url.params['offset'], '100')
            self.assertEqual(request.url.params['limit'], '100')
            return httpx.Response(409, json={'detail':'conflict'})
        res = self.client(httpx.MockTransport(handler)).get('/api/projects?limit=100&offset=100')
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()['detail'], 'conflict')

    def test_real_backend_lifecycle_via_gateway(self):
        with tempfile.TemporaryDirectory() as folder:
            app = backend(URL.create('sqlite', database=str(Path(folder)/'sample.db')))
            with TestClient(app):
                with TestClient(dashboard(18001, httpx.ASGITransport(app=app)),
                                base_url='http://127.0.0.1:5173') as client:
                    self.assertEqual(client.get('/api/health').json()['strategy'], 'recent5')
                    self.assertEqual(client.post('/api/auth/signup', json={
                        'username':'tester', 'password':'testing-only-123'}).status_code, 200)
                    self.assertEqual(client.post('/api/projects', json={'slug':'check'}).status_code, 201)
                    root = '/api/projects/check'
                    payload = {'tests':['login','search'], 'cycle':1, 'mode':'any'}
                    rejected = client.post(root+'/plans', json={**payload, 'verdict':1})
                    self.assertEqual(rejected.status_code, 422)
                    saved = client.post(root+'/plans', json=payload)
                    self.assertEqual(saved.status_code, 200)
                    self.assertEqual(saved.json()['queue'][0]['name'], 'login')
                    data = {'results':[{'name':'login','duration_ms':5,'verdict':1},
                                       {'name':'search','duration_ms':15,'verdict':0}]}
                    final = client.put(root+'/cycles/1/results', json=data)
                    self.assertEqual(final.json()['replay']['any']['runtime_pct'], 25)
                    self.assertEqual(client.get(root+'/cycles/1').json(), final.json())
                    client.post(root+'/plans', json={**payload, 'cycle':2})
                    closed = client.post(root+'/cycles/2/cancel', json={})
                    self.assertEqual(closed.json()['status'], 'cancelled')
                    self.assertEqual(client.get(root+'/trends').json(), [
                        {'cycle': 1, 'tests': 2, 'failed': 1, 'runtime': 20}])
                    self.assertEqual(len(client.get(root+'/cycles').json()),2)


if __name__ == '__main__':
    unittest.main()
