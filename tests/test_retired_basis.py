from copy import deepcopy

from authority.client import checked_reply
from authority.codec import digest, encode, wall
from authority.record import Register
from .common import Live, after


class RetiredBasis(Live):
    def reply(self, packet, want='ok'):
        signed = self.r.response(packet)
        self.assertEqual(signed['kind'], 'caller-reply')
        body = checked_reply(self.r.pins, signed, packet)
        self.assertEqual(body['status'], want, body['reason'])
        if want == 'refused':
            self.assertEqual((body['reason'], body['result']), ('unavailable', {}))
        return body['result']

    def read(self, who, op, want='ok', **data):
        return self.reply(self.packet(who, op, **data), want)

    def retire(self):
        self.act('a', 'no', line='own')
        claim = self.packet('voice', 'check-answer', **self.reply_data(
            self.case(), evidence='Observation from the disputed visit.'))
        first = self.reply(claim)
        ref = first['finding']
        self.apply(first)
        challenge = self.read('a', 'challenge-basis', finding=ref,
                              grounds='The observation was dated to the wrong visit.')
        correction = self.packet('voice', 'correct-finding', finding=ref)
        self.assertEqual(self.reply(correction, 'received'), {'permission': False})
        original = self.read('a', 'one-event', event=ref)
        self.assertEqual(original['history'][0]['act'], digest(claim))
        self.assertEqual(original['record']['correction']['act'], digest(correction))
        self.assertEqual(original['record']['correction']['by'], self.k('voice'))
        self.assertTrue(original['record']['withdrawn'])
        warning, = original['record']['warning']
        self.assertEqual((warning['act'], warning['state']), (challenge['challenge'], 'open'))
        receipts = [self.r.receipt(digest(p)) for p in (claim, correction)]
        for p, receipt in zip((claim, correction), receipts):
            self.assertEqual(checked_reply(self.r.pins, receipt, p)['status'], 'ok')
        self.read('a', 'retire-presentation', event=ref)
        self.d.r = self.r = Register(self.path, self.d.pw)
        self.assertEqual(encode([self.r.receipt(digest(p)) for p in (claim, correction)]),
                         encode(receipts))
        self.assertNotIn(ref.encode(), encode(self.read('a', 'account-front')))
        personal = self.read('a', 'one-event', event=ref)
        for key in ('record', 'history'):
            self.assertEqual(personal[key], original[key])
        return ref, personal

    def review(self, who='a', line='own', want='ok'):
        return self.read('nextCare', 'describe-reopen', want, person=self.k(who), line=line)

    def confirmed(self, review):
        staged = self.read('nextCare', 'stage-reopen', review=review['review'],
                           shown=digest(review['shown']))
        self.assertEqual(staged['basisHistory'], review['shown']['basisHistory'])
        after(max(0, staged['after'] + 5 - wall()))
        choice = dict(stage=staged['stage'])
        self.d.guard('nextCare', 'reopen', staged['stage'], choice)
        return self.packet('nextCare', 'reopen', **choice)

    def test_retired_finding_follows_the_dependent_successor_use_only(self):
        self.act('c', 'no', line='east')
        other = self.answer(self.case('c'), 'voice3')
        self.apply(other, 'voice3')
        apart = self.review('c', 'east')['shown']
        self.assertEqual(apart['basisHistory']['finding'], other['finding'])

        ref, personal = self.retire()
        direct = self.read('nextCare', 'read-finding', finding=ref)
        self.assertEqual(direct['observations'], personal['history'])
        self.assertTrue(direct['withdrawn'])
        link={'act':personal['record']['correction']['act'],'corrects':ref}
        self.assertEqual(direct['correction'],link)
        self.assertFalse(direct['usable'])
        warning, = personal['record']['warning']
        self.assertEqual(direct['contrary'], [{k: warning[k] for k in ('act', 'grounds', 'state')}])
        self.read('operator', 'read-finding', 'refused', finding=ref)
        self.read('operator', 'describe-reopen', 'refused', person=self.k('a'), line='own')
        held = self.review(want='held')
        self.assertNotIn('review', held)
        old = held['basisHistory']
        for field in ('finding', 'issuers', 'basis', 'recorded', 'contrary', 'withdrawn', 'correction'):
            self.assertEqual(old[field], direct[field])

        new = self.answer(self.case(), 'voice2', evidence='A separate later examination.')
        self.apply(new, 'voice2')
        review = self.review()
        basis = review['shown']['basisHistory']
        self.assertEqual((basis['finding'], basis['previous']), (new['finding'], ref))
        self.assertFalse(basis['withdrawn'] or basis['contrary'])
        prior, = basis['prior']
        self.assertEqual(prior, {k: v for k, v in old.items() if k != 'prior'})
        self.assertIsNone(basis['correction'])
        self.assertEqual(prior['correction'],link)
        for field, shortened in (('contrary', []), ('withdrawn', False),
                                 ('correction', None), ('correction', dict(link,corrects=new['finding']))):
            cropped = deepcopy(review['shown'])
            cropped['basisHistory']['prior'][0][field] = shortened
            self.read('nextCare', 'stage-reopen', 'refused', review=review['review'],
                      shown=digest(cropped))
        pending = self.confirmed(review)
        issued = self.reply(pending)
        self.assertEqual(issued['basisHistory'], basis)
        self.assertFalse(issued['granted'])
        self.assertNotIn(self.k('a'), self.s()['no']['own'])
        self.read('nextCare', 'reopen', 'refused', **pending['body']['data'])
        self.assertEqual(self.review('c', 'east')['shown'], apart)
        self.assertIn(self.k('c'), self.s()['no']['east'])
        self.assertNotIn(ref.encode(), encode(self.read('a', 'account-front')))
        saved = Register(self.path, self.d.pw).receipt(digest(pending))
        self.assertEqual(checked_reply(self.r.pins, saved, pending)['result']['basisHistory'], basis)

    def test_return_closes_the_successor_use_but_separate_examination_remains(self):
        ref, personal = self.retire()
        self.apply(self.answer(self.case(), 'voice2'), 'voice2')
        review = self.review()
        self.assertEqual(review['shown']['basisHistory']['prior'][0]['finding'], ref)
        pending = self.confirmed(review)
        epoch = self.s()['people'][self.k('a')]['epoch']
        start = self.read('a', 'begin-return', device=self.k('fresh'), epoch=epoch,
                          proof=self.device_proof(epoch=epoch))
        restored = self.read('a', 'own-return', opening=start['opening'])
        self.assertIn('own', restored['stopped'])
        self.reply(pending, 'refused')
        self.review(want='refused')
        self.assertIn(self.k('a'), self.s()['no']['own'])
        later = self.read('nextCare', 'read-finding', finding=ref)
        self.assertFalse(later['usable'])
        self.assertTrue(later['withdrawn'])
        self.assertEqual(later['observations'], personal['history'])
        self.assertEqual(later['contrary'][0]['state'], 'open')
        self.assertNotIn(ref.encode(), encode(self.read('fresh', 'account-front')))
        self.assertEqual(self.read('fresh', 'one-event', event=ref)['record'], personal['record'])
