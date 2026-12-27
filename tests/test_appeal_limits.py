from copy import deepcopy

from authority.appeals import MISMATCH
from authority.codec import digest, encode, wall
from .common import Live, after
from .test_duress import PairTools


class Comparison(Live):
    def configure(self,t):
        t['people'][self.k('a')]['death'].update(voices=[self.k('voice')],
            institutional={self.k('voice'):self.k('voice2')})

    def wrong(self,name='voice2'):
        self.casefile=self.case(mode='death')
        self.check=self.casefile['check']
        submitted=self.paid_motion(name,'check-answer',**self.reply_data(self.casefile))
        self.assertFalse(self.send(submitted,'refused')['determination'])
        self.ref=digest(submitted)
        return dict(check=self.check,submission=submitted,required=[self.k('voice')],
                    comparison=MISMATCH,gap=None)

    def reading(self,name='a'):
        return self.act(name,'read-comparison',submission=self.ref)

    def powers(self):
        s=self.s()
        return {k:s[k] for k in ('people','authority','no','controls','cases','findings','consequences',
                                 'instructions','grants','entries','failures')}

    def test_losing_a_comparison_copy_is_separate_from_losing_the_original_examination_place(self):
        from tools.withhold import measure, powers, source
        packet=self.wrong()
        before=self.powers()
        self.act('reviewer','compare-submission',**packet)
        self.assertEqual(self.reading()['state'],'complete')
        self.assertEqual(self.powers(),before)
        state,events=source(self.r)
        masks=powers(events[state['activation']['seq']:])
        self.assertEqual(masks['issue-place.check-answer'],masks['check-answer'])
        self.assertNotEqual(masks['check-answer'],masks['compare-submission'])
        copy='present-submission.compare-submission'
        place='present-place.compare-submission'
        self.assertEqual(masks[copy],masks[place])
        self.assertEqual(masks[copy],masks['compare-submission'])
        trial=measure(self.r,'review copy')
        for power in (copy,place,'issue-place.check-answer'):
            self.assertEqual(trial['powers'][power]['deliveries'],1)
            self.assertTrue(trial['powers'][power]['withhold'])
            self.assertIn('access',trial['powers'][power]['differences'][0]['change'])
        self.assertEqual(self.powers(),before)
        self.assertFalse(self.s()['terms']['officePowers'])

    def test_signed_mismatch_preserves_the_designated_answer_and_anonymous_motion(self):
        data=self.wrong()
        authorized=self.packet('voice','check-answer',**self.reply_data(self.casefile))
        before=self.powers()
        altered=deepcopy(data)
        altered['submission']['body']['data']['decision']='deny'
        for row in (altered,dict(data,required=[self.k('voice2')]),dict(data,submission=authorized),
                    dict(data,submission=self.packet('voice2','check-answer',**self.reply_data(self.casefile)))):
            self.act('reviewer','compare-submission','refused',**row)
        result=self.act('reviewer','compare-submission',**data)
        self.assertFalse(result['determination'])
        review=self.reading('reviewer')
        self.assertTrue(review['waiting'])
        self.assertEqual(review['state'],'complete')
        self.assertEqual(review['latest']['comparison'],MISMATCH)
        self.assertEqual(self.powers(),before)
        row=self.s()['comparisons'][self.ref]['history'][0]
        self.assertEqual((row['actual'],row['required'],row['submission']),
                         (self.k('voice2'),data['required'],self.ref))
        self.assertEqual(row['act'],result['review'])
        self.act('b','read-comparison','refused',submission=self.ref)
        motion=self.r.response(self.packet('a','motion',since=0))['body']
        self.assertNotIn(self.k('voice2').encode(),encode(motion))
        self.assertTrue(any(e['event']=='submission without standing' and e['act']==self.ref
                            for e in motion['result']['events']))
        self.assertEqual(self.send(authorized)['verdict'],'affirm')
        self.assertEqual(self.reading()['history'],review['history'])
        self.assertFalse(self.reading()['waiting'])

    def test_a_challenge_adds_only_the_predeclared_correction_relationship(self):
        data=self.wrong()
        self.act('reviewer','compare-submission',**data)
        first=self.reading()['latest']
        before=self.powers()
        body=dict(submission=self.ref,grounds='Consider the continuing institution.')
        self.act('reviewer','challenge-comparison','refused',**body)
        self.act('b','challenge-comparison','refused',**body)
        self.act('voice2','challenge-comparison','refused',**body,determination='affirm')
        self.assertTrue(self.act('voice2','challenge-comparison',**body)['corrected'])
        v=self.reading('voice2')
        self.assertEqual(v['history'],[first,v['latest']])
        self.assertIn('corrections only',v['latest']['comparison'])
        self.assertTrue(v['waiting'])
        self.assertEqual(v['challenges'],1)
        self.outsider_answer(self.casefile,'voice2')
        self.assertEqual(self.powers(),before)

    def test_queue_rewards_and_elapsed_calm_interval_do_not_complete_the_check(self):
        data=self.wrong('voice3')
        before=self.powers()
        for extra in (dict(queueReward=1),dict(restore=True),dict(closed=True),dict(determination='affirm')):
            self.act('reviewer','compare-submission','refused',**data,**extra)
        self.act('operator','compare-submission','refused',**data)
        self.act('reviewer','compare-submission',**data)
        after(self.t['limits']['calm']+30)
        self.act('reviewer','compare-submission','refused',**data)
        r=self.act('voice3','challenge-comparison',submission=self.ref,grounds='I claim a new appointment.')
        self.assertFalse(r['corrected'])
        self.assertTrue(self.reading()['waiting'])
        self.assertEqual(self.powers(),before)

    def test_designation_gap_returns_to_its_chooser_without_a_substitute(self):
        data=self.wrong('voice3')
        spec=dict(check=self.check,voice=self.k('voice'))
        self.act('reviewer','designation-gap','refused',**spec)
        self.act('b','designation-gap','refused',**spec)
        before=self.powers()
        gap=self.act('a','designation-gap',**spec)
        self.assertFalse(gap['verified'] or gap['substitute'])
        self.act('reviewer','compare-submission','refused',**data)
        data['gap']=gap['report']
        result=self.act('reviewer','compare-submission',**data)
        self.assertEqual(self.reading()['gap'],gap['report'])
        notice=self.act('a','motion',since=0)['events'][-1]
        self.assertEqual(notice['comparison'],result['review'])
        self.assertEqual(notice['reports'],[gap['report']])
        self.assertNotIn(self.k('voice3').encode(),encode(notice))
        self.assertEqual(self.powers(),before)


