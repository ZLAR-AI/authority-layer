from copy import deepcopy

from authority.ceremony import reference
from authority.codec import Invalid, Unavailable, digest, verifies, wall
from authority.enrollment import Practice
from authority.record import Entrance, Register
from .common import Live, after


class Election(Live):
    active=False

    def test_every_possible_reviewer_is_separate_and_the_wait_is_signed(self):
        for alias in ('requester','recipient','operator','nextCare','firstAid','aCheck','aExit'):
            terms=deepcopy(self.t)
            terms['roles']['reviewer'].append(self.k(alias))
            with self.assertRaises(Invalid,msg=alias):
                self.r.declare(terms)
        fields={'confirm','exit','witness'}
        self.assertTrue(all(set(v)==fields for v in self.t['safety'].values()))
        declaration=self.r.declare(self.t)
        changed=deepcopy(self.t)
        changed['limits']['calm']+=1
        self.act('prior','propose-setup','refused',terms=changed,declaration=declaration)
        self.assertIsNone(self.s()['plan'])

    def test_practice_observer_can_see_a_choice_that_the_desk_cannot(self):
        before=self.r.audit()
        v=Practice(self.t,self.k('a'))
        v.try_answer('no')
        observed=deepcopy(v.tried)
        v.try_answer('leave')
        self.assertFalse(v.tried or v.material or v.chosen)
        self.assertEqual(observed[0]['answer'],'no')
        self.assertEqual(Register(self.path,self.d.pw).audit(),before)
        self.act('a','parked','parked',question='u-015')

    def test_exact_personal_manifest_rejects_a_signed_trace_and_wrong_role(self):
        v=Practice(self.t,self.k('a'))
        v.select('order','oldest first')
        v.select('extra','private')
        m=v.exit_manifest(self.d.keys['a'],self.r.book,['order'])
        self.d.enroll()
        extra=self.d.keys['a'].sign('exit-manifest',{**m['body'],'trace':'visited'})
        wrong=self.d.keys['aCheck'].sign('exit-manifest',m['body'])
        self.act('a','carry-in','refused',manifest=extra)
        self.act('a','carry-in','refused',manifest=wrong)
        self.act('aCheck','carry-in','refused',manifest=m)
        self.assertFalse(self.s()['notes'])
        self.act('a','carry-in',manifest=m)
        self.assertEqual(self.s()['notes'],{digest(m):dict(person=self.k('a'),items={'order':'oldest first'})})


