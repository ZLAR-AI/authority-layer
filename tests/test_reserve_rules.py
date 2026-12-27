from time import perf_counter_ns
from unittest.mock import patch

from authority.codec import digest, encode, Invalid, wall
from authority.kernel import decide
from authority.record import Entrance, sample
from authority.terms import describe
from authority import reserve
from .common import Live


class Draws(Live):
    def request(self,name,draws,path='desk',delay=90000,**changes):
        return self.body(name,path=path,draws=draws,delay=delay,window=200000,**changes)

    def claims(self,name='ink'):
        return self.act('a' if name=='ink' else 'b','reserve-account',name=name)

    def alerts(self,who):
        account=self.act(who,'account',since=0,sections=['notices'],order='forward')
        return [x for x in account['sections']['notices'] if x['kind']=='reserve']

    def sign(self,a,b):
        v=self.vote(a,b)
        if b['path']!='desk':
            self.vote(a,b,'db')
        return v

    def balances(self):
        return {name:(r['reserved'],r['spent']) for name,r in self.s()['reserves'].items()}


class Elections(Draws):
    def configure(self,t):
        t['reserves']['ink'].update(size=10,floor=4,costs=dict(full=7,small=5,short=3),
            degrade=['small','short'],protect={self.k('a'):'warn',self.k('b'):'preserve'},
            exceptions={self.k('b'):['north']})
        t['reserves']['time'].update(size=3,floor=2,
            protect={self.k('a'):'warn',self.k('b'):'warn'})

    def test_other_holders_floor_smaller_signed_draw_and_prior_exception(self):
        selected=describe(self.t,self.k('b'))['protection']['north']['reserves']['ink']
        self.assertEqual(selected['yourExceptions'],['north'])
        self.assertEqual(selected['yourTerms'],'preserve')
        self.assertEqual(selected['priority'],['north','own'])
        first=self.request('ordinary',{'ink':'full'})
        ref=self.approve(first,want='held')
        self.assertEqual(self.d.last['reason'],'reserve shortfall')
        row=self.claims()['open'][0]
        self.assertEqual((row['after'],row['floor'],row['fits']),(3,4,False))
        self.assertEqual(row['fallback']['small'],dict(requested=5,after=5))
        self.assertEqual(self.balances()['ink'],(0,0))
        self.act('a','reserve-choice','refused',name='ink',ask=ref,basis=row['basis'],answer='accept')
        self.assertIn('Restore coverage',self.alerts('b')[0]['next'])
        self.offer(self.request('invented',{'ink':'unpriced'}),want='refused')
        small=self.request('smaller',{'ink':'small'})
        a=self.approve(small)
        special=self.request('exception',{'ink':'short'},'counter')
        b=self.offer(special)
        v=self.vote(b,special)
        self.act('requester','commit','held',ask=b,basis=v)
        self.vote(b,special,'db')
        self.act('requester','commit',ask=b,basis=v)
        self.assertEqual(self.balances()['ink'],(8,0))
        ledger=self.claims()
        self.assertEqual({r['claim'] for r in ledger['commitments']},{a,b})
        self.assertEqual([x['claim'] for x in ledger['open']],[ref])
        self.assertEqual(self.s()['asks'][ref]['state'],'asked')

    def test_warning_election_precedes_debit_and_lost_recall_reaches_only_dependents(self):
        t=describe(self.t,self.k('b'))['protection']['north']['reserves']['time']
        self.assertEqual(t['yourTerms'],'warn')
        b=self.request('warn',{'time':'full'},delay=13000)
        a=self.approve(b)
        before=self.alerts('b')
        self.assertLess(before[0]['seq'],self.s()['manifest']['warn-0']['seq'])
        self.assertEqual((before[0]['capacity'],before[0]['remaining']),(3,0))
        lost=self.packet('da','stop',line='own')
        self.enter(a,b)
        seen=self.send(lost)
        self.assertEqual(seen['earlierEntries'][0]['stopComparedToEntry'],'earlier')
        self.assertIsNone(seen['earlierEntries'][0]['inFlightAtEntry'])
        self.assertFalse(seen['earlierEntries'][0]['transmissionEstablished'])
        for who in ('a','b'):
            alerts=self.alerts(who)
            self.assertIn('The reserve was used.',alerts[-1]['next'])
            self.assertNotIn('Recall failed',alerts[-1]['next'])
            self.assertEqual(alerts[-1]['capacity'],0)
            for person in self.d.pub.values():
                self.assertNotIn(person.encode(),encode(alerts))
        self.assertFalse(self.alerts('c'))
        self.assertEqual(self.claims('time')['spent'],3)
        self.act('c','reserve-account','refused',name='time')

    def test_join_after_preview_blocks_unchosen_degradation_and_shows_contention(self):
        b=self.request('join',{'time':'full'})
        a=self.offer(b)
        initial=self.vote(a,b)
        self.assertFalse(self.alerts('c'))
        self.act('da','affects',line='own',person=self.k('c'),evidence='A shared appointment.')
        self.assertEqual(self.alerts('c')[0]['openClaims'],1)
        self.act('requester','commit','held',ask=a,basis=initial)
        current=self.vote(a,b)
        self.assertNotEqual(current,initial)
        self.vote(a,b,'dc')
        self.act('requester','commit','held',ask=a,basis=current)
        self.assertEqual(self.d.last['reason'],'reserve shortfall')
        self.assertEqual(self.balances()['time'],(0,0))

    def test_idle_line_newcomer_sees_open_claim_on_adjacent_line(self):
        b=self.request('crossline',{'time':'full'})
        ref=self.offer(b)
        v=self.vote(ref,b)
        self.act('db','affects',line='north',person=self.k('c'),evidence='Shares this capacity.')
        alerts=self.alerts('c')
        self.assertEqual([(x['reserve'],x['openClaims']) for x in alerts],[('time',1)])
        self.assertIn('Restore coverage',alerts[0]['next'])
        self.act('requester','commit','held',ask=ref,basis=v)
        self.assertEqual(self.d.last['reason'],'reserve changed')
        self.assertFalse(self.s()['manifest'])

    def test_stopped_holder_releases_both_even_on_the_exception_line(self):
        b=self.request('urgent',{'ink':'full','time':'full'},'online')
        a=self.approve(b,('da','db'))
        self.assertEqual(self.balances(),dict(ink=(7,0),time=(3,0)))
        stop=self.packet('db','stop',line='north')
        Entrance(self.path).leave(stop)
        self.enter(a,b,atEntry=False,want='refused')
        self.assertEqual(self.r.receipt(digest(stop))['body']['entries'],['urgent-0'])
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        self.assertEqual(self.balances(),dict(ink=(0,0),time=(0,0)))
        self.assertEqual(self.claims('time')['commitments'][0]['released'],3)


