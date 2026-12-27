from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from authority.codec import Key, digest, encode, verifies, wall
from authority.record import Entrance
from .common import Live, after


class Rules(Live):
    def configure(self,t):
        people=t['people']
        a=people[self.k('a')]
        for person in people.values():
            person['preservation']['lapse']=wall()+120000
        a['incapacity'].update(voices=[self.k('voice'),self.k('voice2')],withdrawal=None,
                               institutional={self.k('voice'):self.k('voice3')})
        a['death']['voices']=[self.k('voice3')]
        people[self.k('b')]['incapacity']['withdrawal']='freeze'
        people[self.k('c')]['incapacity'].update(successor=None,clear=False,reopen=False,hold='stand')

    def view(self,case,who='a'):
        return self.act(who,'check-state',check=case['check'])

    def pres(self,person='a',**updates):
        item=self.t['people'][self.k(person)]['preservation']
        return dict(dict(person=self.k(person),id=item['id'],instrument=item['instrument'],
                         protest=False),**updates)

    def back(self):
        epoch=self.s()['people'][self.k('a')]['epoch']
        token=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                       proof=self.device_proof(epoch=epoch))['opening']
        return self.returning('a',token)['account']

    def caller(self,packet):
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(reply['body']['request'],digest(packet))
        return reply['body']

    def test_appointed_for_other_question_has_no_verdict_or_identity_in_motion(self):
        death=self.case(mode='death')
        other=self.case()
        before=self.s()['cases']
        ready=self.packet('voice3','check-answer',**self.reply_data(death))
        for who,check in [('voice',death),('voice3',other),('b',death),('db',other)]:
            result=self.outsider_answer(check,who)
            self.assertEqual(self.d.last['reason'],'no standing')
            self.assertTrue(result['waiting'])
            self.assertFalse(result['determination'])
        self.assertEqual(self.s()['cases'],before)
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])
        self.assertEqual(self.act('b','motion',since=0)['events'],[])
        self.act('b','check-state','refused',check=death['check'])
        rows=self.caller(self.packet('a','motion',since=0))['result']['events']
        self.assertNotIn(self.k('db').encode(),encode(rows))
        self.assertNotIn(self.k('b').encode(),encode(rows))
        self.assertEqual(len([r for r in rows if r.get('standing') is False]),4)
        self.act('b','investigate','refused',act=rows[-1]['act'])
        investigation=self.act('a','investigate',act=rows[-1]['act'])['reference']
        self.assertEqual(self.s()['investigations'][investigation]['verifiedKey'],self.k('db'))
        finding=self.send(ready)
        self.assertTrue(self.view(other)['waiting'])
        self.assertFalse(self.view(death)['waiting'])
        self.apply(finding,'voice3')
        account=self.back()
        self.assertNotIn(self.k('db').encode(),encode(account['motion']))
        self.assertIn(investigation,[r.get('reference') for r in account['motion']])
        self.assertFalse(self.view(other)['waiting'])

    def test_thirty_two_signers_and_false_stamps_leave_one_prepared_answer_intact(self):
        ref=self.case()
        prepared=self.packet('voice','check-answer',**self.reply_data(ref))
        noise=[]
        for i in range(32):
            body=self.reply_data(ref,decision='failed',votes=1000,closed=True)
            packet=self.paid_motion(Key.new(),'check-answer',**body)
            noise.append(packet)
            self.assertFalse(self.send(packet,'refused')['determination'])
        self.send(noise[0],'refused')
        altered=deepcopy(prepared)
        altered['body']['data']['evidence']='another statement'
        self.send(altered,'refused')
        impostor=deepcopy(noise[1])
        impostor['by']=self.k('voice')
        self.send(impostor,'refused')
        rows=[e for e in self.s()['events'] if e['kind']=='attributed outsider submission']
        self.assertEqual(len(rows),32)
        self.assertEqual(len(self.s()['motionDebits']),32)
        self.assertEqual(sum(x['units'] for x in self.s()['motionDebits'].values()),64)
        self.assertEqual({r['verifiedKey'] for r in rows},{p['by'] for p in noise})
        self.assertTrue(all(r['cost']=='author' for r in rows))
        self.assertTrue(self.view(ref)['waiting'])
        self.act('voice','apply-finding','refused',finding='failed',consequence='closed')
        self.assertFalse(self.s()['findings'])
        self.apply(self.send(prepared))
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'incapacity')

    def test_two_submissions_share_no_power_and_only_the_named_person_can_stop_one_case(self):
        left=self.case()
        right=self.case(mode='death')
        stop=self.packet('a','case-stop',check=right['check'])
        self.act('b','case-stop','refused',check=right['check'])
        self.assertFalse(self.send(stop)['verdict'])
        self.assertTrue(self.view(left)['waiting'])
        new=self.case(mode='death')
        self.assertNotEqual(right['check'],new['check'])
        self.send(stop,'refused')
        self.answer(right,'voice3',want='refused')
        self.assertTrue(self.view(new)['waiting'])
        good=self.packet('voice','check-answer',**self.reply_data(left))
        bad=self.paid_motion('other','check-answer',**self.reply_data(left))
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts=list(pool.map(self.r.submit,[good,bad]))
        self.assertEqual([r['body']['status'] for r in receipts],['ok','refused'])
        self.answer(left,'other',want='refused')
        self.assertFalse(self.view(left)['waiting'])
        self.assertEqual(len(self.s()['findings']),1)
        self.apply(receipts[0]['body']['result'],want='held')
        self.assertTrue(self.view(new)['waiting'])

    def test_recheck_stops_prior_successor_and_retired_finding_cannot_reappear(self):
        self.act('a','no',line='own')
        first=self.answer(self.case())
        self.apply(first)
        staged=self.reconsider('nextCare',end=False)
        second=self.case()
        ready=self.packet('voice2','check-answer',**self.reply_data(second))
        self.outsider_answer(second,'other')
        act=self.act('a','motion',since=0)['events'][-1]['act']
        self.act('a','investigate',act=act)
        self.act('nextCare','reopen','refused',stage=staged)
        self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        earlier=self.send(ready)
        later=self.answer(self.case())
        self.apply(earlier,'voice2',want='refused')
        self.assertEqual(self.s()['consequences'][earlier['consequence']]['state'],'superseded')
        self.apply(later)
        self.act('backup','consequence-objection',consequence=first['consequence'],text='earlier terms')
        self.assertTrue(self.reconsider('nextCare')['available'])
        self.assertEqual(self.s()['findings'][first['finding']]['supersededBy'],later['finding'])

    def test_other_registry_cannot_resolve_death_or_manufacture_disagreement(self):
        self.act('a','no',line='own')
        first=self.answer(self.case())
        self.apply(first)
        ref=self.case(mode='death')
        answer=self.packet('voice3','check-answer',**self.reply_data(ref,decision='deny'))
        self.outsider_answer(ref,'custodian','deny')
        self.answer(ref,'voice3',mode='incapacity',want='held')
        self.answer(ref,'voice3',evidence='',want='held')
        self.assertEqual(len(self.view(ref)['bad']),2)
        self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        self.act('nextHouse','describe-reopen','refused',person=self.k('a'),line='own')
        self.assertEqual(self.send(answer)['verdict'],'deny')
        self.assertTrue(self.reconsider('nextCare')['available'])
        self.assertEqual(self.s()['people'][self.k('a')]['finding'],first['finding'])

    def test_correction_standing_was_personally_chosen_before_the_first_wrong_request(self):
        self.act('a','no',line='own')
        f=self.answer(self.case())
        self.apply(f)
        past=self.reconsider('nextCare')['act']
        self.act('a','no',line='own')
        stage=self.reconsider('nextCare',end=False)
        own=f['finding']
        correction=self.packet('voice3','correct-finding',finding=own)
        forged=deepcopy(correction)
        forged['body']['data']['finding']='other'
        self.send(forged,'refused')
        outsider=self.send(self.paid_motion('db','correct-finding',finding=own),'refused')
        self.assertEqual((outsider['standing'],outsider['findingStands']),(False,True))
        motion=self.act('a','motion',since=0)
        self.assertNotIn(self.k('db').encode(),encode(motion))
        ref=self.act('a','investigate',act=motion['events'][-1]['act'])['reference']
        self.assertEqual(self.s()['investigations'][ref]['verifiedKey'],self.k('db'))
        self.assertEqual(self.s()['staged'][stage]['status'],'waiting')
        self.assertEqual(self.send(correction)['interval'],'preserve')
        self.act('nextCare','reopen','refused',stage=stage)
        self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        self.act('other','unwind','refused',act=past)
        self.assertEqual(self.s()['authority'][past]['by'],self.k('nextCare'))
        kept=self.act('nextCare','preserve',**self.pres())
        account=self.back()
        self.assertEqual(account['standing']['underProtest'][0]['act'],kept['receipt'])
        self.assertTrue(account['findings'][0]['withdrawn'])
        order=[m['event'] for m in account['motion']]
        self.assertLess(order.index('finding'),order.index('succession'))
        self.assertLess(order.index('withdrawal'),order.index('unchanged terms'))
        self.assertEqual(self.s()['findings'][own]['withdrawal']['by'],self.k('voice3'))

    def test_correction_freeze_survives_challenges_and_the_person_can_end_default_caretaking(self):
        a=self.answer(self.case())
        self.apply(a)
        self.act('voice','correct-finding',finding=a['finding'])
        pending=self.packet('nextCare','preserve',**self.pres())
        self.act('b','end-caretaking','refused',finding=a['finding'])
        self.assertFalse(self.act('a','end-caretaking',finding=a['finding'])['returnMade'])
        self.send(pending,'refused')
        self.assertEqual(self.s()['people'][self.k('a')]['processing'],'freeze')
        b=self.case('b')
        found=self.answer(b)
        self.apply(found)
        self.assertEqual(self.act('voice','correct-finding',finding=found['finding'])['interval'],'freeze')
        self.act('custodian','conditions',check=b['check'],grounds='review the warning')
        self.act('b','challenge-basis',finding=found['finding'],grounds='record lacks context')
        self.act('backup','consequence-objection',consequence=found['consequence'],text='review the date')
        self.assertEqual(self.s()['people'][self.k('b')]['processing'],'freeze')
        self.act('keeper','preserve','held',**self.pres('b'))
        f=self.answer(self.case('c'))
        self.apply(f)
        self.act('voice','correct-finding',finding=f['finding'])
        self.act('nextCare','preserve','refused',**self.pres('c'))
        self.assertFalse(self.s()['maintenance'])

    def test_return_preempts_caretaker_and_later_inquiry_reports_motion_since_return(self):
        f=self.answer(self.case())
        self.apply(f)
        self.act('voice','correct-finding',finding=f['finding'])
        earlier=self.packet('keeper','preserve',**self.pres())
        self.back()
        at=self.s()['seq']
        self.send(earlier,'held')
        ref=self.case(mode='death')
        self.outsider_answer(ref,'db')
        act=self.act('a','motion',since=at)['events'][-1]['act']
        self.act('a','investigate',act=act)
        events=self.act('a','motion',since=at)['events']
        self.assertEqual([e['event'] for e in events],
                         ['personal examination request','submission without standing','investigation opened'])
        self.assertTrue(self.view(ref)['waiting'])
        self.assertFalse(self.s()['contracts'])

    def test_lapse_during_second_inquiry_belongs_only_to_the_appointed_keeper(self):
        first=self.answer(self.case())
        self.apply(first)
        self.act('voice','correct-finding',finding=first['finding'])
        ref=self.case(mode='death')
        original=self.pres()['instrument']
        for actor in ('nextCare','nextHouse'):
            self.act(actor,'preserve','refused',**self.pres())
        self.act('b','check-state','refused',check=ref['check'])
        for attempt in ('summon','suspend','publish','disclose','examine','demand-payment'):
            self.assertFalse(self.act('operator','case-burden','refused',check=ref['check'],
                                      demand=attempt)['permission'])
        prompt=self.act('voice3','intervene',check=ref['check'],channel='private',
                        wording='No reply is required.')
        self.act('a','decline-invitation',check=ref['check'],prompt=prompt['prompt'])
        self.act('voice3','intervene','refused',check=ref['check'],channel='private',
                 wording='No reply is required.')
        proposal=dict(original,coverage='a new exclusion')
        signed=self.packet('keeper','preserve',**self.pres(instrument=proposal,protest=True))
        tampered=deepcopy(signed)
        tampered['body']['data']['instrument']['coverage']='different'
        self.send(tampered,'refused')
        kept=self.send(signed)
        self.assertTrue(kept['protest'])
        self.assertFalse(kept['acceptance'])
        self.act('keeper','preserve','held',**self.pres())
        self.assertEqual(self.s()['contracts']['slot-a']['instrument'],original)
        self.act('a','case-stop',check=ref['check'])
        account=self.view(ref)
        self.assertEqual(account['declined']['prompt'],prompt['prompt'])
        self.assertEqual(len(account['burdens']),6)
        self.assertEqual(account['preservation'],[kept['receipt']])
        self.assertGreaterEqual(account['costs']['serviceWork'],8)
        self.assertEqual(account['costs']['person'],0)
        self.assertEqual(self.view(ref)['costs'],account['costs'])
        record=self.back()['standing']['underProtest'][0]
        self.assertEqual(record['presented'],proposal)
        self.assertTrue(record['underProtest'])
        self.act('b','answer-change','refused',item=kept['receipt'],answer='ratify')
        response=self.act('a','answer-change',item=kept['receipt'],answer='ratify')
        self.assertFalse(response['newAuthority'])
        self.act('a','answer-change','refused',item=kept['receipt'],answer='repudiate')
        self.assertEqual(self.s()['contracts']['slot-a']['instrument'],original)

    def test_one_preserved_instrument_even_with_two_presentations_and_a_disguised_change(self):
        ref=self.case()
        doc=self.pres()['instrument']
        for offer in [dict(units=1),dict(doc,units=2),dict(doc,location='another location'),
                      dict(doc,coverage='no longer protected'),dict(doc,exclusions=['changed'])]:
            result=self.act('keeper','preserve','held',**self.pres(instrument=offer))
            self.assertFalse(result['kept'] or result['acceptance'])
        self.assertFalse(self.s()['contracts'])
        copies=[self.packet('keeper','preserve',**self.pres()) for _ in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(self.r.submit,copies))
        self.assertEqual(sorted(r['body']['status'] for r in rows),['held','ok'])
        accepted=next(r['body'] for r in rows if r['body']['status']=='ok')
        self.assertEqual(self.r.receipt(accepted['request'])['body'],accepted)
        self.assertEqual(self.s()['contracts']['slot-a']['receipt'],accepted['request'])
        self.assertEqual(sum(r['kept'] for r in self.s()['maintenance']),1)
        self.assertTrue(self.view(ref)['waiting'])

    def test_provisional_answer_cannot_outrun_changed_conditions_and_recheck_needs_new_proof(self):
        opened=self.act('bell','knock',target=self.k('a'),mode='incapacity')
        ref=self.view(opened)
        self.assertTrue(self.answer(ref,want='held')['provisional'])
        self.act('a','availability',basis='pause',until=wall()+60000)
        self.act('voice','intervene','refused',check=ref['check'],channel='private',wording='No reply is required.')
        for phrase in ('Reply now','Transfer tomorrow','Last chance'):
            self.act('voice','intervene','refused',check=ref['check'],channel='private',wording=phrase)
        self.act('operator','process-knock',check=ref['check'])
        self.act('voice','conclude-check','refused',check=ref['check'],inquiry=ref['inquiry'])
        now=self.view(ref)
        self.assertEqual(len(now['excluded']),1)
        self.assertFalse(any(row['withinTerms'] for row in now['interventions']))
        self.answer(now,want='held',evidence='no reply')
        self.assertFalse(self.s()['findings'])
        data=dict(check=now['check'],inquiry=now['inquiry'],log=now['lastLog'],reason='pressure created here')
        self.act('operator','recheck-examination','refused',**data)
        self.act('voice','recheck-examination',**data)
        self.answer(now,want='held')
        revised=self.view(ref)
        self.assertEqual(revised['reviews'][0]['excluded'],[r['act'] for r in now['interventions']])
        self.act('a','availability',basis='available',until=wall()+60000)
        f=self.answer(revised,evidence='fresh direct examination')
        row=self.act('a','read-finding',finding=f['finding'])
        self.assertEqual(len([r for r in row['observations'] if r.get('struck')]),2)
        self.assertEqual(row['observations'][-1]['evidence'],'fresh direct examination')
        self.assertEqual(row['observations'][-1]['interventions'],revised['interventions'])
        self.apply(f)

    def test_conditions_challenge_on_the_second_entrance_blocks_already_signed_transfer(self):
        inquiry=self.case()
        f=self.answer(inquiry)
        pending=self.packet('voice','apply-finding',finding=f['finding'],consequence=f['consequence'])
        objection=self.packet('a','conditions',check=inquiry['check'],grounds='I was warned beforehand.')
        Entrance(self.path).leave(objection)
        self.send(pending,'held')
        row=self.act('a','read-finding',finding=f['finding'])
        self.assertEqual(row['contraryConditions'][0]['act'],digest(objection))
        self.assertEqual(row['weight'],0)
        self.assertFalse(row['usable'])
        self.assertTrue(self.act('keeper','preserve',**self.pres())['kept'])
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])
        self.assertTrue(self.act('a','stop',line='own')['effective'])

    def test_contested_history_and_reply_travel_without_extending_or_reactivating_an_old_power(self):
        self.act('a','no',line='own')
        first=self.answer(self.case())
        self.apply(first)
        claim=first['finding']
        self.act('nextCare','describe-reopen',person=self.k('a'),line='own')
        original=self.act('a','read-finding',finding=claim)
        event=self.act('custodian','challenge-basis',finding=claim,grounds='the basis changed')
        reply=dict(finding=claim,challenge=event['challenge'],text='I examined the earlier account.')
        self.act('custodian','answer-contradiction','refused',**reply)
        self.act('voice2','answer-contradiction',**reply)
        self.act('voice','answer-contradiction','refused',**reply)
        held=self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        self.assertEqual(held['basisHistory']['contrary'][0]['reply']['by'],self.k('voice2'))
        self.assertEqual(held['basisHistory']['expires'],original['expires'])
        notices=[r['kind'] for r in self.s()['notices'][self.k('nextCare')]]
        self.assertIn('contested basis',notices)
        self.assertIn('reply to contradiction',notices)
        self.assertFalse(self.s()['findings'][claim]['withdrawn'])
        next_one=self.answer(self.case(),who='voice2')
        self.apply(next_one,'voice2')
        self.assertEqual(self.s()['findings'][next_one['finding']]['previous'],claim)
        self.assertEqual(len(self.s()['findings'][claim]['challenges']),1)
        self.assertTrue(self.reconsider('nextCare')['available'])


    def test_caller_gets_only_the_presentation_even_for_a_tampered_correction(self):
        f=self.answer(self.case())
        good=self.packet('voice','correct-finding',finding=f['finding'])
        bad=self.paid_motion('other','correct-finding',finding=f['finding'])
        changed=deepcopy(good)
        changed['body']['data']['finding']='another'
        for packet in (changed,bad,good):
            view=self.caller(packet)
            self.assertEqual(set(view),{'request','book','status','reason','result'})
            self.assertEqual(view['result'],{'permission':False})
            self.assertEqual((view['status'],view['reason']),('received','presentation only'))
            self.assertEqual(self.s()['findings'][f['finding']]['withdrawn'],packet==good)
        self.assertEqual(self.r.receipt(digest(bad))['body']['status'],'refused')
        self.assertEqual(self.r.receipt(digest(good))['body']['status'],'ok')


