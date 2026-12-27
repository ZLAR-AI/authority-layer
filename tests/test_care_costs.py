from authority.codec import digest, encode, verifies, wall
from .common import Live, after


class CareCosts(Live):
    def configure(self,t):
        t['people'][self.k('a')]['preservation']['lapse']=wall()+120000
        t['people'][self.k('a')]['process']['prompts']=1
        t['limits']['quiet']=1800

    def caller(self,who,op,want='ok',**data):
        packet=self.packet(who,op,**data)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['request'],body['status']),(digest(packet),want))
        return body['result']

    def standing(self,who='a'):
        return self.caller(who,'account',since=0,sections=['standing'],order='forward')['sections']['standing']

    def view(self,case,who='a'):
        return self.caller(who,'check-state',check=case['check'])

    def prompt(self,case,want='ok'):
        return self.act('voice','intervene',want,check=case['check'],channel='private',
                        wording='No reply is required.')

    def preserve(self,change=False,protest=False,want='ok'):
        person=self.k('a')
        chosen=self.t['people'][person]['preservation']
        offer=dict(chosen['instrument'])
        if change:
            offer['coverage']='A proposed exclusion.'
        return self.act('keeper','preserve',want,person=person,id=chosen['id'],instrument=offer,protest=protest)

    def test_delay_and_record_preservation_cover_the_same_interval_without_charging_the_person(self):
        person=self.k('a')
        initial=self.s()['people'][person]
        first=self.act('bell','knock',target=person,mode='incapacity')
        prompt=self.prompt(first)['prompt']
        before=self.view(first)
        self.assertTrue(before['waiting'])
        self.assertEqual(before['questions'][0]['answer'],'unanswered')
        self.assertEqual(self.act('a','my-task',task='separate')['requestsShown'],0)
        self.act('bell','knock',target=person,mode='incapacity')
        self.act('operator','process-knock',check=first['check'])
        kept=self.preserve(change=True,protest=True)
        self.assertTrue(kept['protest'])
        self.assertFalse(kept['acceptance'])
        self.preserve(want='held')
        after(20)
        stalled=self.view(first)
        self.assertEqual(self.s()['people'][person],initial)
        self.assertTrue(stalled['waiting'])
        self.assertFalse(stalled['finding'])
        self.assertGreater(stalled['costs']['intervalMs'],before['costs']['intervalMs'])
        self.assertEqual(stalled['costs']['start'],first['arrival'])
        self.assertEqual(stalled['costs']['until'],stalled['asOf'])
        self.assertEqual(stalled['costs']['repeatWork'],1)
        self.assertEqual(stalled['preservation'],[kept['receipt']])
        self.assertEqual(stalled['questions'][0]['prompt'],prompt)
        self.assertEqual(stalled['questions'][0]['answer'],'unanswered')
        self.act('a','close-check',check=first['check'])
        closed=self.d.last['at']
        final=self.view(first)
        costs=final['costs']
        elapsed=closed-first['arrival']
        self.assertEqual((costs['until'],costs['intervalMs'],costs['person']),(closed,elapsed,0))
        self.assertEqual(costs['items'][:2],[
            dict(payer='opener',work='delay',intervalMs=elapsed),
            dict(payer='system',work='preserve record',intervalMs=elapsed)])
        self.assertIn(dict(payer='system',work='invitation',act=prompt),costs['items'])
        self.assertIn(dict(payer='system',work='preserve instrument',act=kept['receipt']),costs['items'])
        self.assertTrue(all(r['payer']=='system' for r in costs['items'][1:-1]))
        self.assertEqual(costs['items'][-1],dict(payer='repeat presenter',work='repeat processing',count=1,
                         receipts=[final['knocks'][1]['token']],admissionCharge=0))
        self.assertEqual(final['maintenance'][0]['payer'],'system')
        self.assertIn('lapse',final['maintenance'][0]['necessity'])
        self.assertEqual(self.standing()['caseIntervals'][0]['costs'],costs)
        self.assertEqual(self.view(first)['costs'],costs)

    def test_a_private_objection_follows_only_its_named_preservation_receipt_after_closure(self):
        case=self.case()
        refused=self.preserve(change=True,want='held')['receipt']
        kept=self.preserve(change=True,protest=True)['receipt']
        self.act('a','case-stop',check=case['check'])
        old_view=self.packet('a','check-state',check=case['check'])
        old_request=self.packet('a','check-request',mode=case['mode'])
        before=self.view(case)
        contract=self.s()['contracts']
        original=self.r.receipt(kept)
        self.assertEqual(before['preservation'],[refused,kept])
        for who in ('b','keeper','voice','custodian'):
            self.assertEqual(self.caller(who,'challenge-preservation','refused',item=kept),{})
        for wrong in (case['check'],'slot-a',digest('unrelated')):
            self.act('a','challenge-preservation','refused',item=wrong)
        self.act('a','challenge-preservation','refused',item=kept,approval=True)
        challenge=self.packet('da','challenge-preservation',item=kept)
        saved=self.send(challenge)
        self.assertFalse(saved['admission'] or saved['determination'])
        token=saved['objection']
        self.assertEqual(token,digest(challenge))
        self.send(challenge,'refused')
        self.send(old_view,'held')
        self.send(old_request,'held')
        self.assertEqual(len(self.s()['cases']),1)
        private='The wording was altered.'
        self.act('a','objection-note',objection=token,note=private)
        self.assertEqual(self.act('da','objection-note',objection=token)['notes'],[private])
        self.act('b','objection-note','refused',objection=token)
        self.act('b','withdraw-dispute','refused',objection=token)
        self.act('operator','notify-administration','refused',objection=token)
        record=self.view(case)
        self.assertEqual(record['costs'],before['costs'])
        self.assertEqual(record['maintenance'][0]['objections'],[])
        row=record['maintenance'][1]
        self.assertEqual(row['act'],kept)
        dispute,=row['objections']
        self.assertTrue(dispute['active'])
        self.assertEqual((dispute['objection'],dispute['by']),(token,self.k('da')))
        self.assertEqual(self.standing()['underProtest'][1],row)
        self.assertNotIn(private.encode(),encode(record))
        self.assertNotIn(kept.encode(),encode(self.standing('b')))
        self.assertNotIn(token.encode(),encode(self.view(case,'voice')))
        self.assertNotIn(kept,self.s()['warnings'])
        self.act('a','answer-change',item=kept,answer='repudiate')
        self.assertTrue(self.view(case)['maintenance'][1]['objections'][0]['active'])
        self.act('a','withdraw-dispute',objection=token)
        self.act('a','withdraw-dispute','refused',objection=token)
        history=self.view(case)['maintenance'][1]
        self.assertEqual(history['state'],'repudiate')
        self.assertFalse(history['objections'][0]['active'])
        self.assertTrue(history['objections'][0]['withdrawal'])
        self.assertEqual(self.r.receipt(kept),original)
        self.assertEqual(self.s()['contracts'],contract)
        self.assertFalse(self.s()['recalls'])

    def test_a_voice_can_answer_from_its_copy_without_the_persons_decline_or_dispute_history(self):
        case=self.case()
        self.act('bell','knock',target=self.k('a'),mode=case['mode'])
        prompt=self.prompt(case)['prompt']
        kept=self.preserve()['receipt']
        voice=self.view(case,'voice')
        self.assertEqual(voice['lastLog'],digest(voice['interventions']))
        self.assertEqual(voice['interventions'][0]['act'],prompt)
        self.assertTrue(self.answer(voice,want='held')['provisional'])
        decline=self.packet('a','decline-invitation',check=case['check'],prompt=prompt)
        self.send(decline)
        challenge=self.packet('da','conditions',check=case['check'],grounds='The room changed.')
        self.send(challenge)
        owner=self.view(case)
        self.assertEqual(owner['declined']['act'],digest(decline))
        self.assertEqual(owner['questions'][0]['answer'],'declined')
        self.assertEqual(owner['contrary'][0]['act'],digest(challenge))
        self.assertEqual(owner['maintenance'][0]['act'],kept)
        voice=self.view(case,'voice2')
        self.assertEqual(voice['accounts'][0]['provenance'],owner['accounts'][0]['provenance'])
        self.assertEqual(voice['excluded'][0]['act'],owner['excluded'][0]['act'])
        self.assertFalse({'declined','contrary','knocks','costs','burdens','questions',
                          'maintenance','preservation'} & set(voice))
        self.assertFalse({'byAct','at'} & set(voice['excluded'][0]))
        for secret in (digest(challenge),digest(decline),kept,self.k('da'),'The room changed.'):
            self.assertNotIn(secret.encode(),encode(voice))
        for who in ('custodian','b','operator','keeper','nextCare'):
            self.assertFalse(self.caller(who,'check-state','refused',check=case['check']))
        self.assertEqual(self.view(case)['costs']['person'],0)

    def test_absence_allows_the_chosen_invitation_but_an_open_return_limits_both_keys(self):
        first=self.answer(self.case())
        self.apply(first)
        self.act('voice','correct-finding',finding=first['finding'])
        case=self.case(mode='death')
        prompt=self.prompt(case)['prompt']
        self.act('a','decline-invitation',check=case['check'],prompt=prompt)
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        other=self.act('bell','knock',target=self.k('a'),mode='incapacity')
        notices=self.s()['notices'][self.k('a')]
        self.assertFalse(self.prompt(other,'refused')['delivered'])
        self.assertEqual(self.s()['notices'][self.k('a')],notices)
        for who in ('a','da'):
            self.assertFalse(self.caller(who,'check-state','held',check=case['check']))
            self.assertFalse(self.caller(who,'check-request','held',mode='death'))
            self.assertFalse(self.caller(who,'account','held',since=0))
        copy=self.caller('a','return-copy',opening=opening)['copy']
        self.assertNotIn(case['check'].encode(),encode(copy))
        self.assertNotIn(prompt.encode(),encode(copy))
        self.assertFalse(self.view(other,'voice')['interventions'])
        returned=self.returning('a',opening)['account']['standing']
        by_check={r['check']:r for r in returned['caseIntervals']}
        self.assertEqual(by_check[case['check']]['questions'][0]['answer'],'declined')
        self.assertEqual(by_check[other['check']]['questions'],[])
        self.assertEqual(by_check[other['check']]['costs']['person'],0)
        self.assertEqual(self.view(other,'fresh')['costs'],by_check[other['check']]['costs'])

    def test_loss_deferral_and_recovery_quiet_leave_the_invitation_unused(self):
        case=self.case()
        self.act('a','defer',until=None)
        self.assertFalse(self.prompt(case,'refused')['delivered'])
        self.act('a','defer',until=0)
        self.act('a','report-loss')
        self.assertFalse(self.prompt(case,'refused')['delivered'])
        self.replacement()
        self.assertFalse(self.prompt(case,'refused')['delivered'])
        account=self.view(case,'fresh')
        self.assertEqual(account['questions'],[])
        self.assertEqual(account['interventions'],[])
        self.assertEqual(account['costs']['serviceWork'],3)
        self.assertEqual(account['costs']['person'],0)
        self.assertEqual(len(account['burdens']),3)
        notices=self.s()['notices'][self.k('a')]
        self.assertFalse(any(n['kind']=='examination' for n in notices))
        until=self.s()['people'][self.k('a')]['returnAt']+self.t['limits']['quiet']
        after(max(0,until+self.t['limits']['tolerance']+15-wall()))
        prompt=self.prompt(case)['prompt']
        self.assertEqual(self.view(case,'fresh')['questions'][0]['prompt'],prompt)
        self.prompt(case,'refused')
        self.assertEqual(sum(n['kind']=='examination' for n in self.s()['notices'][self.k('a')]),1)

    def test_an_exclusion_review_is_never_a_prompt_the_person_can_decline(self):
        case=self.case()
        self.act('voice','intervene','refused',check=case['check'],channel='private',wording='Answer now.')
        report=self.view(case,'voice')
        recheck=self.packet('voice','recheck-examination',check=case['check'],inquiry=case['inquiry'],
                            log=report['lastLog'],reason='The instruction impaired the encounter.')
        self.send(recheck)
        self.act('a','decline-invitation','refused',check=case['check'],prompt=digest(recheck))
        final=self.view(case)
        self.assertFalse(final['declined'] or final['questions'])
        self.assertEqual(final['costs']['person'],0)
