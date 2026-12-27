from contextlib import contextmanager, ExitStack
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from authority.codec import digest, encode, private_dir, verifies, wall
from authority.record import Register, receipt_ok
from authority.screen import StopScreen
from tools.withhold import source
from .common import Live, after


def inventory(register, *, directory_times=True):
    root = register.folder
    return {p.relative_to(root): (p.stat().st_mode,
                                  p.stat().st_mtime_ns if directory_times or p.is_file() else None,
                                  hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None)
            for p in root.rglob('*')}


@contextmanager
def offline():
    with ExitStack() as stack:
        guards = [stack.enter_context(patch(name, side_effect=AssertionError(name)))
                  for name in ('builtins.open', 'io.open', 'os.open', 'sqlite3.connect')]
        yield
        for guard in guards:
            guard.assert_not_called()


class _Comparison(Live):
    def present(self, register, packet, status):
        receipt = register.submit(packet)
        self.assertTrue(receipt_ok(receipt, register.pins['services'][0], register.book, packet))
        self.assertEqual(receipt['body']['status'], status)
        return receipt['body']

    def compare(self, *, directory_times):
        def capture(register):
            return inventory(register, directory_times=directory_times)

        body = self.body('pair', 'counter', batch=2, delay=3200)
        first, last = body['batch']
        ask = self.offer(body)
        query = self.packet('da', 'review-ask', ask=ask)
        reply = self.r.response(query)
        review = reply['body']['result']
        view = review['view']
        after(max(0, review['step']['earliest'] + 5 - wall()))
        choice = dict(ask=ask, review=digest(query), shown=digest(view), until=last['until'])
        self.d.guard('a', 'yes', digest(query), choice)
        self.act('da', 'yes', **choice)
        self.vote(ask, body, 'db')
        commitment = self.act('requester', 'commit', ask=ask, basis=view['authority'])
        self.assertEqual(commitment['recall'], view['windows'])
        self.enter(ask, body, atEntry=False, want='held')
        self.assertEqual(self.d.last['reason'], 'outside the approved entry window')
        self.assertLess(self.d.last['at'], first['earliest'])

        control = Register(shutil.copytree(self.path, self.path.parent / 'untouched'), self.d.pw)
        pair = self.r, control
        state, journal = source(control)
        baseline = capture(control)
        self.assertEqual(capture(self.r), baseline)
        self.assertEqual(source(self.r), (state, journal))
        self.assertEqual(state['asks'][ask]['state'], 'reserved')
        self.assertEqual(state['asks'][ask]['votes'][self.k('a')]['shown'], digest(view))
        self.assertEqual(state['terms']['roles'], self.t['roles'])
        self.assertFalse(state['entries'])
        self.assertLess(wall(), first['earliest'])
        with offline():
            screen = StopScreen.from_review(self.r.pins, query, reply, first['id'])
            expected = screen.open()
        scope = expected['scope']
        self.assertEqual(scope['line'], 'north')
        self.assertCountEqual(scope['covered'], ['counter', 'online'])
        self.assertCountEqual(scope['outside'], ['south', 'annex', 'desk'])
        self.assertEqual(expected['button'], 'Stop the next action')
        self.assertEqual(expected['effectUntil'], first['until'])
        for edge in (None, first['earliest'] + self.t['limits']['tolerance'] + 10):
            if edge is not None:
                after(max(0, edge - wall()))
            with offline():
                for _ in range(64):
                    local = screen.open()
                    self.assertEqual(local, expected)
                    local['scope']['covered'].clear()
                    local['access'].clear()
                    local['button'] = 'unsent draft'
            for desk in pair:
                self.assertEqual(capture(desk), baseline)
                self.assertEqual(source(desk), (state, journal))

        check = self.packet('requester', 'show-work', ask=ask)
        answers = [desk.response(check) for desk in pair]
        self.assertEqual(*answers)
        self.assertTrue(verifies(answers[0], self.r.pins['services'][0], 'caller-reply'))
        self.assertEqual(answers[0]['body']['status'], 'ok')
        deliver = self.packet('courier', 'deliver', ask=ask, row=first['id'], content=digest(first))
        arrivals = [self.present(desk, deliver, 'ok')['result'] for desk in pair]
        for arrival in arrivals:
            self.assertEqual(arrival['recall'], view['windows'][0])
            self.assertGreaterEqual(arrival['effect'], first['earliest'])
            self.assertLess(arrival['effect'], first['until'])
            window = arrival['window']
            self.assertEqual(window['admission'][0], arrival['effect'])
            self.assertEqual(window['expires'], first['until'])
            self.assertLess(window['through'], window['expires'])
            for stage in ('admission', 'staged', 'observed'):
                self.assertGreaterEqual(window[stage][0], first['earliest'])
                self.assertLessEqual(window[stage][0], window['through'])
        self.assertEqual(arrivals[0]['window']['meaning'], arrivals[1]['window']['meaning'])
        self.assertEqual(*[{k:v for k,v in r.items() if k not in ('effect', 'window')} for r in arrivals])

        before = [(capture(desk), source(desk)) for desk in pair]
        after(self.t['limits']['tolerance'] + 10)
        if not directory_times:
            folder = self.path / 'second'
            stat = folder.stat()
            os.utime(folder, ns=(stat.st_atime_ns, stat.st_mtime_ns - 10_000_000_000))
            self.assertNotEqual(folder.stat().st_mtime_ns, stat.st_mtime_ns)
        key = self.d.keys['da']
        with offline():
            self.assertEqual(screen.open(), expected)
            stop = screen.sign(key)
            self.assertEqual(screen.signed_view(stop)['state'], 'unconfirmed')
        retry = self.packet('courier', 'deliver', ask=ask, row=last['id'], content=digest(last))
        for desk, arrival, snapshot in zip(pair, arrivals, before, strict=True):
            self.assertEqual((capture(desk), source(desk)), snapshot)
            prior = snapshot[1][0]
            for field in ('manifest', 'routeLedger', 'routing', 'pressure', 'devices'):
                self.assertEqual(prior[field], state[field])
            self.assertEqual(prior['asks'][ask]['votes'], state['asks'][ask]['votes'])
            result = self.present(desk, stop, 'ok')['result']
            self.assertEqual(result['effective'], stop['body']['at'])
            self.assertEqual(result['repeatCost'], 0)
            self.assertTrue(result['newEffect'])
            for field in ('covered', 'outside', 'wording'):
                self.assertEqual(result[field], scope[field])
            self.present(desk, retry, 'refused')
            for row, outcome in ((first, 'entered'), (last, 'prevented')):
                reading = StopScreen.from_review(desk.pins, query, reply, row['id'])
                final = reading.check(key, stop, desk.response)
                self.assertTrue(final['recordedStop'])
                self.assertEqual((final['state'], final['signedAt']), (outcome, stop['body']['at']))
                if row == first:
                    self.assertEqual(final['dispositionAt'], arrival['effect'])
                    self.assertEqual(final['stopComparedToEntry'], 'later')
            end, _ = source(desk)
            self.assertEqual(end['no']['north'], {self.k('a'):digest(stop)})
            self.assertFalse(end['no']['own'] or end['no']['east'])
            self.assertEqual(end['pressure']['north']['charged'], state['pressure']['north']['charged'])
            self.assertEqual([(x['id'], x['kind']) for x in end['entries']],
                             [(first['id'], 'fulfilled'), (last['id'], 'released')])
            for who, expected_kinds in [('a', ['destination entry', 'destination entry', 'stop',
                                                 'confirmed local copies']),
                                        ('b', ['destination entry', 'destination entry']), ('c', [])]:
                updates = [m for m in end['notices'].get(self.k(who), []) if m['seq'] > state['seq']]
                self.assertEqual([m['kind'] for m in updates], expected_kinds)
                if who == 'b':
                    for value in (self.k('a'), self.k('da'), digest(stop)):
                        self.assertNotIn(value.encode(), encode(updates))
            self.assertEqual(desk.audit()['localReplay'], 'matched')


class DeliberationPair(_Comparison):
    def desk_parent(self):
        return private_dir(Path(tempfile.gettempdir()).resolve())

    def test_private_rehearsal_and_untouched_copy_keep_the_same_window_and_powers(self):
        self.compare(directory_times=True)


class WorkingFolder(_Comparison):
    def test_directory_time_change_leaves_the_same_window_and_powers_at_the_working_desk(self):
        self.compare(directory_times=False)
