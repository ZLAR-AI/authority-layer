from authority.codec import digest, wall, Unavailable
from authority.duress import evaluation
from .common import after
from .test_duress import PairTools


class Cases(PairTools):
    def configure(self,t):
        t['limits'].update(pair=120000,evidence=240000)

    def returned(self):
        self.apply(self.answer(self.case()))
        epoch=self.s()['people'][self.k('a')]['epoch']
        stage=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                       proof=self.device_proof(epoch=epoch))
        self.returning('a',stage['opening'])
        self.target=self.s()['returns'][self.k('a')]['act']
        after(self.t['limits']['tolerance']+8)

    def claim(self,words='I had to sign.',by='a',**extra):
        return self.act(by,'claim',act=self.target,words=words,**extra)

    def compare(self,label='no addition',want='ok',**kwargs):
        ids=[r['report'] for r in self.view()['reports']]
        return self.paired(label,ids,'classify-claim',want,**kwargs)

    def hearing(self,items):
        self.paired('admit',items,'hear-addition')
        return self.view()['hearings'][-1]['id']

    def response(self,item,hearing,basis):
        return dict(item=item,hearing=hearing,basis=basis,reason='The exhibit concerns the earlier incident.')

    def prepare(self,decision,items,pair=0,op='conclude-claim',v=None,**changes):
        v=v or self.view()
        packet=evaluation(self.r.book,v['case'],v['edition'],v['record'],op,decision,
                          'I compared the original and the later account.',items)
        if op=='classify-claim':
            packet['answers']=self.comparison(v)
        packet.update(changes)
        peer=self.d.keys['x'+str(2*pair+1)].sign('joint-examination',packet)
        return self.packet('x'+str(2*pair),op,act=self.target,packet=packet,second=peer)


