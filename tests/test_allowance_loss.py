import shutil

from authority.codec import digest, wall
from authority.record import Register, receipt_ok
from .common import Live
from .test_standing import earlier


class AllowanceLoss(Live):
    def configure(self, t):
        now = wall()
        lease = {'by': self.k('requester'), 'count': 1, 'cap': 6, 'from': now,
                 'until': now + 300000, 'step': 60000}
        terms = {'id': 'shared', 'person': self.k('a'), 'operator': self.k('requester'),
                 'line': 'north', 'recipient': self.k('recipient'),
                 'description': 'Place local notes through either entrance.',
                 'from': now, 'end': now + 180000, 'idle': 160000,
                 'cap': 6, 'count': 8, 'each': 2, 'lease': lease, 'parent': None}
        t['existing']['instructions']['shared'] = earlier(self.d, 'a', 'instruction', terms)

    def present(self, desk, packet, status='ok'):
        proof = desk.submit(packet)
        self.assertTrue(receipt_ok(proof, self.r.pins['services'][0], self.r.book, packet))
        self.assertEqual(proof['body']['status'], status, proof['body']['reason'])
        if status != 'refused':
            self.assertEqual(desk.receipt(digest(packet)), proof)
        return proof['body']

    def account(self, desk, completed, outstanding, pending):
        reading = self.present(desk, self.packet('da', 'declared-authority'))['result']
        rows = {row['ref']: row for row in reading['rows']}
        line = rows['north/line']
        self.assertEqual(line['paths'], ['counter', 'online'])
        self.assertCountEqual(line['pending'], pending)
        self.assertEqual((line['exposure']['used'], line['exposure']['held']), (completed, outstanding))
        shared = rows['north/instruction/shared']
        self.assertEqual(shared['renewals'], 1)
        self.assertEqual(shared['exposure'], dict(completed=completed, outstanding=outstanding,
                         remaining=6-completed-outstanding, usedCount=completed//2,
                         pendingCount=len(pending), remainingCount=8-completed//2-len(pending)))
        return shared['history']

    def test_missing_allowance_store_blocks_both_paths_and_restores_only_the_unused_units(self):
        prior = self.body('earlier', path='counter', batch=2, units=2, delay=3000,
                          window=120000, instruction='shared')
        ask = self.approve(prior, by=('da', 'db'))
        self.enter(ask, prior)
        row = prior['batch'][1]
        delivery = self.packet('courier', 'deliver', ask=ask, row=row['id'], content=digest(row))
        instruction = self.s()['instructions']['shared']
        renewed = self.act('requester', 'renew', instruction='shared', terms=instruction['sealed'],
                           oldEnd=instruction['end'], newEnd=instruction['end']+60000)
        self.assertEqual((renewed['completed'], renewed['outstanding'], renewed['remaining']), (2, 2, 2))

        requests = {}
        for path in ('counter', 'online'):
            body = self.body(path, path=path, units=2, delay=60000,
                             window=120000, instruction='shared')
            reference = self.offer(body)
            self.vote(reference, body, 'da')
            basis = self.vote(reference, body, 'db')
            requests[path] = self.packet('requester', 'commit', ask=reference, basis=basis)

        history = self.account(self.r, 2, 2, ['earlier-1'])
        before = self.r.audit()
        folder = shutil.copytree(self.path, self.path.parent / 'interrupted')
        interrupted = Register(folder, self.d.pw)
        self.assertEqual(interrupted.audit(), before)
        store = folder / 'destination.sqlite'
        away = self.path.parent / 'withheld.sqlite'
        inquiry = self.packet('da', 'declared-authority')
        attempts = [inquiry, *requests.values(), delivery]
        store.rename(away)
        try:
            for packet in attempts:
                with self.assertRaises(FileNotFoundError) as missing:
                    interrupted.submit(packet)
                self.assertEqual(missing.exception.filename, str(store))
            self.assertFalse(store.exists())
        finally:
            away.rename(store)

        restored = Register(folder, self.d.pw)
        self.assertEqual(restored.audit(), before)
        for packet in attempts:
            self.assertIsNone(restored.receipt(digest(packet)))
        self.assertEqual(self.account(restored, 2, 2, ['earlier-1']), history)

        ready = Register(shutil.copytree(self.path, self.path.parent / 'ready'), self.d.pw)
        self.assertEqual(self.present(ready, delivery)['entries'], ['earlier-1'])
        self.account(ready, 4, 0, [])
        self.assertEqual(ready.audit()['localReplay'], 'matched')

        for desk, first, second in ((self.r, 'counter', 'online'), (restored, 'online', 'counter')):
            with self.subTest(first=first):
                accepted = self.present(desk, requests[first])
                self.assertEqual(accepted['result']['rows'], [first+'-0'])
                self.assertEqual(accepted['result']['effect'], 'none yet')
                held = self.present(desk, requests[second], 'held')
                self.assertEqual(held['reason'], 'standing allowance exhausted')
                self.assertEqual(held['entries'], [])
                self.account(desk, 2, 4, ['earlier-1', first+'-0'])
                blocked = self.present(desk, delivery, 'held')
                self.assertEqual((blocked['reason'], blocked['entries']), ('new review required', []))
                reopened = Register(desk.folder, self.d.pw)
                self.account(reopened, 2, 4, ['earlier-1', first+'-0'])
                final = reopened.audit()
                self.assertEqual((final['promised'], final['localEntries'], final['localReplay']),
                                 (3, 1, 'matched'))

        self.vote(ask, prior, 'da')
        self.vote(ask, prior, 'db')
        fresh = self.packet('courier', 'deliver', ask=ask, row=row['id'], content=digest(row))
        entered = self.present(self.r, fresh)
        self.assertEqual(entered['entries'], ['earlier-1'])
        self.assertEqual(self.present(self.r, fresh, 'refused')['entries'], [])
        self.assertEqual(self.r.receipt(digest(fresh))['body'], entered)
        self.account(self.r, 4, 2, ['counter-0'])
        self.assertEqual(Register(self.path, self.d.pw).audit()['localEntries'], 2)
