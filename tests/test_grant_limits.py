from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from authority.codec import digest, encode, verifies, wall
from authority.record import Entrance, receipt_ok
from authority.standing import DOMAIN, CROSSING, JOINT, compare_declared
from .common import Live, after
from .test_standing import earlier


class GrantHelpers(Live):
    def add(self,t,name,who='a',operator='requester',units=1,line='own',scope=DOMAIN,end=None):
        data=dict(id=name,person=self.k(who),line=line,weight=units,holder=self.k(operator),
                  end=end or wall()+240000,scope=scope)
        t['existing']['delegations'][name]=earlier(self.d,who,'delegation',data)

    def configure(self,t):
        self.add(t,'one',units=2)
        self.add(t,'two','b',units=2,line='north')
        self.add(t,'three','c',line='east')
        self.add(t,'four',line='north')
        self.add(t,'none',scope=None)
        self.add(t,'other2','b','other',2,'north')
        self.add(t,'third','c','agent',1,'east')
        t['existing']['indexThreshold']=5
        t['lines']['own']['attention']=1

    def caller(self,who,op,**data):
        packet=self.packet(who,op,**data)
        signed=self.r.response(packet)
        self.assertTrue(verifies(signed,self.r.pins['services'][0],'caller-reply'))
        reply=signed['body']
        self.assertEqual(reply['request'],digest(packet))
        self.assertEqual(reply['status'],'ok')
        return reply['result']

    def view(self,name,who):
        v=self.caller(who,'grant-view',grant=name)
        return v,dict(grant=name,review=v['review'],shown=digest(v['view']))

    def confirm(self,v,data,who):
        if v['step']:
            after(max(0,v['step']['earliest']+5-wall()))
            self.d.guard(who,'participate',v['review'],data)

    def join(self,name,who='a'):
        v,data=self.view(name,who)
        self.confirm(v,data,who)
        self.act(who,'participate',**data)
        return v['view']

    def inbox(self,who,kind=CROSSING):
        return [x for x in self.act(who,'declared-authority')['notices'] if x['kind']==kind]


