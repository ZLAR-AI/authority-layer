from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import shutil

from authority.codec import Invalid, Unavailable, digest, encode, parse, private_read, verifies, wall
from authority.kernel import Context
from authority.protection import chronology, spare, present_spare, destroy_spare
from authority.record import Entrance, Register, sample, established, receipt_ok
from authority.routing import StopScreen
from authority.terms import TIMES, check_terms
from .common import Live, after


def wait_until(end):
    after(max(0, end-wall()))


class EntryEvidence(Live):
    def configure(self,t):
        t['limits']['travel']=450

    def begin(self, delay=2600, window=18000, draws=None):
        self.b=self.body(delay=delay, window=window, draws=draws)
        self.row=self.b['batch'][0]
        self.a=self.offer(self.b)
        self.key=self.d.keys['da']
        self.request=self.packet('da','review-ask',ask=self.a)
        self.review=self.r.response(self.request)
        self.screen=StopScreen.from_review(self.r.pins,self.request,self.review,self.row['id'])
        self.v=self.review['body']['result']
        self.end=self.row['until']
        self.cut=self.v['view']['windows'][0]
        wait_until(self.v['step']['earliest']+12)
        self.data=dict(ask=self.a,review=self.v['review'],shown=digest(self.v['view']),until=self.end)

    def commit(self):
        self.d.guard('a','yes',self.v['review'],self.data)
        self.yes=self.packet('da','yes',**self.data)
        self.send(self.yes)
        self.booked=self.act('requester','commit',ask=self.a,basis=self.v['view']['authority'])
        self.assertEqual(self.booked['yesExpiry'],self.end)
        self.assertEqual(self.booked['recall'],[self.cut])
        self.assertEqual(self.booked['effect'],'none yet')

    def read(self, act, claimed=None, disk=None):
        desk=disk or self.r
        v=self.screen.check(self.key,act,desk.response,claimed)
        self.assertTrue(verifies(v['evidence'],self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(v['state'],v['evidence']['body']['result']['state'])
        self.assertEqual(v['effectUntil'],self.end)
        self.assertEqual(v['recall'],self.cut)
        self.assertIn('not a live feed',v['warning'])
        return v

    def test_only_a_matching_personal_review_and_a_new_signed_answer_can_confirm_entry_status(self):
        self.begin(delay=10000)
        self.commit()
        incorrect=deepcopy(self.review)
        incorrect['body']['result']['view']['windows'][0]['lastPossibleEntry']-=1
        for query,reply,row in [(self.request,incorrect,self.row['id']),
                (self.packet('db','review-ask',ask=self.a),self.review,self.row['id']),
                (self.request,self.review,'other')]:
            with self.assertRaises(Invalid):
                StopScreen.from_review(self.r.pins,query,reply,row)
        with self.assertRaises(Invalid):
            self.screen.signed_view(self.packet('stranger','stop',line='own'))
        self.assertIsNone(StopScreen(self.r.book,'own',wall()).open()['effectUntil'])
        before=self.r.audit()
        act=self.screen.sign(self.key)
        pending=self.screen.signed_view(act)
        self.assertEqual(before,self.r.audit())
        self.assertEqual(pending['when'],act['body']['at'])
        self.assertEqual(pending['effectUntil'],self.end)
        self.assertIn('not confirmed',pending['delivery'])
        self.assertIsNone(pending['evidence'])
        self.assertNotRegex(encode(pending).decode().lower(),r'\b(stopped|done|all clear)\b')
        untrusted=self.read(act,'prevented')
        self.assertEqual(untrusted['state'],'unconfirmed')
        self.assertFalse(untrusted['recordedStop'])
        self.assertEqual(untrusted['corrections'][0]['reported'],'prevented')
        self.assertFalse(self.s()['no']['own'])
        self.act('db','stop-status','refused',line='own',row=self.row['id'],
                 stop=digest(act),review=self.v['review'],claimed=None)
        self.assertLess(wall(),self.cut['budgetedSignBy'])
        packet=self.r.response(act)
        self.assertTrue(verifies(packet,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(packet['body']['result']['effective'],act['body']['at'])
        proof=self.read(act)
        self.assertEqual(proof['state'],'prevented')
        self.assertEqual(proof['copies']['act'],digest(act))
        self.assertEqual(proof['signedAt'],act['body']['at'])
        self.assertEqual(proof['dispositionAt'],self.s()['entries'][0]['at'])
        self.assertEqual(proof['corrections'],untrusted['corrections'])
        self.assertEqual(proof['access'],pending['access'])
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        wrong=deepcopy(proof['evidence'])
        wrong['body']['result']['state']='entered'
        for stale in [None,wrong,proof['evidence'],packet]:
            fallback=self.screen.check(self.key,act,lambda query: stale)
            self.assertEqual(fallback['state'],'unconfirmed')
            self.assertIsNone(fallback['evidence'])
        reopened=Register(self.path,self.d.pw)
        result=self.read(act,disk=reopened)
        self.assertEqual(result['access'],pending['access'])
        self.assertEqual(result['state'],'prevented')
        self.assertEqual(self.act('da','motion',since=0)['events'][-1]['event'],'stop display corrected')
        self.assertTrue(self.act('da','raise-failure',line='own',evidence='review requested')['hold'])
        self.assertEqual(self.inspect()['wholeLocalAccount']['destinationEntries'],1)

    def test_a_restored_branch_can_contradict_a_signed_stop_answer_and_both_remain_checkable(self):
        self.begin()
        self.commit()
        act=self.screen.sign(self.key)
        self.assertLess(act['body']['at'],self.cut['budgetedSignBy'])
        prior=self.read(act)
        self.assertEqual(prior['state'],'unconfirmed')
        branch=self.path.parent/'fork'
        shutil.copytree(self.path,branch)
        other=Register(branch,self.d.pw)
        self.assertEqual(other.response(act)['body']['status'],'ok')
        early=self.read(act,disk=other)
        self.assertEqual(early['state'],'prevented')
        self.assertEqual(other.audit()['localReplay'],'matched')
        entered=self.enter(self.a,self.b)
        self.assertGreater(entered['effect'],self.cut['budgetedSignBy'])
        self.assertLess(entered['effect'],self.end)
        arrived=self.r.response(act)['body']
        self.assertEqual(arrived['result']['earlierEntries'][0]['completed'],entered['effect'])
        self.assertEqual(arrived['result']['earlierEntries'][0]['stopComparedToEntry'],'earlier')
        self.assertIsNone(arrived['result']['earlierEntries'][0]['inFlightAtEntry'])
        self.assertFalse(arrived['result']['earlierEntries'][0]['transmissionEstablished'])
        answer=self.read(act,early['evidence'])
        self.assertEqual(answer['state'],'entered')
        self.assertEqual(answer['stopComparedToEntry'],'earlier')
        self.assertIn('before entry',answer['timingBasis'])
        correction=answer['corrections'][0]
        self.assertEqual(correction['priorReply'],digest(early['evidence']))
        self.assertEqual((correction['reported'],correction['established']),('prevented','entered'))
        self.assertEqual(self.s()['exposure']['own']['bound'],1)
        self.assertTrue(verifies(prior['evidence'],self.r.pins['services'][0],'caller-reply'))
        self.dispute(self.row['id'],targets=['accounting'])
        updated=self.read(act)
        self.assertEqual(updated['challenges'][0]['targets'],['accounting'])
        self.assertEqual(updated['corrections'],[correction])
        self.assertEqual(self.inspect()['wholeLocalAccount']['destinationEntries'],1)
        self.assertEqual(self.act('a','account',since=0)['sections']['events'][0]['entries'][0]
                         ['stopSigned'],act['body']['at'])

    def test_elapsed_sign_by_does_not_establish_nonentry_and_missing_readback_never_releases(self):
        self.begin(window=4450,draws={'ink':'full','time':'full'})
        self.commit()
        act=self.screen.sign(self.key)
        wait_until(self.cut['budgetedSignBy']+40)
        still=self.read(act)
        self.assertEqual(still['state'],'unconfirmed')
        self.assertLess(still['asOf'],self.end)
        self.assertEqual(self.s()['reserves']['ink']['reserved'],3)
        path=self.path/'witness.sqlite'
        missing=path.with_suffix('.absent')
        path.rename(missing)
        try:
            wait_until(self.end+50)
            self.assertEqual(self.screen.check(self.key,act,self.r.response)['state'],'unconfirmed')
            with self.assertRaises((Unavailable,FileNotFoundError,Invalid)):
                self.r.reconcile()
        finally:
            missing.rename(path)
        self.assertEqual(self.s()['entries'],[])
        self.assertEqual(self.s()['exposure']['own']['held'],1)
        q=[self.packet('courier','deliver',ask=self.a,row=self.row['id'],content=digest(self.row))
           for _ in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies=list(pool.map(self.r.submit,q))
        for req,reply in zip(q,replies):
            self.assertTrue(receipt_ok(reply,self.r.pins['services'][0],self.r.book,req))
            self.assertEqual(reply['body']['status'],'refused')
        self.assertEqual(sum(len(r['body']['entries']) for r in replies),1)
        expired=self.read(act)
        self.assertEqual(expired['state'],'expired')
        self.assertFalse(expired['recordedStop'])
        self.assertGreaterEqual(expired['latestCertainTime'],self.end)
        s=self.s()
        self.assertEqual([x['kind'] for x in s['entries']],['released'])
        self.assertEqual(s['exposure']['own']['held'],0)
        for name in ('ink','time'):
            self.assertEqual((s['reserves'][name]['spent'],s['reserves'][name]['reserved']),(0,0))
        notices=[n for n in s['notices'][self.k('a')] if n['kind']=='destination entry']
        self.assertEqual(len(notices),1)
        self.assertEqual(notices[0]['commitment'],self.booked['at'])
        self.assertIn('released',notices[0]['wording'])
        self.send(self.yes,'refused')
        self.r.reconcile()
        self.assertEqual(len(self.s()['entries']),1)

    def test_the_four_moments_bind_entry_and_later_expiry_cannot_refund_a_completed_item(self):
        self.begin(window=4210,draws={'ink':'full'})
        self.commit()
        self.assertEqual(self.cut['travelMs'],450)
        self.assertEqual(self.cut['budgetedSignBy'],self.row['earliest']-450-self.t['limits']['tolerance'])
        self.assertIn('No stop travel time is guaranteed',self.cut['guarantee'])
        self.assertLess(self.booked['at'],self.cut['budgetedSignBy'])
        self.enter(self.a,self.b,atEntry=False,want='held')
        result=self.enter(self.a,self.b)
        self.assertEqual(result['committed'],self.booked['at'])
        self.assertEqual(result['yesExpiry'],self.end)
        self.assertEqual(result['recall'],self.cut)
        self.assertGreaterEqual(result['effect'],self.row['earliest'])
        self.assertLess(result['effect'],self.end)
        wait_until(self.end+45)
        self.r.reconcile()
        act=self.screen.sign(self.key)
        self.send(act)
        expired=self.read(act)
        self.assertEqual(expired['state'],'entered')
        self.assertEqual(expired['stopComparedToEntry'],'later')
        s=self.s()
        self.assertEqual(s['exposure']['own']['used'],1)
        self.assertEqual(s['reserves']['ink']['spent'],3)
        self.assertEqual([x['kind'] for x in s['entries']],['fulfilled'])

    def test_unusable_deadlines_and_substituted_terms_never_reserve_even_after_confirmation(self):
        self.begin(delay=15000,window=30000)
        data=self.data
        candidate=self.packet('da','yes',**data)
        edited=deepcopy(candidate)
        edited['body']['data']['until']+=1
        self.send(edited,'refused')
        omitted={k:v for k,v in data.items() if k!='until'}
        self.act('da','yes','refused',**omitted)
        for value in ([self.end],True,None,0,self.end-1,wall()+self.t['limits']['maximum']+60000):
            self.act('da','yes','refused',**omitted,until=value)
        self.assertFalse(self.s()['asks'][self.a]['votes'])
        self.assertFalse(self.s()['review'][self.v['review']]['used'])
        self.d.guard('a','yes',data['review'],data)
        self.act('da','yes','held',**omitted,until=self.end+1000)
        self.assertFalse(self.s()['asks'][self.a]['votes'])
        self.act('da','yes',**data)
        self.assertEqual(self.s()['asks'][self.a]['votes'][self.k('a')]['until'],self.end)
        self.act('other','commit','refused',ask=self.a,basis=self.v['view']['authority'])
        wrong=deepcopy(self.b)
        wrong['batch'][0]['earliest']-=1
        self.act('requester','commit','refused',ask=self.a,basis=digest(wrong))
        self.assertFalse(self.s()['manifest'])
        self.act('requester','commit',ask=self.a,basis=self.v['view']['authority'])
        self.assertEqual(self.s()['manifest'][self.row['id']]['expires'],self.end)
        self.assertEqual(self.s()['manifest'][self.row['id']]['recall'],self.cut)
        self.act('courier','deliver','refused',ask=self.a,row=self.row['id'],content=digest(wrong['batch'][0]))
        self.assertFalse(self.s()['entries'])

    def test_last_check_loses_the_reviewed_travel_margin_and_rolls_back_the_whole_commit(self):
        self.begin(delay=3000)
        deadline=self.cut['budgetedSignBy']
        self.d.guard('a','yes',self.v['review'],self.data)
        self.act('da','yes',**self.data)
        class SlowWrite(Register):
            def _append(self,*args):
                tip=super()._append(*args)
                wait_until(deadline+25)
                return tip
        desk=SlowWrite(self.path,self.d.pw)
        packet=self.packet('requester','commit',ask=self.a,basis=self.v['view']['authority'])
        self.assertLess(packet['body']['at'],deadline)
        with self.assertRaisesRegex(Unavailable,'window changed'):
            desk.submit(packet)
        self.assertLess(wall(),self.end)
        self.assertIsNone(self.r.receipt(digest(packet)))
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.s()['exposure']['own']['held'],0)
        self.send(packet,'held')
        self.assertEqual(self.d.last['reason'],'no remaining recall budget')
        self.assertFalse(self.s()['entries'])


class TimeEvidence(Live):
    def configure(self,t):
        t['limits'].update(review=3400,batch=2750)

    def test_signed_durations_and_both_margins_of_one_real_observation(self):
        s=self.s()
        self.assertEqual(s['terms']['limits'],self.t['limits'])
        for name in TIMES:
            wrong=deepcopy(self.t)
            del wrong['limits'][name]
            with self.assertRaises(Invalid):
                check_terms(wrong)
        for value in (False,0,-1):
            wrong=deepcopy(self.t)
            wrong['limits']['tolerance']=value
            with self.assertRaises(Invalid):
                check_terms(wrong)
        now=sample()
        c=Context(s,{'invalid':'comparison'},now[0],now,None)
        self.assertTrue(c.clock)
        self.assertFalse(c.live(c.high+c.tol))
        self.assertTrue(c.live(c.high+c.tol+1))
        self.assertFalse(c.passed(c.low-c.tol+1))
        self.assertTrue(c.passed(c.low-c.tol))
        for end in (c.low,c.high):
            self.assertFalse(c.live(end))
            self.assertFalse(c.passed(end))
        after(55)
        later=sample()
        self.assertTrue(established(s['pins']['created'],now,later,c.tol))
        self.assertFalse(established(s['pins']['created'],later,now,c.tol))
        self.assertTrue(established(s['pins']['created'],later,later,c.tol))
        for i in range(len(now)):
            mixed=later[:]
            mixed[i]=now[i]
            advances=[n-o for n,o in zip(mixed,s['pins']['created'])]
            spread=max(advances)-min(advances)
            self.assertGreater(spread,c.tol)
            self.assertTrue(established(s['pins']['created'],now,mixed,spread))
            self.assertFalse(established(s['pins']['created'],now,mixed,spread-1))

    def test_real_earlier_branch_loses_a_stop_but_signed_personal_evidence_survives_outside(self):
        work=self.body(delay=3400,window=30000)
        ask=self.offer(work)
        basis=self.vote(ask,work,extra=0)
        vote=self.s()['asks'][ask]['votes'][self.k('a')]
        other=self.path.parent/'before'
        shutil.copytree(self.path,other)
        after(55)
        act=self.packet('da','no',line='own')
        wrapper=self.r.response(act)
        path=self.path.parent/'own-copy'
        key=self.d.keys['da']
        spare(path,self.d.pw,act,wrapper,self.r.pins,key)
        self.act('requester','commit','refused',ask=ask,basis=basis)
        newer=parse(private_read(self.path/'retained'))
        old=Register(other,self.d.pw)
        self.assertFalse(old.compare(newer))
        self.assertIsNone(old.receipt(digest(act)))
        after(55)
        query=self.packet('requester','commit',ask=ask,basis=basis)
        receipt=old.submit(query)
        self.assertTrue(receipt_ok(receipt,old.pins['services'][0],old.book,query))
        self.assertEqual(receipt['body']['status'],'ok')
        evidence=present_spare(path,self.d.pw,key,old.pins)
        self.assertEqual(evidence['act'],act)
        signed=act['body']['at']
        self.assertLess(vote['at']+self.t['limits']['tolerance'],signed)
        self.assertLess(signed+self.t['limits']['tolerance'],receipt['body']['at'])
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(old.audit()['promised'],1)
        destroy_spare(path,self.d.pw,key,self.r.pins)
        self.assertFalse(path.exists())
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(act))
        self.assertEqual(old.audit()['localReplay'],'matched')

    def test_a_stop_deposited_after_the_review_preserves_signed_time_and_a_failure_survives_reopening(self):
        b=self.body(delay=16000)
        a=self.offer(b)
        v=self.act('da','review-ask',ask=a)
        wait_until(v['step']['earliest']+8)
        terms=dict(ask=a,review=v['review'],shown=digest(v['view']),until=b['batch'][0]['until'])
        self.d.guard('a','yes',v['review'],terms)
        yes=self.packet('da','yes',**terms)
        stop=self.packet('da','stop',line='own')
        signed=stop['body']['at']
        self.assertLess(signed,v['step']['until'])
        wait_until(v['step']['until']+60)
        self.send(yes,'held')
        self.assertEqual(self.d.last['reason'],'review lapsed')
        Entrance(self.path).leave(stop)
        disk=Register(self.path,self.d.pw)
        disk.reconcile()
        proof=disk.confirmation(digest(stop))['body']
        self.assertFalse(proof['onTime'])
        self.assertEqual(proof['signed'],signed)
        self.assertEqual(proof['due'],signed+self.t['limits']['batch'])
        self.assertGreater(proof['received'],proof['due'])
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(stop))
        h=next(iter(self.s()['failures']))
        self.assertEqual(self.s()['failures'][h]['details']['due'],proof['due'])
        self.assertFalse(self.reconsider()['available'])
        copy=self.act('da','protective-copy',line='own')
        self.assertTrue(copy['held'])
        self.assertFalse(self.reconsider(hold=h)['granted'])
        self.assertEqual(self.s()['confirmations'][digest(stop)],{k:v for k,v in proof.items() if k!='book'})
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.r.audit()['localReplay'],'matched')

    def test_expired_personal_recovery_cannot_replace_the_device_or_erase_a_refusal(self):
        ref=self.act('da','stop',line='own')['act']
        self.act('a','report-loss')
        data=dict(new=self.k('fresh'),epoch=2,proof=self.device_proof())
        step=self.act('a','stage-recovery',**data)['step']
        wait_until(step['earliest']+12)
        self.d.guard('a','recover',step['occasion'],data)
        earlier=self.packet('a','recover',**data)
        wait_until(step['until']+45)
        self.send(earlier,'held')
        s=self.s()
        self.assertEqual(s['people'][self.k('a')]['device'],self.k('da'))
        self.assertTrue(s['people'][self.k('a')]['loss'])
        self.assertNotIn(self.k('fresh'),s['devices'])
        self.assertEqual(s['no']['own'][self.k('a')],ref)

    def test_opposite_receipt_order_and_a_lost_acknowledgment_preserve_each_holders_one_signature(self):
        left=self.packet('da','no',line='north')
        after(60)
        right=self.packet('db','no',line='north')
        box=Entrance(self.path)
        box.leave(right)
        after(55)
        box.leave(left)
        class Interrupted(Register):
            def _publish(self,s,pointer,separate=None):
                raise OSError('lost answer after local commit')
        with self.assertRaises(OSError):
            Interrupted(self.path,self.d.pw).reconcile()
        self.assertEqual(self.s()['no']['north'],{self.k('b'):digest(right)})
        self.assertEqual(self.r.audit()['inbox'],2)
        Register(self.path,self.d.pw).reconcile()
        self.assertEqual(self.s()['no']['north'],{self.k('a'):digest(left),self.k('b'):digest(right)})
        histories=self.s()['chronology']
        self.assertEqual([h['act'] for h in histories],[digest(right),digest(left)])
        for act in (left,right):
            proof=self.r.confirmation(digest(act))['body']
            self.assertEqual(proof['signed'],act['body']['at'])
            self.assertEqual(proof['due'],act['body']['at']+self.t['limits']['batch'])
            self.assertTrue(proof['onTime'])
        self.assertEqual(self.r.audit()['inbox'],0)
        self.assertEqual(len(self.s()['chronology']),2)

    def test_detached_replay_of_earlier_readings_barred_delivery_kept_a_no_and_left_each_hold(self):
        from authority.kernel import decide
        b=self.body(delay=4200,window=30000,draws={'time':'full'})
        a=self.offer(b)
        basis=self.vote(a,b,extra=0)
        old=self.s()['times']
        after(65)
        commit=self.packet('requester','commit',ask=a,basis=basis)
        actual=self.s()
        self.act('operator','scope')
        before=self.s()
        self.assertTrue(all(p>q for p,q in zip(before['times'],old)))
        def compare(s,p,readings):
            def none(*args):
                self.fail('unexpected custody request')
            result,answer,shares=decide(deepcopy(s),p,p['body']['at'],readings,none)
            self.assertFalse(shares)
            return result,answer
        held,denial=compare(before,commit,old)
        self.assertEqual(denial['status'],'held')
        self.assertFalse(held['manifest'])
        self.assertFalse(held['clock'])
        self.assertTrue(actual['clock'])
        self.assertFalse(self.s()['failures'])
        self.send(commit)
        real=self.s()
        row=b['batch'][0]
        delivery=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        delayed,result=compare(real,delivery,old)
        self.assertEqual(result['status'],'held')
        self.assertEqual([e['kind'] for e in delayed['entries']],['released'])
        self.assertEqual(delayed['entries'][0]['why'],'time failed')
        self.assertEqual(delayed['reserves']['time']['reserved'],0)
        self.assertEqual(delayed['exposure']['own']['held'],0)
        self.assertEqual(delayed['exposure']['own']['used'],0)
        self.assertEqual(set(x['line'] for x in delayed['failures'].values()),set(self.t['lines']))
        self.assertTrue(all(x['cause']=='time not established' for x in delayed['failures'].values()))
        fresh=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        restored,answer=compare(delayed,fresh,sample())
        self.assertTrue(restored['clock'])
        self.assertEqual(restored['failures'],delayed['failures'])
        self.assertEqual(answer['status'],'refused')
        self.assertEqual(restored['entries'],delayed['entries'])
        stop=self.packet('da','no',line='own')
        protected,reply=compare(real,stop,old)
        self.assertEqual(reply['status'],'ok')
        self.assertEqual(protected['no']['own'][self.k('a')],digest(stop))
        self.assertFalse(protected['clock'])
        self.assertEqual(protected['entries'][0]['why'],'time failed')
        self.assertEqual(real,self.s())
        self.send(stop)
        self.assertEqual(self.s()['entries'][0]['why'],'stopped')
        self.assertTrue(self.s()['clock'])

    def test_the_private_exit_is_kept_when_one_clock_fails_to_advance(self):
        from authority.kernel import decide
        b=self.body(delay=3600,window=15000,draws={'time':'full'})
        a=self.approve(b)
        s=self.s()
        signed=s['asks'][a]['votes'][self.k('a')]['act']
        occasion,=[k for k,r in s['ceremonies'].items() if r['signed']==signed]
        row=b['batch'][0]
        self.assertFalse(s['entries'])
        self.assertTrue(s['exposure']['own']['held'])
        first=sample()
        after(70+2*self.t['limits']['tolerance'])
        exit_packet=self.packet('aExit','private-exit',occasion=occasion)
        last=sample()
        self.assertTrue(established(s['pins']['created'],s['times'],last,self.t['limits']['tolerance']))
        def no_store(*args):
            self.fail('unexpected store read during detached comparison')
        for i in range(3):
            observed=list(last)
            observed[i]=first[i]
            self.assertTrue(all(x>=y for x,y in zip(observed,s['times'],strict=True)))
            trial,response,shares=decide(deepcopy(s),exit_packet,exit_packet['body']['at'],observed,no_store)
            self.assertFalse(shares)
            self.assertEqual(response['status'],'ok')
            self.assertFalse(response['result']['permission'])
            self.assertFalse(trial['clock'])
            self.assertEqual([e['kind'] for e in trial['entries']],['released'])
            self.assertEqual(trial['entries'][0]['why'],'time failed')
            self.assertEqual(trial['ceremonies'][occasion]['lateExit'],digest(exit_packet))
            self.assertFalse(trial['exposure']['own']['held'] or trial['exposure']['own']['used'])
            self.assertEqual(trial['reserves']['time']['reserved'],0)
            offer=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
            restored,reply,_=decide(deepcopy(trial),offer,offer['body']['at'],sample(),no_store)
            self.assertTrue(restored['clock'])
            self.assertEqual(digest(exit_packet),restored['batchDue']['act'])
            self.assertTrue(restored['batchDue']['alreadyLate'])
            self.assertEqual((reply['status'],reply['reason']),('held','local confirmation outstanding'))
            self.assertEqual(restored['entries'],trial['entries'])
            self.assertEqual(restored['failures'],trial['failures'])
            self.assertEqual(restored['ceremonies'][occasion]['lateExit'],digest(exit_packet))
        self.assertEqual(self.s(),s)
        Entrance(self.path).leave(exit_packet)
        self.r.reconcile()
        self.enter(a,b,want='refused')
        live=self.s()
        self.assertTrue(live['clock'])
        self.assertEqual(live['ceremonies'][occasion]['exit'],digest(exit_packet))
        self.assertEqual([e['why'] for e in live['entries']],['private withdrawal'])
        self.assertTrue(self.r.confirmation(digest(exit_packet)))

    def test_real_stop_comparisons_are_pairwise_and_signing_alone_does_not_block_entry(self):
        b=self.body(delay=2200)
        a=self.approve(b)
        first=self.packet('da','stop',line='own')
        after(130)
        second=self.packet('da','stop',line='own')
        entered=self.enter(a,b)['effect']
        after(120)
        third=self.packet('da','stop',line='own')
        older,middle,later=[p['body']['at'] for p in (first,second,third)]
        self.assertLess(middle,entered)
        s=self.s()
        width=max(entered-middle,middle-older)
        self.assertLess(entered-middle,entered-older)
        self.assertLess(width,entered-older)
        for at,spread,result in [(middle,width,'same interval'),(older,width,'earlier'),
                                 (middle,entered-middle-1,'earlier'),
                                 (later,later-entered,'same interval'),
                                 (later,later-entered-1,'later')]:
            x=chronology(s,'own',at,spread)[0]
            self.assertEqual(x['stopComparedToEntry'],result)
            if result=='same interval':
                self.assertIsNone(x['inFlightAtEntry'])
        for packet in (first,second,third):
            receipt=self.send(packet)
            self.assertEqual(receipt['effective'],packet['body']['at'])
        self.assertEqual([x['entries'][0]['stopComparedToEntry'] for x in self.s()['chronology']],
                         ['earlier','earlier','later'])
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled'])

    def test_the_next_identical_failure_is_a_new_hold_and_a_retained_head_exposes_a_missing_clearing(self):
        def failure():
            return self.act('da','raise-failure',line='own',evidence='record incomplete')['hold']
        first=failure()
        subject={'hold':first,'person':self.k('a')}
        for who in ('witness','operator','b','nextCare'):
            self.act(who,'describe-clear','refused',**subject)
        review=self.act('da','describe-clear',**subject)
        raw=deepcopy(review['shown'])
        raw['lifting']='all authority restored'
        self.act('da','stage-clear','refused',review=review['review'],shown=digest(raw))
        stage=self.act('da','stage-clear',review=review['review'],shown=digest(review['shown']))['stage']
        after(65)
        self.d.guard('a','clear',stage,dict(stage=stage))
        backup=self.path.parent/'prior'
        shutil.copytree(self.path,backup)
        act=self.packet('da','clear',stage=stage)
        self.send(act)
        retained=parse(private_read(self.path/'retained'))
        self.assertNotIn(self.k('da').encode(),encode(retained))
        self.assertNotIn(first.encode(),encode(retained))
        previous=Register(backup,self.d.pw)
        self.assertFalse(previous.compare(retained))
        self.assertIsNone(previous.receipt(digest(act)))
        self.assertEqual(previous.audit()['localReplay'],'matched')
        second=failure()
        self.assertNotEqual(first,second)
        self.send(act,'refused')
        self.act('da','clear','refused',stage=stage)
        self.assertTrue(self.act('da','protective-copy',line='own')['held'])
        self.assertEqual(self.s()['failures'][first]['decisions'],{self.k('a'):digest(act)})
        self.assertFalse(self.s()['failures'][second]['decisions'])
        self.assertEqual(len(self.s()['clearings']),1)


class PreCommitment(Live):
    def test_withdrawn_premise_prevents_commit_then_a_stop_closes_the_exact_unreserved_row(self):
        fact=self.fact()
        work=self.body(delay=19000,premises=[fact])
        a=self.offer(work)
        req=self.packet('da','review-ask',ask=a)
        reviewed=self.r.response(req)
        v=reviewed['body']['result']
        row=work['batch'][0]
        screen=StopScreen.from_review(self.r.pins,req,reviewed,row['id'])
        wait_until(v['step']['earliest']+12)
        data=dict(ask=a,review=v['review'],shown=digest(v['view']),until=row['until'])
        self.d.guard('a','yes',v['review'],data)
        self.act('da','yes',**data)
        proposal=self.packet('requester','commit',ask=a,basis=v['view']['authority'])
        self.act('supplier','retract',statement=fact)
        self.send(proposal,'held')
        self.assertEqual(self.d.last['reason'],'dispute or retraction requires named reliance')
        key=self.d.keys['da']
        signed=screen.sign(key)
        waiting=screen.check(key,signed,self.r.response)
        self.assertEqual(waiting['state'],'unconfirmed')
        self.assertFalse(waiting['committed'])
        self.assertEqual(self.r.response(signed)['body']['reason'],'local no recorded')
        resolved=screen.check(key,signed,self.r.response)
        self.assertEqual(resolved['state'],'prevented')
        self.assertFalse(resolved['committed'])
        self.assertTrue(resolved['recordedStop'])
        self.assertFalse(self.s()['manifest'])
        self.assertFalse(self.s()['entries'])
        self.act('requester','commit','refused',ask=a,basis=v['view']['authority'])
        def replay(query):
            query.clear()
            return resolved['evidence']
        self.assertEqual(screen.check(key,signed,replay)['state'],'unconfirmed')

    def test_lost_device_report_waits_outside_the_absent_personal_store_and_carries_its_expired_proof(self):
        work=self.body(delay=18000)
        ask=self.offer(work)
        basis=self.vote(ask,work)
        loss=self.packet('a','report-loss')
        path=self.path/'personal.sqlite'
        away=path.with_suffix('.away')
        path.rename(away)
        try:
            self.assertEqual(Entrance(self.path).leave(loss)['effect'],'unconfirmed')
            with self.assertRaises((OSError,Unavailable)):
                self.act('requester','commit',ask=ask,basis=basis)
            wait_until(loss['body']['at']+self.t['limits']['batch']+45)
        finally:
            away.rename(path)
        self.r.reconcile()
        self.assertFalse(self.r.confirmation(digest(loss))['body']['onTime'])
        self.assertTrue(self.s()['people'][self.k('a')]['loss'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.assertFalse(self.s()['manifest'])
        self.replacement()
        self.assertTrue(self.act('fresh','protective-copy',line='own')['held'])
        self.act('requester','commit','held',ask=ask,basis=basis)
        self.assertFalse(self.s()['manifest'])

    def configure(self,t):
        t['limits']['batch']=2000