class Exits(Live):
    def configure(self,t):
        t['limits']['notice']=60000
        t['lines']['own']['attention']=3

    def details(self,ask,body):
        review=self.act('da','review-ask',ask=ask)
        choice=dict(ask=ask,review=review['review'],shown=digest(review['view']),
                    until=body['batch'][0]['until'])
        return review,choice

    def test_exit_before_stage_sticks_to_one_signed_opening_across_restart(self):
        f=self.act('da','raise-failure',line='own',evidence='a missing entry')['hold']
        v=self.act('da','describe-clear',hold=f,person=self.k('a'))
        data=dict(review=v['review'],shown=digest(v['shown']))
        delayed=self.packet('da','stage-clear',**data)
        different=self.packet('da','stage-clear',**data)
        self.act('aCheck','private-exit','refused',occasion=digest(delayed))
        self.act('aExit','private-exit','refused',occasion='unknown')
        self.act('bExit','private-exit',occasion=digest(different))
        exit_packet=self.packet('aExit','private-exit',occasion=digest(delayed))
        self.assertFalse(self.send(exit_packet)['permission'])
        self.d.r=Register(self.path,self.d.pw)
        self.send(delayed,'held')
        self.assertEqual(self.d.last['reason'],'inactive choice')
        self.assertNotIn(digest(delayed),self.s()['staged'])
        self.assertNotIn(digest(delayed),self.s()['ceremonies'])
        self.assertFalse(self.s()['failures'][f]['decisions'])
        self.send(exit_packet,'refused')
        self.send(delayed,'refused')
        step=self.send(different)['step']
        after(max(0,step['earliest']+10-wall()))
        self.d.guard('a','clear',digest(different),dict(stage=digest(different)))
        self.act('da','clear',stage=digest(different))
        self.assertEqual(len(self.s()['clearings']),1)

    def test_request_pressure_cannot_spend_exit_or_show_it_in_the_waiting_view(self):
        body=self.body(delay=30000)
        ask=self.offer(body)
        v,data=self.details(ask,body)
        def caller():
            packet=self.packet('requester','show-work',ask=ask)
            reply=self.r.response(packet)
            self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
            view=reply['body']
            self.assertEqual(view['request'],digest(packet))
            return {k:x for k,x in view.items() if k!='request'}
        for i in range(3):
            self.offer(self.body('other'+str(i),delay=30000),want='held' if i==2 else 'ok')
        self.assertTrue(self.s()['pressure']['own']['waiting'])
        before=caller()
        stop=self.packet('aExit','private-exit',occasion=v['review'])
        self.send(stop)
        self.send(stop,'refused')
        self.assertEqual(before,caller())
        self.assertEqual(self.s()['ceremonies'][v['review']]['exit'],digest(stop))
        after(max(0,v['step']['earliest']+10-wall()))
        for _ in range(2):
            self.d.guard('a','yes',v['review'],data,'refused')
            self.act('da','yes','held',**data)
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.assertFalse(self.s()['manifest'])

    def test_one_exit_route_retires_yes_before_commit_without_spending_another_seat(self):
        body=self.body(delay=22000)
        ask=self.offer(body)
        v,data=self.details(ask,body)
        after(max(0,v['step']['earliest']+10-wall()))
        self.d.guard('a','yes',v['review'],data)
        self.act('da','yes',**data)
        commit=self.packet('requester','commit',ask=ask,basis=v['view']['authority'])
        stop=self.packet('aExit','private-exit',occasion=v['review'])
        (self.path/'first').rename(self.path/'missing')
        try:
            self.assertEqual(Entrance(self.path).leave(stop)['copies'],1)
            self.send(commit,'refused')
        finally:
            (self.path/'missing').rename(self.path/'first')
        self.assertEqual(self.r.receipt(digest(stop))['body']['status'],'ok')
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])
        self.assertEqual(self.s()['asks'][ask]['state'],'closed')
        self.assertFalse(self.s()['no']['own'])
        other=self.body('other-seat',path='annex',delay=4500)
        self.enter(self.approve(other,by=('dc',)),other)
        self.assertEqual([x['id'] for x in self.s()['entries']],['other-seat-0'])

    def test_original_reserved_yes_can_exit_even_after_a_replacement_vote(self):
        body=self.body(batch=2,delay=4500)
        ask=self.approve(body)
        first=self.s()['asks'][ask]['votes'][self.k('a')]['act']
        token=next(k for k,v in self.s()['ceremonies'].items() if v['signed']==first)
        self.enter(ask,body)
        self.vote(ask,body)
        self.assertNotEqual(first,self.s()['asks'][ask]['votes'][self.k('a')]['act'])
        self.act('aExit','private-exit',occasion=token)
        self.enter(ask,body,1,want='refused')
        s=self.s()
        self.assertEqual([x['kind'] for x in s['entries']],['fulfilled','released'])
        self.assertEqual(s['entries'][0]['authority'],[first])
        self.assertEqual(s['exposure']['own']['held'],0)
        self.assertEqual(s['exposure']['own']['used'],1)

    def test_missing_critical_witness_blocks_commit_and_isolated_exit_loses(self):
        body=self.body(units=31,delay=11000)
        ask=self.offer(body)
        v,data=self.details(ask,body)
        after(max(0,v['step']['earliest']+10-wall()))
        self.d.guard('a','yes',v['review'],data)
        act=self.act('da','yes',**data)['act']
        details=dict(ask=ask,basis=v['view']['authority'])
        self.act('aCheck','second-look','refused',**details)
        self.act('requester','commit','held',**details)
        self.assertFalse(self.s()['manifest'])
        for key in ('a','da','aCheck','bExit','reviewer'):
            self.act(key,'private-exit','refused',occasion=v['review'])
        altered=self.packet('aExit','private-exit',occasion=v['review'])
        altered['body']['data']['another']=True
        self.send(altered,'refused')
        self.act('reviewer','second-look',**details)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        self.act('requester','commit',**details)
        isolated=self.packet('aExit','private-exit',occasion=v['review'])
        for name in ('first','second'):
            (self.path/name).rename(self.path/(name+'-lost'))
        try:
            with self.assertRaises(Unavailable):
                Entrance(self.path).leave(isolated)
        finally:
            for name in ('first','second'):
                (self.path/(name+'-lost')).rename(self.path/name)
        self.enter(ask,body)
        delivered=self.s()['entries']
        self.assertEqual(delivered[0]['authority'],[act])
        self.assertLess(isolated['body']['at'],delivered[0]['at'])
        self.send(isolated)
        row=self.s()['ceremonies'][v['review']]
        self.assertEqual((row['state'],row['lateExit']),('used',digest(isolated)))
        self.enter(ask,body,want='refused')
        self.assertEqual(delivered,self.s()['entries'])
        self.assertEqual(self.act('recipient','read-shelf',row='act1-0')['content'],body['batch'][0]['text'])
        self.act('a','parked','parked',question='u-002')