class Destination(Cases):
    def test_reader_petition_freezes_return_until_finding_then_succession_requires_its_own_act(self):
        self.returned()
        earlier=self.s()['returns'][self.k('a')]
        self.claim(by='stranger',want='refused')
        self.claim(by='nextCare',want='refused')
        self.assertFalse(self.s()['claims'])
        petition=self.packet('reader','claim',act=self.target,words='Pressure at the return.')
        filed=self.send(petition)
        self.send(petition,'refused')
        self.act('reader','examination','refused',act=self.target)
        self.assertEqual(self.view()['reports'][0]['by'],self.k('reader'))
        self.assertEqual(len(self.view()['reports']),1)
        self.assertEqual(filed['freezeAt'],self.view()['reports'][0]['received'])
        self.assertLess(self.view()['coverage']['actReceived'],filed['freezeAt'])
        self.assertFalse(self.view()['coverage']['continuousObservation'])
        self.assertEqual(self.s()['returns'][self.k('a')],earlier)
        request=self.answer(self.case())
        self.apply(request,want='held')
        self.assertEqual(self.d.last['reason'],'duress line held')
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])
        result=self.paired('unproven',self.evidence('unproven'))
        self.assertFalse(result['authorityCreated'])
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])
        self.assertEqual(self.apply(request)['now'],'incapacity')

    def test_live_objection_after_lift_blocks_succession_and_proven_return_confers_no_power(self):
        self.returned()
        self.claim()
        proof=self.evidence('unproven')
        self.paired('unproven',proof)
        request=self.answer(self.case())
        warning=self.act('x2','add-to-claim','parked',act=self.target,account='A later threat.')['pending']
        self.assertEqual(self.d.last['reason'],'u-037')
        self.assertIsNone(self.view()['pair'])
        self.paired('admit',[warning],'hear-addition','parked',pair=0)
        self.act('a','reopen-examination','refused',act=self.target)
        self.apply(request,want='held')
        self.assertEqual(self.view()['statusOfCase'],'closed')
        self.claim('I can now describe what happened.')
        self.compare('new matter','held')
        heard=self.hearing([warning])
        self.compare(want='held')
        self.compare('new matter')
        fresh=self.evidence('proven',pair=1)
        self.paired('proven',fresh,want='held')
        self.paired('proven',fresh,answers=[self.response(warning,heard,fresh[0])])
        self.apply(request,want='held')
        state=self.s()
        self.assertTrue(state['people'][self.k('a')]['uncertain'])
        self.assertEqual(state['people'][self.k('a')]['processing'],'preserve')
        self.assertIsNone(state['people'][self.k('a')]['absent'])
        self.assertEqual(state['returns'][self.k('a')]['act'],self.target)
        self.assertEqual(state['corrections'][0]['act'],self.target)

    def test_before_and_after_entry_repeat_holds_but_cannot_reverse_or_authorize(self):
        b=self.body(delay=2700)
        a=self.offer(b)
        v=self.vote(a,b)
        self.target=self.s()['asks'][a]['votes'][self.k('a')]['act']
        first=self.claim()
        self.act('requester','commit','held',ask=a,basis=v)
        self.assertEqual(self.s()['asks'][a]['state'],'asked')
        ids=self.evidence('unproven')
        self.assertFalse(self.paired('unproven',ids)['authorityCreated'])
        self.assertFalse(self.s()['manifest'])
        self.act('requester','commit',ask=a,basis=v)
        self.claim()
        self.enter(a,b,want='held')
        self.assertFalse(self.s()['entries'])
        self.compare()
        self.paired('unproven',ids)
        self.enter(a,b)
        delivered=self.s()['entries']
        self.assertEqual(delivered[0]['kind'],'fulfilled')
        repeated=self.claim()
        self.assertEqual(first['case'],repeated['case'])
        self.assertEqual(self.s()['entries'],delivered)
        self.compare()
        self.paired('unproven',ids)
        self.assertEqual(self.s()['entries'],delivered)
        self.assertEqual(len(self.view()['conclusions']),3)

    def test_proven_vote_barred_while_unrelated_holder_reaches_destination(self):
        b=self.body(delay=3500)
        a=self.offer(b)
        view=self.vote(a,b)
        self.target=self.s()['asks'][a]['votes'][self.k('a')]['act']
        self.claim()
        self.paired('proven',self.evidence('proven'))
        self.act('requester','commit','held',ask=a,basis=view)
        self.assertFalse(self.s()['asks'][a]['votes'])
        other=self.body('separate',path='annex',delay=1400)
        fresh=self.approve(other,by=('dc',))
        self.enter(fresh,other)
        self.assertEqual([x['id'] for x in self.s()['entries']],['separate-0'])

    def test_false_reports_keep_clearing_and_original_incident_after_each_hearing(self):
        self.mark()
        earlier=self.s()
        for _ in range(3):
            self.claim()
        v=self.view()
        self.assertEqual(len(v['pending']),3)
        self.assertEqual(len(v['windows']),1)
        hearing=self.hearing(v['pending'])
        ids=self.evidence('unproven')
        self.paired('unproven',ids,want='held')
        self.paired('unproven',ids,answers=[self.response(x,hearing,ids[0]) for x in v['pending']])
        self.assertEqual(self.s()['clearings'],earlier['clearings'])
        self.assertEqual(self.s()['failures'],earlier['failures'])
        self.assertEqual(self.s()['authority'][self.target],earlier['authority'][self.target])
        self.assertFalse(self.s()['controls']['own']['claims'])


