from authority.codec import digest, wall, encode
from authority.record import Entrance, Register
from authority.protection import holds_for
from .common import Live, after


class Examination(Live):
    def test_wrong_voice_credits_nothing_arrival_precedes_processing(self):
        self.t['lines']['own']['fee']=2
        for i in range(9):
            self.offer(self.body('issue'+str(i),delay=16000),want='held' if i==8 else 'ok')
        self.assertEqual(self.s()['pressure']['own']['charged'],8)
        wrong=self.act('stranger','knock','refused',target=self.k('a'),mode='incapacity')
        self.assertFalse(wrong['determination'])
        self.assertEqual(self.s()['cases'],{})
        first=self.act('bell','knock',target=self.k('a'),mode='incapacity')
        for i in range(3):
            self.assertEqual(self.act('bell','knock',target=self.k('a'),mode='incapacity')['charge'],0)
        key=first['check']
        view=self.act('da','check-state',check=key)
        self.assertEqual(view['waitingFrom'],first['arrival'])
        self.assertEqual(view['toProcess'],4)
        self.assertNotIn(self.k('bell').encode(),encode(view))
        self.assertNotIn(b'signature',encode(view['knocks']))
        self.assertEqual(view['knocks'][0]['credit'],'a key with standing')
        self.act('db','check-state','refused',check=key)
        earlier=self.packet('voice','check-answer',**self.reply_data(view))
        for name in ('stranger','admin','requester','other','challenger','reviewer','reader','operator'):
            result=self.outsider_answer(view,name)
            self.assertEqual(self.d.last['reason'],'no standing')
            self.assertTrue(result['waiting'] and result['checkUnchanged'])
            self.assertFalse(result['determination'])
        current=self.act('da','check-state',check=key)
        self.assertEqual(current['state'],'open')
        self.assertEqual(current['observations'],0)
        events=self.act('a','motion',since=0)['events']
        item=next(r for r in events if r['event']=='submission without standing')
        self.act('b','investigate','refused',act=item['act'])
        for _ in range(2):
            self.act('a','investigate',act=item['act'])
        self.assertEqual(len(self.s()['investigations']),1)
        provisional=self.send(earlier,'held')
        self.assertTrue(provisional['provisional'])
        self.assertFalse(self.s()['findings'])
        self.act('a','no',line='own')
        for i in range(4):
            result=self.act('operator','process-knock',check=key)
            self.assertEqual(result['remain'],3-i)
            self.assertEqual(result['waitingFrom'],first['arrival'])
        final=self.act('voice','conclude-check',check=key,inquiry=view['inquiry'])
        self.assertFalse(final['transfer'])
        self.assertEqual(final['verdict'],'affirm')
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])
        self.apply(final)
        self.assertIn(self.k('a'),self.s()['no']['own'])

    def test_bad_answer_stays_open_wrong_reference_and_incomplete_intervention(self):
        one=self.case()
        two=self.case('b')
        self.act('voice','check-answer','refused',answer='yes')
        self.answer(one,inquiry=two['inquiry'],want='refused')
        self.answer(one,proof='something else',want='held')
        prime=self.reply_data(one)['provenance']
        prime['design']=True
        self.answer(one,provenance=prime,want='held')
        self.answer(one,provenance={},want='held')
        self.assertFalse(self.s()['findings'])
        self.act('voice','intervene',check=one['check'],channel='private',wording='No reply is required.')
        self.answer(one,want='held')
        again=self.act('a','check-state',check=one['check'])
        self.assertTrue(again['waiting'])
        self.assertEqual(len(again['bad']),4)
        self.assertEqual(again['burden'],'case')
        self.act('a','close-check',check=two['check'],want='refused')
        self.assertTrue(self.act('b','check-state',check=two['check'])['waiting'])
        self.answer(again,decision='capable')
        self.assertIn('personal demand',self.s()['cases'][one['check']]['state'])
        self.answer(two,decision='cannot-determine')
        self.assertEqual('cannot be determined',self.s()['cases'][two['check']]['state'])
        self.assertFalse(self.s()['people'][self.k('b')]['absent'])

    def test_conditions_hold_transfer_without_diagnosis_and_custodian_scope(self):
        a=self.case()
        for burden in ('appear','disclose','pay','reduce-access','answer-now'):
            self.assertEqual(self.act('operator','case-burden','refused',
                                     check=a['check'],demand=burden)['personCost'],0)
        self.act('custodian','conditions',check=a['check'],grounds='the room changed')
        finding=self.answer(a)
        self.apply(finding,want='held')
        self.assertEqual(self.s()['findings'][finding['finding']]['decision'],'affirm')
        b=self.case('b')
        f=self.answer(b)
        self.act('custodian','finding-objection','refused',consequence=f['consequence'],text='not a fact')
        self.assertFalse(self.s()['consequences'][f['consequence']]['challenges'])
        self.act('custodian','transmit',consequence=f['consequence'],text='unchanged')
        self.act('backup','consequence-objection',consequence=f['consequence'],text='wrong successor')
        self.apply(f,want='held')
        self.assertEqual(len(self.s()['consequences'][f['consequence']]['handling']),2)
        self.assertFalse(self.s()['findings'][f['finding']]['withdrawn'])
        self.act('a','no',line='north')
        self.assertEqual(self.act('c','my-task',task='my-own')['requestsShown'],0)

    def test_precedence_earlier_actions_stand_and_return_ends_succession(self):
        self.act('a','no',line='own')
        first=self.answer(self.case())
        self.apply(first)
        earlier=self.reconsider('nextCare','a',line='own')
        self.assertTrue(earlier['available'])
        self.act('a','no',line='own')
        death=self.case(mode='death')
        self.act('nextCare','describe-reopen','held',line='own',person=self.k('a'))
        self.outsider_answer(death,'stranger')
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'incapacity')
        second=self.answer(death,who='voice2')
        transition=self.apply(second,who='voice2')
        self.assertEqual((transition['earlier'],transition['now']),('incapacity','death'))
        self.act('nextCare','describe-reopen','refused',line='own',person=self.k('a'))
        wait=self.reconsider('nextHouse','a',line='own',end=False)
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        objection=self.act('a','objection',opening=opening,target='accounting')['objection']
        self.assertIsNone(self.s()['objections'][objection]['notified'])
        self.act('nextHouse','answer-administration','refused',objection=objection,text='premature')
        note=self.act('operator','notify-administration',objection=objection)
        self.assertGreater(note['notifiedAt'],note['lodgedAt'])
        self.act('nextHouse','answer-administration',objection=objection,text='my account')
        self.act('a','own-return',opening=opening)
        self.act('nextHouse','reopen','refused',stage=wait)
        s=self.s()
        self.assertIn(self.k('a'),s['no']['own'])
        self.assertEqual(s['authority'][earlier['act']]['by'],self.k('nextCare'))
        self.assertIsNone(s['people'][self.k('a')]['absent'])

    def test_withdrawal_and_exact_instrument_caretaker_while_waiting(self):
        case=self.case()
        f=self.answer(case)
        self.apply(f)
        for name in ('voice2','b','other','custodian','stranger','reader','operator','nextCare'):
            r=self.send(self.paid_motion(name,'correct-finding',finding=f['finding']),'refused')
            self.assertFalse(r['standing'])
            self.assertTrue(r['findingStands'])
        self.act('voice','correct-finding',finding=f['finding'])
        self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        other=self.case()
        chosen=self.t['people'][self.k('a')]['preservation']
        base=dict(person=self.k('a'),id=chosen['id'],protest=False)
        for field,value in [('units',2),('coverage','exclusion'),('access','changed')]:
            offer={**chosen['instrument'],field:value}
            self.act('keeper','preserve','held',**base,instrument=offer)
        self.assertFalse(self.s()['contracts'])
        maintained=self.act('keeper','preserve',**base,instrument=chosen['instrument'])
        self.assertTrue(maintained['kept'])
        self.assertFalse(maintained['acceptance'])
        self.assertTrue(self.act('a','check-state',check=other['check'])['waiting'])
        self.act('keeper','preserve','held',**base,instrument=chosen['instrument'])

    def test_protest_preserves_old_only_and_limit_on_broken_conditions(self):
        a=self.case()
        self.act('voice','intervene','refused',check=a['check'],channel='other',wording='Do this now')
        self.answer(self.act('a','check-state',check=a['check']),want='held')
        self.assertFalse(self.s()['findings'])
        choice=self.t['people'][self.k('a')]['preservation']
        reply=self.act('keeper','preserve',person=self.k('a'),id=choice['id'],protest=True,
                       instrument={**choice['instrument'],'units':2})
        self.assertTrue(reply['protest'])
        self.assertEqual(self.s()['contracts'][choice['id']]['instrument'],choice['instrument'])
        self.act('a','answer-change',item=reply['receipt'],answer='repudiate')
        self.assertEqual(self.s()['maintenance'][0]['state'],'repudiate')

    def test_contradiction_or_expiry_stops_new_use(self):
        f=self.answer(self.case())
        self.apply(f)
        self.act('custodian','read-finding',finding=f['finding'])
        self.act('a','challenge-basis',finding=f['finding'],grounds='the basis is no longer available')
        row=self.act('nextCare','read-finding',finding=f['finding'])
        self.assertTrue(row['contrary'])
        self.assertFalse(row['usable'])
        self.assertTrue(self.s()['notices'][self.k('custodian')])
        self.act('nextCare','describe-reopen','held',line='own',person=self.k('a'))


