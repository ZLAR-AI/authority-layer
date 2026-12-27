from copy import deepcopy

from authority.codec import digest, encode, verifies, wall
from authority.shifts import difference
from .common import Live


class NextSlot(Live):
    def configure(self,t):
        self.expand_north(t,2)
        t['lines']['north']['invite']='all'

    def response(self,name,op,want='ok',**data):
        packet=self.packet(name,op,**data)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual((reply['body']['status'],reply['body']['request']),(want,digest(packet)))
        return reply

    def seated(self):
        b=self.body('shown','counter',delay=35000,window=65000)
        ref=self.offer(b)
        for name in ('db','dseat1'):
            self.vote(ref,b,name)
        self.first=self.act('a','no',line='north')['act']
        self.second=self.act('seat0','no',line='north')['act']
        self.people=('a','b','seat0','seat1')
        self.when=wall()+120000
        for name in self.people:
            self.act(name,'availability',basis='leave',until=self.when)
        self.assertEqual(self.act('scheduler','schedule',line='north')['dates'],[self.when]*4)
        return ref

    def mine(self,name):
        return self.response(name,'my-next-slot',line='north')

    def signed_change(self,copy,**change):
        b=deepcopy(copy['body'])
        b['result'].update(change)
        return self.r._keys[0].sign('caller-reply',b)

    def check(self,name,proof,want='ok'):
        return self.response(name,'check-slot',want,reply=proof)['body']['result']

    def test_four_matched_shift_pairs_trace_two_worse_dates_to_their_sources_and_correct_only_the_service(self):
        ask=self.seated()
        copies={k:self.mine(k) for k in self.people}
        for name,reply in copies.items():
            self.assertTrue(self.check(name,reply)['matched'])
        healthy=self.s()
        self.assertEqual(difference(healthy,'north',self.when),
                         dict(pairs=4,differences=0,sources=[],unknown=0))
        original=healthy['available']
        public=self.response('requester','schedule',line='north')['body']['result']
        for name in ('a','seat0'):
            later=self.signed_change(copies[name],availableFrom=self.when+3600000)
            result=self.check(name,later)
            self.assertFalse(result['matched'] or result['authority'])
            self.assertEqual(result['original']['availableFrom'],self.when)
            self.assertEqual(result['against'],'service')
            again=self.check(name,later)
            self.assertEqual(result['review'],again['review'])
            self.assertNotIn('pairs',result)
            self.assertNotIn('earlierAct',result)
        changed=self.s()
        review=changed['slotFindings'][-1]
        self.assertEqual(review['against'],'service')
        comparison=review['comparison']
        self.assertEqual((comparison['pairs'],comparison['differences']),(4,4))
        self.assertEqual({r['earlierAct'] for r in comparison['sources']},{self.first,self.second})
        for row in comparison['sources']:
            seat=changed['slotCopies'][row['copy']]['person']
            self.assertEqual(changed['authority'][row['earlierAct']]['owner'],seat)
            self.assertEqual(row['declaration'],original[seat]['act'])
            self.assertIn(row['proof'],[x['proof'] for x in changed['slotReviews']])
        self.assertEqual(len(review['answer']),2)
        self.assertTrue(all(x['availableFrom']==self.when for x in review['answer']))
        self.assertEqual(len(changed['slotReviews']),6)
        for name in ('a','seat0'):
            fresh=self.mine(name)
            self.assertTrue(self.check(name,fresh)['matched'])
        count=len(self.s()['slotFindings'])
        self.assertEqual(difference(self.s(),'north',self.when)['differences'],0)
        self.check('a',self.signed_change(copies['a'],availableFrom=self.when+7200000))
        self.assertEqual(len(self.s()['slotFindings']),count)
        final=self.s()
        self.assertEqual(final['available'],original)
        self.assertIn(review,final['slotFindings'])
        self.assertEqual(final['no'],healthy['no'])
        self.assertEqual(final['asks'][ask]['votes'],healthy['asks'][ask]['votes'])
        self.assertEqual(self.act('scheduler','schedule',line='north')['dates'],[self.when]*4)
        requester=self.response('requester','schedule',line='north')['body']['result']
        self.assertEqual(requester,public)
        work=self.response('requester','show-work',ask=ask)['body']['result']
        for key in [self.first,self.second,*[self.k(k) for k in self.people]]:
            self.assertNotIn(key.encode(),encode([requester,work]))

    def test_only_the_person_can_show_a_signed_shift_discrepancy_and_unmatched_dates_never_form_a_pair(self):
        self.seated()
        mine=self.mine('a')
        for role in ('operator','requester','scheduler','b','recipient'):
            self.assertEqual(self.check(role,mine,'refused'),{})
        before=self.s()
        altered=deepcopy(mine)
        altered['body']['result']['availableFrom']+=60000
        self.assertEqual(self.check('a',altered,'refused'),{})
        unrelated=self.response('a','protective-copy',line='north')
        self.assertEqual(self.check('a',unrelated,'refused'),{})
        for name in ('requester','scheduler'):
            self.response(name,'schedule','refused',line='north',reason='declined')
            self.response(name,'my-next-slot','refused',line='north')
        self.assertNotIn('slotReviews',self.s())
        wrong=self.signed_change(mine,availableFrom=self.when+60000)
        self.assertFalse(self.check('a',wrong)['matched'])
        self.act('b','availability',basis='leave',until=self.when+1000)
        self.check('b',self.mine('b'))
        self.assertEqual(difference(self.s(),'north',self.when)['pairs'],0)
        self.assertNotIn('slotFindings',self.s())
        self.assertEqual(self.s()['no'],before['no'])
        self.assertFalse(self.s()['manifest'])
