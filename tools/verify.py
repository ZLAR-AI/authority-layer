"""Verify local interfaces, fixtures and omission replays. Run with python3 -B -m tools.verify."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest

from authority.kernel import load_operations, OPS
from authority.powers import ELIGIBLE
from authority.terms import APPLICATIONS, CLOSED, FENCES, STATUS
from tools.conformance import exercise

ROOT = Path(__file__).resolve().parents[1]


def fixture_ids(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from fixture_ids(test)
        else:
            yield test.id()


def inputs():
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).digest()
            for folder in ('authority', 'tests', 'tools', 'ports', 'mechanisms')
            for path in (ROOT / folder).rglob('*') if path.suffix in ('.py', '.json')}


def read_index(path):
    def unique(pairs):
        data = dict(pairs)
        assert len(data) == len(pairs), 'duplicate index entry'
        return data
    return json.loads((ROOT / path).read_bytes(), object_pairs_hook=unique)


def main():
    if not __debug__ or sys.flags.optimize:
        raise SystemExit('Run without Python optimization so every assertion executes.')
    if len(sys.argv) != 1:
        raise SystemExit('Run the full suite with python3 -B -m tools.verify')
    os.umask(0o077)
    start = time.monotonic()
    before = inputs()
    load_operations()
    operations = read_index('ports/operations.json')
    assert operations == {k: f'{fn.__module__}.{fn.__name__}' for k, fn in OPS.items()}
    assert len(operations) == 263 and not ELIGIBLE
    assert len(CLOSED) == 53 and len(FENCES) == 5 and FENCES < CLOSED
    assert len(APPLICATIONS) == 7 and all(v[1] == STATUS for v in APPLICATIONS.values())
    fixtures = read_index('mechanisms/fixtures.json')
    modules = {'authority.' + p.stem for p in (ROOT / 'authority').glob('*.py')}
    for key, targets in fixtures.items():
        assert targets and targets == sorted(set(targets)) and set(targets) <= modules, key
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / 'tests'), top_level_dir=str(ROOT))
    if loader.errors:
        raise RuntimeError(loader.errors)
    ids = list(fixture_ids(suite))
    assert len(ids) == len(set(ids)) == 802 and set(ids) == set(fixtures)
    print(f'Indexes match {len(ids)} fixtures and {len(operations)} operations.', flush=True)
    result = exercise(suite)
    for case, trace in result.failures + result.errors:
        print(case.id(), trace, flush=True)
    missing = sorted(set(operations) - result.operations.keys())
    print('Tests', result.testsRun, 'passed', len(result.passed), 'failures', len(result.failures),
          'errors', len(result.errors), 'skipped', len(result.skipped),
          'expected failures', len(result.expectedFailures), 'unexpected successes', len(result.unexpectedSuccesses))
    print('Observed operations', len(operations) - len(missing), 'missing', missing)
    print('Recorded statuses', dict(sorted(result.statuses.items())))
    print('Live fixtures', len(result.recorded), 'empty journals', result.empty,
          'intentional damage', result.damaged, 'standalone', result.standalone)
    print('Matched baselines', len(result.matches), 'comparison errors', len(result.comparison_errors),
          'replay totals', dict(sorted(result.replays.items())))
    assert before == inputs(), 'Implementation, fixture or index changed during verification'
    if (not result.wasSuccessful() or result.skipped or result.expectedFailures or
            result.passed != set(ids) or result.comparison_errors or missing or
            len(result.matches) != 784 or result.empty != 9 or
            len(result.recorded - result.matches) != result.empty + result.damaged):
        raise SystemExit(1)
    print(f'PASS in {time.monotonic()-start:.2f}s')


if __name__ == '__main__':
    main()
