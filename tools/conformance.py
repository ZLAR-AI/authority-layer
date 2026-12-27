"""Run live fixtures serially and compare detached replays with their original states."""
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import multiprocessing
import os
import time
from traceback import format_exception
from unittest import TestResult

from authority.codec import digest
from tests.common import Live
from tools.withhold import name, replay, source


class Results(TestResult):
    def __init__(self, pool):
        super().__init__()
        self.pool = pool
        self.pending = deque()
        self.started = set()
        self.recorded = set()
        self.passed = set()
        self.operations = Counter()
        self.statuses = Counter()
        self.replays = Counter()
        self.matches = set()
        self.comparison_errors = []
        self.empty = self.damaged = self.standalone = 0

    def startTest(self, test):
        super().startTest(test)
        assert test.id() not in self.started, test.id()
        self.started.add(test.id())
        self.start = time.monotonic()
        self.trace = '-'

    def record(self, test):
        key = test.id()
        assert key not in self.recorded, key
        self.recorded.add(key)
        if test.damaged:
            self.damaged += 1
            return
        register = test.d.r
        state, events = source(register)
        if not events:
            self.empty += 1
            return
        # Compare runs without publishing keys, packet contents or timestamps.
        shape = [(name(e), e['receipt']['body']['status'], len(e['receipt']['body']['entries']))
                 for e in events]
        self.trace = hashlib.sha256(json.dumps(shape, separators=(',', ':')).encode()).hexdigest()
        self.operations.update(name(event) for event in events)
        self.statuses.update(event['receipt']['body']['status'] for event in events)
        expected = digest(state)
        future = self.pool.submit(replay, register.pins, expected, events, key, not test.active)
        self.pending.append((key, expected, future))

    def collect(self, finish=False):
        while self.pending and (finish or len(self.pending) > 12 or self.pending[0][2].done()):
            key, expected, job = self.pending.popleft()
            try:
                trial = job.result()
                assert trial and trial['case'] == key and key not in self.matches
                assert trial['baselineState'] == expected
                assert trial['pairs'] == trial['singles'] * (trial['singles'] - 1) // 2
                for metric in ('runs', 'events', 'singles', 'pairs'):
                    self.replays[metric] += trial[metric]
                self.matches.add(key)
            except Exception as error:
                self.comparison_errors.append(key)
                print('REPLAY ERROR', key, ''.join(format_exception(error)), flush=True)

    def addSuccess(self, test):
        super().addSuccess(test)
        if isinstance(test, Live):
            assert test.id() in self.recorded, test.id()
        else:
            self.standalone += 1
        self.passed.add(test.id())

    def stopTest(self, test):
        super().stopTest(test)
        state = 'PASS' if test.id() in self.passed else 'CHECK'
        print(f'{self.testsRun:3d} {state} {time.monotonic()-self.start:6.2f}s {test.id()} {self.trace}', flush=True)
        self.collect()


def exercise(suite):
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1),
                             mp_context=multiprocessing.get_context('spawn')) as pool:
        results = Results(pool)
        original = Live.tearDown

        def measured(test):
            original(test)
            results.record(test)

        Live.tearDown = measured
        try:
            suite(results)
        finally:
            Live.tearDown = original
            results.collect(finish=True)
    return results
