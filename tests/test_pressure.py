from copy import deepcopy

from authority.codec import digest, wall, Key, encode
from authority.record import Entrance
from .common import Live, after


class Places(Live):
    def configure(self,t):
        t['limits']['period']=1850
        p=t['lines']['own']
        p.update(attention=3 if self._testMethodName.endswith('next_period') else
                 (1 if 'expired' in self._testMethodName else 4))

    def ticket(self,ask,caller,slot,issuer='requester'):
        return self.d.keys[issuer].sign('attention',dict(book=self.r.book,caller=self.k(caller),
            request=digest(ask),id=slot,until=wall()+50000))

    def test_previous_signed_place_cannot_be_relabelled_and_each_draw_stays_its_own(self):
        b=self.body(delay=14000)
        p=self.ticket(b,'requester','one')
        self.act('requester','ask','refused',request=b,ticket=None)
        self.act('requester','ask','refused',request=b,ticket=self.ticket(b,'requester','one','other'))
        self.act('other','ask','refused',request=b,ticket=p)
        self.act('requester','ask','refused',request={**b,'path':'online'},ticket=p)
        self.act('requester','ask',request=b,ticket=p)
        self.act('requester','ask','refused',request=b,ticket=p)
        d=self.body('different',agent='other',delay=15000)
        self.act('other','ask','refused',request=d,ticket=self.ticket(d,'other','one'))
        self.act('other','ask',request=d,ticket=self.ticket(d,'other','two'))
        other=self.act('other','allowance',line='own')
        self.assertEqual([x['by'] for x in other['charges']],[self.k('other')])
        a=self.act('da','allowance',line='own')
        self.assertEqual(len(a['charges']),2)
        self.assertEqual(a['debit'],1)
        self.assertEqual(len(self.s()['tickets']),2)
        self.act('db','allowance','refused',line='own')
        self.assertFalse(self.s()['manifest'])

    def test_separate_keys_and_the_front_of_the_next_period(self):
        self.offer(self.body(delay=15000))
        self.offer(self.body('live',delay=15000,agent='other'),who='other')
        self.offer(self.body('third',delay=15000))
        self.offer(self.body('queued',delay=15000),want='held')
        self.offer(self.body('later',delay=15000,agent='other'),who='other',want='held')
        self.act('requester','next-in-line','held',line='own')
        purse=self.s()['pressure']['own']
        self.assertEqual(purse['charged'],3)
        self.assertEqual([r['request']['occurrence'] for r in purse['waiting']],['queued','later'])
        after(max(0,purse['period']+self.t['limits']['period']+30-wall()))
        self.offer(self.body('entrant',delay=15000,agent='agent'),who='agent',want='held')
        for job in ('queued','later','entrant'):
            offer=self.act('requester','next-in-line',line='own')
            self.assertEqual(offer['occurrence'],job)
            a=self.s()['asks'][offer['ask']]
            self.assertEqual(self.s()['arrivals'][a['id']]['act'],a['id'])
            self.assertEqual(a['route']['ask'],a['id'])
        self.assertEqual(self.s()['pressure']['own']['charged'],3)
        self.assertTrue(all(x['state']=='presented' for x in self.s()['pressure']['own']['waiting']))

    def test_expired_and_refused_proposals_cannot_regenerate_after_reopening(self):
        self.offer(self.body(delay=13500))
        self.offer(self.body('old',delay=350,window=800),want='held')
        after(450)
        self.assertEqual(self.act('requester','next-in-line',line='own')['expired'],1)
        self.offer(self.body('waiting',delay=13500),want='held')
        self.act('a','no',line='own')
        self.offer(self.body('after',delay=13500),want='held')
        self.reconsider()
        self.act('requester','next-in-line',line='own')
        s=self.s()
        self.assertEqual([r['state'] for r in s['pressure']['own']['waiting']],
            ['expired','concluded by refusal','concluded by refusal'])
        self.assertFalse(self.act('da','request-list')['offers'])
        self.assertFalse(s['manifest'])
        self.assertFalse(s['no']['own'])

    def test_a_presenter_cannot_reserve_the_owners_reference_by_proposing(self):
        b=self.body('one',delay=2600)
        outsider=self.offer(b)
        holder=self.offer(b,'da')
        self.assertNotEqual(outsider,holder)
        v=self.vote(holder,b)
        self.act('da','commit',ask=holder,basis=v)
        self.enter(holder,b)
        self.vote(outsider,b,want='held')
        self.act('requester','commit','held',ask=outsider,basis=v)
        self.assertEqual(self.r.audit()['localEntries'],1)
        self.assertEqual(self.s()['manifest']['one-0']['ask'],holder)


