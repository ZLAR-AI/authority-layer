from authority.cadence import next_slot
from authority.codec import digest, encode, wall
from .common import Live, after


class ReportNotices(Live):
    def configure(self,t):
        t['limits']['notice']=2400 if self._testMethodName.startswith('test_declared_report') else 500

    def read(self,who,ref,want='ok',**options):
        return self.act(who,'inspect-report',want,report=ref,**options)

    def decision(self,who,view):
        return self.packet(who,'rely-report',report=view['report'],review=view['review'],
                           shown=view['shown'],purpose='Review the collection.',
                           risk='Activity elsewhere is unknown.')

    def rely(self,who,ref):
        return self.send(self.decision(who,self.read(who,ref)))

    def notices(self,who):
        p=self.packet(who,'change-notices')
        answer=self.r.response(p)['body']
        self.assertEqual(answer['status'],'ok')
        return answer['result']['notices']

    def deliver(self):
        pending=[v for v in self.s()['recalls'].values() if not v['sent'] and v.get('due')]
        self.assertTrue(pending or any(v['sent'] for v in self.s()['recalls'].values()))
        if pending:
            due=max(v['due'] for v in pending)
            after(max(0,due+self.t['limits']['tolerance']+45-wall()))
        self.r.reconcile()

    def test_report_notices_follow_only_the_disputed_interval_and_deduplicate_prior_uses(self):
        start=self.s()['activation']['seq']
        self.act('a','scope')
        end=self.s()['seq']
        def span(at):
            return dict(start=at,end=at,paths=['counter','online'])
        ref=self.act('a','report',line='north',spans=[span(start),span(end)])['report']
        overlap=self.act('b','report',line='north',spans=[span(start)])['report']
        outside=self.act('b','report',line='north',spans=[span(end)])['report']
        elsewhere=self.inspect('own',low=start,high=end)['report']
        first=self.rely('auditor',ref)
        second=self.rely('auditor',ref)
        self.rely('b',overlap)
        self.rely('b',outside)
        self.rely('auditor',elsewhere)
        disclosure=dict(perceived='I noticed an absent entry.',basis='I was present.')
        notice=self.act('custodian','alert-omission',line='north',report=ref,span=0,**disclosure)
        owed=list(self.s()['recalls'].values())
        self.assertEqual(len(owed),2)
        self.assertEqual({(v['reader'],v['address']) for v in owed},
                         {(self.k('auditor'),ref),(self.k('b'),overlap)})
        same=next(v for v in owed if v['address']==ref)
        self.assertEqual(set(same['requests']),{first['retrieval'],second['retrieval']})
        self.assertTrue(all((v['due']-self.s()['activation']['at'])%self.t['limits']['notice']==0
                            for v in owed))
        self.deliver()
        before=self.s()['readings']
        for who,address in [('b',overlap),('auditor',ref)]:
            expected=[dict(statement=address,status='statement contested',targets=['completeness'])]
            self.assertEqual(before[self.k(who)],expected)
            self.assertEqual(self.notices(who),expected)
            for private in (notice['objection'],self.k('custodian'),*disclosure.values()):
                self.assertNotIn(private.encode(),encode(expected))
        self.assertFalse(self.notices('a'))
        self.assertFalse(self.notices('reader'))
        self.assertTrue(self.read('b',outside)['spans'][0]['justified'])
        self.assertTrue(self.read('auditor',elsewhere)['spans'][0]['justified'])
        self.act('custodian','withdraw-dispute',objection=notice['objection'])
        self.deliver()
        for who,address in [('b',overlap),('auditor',ref)]:
            messages=self.notices(who)
            self.assertEqual(len(messages),2)
            self.assertEqual(messages[-1],dict(statement=address,status='state changed',targets=['withdrawal']))
            view=self.read(who,address)
            self.assertEqual(view['objections'][0]['ending'],'withdrawn')
            self.assertFalse(view['spans'][0]['justified'])

    def test_declared_reliance_earns_report_notices_while_examination_and_closed_use_do_not(self):
        ref=self.inspect('north')['report']
        examination=self.read('a',ref,kind='examination')
        self.assertEqual(examination['check'],dict(operation='inspect-report',report=ref))
        self.assertIn('Unrecorded',examination['limit'])
        self.send(self.decision('a',examination),'refused')
        self.read('a',ref)
        self.read('a',ref,'refused',kind='examination',expected=wall()+8000)
        self.read('b',ref,'refused',kind='reliance')
        self.read('reader',ref,'refused',kind='reliance')
        self.read('custodian',ref,'refused',kind='reliance')
        before=self.read('auditor',ref,kind='reliance')
        closed=self.read('da',ref,kind='reliance')
        self.act('a','end-reliance','refused',retrieval=closed['retrieval'])
        self.act('da','end-reliance',retrieval=closed['retrieval'])
        self.send(self.decision('da',closed),'refused')
        self.dispute(ref,line='north',timing='now',targets=['use'])
        self.assertEqual(self.notices('auditor'),[
            dict(statement=ref,status='statement contested',targets=['use'])])
        self.assertFalse(self.notices('a') or self.notices('da') or self.notices('b'))
        self.assertEqual(self.read('a',ref,kind='examination')['objections'][0]['targets'],['use'])
        self.send(self.decision('auditor',before),'held')
        self.assertEqual(len(self.notices('auditor')),1)

    def test_stale_report_attempt_inside_a_protected_delay_delivers_the_warning_once(self):
        ref=self.inspect()['report']
        first=self.rely('auditor',ref)
        stale=self.read('auditor',ref)
        token=self.dispute(ref,timing='on use',targets=['premise'])['objection']
        self.act('a','objection-note',objection=token,note='A private reason.')
        self.assertEqual(self.notices('auditor'),[])
        self.read('auditor',ref,kind='examination')
        self.assertEqual(self.notices('auditor'),[])
        attempt=self.decision('auditor',stale)
        answer=self.r.response(attempt)['body']
        self.assertEqual(answer['status'],'held')
        self.assertFalse(answer['result']['used'])
        self.assertEqual(answer['result']['current'],[dict(disputed=True,targets=['premise'])])
        self.assertNotIn(self.k('a').encode(),encode(answer))
        self.assertNotIn(b'A private reason.',encode(answer))
        self.assertNotIn(digest(attempt),self.s()['proofs'][ref]['uses'])
        self.assertEqual(self.notices('auditor'),[
            dict(statement=ref,status='statement contested',targets=['premise'])])
        second=self.rely('auditor',ref)
        self.assertTrue(second['view']['objections'][0]['disputed'])
        for use in (first,second):
            end=self.act('auditor','end-reliance',retrieval=use['retrieval'])
            self.assertEqual(end['previousUses'],1)
        self.dispute(ref,timing='now',targets=['accounting'])
        self.assertEqual(len(self.notices('auditor')),1)
        self.assertEqual(set(self.read('auditor',ref)['priorUses']),{first['act'],second['act']})

    def test_report_changes_due_together_keep_their_order_and_require_a_current_request(self):
        ref=self.inspect()['report']
        self.rely('a',ref)
        stale=self.read('a',ref)
        old=self.packet('a','change-notices')
        dispute=self.dispute(ref,who='custodian',timing='on use',targets=['use'])
        self.act('custodian','withdraw-dispute',objection=dispute['objection'])
        self.assertFalse(self.notices('a'))
        self.send(self.decision('a',stale),'held')
        self.assertEqual(self.send(old,'held'),{})
        self.assertEqual(self.notices('a'),[
            dict(statement=ref,status='statement contested',targets=['use']),
            dict(statement=ref,status='state changed',targets=['withdrawal'])])

    def test_declared_report_use_bounds_delay_without_opening_the_report(self):
        ref=self.inspect('north')['report']
        for who in ('b','reader','custodian'):
            self.act(who,'expect-reliance','refused',statement=ref)
        self.act('auditor','expect-reliance','refused',statement=ref,expected=wall()-1)
        known=self.act('auditor','expect-reliance',statement=ref,expected=wall()+45000)
        self.assertEqual(set(known),{'record'})
        self.assertFalse(self.s().get('reportReviews'))
        self.dispute(ref,line='north',timing='on use',targets=['accounting'])
        self.assertFalse(self.notices('auditor'))
        beat=self.t['limits']['notice']
        expected=next_slot(self.s(),wall())+2*beat-1
        self.act('auditor','expect-reliance',statement=ref,expected=expected)
        recall=next(iter(self.s()['recalls'].values()))
        self.assertLess(recall['byUse'],expected)
        after(max(0,recall['byUse']+50-wall()))
        self.r.reconcile()
        self.assertLess(next(iter(self.s()['recalls'].values()))['delivered'],expected)
        self.assertEqual(self.notices('auditor'),[
            dict(statement=ref,status='statement contested',targets=['accounting'])])

    def test_an_ended_report_duty_and_a_retired_key_never_redirect_a_notice(self):
        ref=self.inspect()['report']
        self.rely('da',ref)
        other=self.rely('auditor',ref)
        self.dispute(ref,timing='on use',targets=['use'])
        self.act('auditor','end-reliance',retrieval=other['retrieval'])
        self.act('a','report-loss')
        self.replacement()
        self.dispute(ref,timing='now',targets=['completeness'])
        debts=list(self.s()['recalls'].values())
        retired=[v for v in debts if v['reader']==self.k('da')]
        self.assertEqual(len(retired),2)
        self.assertTrue(all(not v['sent'] and v['held']=='u-013' for v in retired))
        self.assertTrue(next(v for v in debts if v['reader']==self.k('auditor'))['ended'])
        self.act('da','change-notices','refused')
        self.act('da','expect-reliance','refused',statement=ref)
        self.rely('auditor',ref)
        for who in ('auditor','fresh','a'):
            self.assertEqual(self.notices(who),[])

    def test_set_rejection_notifies_a_different_report_only_about_shared_completeness(self):
        start=self.s()['activation']['seq']
        frames=[dict(start=start,end=start,paths=['counter','online'])]
        ref=self.act('a','report',line='north',spans=frames)['report']
        other=self.act('b','report',line='north',spans=frames)['report']
        self.rely('auditor',ref)
        self.rely('b',other)
        self.dispute(ref,line='north',timing='now',targets=['attribution'])
        self.assertFalse(self.notices('b'))
        options=['none','incomplete','premise disputed','unsure','leave']
        q=self.act('a','ask-set',report=ref,choices=options)
        self.act('a','answer-set',line='north',question=q['question'],choice='none')
        self.deliver()
        self.assertEqual([v['targets'] for v in self.notices('auditor')],
                         [['attribution'],['set','completeness']])
        self.assertEqual(self.notices('b'),[
            dict(statement=other,status='statement contested',targets=['completeness'])])
        self.assertEqual([v['targets'] for v in self.read('b',other)['objections']],[['completeness']])
