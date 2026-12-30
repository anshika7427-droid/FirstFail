"""Execute only test cases discovered in the trusted local FirstFail suites."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
slot = threading.Lock()


def flatten(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from flatten(case)
        else:
            yield case


def worker(names):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / 'research'))
    cases = {}
    for directory in (ROOT / 'research' / 'tests', ROOT / 'tests'):
        loader = unittest.TestLoader()
        suite = loader.discover(str(directory), pattern='test_phase[1-8].py')
        if loader.errors:
            raise RuntimeError('Discovery failed')
        cases.update((case.id(), case) for case in flatten(suite))
    if names is None:
        return list(cases)
    if not set(names).issubset(cases):
        return None
    class TimedResult(unittest.TestResult):
        def startTest(self, test):
            super().startTest(test)
            self.start = time.perf_counter()

        def stopTest(self, test):
            elapsed = time.perf_counter() - self.start
            failed = any(getattr(item, 'test_case', item) is test
                         for item, _ in self.errors + self.failures)
            results.append(dict(name=test.id(), verdict=int(failed),
                                duration_ms=max(1, round(elapsed * 1000))))
            super().stopTest(test)

    results = []
    result = TimedResult()
    unittest.TestSuite(cases[name] for name in names).run(result)
    if (result.skipped or result.unexpectedSuccesses or
            [r['name'] for r in results] != names or
            any(getattr(case, 'test_case', case).id() not in cases for case, _ in result.errors)):
        raise RuntimeError('Incomplete suite or fixture failure')
    return results


def execute(names=None):
    from fastapi import HTTPException
    if not slot.acquire(blocking=False):
        raise HTTPException(409, 'Another suite is running. Try again shortly.')
    try:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('FIRSTFAIL_')}
        proc = subprocess.run([sys.executable, '-I', __file__], cwd=ROOT, env=env,
                              input=json.dumps(names), capture_output=True,
                              text=True, timeout=100, check=True)
        values = json.loads(proc.stdout)
        if values is None:
            raise HTTPException(422, 'Only discovered FirstFail tests can run here. Use Record results for external tests.')
        return values
    except (subprocess.SubprocessError, ValueError, OSError) as exc:
        raise HTTPException(503, 'Runner failed or timed out. No results saved.') from exc
    finally:
        slot.release()


if __name__ == '__main__':
    with contextlib.redirect_stdout(sys.stderr):
        output = worker(json.load(sys.stdin))
    print(json.dumps(output))