class History(Live):
    def configure(self,t):
        t['lines']['north'].update(attention=200)
        t['limits']['period']=180000

    def test_one_hundred_repeats_two_paths_one_proposal_and_one_hundred_births(self):
        b=self.body('same','online',delay=100000,window=170000)
        token=None
        for i in range(100):
            presentation=deepcopy(b)
            if i%2:
                presentation['path']='counter'
            presentation['occurrence']='source-'+str(i)
            a=self.offer(presentation)
            if token is None:
                token=a
            self.assertEqual(a,token)
        s=self.s()
        self.assertEqual(len(s['routeLedger']),1)
        self.assertEqual(len(s['arrivals']),100)
        self.assertEqual(len(s['groups']['north']),100)
        self.assertEqual(len(s['asks']),1)
        self.assertEqual(s['pressure']['north']['charged'],100)
        self.assertEqual(s['controls']['north']['floor'],'everyday')
        self.assertFalse(s['exposure']['north']['used'])
        self.assertEqual(len(s['echoes']),99)
        self.assertEqual(s['routing']['north']['next'],1)
        audit=self.act('a','audit-equations',line='north')
        self.assertEqual((audit['errors'],audit['discrepancies']),(0,[]))
        self.assertEqual(audit['against'],'service')
        self.act('b','no',line='north')
        self.assertFalse(self.act('a','request-list')['offers'])

    def test_personal_proposals_raise_the_floor_while_outside_noise_does_not(self):
        b=self.body('light','counter',delay=29000,window=55000)
        target=self.offer(b)
        earlier=self.act('a','review-ask',ask=target)
        for name in ('noise1','noise2','noise3','noise4'):
            self.offer(self.body(name,'online',units=20,delay=29000))
        after_noise=self.act('a','review-ask',ask=target)
        self.assertEqual(earlier['view'],after_noise['view'])
        own=self.body('own','online',units=4,delay=24000)
        original=self.offer(own,'db')
        self.assertEqual(self.offer(own,'db'),original)
        self.assertEqual(self.s()['controls']['north']['floor'],'everyday')
        self.offer(self.body('own2','counter',units=1,delay=29000),'da')
        self.assertEqual(self.s()['controls']['north']['floor'],'serious')
        self.act('a','yes','held',ask=target,review=earlier['review'],
                 shown=digest(earlier['view']),until=b['batch'][0]['until'])
        self.offer(self.body('own3','online',units=10,delay=29000),'db')
        self.assertEqual(self.act('a','review-ask',ask=target)['view']['tier'],'critical')
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.s()['pressure']['north']['charged'],5)

    def test_equation_is_challengeable_in_both_directions_and_recomputes_from_births(self):
        a=self.body('first','online',delay=9600)
        one=self.offer(a)
        copy=self.offer({**a,'occurrence':'changed','path':'counter'})
        self.assertEqual(copy,one)
        other=self.body('second','counter',delay=9600,agent='other')
        other['batch'][0]['text']=a['batch'][0]['text']
        two=self.offer(other,'other')
        copy_act=self.s()['groups']['north'][1]['act']
        self.assertNotEqual(one,two)
        for b,claim,want,by in [(two,'together','separate','other'),(copy_act,'separate','together','recipient')]:
            eq=self.act('requester','assert-equation',line='north',first=one,second=b,proposal=claim)
            self.assertFalse(eq['effect'])
            k=eq['relation']
            self.act('c','challenge-group','refused',line='north',relation=k)
            self.act(by,'challenge-group',line='north',relation=k)
            self.assertTrue(self.s()['controls']['north']['conflicts'])
            self.assertTrue(self.d.bells['a'].listen(self.path,self.r.book))
            self.act('requester','examine-equation','refused',line='north',relation=k)
            now=self.act('b','examine-equation',line='north',relation=k)
            self.assertFalse(now['authority'])
            trace=now['trace']
            self.assertEqual([trace['before'],trace['after']],[claim,want])
            self.assertEqual(sum(trace['charges'].values()),2)
            self.assertFalse(self.s()['controls']['north']['conflicts'])
            self.assertIn('neighbors',trace)
        self.act('a','no',line='north')
        eq=self.act('a','group-record',line='north')['relations'][0]
        self.assertEqual(eq['different'][0],'occurrence')
        self.act('da','challenge-group',line='north',relation=eq['id'])
        self.offer(self.body('discovered','counter',delay=12500))
        trace=self.act('a','examine-equation','held',line='north',relation=eq['id'])['trace']
        self.assertIn('discovered',trace['occurrences'])
        self.assertEqual(trace['standingStops'],1)
        self.assertEqual(trace['distinctProposals'],[1,2])
        view=self.act('a','account',since=0,sections=['equations'],order='forward')['sections']
        self.assertEqual(len(view['equations']['north']['relations']),6)
        self.assertTrue(self.s()['no']['north'])
        self.assertFalse(self.s()['manifest'])

    def test_three_counts_include_retry_rejection_and_release_separately(self):
        b=self.body('twice',path='online',batch=2,delay=1800)
        a=self.approve(b,('da','db'))
        self.enter(a,b,atEntry=False,want='held')
        self.enter(a,b)
        self.enter(a,b,want='refused')
        self.act('a','release',ask=a,row='twice-1')
        report=self.inspect('north')
        r=report['reconciliation']
        self.assertEqual((r['distinctAsks'],len(r['deliveryAttempts']),r['receivedItems'],r['releases']),(1,3,1,1))
        self.assertTrue(r['differentCounts'])
        self.assertEqual(len({x['attempt'] for x in r['deliveryAttempts']}),3)
        self.assertEqual([x['state'] for x in report['rows']],['fulfilled','released'])
        self.assertEqual(self.r.audit()['localEntries'],2)


