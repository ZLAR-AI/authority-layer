from copy import copy
import shutil

from authority.client import checked_act, checked_reply
from authority.codec import Invalid, digest, encode, nonce, wall
from authority.preparation import Original, paid, place
from authority.record import Register, receipt_ok
from .common import Live, after


class OriginalQuiet(Live):
    def configure(self, terms):
        terms['limits']['notice'] = 120000

    def original(self):
        body = self.body('private', 'counter', delay=90000, window=150000)
        pins, caller = self.r.pins, self.k('requester')
        proof = self.d.keys['requester'].sign('attention', place(pins, body, caller, nonce(), wall()+60000))
        packet = self.packet('requester', 'ask', **paid(pins, body, caller, caller, proof))
        original = Original(pins, packet, self.r.response(packet))
        self.assertEqual(original.caller, caller)
        self.assertEqual(original.reservation(), dict(ask=digest(packet), basis={'original':digest(body)}))
        commit = self.packet('requester', 'commit', **original.reservation())
        self.assertEqual(checked_act(pins, commit, 'commit', caller), original.reservation())
        ask = self.s()['asks'][original.ident]
        self.assertFalse(ask['traces'] or ask['votes'])
        return original, commit

    def read(self, desk, packet, want):
        signed = desk.r.response(packet)
        reply = checked_reply(desk.r.pins, signed, packet)
        self.assertEqual(signed['kind'], 'caller-reply')
        self.assertEqual(set(reply), {'book','request','status','reason','result'})
        self.assertEqual(reply['status'], want)
        return signed

    def history(self, original, name, voters):
        desk = copy(self.d)
        desk.path = shutil.copytree(self.path, self.path.parent / name)
        desk.r = Register(desk.path, desk.pw)
        ask = original.ident
        if name == 'declined':
            desk.act('da', 'no', line='north')
            self.assertIn(self.k('a'), desk.state()['no']['north'])
        elif name == 'deferred':
            desk.act('a', 'defer', until=None)
            self.assertGreater(desk.state()['people'][self.k('a')]['defer'], wall())
        elif name in ('review-only', 'reject-set'):
            seen = desk.act('da', 'review-ask', ask=ask)
            result = desk.act('da', name, ask=ask, review=seen['review'], shown=digest(seen['view']))
            self.assertEqual(result['decision'], name == 'reject-set')
            self.assertTrue(desk.state()['review'][seen['review']]['used'])
        for person in voters:
            device = 'd' + person
            seen = desk.act(device, 'review-ask', ask=ask)
            after(max(0, seen['step']['earliest'] + 5 - wall()))
            data = dict(ask=ask, review=seen['review'], shown=digest(seen['view']),
                        until=original.body['batch'][0]['until']+5000)
            desk.guard(person, 'yes', seen['review'], data)
            desk.act(device, 'yes', **data)
        record = desk.state()['asks'][ask]
        self.assertEqual(set(record['votes']), {self.k(person) for person in voters})
        self.assertEqual(record['state'], 'closed' if name in ('declined','reject-set') else 'asked')
        return desk

    def test_identical_original_commit_hides_handling_until_unanimous_reservation(self):
        original, commit = self.original()
        before, later = [self.packet('requester', 'show-work', **original.target()) for _ in range(2)]
        bulletins = held = None
        for name, voters in [('silent',''), ('declined',''), ('deferred',''), ('review-only',''),
                             ('reject-set',''), ('first','a'), ('second','b'), ('both','ab')]:
            with self.subTest(history=name):
                desk = self.history(original, name, voters)
                first = self.read(desk, before, 'ok')
                signed = self.read(desk, commit, 'ok' if name == 'both' else 'held')
                last = self.read(desk, later, 'ok')
                observed = encode([first, last])
                if name == 'silent':
                    bulletins, held = observed, encode(signed)
                    self.assertEqual(first['body']['result']['state'], 'under consideration')
                    self.assertEqual(signed['body']['reason'], 'no reservation confirmed by this reply')
                    self.assertEqual(signed['body']['result'], {'next':'Use show-work for the dated outcome.'})
                self.assertEqual(observed, bulletins)
                raw = desk.r.receipt(digest(commit))
                self.assertTrue(receipt_ok(raw, desk.r.pins['services'][0], desk.r.book, commit))
                state = desk.state()
                self.assertFalse(state['entries'])
                if name == 'both':
                    self.check_reservation(original, commit, signed, raw['body'], state)
                else:
                    self.assertEqual(encode(signed), held)
                    self.assertEqual(raw['body']['status'],
                                     'refused' if name in ('declined','reject-set') else 'held')
                    self.assertFalse(state['manifest'])
                    self.assertEqual(state['exposure']['north']['held'], 0)
                self.assertEqual(Register(desk.path, desk.pw).audit()['localReplay'], 'matched')

    def check_reservation(self, original, commit, signed, receipt, state):
        row = original.body['batch'][0]
        claim = state['manifest'][row['id']]
        record = state['asks'][original.ident]
        self.assertEqual(record['state'], 'reserved')
        self.assertEqual(record['initial'], record['originalBasis'])
        self.assertEqual(claim['yeses'], {k:v['act'] for k,v in record['votes'].items()})
        self.assertEqual(claim['commitment'], digest(commit))
        self.assertEqual(state['exposure']['north']['held'], row['units'])
        self.assertEqual(receipt['result']['yesExpiry'], claim['expires'])
        self.assertEqual(signed['body']['reason'], 'reserved')
        self.assertEqual(signed['body']['result'], dict(commitment=digest(commit), at=claim['at'],
                         rows=[row['id']], recall=[claim['recall']], effect='none yet'))
        self.assertEqual(set(claim['recall']), {'row','entryNoEarlierThan','budgetedSignBy','travelMs',
                                              'lastPossibleEntry','destination','guarantee'})
        for ref in [self.k(who) for who in ('a','b','da','db')] + list(claim['yeses'].values()):
            self.assertNotIn(ref.encode(), encode(signed))
        self.assertEqual(original.entry(commit, signed, row['id']),
                         dict(ask=original.ident, row=row['id'], content=digest(row)))

    def test_another_agent_signing_the_same_commit_body_cannot_reserve(self):
        original, commit = self.original()
        other = self.d.keys['agent'].sign('act', commit['body'])
        self.assertIn(other['by'], original.body['pursuit'])
        self.assertEqual(checked_act(self.r.pins, other, 'commit', self.k('agent')), original.reservation())
        for who in ('da','db'):
            self.vote(original.ident, original.body, who)
        refused = self.read(self.d, other, 'held')
        self.assertEqual(refused['body']['reason'], 'no reservation confirmed by this reply')
        self.assertEqual(self.r.receipt(digest(other))['body']['status'], 'refused')
        self.assertFalse(self.s()['manifest'])
        signed = self.read(self.d, commit, 'ok')
        row = original.body['batch'][0]['id']
        with self.assertRaisesRegex(Invalid, 'different signer'):
            original.entry(other, signed, row)
        self.assertEqual(original.entry(commit, signed, row)['ask'], original.ident)
        self.assertEqual(self.s()['manifest'][row]['commitment'], digest(commit))