class Custody(Live):
    def configure(self,t):
        t['roles']['custodian'].append(self.k('admin'))
        t['people'][self.k('a')]['incapacity']['custody']=[self.k(x) for x in ('custodian','backup','admin')]

    def transmit(self,f,actor,want='ok',op='transmit'):
        return self.act(actor,op,want,consequence=f['consequence'],text='record for this handling')

    def test_elected_chain_can_transmit_without_gaining_clearance_or_power_after_death(self):
        problem=self.act('a','raise-failure',line='own',evidence='unconfirmed copy')['hold']
        f=self.answer(self.case())
        self.transmit(f,'backup','refused')
        for actor in ('custodian','backup','admin'):
            self.apply(f,want='held')
            self.transmit(f,actor)
        self.apply(f)
        self.act('custodian','describe-clear','refused',person=self.k('a'),hold=problem)
        cleared=self.reconsider('nextCare',hold=problem)
        self.assertEqual(self.s()['clearings'][cleared['state']]['by'],self.k('nextCare'))
        self.act('a','challenge-basis',finding=f['finding'],grounds='contrary account')
        self.assertIn('contested basis',[r['kind'] for r in self.s()['notices'][self.k('nextCare')]])
        death=self.answer(self.case(mode='death'))
        self.apply(death)
        self.act('nextCare','describe-reopen','refused',person=self.k('a'),line='own')
        self.assertFalse(self.act('a','read-finding',finding=f['finding'])['usable'])
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'death')

    def test_decline_without_replacement_signed_objections_and_no_release_by_silence(self):
        f=self.answer(self.case())
        self.transmit(f,'custodian',op='decline-consequence')
        self.transmit(f,'custodian','refused')
        self.transmit(f,'admin','refused')
        self.transmit(f,'backup')
        one=self.transmit(f,'admin',op='consequence-objection')
        two=self.transmit(f,'backup',op='consequence-objection')
        self.assertNotEqual(one['entry'],two['entry'])
        self.transmit(f,'admin')
        history=self.act('a','read-finding',finding=f['finding'])
        self.assertTrue(history['usable'])
        self.assertEqual(history['interventions'],[one['entry'],two['entry']])
        chain=history['handling']
        self.assertEqual([r['operation'] for r in chain],['decline-consequence','transmit',
            'consequence-objection','consequence-objection','transmit'])
        for i,item in enumerate(chain):
            self.assertEqual(item['previous'],digest(chain[:i]))
        self.assertNotEqual(history['chain'],digest(chain[::-1]))
        self.act('operator','resolve-consequence','refused',consequence=f['consequence'])
        self.act('requester','refusal-use','refused',line='own',purpose='custodian challenges')
        self.apply(f,want='held')
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])
        self.assertEqual(self.s()['refusalUse'],[])

    def test_fact_objection_reaches_issuer_and_exhausted_custody_cannot_wake_successor(self):
        f=self.answer(self.case())
        self.transmit(f,'custodian','refused',op='finding-objection')
        self.assertEqual(self.s()['notices'][self.k('voice')][-1]['finding'],f['finding'])
        self.assertFalse(self.s()['consequences'][f['consequence']]['challenges'])
        self.transmit(f,'custodian')
        self.transmit(f,'backup')
        self.apply(f,want='held')
        self.transmit(f,'admin',op='decline-consequence')
        self.apply(f,want='held')
        self.send(self.paid_motion('custodian','correct-finding',finding=f['finding']),'refused')
        self.act('voice','correct-finding',finding=f['finding'])
        self.assertTrue(self.s()['findings'][f['finding']]['withdrawn'])

    def test_arrived_consequence_challenge_retires_a_confirmed_successor_stage(self):
        self.act('a','no',line='own')
        f=self.answer(self.case())
        for actor in ('custodian','backup','admin'):
            self.transmit(f,actor)
        self.apply(f)
        stage=self.reconsider('nextCare',end=False)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        self.d.guard('nextCare','reopen',stage,dict(stage=stage))
        packet=self.packet('nextCare','reopen',stage=stage)
        Entrance(self.path).leave(self.packet('backup','consequence-objection',
            consequence=f['consequence'],text='not for this occasion'))
        self.send(packet,'refused')
        self.assertIn(self.k('a'),self.s()['no']['own'])
        self.assertTrue(self.act('a','read-finding',finding=f['finding'])['usable'])
        self.assertEqual(self.s()['people'][self.k('a')]['processing'],'preserve')


