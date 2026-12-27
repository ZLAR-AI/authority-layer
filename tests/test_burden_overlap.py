from authority.codec import digest, wall
from .common import Live, after


class BurdenOverlap(Live):
    def configure(self,t):
        tiers=t['lines']['own']['tiers']
        tiers['serious']['from']=3
        tiers['critical']['from']=4
        t['limits']['period']=180000

    def review(self,ask,tier,distinct,*,personal=2,reserves=(),covered=2):
        shown=self.act('da','review-ask',ask=ask)
        view=shown['view']
        self.assertEqual(view['persons'],1)
        self.assertEqual(view['yourValuation'],'everyday')
        self.assertEqual(view['tier'],tier)
        self.assertEqual(view['secondRequired'],tier=='critical')
        self.assertEqual([trial['allUnits'] for trial in view['results']],
                         [1]*{'everyday':1,'serious':2,'critical':3}[tier])
        path=view['inheritance']
        expected=[self.k('courier')]
        if personal==2:
            expected.extend([self.k('second'),self.k('machine')])
        self.assertEqual(path['carrierOrder'],expected)
        self.assertEqual([step['carrier'] for step in path['cascade']],expected)
        self.assertEqual([step['charge'] for step in path['cascade']],[0]*len(expected))
        self.assertEqual(path['reserveClaims'],list(reserves))
        weight=path['weighing']
        self.assertEqual(weight['underConsideration'],1)
        self.assertEqual(weight['personalCarriage'],personal)
        self.assertEqual(weight['inheritingByInstrument'],distinct-1)
        self.assertEqual(weight['distinctPlaces'],distinct)
        self.assertEqual(weight['reserveObligations'],[
            dict(name=name,coveredPlaces=covered,order=['north','own']) for name in reserves])
        self.assertFalse(weight['likelyClaimsCounted'])
        self.assertEqual(weight['stopCharge'],0)
        return shown

    def sign(self,ask,shown):
        view=shown['view']
        after(max(0,shown['step']['earliest']+5-wall()))
        data=dict(ask=ask,review=shown['review'],shown=digest(view),
                  until=view['offer']['batch'][0]['until']+5000)
        self.d.guard('a','yes',shown['review'],data)
        signed=self.act('da','yes',**data)
        self.assertEqual(signed['terms'],view['authority'])
        vote=self.s()['asks'][ask]['votes'][self.k('a')]
        self.assertEqual(vote['shown'],digest(view))
        self.assertEqual(vote['tier'],view['tier'])
        return signed['act']

    def deliver(self,ask,shown,signature):
        view=shown['view']
        receipt=self.enter(ask,view['offer'])
        self.assertEqual(receipt['authorizedBy'],[signature])
        state=self.s()
        entry=state['entries'][state['done'][receipt['row']]]
        self.assertEqual(entry['kind'],'fulfilled')
        self.assertEqual(entry['burdenAtEntry'],view['inheritance']['weighing'])
        self.assertEqual(entry['decisionSource'],view['authority'])
        self.assertEqual(entry['membershipAtEntry'],view['membership'])
        self.assertEqual(entry['sizeAtEntry'],1)
        self.assertEqual(entry['authority'],[signature])
        return entry

    def test_two_personal_carriers_raise_one_unit_to_serious_but_a_prediction_cannot_raise_it_again(self):
        plan=self.t['lines']['own']
        self.assertEqual(plan['machine'],[self.k('machine')])
        self.assertTrue(set(plan['carriers'])<=self.s()['activation']['duties'].keys())
        bound=self.body('fixed',delay=10000,window=105000)
        bound['carrierBinding']=dict(namedCarrier=self.k('courier'))
        fixed=self.offer(bound)
        self.review(fixed,'everyday',2,personal=1)

        ask=self.offer(self.body('open',delay=4200,window=105000))
        before=self.review(ask,'serious',3)['view']
        fact=self.fact('An extra helper may be available.')
        claim=self.act('x0','carrier-claim',ask=ask,kind='likely inheritor',subject=self.k('c'),
                       support=[fact],statement='This person might receive the work.')
        self.dispute(claim['claim'],targets=['premise'])
        shown=self.review(ask,'serious',3)
        view=shown['view']
        note,=view['examinerClaims']
        self.assertEqual((note['by'],note['subject'],note['act']),(self.k('x0'),self.k('c'),claim['claim']))
        self.assertFalse(note['authority'])
        self.assertTrue(note['disputes'])
        for field in ('authority','membership','inheritance'):
            self.assertEqual(view[field],before[field])
        signed=self.sign(ask,shown)
        self.act('requester','commit',ask=ask,basis=view['authority'])
        self.assertFalse(self.s()['asks'][ask]['reviewer'])
        self.deliver(ask,shown,signed)

    def test_two_carriers_and_shared_ink_require_a_separate_critical_review_at_four_places(self):
        body=self.body('ink',delay=4200,window=105000,draws={'ink':'small'})
        ask=self.offer(body)
        self.assertEqual(set(self.t['reserves']['ink']['protect']),{self.k('a'),self.k('b')})
        shown=self.review(ask,'critical',4,reserves=('ink',))
        basis=shown['view']['authority']
        signed=self.sign(ask,shown)
        after(60)
        self.act('requester','commit','held',ask=ask,basis=basis)
        self.assertEqual(self.d.last['reason'],'separate participant and calm interval')
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.s()['reserves']['ink']['reserved'],0)
        self.act('da','second-look','refused',ask=ask,basis=basis)
        self.assertFalse(self.act('reviewer','second-look',ask=ask,basis=basis)['granted'])
        self.act('requester','commit',ask=ask,basis=basis)
        self.assertEqual(self.s()['asks'][ask]['reviewer']['by'],self.k('reviewer'))
        self.deliver(ask,shown,signed)
        self.assertEqual(self.s()['reserves']['ink']['spent'],1)

    def test_a_new_person_on_a_shared_reserve_changes_a_bound_delivery_above_the_floor(self):
        body=self.body('shared',delay=4200,window=105000,draws={'ink':'small','time':'small'})
        body['carrierBinding']=dict(namedOrder=self.t['lines']['own']['carriers'])
        ask=self.offer(body)
        old=self.review(ask,'serious',3,personal=1,reserves=('ink','time'))
        old_signature=self.sign(ask,old)
        self.act('requester','commit',ask=ask,basis=old['view']['authority'])
        for name in ('ink','time'):
            claim=self.s()['reserves'][name]['obligations'][ask]
            self.assertGreater(claim['after'],self.t['reserves'][name]['floor'])
            self.assertEqual(set(claim['coverage']),{self.k('a'),self.k('b')})
        self.act('requester','affects',line='north',person=self.k('c'),
                 evidence='A third person now depends on the shared reserves.')
        notices=self.s()['notices'][self.k('c')]
        self.assertEqual({n['reserve'] for n in notices if n['kind']=='reserve'},{'ink','time'})
        self.enter(ask,body,want='held')
        self.assertFalse(self.s()['entries'])
        new=self.review(ask,'critical',4,personal=1,reserves=('ink','time'),covered=3)
        self.assertEqual(new['view']['membership'],old['view']['membership'])
        basis=new['view']['authority']
        self.assertNotEqual(basis,old['view']['authority'])
        self.act('dc','review-ask','refused',ask=ask)
        signed=self.sign(ask,new)
        self.assertNotEqual(signed,old_signature)
        self.enter(ask,body,want='held')
        self.assertEqual(self.d.last['reason'],'separate participant and calm interval')
        self.act('reviewer','second-look',ask=ask,basis=basis)
        after(60)
        entry=self.deliver(ask,new,signed)
        self.assertEqual(entry['source'],old['view']['authority'])
        for name in ('ink','time'):
            self.assertEqual(self.s()['reserves'][name]['spent'],1)

    def test_critical_carrier_refusal_and_holder_stop_cost_nothing_and_release_the_draw(self):
        body=self.body('stop',delay=14000,window=105000,draws={'ink':'small'})
        ask=self.approve(body)
        view=self.review(ask,'critical',4,reserves=('ink',))['view']
        allowance=self.act('da','allowance',line='own')
        self.assertEqual(allowance['spent'],1)
        doors=self.act('courier','carrier-doors',ask=ask)
        self.assertEqual(doors['cascade'],view['inheritance']['cascade'])
        refusal=self.act('courier','carrier-no',ask=ask,choice='stop-objection',
                         condition='instruction',shown=digest(doors))
        self.assertEqual(refusal['charge'],0)
        self.assertEqual(refusal['disposition'],dict(state='awaiting authorizer',work=ask,
                         instrument='carrier line',order=2,to=self.k('second'),authority=False,charge=0))
        self.assertEqual(self.s()['reserves']['ink']['reserved'],1)
        stop=self.act('da','stop',line='own')
        self.assertEqual((stop['demand'],stop['retired'],stop['repeatCost']),('retired',['stop'],0))
        self.assertEqual(self.act('da','allowance',line='own'),allowance)
        self.enter(ask,body,want='refused',atEntry=False)
        state=self.s()
        entry,=state['entries']
        self.assertEqual(entry['kind'],'released')
        self.assertIsNone(entry['burdenAtEntry'])
        self.assertIsNone(entry['effect'])
        draw=state['reserves']['ink']['obligations'][ask]
        self.assertEqual((draw['reserved'],draw['spent'],draw['released']),(0,0,1))