class Appeals(Live):
    def test_imminent_appeal_stays_only_this_order_and_the_party_can_find_it_after_filing(self):
        ref=self.fact(line='north')
        body=self.body(path='counter',premises=[ref],delay=3200)
        ask=self.approve(body,('da','db'))
        subject=self.s()['asks'][ask]['votes'][self.k('a')]['act']
        self.assertEqual(self.act('a','appeal-docket')['items'],[])
        original=self.s()['notices'][self.k('a')]
        after(max(0,body['batch'][0]['earliest']+20-wall()))
        form=dict(line='north',subject=subject,targets=['premise'],sought='Examine the evidence.')
        for i,grounds in enumerate((None,dict(kind='premise',basis='my-assertion'),
                                   dict(kind='scope',basis='south')),1):
            denied=self.act('b','appeal','refused',**form,grounds=grounds)
            self.assertEqual(denied['price'],i)
            self.assertFalse(denied['held'])
        self.assertEqual(self.s()['appeals'],{})
        result=self.act('b','appeal',**form,grounds=dict(kind='premise',basis=ref))
        key=result['appeal']
        self.assertEqual(result['price'],0)
        self.assertTrue(result['held'])
        self.assertFalse(result['referralToHolder'])
        self.assertEqual(self.act('a','appeal-docket')['items'][0]['appeal'],key)
        self.assertEqual(self.act('c','appeal-docket')['items'],[])
        self.act('reviewer','appeal-docket','refused')
        self.act('a','appeal-answer',appeal=key,answer='I stand by my decision.')
        self.act('a','appeal-answer','refused',appeal=key,answer='One more answer.')
        self.act('a','hear-appeal','refused',appeal=key)
        self.enter(ask,body,want='held')
        self.assertEqual(self.d.last['reason'],'imminent effect under appeal')
        self.assertFalse(self.s()['entries'])
        self.assertEqual(self.s()['notices'][self.k('a')],original)
        self.act('supplier','retract',statement=ref)
        self.assertEqual(self.act('b','hear-appeal',appeal=key)['result'],'premise retired')
        self.assertEqual(self.act('a','appeal-room',appeal=key)['state'],'heard')
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.enter(ask,body,want='held')
        self.assertFalse(self.s()['entries'])

    def test_equal_grounds_have_equal_steps_and_no_incentive_to_perform(self):
        ref=self.fact(line='north')
        ask=self.offer(self.body(path='online',premises=[ref],delay=8000))
        traces=[]
        for name,text in [('a','Please reconsider for everyone whose home depends on it.'),('b','Review.')]:
            args=dict(line='north',subject=ask,targets=['premise'],sought=text,
                      grounds=dict(kind='premise',basis=ref))
            receipt=self.act(name,'appeal',**args)
            key=receipt.pop('appeal')
            view=self.act(name,'appeal-room',appeal=key)
            self.assertEqual(view.pop('sought'),text)
            self.assertIsNone(view['answer'])
            outcome=self.act(name,'hear-appeal',appeal=key)
            self.assertEqual(outcome['result'],'confirmed on this record')
            result=self.act(name,'appeal','refused',**dict(args,sought='Again.'))
            self.assertTrue(result['repeated'])
            traces.append((receipt,view,outcome,result))
        self.assertEqual(traces[0],traces[1])

    def test_new_accounting_evidence_requires_the_affected_interval_and_cannot_reverse_a_no(self):
        early=self.inspect('north')['report']
        original=self.act('b','no',line='north')['act']
        args=dict(line='north',subject=original,targets=['accounting'],sought='Check the account.')
        self.act('a','appeal','refused',**args,grounds=dict(kind='accounting',basis=early))
        proof=self.inspect('north')['report']
        args.update(grounds=dict(kind='accounting',basis=proof))
        initial=self.act('a','appeal',**args)
        self.assertEqual(self.act('a','hear-appeal',appeal=initial['appeal'])['result'],'confirmed on this record')
        self.assertTrue(self.act('a','appeal','refused',**args)['repeated'])
        self.act('auditor','alert-omission',line='north',report=proof,span=0,
                 perceived='a missing entry',basis='I witnessed the file.')
        fresh=self.act('a','appeal',**args)
        self.assertEqual(fresh['price'],0)
        outcome=self.act('a','hear-appeal',appeal=fresh['appeal'])
        self.assertEqual(outcome['result'],'completeness re-opened')
        self.assertFalse(outcome['permission'] or outcome['askedAgain'] or outcome['noReversed'])
        self.assertEqual(self.s()['no']['north'][self.k('b')],original)
        self.assertFalse(self.s()['entries'])

    def test_an_existing_condition_invites_fresh_examination_without_creating_endless_grounds(self):
        ask=self.approve(self.body(delay=6500))
        step=self.act('courier','work-draft',ask=ask,draft='prepared page')
        report=self.act('operator','report-carrier-effect',ask=ask,step=step['step'],
                        observation='An outside copy is reported.')['report']
        original=self.s()['notices']
        args=dict(line='own',subject=ask,targets=['use'],sought='Check conditions.',
                  grounds=dict(kind='conditions',basis=report['act']))
        appeal=self.act('a','appeal',**args)['appeal']
        outcome=self.act('a','hear-appeal',appeal=appeal)
        self.assertEqual(outcome['result'],'terms must be examined afresh')
        self.assertFalse(outcome['permission'] or outcome['askedAgain'])
        self.assertTrue(self.act('a','appeal','refused',**args)['repeated'])
        args['grounds']['basis']=self.s()['asks'][ask]['conditions'][-1]['act']
        self.act('a','appeal','refused',**args)
        self.assertEqual(self.s()['notices'],original)
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.assertEqual(len(self.s()['appeals']),1)


