from copy import deepcopy
from authority.codec import encode, digest, Invalid, wall, public, parse
from authority.ceremony import reference
from authority.record import Entrance
from authority.enrollment import Practice, review_material, exercise, duties
from authority.practice import lesson, review_lesson, DIFFICULTY
from authority.terms import check_terms, RISKS, LEVELS
from .common import Live, after


class EntryChecks(Live):
    active=False

    def test_practice_leaves_no_score_or_obligation_and_each_lesson_has_both_kinds_of_plant(self):
        before=self.r.audit()
        for name in ('no','yes','none','wait','leave'):
            private=Practice(self.t,self.k('a'))
            self.assertNotIn(self.k('b').encode(),encode(private.material))
            self.assertIn('shift',private.private_assessment(True))
            self.assertIn('pattern',private.private_assessment(False))
            self.assertTrue(any('indefinitely' in e['result'] for e in private.material['difficultCases']))
            self.assertEqual(private.material['terms']['authorityChange']['tier'],'critical')
            controls=private.material['challenges']
            self.assertEqual([len(x['cards']) for x in controls],[2,4,6])
            for content in controls:
                self.assertEqual(content['difficulty'],DIFFICULTY)
                self.assertFalse(review_lesson(content)['findings'])
                for reply in ('yes','no'):
                    judgment=private.challenge(content['level'],[reply]*len(content['cards']))
                    self.assertTrue(judgment['findings'])
                    self.assertEqual(judgment['about'],'the exercise alone')
                    self.assertNotIn(self.k('a').encode(),encode(judgment))
            answer=private.try_answer(name)
            self.assertEqual(answer['exercise'],'complete')
            if name in ('no','none','leave'):
                self.assertEqual(answer['agent'],'completed by stopping')
            if name!='leave':
                self.assertEqual(private.take(),[answer])
            self.assertFalse(private.material or private.tried or private.chosen)
            with self.assertRaises(Invalid):
                private.try_answer('yes')
            self.assertEqual(before,self.r.audit())
        for key,value in [('requiresAcceptance',True),('afterRefusal','another reminder'),
                          ('choices',['yes','no']),('cards',[lesson('critical')['cards'][0]])]:
            self.assertTrue(review_lesson({**lesson('critical'),key:value})['findings'])
        with self.assertRaises(Invalid):
            review_lesson({**lesson('everyday'),'difficulty':None})
        self.d.enroll()
        for who in ('operator','requester','a'):
            self.act(who,'practice-score','refused',person=self.k('a'))
        self.assertNotIn(b'habitual',encode(self.s()))
        self.assertFalse(self.s()['notes'])

    def test_closed_election_rejects_untaken_or_conflicting_terms(self):
        a,b=self.k('a'),self.k('b')
        problems=[
            ('duplicate key',lambda t:t['people'][b].update(device=self.k('da'))),
            ('alias guard',lambda t:t['safety'][a].update(confirm=self.k('a'))),
            ('exit equals second',lambda t:t['safety'][a].update(exit=self.k('aCheck'))),
            ('wrong role',lambda t:t['safety'][a].update(witness=self.k('requester'))),
            ('two purposes',lambda t:t['roles']['scheduler'].append(self.k('bell'))),
            ('phantom path',lambda t:t['lines']['own']['paths'].append('online')),
            ('unmatched obligation',lambda t:t['lines']['north']['bound'].pop(b)),
            ('inferred identity',lambda t:t['lines']['own'].update(matchBy='looks similar')),
            ('silent pricing',lambda t:t['lines']['own'].update(priceBy='holder')),
            ('authority by order',lambda t:t['people'][a].update(order=['death'])),
            ('changed terms',lambda t:t.update(automatic=True)),
            ('unselected valuation',lambda t:t['people'][a]['valuation'].pop('own')),
            ('depth',lambda t:t['lines']['own']['tiers']['critical'].update(trials=0)),
            ('time stretch',lambda t:t['limits'].update(tolerance=50)),
            ('review without interval',lambda t:t['limits'].update(review=28)),
            ('missing expertise',lambda t:t['people'][a]['death'].update(voices=[self.k('supplier')])),
            ('answer learned',lambda t:t['lines']['own'].update(invite='predict')),
            ('unauthorized carrier',lambda t:t['lines']['own'].update(carriers=[self.k('agent')])),
            ('helper as voter',lambda t:t['lines']['own']['bound'].update({self.k('altAid'):2})),
            ('no pair',lambda t:t.update(pairs=t['pairs'][:1])),
            ('cheap negative',lambda t:t['criteria'].update(unproven=[])),
            ('lacking consequence',lambda t:t['people'][a].update(failure='automatic approval')),
            ('unprotected reserve',lambda t:t['reserves']['ink']['protect'].pop(a)),
            ('blind rewrite',lambda t:t.update(scoreHistory=[])),
            ('undefined limit',lambda t:t['limits'].update(quiet=None)),
            ('release blank',lambda t:t['lines']['north'].update(paths=['counter',None])),
            ('separate second',lambda t:t['safety'].pop(a)),
            ('omitted helper receipt',lambda t:t['people'][a]['help'].update(alternatives=[])),
            ('fall-through pressure',lambda t:t['people'][a].update(pressure='employer')),
        ]
        for issue,edit in problems:
            t=deepcopy(self.t)
            edit(t)
            with self.assertRaises(Invalid,msg=issue):
                self.r.declare(t)
        class Virtual(dict):
            pass
        with self.assertRaises(Invalid):
            encode(Virtual(self.t))
        self.assertEqual(self.r.audit()['seq'],0)

    def test_no_early_choice_wrong_acceptance_or_live_authority_from_canceled_setup(self):
        p=self.d.setup_offer()
        self.act('a','choose-setup','refused',proposal=p)
        self.act('stranger','cancel-setup','refused',proposal=p)
        self.act('courier','accept-duty','refused',proposal=p,arrangement='other')
        self.act('courier','accept-duty',proposal=p,arrangement=digest(self.t))
        self.act('a','accept-duty','refused',proposal=p,arrangement=digest(self.t))
        self.d.accept(p,skip=['courier'])
        token=self.d.choose(p,'a')
        data={'proposal':p,'choice':token}
        after(55)
        self.act('a','confirm-setup','held',**data)
        self.d.guard('a','confirm-setup',token,data,'refused',peer=None)
        self.d.guard('a','confirm-setup',token,data,'refused',peer='operator')
        self.d.guard('a','confirm-setup',token,data)
        self.act('b','confirm-setup','refused',**data)
        self.act('a','confirm-setup',**data)
        self.act('bExit','private-exit','refused',occasion=token)
        stale=self.packet('prior','activate',proposal=p)
        self.act('aExit','private-exit',occasion=token)
        self.assertFalse(self.s()['terms'])
        self.assertFalse(self.s()['people'])
        newer=self.d.setup_offer()
        self.assertNotEqual(p,newer)
        self.send(stale,'refused')
        self.act('a','confirm-setup','refused',**data)
        self.act('prior','activate','held',proposal=newer)
        self.assertEqual(self.s()['canceled'],[p])

    def test_actual_rehearsal_declares_travel_margin_and_cost_of_a_second_look(self):
        k=self.k('a')
        ordinary=exercise(self.t,k,'own',1,81,True)
        self.assertEqual(ordinary['threshold'],82)
        self.assertFalse(ordinary['allowedByTheseFigures'])
        self.assertTrue(exercise(self.t,k,'own',1,82,True)['allowedByTheseFigures'])
        self.t['people'][k]['valuation']['own']='critical'
        strong=exercise(self.t,k,'own',1,83,True)
        self.assertEqual((strong['threshold'],strong['tier']),(120,'critical'))
        self.assertFalse(strong['allowedByTheseFigures'])
        self.assertTrue(exercise(self.t,k,'own',1,120,True)['allowedByTheseFigures'])
        self.t['lines']['own']['bound'][k]=None
        self.assertFalse(exercise(self.t,k,'own',1,120,True)['allowedByTheseFigures'])
        self.t['lines']['own'].update(mode='private-pin',beneficiaries=[k])
        self.assertTrue(exercise(self.t,k,'own',1,120,True)['allowedByTheseFigures'])
        self.assertEqual(self.r.audit()['seq'],0)