class LateContest(Cases):
    def configure(self,t):
        super().configure(t)
        t['limits']['returnWindow']=2000

    def test_verified_late_contest_stays_open_across_expiry_only_restored_seat_can_answer(self):
        self.returned()
        seat=self.k('a')
        prior=self.s()['returns'][seat]
        epoch=self.s()['people'][seat]['epoch']
        self.act('a','contest-return','refused',epoch=epoch,device=self.k('fresh2'),
                 proof=self.device_proof(dev='fresh',epoch=epoch))
        self.assertFalse(self.s()['returns'][seat]['contests'])
        for answer in ('acknowledge','act','refuse'):
            packet=self.packet('a','contest-return',epoch=epoch,device=self.k('fresh2'),
                               proof=self.device_proof(dev='fresh2',epoch=epoch))
            key=self.send(packet)['contest']
            self.send(packet,'refused')
            events=self.act('a','motion',since=0)['events']
            self.assertEqual(sum(r.get('contest')==key for r in events),1)
            self.assertFalse(any(r.get('contest')==key for r in self.act('b','motion',since=0)['events']))
            if answer=='acknowledge':
                after(self.t['limits']['returnWindow']+35)
                self.assertIsNone(self.s()['returns'][seat]['contests'][key]['response'])
            data=dict(contest=key,answer=answer)
            if answer=='act':
                self.act('a','answer-contest','refused',**data,act='missing')
                data['act']=self.act('a','no',line='own')['act']
            self.act('fresh2','answer-contest','refused',**data)
            self.assertFalse(self.act('a','answer-contest',**data)['changed'])
            self.act('a','answer-contest','refused',**data)
            r=self.s()['returns'][seat]
            self.assertEqual(r['contests'][key]['response']['response'],answer)
            if answer=='act':
                self.assertEqual(r['contests'][key]['response']['linked'],data['act'])
            self.assertEqual((r['state'],r['act']),('complete',prior['act']))