class Competition(Draws):
    def configure(self,t):
        for agreement in t['reserves'].values():
            agreement.update(size=1,floor=0)

    def test_last_unit_follows_the_signed_order_in_both_arrival_orders(self):
        for name,reverse in [('ink',False),('time',True)]:
            pair=[self.request('late'+name,{name:'small'}),
                  self.request('early'+name,{name:'small'},'counter')]
            requests=pair[::-1] if reverse else pair
            ids={b['path']:self.offer(b) for b in requests}
            claims={row['line']:row for row in self.claims(name)['open']}
            self.assertTrue(claims['north']['lastUnit'])
            self.assertEqual(claims['own']['decision'],'higher priority pending')
            self.assertTrue(any(v['reserve']==name and 'earlier priority' in v['next']
                                for v in self.alerts('a')))
            low=self.sign(ids['desk'],pair[0])
            self.act('requester','commit','held',ask=ids['desk'],basis=low)
            high=self.sign(ids['counter'],pair[1])
            self.act('requester','commit',ask=ids['counter'],basis=high)
            self.assertEqual(self.balances()[name],(1,0))
            self.assertEqual(self.claims(name)['open'][0]['decision'],'capacity exhausted')

    def test_unranked_entrances_wait_for_exact_owner_choice_and_cannot_both_win(self):
        left=self.request('left',{'ink':'small'},'online')
        right=self.request('right',{'ink':'small'},'counter')
        a=self.offer(left)
        b=self.offer(right)
        rows={x['claim']:x for x in self.claims()['open']}
        self.assertEqual(set(rows),{a,b})
        for ref,request in [(a,left),(b,right)]:
            self.assertEqual(rows[ref]['decision'],'owner decision needed')
            self.act('requester','commit','held',ask=ref,basis=self.sign(ref,request))
        self.assertFalse(self.s()['manifest'])
        for who,want in [('b','refused'),('a','ok')]:
            self.act(who,'reserve-choice',want,name='ink',ask=b,basis=rows[b]['basis'],answer='accept')
        self.act('a','reserve-choice','refused',name='ink',ask=a,basis=rows[a]['basis'],answer='accept')
        self.act('requester','commit',ask=b,basis=self.sign(b,right))
        self.act('requester','commit','held',ask=a,basis=self.sign(a,left))
        self.assertEqual(set(self.s()['manifest']),{'right-0'})
        self.assertEqual(self.claims()['reserved'],1)

    def test_intervening_reservation_invalidates_joint_preview_without_spending_the_other(self):
        b=self.request('joint',{'time':'small','ink':'small'})
        a=self.offer(b)
        v=self.vote(a,b)
        fast=self.request('priority',{'time':'small'},'counter')
        self.approve(fast,('da','db'))
        self.act('requester','commit','held',ask=a,basis=v)
        self.assertEqual(self.d.last['reason'],'reserve changed')
        self.assertEqual(self.balances(),dict(ink=(0,0),time=(1,0)))
        self.assertEqual(set(self.s()['manifest']),{'priority-0'})


