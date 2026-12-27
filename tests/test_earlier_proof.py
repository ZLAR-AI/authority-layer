from copy import deepcopy
from pathlib import Path

from authority.codec import digest, verifies
from authority.kernel import decide
from authority.record import Register, established, receipt_ok, sample, valid_packet
from tools.withhold import source
from .common import Live, after


class EarlierProof(Live):
    def test_restored_witness_and_one_unchanged_reading_at_the_first_settlement(self):
        body = self.body('prior', delay=4200, window=15000, draws={'ink': 'full'})
        ask = self.approve(body)
        row, = body['batch']
        key = row['id']
        before = self.r.audit()
        saved = self.s()
        claim = saved['manifest'][key]
        self.assertEqual((claim['ask'], claim['content']), (ask, digest(row)))
        self.assertEqual((before['promised'], before['localEntries']), (1, 0))
        self.assertEqual(saved['exposure']['own']['held'], 1)
        self.assertEqual(saved['reserves']['ink']['reserved'], 3)
        origin, floor = saved['pins']['created'], saved['times']
        tolerance = self.t['limits']['tolerance']

        witness = self.path / 'witness.sqlite'
        away = witness.with_suffix('.absent')
        witness.rename(away)
        try:
            after(2 * tolerance + 50)
            during = sample()
            for read in (self.r.reconcile, self.r.outstanding):
                with self.assertRaises(FileNotFoundError) as error:
                    read()
                self.assertEqual(Path(error.exception.filename), witness)
            self.assertFalse(witness.exists())
        finally:
            away.rename(witness)

        self.r = self.d.r = Register(self.path, self.d.pw)
        self.assertEqual(self.r.audit(), before)
        restored = self.s()
        self.assertEqual(restored, saved)
        inventory = self.r.outstanding()
        service = self.r.pins['services'][0]
        self.assertTrue(verifies(inventory, service, 'evidence-inventory'))
        debt, = inventory['body']['unresolved']
        self.assertEqual((debt['row'], debt['committed'], debt['status']), (key, claim['at'], 'unresolved'))
        self.assertFalse(inventory['body']['authority'])

        self.r.reconcile()
        fresh = self.offer(self.body('later', delay=4200), 'da')
        live, events = source(self.r)
        settle, request = events[restored['seq']:]
        self.assertEqual([e['act']['body']['op'] for e in (settle, request)], ['settle-due', 'ask'])
        self.assertEqual(request['receipt']['body']['result']['ask'], fresh)
        self.assertEqual(live['asks'][ask]['state'], 'reserved')
        self.assertFalse(live['entries'] or live['failures'])
        for event in (settle, request):
            self.assertTrue(valid_packet(event['act'], self.r.book))
            self.assertTrue(receipt_ok(event['receipt'], service, self.r.book, event['act']))
            self.assertEqual(event['receipt']['body']['status'], 'ok')
            self.assertFalse(event['receipt']['body']['entries'])
        self.assertLess(request['clocks'][0] + tolerance, min(row['until'], claim['expires']))

        def no_store(*args):
            self.fail('unexpected custody access in detached comparison')

        for i in range(len(floor)):
            with self.subTest(stale=i):
                def stale(observed):
                    self.assertTrue(established(origin, floor, observed, tolerance))
                    readings = list(observed)
                    readings[i] = floor[i]
                    self.assertTrue(all(a >= b for a, b in zip(readings, floor, strict=True)))
                    self.assertFalse(established(origin, floor, readings, tolerance))
                    return readings

                gap = stale(during)
                first = stale(settle['clocks'])
                self.assertTrue(all(a >= b for a, b in zip(first, gap, strict=True)))
                trial, reply, shares = decide(deepcopy(restored), settle['act'], settle['arrival'], first, no_store)
                self.assertFalse(shares or trial['clock'] or reply['result']['authority'])
                self.assertEqual((reply['status'], reply['entries']), ('ok', [key]))
                release, = trial['entries']
                self.assertEqual((release['ask'], release['source']), (ask, claim['basis']))
                self.assertEqual((release['kind'], release['why'], release['effect']), ('released', 'time failed', None))
                self.assertEqual(release['seq'], restored['seq'] + 1)
                self.assertEqual(trial['times'][i], floor[i])
                self.assertEqual(trial['asks'][ask]['state'], 'closed')
                self.assertEqual([trial['exposure']['own'][k] for k in ('held', 'bound', 'used')], [0, 0, 0])
                self.assertEqual([trial['reserves']['ink'][k] for k in ('reserved', 'spent')], [0, 0])
                self.assertEqual({f['line'] for f in trial['failures'].values()}, set(self.t['lines']))
                refused, answer, shares = decide(deepcopy(trial), request['act'], request['arrival'],
                                                 stale(request['clocks']), no_store)
                self.assertFalse(shares or refused['clock'] or answer['entries'])
                self.assertEqual((answer['status'], answer['reason']), ('held', 'time not established'))
                self.assertNotIn(fresh, refused['asks'])
                self.assertEqual(refused['entries'], [release])
                self.assertEqual(refused['failures'], trial['failures'])

        self.assertEqual(self.s(), live)
        self.assertEqual(self.r.audit()['localEntries'], 0)
