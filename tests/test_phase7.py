"""By default each test uses a temporary SQLite file. Use a dedicated *_test PG database only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import URL

from firstfail_api.database import database_url
from firstfail_api.main import create_app
from tools import database


def item(name, verdict=0, duration=10):
    return dict(name=name, duration_ms=duration, verdict=verdict)


class BackendTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        override = os.getenv('FIRSTFAIL_TEST_DATABASE_URL')
        if override:
            self.url = database_url(override)
            if (self.url.drivername != 'postgresql+psycopg' or
                    not self.url.database.endswith('_test')):
                self.fail('Set FIRSTFAIL_TEST_DATABASE_URL only to a separate PostgreSQL *_test database.')
        else:
            self.url = URL.create('sqlite', database=str(Path(temp.name) / 'test.db'))
        self.api = self.enterContext(TestClient(create_app(self.url)))
        self.slug = 'test-' + uuid4().hex[:12]
        self.credentials = dict(username=self.slug, password=uuid4().hex)
        self.assertEqual(self.api.post('/auth/signup', json=self.credentials).status_code, 200)
        self.base = '/projects/' + self.slug
        self.assertEqual(self.api.post('/projects', json={'slug': self.slug}).status_code, 201)

    def plan(self, cycle=1, mode='any', names=('checkout', 'search')):
        return self.api.post(self.base + '/plans', json=dict(cycle=cycle, mode=mode, tests=list(names)))

    def record(self, cycle, *rows):
        return self.api.put(self.base + f'/cycles/{cycle}/results', json={'results': list(rows)})

    def read(self, number):
        return self.api.get(self.base + f'/cycles/{number}')

    def test_health_and_interactive_schema(self):
        status = self.api.get('/health').json()
        self.assertEqual(status['database'], self.url.get_backend_name())
        self.assertEqual(status['strategy'], 'recent5')
        self.assertEqual(self.api.get('/docs').status_code, 200)
        paths = self.api.get('/openapi.json').json()['paths']
        self.assertIn('/projects/{slug}/plans', paths)
        self.assertIn('/projects/{slug}/cycles/{cycle}/results', paths)

    def test_unique_project_and_unknown_project(self):
        self.assertEqual(self.api.post('/projects', json={'slug': self.slug}).status_code, 409)
        self.assertEqual(self.api.get('/projects/no-such-' + self.slug + '/cycles').status_code, 404)
        self.assertEqual(self.read(999).status_code, 404)
        self.assertEqual(self.api.post('/projects', json={'slug': 'bad slug'}).status_code, 422)
        self.assertEqual(self.api.get('/projects?limit=0').status_code, 422)

    def test_demo_queues_and_replayed_times(self):
        with redirect_stdout(io.StringIO()):
            slug = database.demo(self.api)
        cycle = self.api.get('/projects/' + slug + '/cycles/6').json()
        self.assertEqual(cycle['status'], 'completed')
        self.assertEqual([x['name'] for x in cycle['plans']['any']],
                         ['checkout', 'login', 'search', 'profile', 'new_feature'])
        self.assertEqual([x['name'] for x in cycle['plans']['change']],
                         ['search', 'profile', 'checkout', 'login', 'new_feature'])
        self.assertEqual(cycle['replay']['any']['runtime_pct'], 20)
        self.assertEqual(cycle['replay']['change']['runtime_pct'], 15)

    def test_no_history_and_alphabetical_ties(self):
        response = self.plan(names=['z', 'a'])
        self.assertEqual(response.status_code, 200)
        queue = response.json()['queue']
        self.assertEqual([x['name'] for x in queue], ['a', 'z'])
        self.assertTrue(all(x['estimated_ms'] is None and x['priority'] is None for x in queue))
        self.assertTrue(all(x['previous'] == 'unknown' for x in queue))

    def test_reject_labels_and_bad_plans(self):
        for extra in [{'verdict': 1}, {'duration_ms': 5}, {'mode': 'late'}, {'tests': []},
                      {'tests': ['x', ' x']}, {'tests': [' ']}, {'cycle': True}, {'tests': ['x']*501}]:
            body = {'cycle': 1, 'mode': 'any', 'tests': ['a'], **extra}
            self.assertEqual(self.api.post(self.base + '/plans', json=body).status_code, 422)
        self.assertEqual(self.api.get(self.base + '/cycles').json(), [])

    def test_invalid_batch_cannot_leave_partial_results(self):
        for invalid in [item('b', 2), item('b', True), item('b', 1, 0), item('b', 1, -2),
                        item('b', 0, 3.5), item('b', 0, 2**31), item('a')]:
            self.assertEqual(self.record(1, item('a'), invalid).status_code, 422)
        self.assertEqual(self.read(1).status_code, 404)

    def test_names_must_match_across_both_plans_and_results(self):
        self.plan()
        self.assertEqual(self.plan(mode='change', names=['other']).status_code, 409)
        self.assertEqual(self.record(1, item('checkout')).status_code, 409)
        self.assertEqual(self.record(1, item('checkout'), item('wrong')).status_code, 409)
        self.assertEqual(self.read(1).json()['results'], [])
        self.assertEqual(self.read(1).json()['status'], 'planned')

    def test_idempotent_retries_and_history_is_immutable(self):
        snapshot = self.plan().json()
        a, b = item('checkout', 1), item('search')
        original = self.record(1, a, b)
        self.assertEqual(original.json(), self.record(1, b, a).json())
        self.assertEqual(self.record(1, item('checkout'), b).status_code, 409)
        self.assertEqual(self.plan().json(), snapshot)
        self.assertEqual(self.plan(mode='change').status_code, 409)
        self.assertEqual(self.api.post(self.base + '/cycles/1/cancel').status_code, 409)

    def test_no_backfill_and_only_one_pending_cycle(self):
        self.assertEqual(self.record(3, item('a')).status_code, 200)
        self.assertEqual(self.record(2, item('a')).status_code, 409)
        self.assertEqual(self.plan(2).status_code, 409)
        self.assertEqual(self.plan(4).status_code, 200)
        self.assertEqual(self.plan(5).status_code, 409)
        self.assertEqual(self.record(5, item('a')).status_code, 409)
        self.assertEqual(self.api.get(self.base + '/cycles?limit=1').json()[0]['cycle'], 4)

    def test_cancelled_cycle_has_no_effect_on_history(self):
        self.plan()
        reply = self.api.post(self.base + '/cycles/1/cancel')
        self.assertEqual(reply.json()['status'], 'cancelled')
        self.assertEqual(self.record(1, item('checkout'), item('search')).status_code, 409)
        self.assertEqual(self.plan().status_code, 409)
        self.assertTrue(all(r['runs'] == 0 for r in self.plan(2).json()['queue']))

    def test_target_semantics_and_elapsed_time(self):
        self.record(1, item('a', 1), item('b', 0))
        for mode in ['any', 'change']:
            self.plan(2, mode, ['a', 'b', 'new'])
        reply = self.record(2, item('a', 1, 6), item('b', 0, 2), item('new', 1, 4)).json()
        self.assertIsNone(reply['replay']['change']['elapsed_ms'])
        self.assertEqual(reply['replay']['any']['runtime_pct'], 50)
        self.plan(3, 'any', ['a', 'b'])
        scores = self.record(3, item('a', 0, 3), item('b', 1, 7)).json()['replay']['any']
        self.assertEqual((scores['position'], scores['elapsed_ms'], scores['runtime_pct']), (2, 10, 100))
        self.plan(4)
        nofail = self.record(4, item('checkout'), item('search')).json()['replay']['any']
        self.assertIsNone(nofail['runtime_pct'])

    def test_long_history_does_not_leak_across_projects(self):
        for n in range(1, 13):
            self.record(n, item('a', int(n <= 9), n))
        q = self.plan(13, names=['a']).json()['queue'][0]
        self.assertEqual((q['runs'], q['failures'], q['previous'], q['estimated_ms']), (5, 2, 'pass', 12))
        other = self.slug + '-other'
        self.api.post('/projects', json={'slug': other})
        result = self.api.post('/projects/' + other + '/plans', json={'cycle': 13, 'tests': ['a']})
        self.assertEqual(result.json()['queue'][0]['previous'], 'unknown')

    def test_data_persists_across_app_instances(self):
        self.record(1, item('login', 1))
        with TestClient(create_app(self.url)) as reopened:
            reopened.post("/auth/login", json=self.credentials)
            record = reopened.get(self.base+'/cycles/1').json()
            self.assertEqual(record['results'], [item('login', 1)])

    def test_concurrent_conflicting_submissions_commit_once(self):
        self.plan()
        with ThreadPoolExecutor(max_workers=2) as pool:
            states = list(pool.map(lambda v: self.record(1, item('checkout', v), item('search')).status_code,
                                   [0, 1]))
        self.assertEqual(sorted(states), [200, 409])
        self.assertEqual(len(self.read(1).json()['results']), 2)

    def test_concurrent_modes_keep_both_snapshots(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            states = list(pool.map(lambda mode: self.plan(mode=mode).status_code, ['any', 'change']))
        self.assertEqual(states, [200, 200])
        self.assertEqual(self.read(1).json()['modes'], ['any', 'change'])

    def test_explicit_database_never_falls_back(self):
        with patch.dict(os.environ, {'FIRSTFAIL_DATABASE_URL': ''}):
            with self.assertRaises(ValueError):
                database_url()
        self.assertEqual(database_url('postgresql://localhost/firstfail').drivername, 'postgresql+psycopg')
        with self.assertRaises(ValueError):
            database_url('mysql://localhost/example')


if __name__ == '__main__':
    unittest.main()