class Joint(Draws):
    def configure(self,t):
        for name,units,cost in [('ink',6,3),('time',4,2)]:
            t['reserves'][name].update(size=units,costs=dict(full=cost,small=1),
                 protect={self.k('a'):'warn',self.k('b'):'preserve'})

    def test_two_costs_one_entry_either_draw_order_and_minimum_private_warning(self):
        for reverse in (False,True):
            names=['time','ink'] if reverse else ['ink','time']
            b=self.request('joint'+str(int(reverse)),dict.fromkeys(names,'full'),
                           delay=15000 if reverse else 90000)
            a=self.approve(b)
            self.assertEqual(self.balances(),dict(ink=(3,0),time=(2,0)))
            if not reverse:
                self.act('a','release',ask=a,row=b['batch'][0]['id'])
                self.assertEqual(self.balances(),dict(ink=(0,0),time=(0,0)))
        self.enter(a,b)
        self.assertEqual(self.balances(),dict(ink=(0,3),time=(0,2)))
        self.assertEqual([row['kind'] for row in self.s()['entries']],['released','fulfilled'])
        alerts=self.alerts('b')
        self.assertEqual({v['reserve']:v['remaining'] for v in alerts},{'ink':3,'time':2})
        for v in alerts:
            self.assertEqual(set(v),{'seq','at','kind','reserve','capacity','floor','remaining',
                                     'otherClaims','openClaims','next'})
            self.assertNotIn(a.encode(),encode(v))
            for key in self.d.pub.values():
                self.assertNotIn(key.encode(),encode(v))
        self.assertFalse(self.alerts('c'))

    def test_one_protected_shortfall_denies_joint_debit_and_cannot_be_split(self):
        prior=self.request('older',{'time':'small'})
        self.approve(prior)
        for i,names in enumerate([['ink','time'],['time','ink']]):
            b=self.request('group'+str(i),dict.fromkeys(names,'full'))
            ref=self.approve(b,want='held')
            self.assertEqual(self.d.last['reason'],'reserve shortfall')
            for name,actor in [('time','b'),('ink','a')]:
                pending=next(row for row in self.claims(name)['open'] if row['claim']==ref)
                if i==1 and name=='ink':
                    self.assertEqual(pending['decision'],'owner decision needed')
                    accepted=self.act(actor,'reserve-choice',name=name,ask=ref,
                                      basis=pending['basis'],answer='accept')
                    self.assertFalse(accepted['authorizedWork'])
                    self.act('requester','commit','held',ask=ref,basis=self.vote(ref,b))
                    self.assertEqual(self.d.last['reason'],'reserve shortfall')
                else:
                    self.act(actor,'reserve-choice','refused',name=name,ask=ref,
                             basis=pending['basis'],answer='accept')
            solo=self.request('detached'+str(i),{'ink':'full'})
            part=self.offer(solo)
            self.act('requester','commit','held',ask=part,basis=self.s()['asks'][ref]['votes'][self.k('a')]['basis'])
            self.assertEqual(self.balances(),dict(ink=(0,0),time=(1,0)))
        self.assertEqual(list(self.s()['manifest']),['older-0'])

    def test_separate_signed_obligation_can_run_before_or_after_uncovered_request(self):
        for i,first in enumerate([False,True]):
            bad=self.request('tooLarge'+str(i),{'time':'full'},batch=2)
            own=self.request('separate'+str(i),{'ink':'full'})
            if first:
                self.approve(bad,want='held')
            ref=self.approve(own)
            if not first:
                self.approve(bad,want='held')
            self.assertEqual(self.balances(),dict(ink=(3,0),time=(0,0)))
            self.assertEqual(self.s()['manifest'][own['batch'][0]['id']]['ask'],ref)
            self.act('da','release',ask=ref,row=own['batch'][0]['id'])
        self.assertEqual(len(self.claims('time')['open']),2)

    def test_missing_warning_in_isolated_comparison_holds_both_despite_room(self):
        b=self.request('missing',{'ink':'full','time':'full'})
        ref=self.offer(b)
        v=self.vote(ref,b)
        packet=self.packet('requester','commit',ask=ref,basis=v)
        state=self.s()
        send=reserve.notice
        def omit_one(s,person,kind,now,**fields):
            if fields['reserve']!='time' or person!=self.k('b'):
                send(s,person,kind,now,**fields)
        with patch.object(reserve,'notice',omit_one):
            clocks=sample()
            damaged,result,_=decide(state,packet,clocks[0],clocks,None)
        self.assertEqual((result['status'],result['reason']),('held','reserve warning missing'))
        self.assertFalse(damaged['manifest'])
        self.assertTrue(all(x['reserved']==0 for x in damaged['reserves'].values()))
        self.send(packet)
        self.assertEqual(self.balances(),dict(ink=(3,0),time=(2,0)))

    def test_late_dependence_lists_senior_claim_and_blocks_new_debit(self):
        old=self.request('existing',{'ink':'small','time':'small'},delay=15000)
        ref=self.approve(old)
        parked=self.act('a','discover-reserve','parked',line='own',name='paper',depends=['own','north'])
        self.assertEqual(parked['new'],'hold')
        self.assertEqual(self.s()['controls']['own']['priorClaims']['paper'],[ref])
        for who in ('a','b'):
            alerts=self.act(who,'account',since=0,sections=['notices'],order='forward')
            self.assertEqual([v['reserve'] for v in alerts['sections']['notices']
                             if v['kind']=='reserve discovered'],['paper'])
        self.approve(self.request('later',{'ink':'small','time':'small'}),want='held')
        self.assertEqual(self.d.last['reason'],'unclassified reserve')
        self.act('a','reserve-choice','refused',name='paper',ask=ref,basis='guess',answer='accept')
        self.enter(ref,old)
        self.assertEqual(self.balances(),dict(ink=(0,1),time=(0,1)))


