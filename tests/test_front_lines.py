from copy import deepcopy
from itertools import combinations

from authority.codec import Invalid, digest, wall
from authority.enrollment import review_material
from authority.returns import facilities
from .common import Live


class CrossLine(Live):
    def test_reader_cannot_change_a_fact_author_stop_or_direct_the_personal_account(self):
        terms=self.s()['terms']['people'][self.k('a')]
        self.assertEqual(terms['presentation']['voice'],'plain')
        self.assertIn(self.k('reader'),terms['read'])
        fields=dict(line='own',text='Counted at opening.',until=wall()+90000,
                    sources=[],changedFrom=None)
        self.act('auditor','supply','refused',**fields)
        self.act('supplier','supply','refused',line='own',text=fields['text'])
        source=self.packet('supplier','supply',**fields)
        ref=self.send(source)['statement']
        self.assertEqual(ref,digest(source))
        first=self.act('reader','retrieve',statement=ref,kind='reliance')
        self.assertEqual(first['view']['supplier'],source['by'])
        self.act('reader','stop','refused',line='own')
        self.act('reader','account','refused',since=0,order='forward',sections=['directions'])
        self.act('reader','retract','refused',statement=ref)
        for line,subject in [('north',ref),('own',self.k('supplier'))]:
            self.act('a','dispute','refused',line=line,subject=subject,
                     targets=['premise'],timing='now')
        self.assertFalse(self.s()['objections'])
        self.dispute(ref,timing='now')
        later=self.act('reader','retrieve',statement=ref,kind='examination')
        for field in ('text','supplier','asGiven','id'):
            self.assertEqual(first['view'][field],later['view'][field])
        self.assertFalse(first['view']['challenges'])
        self.assertEqual(len(later['view']['challenges']),1)
        self.assertEqual(self.act('reader','change-notices')['notices'],[
            dict(statement=ref,status='statement contested',targets=['premise'])])
        state=self.s()
        self.assertFalse(state['no']['own'] or state['authority'] or state['manifest'] or state['entries'])

    def test_each_missing_signal_slot_and_then_both_preserve_an_objection(self):
        directory=self.path/'signals'
        slots={key:directory/digest(self.d.bells[key].pub) for key in 'ab'}
        for lost in ('a','b','ab'):
            ref=self.fact(line='north')
            try:
                for key in lost:
                    slots[key].rename(directory/('offline-'+key))
                packet=self.packet('auditor','dispute',line='north',subject=ref,
                                   targets=['use'],timing='on use')
                response=self.r.response(packet)['body']
                self.assertEqual(response['status'],'ok')
                result=response['result']
                self.assertFalse(result['separateSignal'])
                state=self.s()
                self.assertEqual(state['warnings'][ref],[result['objection']])
                for key in slots:
                    if key not in lost:
                        received=self.d.bells[key].listen(self.path,self.r.book)
                        self.assertEqual([r for r in received if r['address']==ref],
                                         [dict(status='contradiction lodged',address=ref)])
            finally:
                for key in lost:
                    (directory/('offline-'+key)).rename(slots[key])
            for key in lost:
                self.assertFalse(any(r['address']==ref for r in
                                     self.d.bells[key].listen(self.path,self.r.book)))
        self.assertEqual(len(self.s()['objections']),3)

    def test_personal_challenge_blocks_transfer_and_a_foreign_or_repeat_knock_adds_no_wait(self):
        key=self.k('a')
        args=dict(target=key,mode='incapacity')
        self.send(self.d.keys['bell'].act('different-book','knock',args),'refused')
        self.assertFalse(self.s()['cases'])
        packet=self.packet('bell','knock',**args)
        received=self.send(packet)
        self.send(packet,'refused')
        ref=received['check']
        initial=self.act('a','check-state',check=ref)
        self.assertEqual((initial['toProcess'],initial['waitingFrom']),(1,received['arrival']))
        self.act('b','conditions','refused',check=ref,grounds='wrong person')
        result=self.act('a','conditions',check=ref,grounds='the arrangement changed')
        self.assertFalse(result['verdict'])
        self.assertEqual(result['examination'],'continues')
        self.act('operator','process-knock',check=ref)
        current=self.act('a','check-state',check=ref)
        answer=self.answer(current)
        self.apply(answer,want='held')
        self.assertEqual(self.s()['findings'][answer['finding']]['weight'],0)
        self.assertFalse(self.s()['people'][key]['absent'])

    def test_short_carrier_conflict_moves_neither_the_work_nor_the_personal_stop(self):
        a=self.offer(self.body(delay=9000))
        prior=self.s()['asks'][a]['carrier']['current']
        self.act('reader','declare-conflict','refused',ask=a,basis='cannot serve')
        self.act('courier','declare-conflict','refused',ask=a,basis='cannot serve',debt='details')
        actual=self.act('courier','declare-conflict',ask=a,basis='cannot serve')
        self.assertEqual(actual['place'],'unchanged')
        carrier=self.s()['asks'][a]['carrier']
        self.assertEqual(carrier['current'],prior)
        self.assertEqual(carrier['declarations'][prior][0]['words'],'cannot serve')
        self.act('courier','stop','refused',line='own')
        self.assertFalse(self.s()['no']['own'])
        self.act('a','stop',line='own')
        self.assertIn(self.k('a'),self.s()['no']['own'])

    def test_no_unrecorded_dependency_or_second_weight_from_a_similar_path(self):
        self.assertEqual(self.s()['terms']['lines']['north']['paths'],['counter','online'])
        for name in ('north','own'):
            self.assertEqual(self.act('a','independence',line=name)['weight'],1)
        self.act('requester','test-separation','refused',line='own',action=True,loss=True,
                 input=True,egress=True,tests=['local'])
        self.act('auditor','test-separation',line='north',action=True,loss=True,
                 input=True,egress=True,tests=['local'])
        own=self.act('a','independence',line='own')
        self.assertIsNone(own['observation'])
        self.assertTrue(own['refreshRequired'])
        north=self.act('a','independence',line='north')
        self.assertEqual(north['weight'],1)
        self.assertFalse(north['independent'])
        self.assertFalse(north['observation']['supported']['egress'])
        b=self.body('other','counter-copy')
        self.offer(b,want='refused')
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])