class OtherTerms(Live):
    def configure(self,t):
        t['people'][self.k('a')]['failure']=None
        t['people'][self.k('b')]['incapacity']['count']=2
        t['people'][self.k('c')]['process']['contact']=True
        t['limits']['rhythm']=200
        t['limits']['finding']=800

    def test_no_consequence_no_exam_one_primed_domain_and_rhythm(self):
        a=self.case()
        orphan=self.answer(a,decision='cannot-determine',want='held')
        self.assertEqual(orphan['caretaker'],'unchanged')
        self.assertEqual(self.s()['people'][self.k('a')]['processing'],'active')
        self.assertFalse(self.s()['findings'])
        b=self.case('b')
        self.answer(b,want='held')
        reply=self.answer(b,who='voice2',want='held')
        self.assertEqual((reply['weight'],reply['observations']),(1,2))
        self.assertFalse(self.s()['findings'])
        after(250)
        self.act('operator','scope')
        records=self.s()['cases']
        contact=next(v for v in records.values() if v['person']==self.k('c'))
        self.assertEqual(contact['raised'],'chosen rhythm')
        found=self.answer(self.act('c','check-state',check=contact['id']))
        self.apply(found)
        after(850)
        info=self.act('c','read-finding',finding=found['finding'])
        self.assertFalse(info['usable'])
        self.assertEqual(self.s()['people'][self.k('c')]['processing'],'preserve')