class Conditions(Live):
    def configure(self,t):
        t['people'][self.k('a')]['process']['contact']=True
        t['people'][self.k('b')]['incapacity']['count']=2
        t['people'][self.k('c')]['failure']=None
        t['limits']['rhythm']=1800

    def test_foreground_session_can_open_the_persons_silence_check_without_deciding_it(self):
        self.act('a','contact')
        start=self.d.last['at']
        end=start+self.t['limits']['rhythm']
        initial=self.s()
        self.assertFalse(initial['people'][self.k('a')]['rhythmRaised'])
        self.assertFalse(self.r.attend(start+180)['authority'])
        self.assertFalse(self.s()['people'][self.k('a')]['rhythmRaised'])
        result=self.r.attend(end+1000)
        self.assertFalse(result['continuing'] or result['authority'])
        state=self.s()
        self.assertTrue(state['people'][self.k('a')]['rhythmRaised'])
        events=[r for r in state['motions'][self.k('a')] if r['event']=='chosen rhythm' and r['at']>start]
        event,=events
        self.assertGreaterEqual(event['at'],end)
        self.assertEqual(event['state'],'still waiting')
        self.assertIn(event['check'],state['cases'])
        self.assertFalse(state['findings'] or state['consequences'])
        self.assertEqual(state['entries'],initial['entries'])
        self.assertFalse(state['people'][self.k('a')]['absent'])
        self.assertFalse(state['people'][self.k('b')]['rhythmRaised'])
        self.r.attend(wall())
        self.assertEqual(self.s()['cases'],state['cases'])

    def test_contact_restarts_rhythm_once_and_existing_concern_accepts_personal_demand(self):
        self.act('a','contact')
        observed=self.s()['people'][self.k('a')]['contact']
        self.assertEqual(observed,self.d.last['at'])
        after(max(0,observed+self.t['limits']['rhythm']+50-wall()))
        self.act('operator','scope')
        self.act('operator','scope')
        events=self.act('a','motion',since=0)['events']
        raises=[r for r in events if r['event']=='chosen rhythm' and r['at']>observed]
        self.assertEqual(len(raises),1)
        ref=self.case()
        self.assertEqual(ref['check'],raises[0]['check'])
        self.act('a','stop',line='own')
        self.answer(ref,decision='capable')
        self.assertIn('personal demand',self.s()['cases'][ref['check']]['state'])
        self.assertIn(self.k('a'),self.s()['no']['own'])
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])

    def test_no_intervention_or_determination_without_a_personal_failure_election(self):
        ref=self.case('c')
        self.assertTrue(ref['setupDefect'])
        self.act('voice','intervene','held',check=ref['check'],channel='private',wording='No reply is required.')
        self.answer(ref,want='held')
        self.answer(ref,decision='cannot-determine',want='held')
        self.act('voice','conclude-check','refused',check=ref['check'],inquiry=ref['inquiry'])
        view=self.act('c','check-state',check=ref['check'])
        self.assertTrue(view['waiting'])
        self.assertFalse(view['interventions'] or view['accounts'] or view['finding'])
        self.assertEqual(view['costs']['person'],0)
        self.assertGreater(view['costs']['serviceWork'],0)
        self.assertIn('missing consequence at setup',[r['event'] for r in self.act('c','motion',since=0)['events']])
        self.assertEqual(self.s()['people'][self.k('c')]['processing'],'active')

    def test_two_reports_share_one_warning_and_personal_account_suspends_weight_now(self):
        ref=self.case('b')
        self.answer(ref,provenance={},want='held')
        prime=self.reply_data(ref)['provenance']
        prime.update(warnedBy=self.k('agent'),told='the visitors will take control')
        self.answer(ref,provenance=prime,want='held')
        second=self.answer(ref,'voice2',provenance=dict(prime,arrangedBy=self.k('voice2')),want='held')
        self.assertEqual((second['weight'],second['observations']),(1,2))
        self.act('b','conditions',check=ref['check'],grounds='I was told to be afraid.')
        row=self.act('b','check-state',check=ref['check'])
        self.assertEqual(row['corroboration'],0)
        self.assertEqual(len(row['excluded']),2)
        self.assertEqual({r['provenance']['warnedBy'] for r in row['accounts'][1:]},{self.k('agent')})
        self.answer(ref,provenance=dict(prime,design=True),want='held')
        visible=self.act('b','check-state',check=ref['check'])
        self.assertTrue(visible['accounts'][-1]['struck'])
        self.assertEqual(visible['accounts'][-1]['reported']['warnedBy'],self.k('agent'))
        self.answer(ref,'voice',want='held')
        self.answer(ref,'voice2',decision='deny',want='held')
        self.assertEqual(self.d.last['reason'],'answers disagree')
        self.assertFalse(self.s()['findings'])