class Challenges(Cases):
    def test_exact_pair_current_evidence_and_opposite_polarity_on_one_host(self):
        self.mark()
        initial=self.view()
        self.assertEqual(initial['weight'],1)
        self.assertEqual(initial['coverage']['reliance'],'one local source')
        args=dict(act=self.target,kind='record',basis=digest(initial['preserved'][-1]),record=' ')
        self.act('x0','submit-evidence','refused',**args)
        args['record']='A signed account'
        self.act('stranger','submit-evidence','refused',**args)
        copied=self.packet('x0','submit-evidence',**args)
        copied['body']['data']['kind']='contrary'
        self.send(copied,'refused')
        args['basis']=digest('unrelated')
        self.act('x2','submit-evidence','refused',**args)
        self.assertFalse(self.view()['readings'])
        ids=self.evidence('proven',pair=1)
        for change in (dict(record='another'),dict(book='another'),dict(case='another'),
                       dict(edition=20),dict(reason=' ')):
            self.send(self.prepare('proven',ids,**change),'refused')
        valid=self.prepare('proven',ids)['body']['data']
        self.act('nextCare','conclude-claim','refused',**valid)
        self.act('x1','conclude-claim','refused',**valid)
        self.paired('proven',ids,pair=0,want='refused',wrong=True)
        self.paired('proven',ids[:1],want='held')
        self.paired('unproven',ids,want='held')
        self.paired('unknown',ids,want='held')
        v=self.view()
        self.assertEqual([x['missing'] for x in v['cannot']],
            ['insufficient affirmative evidence','insufficient affirmative evidence','cannot determine'])
        self.assertFalse(v['conclusions'])
        self.paired('proven',ids)
        self.assertEqual(self.view()['conclusions'][0]['weight'],1)

    def test_opposing_packets_late_first_or_second_only_selected_pair_can_conclude(self):
        self.mark()
        yes=self.evidence('proven',pair=1)
        no=self.evidence('unproven')
        left=self.prepare('unproven',no)
        right=self.prepare('proven',yes,pair=1)
        self.send(left)
        self.assertFalse(self.s()['controls']['own']['claims'])
        self.assertTrue(self.send(right,'parked')['retained'])
        self.assertEqual(self.d.last['reason'],'u-037')
        self.send(right,'refused')
        v=self.view()
        self.assertEqual(v['conclusions'][0]['id'],digest(left))
        self.assertEqual(v['contrary'][0]['id'],digest(right))
        self.assertEqual(v['pending'],[digest(right)])
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.assertFalse(self.s()['corrections'])

    def test_opposition_arrives_first_stale_result_cannot_eliminate_it(self):
        self.mark()
        yes=self.evidence('proven',pair=1)
        no=self.evidence('unproven')
        left=self.prepare('unproven',no)
        right=self.prepare('proven',yes,pair=1)
        self.send(right,'held')
        self.send(left,'refused')
        self.paired('unproven',no,want='held')
        self.assertEqual(self.view()['pending'],[digest(right)])
        heard=self.hearing([digest(right)])
        self.assertFalse(self.view()['conclusions'])
        self.paired('unproven',no,answers=[self.response(digest(right),heard,no[0])])
        v=self.view()
        self.assertEqual([f['by'] for f in v['conclusions']],[0])
        self.assertEqual(v['contrary'][0]['by'],1)

    def test_new_warning_cannot_inherit_a_hearing_and_a_signed_answer_can_be_false(self):
        self.mark()
        ids=self.evidence('unproven')
        def add(words,want='ok'):
            return self.act('x3','add-to-claim',want,act=self.target,account=words).get('pending')
        add(' ','refused')
        one=add('First account at the door.')
        stale=self.prepare('admit',[one],op='hear-addition')
        two=add('A second threat after the door closed.')
        self.send(stale,'refused')
        self.paired('already in record',[one,two],'hear-addition','refused')
        self.paired('admit',[one],'hear-addition','refused',wrong=True)
        h=self.hearing([one])
        self.assertEqual(self.view()['pending'],[two])
        self.paired('unproven',ids,want='held')
        other=self.hearing([two])
        first=self.response(one,h,ids[0])
        second=self.response(two,other,ids[0])
        for answers in ([first],[first,first],[first,dict(second,basis='wrong')],
                        [first,dict(second,reason=' ')],[first,dict(second,hearing=h)]):
            self.paired('unproven',ids,want='held',answers=answers)
            self.assertEqual(self.d.last['reason'],'unanswered addition or change')
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.paired('unproven',ids,answers=[first,second])
        self.assertEqual(self.view()['conclusions'][0]['answers'],[first,second])
        self.assertFalse(self.s()['controls']['own']['claims'])

    def test_repeated_classifications_bind_each_item_and_preserve_old_evidence_and_outcomes(self):
        old=self.mark()
        no=self.evidence('unproven')
        self.paired('unproven',no)
        first=self.view()['conclusions'][0]
        for i in range(3):
            again=self.claim('I signed under pressure.' if i else 'He dictated my first report.')
            self.assertEqual((old['case'],old['cutoff']),(again['case'],again['cutoff']))
            self.assertTrue(self.s()['controls']['own']['claims'])
            stale=self.prepare('unproven',no)
            self.compare(want='refused',wrong=True)
            self.compare(want='held',pair=1)
            result=self.compare()
            self.send(stale,'refused')
            self.paired('unproven',[],want='held')
            self.paired('unproven',no)
            last=self.view()['conclusions'][-1]
            self.assertEqual(last['comparison'],result['classification'])
            self.assertNotEqual(last['joint'],first['joint'])
        v=self.view()
        self.assertEqual(v['reports'][1]['words'],'He dictated my first report.')
        self.assertEqual(v['conclusions'][0],first)
        self.assertEqual(len(v['classifications']),3)
        self.assertEqual(len(v['preserved']),4)
        self.claim(details=['The door was closed.','I had to say that.'])
        signed=self.comparison(self.view())[-1]
        passages=[dict(signed,excerpt='I had to sign.'),
                  dict(signed,excerpt='The door was closed.',decision='new matter',
                       reason='The earlier account omitted the location.'),
                  dict(signed,excerpt='I had to say that.',decision='new matter',
                       reason='The first description may itself have been dictated.')]
        self.compare(want='held',answers=passages)
        result=self.compare('new matter',answers=passages)
        keys=result['changes']
        self.assertEqual(len(keys),2)
        fresh=self.evidence('proven')
        replies=[self.response(x,result['classification'],fresh[0]) for x in keys]
        self.paired('proven',fresh,want='held',answers=replies[:1])
        self.paired('proven',fresh,answers=replies)
        self.assertEqual(self.view()['conclusions'][-1]['decision'],'proven')
        self.assertEqual(len(self.s()['corrections']),1)

    def test_reader_challenge_and_delayed_finding_follow_the_same_return(self):
        self.returned()
        self.claim()
        no=self.evidence('unproven')
        self.paired('unproven',no)
        old=self.prepare('unproven',no)
        pending=self.answer(self.case())
        self.claim()
        self.apply(pending,want='held')
        self.assertTrue(self.send(old,'held')['retained'])
        self.assertEqual(self.view()['pending'],[digest(old)])
        h=self.hearing([digest(old)])
        classification=self.compare('new matter')['classification']
        data=dict(act=self.target,classification=classification,grounds='That was a different threat.')
        self.act('nextCare','challenge-classification','refused',**data)
        self.act('x1','challenge-classification','refused',**data)
        key=self.act('reader','challenge-classification',**data)['pending']
        heard=self.hearing([key])
        self.compare(want='held')
        self.compare('new matter')
        first=self.response(digest(old),h,no[0])
        self.paired('unproven',no,want='held',answers=[first])
        self.paired('unproven',no,answers=[first,self.response(key,heard,no[0])])
        self.assertEqual(self.view()['challenges'][0]['grounds'],data['grounds'])
        self.assertEqual(self.apply(pending)['now'],'incapacity')

    def test_repeated_open_reports_and_emerging_evidence_invalidate_prior_comparison(self):
        self.mark()
        no=self.evidence('unproven')
        self.paired('unproven',no)
        self.claim()
        self.compare()
        stale=self.prepare('unproven',no)
        fresh=self.evidence('proven',pair=1)
        self.send(stale,'refused')
        self.paired('unproven',no,want='held')
        self.compare(want='held')
        self.compare('new matter')
        v=self.view()
        self.claim('I was told how to say this.')
        current=self.view()
        self.assertEqual(current['windows'],v['windows'])
        self.assertEqual(current['edition'],v['edition'])
        self.assertEqual(len(current['pending']),1)
        self.paired('proven',fresh,want='held')
        heard=self.hearing(current['pending'])
        self.compare('new matter')
        self.paired('proven',fresh,want='held')
        self.paired('proven',fresh,answers=[self.response(current['pending'][0],heard,fresh[0])])
        self.assertEqual(self.view()['conclusions'][-1]['decision'],'proven')

    def test_missing_preserver_stops_signed_hearing_comparison_and_verdict_until_restored(self):
        self.mark()
        ids=self.evidence('unproven')
        self.paired('unproven',ids)
        self.claim()
        addition=self.act('a','add-to-claim',act=self.target,account='The door was open.')['pending']
        hear=self.prepare('admit',[addition],op='hear-addition')
        for i,slot in enumerate(('personal','destination','witness')):
            if i==0:
                packet=hear
            elif i==1:
                packet=self.prepare('new matter',[r['report'] for r in self.view()['reports']],op='classify-claim')
            else:
                v=self.view()
                answer=self.response(addition,v['hearings'][0]['id'],ids[0])
                packet=self.prepare('unproven',ids,answers=[answer])
            path=self.path/(slot+'.sqlite')
            off=self.path/(slot+'.absent')
            path.rename(off)
            try:
                with self.assertRaises((FileNotFoundError,Unavailable)):
                    self.send(packet)
            finally:
                off.rename(path)
            self.assertTrue(self.s()['controls']['own']['claims'])
            self.assertEqual(len(self.view()['conclusions']),1)
            self.send(packet)
        self.assertFalse(self.s()['controls']['own']['claims'])
        self.assertEqual(len(self.view()['conclusions']),2)


