from copy import deepcopy

from authority.codec import digest, encode, wall, verifies
from authority.routing import routing_error
from .common import Live, after


class RoutingHistory(Live):
    def configure(self,t):
        t['lines']['north'].update(invite='rotate')
        t['people'][self.k('a')]['invitations'].update(
            kind='material',keys=[self.k('agent')],maximum=3)
        t['limits']['invitation']=600

    def account_routes(self,who,start=0,order='forward'):
        packet=self.packet(who,'account',since=start,sections=['routing'],order=order)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(reply['body']['status'],'ok')
        return reply['body']['result']['sections']['routing']

    def test_later_skips_and_returns_have_signed_sources_in_receipt_order(self):
        a=self.offer(self.body('first','counter',delay=80000,window=160000))
        b=self.offer(self.body('second','online',delay=80000,window=160000))
        self.assertEqual(self.act('a','request-list')['offers'],[a])
        self.assertEqual(self.act('b','request-list')['offers'],[b])
        cut=self.s()['seq']
        declaration=self.packet('a','availability',basis='leave',until=wall()+120000)
        self.send(declaration)
        self.assertEqual(set(self.act('b','request-list')['offers']),{a,b})
        pause=self.packet('b','availability',basis='pause',until=wall()+120000)
        self.send(pause)
        self.assertFalse(self.act('b','request-list')['offers'])
        self.act('a','availability',basis='available',until=wall()+120000)
        self.assertEqual(set(self.act('a','request-list')['offers']),{a,b})
        updates=self.account_routes('a',cut)
        self.assertEqual([x['ask'] for x in updates],[a,b]*3)
        for ask,expected in ((a,[digest(declaration),digest(pause)]),(b,[digest(pause),digest(declaration)])):
            rows=[r for r in updates if r['ask']==ask]
            self.assertEqual([r['positions'] for r in rows],[[1],[],[0]])
            self.assertEqual([r['source'] for r in rows[1]['skipped']],expected)
            self.assertEqual(rows[0]['mySkip'],['leave'])
            self.assertEqual(rows[2]['mySkip'],[])
        self.assertEqual(self.account_routes('da',cut,'reverse'),list(reversed(updates)))
        ledger=self.act('a','routing-ledger',line='north')
        self.assertFalse(ledger['deviations'])
        self.assertEqual(ledger['changes'],updates)
        self.assertEqual([r['positions'] for r in ledger['order']],[[0,1],[1,0]])
        self.assertEqual(self.s()['routing']['north']['next'],2)
        state=self.s()
        class Readback:
            s=state
        modified=deepcopy(state['routing']['north']['changes'][0])
        modified['skips'][0]['source']=digest(pause)
        self.assertIn('mismatch',routing_error(Readback,self.t['lines']['north'],modified,modified['position']))

    def test_private_review_and_expiry_do_not_publish_another_persons_handling(self):
        a=self.offer(self.body('first','counter',delay=80000,window=160000))
        other=self.offer(self.body('apart','annex',delay=80000,window=160000))
        end=wall()+1200
        self.act('da','availability',basis='unreachable',until=end)
        after(max(0,end+50-wall()))
        self.assertEqual(self.act('a','request-list')['offers'],[a])
        self.assertFalse(self.act('b','request-list')['offers'])
        review=self.act('b','review-ask',ask=a)
        self.assertFalse(self.act('b','request-list')['offers'])
        mine=self.account_routes('a')
        other_holder=self.account_routes('b')
        self.assertEqual([r['event'] for r in mine],['dispatch','declaration','expiry'])
        self.assertEqual(mine[-1]['positions'],[0,1])
        self.assertEqual(other_holder[-1]['review'],review['review'])
        self.assertEqual(other_holder[-1]['view'],digest(review['view']))
        self.assertEqual(other_holder[-1]['selection']['basis'],'your own request at this private desk')
        self.assertNotIn(review['review'].encode(),encode(mine))
        self.assertNotIn(other.encode(),encode(mine+other_holder))
        self.assertNotIn(a.encode(),encode(self.account_routes('c')))
        for name in ('a','b','c','da','db','dc'):
            self.assertNotIn(self.k(name).encode(),encode(mine+other_holder))
        self.assertFalse(self.act('a','routing-ledger',line='north')['deviations'])
        self.act('requester','account','refused',since=0,sections=['routing'],order='forward')
        self.act('c','routing-ledger','refused',line='north')

    def test_repeated_stop_preserves_one_earned_notice_and_does_not_revive_work(self):
        old=self.fact('The local copy is incomplete.')
        ask=self.offer(self.body('old',premises=[old],delay=80000,window=160000))
        first=self.act('a','no',line='own')
        self.assertTrue(first['newEffect'])
        after(30)
        fact=self.fact('The local copy is complete.',prior=old)
        self.act('agent','invite-again',line='own',fact=fact)
        pending=self.s()['invites']['own'][0]['scheduled'][self.k('a')]
        self.assertEqual(pending['state'],'waiting')
        repeat=self.act('da','stop',line='own')
        self.assertFalse(repeat['newEffect'])
        self.assertEqual(repeat['repeatCost'],1)
        self.assertEqual(repeat['retired'],[])
        after(max(0,pending['due']+50-wall()))
        self.assertEqual(self.act('a','protective-copy',line='own')['latest'],repeat['act'])
        self.act('agent','invite-again',line='own',fact=fact)
        state=self.s()
        notice,=[r for r in state['notices'][self.k('a')] if r['kind']=='a changed fact']
        self.assertEqual((notice['stop'],notice['fact']),(first['act'],fact))
        self.assertFalse(notice['ask'] or notice['authority'])
        self.assertFalse(state['invites']['own'][1]['scheduled'])
        self.assertEqual(state['no']['own'][self.k('a')],first['act'])
        self.assertEqual(state['asks'][ask]['state'],'closed')
        self.assertEqual(state['asks'][ask]['closedBy'],first['act'])
        self.assertEqual(state['pressure']['own']['charged'],1)
        self.assertFalse(state['manifest'])