class Witnesses(Live):
    def test_presigned_witness_or_helper_and_spliced_acknowledgment_cannot_clear(self):
        f=self.act('da','raise-failure',line='own',evidence='a missing receipt')['hold']
        review=self.act('da','describe-clear',hold=f,person=self.k('a'))
        delayed=self.packet('da','stage-clear',review=review['review'],shown=digest(review['shown']))
        token=digest(delayed)
        label=reference(self.k('a'),'clear',token,dict(stage=token))
        old=self.packet('reviewer','critical-presence',**label)
        early=self.packet('aCheck','confirm-choice',**label,witness=old)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        step=self.send(delayed)['step']
        self.assertGreater(step['earliest'],delayed['body']['at']+self.t['limits']['calm'])
        after(max(0,step['earliest']+10-wall()))
        self.send(early,'held')
        self.act('aCheck','confirm-choice','held',**label,witness=old)
        for replacement in ({'occasion':digest(early)},{'purpose':'reopen'},{'holder':self.k('b')},
                            {'terms':digest({'stage':'other'})}):
            witness=self.packet('reviewer','critical-presence',**{**label,**replacement})
            self.act('aCheck','confirm-choice','refused',**label,witness=witness)
        self.act('aCheck','confirm-choice','refused',**label,witness=None)
        witness=self.packet('reviewer','critical-presence',**label)
        self.act('da','confirm-choice','refused',**label,witness=witness)
        self.act('da','clear','held',stage=token)
        confirmation=self.packet('aCheck','confirm-choice',**label,witness=witness)
        self.assertFalse(self.send(confirmation)['permission'])
        self.send(confirmation,'refused')
        self.act('aCheck','clear','refused',stage=token)
        self.act('reviewer','clear','refused',stage=token)
        self.assertFalse(self.s()['clearings'])
        receipt=self.act('da','clear',stage=token)
        self.assertEqual(self.s()['failures'][f]['decisions'],{self.k('a'):receipt['state']})
        self.act('aExit','private-exit','refused',occasion=token)
        self.assertEqual(len(self.s()['clearings']),1)

    def test_competing_clearings_preserve_both_stops_until_separate_reopenings(self):
        f=self.act('da','raise-failure',line='north',evidence='a missing result')['hold']
        for key in ('da','db'):
            self.act(key,'no',line='north')
        stops=self.s()['no']['north']
        stages=[self.reconsider(hold=f,end=False) for _ in range(2)]
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        for stage in stages:
            self.d.guard('a','clear',stage,dict(stage=stage))
        self.assertTrue(self.act('da','clear',stage=stages[0])['otherHoldsRemain'])
        self.act('da','clear','refused',stage=stages[1])
        self.assertEqual(self.s()['no']['north'],stops)
        self.assertEqual(len(self.s()['clearings']),1)
        self.reconsider('db','b',hold=f)
        self.assertFalse(self.reconsider(line='north')['available'])
        b=self.reconsider('db','b',line='north',end=False)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        self.d.guard('b','reopen',b,dict(stage=b),'refused',peer=None)
        self.act('db','reopen','held',stage=b)
        self.assertEqual(self.s()['no']['north'],{self.k('b'):stops[self.k('b')]})
        self.d.guard('b','reopen',b,dict(stage=b))
        self.assertTrue(self.act('db','reopen',stage=b)['available'])
        self.assertFalse(self.s()['manifest'])

    def test_successor_needs_own_confirmation_and_can_cancel_one_inherited_clearing(self):
        f=self.act('a','raise-failure',line='own',evidence='missing statement')['hold']
        self.apply(self.answer(self.case()))
        step=self.reconsider('nextCare','a',hold=f,end=False)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        self.act('nextCare','clear','held',stage=step)
        self.d.guard('a','clear',step,dict(stage=step),'refused')
        self.d.guard('nextCare','clear',step,dict(stage=step))
        self.act('nextCareExit','private-exit',occasion=step)
        self.act('nextCare','clear','held',stage=step)
        self.assertFalse(self.s()['failures'][f]['decisions'])
        done=self.reconsider('nextCare','a',hold=f)
        self.assertEqual(done['statement']['key'],self.k('nextCare'))
        death=self.answer(self.case(mode='death'))
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'incapacity')
        self.apply(death)
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'death')
        self.assertEqual(self.s()['failures'][f]['decisions'],{self.k('a'):done['state']})

    def test_accusation_preserves_completed_clearing_and_rejects_splices(self):
        f=self.act('a','raise-failure',line='own',evidence='a missing result')['hold']
        done=self.reconsider(hold=f)
        state=done['state']
        before=self.s()
        args=dict(act=state,words='I was forced.')
        packet=self.packet('a','claim',**args)
        self.act('b','claim','refused',**args)
        self.act('a','claim','refused',**{**args,'act':digest(packet)})
        tampered=deepcopy(packet)
        tampered['body']['data']['words']='I want it changed.'
        self.send(tampered,'refused')
        self.assertFalse(self.s()['claims'])
        self.send(packet)
        self.send(packet,'refused')
        self.act('a','claim',**args)
        current=self.s()
        self.assertEqual(len(current['claims'][state]['reports']),2)
        self.assertEqual(current['clearings'],before['clearings'])
        self.assertEqual(current['failures'],before['failures'])
        self.assertTrue(current['controls']['own']['claims'])
        self.assertFalse(current['corrections'])

    def test_new_setup_cannot_remove_protection_during_a_hold(self):
        f=self.act('a','raise-failure',line='north',evidence='missing entry')['hold']
        plan=deepcopy(self.t)
        line=plan['lines']['north']
        who=self.k('b')
        for key in ('order','holders'):
            line[key].remove(who)
        line['bound'].pop(who)
        for agreement in plan['reserves'].values():
            agreement['protect'].pop(who)
        self.act('prior','propose-setup','parked',terms=plan,declaration=self.r.declare(plan))
        self.assertEqual(self.d.last['reason'],'u-048')
        self.assertIn(who,self.s()['terms']['lines']['north']['bound'])
        self.assertIn(who,self.s()['failures'][f]['protects'])
        self.assertFalse(self.s()['failures'][f]['decisions'])


