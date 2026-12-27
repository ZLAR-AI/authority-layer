from contextlib import contextmanager

from authority.codec import Unavailable, digest, wall
from authority.record import Entrance, Register, ordered, receipt_ok
from .common import Live


class BudgetUnreadable(Live):
    def configure(self, t):
        t['lines']['north']['attention'] = 4
        t['limits']['period'] = 240000

    @contextmanager
    def budget_fault(self, previous=None):
        with ordered(self.path), self.r._connection() as db:
            state, _ = self.r._latest(db)
            original, = db.execute('SELECT body FROM image WHERE singleton=1').fetchone()
            current = state['pressure'].pop('north')
            if previous is not None:
                self.assertLess(previous['charged'], current['charged'])
                state['pressure']['north'] = previous
            changed = self.r._encrypt('image', state)
            db.execute('UPDATE image SET body=? WHERE singleton=1', (changed,))
        try:
            yield
        finally:
            with ordered(self.path), self.r._connection() as db:
                restored = db.execute('UPDATE image SET body=? WHERE singleton=1 AND body=?',
                                      (original, changed))
                self.assertEqual(restored.rowcount, 1)

    def request(self, path):
        body = self.body('next-'+path, path=path, delay=90000, window=180000)
        ticket = self.d.keys['requester'].sign('attention', dict(
            book=self.r.book, caller=self.k('requester'), request=digest(body),
            id='place-'+path, until=wall()+120000))
        return self.packet('requester', 'ask', request=body, ticket=ticket)

    def test_missing_or_stale_shared_allowance_stops_both_paths_and_preserves_a_waiting_stop(self):
        pair = self.body('pair', path='counter', batch=2, delay=3500, window=180000)
        first = self.approve(pair, by=('da', 'db'))
        self.enter(first, pair)
        row = pair['batch'][1]
        delivery = self.packet('courier', 'deliver', ask=first, row=row['id'], content=digest(row))
        prior = self.s()['pressure']['north']
        self.assertEqual(prior['charged'], 1)

        paths = self.t['lines']['north']['paths']
        self.assertEqual(paths, ['counter', 'online'])
        commits = []
        for path in paths:
            body = self.body(path, path=path, delay=90000, window=180000)
            ask = self.offer(body)
            self.vote(ask, body, 'da')
            basis = self.vote(ask, body, 'db')
            commits.append(self.packet('requester', 'commit', ask=ask, basis=basis))
        counter, online = map(self.request, paths)
        account = self.packet('da', 'allowance', line='north')
        other_line = self.packet('da', 'allowance', line='own')
        probes = [account, other_line, counter, online, *commits, delivery]
        before = self.r.audit()
        self.assertEqual((before['promised'], before['localEntries']), (2, 1))

        for replacement in (None, prior):
            with self.budget_fault(replacement):
                for packet in probes:
                    with self.assertRaisesRegex(Unavailable, 'unconfirmed state'):
                        self.r.submit(packet)
            self.assertEqual(Register(self.path, self.d.pw).audit(), before)
            for packet in probes:
                self.assertIsNone(self.r.receipt(digest(packet)))

        self.assertEqual(self.send(other_line)['spent'], 0)
        self.assertEqual(self.send(account)['spent'], 3)
        for path, packet in zip(paths, commits):
            self.assertEqual(self.send(packet)['rows'], [path+'-0'])
        self.assertEqual(self.send(counter)['ask'], digest(counter))
        self.send(online, 'held')
        self.assertEqual(self.d.last['reason'], 'allowance delay')
        full = self.act('da', 'allowance', line='north')
        self.assertEqual((full['spent'], full['limit']), (4, 4))
        saved = self.r.audit()
        self.assertEqual((saved['promised'], saved['localEntries']), (4, 1))

        stop = self.packet('db', 'stop', line='north')
        resume = self.packet('requester', 'next-in-line', line='north')
        with self.budget_fault():
            for packet in (resume, delivery):
                with self.assertRaisesRegex(Unavailable, 'unconfirmed state'):
                    self.r.submit(packet)
            slip = Entrance(self.path).leave(stop)
            self.assertEqual((slip['copies'], slip['entry'], slip['effect']),
                             (2, 'unconfirmed', 'unconfirmed'))
            with self.assertRaisesRegex(Unavailable, 'unconfirmed state'):
                self.r.submit(delivery)

        reopened = Register(self.path, self.d.pw)
        self.assertEqual(reopened.audit(), {**saved, 'inbox':1})
        for packet in (stop, resume, delivery):
            self.assertIsNone(reopened.receipt(digest(packet)))
        self.send(delivery, 'refused')
        self.assertEqual(self.d.last['reason'], 'no live reservation')
        receipt = reopened.receipt(digest(stop))
        self.assertTrue(receipt_ok(receipt, self.r.pins['services'][0], self.r.book, stop))
        self.assertEqual(receipt['body']['status'], 'ok')
        self.assertLess(receipt['body']['seq'], self.d.last['seq'])
        self.assertCountEqual(receipt['body']['entries'], ['pair-1', 'counter-0', 'online-0'])
        self.assertEqual(self.act('da', 'allowance', line='north')['charges'], full['charges'])
        state = self.s()
        queued, = state['pressure']['north']['waiting']
        self.assertEqual((queued['act'], queued['state']), (digest(online), 'concluded by refusal'))
        self.assertEqual(set(state['no']['north']), {self.k('b')})
        self.assertEqual({e['id']:e['kind'] for e in state['entries']},
                         {'pair-0':'fulfilled', 'pair-1':'released',
                          'counter-0':'released', 'online-0':'released'})
        self.assertEqual(reopened.outstanding()['body']['unresolved'], [])
        self.assertEqual(reopened.audit()['inbox'], 0)
