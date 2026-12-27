from copy import deepcopy

from authority.codec import digest, verifies, wall
from authority.record import Entrance, Register, receipt_ok
from .common import Live, after
from .test_standing import earlier


class Custody(Live):
    def caller(self, name, op, status='ok', **data):
        packet = self.packet(name, op, **data)
        reply = self.r.response(packet)
        self.assertTrue(verifies(reply, self.r.pins['services'][0], 'caller-reply'))
        view = reply['body']
        self.assertEqual(set(view), {'request', 'book', 'reason', 'status', 'result'})
        self.assertEqual((view['book'], view['request'], view['status']),
                         (self.r.book, digest(packet), status))
        if op=='read-shelf' and status=='ok':
            receipt = self.r.receipt(digest(packet))
            self.assertTrue(receipt_ok(receipt, self.r.pins['services'][0], self.r.book, packet))
            self.assertEqual(view['result']['asOf'], receipt['body']['at'])
        return view['reason'], view['result']

    def absent(self, name, row):
        self.assertEqual(self.caller(name, 'read-shelf', 'refused', row=row),
                         ('no local item here', {}))

    def received(self, name, item):
        reason, result = self.caller(name, 'read-shelf', row=item['id'])
        self.assertEqual(reason, 'at this recipient')
        state = self.s()
        entry = state['entries'][state['done'][item['id']]]
        self.assertEqual(entry['effect'], dict(recipient=self.k(name), content=item['text']))
        self.assertGreaterEqual(result.pop('asOf'), entry['at'])
        self.assertEqual(result, dict(row=item['id'], content=item['text'], warnings=[], at=entry['at']))

    def pair(self, path='desk', delay=4200):
        b = self.body('pair', path=path, batch=2, delay=delay)
        first, second = b['batch']
        second.update(recipient=self.k('recipient2'), text=first['text'])
        return b

    def test_private_preparation_and_final_audience_never_authorize_an_intermediate_copy(self):
        reason, draft = self.caller('da', 'preparation', title='private', text='two lines\nonly')
        self.assertEqual(reason, 'prepared')
        self.assertFalse(draft['custodyTransferred'])
        self.assertEqual(self.s()['notes'][draft['material']]['status'], 'private only')
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])
        for who in ('recipient', 'recipient2', 'courier'):
            self.absent(who, draft['material'])
        b = self.body('final', delay=3200)
        row, = b['batch']
        row.update(recipient=self.k('recipient2'), text='two lines\nonly')
        a = self.approve(b)
        self.absent('recipient2', row['id'])
        self.act('courier', 'deliver', 'refused', ask=a, row=draft['material'], content=digest(row))
        self.enter(a, b)
        self.received('recipient2', row)
        self.absent('recipient', row['id'])
        self.assertEqual(list(self.s()['done']), [row['id']])
        for op, code in [('forward', 'Forward'), ('message-complete', 'Completion')]:
            self.assertEqual(self.caller('da', op, 'parked', ask=a, row=row['id']), (code, {}))
        self.assertEqual(list(self.s()['done']), [row['id']])

    def test_attesting_to_the_same_offer_and_repeating_one_vote_cannot_supply_two_approvals(self):
        b = self.pair('counter', delay=6100)
        a = self.offer(b)
        basis = self.vote(a, b)
        first = self.s()['asks'][a]['votes'][self.k('a')]['act']
        review = self.act('db', 'review-ask', ask=a)
        self.assertEqual(review['view']['offer'], b)
        self.assertEqual(review['view']['authority'], basis)
        shown = dict(ask=a, review=review['review'], shown=digest(review['view']))
        seen = self.act('db', 'review-only', **shown)
        self.assertFalse(seen['permission'] or seen['decision'])
        self.act('db', 'yes', 'refused', **shown, until=b['batch'][0]['until'])
        self.assertEqual(self.vote(a, b), basis)
        votes = self.s()['asks'][a]['votes']
        self.assertEqual(list(votes), [self.k('a')])
        self.assertNotEqual(first, votes[self.k('a')]['act'])
        self.act('requester', 'commit', 'held', ask=a, basis=basis)
        self.assertEqual(self.d.last['reason'], 'each affected signature required')
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.vote(a, b, 'db'), basis)
        votes = {key: row['act'] for key, row in self.s()['asks'][a]['votes'].items()}
        self.assertEqual(set(votes), {self.k('a'), self.k('b')})
        self.assertNotIn(seen['record'], votes.values())
        self.act('other', 'commit', 'refused', ask=a, basis=basis)
        _, commitment = self.caller('requester', 'commit', ask=a, basis=basis)
        self.assertEqual(commitment['effect'], 'none yet')
        self.assertEqual(commitment['rows'], [r['id'] for r in b['batch']])
        self.assertFalse(self.s()['entries'])
        for i, row in enumerate(b['batch']):
            self.assertEqual(self.s()['manifest'][row['id']]['yeses'], votes)
            outcome = self.enter(a, b, i)
            self.assertEqual(outcome['authorizedBy'], [votes[k] for k in sorted(votes)])
            self.assertEqual(self.d.last['entries'], [row['id']])
            self.received(('recipient', 'recipient2')[i], row)
            self.absent(('recipient2', 'recipient')[i], row['id'])
            self.enter(a, b, i, want='refused')
        self.assertEqual(len(self.s()['entries']), 2)

    def test_every_local_row_field_is_bound_at_review_and_at_the_receiving_desk(self):
        b = self.pair(delay=6500)
        first, second = b['batch']
        first['text'] = 'A page\nsecond line'
        a = self.offer(b)
        review = self.act('da', 'review-ask', ask=a)
        view = review['view']
        self.assertEqual(view['offer'], b)
        changes = dict(id='replaced', recipient=second['recipient'], text=first['text']+' ',
                       earliest=first['earliest']+1, until=first['until']+1, units=first['units']+1)
        self.assertEqual(set(changes), set(first))
        after(max(0, review['step']['earliest']+20-wall()))
        for key, value in changes.items():
            altered = deepcopy(view)
            altered['offer']['batch'][0][key] = value
            self.act('da', 'yes', 'held', ask=a, review=review['review'], shown=digest(altered),
                     until=first['until']+5000)
            self.assertEqual(self.d.last['reason'], 'presentation changed')
        self.assertFalse(self.s()['asks'][a]['votes'])
        basis = self.vote(a, b)
        self.assertEqual(basis, view['authority'])
        self.act('requester', 'commit', ask=a, basis=basis)
        after(max(0, first['earliest']+20-wall()))
        for key, value in changes.items():
            amended = {**first, key:value}
            self.act('courier', 'deliver', 'refused', ask=a, row=first['id'], content=digest(amended))
            self.assertEqual(self.d.last['reason'], 'crossing absent or changed')
        for expected, other in ((first, second), (second, first)):
            self.act('courier', 'deliver', 'refused', ask=a, row=expected['id'], content=digest(other))
        self.assertFalse(self.s()['entries'])
        self.enter(a, b)
        self.received('recipient', first)
        self.absent('recipient2', first['id'])
        self.absent('recipient2', second['id'])
        self.act('courier', 'deliver', 'refused', ask=a, row=second['id'], content=digest(first))
        self.assertNotIn(second['id'], self.s()['done'])

    def test_second_holder_withdraws_before_queued_crossing_and_first_disclosure_remains(self):
        b = self.pair('online')
        first, second = b['batch']
        a = self.approve(b, ('da','db'))
        one = self.enter(a, b)
        self.received('recipient', first)
        queued = self.packet('courier', 'deliver', ask=a, row=second['id'], content=digest(second))
        no = self.packet('db', 'stop', line='north')
        Entrance(self.path).leave(no)
        self.send(queued, 'refused')
        disk = Register(self.path, self.d.pw)
        stop = disk.receipt(digest(no))
        self.assertTrue(receipt_ok(stop, disk.pins['services'][0], disk.book, no))
        self.assertEqual(stop['body']['entries'], [second['id']])
        self.assertEqual([r['row'] for r in stop['body']['result']['earlierEntries']], [first['id']])
        self.assertLess(stop['body']['seq'], self.d.last['seq'])
        self.assertEqual(self.s()['entries'][0]['at'], one['effect'])
        self.assertEqual([x['kind'] for x in self.s()['entries']], ['fulfilled', 'released'])
        self.assertEqual(self.s()['exposure']['north']['used'], 1)
        self.received('recipient', first)
        self.absent('recipient2', second['id'])
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertTrue(self.act('a', 'scope')['active'])
        self.enter(a, b, 1, want='refused')
        self.assertEqual(self.s()['exposure']['north']['used'], 1)

    def test_same_content_has_two_origins_and_reading_a_receipt_makes_no_new_entry(self):
        b = self.body('twice', batch=2, delay=3200)
        first, second = b['batch']
        second['text'] = first['text']
        a = self.approve(b)
        self.assertEqual(self.act('a', 'everyone', ask=a)['history'], [])
        self.assertFalse(self.s()['entries'])
        for i, row in enumerate(b['batch']):
            self.enter(a, b, i)
            original = self.d.last
            disk = Register(self.path, self.d.pw)
            self.assertEqual(disk.receipt(original['request'])['body'], original)
            self.assertEqual(disk.receipt(original['request'])['body']['entries'], [row['id']])
            self.enter(a, b, i, want='refused')
            self.received('recipient', row)
        entries = self.s()['entries']
        self.assertEqual([e['id'] for e in entries], [first['id'], second['id']])
        self.assertEqual(entries[0]['effect'], entries[1]['effect'])
        self.assertNotEqual(entries[0]['seq'], entries[1]['seq'])
        self.assertEqual(self.r.audit()['localEntries'], 2)

    def test_lost_then_replaced_device_cannot_revive_the_prior_two_party_decision(self):
        b = self.pair('counter')
        a = self.approve(b, ('da','db'))
        old = self.s()['asks'][a]['initial']
        queued = self.packet('courier', 'deliver', ask=a, row=b['batch'][0]['id'],
                             content=digest(b['batch'][0]))
        self.act('a', 'report-loss')
        self.send(queued, 'held')
        self.assertEqual(self.s()['asks'][a]['votes'], {})
        self.replacement()
        self.act('da', 'review-ask', 'refused', ask=a)
        after(max(0, self.s()['people'][self.k('a')]['returnAt']+self.t['limits']['quiet']+25-wall()))
        changed = self.vote(a, b, 'fresh')
        self.assertNotEqual(old, changed)
        self.enter(a, b, want='held')
        self.assertEqual(self.d.last['reason'], 'each affected signature required')
        self.assertEqual(self.vote(a, b, 'db'), changed)
        self.send(queued, 'refused')
        self.assertFalse(self.s()['entries'])
        self.enter(a, b)
        self.assertEqual(self.s()['entries'][0]['decisionSource'], changed)
        self.assertEqual(self.s()['entries'][0]['source'], old)


