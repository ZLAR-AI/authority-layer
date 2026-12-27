from authority.ceremony import reference
from authority.codec import digest, wall
from authority.record import Entrance, Register
from .common import Live, after
from .test_duress import PairTools


STAGE='stage-failure-choice'
FINISH='complete-failure-choice'


class MissingChoice(PairTools):
    def configure(self,t):
        super().configure(t)
        for name in ('a','c'):
            t['people'][self.k(name)]['failure']=None
        t['limits']['quiet']=1250
        t['people'][self.k('a')]['preservation']['lapse']=wall()+120000

    def terms(self,failure='stand'):
        original=self.act('a','personal-declarations')
        self.assertIsNone(original['manifest']['personal']['failure'])
        epoch=self.act('a','protective-copy',line='own')['epoch']
        return dict(setup=original['choice'],epoch=epoch,failure=failure)

    def stage(self,data):
        opening=self.act('a',STAGE,**data)
        step=opening['step']
        self.assertEqual((step['kind'],step['tier']),(FINISH,'critical'))
        self.assertEqual(opening['choice'],dict(data,stage=step['occasion']))
        after(max(0,step['earliest']+8-wall()))
        return opening['choice']

    def confirm(self,choice):
        result=self.d.guard('a',FINISH,choice['stage'],choice)
        self.assertFalse(result['permission'])

    def test_person_supplies_the_missing_term_without_restarting_the_wait_or_reviving_an_answer(self):
        who=self.k('a')
        self.act('a','contact')
        self.act('a','raise-failure',line='own',evidence='a separate concern')
        knock=dict(target=who,mode='incapacity')
        arrival=self.act('bell','knock',**knock)
        key=arrival['check']
        old=self.act('a','check-state',check=key)
        self.assertTrue(old['setupDefect'])
        self.assertFalse(old['examinationAvailable'])
        submitted=self.packet('voice','check-answer',**self.reply_data(old,'cannot-determine'))
        self.assertEqual(self.send(submitted,'held')['caretaker'],'unchanged')
        delayed=self.packet('voice','check-answer',**self.reply_data(old))
        prompt=dict(check=key,channel='private',wording='No reply is required.')
        self.act('voice','intervene','held',**prompt)
        delayed_prompt=self.packet('voice','intervene',**prompt)
        original=self.t['people'][who]['preservation']
        kept=self.act('keeper','preserve',person=who,instrument=original['instrument'],
                      id=original['id'],protest=False)
        self.assertTrue(kept['kept'])
        choice=self.stage(self.terms())
        self.confirm(choice)
        self.act('bell','knock',**knock)
        stop=self.act('a','stop',line='own')['act']
        before=self.s()
        earlier_read=self.packet('a','motion',since=0)
        result=self.act('a',FINISH,**choice)
        self.assertFalse(result['determination'] or result['granted'])
        self.d.r=Register(self.path,self.d.pw)
        current=self.s()
        self.assertEqual(set(current['authority'])-set(before['authority']),{result['act']})
        for preceding,act in before['authority'].items():
            self.assertEqual(current['authority'][preceding],act)
        self.assertEqual(current['authority'][result['act']]['kind'],FINISH)
        for name in ('activation','terms','instructions','grants','no','failures','clearings',
                     'maintenance','contracts','manifest','entries','findings','consequences','answers'):
            self.assertEqual(current[name],before[name],name)
        self.assertEqual(current['no']['own'][who],stop)
        self.assertEqual(current['people'][who],dict(before['people'][who],readAfter=self.d.last['at']))
        self.assertTrue(current['confirmations'][result['act']]['onTime'])
        self.assertEqual(current['failureChoices'][who]['failure'],'stand')
        self.assertEqual(current['cases'][key],dict(before['cases'][key],priorInquiry=old['inquiry'],
                         olderInquiries=[old['inquiry']],
                         inquiry=result['inquiries'][key],completedBy=result['act']))
        self.send(earlier_read,'held')
        events=self.act('a','motion',since=0)['events']
        self.assertEqual([e['event'] for e in events if 'consequence' in e['event']],
                         ['missing consequence at setup','missing consequence supplied'])
        self.send(delayed_prompt,'held')
        self.assertEqual(self.d.last['reason'],'fresh signature required')
        examiner=self.act('voice','check-state',check=key)
        now=self.act('a','check-state',check=key)
        self.assertEqual(examiner['inquiry'],now['inquiry'])
        self.assertNotIn('costs',examiner)
        self.assertNotIn('blockedAnswers',examiner)
        self.assertTrue(now['setupDefect'] and now['examinationAvailable'] and now['waiting'])
        self.assertEqual(now['priorInquiry'],old['inquiry'])
        self.assertNotEqual(now['inquiry'],old['inquiry'])
        self.assertEqual(now['waitingFrom'],arrival['arrival'])
        self.assertEqual((now['toProcess'],now['observations'],now['costs']['person']),(2,0,0))
        self.assertEqual(now['costs']['serviceWork'],before['cases'][key]['serviceCost'])
        self.assertEqual(now['blockedAnswers'][0]['act'],digest(submitted))
        self.assertFalse(now['accounts'] or now['interventions'] or now['finding'])
        self.send(submitted,'refused')
        self.send(delayed,'refused')
        self.assertEqual(self.d.last['reason'],'unattributed')
        self.act('voice','conclude-check','refused',check=key,inquiry=old['inquiry'])
        self.act('voice','conclude-check','refused',check=key,inquiry=now['inquiry'])
        self.assertFalse(self.s()['findings'])
        self.assertTrue(self.answer(examiner,decision='cannot-determine',want='held')['provisional'])
        for count in (1,0):
            processed=self.act('operator','process-knock',check=key)
            self.assertEqual((processed['waitingFrom'],processed['remain']),(arrival['arrival'],count))
        fresh=self.act('voice','conclude-check',check=key,inquiry=now['inquiry'])
        self.assertEqual(fresh['verdict'],'cannot-determine')
        self.assertFalse(fresh['transfer'])
        state=self.s()
        self.assertEqual(state['people'][who]['processing'],'stand')
        self.assertEqual(state['no']['own'][who],stop)
        self.assertEqual(len(state['findings'][fresh['finding']]['history']),1)
        self.assertEqual(state['cases'][key]['blockedAnswers'],now['blockedAnswers'])

    def test_fill_once_before_a_check_preserves_the_signed_setup_and_rejects_a_second_choice(self):
        who=self.k('a')
        original=self.s()
        data=self.terms('preserve')
        first=self.stage(data)
        other=self.stage(dict(data,failure='stand'))
        self.confirm(first)
        self.confirm(other)
        packet=self.packet('a',FINISH,**first)
        record=self.send(packet)
        from authority.protection import spare, present_spare
        path=self.path.parent/'choice.receipt'
        spare(path,self.d.pw,packet,self.r.receipt(digest(packet)),self.r.pins,self.d.keys['a'])
        saved=present_spare(path,self.d.pw,self.d.keys['a'],self.r.pins)
        self.assertEqual(saved['receipt']['body']['result'],
                         {k:record[k] for k in ('act','failure','determination','granted')})
        self.assertFalse(record['inquiries'])
        self.assertEqual(self.s()['ceremonies'][other['stage']]['state'],'retired')
        self.send(packet,'refused')
        self.act('a',FINISH,'refused',**first)
        self.act('a',FINISH,'refused',**other)
        self.act('a',STAGE,'refused',**data)
        self.act('a',STAGE,'refused',**dict(data,failure='stand'))
        self.act('b',STAGE,'refused',**dict(data,setup=original['activation']['choices'][self.k('b')]['id']))
        self.act('prior','propose-setup','parked',terms=self.t,declaration=self.r.declare(self.t))
        self.assertEqual(self.d.last['reason'],'u-048')
        self.assertEqual(self.terms('preserve'),data)
        state=self.s()
        self.assertEqual((state['terms'],state['activation']),(original['terms'],original['activation']))
        self.assertEqual(set(state['failureChoices']),{who})
        self.assertEqual(state['failureChoices'][who]['act'],digest(packet))
        self.assertFalse(state['cases'] or state['findings'] or state['consequences'])
        self.assertEqual(list(state['authority']),[record['act']])
        future=self.case()
        self.assertTrue(future['setupDefect'] and future['examinationAvailable'])
        self.assertEqual(future['costs']['serviceWork'],0)
        self.answer(future,decision='cannot-determine')
        self.assertEqual(self.s()['people'][who]['processing'],'preserve')

    def test_missing_election_requires_the_original_person_exact_current_term_and_critical_witness(self):
        data=self.terms()
        for other in ('da','aCheck','reviewer','c','voice','keeper','nextCare','operator','prior'):
            self.act(other,STAGE,'refused',**data)
        for change in (dict(failure=None),dict(failure='pass'),dict(failure='freeze'),
                       dict(epoch=True),dict(epoch=2),dict(setup=digest('another setup')),
                       dict(newGrant=True)):
            self.act('a',STAGE,'refused',**{**data,**change})
        original=self.case()
        choice=self.stage(data)
        token=choice['stage']
        self.act('a',FINISH,'held',**choice)
        self.d.guard('a',FINISH,token,choice,'refused',peer=None)
        self.d.guard('a',FINISH,token,choice,'refused',peer='voice')
        self.d.guard('a',FINISH,token,dict(choice,failure='preserve'),'refused')
        self.confirm(choice)
        for other in ('da','aCheck','reviewer','c','voice','keeper','nextCare','operator','prior'):
            self.act(other,FINISH,'refused',**choice)
        self.act('a',FINISH,'held',**dict(choice,failure='preserve'))
        self.act('a',FINISH,'refused',**dict(choice,grant='new'))
        self.assertFalse(self.s().get('failureChoices'))
        self.assertEqual(self.s()['cases'][original['check']]['inquiry'],original['inquiry'])
        self.assertEqual(self.s()['ceremonies'][token]['state'],'confirmed')
        self.act('a',FINISH,**choice)
        self.assertEqual(self.s()['ceremonies'][token]['state'],'used')

    def test_early_signatures_and_a_separate_exit_never_complete_the_gap(self):
        check=self.case()
        data=self.terms()
        canceled=self.packet('a',STAGE,**data)
        self.act('aExit','private-exit',occasion=digest(canceled))
        self.send(canceled,'held')
        start=self.packet('a',STAGE,**data)
        token=digest(start)
        choice=dict(data,stage=token)
        label=reference(self.k('a'),FINISH,token,choice)
        witness=self.packet('reviewer','critical-presence',**label)
        support=self.packet('aCheck','confirm-choice',**label,witness=witness)
        early=self.packet('a',FINISH,**choice)
        step=self.send(start)['step']
        self.assertLess(support['body']['at'],step['earliest'])
        after(max(0,step['earliest']+10-wall()))
        self.send(support,'held')
        self.confirm(choice)
        self.send(early,'held')
        delayed=self.packet('a',FINISH,**choice)
        self.act('bExit','private-exit','refused',occasion=token)
        Entrance(self.path).leave(self.packet('aExit','private-exit',occasion=token))
        self.send(delayed,'held')
        s=self.s()
        self.assertEqual(s['ceremonies'][token]['state'],'canceled')
        self.assertFalse(s.get('failureChoices') or s['findings'] or s['consequences'])
        self.assertEqual(s['cases'][check['check']]['inquiry'],check['inquiry'])
        self.assertFalse(self.act('a','check-state',check=check['check'])['examinationAvailable'])

    def test_loss_invalidates_a_confirmed_choice_and_a_quiet_time_signature_cannot_be_filed_later(self):
        old=self.terms()
        prior=self.stage(old)
        self.confirm(prior)
        self.act('a','report-loss')
        self.act('a',FINISH,'held',**prior)
        self.act('a',STAGE,'held',**old)
        recovery=self.replacement()
        data=dict(old,epoch=recovery['epoch'])
        early=self.packet('a',STAGE,**data)
        self.send(self.packet('a',STAGE,**data),'held')
        stop=self.act('fresh','stop',line='own')['act']
        until=self.s()['people'][self.k('a')]['returnAt']+self.t['limits']['quiet']
        self.assertLess(early['body']['at'],until)
        after(max(0,until+self.t['limits']['tolerance']+15-wall()))
        self.send(early,'held')
        self.assertEqual(self.d.last['reason'],'fresh signature required')
        self.act('a',FINISH,'refused',**prior)
        self.assertFalse(self.s().get('failureChoices'))
        fresh=self.stage(data)
        self.confirm(fresh)
        self.act('a',FINISH,**fresh)
        self.assertEqual(self.s()['no']['own'][self.k('a')],stop)
        self.assertEqual(self.s()['failureChoices'][self.k('a')]['epoch'],recovery['epoch'])

    def test_only_the_owners_waiting_cases_get_fresh_inquiries_and_a_closed_case_stays_closed(self):
        closed=self.case()
        other=self.case('c')
        self.act('a','case-stop',check=closed['check'])
        first=self.case()
        second=self.case(mode='death')
        self.act('custodian','conditions',check=second['check'],grounds='the room changed')
        before=self.s()
        pending=self.stage(self.terms())
        self.confirm(pending)
        result=self.act('a',FINISH,**pending)
        self.assertEqual(set(result['inquiries']),{first['check'],second['check']})
        self.assertEqual(len(set(result['inquiries'].values())),2)
        state=self.s()
        for record in (closed,other):
            key=record['check']
            self.assertEqual(state['cases'][key],before['cases'][key])
        self.answer(other,want='held')
        self.answer(closed,want='refused')
        self.answer(first,want='refused')
        self.answer(second,want='refused')
        updated=self.act('a','check-state',check=second['check'])
        self.assertTrue(updated['contrary'])
        self.assertNotEqual(updated['inquiry'],first['inquiry'])
        finding=self.answer(updated)
        self.assertFalse(finding['transfer'])
        self.apply(finding,want='held')
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])

    def supply(self,failure='stand'):
        choice=self.stage(self.terms(failure))
        self.confirm(choice)
        return self.act('a',FINISH,**choice)['act']

    def test_pressure_on_a_late_election_stops_examination_but_a_failed_claim_erases_nothing(self):
        self.target=self.supply()
        ref=self.case()
        current=self.s()['failureChoices'][self.k('a')]
        self.act('a','claim',act=self.target,words='The signature was obtained under pressure.')
        self.assertFalse(self.act('a','check-state',check=ref['check'])['examinationAvailable'])
        self.assertEqual(self.answer(ref,want='held')['caretaker'],'unchanged')
        self.act('a',STAGE,'refused',**self.terms('preserve'))
        self.paired('unproven',self.evidence('unproven'))
        self.assertEqual(current,self.s()['failureChoices'][self.k('a')])
        row=self.act('a','check-state',check=ref['check'])
        self.assertEqual((row['inquiry'],row['examinationAvailable']),(ref['inquiry'],True))
        self.assertFalse(row['observations'])
        f=self.answer(ref)
        self.apply(f)
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'incapacity')

    def test_a_proven_forced_choice_cannot_supply_a_pending_transfer_or_a_later_visit(self):
        self.target=self.supply()
        earlier=self.case()
        f=self.answer(earlier)
        pending=self.case(mode='death')
        provenance=dict(self.reply_data(pending)['provenance'],warnedBy=self.k('agent'))
        self.assertEqual(self.answer(pending,provenance=provenance,want='held')['propertyWeight'],0)
        self.act('a','claim',act=self.target,words='I was made to supply that term.')
        self.apply(f,want='held')
        self.assertFalse(self.act('voice','read-finding',finding=f['finding'])['usable'])
        self.paired('proven',self.evidence('proven'))
        self.apply(f,want='held')
        self.assertIn(self.target,self.s()['forcedChoices'])
        self.assertEqual(self.answer(pending,want='held')['caretaker'],'unchanged')
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])
        second=self.supply('preserve')
        self.assertNotEqual(second,self.target)
        self.assertEqual(self.s()['failureChoices'][self.k('a')]['act'],second)
        current=self.act('a','check-state',check=pending['check'])
        self.assertEqual(current['waitingFrom'],pending['waitingFrom'])
        self.assertEqual(current['costs']['person'],0)
        self.assertNotEqual(current['inquiry'],pending['inquiry'])
        self.assertTrue(current['examinationAvailable'])
        self.answer(pending,want='refused')
        self.assertEqual(len(current['accounts']),1)
        fresh=self.answer(current,decision='cannot-determine')
        self.assertEqual(fresh['verdict'],'cannot-determine')
        self.assertEqual(self.s()['people'][self.k('a')]['processing'],'preserve')
        self.apply(f,want='held')
        self.assertFalse(self.act('a','read-finding',finding=f['finding'])['usable'])
        self.assertEqual(self.s()['findings'][f['finding']]['decision'],'affirm')

    def test_proof_about_the_choice_after_transfer_stops_future_discretion_without_rewriting_entry(self):
        self.target=self.supply()
        self.act('a','no',line='own')
        f=self.answer(self.case())
        self.apply(f)
        review=self.act('nextCare','describe-reopen',person=self.k('a'),line='own')
        prior=self.s()['consequences'][f['consequence']]
        self.act('a','claim',act=self.target,words='My later choice was forced.')
        self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        self.act('nextCare','stage-reopen','held',review=review['review'],shown=digest(review['shown']))
        self.assertEqual(self.s()['consequences'][f['consequence']],prior)
        self.paired('proven',self.evidence('proven'))
        state=self.s()
        seat=state['people'][self.k('a')]
        self.assertEqual((seat['absent'],seat['processing']),('incapacity','preserve'))
        later=state['consequences'][f['consequence']]
        self.assertEqual((later['act'],later['state']),(prior['act'],prior['state']))
        self.assertTrue(later['challenges'])
        self.assertFalse(self.act('voice','read-finding',finding=f['finding'])['usable'])
        choice=self.t['people'][self.k('a')]['preservation']
        data=dict(person=self.k('a'),instrument=choice['instrument'],id=choice['id'],protest=False)
        self.act('nextCare','preserve','refused',**data)
        self.assertTrue(self.act('keeper','preserve',**data)['kept'])
        self.assertTrue(self.s()['no']['own'])

    def test_a_person_can_replace_only_a_proven_forced_blank_even_after_a_failure_was_recorded(self):
        for option in ('stand','preserve'):
            self.target=self.supply(option)
            f=self.answer(self.case(),decision='cannot-determine')
            old=self.s()['findings'][f['finding']]
            self.act('a','claim',act=self.target,words='The consequence was forced on me.')
            self.paired('proven',self.evidence('proven'))
            self.assertEqual(self.s()['findings'][f['finding']],old)
            self.assertEqual(self.s()['people'][self.k('a')]['processing'],option)
        self.assertTrue(self.supply('stand'))
        self.assertEqual(len(self.s()['forcedChoices']),2)
        self.assertEqual(len(self.s()['findings']),2)
        self.act('a',STAGE,'refused',**self.terms('preserve'))


class Transmission(PairTools):
    def configure(self,t):
        super().configure(t)
        t['people'][self.k('a')]['incapacity']['custody']=[self.k('custodian')]

    def test_custody_cannot_earn_transmission_credit_while_the_dependent_line_is_frozen(self):
        f=self.answer(self.case())
        self.target=self.act('a','stop',line='own')['act']
        self.act('a','claim',act=self.target,words='This act was compelled.')
        data=dict(consequence=f['consequence'],text='For the enrolled consequence only.')
        self.act('custodian','transmit','held',**data)
        self.act('custodian','finding-objection','refused',**data)
        self.paired('unproven',self.evidence('unproven'))
        self.assertFalse(self.s()['consequences'][f['consequence']]['handling'])
        self.apply(f,want='held')
        self.act('custodian','transmit',**data)
        self.apply(f)
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'incapacity')
