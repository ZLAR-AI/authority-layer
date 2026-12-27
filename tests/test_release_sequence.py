from copy import deepcopy
import subprocess
import sys

from authority.codec import digest, parse
from authority.record import Register, ordered, receipt_ok
from .common import HOME, Live


class ReleaseSequence(Live):
    def departure(self, ask, choice, condition):
        view = self.act('courier', 'carrier-doors', ask=ask)
        return self.act('courier', 'carrier-no', ask=ask, choice=choice,
                        condition=condition, shown=digest(view))

    def test_signed_release_precedes_a_fresh_ask_and_only_the_new_item_arrives(self):
        original = self.body('first', delay=3000, window=90000)
        first = self.approve(original)
        committed = self.d.last
        promise = self.s()['manifest']['first-0']
        self.assertEqual(promise['commitment'], committed['request'])
        self.assertEqual(committed['result']['effect'], 'none yet')
        self.departure(first, 'stop-objection', 'rule')
        self.assertFalse(self.s()['asks'][first]['votes'])

        release = self.packet('a', 'release', ask=first, row='first-0')
        pending = self.inspect()
        open_row, = pending['rows']
        self.assertEqual((open_row['row'], open_row['state'], open_row['effectCount']),
                         ('first-0', 'unresolved', 0))
        self.assertTrue(open_row['closure'] and open_row['debt'])
        self.assertEqual(open_row['objectionHistory'][0]['condition'], 'rule')
        self.assertIsNone(self.r.receipt(digest(release)))
        self.assertEqual(self.send(release)['demand'], 'retired')
        released = self.d.last
        self.assertEqual(released['request'], digest(release))
        self.assertEqual((released['reason'], released['entries']), ('release received', ['first-0']))
        self.enter(first, original, want='refused')
        self.assertEqual(self.d.last['reason'], 'no live reservation')
        interim = self.s()
        old, = interim['entries']
        self.assertEqual((old['ask'], old['kind'], old['effect'], old['seq']),
                         (first, 'released', None, released['seq']))
        self.assertEqual((interim['exposure']['own']['held'], interim['exposure']['own']['used']), (0, 0))

        fresh = self.body('fresh', delay=3000, window=90000)
        second = self.offer(fresh)
        self.assertNotEqual(first, second)
        self.assertGreater(self.d.last['seq'], released['seq'])
        self.act('requester', 'commit', 'held', ask=second, basis=promise['basis'])
        self.assertEqual(self.d.last['reason'], 'each affected signature required')
        basis = self.vote(second, fresh)
        yes = self.d.last['request']
        self.assertNotIn(yes, promise['yeses'].values())
        new = self.act('requester', 'commit', ask=second, basis=basis)
        recommitted = self.d.last
        self.assertNotEqual(new['commitment'], promise['commitment'])
        reserved = self.s()['manifest']
        self.assertEqual(reserved['fresh-0']['yeses'], {self.k('a'): yes})
        self.assertEqual(reserved['first-0'], promise)

        altered = deepcopy(release)
        altered['body']['data'].update(ask=second, row='fresh-0')
        self.send(altered, 'refused')
        self.assertEqual(self.d.last['reason'], 'unverified or unsupported operation')
        late = self.packet('a', 'release', ask=second, row='fresh-0')
        handoff = self.departure(second, 'step-away', 'self')
        taken = self.act('second', 'take-custody', ask=second, checkpoint=handoff['checkpoint'])
        self.act('second', 'resume-work', ask=second, checkpoint=taken['checkpoint'])
        delivery = self.enter(second, fresh, who='second')
        delivered = self.d.last
        self.assertEqual(delivery['authorizedBy'], [yes])
        self.assertEqual(delivered['entries'], ['fresh-0'])
        closed = self.s()
        self.assertEqual(closed['entries'][0], old)
        balances = closed['exposure']['own']
        self.assertEqual((balances['held'], balances['used'], balances['count']), (0, 1, 1))
        item = closed['entries'][1]
        self.assertEqual((item['ask'], item['kind'], item['controller'], item['seq']),
                         (second, 'fulfilled', self.k('second'), delivered['seq']))
        self.assertEqual(item['effect'], dict(recipient=self.k('recipient'), content=fresh['batch'][0]['text']))
        for packet, reason in [(late, 'open own row required'), (release, 'already presented')]:
            self.send(packet, 'refused')
            self.assertEqual((self.d.last['reason'], self.d.last['entries']), (reason, []))
        self.act('recipient', 'read-shelf', 'refused', row='first-0')
        self.assertEqual(self.act('recipient', 'read-shelf', row='fresh-0')['content'], item['effect']['content'])

        report = self.inspect()
        totals = report['wholeLocalAccount']
        counts = report['reconciliation']
        self.assertEqual((totals['destinationEntries'], totals['unresolved']), (2, 0))
        self.assertEqual((counts['distinctAsks'], counts['releases'], counts['receivedItems']), (2, 1, 1))
        self.assertEqual([a['row'] for a in counts['deliveryAttempts']], ['first-0', 'fresh-0'])
        self.assertEqual([(r['row'], r['state'], r['entrySeq'], r['effectCount']) for r in report['rows']],
                         [('first-0', 'released', old['seq'], 1), ('fresh-0', 'fulfilled', item['seq'], 1)])
        self.assertFalse(any(r['closure'] or r['debt'] for r in report['rows']))

        disk = Register(self.path, self.d.pw)
        self.assertFalse(disk.outstanding()['body']['unresolved'])
        with ordered(self.path), disk._connection() as db:
            self.assertEqual(disk._entries(db), [old, item])
            state, head = disk._latest(db)
            self.assertEqual(state['manifest'], reserved)
            self.assertEqual(state['exposure']['own'], closed['exposure']['own'])
        for prior in (committed, released, recommitted, delivered):
            receipt = disk.receipt(prior['request'])
            self.assertTrue(receipt_ok(receipt, self.r.pins['services'][0], self.r.book))
            self.assertEqual(receipt['body'], prior)
        self.assertEqual(disk.receipt(pending['report'])['body']['result'], pending)
        process = subprocess.run([sys.executable, '-B', '-m', 'tests.child', str(self.path), 'audit'],
                                 input=self.d.pw+b'\n', cwd=HOME, capture_output=True, timeout=60)
        self.assertEqual(process.returncode, 0, process.stderr.decode()[-700:])
        audit = parse(process.stdout)
        self.assertEqual((audit['localReplay'], audit['promised'], audit['localEntries']), ('matched', 2, 2))
        self.assertEqual(audit['head'], head)