class Capacity(Live):
    def configure(self,t):
        t['lines']['own'].update(attention=1,fee=1)
        t['people'][self.k('a')]['preservation']['lapse']=wall()+150000
        t['limits']['finding']=4000

    def test_a_full_purse_leaves_prior_work_the_person_and_the_real_answer_available(self):
        work=self.body('continuing',batch=2,delay=5200,window=95000)
        ask=self.approve(work)
        self.offer(self.body('waiting',delay=15000),want='held')
        self.assertEqual(self.s()['pressure']['own']['charged'],1)
        opened=self.act('bell','knock',target=self.k('a'),mode='incapacity')
        self.assertEqual(opened['charge'],0)
        ref=self.case()
        self.assertEqual(ref['check'],opened['check'])
        self.act('operator','process-knock',check=ref['check'])
        self.enter(ask,work)
        self.act('a','no',line='own')
        self.act('a','stop',line='own')
        self.assertTrue(self.act('a','check-state',check=ref['check'])['waiting'])
        self.outsider_answer(ref,'stranger')
        self.answer(ref,decision='capable')
        s=self.s()
        self.assertEqual([e['kind'] for e in s['entries']],['fulfilled','released'])
        self.assertIn(self.k('a'),s['no']['own'])
        self.assertEqual(s['cases'][ref['check']]['state'],'capacity confirmed on personal demand')
        self.assertEqual(s['pressure']['own']['charged'],1)

    def test_expiring_reliance_keeps_original_terms_and_return_displaces_unanswered_basis(self):
        self.act('a','no',line='own')
        first=self.answer(self.case())
        out=self.apply(first)
        claim=first['finding']
        self.act('nextCare','read-finding',finding=claim)
        self.act('a','challenge-basis',finding=claim,grounds='record is disputed')
        after(max(0,out['ends']+self.t['limits']['tolerance']+15-wall()))
        history=self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')['basisHistory']
        self.assertEqual(history['contrary'][0]['state'],'open')
        self.assertFalse(history['withdrawn'])
        self.assertFalse(history['institutional'])
        self.assertGreaterEqual(self.d.last['at'],history['expires'])
        slot=self.t['people'][self.k('a')]['preservation']
        maintained=self.act('nextCare','preserve',person=self.k('a'),id=slot['id'],
                            instrument=slot['instrument'],protest=False)
        self.assertTrue(maintained['kept'])
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        result=self.returning('a',opening)
        self.assertEqual(result['account']['findings'][0]['challenge'],history['contrary'])
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])
        self.assertEqual(self.s()['contracts']['slot-a']['instrument'],slot['instrument'])