class GrantDesk(GrantHelpers):
    def test_last_unit_requires_critical_witness_and_notifies_before_exercise(self):
        self.assertEqual(self.join('one')['after'],2)
        self.assertEqual(self.join('two','b')['after'],4)
        review,data=self.view('three','c')
        view=review['view']
        self.assertEqual((view['existing']['weight'],view['delta'],view['after']),(4,1,5))
        self.assertIn('decisive grant',view['message'])
        self.assertEqual(view['tier'],'critical')
        self.assertFalse(self.inbox('a'))
        self.assertFalse(self.act('requester','combination')['totals']['decisive'])
        self.act('c','participate','held',**data)
        self.d.guard('c','participate',data['review'],data,'refused',peer=None)
        self.confirm(review,data,'c')
        self.act('cExit','private-exit',occasion=data['review'])
        self.act('c','participate','held',**data)
        self.assertFalse(self.inbox('b'))
        self.join('three','c')
        receipts=[self.inbox(who) for who in 'abc']
        self.assertEqual([len(x) for x in receipts],[1,1,1])
        self.assertEqual(len({x[0]['reference'] for x in receipts}),1)
        self.assertEqual(self.act('requester','combination')['history'][-1]['event'],'decisive')
        own=self.caller('a','declared-authority')
        first=next(row for row in own['rows'] if row['ref']=='own/grant/one')
        self.dispute(first['participation'],targets=['accounting'])
        self.assertTrue(self.inbox('b')[0]['disputed'])
        history=self.caller('requester','combination')['history']
        self.assertTrue(history[-1]['disputed'])
        self.assertNotIn(self.k('a').encode(),encode(history))
        later,_=self.view('four','a')
        self.assertTrue(later['view']['disputed'])
        self.assertTrue(later['view']['existing']['decisive'])
        self.assertFalse(later['view']['decisive'])
        self.assertFalse(self.s()['seats'])

    def test_two_reviews_one_state_and_a_fresh_second_crossing(self):
        self.join('one')
        self.join('two','b')
        left,l=self.view('three','c')
        right,r=self.view('four','a')
        self.confirm(left,l,'c')
        self.confirm(right,r,'a')
        self.act('a','participate','refused',**l)
        self.act('c','participate',**l)
        self.act('a','participate','held',**r)
        self.act('a','withdraw-grant','refused',grant='three')
        self.act('c','withdraw-grant',grant='three')
        self.act('a','participate','held',**r)
        self.assertEqual(self.act('requester','combination')['history'][-1]['event'],'ceased')
        self.join('four')
        self.assertEqual([len(self.inbox(w)) for w in 'abc'],[2,2,1])
        self.assertNotEqual(*[v['reference'] for v in self.inbox('a')])

    def test_joint_decision_needs_each_fresh_signature_and_does_not_create_a_group(self):
        self.join('one')
        self.join('other2','b')
        v,data=self.view('third','c')
        self.assertFalse(v['view']['decisive'])
        self.assertTrue(v['view']['jointPossible'])
        self.act('c','participate','held',**data)
        self.confirm(v,data,'c')
        self.act('c','participate',**data)
        for operator in ('requester','other','agent'):
            self.assertFalse(self.act(operator,'combination')['totals']['decisive'])
        ids=['one','other2','third']
        self.act('requester','review-index','refused',ids=ids+['one'],index='joint')
        self.act('requester','review-index','held',ids=ids[:2],index='two')
        decision=self.act('requester','review-index',ids=ids,index='joint')['decision']
        inputs=dict(ids=ids,index='joint',review=decision['occasion'])
        signatures={self.k(o):self.d.keys[o].sign('joint-index',decision) for o in ('agent','other')}
        one=signatures[self.k('other')]
        for bad in [{self.k('other'):one},{**signatures,self.k('agent'):one},
                    {**signatures,self.k('agent'):self.d.keys['agent'].sign('joint-index',
                        {**decision,'index':'different'})}]:
            self.act('requester','exercise-index','refused',**inputs,signatures=bad)
        self.assertFalse(self.s()['seats'])
        self.assertFalse(self.inbox('a',JOINT))
        out=self.act('requester','exercise-index',**inputs,signatures=signatures)
        self.assertEqual((out['units'],out['operators']),(5,3))
        for who in 'abc':
            self.assertNotIn(self.k(who).encode(),encode(out))
            self.assertEqual(len(self.inbox(who,JOINT)),1)
        self.act('requester','exercise-index','refused',**inputs,signatures=signatures)
        self.act('b','withdraw-grant',grant='other2')
        self.assertEqual(self.s()['seats']['joint']['by'],sorted(self.k(o) for o in ('requester','other','agent')))
        self.assertTrue(self.s()['seats']['joint']['inherited'])
        self.act('requester','review-index','held',ids=ids,index='again')
        self.assertFalse(self.act('other','combination')['totals']['decisive'])

    def test_unknown_scope_cannot_complete_a_combination_or_change_power(self):
        self.join('one')
        v,data=self.view('none','a')
        self.assertIsNone(v['view']['after'])
        self.assertIn('cannot be computed',v['view']['message'])
        self.act('a','participate','held',**data)
        self.assertFalse(self.s()['grants']['none']['active'])
        self.act('requester','exercise-index','held',index='never',ids=['one','none'],signatures={})
        self.assertEqual(self.act('requester','combination')['totals']['weight'],2)

    def test_stop_blocks_power_and_full_queue_cannot_delay_grant_withdrawal(self):
        self.join('one')
        self.join('two','b')
        self.join('three','c')
        self.offer(self.body('busy',delay=15000))
        self.offer(self.body('more',delay=15000),want='held')
        self.assertEqual(self.s()['pressure']['own']['waiting'][0]['state'],'waiting')
        self.act('db','stop',line='north')
        self.act('requester','exercise-index','held',index='none',ids=['one','two','three'],signatures={})
        r=self.act('da','withdraw-grant',grant='one')
        self.assertEqual((r['cost'],r['totals']['weight']),(0,1))
        self.assertFalse(self.s()['seats'])
        self.assertEqual(self.s()['pressure']['own']['waiting'][0]['state'],'waiting')


