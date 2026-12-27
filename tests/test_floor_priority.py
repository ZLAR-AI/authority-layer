from .test_reserve_rules import Draws


class Floor(Draws):
    def configure(self,t):
        for agreement in t['reserves'].values():
            agreement.update(size=10,floor=4,costs=dict(full=7,small=5,three=3,two=2,one=1),
                           degrade=['small','three','two','one'],
                           protect={self.k('a'):'warn',self.k('b'):'preserve'})

    def rows(self,name='ink'):
        return {x['claim']:x for x in self.claims(name)['open']}

    def choose(self,row,want='ok',name='ink',answer='accept'):
        return self.act('a' if name=='ink' else 'b','reserve-choice',want,name=name,
                        ask=row['claim'],basis=row['basis'],answer=answer)

    def commit(self,ref,b,want='ok'):
        self.act('requester','commit',want,ask=ref,basis=self.sign(ref,b))

    def test_a_later_line_cannot_spend_the_earlier_lines_floor_in_either_arrival_order(self):
        for name in ('ink','time'):
            low=self.request('low'+name,{name:'small'})
            high=self.request('high'+name,{name:'small'},'counter')
            if name=='ink':
                later=self.offer(low)
                old=self.sign(later,low)
                earlier=self.offer(high)
                self.act('requester','commit','held',ask=later,basis=old)
                self.assertEqual(self.d.last['reason'],'reserve changed')
            else:
                earlier=self.offer(high)
                later=self.offer(low)
            rows=self.rows(name)
            self.assertEqual((rows[later]['after'],rows[earlier]['after']),(5,5))
            self.assertEqual(rows[later]['decision'],'higher priority pending')
            self.assertEqual(rows[earlier]['decision'],'fits')
            self.choose(rows[later],'refused',name)
            self.commit(later,low,'held')
            self.assertEqual(self.balances()[name],(0,0))
            self.commit(earlier,high)
            self.assertEqual(self.balances()[name],(5,0))
            blocked=self.rows(name)[later]
            self.assertEqual(blocked['decision'],'an affected agreement protects this floor')
            self.choose(blocked,'refused',name)

    def test_only_the_owner_can_choose_between_two_individually_covered_draws(self):
        first=self.request('first',{'ink':'small'})
        second=self.request('second',{'ink':'small'})
        a,b=self.offer(first),self.offer(second)
        rows=self.rows()
        for ref in (a,b):
            self.assertEqual(rows[ref]['decision'],'owner decision needed')
        self.commit(a,first,'held')
        old=self.sign(b,second)
        self.assertFalse(self.choose(rows[b])['authorizedWork'])
        self.assertEqual(self.rows()[a]['decision'],'another claim was chosen')
        self.choose(rows[a],'refused')
        self.act('requester','commit','held',ask=b,basis=old)
        self.assertEqual(self.d.last['reason'],'reserve changed')
        self.assertFalse(self.s()['manifest'])
        self.commit(b,second)
        self.assertEqual(set(self.s()['manifest']),{'second-0'})
        self.assertEqual(self.balances()['ink'],(5,0))
        self.choose(self.rows()[a],'refused')

    def test_exactly_reaching_the_floor_is_allowed_and_an_impossible_high_draw_has_no_veto(self):
        impossible=self.offer(self.request('impossible',{'ink':'full'},'online'))
        high=self.request('covered',{'ink':'three'},'counter')
        low=self.request('batch',{'ink':'one'},batch=3)
        earlier,later=self.offer(high),self.offer(low)
        rows=self.rows()
        self.assertEqual(rows[impossible]['decision'],'an affected agreement protects this floor')
        self.assertEqual(rows[later]['requested'],3)
        self.assertTrue(rows[earlier]['fits'] and rows[later]['fits'])
        self.commit(later,low)
        self.commit(earlier,high)
        self.assertEqual(self.balances()['ink'],(6,0))

    def test_an_election_due_only_to_an_earlier_draw_waits_for_its_actual_debit(self):
        high=self.request('firstline',{'ink':'three'},'counter')
        earlier=self.offer(high)
        a=self.offer(self.request('one',{'ink':'two'}))
        b=self.offer(self.request('two',{'ink':'two'}))
        before=self.rows()
        for ref in (a,b):
            self.assertEqual(before[ref]['decision'],'higher priority pending')
            self.choose(before[ref],'refused')
        self.commit(earlier,high)
        after=self.rows()
        self.assertEqual({after[k]['decision'] for k in (a,b)},{'owner decision needed'})
        self.choose(before[b],'refused')
        self.choose(after[b])
        self.assertEqual(self.rows()[a]['decision'],'another claim was chosen')

    def test_a_draw_without_recall_time_stays_visible_but_cannot_starve_a_later_line(self):
        from .common import after
        from authority.codec import wall
        low=self.request('unblocked',{'ink':'small'})
        high=self.request('ended',{'ink':'small'},'counter',delay=2400)
        earlier=self.offer(high)
        later=self.offer(low)
        first=self.rows()
        self.assertEqual(first[later]['decision'],'higher priority pending')
        stale=self.sign(later,low)
        after(max(0,high['batch'][0]['earliest']+30-wall()))
        rows=self.rows()
        self.assertEqual(rows[earlier]['decision'],'recall budget elapsed')
        self.assertFalse(rows[earlier]['fits'])
        self.assertEqual(rows[later]['decision'],'fits')
        self.assertNotEqual(rows[later]['basis'],first[later]['basis'])
        self.act('requester','commit','held',ask=later,basis=stale)
        self.assertEqual(self.d.last['reason'],'reserve changed')
        self.choose(rows[earlier],'refused')
        self.commit(later,low)
        self.assertEqual(set(self.s()['manifest']),{'unblocked-0'})
        self.assertEqual(self.balances()['ink'],(5,0))
        self.assertEqual(self.rows()[earlier]['decision'],'recall budget elapsed')
        self.assertTrue(any('recall' in notice['next'] for notice in self.alerts('b')))