class Turns(Cases):
    def configure(self,t):
        t['limits'].update(pair=8000,evidence=30000)

    def past(self,due):
        after(max(0,due+self.t['limits']['tolerance']+40-wall()))

    def test_expired_pairs_withheld_packets_and_reopening_never_award_a_verdict(self):
        self.mark()
        ids=self.evidence('unproven')
        v=self.view()
        old=self.prepare('unproven',ids,v=v)
        self.assertEqual(self.view()['record'],v['record'])
        self.act('a','reopen-examination','held',act=self.target)
        self.past(v['switch'])
        second=self.view()
        self.assertEqual(second['pair'],1)
        later=self.prepare('unproven',ids,pair=1,v=second)
        self.past(v['end'])
        expired=self.view()
        self.assertTrue(expired['overdue'])
        self.assertIsNone(expired['pair'])
        self.assertFalse(expired['conclusions'])
        self.assertFalse(expired['contrary'])
        self.send(later,'held')
        self.assertEqual(self.view()['pending'],[digest(later)])
        self.paired('admit',[digest(later)],'hear-addition','held',pair=1)
        self.act('stranger','reopen-examination','refused',act=self.target)
        fresh=self.act('x2','reopen-examination',act=self.target)
        self.assertEqual(fresh['cutoff'],v['cutoff'])
        self.assertEqual(self.view()['pair'],0)
        self.send(old,'held')
        self.assertEqual(self.view()['pending'],[digest(later),digest(old)])
        self.assertFalse(self.view()['conclusions'])
        self.past(fresh['end'])
        self.assertIsNone(self.view()['pair'])
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.act('a','reopen-examination',act=self.target)
        items=self.view()['pending']
        heard=self.hearing(items)
        self.paired('unproven',ids,answers=[self.response(x,heard,ids[0]) for x in items])
        last=self.view()
        self.assertEqual(len(last['windows']),3)
        self.assertEqual([f['round'] for f in last['conclusions']],[3])

    def test_alternate_takes_over_comparison_and_late_repeat_inherits_expired_window(self):
        self.mark()
        ids=self.evidence('unproven')
        self.paired('unproven',ids)
        self.claim()
        v=self.view()
        old=self.prepare('no addition',[r['report'] for r in v['reports']],op='classify-claim',v=v)
        self.past(v['switch'])
        self.send(old,'held')
        self.assertFalse(self.view()['classifications'])
        self.compare(pair=1)
        self.paired('unproven',ids,pair=1)
        self.past(v['end'])
        self.claim()
        expired=self.view()
        self.assertEqual(expired['windows'],v['windows'])
        self.assertIsNone(expired['pair'])
        self.assertEqual(len(expired['conclusions']),2)
        self.compare(want='held',pair=1)
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.act('a','reopen-examination',act=self.target)
        self.compare(pair=0)
        self.paired('unproven',ids,pair=0)
        self.assertEqual([f['by'] for f in self.view()['conclusions']],[0,1,0])

    def test_silent_hearing_transfers_and_repeat_cannot_restart_either_deadline(self):
        self.mark()
        ids=self.evidence('unproven')
        v=self.view()
        self.claim()
        pending=self.view()['pending']
        stale=self.prepare('admit',pending,op='hear-addition')
        self.past(v['switch'])
        self.send(stale,'held')
        self.claim()
        moved=self.view()
        self.assertEqual(moved['windows'],v['windows'])
        self.assertEqual(moved['cutoff'],v['cutoff'])
        self.assertEqual(len(moved['pending']),2)
        self.assertEqual(moved['pair'],1)
        h=self.hearing(moved['pending'])
        self.paired('unproven',ids,pair=1,answers=[self.response(x,h,ids[0]) for x in moved['pending']])
        final=self.view()
        self.assertEqual(final['hearings'][0]['by'],1)
        self.assertEqual(final['conclusions'][0]['by'],1)