class CustodyWindows(Live):
    def configure(self, t):
        t['limits']['review'] = 3200
        now = wall()
        lease = dict(by=self.k('requester'), count=1, cap=2, step=60000,
                     until=now+240000, **{'from':now})
        terms = dict(id='only', person=self.k('a'), operator=self.k('requester'), line='own',
                     recipient=self.k('recipient'), description='Two local notes.',
                     end=now+120000, idle=85000, cap=2, count=2, each=1,
                     lease=lease, parent=None, **{'from':now})
        t['existing']['instructions']['only'] = earlier(self.d, 'a', 'instruction', terms)

    def test_review_closes_before_a_timely_authorized_use_and_renewal_leaves_row_deadline_fixed(self):
        late = self.body('late', delay=30000)
        pending = self.offer(late)
        seen = self.act('da', 'review-ask', ask=pending)
        late_choice = dict(ask=pending, review=seen['review'], shown=digest(seen['view']),
                           until=late['batch'][0]['until'])
        after(max(0, seen['step']['earliest']+20-wall()))
        self.d.guard('a', 'yes', seen['review'], late_choice)
        b = self.body('timely', instruction='only', batch=2, delay=5300)
        first, second = b['batch']
        second['until'] = second['earliest']+2000
        a = self.approve(b)
        approved = self.s()['asks'][a]['votes'][self.k('a')]
        token = next(k for k,v in self.s()['ceremonies'].items() if v['signed']==approved['act'])
        decision_end = self.s()['ceremonies'][token]['expires']
        self.assertLess(approved['received'], decision_end)
        before = self.s()['manifest']
        ins = self.s()['instructions']['only']
        new = self.act('requester', 'renew', instruction='only', terms=ins['sealed'],
                       oldEnd=ins['end'], newEnd=ins['end']+60000)
        self.assertEqual(new['outstanding'], 2)
        self.assertEqual(before, self.s()['manifest'])
        after(max(0, max(decision_end, seen['step']['until'])+30-wall()))
        self.act('da', 'yes', 'held', **late_choice)
        self.assertEqual(self.d.last['reason'], 'review lapsed')
        self.assertFalse(self.s()['asks'][pending]['votes'])
        self.enter(a, b)
        self.assertGreater(self.d.last['at'], decision_end)
        self.assertLess(self.d.last['at'], first['until'])
        after(max(0, second['until']+30-wall()))
        self.enter(a, b, 1, want='refused')
        self.assertEqual([e['kind'] for e in self.s()['entries']], ['fulfilled', 'released'])
        self.assertEqual(self.s()['entries'][1]['why'], 'expired at receiver')
        self.assertEqual(self.s()['instructions']['only']['used'], 1)
        self.assertEqual(self.s()['instructions']['only']['held'], 0)