class OriginalVersion(Live):
    def configure(self,t):
        t['lines']['own'].update(attention=2)
        t['limits']['period']=4000

    def submit(self,request,slot):
        from authority.preparation import place, paid
        actor=self.k('requester')
        pins=self.r.pins
        signed=self.d.keys['requester'].sign('attention',place(pins,request,actor,slot,wall()+40000))
        act=self.packet('requester','ask',**paid(pins,request,actor,actor,signed))
        return act,self.r.response(act)

    def test_a_copy_a_queue_receipt_and_another_sender_cannot_speak_for_the_original(self):
        from authority.preparation import Original
        from authority.codec import Invalid
        from authority.work import basis
        packet=self.body('original',delay=65000,window=150000)
        act,reply=self.submit(packet,'one')
        original=Original(self.r.pins,act,reply)
        saved=original.reservation()
        repeated=self.submit({**packet,'occurrence':'other-name'},'two')
        self.assertEqual(repeated[1]['body']['result']['ask'],digest(act))
        with self.assertRaises(Invalid):
            Original(self.r.pins,*repeated)
        with self.assertRaises(Invalid):
            Original(self.r.pins,act,self.r.receipt(digest(act)))
        queued=self.body('late',delay=58000,window=150000)
        held=self.submit(queued,'third')
        self.assertEqual(held[1]['body']['status'],'held')
        with self.assertRaises(Invalid):
            Original(self.r.pins,*held)
        self.assertNotIn(digest(held[0]),self.s()['asks'])
        self.vote(original.ident,packet)
        self.act('other','commit','refused',**saved)
        for invalid in ({'original':digest(queued)},{'original':digest(packet),'alias':True},
                        {'original':digest(act)},{'original':True}):
            self.act('requester','commit','refused',ask=original.ident,basis=invalid)
        self.assertFalse(self.s()['manifest'])
        commit=self.packet('requester','commit',**saved)
        self.send(commit)
        self.send(commit,'refused')
        self.assertEqual(set(self.s()['manifest']),{'original-0'})
        clock=self.s()['pressure']['own']['period']
        after(max(0,clock+self.t['limits']['period']+30-wall()))
        advance=self.packet('requester','next-in-line',line='own')
        self.assertEqual(self.r.response(advance)['body']['result'],{'permission':False})
        current=self.s()
        later=current['asks'][digest(held[0])]
        self.assertEqual(later['id'],digest(held[0]))
        self.assertEqual(later['originalBasis'],basis(current,later))
        self.assertNotIn(digest(advance),current['asks'])
