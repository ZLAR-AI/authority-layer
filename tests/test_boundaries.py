from authority.codec import digest, encode, verifies, wall
from .common import Live, after


class Boundaries(Live):
    def configure(self,t):
        t['roles']['knocker'].append(self.k('challenger'))
        t['lines']['own'].update(attention=1,fee=1)
        t['people'][self.k('a')]['death'].update(
            voices=[self.k('voice')],institutional={self.k('voice'):self.k('voice2')})
        t['people'][self.k('c')]['failure']=None
        t['people'][self.k('a')]['read']=[]

    def caller(self,p,want='ok'):
        reply=self.r.response(p)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual(body['status'],want)
        self.assertEqual(body['request'],digest(p))
        return body

    def test_wait_history_remains_visible_after_the_last_arrival_is_processed(self):
        first=self.act('bell','knock',target=self.k('a'),mode='incapacity')
        key=first['check']
        query=dict(check=key)
        view=self.act('a','check-state',**query)
        held=self.answer(view,want='held')
        self.assertTrue(held['provisional'])
        self.assertEqual(held['waitingFrom'],first['arrival'])
        self.assertFalse(self.s()['findings'] or self.s()['consequences'])
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])
        self.act('operator','process-knock',**query)
        final=self.act('voice','conclude-check',inquiry=view['inquiry'],**query)
        self.assertFalse(final['transfer'])
        result=self.apply(final)
        self.assertEqual(result['now'],'incapacity')
        done=self.caller(self.packet('a','check-state',**query))['result']
        self.assertEqual((done['state'],done['waiting'],done['toProcess']),('answered',False,0))
        self.assertEqual(done['finding'],final['finding'])
        self.assertEqual(done['knocks'],view['knocks'])
        self.assertEqual(done['waitingFrom'],first['arrival'])

    def test_unsent_knock_cannot_delay_a_transfer_and_arrival_opens_a_new_check(self):
        view=self.case()
        delayed=self.packet('bell','knock',target=self.k('a'),mode='incapacity')
        finding=self.answer(view)
        self.assertEqual(self.apply(finding)['now'],'incapacity')
        later=self.send(delayed)
        self.assertNotEqual(later['check'],view['check'])
        self.assertTrue(self.act('a','check-state',check=later['check'])['waiting'])
        s=self.s()
        self.assertEqual(s['consequences'][finding['consequence']]['state'],'applied')
        self.assertTrue(s['people'][self.k('a')]['uncertain'])

    def test_two_standing_keys_and_two_outsiders_at_a_full_paid_entrance(self):
        target=dict(target=self.k('a'),mode='incapacity')
        self.offer(self.body(delay=90000,window=140000))
        self.offer(self.body('overflow',delay=90000,window=140000),want='held')
        refused=[]
        for actor in ('requester','other'):
            reply=self.caller(self.packet(actor,'knock',**target),'refused')
            refused.append({k:v for k,v in reply.items() if k!='request'})
        self.assertEqual(refused[0],refused[1])
        self.assertEqual(refused[0]['reason'],'no standing')
        self.assertFalse(self.s()['cases'])
        motion=self.caller(self.packet('a','motion',since=0))['result']['events']
        events=[e for e in motion if e['event']=='without standing']
        self.assertEqual(len(events),2)
        for e in events:
            self.assertEqual(e,dict(seq=e['seq'],at=e['at'],event='without standing',
                                    mode='incapacity',change='none'))
        accepted=[]
        packets=[]
        for i in range(51):
            packet=self.packet('bell' if i%2==0 else 'challenger','knock',**target)
            packets.append(packet)
            accepted.append(self.caller(packet)['result'])
            if not i:
                after(5)
        second=self.act('bell','knock',target=self.k('a'),mode='death')
        self.caller(packets[0],'refused')
        key=accepted[0]['check']
        self.assertEqual({r['check'] for r in accepted},{key})
        self.assertEqual({r['charge'] for r in accepted}, {0})
        self.assertNotEqual(second['check'],key)
        self.assertEqual(set(self.s()['cases']),{key,second['check']})
        view=self.caller(self.packet('a','check-state',check=key))['result']
        self.assertEqual((view['costs']['repeatWork'],view['toProcess']),(50,51))
        self.assertEqual(self.act('a','check-state',check=second['check'])['toProcess'],1)
        self.assertGreater(accepted[1]['arrival'],accepted[0]['arrival'])
        self.assertEqual([x['at'] for x in view['knocks']],[r['arrival'] for r in accepted])
        raw=encode(view)
        for p in packets:
            for value in (p['by'],p['signature'],p['body']['id'],digest(p),digest(['one arrival',p])):
                self.assertNotIn(value.encode(),raw)
        self.assertEqual(len({x['token'] for x in view['knocks']}),51)
        for x in view['knocks']:
            self.assertEqual(x['credit'],'a key with standing')
            self.assertEqual(set(x),{'at','credit','token'})
        self.assertEqual(self.s()['pressure']['own']['charged'],1)
        self.assertFalse(self.s()['findings'])

    def test_two_exact_references_and_the_history_of_each_struck_answer(self):
        first=self.case()
        other=self.case('b')
        data=self.reply_data(first)
        for patch in (dict(check=''),dict(inquiry=other['inquiry']),dict(check=other['check'])):
            reply=self.act('voice','check-answer','refused',**{**data,**patch})
            self.assertFalse(reply['determination'])
            self.assertEqual(self.d.last['reason'],'unattributed')
        self.assertEqual(len([e for e in self.s()['events'] if e['kind']=='unattributed answer'
                              and e['struck']]),3)
        self.assertTrue(self.outsider_answer(first,'stranger')['checkUnchanged'])
        self.assertEqual(self.s()['cases'][other['check']]['answers'],[])
        changes=[dict(provenance={**data['provenance'],'design':True}),
                 dict(log='missing'),dict(decision='likely')]
        for change in changes:
            r=self.act('voice','check-answer','held',**{**data,**change})
            self.assertEqual(r,dict(waiting=True,verdict=False,cost='author and case'))
        view=self.act('a','check-state',check=first['check'])
        self.assertTrue(view['waiting'])
        self.assertFalse(view['finding'])
        self.assertEqual(view['costs']['person'],0)
        self.assertEqual(len(view['accounts']),3)
        for row in view['accounts']:
            self.assertTrue(row['struck'])
            self.assertEqual(row['by'],self.k('voice'))
        good=self.answer(first,decision='capable')
        self.assertEqual(good['verdict'],'capable')
        history=self.s()['findings'][good['finding']]['history']
        self.assertEqual(history[:-1],view['accounts'])
        self.assertEqual(history[-1]['decision'],'capable')
        indeterminate=self.answer(other,decision='cannot-determine')
        self.assertEqual(indeterminate['verdict'],'cannot-determine')
        self.assertFalse(indeterminate['transfer'])
        self.assertEqual(self.s()['consequences'][indeterminate['consequence']]['state'],'no transfer')
        self.assertIsNone(self.s()['people'][self.k('b')]['absent'])
        self.apply(indeterminate,want='refused')

    def test_missing_failure_term_preserves_inquiry_and_the_personal_stop(self):
        check=self.case('c')
        self.assertFalse(check['examinationAvailable'])
        self.assertEqual(check['costs']['serviceWork'],1)
        self.answer(check,want='held')
        self.assertTrue(self.act('c','check-state',check=check['check'])['waiting'])
        stop=self.act('c','stop',line='east')
        self.assertEqual(self.s()['no']['east'][self.k('c')],stop['act'])
        self.assertIsNone(self.s()['terms']['people'][self.k('c')]['failure'])
        self.assertFalse(self.s()['findings'] or self.s()['consequences'])

    def test_declared_correction_key_has_no_initial_voice_and_cannot_erase_the_transition(self):
        case=self.case(mode='death')
        self.assertFalse(self.outsider_answer(case,'voice2')['determination'])
        grant=self.answer(case)
        self.apply(grant)
        before=self.s()['consequences'][grant['consequence']]
        finding=grant['finding']
        wrong=self.send(self.paid_motion('voice3','correct-finding',finding=finding),'refused')
        self.assertTrue(wrong['findingStands'])
        self.assertFalse(self.s()['findings'][finding]['withdrawn'])
        self.assertIn('no standing to withdraw',[e['event'] for e in self.act('a','motion',since=0)['events']])
        reply=self.act('voice2','correct-finding',finding=finding)
        self.assertEqual(reply['past'],'stands')
        self.assertEqual(self.s()['findings'][finding]['withdrawal']['by'],self.k('voice2'))
        self.assertEqual(self.s()['consequences'][grant['consequence']],before)
        self.assertFalse(self.act('a','read-finding',finding=finding)['usable'])

    def test_direct_history_and_earlier_terms_without_an_appointed_reader(self):
        ref=self.fact('earlier terms')
        unlinked=self.fact('another statement')
        ask=self.offer(self.body(premises=[ref],delay=60000,window=120000))
        self.assertFalse(self.s()['terms']['people'][self.k('a')]['read'])
        self.act('reader','account','refused',since=0)
        self.act('reader','one-event','refused',event=ref)
        account=self.caller(self.packet('a','account',since=0,sections=['candidateAnchors','dependents'],
                                        order='forward'))['result']
        self.assertEqual(account['answerable'],'the local register')
        self.assertEqual(account['head']['by'],self.r.pins['services'][0])
        self.assertIn('outstanding obligations',account['head']['duty'])
        report=account['sections']
        self.assertEqual([a['state'] for a in report['candidateAnchors']],[ref])
        self.assertEqual(report['dependents'][0]['ask'],ask)
        for key in (ref,unlinked):
            actual=self.caller(self.packet('a','one-event',event=key))['result']
            self.assertEqual(actual['record']['id'],key)
            self.assertEqual(actual['history']['text'],self.s()['facts'][key]['text'])

    def test_open_questions_change_neither_existing_authority_nor_a_live_refusal(self):
        self.act('a','no',line='own')
        before=self.s()
        for code in ('u-007','u-009','u-010','u-011','u-012','u-016','u-020','u-021','u-023','u-042'):
            answer=self.caller(self.packet('a','parked',question=code),'parked')
            self.assertEqual((answer['reason'],answer['result']),(code,{}))
        after_probes=self.s()
        for section in ('people','devices','no','authority','terms','entries','grants','instructions',
                        'controls','appeals','assignments','findings','consequences','manifest'):
            self.assertEqual(after_probes[section],before[section])

    def test_repeated_carrier_reads_leave_one_unnamed_act_and_no_power_to_name_it(self):
        ask=self.offer(self.body(delay=60000,window=120000))
        view=self.act('courier','carrier-doors',ask=ask)
        unnamed=self.act('courier','carrier-no',ask=ask,choice='decline',condition='self',shown=digest(view))
        self.assertEqual(unnamed['charge'],0)
        self.assertFalse(unnamed['spendable'])
        original=self.s()['asks'][ask]['carrier']['unnamed']
        for _ in range(3):
            view=self.caller(self.packet('courier','carrier-doors',ask=ask))['result']
            current=self.s()['asks'][ask]['carrier']
            self.assertEqual(current['unnamed'],original)
            self.assertEqual(current['objections'],[original])
            self.assertIsNone(current['departure'])
        self.act('a','account',since=0)
        data=dict(ask=ask,choice='step-away',condition='self',shown=digest(view))
        self.act('operator','clarify','refused',**data)
        self.act('second','clarify','refused',**data)
        result=self.act('courier','clarify',**data)
        self.assertEqual(result['disposition']['to'],self.k('second'))
        self.assertFalse(result['disposition']['authority'])
        self.assertFalse(self.s()['entries'] or self.s()['findings'] or self.s()['asks'][ask]['votes'])

    def test_credit_entry_survives_an_unread_reply_without_granting_a_filing_power(self):
        ask=self.offer(self.body(delay=60000,window=120000))
        stopped=self.act('a','no',line='own')['act']
        debt=self.act('requester','offer-amends',line='own',ask=ask)['row']
        packet=self.packet('requester','receive-amends',row=debt,conditional=False,invitation=False)
        self.r.submit(packet)
        actual=self.act('requester','amends-status',row=debt)
        self.assertEqual(actual,dict(row=debt,closed=True))
        self.assertEqual(self.s()['entries'][0]['id'],debt)
        self.assertEqual(self.s()['entries'][0]['effect'],{'class':'correction credit'})
        self.act('reader','collect-amends','refused',row=debt)
        self.act('requester','appeal','refused',line='own',subject=stopped,targets=['use'],
                 grounds=dict(kind='scope',basis='desk'),sought='check this path')
        self.assertFalse(self.s()['appeals'])
        self.assertEqual(self.s()['no']['own'][self.k('a')],stopped)

    def test_wrong_carrier_before_and_after_entry_never_speaks_for_the_obligation(self):
        body=self.body(batch=2,delay=2000,window=120000)
        ask=self.approve(body)
        after(max(0,body['batch'][0]['earliest']+30-wall()))
        for row,order in zip(body['batch'],(('courier','second'),('second','courier')),strict=True):
            requests={who:self.packet(who,'deliver',ask=ask,row=row['id'],content=digest(row)) for who in order}
            for who in order:
                reply=self.caller(requests[who],'ok' if who=='courier' else 'refused')
                if who=='second':
                    self.assertEqual(reply['reason'],'only the current carrier')
                    self.assertFalse(reply['result'])
                else:
                    self.assertEqual(reply['result']['row'],row['id'])
            entry=self.act('recipient','read-shelf',row=row['id'])
            self.assertEqual(entry['content'],row['text'])
        self.assertEqual([e['id'] for e in self.s()['entries']],[r['id'] for r in body['batch']])