class DifferentTerms(Draws):
    def configure(self,t):
        for name,term in [('ink','preserve'),('time','ask')]:
            t['reserves'][name].update(size=10,floor=4,costs=dict(full=7,small=5,one=1),
                degrade=['small','one'],protect={self.k('a'):'warn',self.k('b'):term},
                exceptions={self.k('b'):['own']})

    def test_later_exception_does_not_borrow_or_spend_the_earlier_lines_coverage(self):
        draws={'ink':'small','time':'small'}
        low=self.request('exception',draws)
        high=self.request('regular',draws,'counter')
        later,earlier=self.offer(low),self.offer(high)
        for name in draws:
            rows={x['claim']:x for x in self.claims(name)['open']}
            self.assertEqual(rows[later]['decision'],'higher priority pending')
            self.assertEqual(rows[earlier]['decision'],'fits')
        self.act('requester','commit','held',ask=later,basis=self.sign(later,low))
        self.assertEqual(self.balances(),dict(ink=(0,0),time=(0,0)))
        self.act('requester','commit',ask=earlier,basis=self.sign(earlier,high))
        for name in draws:
            row,=self.claims(name)['open']
            self.assertEqual((row['decision'],row['after']),('fits',0))
        self.act('requester','commit',ask=later,basis=self.sign(later,low))
        self.assertEqual(self.balances(),dict(ink=(10,0),time=(10,0)))
        self.assertEqual({x['reserve'] for x in self.alerts('b') if x['remaining']==0},set(draws))

    def test_two_warn_only_peers_can_use_the_whole_reserve(self):
        a=self.request('warnone',{'ink':'small'})
        b=self.request('warntwo',{'ink':'small'})
        first,second=self.offer(a),self.offer(b)
        self.assertEqual([x['decision'] for x in self.claims()['open']],['fits','fits'])
        for ref,body in [(second,b),(first,a)]:
            self.act('requester','commit',ask=ref,basis=self.sign(ref,body))
        self.assertEqual(self.claims()['reserved'],10)

    def test_a_lower_claim_cannot_change_a_higher_owners_live_shortfall(self):
        high=self.request('choice',{'time':'full'},'counter')
        low=self.request('later',{'time':'one'})
        earlier,later=self.offer(high),self.offer(low)
        rows={x['claim']:x for x in self.claims('time')['open']}
        self.assertEqual(rows[earlier]['decision'],'owner decision needed')
        self.assertEqual(rows[later]['decision'],'higher priority pending')
        self.act('b','reserve-choice',name='time',ask=earlier,basis=rows[earlier]['basis'],answer='accept')
        self.act('requester','commit','held',ask=later,basis=self.sign(later,low))
        self.act('requester','commit',ask=earlier,basis=self.sign(earlier,high))
        self.act('requester','commit',ask=later,basis=self.sign(later,low))
        self.assertEqual(self.claims('time')['reserved'],8)