class Choices(Live):
    def test_coerced_first_signature_alone_cannot_lift_a_hold(self):
        f=self.act('a','raise-failure',line='own',evidence='copy absent')['hold']
        token=self.reconsider(hold=f,end=False)
        after(55)
        self.act('da','clear','held',stage=token)
        self.d.guard('a','clear',token,{'stage':token},'refused',peer='operator')
        self.d.guard('a','clear',token,{'stage':token})
        c=self.packet('da','clear',stage=token)
        self.act('bExit','private-exit','refused',occasion=token)
        exit_packet=self.packet('aExit','private-exit',occasion=token)
        Entrance(self.path).leave(exit_packet)
        self.send(c,'held')
        self.assertEqual(self.s()['failures'][f]['decisions'],{})
        self.assertFalse(self.s()['clearings'])
        later=self.reconsider(hold=f)
        self.assertTrue(later['statement']['recorded'])
        self.assertEqual(len(self.s()['clearings']),1)

    def test_second_instrument_bound_to_exact_yes_and_exit_before_effect(self):
        b=self.body(delay=3500)
        a=self.offer(b)
        v=self.act('da','review-ask',ask=a)
        data=dict(ask=a,review=v['review'],shown=digest(v['view']),until=b['batch'][0]['until'])
        after(55)
        self.act('da','yes','held',**data)
        self.d.guard('a','yes',v['review'],data)
        self.act('da','yes','held',**{**data,'until':data['until']+1})
        self.act('da','yes',**data)
        self.act('requester','commit',ask=a,basis=v['view']['authority'])
        self.act('aExit','private-exit',occasion=v['review'])
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        self.assertFalse(self.s()['exposure']['own']['held'])
        self.enter(a,b,want='refused',atEntry=False)
        self.assertFalse(self.s()['no']['own'])

    def test_replacement_challenge_includes_all_roles_and_a_new_stop_closes_it(self):
        self.act('a','report-loss')
        proof=dict(new=self.k('fresh'),epoch=2,proof=self.device_proof())
        self.act('a','recover','refused',**proof)
        step=self.act('a','stage-recovery',**proof)['step']
        after(50)
        self.d.guard('a','recover',step['occasion'],proof,'refused',peer=None)
        self.d.guard('a','recover',step['occasion'],proof)
        self.act('a','no',line='own')
        self.act('a','recover','held',**proof)
        self.assertTrue(self.s()['people'][self.k('a')]['loss'])
        self.replacement()
        self.assertTrue(self.act('fresh','protective-copy',line='own')['latest'])
        self.act('da','no','refused',line='own')


class Weight(Live):
    def configure(self,t):
        t['people'][self.k('b')]['valuation']['north']='critical'
        t['lines']['own']['impact']['disclosure']='serious'

    def test_one_unit_can_be_critical_by_valuation_or_serious_by_consequence(self):
        b=self.body(path='online',delay=4100)
        a=self.offer(b)
        v=self.act('da','review-ask',ask=a)
        self.assertEqual(v['view']['tier'],'critical')
        self.assertEqual(v['view']['tierCost']['exercises'],3)
        self.assertEqual(v['view']['persons'],2)
        self.act('requester','commit','refused',ask=a,basis=v['view']['authority'],tier='everyday')
        self.act('reviewer','second-look','refused',ask=a,basis='hot change')
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.act('da','review-ask',ask=self.offer(self.body('one')))['view']['tier'],'serious')