def paths(number):
    base=['operator'+number,'device'+number,'supply'+number]
    return [base+['line'+number],base+['radio'+number]]


class Inventory(Live):
    active=False

    def configure(self,t):
        k=self.k
        roster=[k('firstAid'),k('altAid')]
        for name in ('a','b'):
            plan=dict(candidates={h:paths(n) for h,n in zip(roster,'12')},
                      alternatives=[roster],checkedAt=wall())
            plan['self']=name=='b'
            if name=='b':
                plan['personalPath']=['kit']
            t['people'][k(name)]['help']=plan

    def test_a_shared_device_power_or_operator_invalidates_the_whole_election(self):
        for person in ('a','b'):
            for index in range(3):
                modified=deepcopy(self.t)
                help_plan=modified['people'][self.k(person)]['help']
                for route in help_plan['candidates'][self.k('altAid')]:
                    route[index]=paths('1')[0][index]
                help_plan['candidates'][self.k('extraAid')]=[['independent']]
                help_plan['alternatives'][0].append(self.k('extraAid'))
                with self.assertRaises(Invalid):
                    self.r.declare(modified)
        shared=deepcopy(self.t)
        plan=shared['people'][self.k('b')]['help']
        plan['personalPath']=['supply1']
        self.assertTrue(self.r.declare(shared))
        plan['alternatives'][0].pop()
        with self.assertRaises(Invalid):
            self.r.declare(shared)
        self.assertEqual(self.r.audit()['seq'],0)

    def test_flat_paths_reject_nested_or_missing_requirements_duplicates_and_unlisted_helpers(self):
        k=self.k
        for edit in (lambda p:p.update(nodes={'room':['room']}),
                     lambda p:p.update(candidates={k('firstAid'):paths('1')}),
                     lambda p:p.pop('candidates'),
                     lambda p:p.update(unknown=True),
                     lambda p:p['candidates'].update({k('altAid'):[[]]}),
                     lambda p:p['candidates'][k('firstAid')][0].append('device1'),
                     lambda p:p['candidates'][k('firstAid')].append({'asset':'radio1'}),
                     lambda p:p.update(personalPath=['kit']),
                     lambda p:p.update(checkedAt=None),
                     lambda p:p['alternatives'][0].append(k('extraAid'))):
            changed=deepcopy(self.t)
            edit(changed['people'][k('a')]['help'])
            with self.assertRaises(Invalid):
                self.r.declare(changed)
        self.assertFalse(self.s()['terms'] or self.s()['plan'])

    def test_stale_or_future_inventory_holds_despite_all_duty_and_personal_signatures(self):
        for delta in (-2,2):
            self.t['people'][self.k('a')]['help']['checkedAt']=wall()+delta*self.t['limits']['independence']
            proposal=self.d.enroll(want='held')
            self.assertIn('helper',self.d.last['reason'])
            state=self.s()
            self.assertEqual(set(state['plan']['confirm']),set(self.t['people']))
            self.assertFalse(state['terms'] or state['help'])
            self.act('prior','cancel-setup',proposal=proposal)

    def test_a_changed_facility_needs_a_new_signature_and_a_reviewed_roster(self):
        k=self.k
        proof=self.r.declare(self.t)
        modified=deepcopy(self.t)
        for path in modified['people'][k('a')]['help']['candidates'][k('altAid')]:
            path[0]='substitute'
        self.act('prior','propose-setup','refused',terms=modified,declaration=proof)
        p=self.d.setup_offer()
        self.d.accept(p,skip=['firstAid'])
        presented=review_material(self.t,k('a'))
        presented['terms']['terms']['help']['candidates'][k('altAid')][0][0]='substitute'
        self.assertNotEqual(presented,review_material(self.t,k('a')))
        self.act('a','start-setup','refused',proposal=p,material=digest(presented))
        self.d.choose(p,'a',want='refused')
        self.act('prior','activate','held',proposal=p)
        self.assertFalse(self.s()['help'])
        self.act('a','cancel-setup',proposal=p)
        new=self.d.enroll()
        self.assertNotEqual(p,new)
        self.assertEqual(self.s()['terms']['people'][k('a')]['help'],self.t['people'][k('a')]['help'])
        self.assertEqual(self.s()['help'][k('a')]['roster'],[k('firstAid'),k('altAid')])

    def test_each_single_and_pair_of_declared_losses_against_both_enrolled_arrangements(self):
        self.d.enroll()
        snapshot=self.s()
        keys=[self.k('firstAid'),self.k('altAid')]
        assets=[x+n for n in '12' for x in ('operator','device','supply','radio','line')]
        items=assets+keys+['kit']
        for who in ('a','b'):
            owner=self.k(who)
            lost=0
            for size in (1,2):
                for cut in combinations(items,size):
                    row={**snapshot['help'][owner],
                         'down':[f for f in cut if f not in keys],
                         'gone':[f for f in cut if f in keys]}
                    outcome=facilities({'terms':snapshot['terms'],'help':{owner:row}},owner)
                    expected=[key for key,n in zip(keys,'12') if key not in cut and
                              not any(x+n in cut for x in ('operator','device','supply'))
                              and not ('line'+n in cut and 'radio'+n in cut)]
                    self.assertEqual(outcome['usable'],expected)
                    self.assertEqual(outcome['personal'],who=='b' and 'kit' not in cut)
                    if not expected and not outcome['personal']:
                        self.assertEqual(size,2)
                        lost+=1
            self.assertEqual(lost,16 if who=='a' else 0)
        self.assertEqual(self.s()['help'],snapshot['help'])

    def test_physical_route_reports_do_not_displace_the_personal_return_signature(self):
        self.d.enroll()
        owner=self.k('a')
        self.apply(self.answer(self.case()))
        epoch=self.s()['people'][owner]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        self.act('b','facility-loss','refused',person=owner,facility='supply1')
        self.act('a','facility-loss','refused',person=owner,facility='unlisted')
        self.act('a','facility-loss',person=owner,facility='supply1')
        self.assertEqual(self.act('a','help-routes',person=owner)['usable'],[self.k('altAid')])
        self.act('firstAid','position','refused',person=owner)
        self.act('altAid','position',person=owner)
        self.act('altAid','own-return','refused',opening=opening)
        returned=self.returning('a',opening)
        self.assertEqual(returned['declarant'],owner)
        self.assertEqual([h['by'] for h in returned['helpers']],[self.k('altAid')])
        self.assertFalse(self.s()['people'][owner]['absent'])
        self.act('altAid','position','refused',person=owner)

    def test_distinct_media_last_supply_and_personal_materials_are_separate_local_losses(self):
        self.d.enroll()
        helpers=[self.k('firstAid'),self.k('altAid')]
        for name,items in [('a',[('line1',helpers),('radio1',helpers[1:]),('device2',[])]),
                           ('b',[('supply1',helpers[1:]),('supply2',[])])]:
            person=self.k(name)
            for item,usable in items:
                self.act(name,'facility-loss',person=person,facility=item)
                view=self.act(name,'help-routes',person=person)
                self.assertEqual((view['usable'],view['personal']),(usable,name=='b'))
            for helper in ('firstAid','altAid'):
                self.act(helper,'position','refused',person=person)
        self.assertFalse(self.s()['returns'])
        self.act('b','report-loss')
        opening=self.act('b','begin-return',epoch=2,device=self.k('fresh'),
                         proof=self.device_proof(name='b'))['opening']
        self.assertEqual(self.returning('b',opening)['declarant'],self.k('b'))
        self.act('b','facility-loss',person=self.k('b'),facility='kit')
        view=self.act('b','help-routes',person=self.k('b'))
        self.assertFalse(view['personal'] or view['usable'])


class SharedLine(Live):
    def configure(self,t):
        first,second=self.k('firstAid'),self.k('altAid')
        p=t['people'][self.k('a')]['help']
        p.update(candidates={first:paths('1'),second:paths('2')},alternatives=[[first,second]])
        p['self']=False
        p['candidates'][second][0][-1]='line1'

    def test_a_shared_line_is_optional_until_both_radios_are_lost(self):
        person=self.k('a')
        for name in ('radio1','radio2'):
            self.act('a','facility-loss',person=person,facility=name)
        before=self.act('a','help-routes',person=person)
        self.assertEqual(before['usable'],[self.k('firstAid'),self.k('altAid')])
        self.act('a','facility-loss',person=person,facility='line1')
        view=self.act('a','help-routes',person=person)
        self.assertFalse(view['personal'] or view['usable'])
        self.assertEqual(len(self.act('b','help-routes',person=self.k('b'))['usable']),2)
        self.assertFalse(self.s()['returns'])