class Windows(Live):
    def configure(self,t):
        t['limits'].update(calm=160,review=14000)

    def test_delayed_assisted_clearing_expires_and_a_new_complete_choice_can_still_work(self):
        f=self.act('a','raise-failure',line='own',evidence='held')['hold']
        stage=self.reconsider(hold=f,end=False)
        row=self.s()['ceremonies'][stage]
        self.assertEqual(row['expires']-row['since'],14000)
        after(max(0,row['since']+180-wall()))
        self.d.guard('a','clear',stage,dict(stage=stage))
        delayed=self.packet('da','clear',stage=stage)
        after(max(0,row['expires']+20-wall()))
        self.send(delayed,'held')
        self.assertFalse(self.s()['clearings'])
        self.assertFalse(self.s()['failures'][f]['decisions'])
        self.assertEqual(self.reconsider(hold=f)['hold'],f)
        self.assertEqual(len(self.s()['clearings']),1)

    def test_late_exit_after_expiry_preserves_the_single_release_and_the_original_window(self):
        b=self.body(delay=5100,window=6800)
        ask=self.approve(b)
        s=self.s()
        first=s['asks'][ask]['votes'][self.k('a')]['act']
        token=next(k for k,v in s['ceremonies'].items() if v['signed']==first)
        delayed=self.packet('aExit','private-exit',occasion=token)
        after(max(0,b['batch'][0]['until']+30-wall()))
        self.r.reconcile()
        entries=self.s()['entries']
        self.assertEqual([x['kind'] for x in entries],['released'])
        self.send(delayed)
        self.enter(ask,b,want='refused')
        self.assertEqual(self.s()['entries'],entries)
        self.assertEqual(self.s()['manifest'],s['manifest'])
        self.assertEqual(self.s()['exposure']['own']['used'],0)

    def test_a_delayed_signed_yes_has_no_new_time_to_commit(self):
        b=self.body(delay=4000,window=8000)
        ask=self.offer(b)
        v=self.act('da','review-ask',ask=ask)
        data=dict(ask=ask,review=v['review'],shown=digest(v['view']),until=b['batch'][0]['until'])
        after(max(0,v['step']['earliest']+10-wall()))
        self.d.guard('a','yes',v['review'],data)
        delayed=self.packet('da','yes',**data)
        deadline=v['view']['windows'][0]['budgetedSignBy']
        self.assertLess(delayed['body']['at'],deadline)
        after(max(0,deadline+30-wall()))
        self.send(delayed,'held')
        self.assertEqual(self.d.last['reason'],'recall budget already spent')
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.assertFalse(self.s()['manifest'])


class Ending(Live):
    def configure(self,t):
        t['people'][self.k('a')]['incapacity'].update(hold='end',clear=False,count=2)

    def test_one_attester_cannot_end_a_hold_that_needs_two_sources(self):
        f=self.act('a','raise-failure',line='north',evidence='missing entry')['hold']
        case=self.case()
        first=self.answer(case,want='held')
        self.assertEqual(first['weight'],1)
        second=self.answer(case,'voice2',want='held')
        self.assertEqual((second['weight'],second['observations']),(1,2))
        self.assertFalse(self.s()['findings'])
        self.assertFalse(self.s()['failures'][f]['decisions'])
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])