class Closed(PairTools):
    def configure(self,t):
        t['limits'].update(pair=100000,evidence=210000)

    def test_both_pairs_and_a_separate_appeal_leave_closed_material_unheard(self):
        old=self.mark()
        evidence=self.evidence('unproven')
        self.paired('unproven',evidence)
        self.act('a','claim',act=self.target,words='I repeat the original report.')
        ids=[r['report'] for r in self.view()['reports']]
        classification=self.paired('no addition',ids,'classify-claim')['classification']
        self.paired('unproven',evidence)
        closed=self.view()
        self.assertIsNone(closed['pair'])
        self.assertFalse(self.s()['controls']['own']['claims'])
        first=self.act('a','challenge-classification','parked',act=self.target,classification=classification)
        self.assertEqual(self.d.last['reason'],'u-037')
        self.assertEqual(first['reliance'],'blocked')
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.act('stranger','add-to-claim','refused',act=self.target,account='Another basis.')
        packet=self.packet('a','add-to-claim',act=self.target,account='The testimony differs.')
        later=self.send(packet,'parked')
        self.send(packet,'refused')
        exhibit=self.act('x2','submit-evidence','parked',act=self.target,kind='positive',
                         record='A conflicting exhibit.',basis=digest(closed['preserved'][-1]))
        pending=[first['pending'],later['pending'],exhibit['pending']]
        for i in range(2):
            self.paired('admit',pending,'hear-addition','parked',pair=i)
            self.assertEqual(self.d.last['reason'],'u-037')
        self.act('a','hear-appeal','refused',appeal=first['pending'])
        ordinary=self.act('a','appeal',line='own',subject=self.target,targets=['use'],
                          grounds=dict(kind='scope',basis='desk'),sought='Check coverage.')
        self.assertFalse(self.act('a','hear-appeal',appeal=ordinary['appeal'])['permission'])
        current=self.view()
        self.assertEqual(current['pending'],pending)
        self.assertEqual(current['cutoff'],old['cutoff'])
        self.assertEqual(current['statusOfCase'],'closed')
        for k in ('conclusions','hearings','classifications','reports','windows','readings'):
            self.assertEqual(current[k],closed[k])
        self.assertTrue(self.s()['controls']['own']['claims'])

    def test_parked_hearing_choices_give_no_office_or_migration(self):
        for question in ('u-037','u-038','u-039','u-040','u-041','u-045'):
            self.act('prior','parked','parked',question=question)
            self.assertEqual(self.d.last['reason'],question)
        names=['hear-addition','hear-appeal','compare-submission','challenge-comparison']
        refusal=self.act('prior','office-request','refused',office='post-closure hearing',powers=names)
        self.assertEqual(refusal['withheld'],names)
        self.assertEqual(refusal['granted'],[])
        self.assertEqual(self.s()['terms']['officePowers'],[])
        self.assertFalse(self.s()['appeals'] or self.s()['claims'])
