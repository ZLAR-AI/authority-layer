from copy import deepcopy

from authority.codec import digest, verifies, wall
from .common import Live, after
from .test_standing import earlier


class LocalInstructions(Live):
    active = False

    def test_two_prior_signatures_cannot_supply_calendar_or_fee_terms(self):
        now = wall()
        lease = dict(by=self.k('requester'), count=2, cap=6, step=60000,
                     until=now+420000, **{'from':now})
        base = dict(id='shelf', person=self.k('a'), operator=self.k('requester'),
                    line='own', recipient=self.k('recipient'), description='Place a private note.',
                    end=now+180000, idle=180000, cap=6, count=3, each=3,
                    lease=lease, parent=None, **{'from':now})
        limits = dict(day=3, month=5, dailyCount=1, fee=1)
        for key, value in limits.items():
            for nested, reason in [(False, 'exact instrument'), (True, 'renewal terms')]:
                changed = deepcopy(base)
                target = changed['lease'] if nested else changed
                target[key] = value
                pair = earlier(self.d, 'a', 'instruction', changed)
                self.assertTrue(verifies(pair['prior'], self.k('prior'), 'preceding-instruction', changed))
                self.assertTrue(verifies(pair['personal'], self.k('a'), 'previous-instruction', changed))
                proposal = deepcopy(self.t)
                proposal['existing']['instructions']['shelf'] = pair
                self.act('prior', 'propose-setup', 'refused', terms=proposal,
                         declaration=self.r.declare(proposal))
                self.assertEqual(self.d.last['reason'], reason, (key, nested))
                state = self.s()
                self.assertIsNone(state['plan'])
                self.assertFalse(state['instructions'] or state['activation'] or state['entries'])

        exact = earlier(self.d, 'a', 'instruction', base)
        self.t['existing']['instructions']['shelf'] = exact
        self.d.enroll()
        self.assertEqual(self.s()['instructions']['shelf']['terms'], base)
        extension = dict(instruction='shelf', terms=digest(exact), oldEnd=base['end'],
                         newEnd=base['end']+lease['step'])
        for key, value in limits.items():
            self.act('requester', 'renew', 'refused', **extension, **{key:value})
            self.assertEqual(self.d.last['reason'], 'fields', key)
        original = self.s()['instructions']['shelf']
        self.assertEqual((original['renewals'], original['end']), (0, base['end']))
        self.act('requester', 'renew', **extension)
        renewed = self.s()['instructions']['shelf']
        self.assertEqual((renewed['renewals'], renewed['end'], renewed['terms']),
                         (1, extension['newEnd'], base))
        self.assertFalse(self.s()['entries'])


class LocalRows(Live):
    def test_mailbox_fields_cannot_enter_the_request_or_redirect_the_approved_row(self):
        additions = dict(sender=self.k('other'), account=self.k('agent'), copy=[self.k('recipient2')],
                         hiddenCopy=[self.k('recipient2')], subject='Added words',
                         fileIdentity='different-item', fileContent='other material', inline='extra part')
        offered = self.body('note', delay=90000, window=180000)
        for key, value in additions.items():
            changed = deepcopy(offered)
            changed['batch'][0][key] = value
            self.offer(changed, want='refused')
            self.assertEqual(self.d.last['reason'], 'unusable or unnamed crossing', key)
            self.offer({**offered, key:value}, want='refused')
            self.assertEqual(self.d.last['reason'], 'exact request required', key)
        self.assertLess(wall(), offered['batch'][0]['earliest'])
        state = self.s()
        self.assertFalse(state['asks'] or state['manifest'] or state['entries'])

        body = self.body('note', delay=3500, window=120000)
        item, = body['batch']
        ask = self.approve(body)
        exact = dict(ask=ask, row=item['id'], content=digest(item))
        after(max(0, item['earliest']+self.t['limits']['tolerance']+10-wall()))
        for key, value in additions.items():
            self.act('courier', 'deliver', 'refused', **exact, **{key:value})
            self.assertEqual(self.d.last['reason'], 'fields', key)
            altered = digest({**item, key:value})
            self.act('courier', 'deliver', 'refused', ask=ask, row=item['id'], content=altered)
            self.assertEqual(self.d.last['reason'], 'crossing absent or changed', key)
        before = self.s()
        self.assertFalse(before['entries'] or before['done'])
        self.assertEqual(before['manifest'][item['id']]['content'], digest(item))
        for who in ('recipient', 'recipient2'):
            self.act(who, 'read-shelf', 'refused', row=item['id'])

        self.act('courier', 'deliver', **exact)
        entry, = self.s()['entries']
        self.assertEqual(entry['effect'], dict(recipient=self.k('recipient'), content=item['text']))
        self.assertEqual(self.act('recipient', 'read-shelf', row=item['id'])['content'], item['text'])
        self.act('recipient2', 'read-shelf', 'refused', row=item['id'])