class Dissent(Live):
    def configure(self,t):
        t['limits']['period']=240000
        t['roles']['agent'].append(self.k('proposer'))
        t['lines']['north']['attention']=4

    def costed(self,i,who='requester',want='ok'):
        b=self.body('paid'+str(i),path='counter',agent=who,delay=150000,window=230000)
        return self.offer(b,who,want)

    def test_four_keys_share_one_allowance_and_a_fifth_stops_while_requests_wait(self):
        callers=['requester','other','agent','proposer']
        for i,who in enumerate(callers):
            self.costed(i,who)
        for i in range(4,8):
            self.costed(i,callers[i-4],'held')
        before=self.act('da','allowance',line='north')
        self.assertEqual(before['spent'],4)
        self.assertEqual(before['exercisers'],4)
        self.assertEqual({x['by'] for x in before['charges'] if x['deducted']},
                         {self.k(who) for who in callers})
        self.assertEqual(sum(r['state']=='waiting' for r in self.s()['pressure']['north']['waiting']),4)
        signed=self.packet('db','stop',line='north')
        start=perf_counter_ns()
        self.assertEqual(Entrance(self.path).leave(signed)['copies'],2)
        self.assertGreater(perf_counter_ns()-start,0)
        self.act('requester','next-in-line',line='north')
        receipt=self.r.receipt(digest(signed))['body']
        self.assertLess(receipt['seq'],self.d.last['seq'])
        self.assertTrue(receipt['result']['newEffect'])
        self.assertEqual(self.act('da','allowance',line='north')['charges'],before['charges'])
        self.assertTrue(all(r['state']=='concluded by refusal' for r in self.s()['pressure']['north']['waiting']))
        self.assertTrue(all(a['state']=='closed' for a in self.s()['asks'].values()))
        self.assertFalse(self.s()['manifest'])

    def test_one_spender_two_stops_and_only_personal_withdrawals(self):
        for i in range(4):
            self.costed(i)
        self.costed(4,'other','held')
        record=self.act('da','allowance',line='north')
        self.assertEqual(record['spent'],4)
        self.assertEqual(record['exercisers'],1)
        self.assertEqual([x['by'] for x in record['charges'] if x['deducted']],[self.k('requester')]*4)
        self.assertEqual(self.act('other','allowance',line='north')['spent'],0)
        first=self.packet('da','no',line='north')
        self.send(first)
        self.act('db','stop',line='north')
        self.act('db','describe-reopen','refused',line='north',person=self.k('a'))
        self.assertFalse(self.reconsider('da','a','north')['available'])
        self.send(first,'refused')
        self.assertEqual(set(self.s()['no']['north']),{self.k('b')})
        self.assertTrue(self.reconsider('db','b','north')['available'])
        self.assertFalse(self.s()['no']['north'])
        self.assertEqual(self.act('da','allowance',line='north')['spent'],4)
        self.assertEqual(sum(v['kind']=='reopen' for v in self.s()['authority'].values()),2)

    def test_repeated_dissent_has_one_effect_and_separate_processing_cost(self):
        self.act('requester','stop','refused',line='north')
        self.act('da','no','refused',line='north',queue=True)
        receipts=[self.act('da','stop',line='north') for _ in range(21)]
        self.assertTrue(receipts[0]['newEffect'])
        self.assertEqual(sum(x['newEffect'] for x in receipts),1)
        self.assertEqual(sum(x['repeatCost'] for x in receipts),20)
        self.assertEqual(len({x['act'] for x in receipts}),21)
        self.assertEqual(self.act('da','allowance',line='north')['spent'],0)
        self.assertEqual(len(self.s()['no']['north']),1)

    def test_unsigned_proposal_cannot_occupy_the_stop_entrance_or_delay_a_stop(self):
        job=self.body('live',path='online',delay=95000,window=170000)
        existing=self.approve(job,('da','db'))
        b=self.body('unsigned',path='online',delay=95000,window=170000)
        ticket=self.d.keys['requester'].sign('attention',dict(book=self.r.book,caller=self.k('requester'),
            request=digest(b),id='waiting',until=wall()+90000))
        door=Entrance(self.path)
        with self.assertRaises(Invalid):
            door.leave(self.packet('requester','ask',request=b,ticket=ticket))
        stop=self.packet('da','stop',line='north')
        door.leave(stop)
        self.r.reconcile()
        self.assertEqual(self.r.receipt(digest(stop))['body']['entries'],['live-0'])
        self.enter(existing,job,want='refused',atEntry=False)
        self.assertEqual(len(self.s()['tickets']),1)
        later=self.act('requester','ask',request=b,ticket=ticket)
        self.assertEqual(self.s()['asks'][later['ask']]['state'],'closed')
        self.act('requester','ask','refused',request=b,ticket=ticket)
        self.assertEqual([x['kind'] for x in self.s()['entries']],['released'])