class Totals(GrantHelpers):
    def configure(self,t):
        for i in range(12):
            self.add(t,'grant'+str(i),'a' if i<9 else 'b','requester' if i<9 else 'other',
                     line='own' if i<9 else 'north')
        t['existing']['indexThreshold']=13

    def test_contributions_instruments_and_power_have_separate_counts_and_private_faces(self):
        for i in range(12):
            self.join('grant'+str(i),'a' if i<9 else 'b')
        self.act('b','stop',line='north')
        s=self.s()
        self.assertEqual(s['combinationCounts'],dict(granted=12,exercisable=9,withdrawable=12,
                         grantors=2,exercisers=1,withdrawers=2))
        panel=self.caller('requester','combination')
        self.assertEqual(panel['totals']['weight'],9)
        for field in s['combinationCounts']:
            self.assertEqual(panel['totals'][field]['total'],'protected')
        for who in 'ab':
            self.assertNotIn(self.k(who).encode(),encode(panel))
        self.assertNotIn(b'grant1',encode(panel))


class Accounts(GrantHelpers):
    def configure(self,t):
        now=wall()
        self.add(t,'root',units=2)
        self.add(t,'companion',line='north')
        self.add(t,'another','b',line='north')
        self.add(t,'past',end=now+12000)
        self.add(t,'unknown',scope=None)
        for name,parent,units,count,line in [('root',None,6,2,'own'),('right','root',4,2,'own'),
                ('left','root',4,2,'own'),('shortfall',None,5,2,'own'),('later',None,5,2,'own'),
                ('once',None,4,1,'north'),('fixed',None,4,2,'own')]:
            lease=dict(by=self.k('requester'),count=2,cap=units-(name=='shortfall'),
                       until=now+(500 if name=='later' else 300000),span=now+360000,
                       step=60000,**{'from':now})
            terms=dict(id=name,person=self.k('a'),operator=self.k('requester'),line=line,
                recipient=self.k('recipient'),description='Place a local note.',
                end=now+180000,idle=160000,cap=units,count=count,each=4,
                lease=None if name=='fixed' else lease,parent=parent,**{'from':now})
            t['existing']['instructions'][name]=earlier(self.d,'a','instruction',terms)

    def renew(self,name,want='ok',**changes):
        r=self.s()['instructions'][name]
        data=dict(instruction=name,terms=r['sealed'],oldEnd=r['end'],newEnd=r['end']+60000)
        return self.act('requester','renew',want,**{**data,**changes})

    def listing(self,**params):
        view=self.caller('da','declared-authority',**params)
        return view,{row['ref']:row for row in view['rows']}

    def test_same_renewal_body_waits_for_the_exact_lease_operator(self):
        before=self.s()['instructions']['root']
        data=dict(instruction='root',terms=before['sealed'],oldEnd=before['end'],newEnd=before['end']+60000)
        for caller in ('a','da','prior','other','operator','courier'):
            self.act(caller,'renew','held',**data)
            self.assertEqual(self.d.last['reason'],'outside the renewal lease')
            self.assertEqual(self.s()['instructions']['root'],before)
        result=self.act('requester','renew',**data)
        current=self.s()['instructions']['root']
        self.assertEqual(result['end'],data['newEnd'])
        self.assertEqual(current['renewals'],1)
        self.assertEqual(current['sealed'],before['sealed'])
        self.assertEqual(current['history'][-1]['by'],self.k('requester'))
        self.act('requester','renew','held',**data)
        self.assertEqual(self.s()['instructions']['root'],current)
        self.assertFalse(self.s()['manifest'])

    def test_renewal_cannot_change_quorum_route_budget_or_an_expired_lease(self):
        s=self.s()
        old=s['instructions']['root']
        for change in (dict(cap=7),dict(quorum=1),dict(route='another'),dict(remaining=7)):
            self.renew('root','held',terms=digest({**old['terms'],**change}))
        self.renew('root','held',newEnd=old['end']+240000)
        self.renew('shortfall','held')
        self.renew('fixed','held')
        after(max(0,s['instructions']['later']['terms']['lease']['until']+25-wall()))
        self.renew('later','held')
        self.assertEqual(self.s()['instructions'],s['instructions'])
        self.act('a','issue-grant','parked')
        self.act('requester','issue-grant','parked')
        self.act('other','enlarge-grant','parked')
        self.assertEqual(self.s()['terms']['existing'],s['terms']['existing'])

    def test_parent_and_siblings_share_the_same_exposure_through_release_and_entry(self):
        b=self.body('pair',batch=2,units=2,delay=6500,instruction='left')
        a=self.approve(b)
        self.renew('left','held')
        self.assertEqual(self.d.last['reason'],'parent ends earlier')
        self.assertEqual(self.renew('root')['outstanding'],4)
        self.assertEqual(self.renew('left')['remaining'],0)
        self.approve(self.body('right',instruction='right',delay=12000),want='held')
        self.assertEqual(self.d.last['reason'],'standing allowance exhausted')
        self.act('requester','release','refused',ask=a,row='pair-0')
        _,items=self.listing()
        for key in ['own/instruction/root','own/instruction/left','own/line']:
            row=items[key]['exposure']
            self.assertEqual(row.get('held',row.get('outstanding')),4)
        self.assertEqual(items['own/instruction/right']['sharedCount'],0)
        self.act('da','release',ask=a,row='pair-0')
        self.act('da','release','refused',ask=a,row='pair-0')
        self.enter(a,b,1)
        renewed=self.renew('root')
        self.assertEqual((renewed['completed'],renewed['outstanding'],renewed['remaining']),(2,0,4))
        self.renew('root','held')
        _,items=self.listing()
        self.assertEqual(items['own/instruction/left']['exposure']['remaining'],2)
        self.assertEqual(items['own/instruction/right']['sharedCount'],1)
        self.assertEqual(items['own/line']['remainingUnits'],98)
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released','fulfilled'])
        approval=next(v for v in items.values() if v['kind']=='approval' and v['request']==a)
        self.assertEqual([e['row'] for e in approval['entries']],['pair-1'])
        self.assertFalse(approval['currentVote'])

    def test_two_signed_screens_and_parent_stop_retire_only_dependent_work(self):
        b=self.body('child',delay=12000,instruction='right')
        a=self.approve(b)
        view,rows=self.listing()
        item=rows['own/instruction/root']
        self.assertEqual(item['control'],'Stop the next action')
        self.assertEqual(item['roles'],{name:self.k('a') for name in ('authorizedBy','canStop','livesThrough')})
        self.assertEqual(item['age'],view['asOf']-item['terms']['from'])
        self.assertEqual(item['remainingLife'],item['until']-view['asOf'])
        self.assertEqual(item['terms']['description'],'Place a local note.')
        self.assertEqual(item['terms']['idle'],160000)
        face=self.act('requester','instruction-status',instruction='root')
        self.assertEqual(face['control'],'Ask again')
        self.assertFalse(face['mayAct'])
        self.act('requester','withdraw-instruction','refused',instruction='root')
        self.act('a','withdraw-instruction','refused',instruction='root',label='Request cancellation')
        stop=self.packet('da',item['stop']['op'],instruction='root')
        Entrance(self.path).leave(stop)
        self.enter(a,b,want='refused',atEntry=False)
        self.assertEqual(self.r.receipt(digest(stop))['body']['status'],'ok')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released'])
        self.assertFalse(self.s()['instructions']['fixed']['withdrawn'])
        self.assertEqual(self.s()['instructions']['root']['held'],0)
        self.renew('left','held')
        self.act('da','confirm-instruction','held',instruction='right',terms=self.s()['instructions']['right']['sealed'])
        later,current=self.listing(since=view['checkpoint'])
        self.assertIn('own/instruction/root',later['changes'])
        self.assertIn('withdrawn',current['own/instruction/right']['blocks'][0]['why'])

    def test_holder_listing_matches_only_the_declared_lines_and_retains_prior_exercise(self):
        self.join('root')
        self.join('companion')
        view,rows=self.listing()
        self.act('a','authority-list','parked')
        self.act('reader','declared-authority','refused')
        self.act('requester','declared-authority','refused')
        self.act('b','declared-authority','refused',person=self.k('a'))
        self.assertFalse(view['liveFeed'] or view['mayAct'])
        self.assertEqual(rows['north/line']['paths'],['counter','online'])
        self.assertIn('own/instruction/root',rows)
        self.assertIn('own/grant/root',rows)
        self.assertEqual(rows['own/grant/unknown']['status'],'scope unknown')
        self.assertEqual(rows['own/grant/root']['combination']['weight'],3)
        self.assertTrue(rows['north/grant/companion']['combination']['decisive'])
        self.assertNotIn(self.k('b').encode(),encode(view))
        self.assertNotIn(b'another',encode(view))
        self.assertEqual(view['uncovered'],['south'])
        self.assertEqual(view['check']['completeOutsideManifest'],'unproved')
        self.assertTrue(view['check']['matchedWithinManifest'])
        self.act('requester','exercise-index',index='first',ids=['root','companion'],signatures={})
        self.act('a','withdraw-grant',grant='companion')
        after(max(0,self.s()['grants']['past']['terms']['end']+20-wall()))
        now,rows=self.listing(since=view['checkpoint'])
        self.assertEqual([rows[k]['status'] for k in ('own/grant/root','own/grant/past',
                             'north/grant/companion')],['live','expired','withdrawn'])
        self.assertFalse(rows['own/grant/root']['combination']['decisive'])
        self.assertEqual(rows['north/grant/companion']['exercised'][0]['index'],'first')
        self.assertIn('own/grant/root',now['changes'])

    def test_missing_listing_conflict_changes_and_notice_debt_do_not_destroy_authority(self):
        self.join('root')
        self.join('companion')
        snap,rows=self.listing()
        refs=snap['manifest']
        actual=snap['rows']
        notices=snap['notices']
        def compare(manifest=refs,items=actual,letters=notices):
            return compare_declared(manifest,items,letters,[])
        partial=[r for r in actual if r['line']!='north']
        debt=compare(items=partial)
        self.assertIn('north/line',debt['missing'])
        self.assertIn('north/grant/companion',debt['missing'])
        self.assertEqual(set(compare(items=[])['missing']),set(refs))
        self.assertEqual(compare(items=actual+[actual[0]])['conflicts'],[actual[0]['ref']])
        self.assertFalse(compare(None)['matchedWithinManifest'])
        self.assertFalse(compare(refs,actual+[dict(ref='absent/line')])['matchedWithinManifest'])
        incomplete=compare([r['ref'] for r in partial],partial)
        self.assertTrue(incomplete['matchedWithinManifest'])
        self.assertEqual(incomplete['completeOutsideManifest'],'unproved')
        self.assertEqual(compare(letters=[])['missingNotices'],[notices[0]['reference']])
        private=self.caller('b','declared-authority',since=snap['checkpoint'])
        self.assertEqual(private['check']['missing'],['changes'])
        self.assertNotIn('own/grant/root',private['manifest'])
        self.assertIsNone(private['changes'])
        self.act('requester','exercise-index',index='after',ids=['root','companion'],signatures={})
        self.assertEqual(self.s()['seats']['after']['units'],3)

    def test_one_count_two_paths_two_reservations_and_two_deliveries(self):
        jobs=[]
        for path in ('counter','online'):
            body=self.body(path,path=path,delay=16000,instruction='once')
            ask=self.offer(body)
            self.vote(ask,body,'da')
            basis=self.vote(ask,body,'db')
            jobs.append((body,ask,self.packet('requester','commit',ask=ask,basis=basis)))

        def race(packets):
            gate=Barrier(2)
            def run(packet):
                gate.wait(timeout=30)
                receipt=self.r.submit(packet)
                self.assertTrue(receipt_ok(receipt,self.r.pins['services'][0],self.r.book,packet))
                return receipt['body']['status']
            with ThreadPoolExecutor(2) as pool:
                return list(pool.map(run,packets))

        results=race([p for body,a,p in jobs])
        self.assertEqual(sorted(results),['held','ok'])
        body,a,packet=jobs[results.index('ok')]
        row=body['batch'][0]
        after(max(0,row['earliest']+30-wall()))
        arrivals=race([self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
                       for i in range(2)])
        self.assertEqual(sorted(arrivals),['ok','refused'])
        self.assertEqual(len(self.s()['entries']),1)
        self.assertEqual(self.renew('once')['remainingCount'],0)
        self.assertEqual(self.s()['instructions']['once']['count'],1)
        self.send(packet,'refused')
        self.assertEqual(self.d.last['reason'],'already presented')
        fresh=self.body('new',path='online',instruction='once',delay=11000)
        self.approve(fresh,by=('da','db'),want='held')
        self.assertEqual(self.d.last['reason'],'standing allowance exhausted')

    def test_private_exit_and_earlier_yes_cannot_outlive_the_stop(self):
        b=self.body('initial',delay=30000,instruction='root')
        a=self.offer(b)
        view=self.act('da','review-ask',ask=a)
        data=dict(ask=a,review=view['review'],shown=digest(view['view']),until=b['batch'][0]['until'])
        after(max(0,view['step']['earliest']+5-wall()))
        self.d.guard('a','yes',view['review'],data)
        stop=self.packet('da','no',line='own')
        self.send(stop)
        earlier_yes=self.packet('da','yes',**data)
        st=self.reconsider(end=False)
        after(55)
        self.d.guard('a','reopen',st,dict(stage=st))
        self.act('aExit','private-exit',occasion=st)
        self.act('da','reopen','held',stage=st)
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(stop))
        self.reconsider()
        self.send(earlier_yes,'held')
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertTrue(self.s()['instructions']['root']['stale'])
        self.act('da','confirm-instruction',instruction='root',terms=self.s()['instructions']['root']['sealed'])
        fresh=self.body('new',delay=7500,instruction='root')
        new=self.approve(fresh)
        self.send(stop,'refused')
        self.assertFalse(self.s()['no']['own'])
        self.enter(new,fresh)
        self.assertEqual([e['id'] for e in self.s()['entries']],['new-0'])

    def test_independent_return_leaves_another_persons_no_on_both_paths(self):
        self.act('a','report-loss')
        self.act('a','begin-return',epoch=2,device=self.k('fresh'),proof=self.device_proof())
        self.act('a','contest-return','held',epoch=2,device=self.k('fresh2'),
                 proof=self.device_proof(dev='fresh2'))
        no=self.act('da','stop',line='north')
        self.assertNotIn('covered',no)
        self.act('b','report-loss')
        opening=self.act('b','begin-return',epoch=2,device=self.k('stranger'),
                         proof=self.device_proof('b','stranger'))['opening']
        self.returning('b',opening)
        s=self.s()
        self.assertEqual(s['returns'][self.k('b')]['state'],'complete')
        self.assertTrue(s['people'][self.k('a')]['competing'])
        self.assertEqual(s['no']['north'][self.k('a')],no['act'])
        for route in s['terms']['lines']['north']['paths']:
            ask=self.offer(self.body(route,path=route,delay=15000,instruction='once'))
            self.assertEqual(self.s()['asks'][ask]['state'],'closed')
        self.assertFalse(self.s()['entries'])
