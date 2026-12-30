"""Expose the frozen experiments to standard unittest discovery."""
import sys
import unittest
from pathlib import Path

RESEARCH = Path(__file__).resolve().parents[1] / 'research'


def load_tests(loader, tests, pattern):
    # Preserve historical module names and test IDs for saved queues.
    sys.path.insert(0, str(RESEARCH))
    tests.addTests(unittest.TestLoader().discover(str(RESEARCH / 'tests'), pattern=pattern or 'test*.py'))
    return tests
