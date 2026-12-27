from authority.codec import digest, wall, encode, Key, Unavailable
from authority.signals import Bell
from authority.record import Entrance, Register
from .common import Live, after


class Evidence(Live):
    def test_dispute_reaches_dependents_not_author_and_requires_a_named_use(self):
        ref=self.fact('same author, subject one')
        second=self.fact('same author, entirely unrelated')
        derived=self.act('supplier','derive',line='own',text='short version',sources=[ref],
                         changedFrom=None,until=wall()+60000)['statement']
        prior=self.act('reader','retrieve',statement=derived,kind='reliance')
        self.act('reader','retrieve',statement=ref,kind='examination')
        b=self.body(premises=[derived])
        a=self.approve(b)
        d=self.dispute(ref)
        self.assertFalse(d['admission'])
        self.assertEqual(d['relying']['pending'][0]['ask'],a)
        self.assertEqual(d['unlinked'],'open')
        self.assertEqual(self.act('reader','change-notices')['notices'],[])
        self.act('reader','use-record','held',retrieval=prior['retrieval'],
                 statement=derived,shown=digest(prior['view']))
        notices=self.act('reader','change-notices')['notices']
        self.assertEqual(len(notices),1)
        self.assertEqual(set(notices[0]),{'statement','status','targets'})
        self.assertNotIn(self.k('a').encode(),encode(notices))
        self.assertEqual(self.act('reader','retrieve',statement=second,kind='reliance')['view']['challenges'],[])
        for kind in ('reliance','examination'):
            self.assertTrue(self.act('reader','retrieve',statement=ref,kind=kind)['view']['challenges'])
        fresh=self.act('reader','retrieve',statement=derived,kind='reliance')
        self.act('reader','use-record',retrieval=fresh['retrieval'],statement=derived,shown=digest(fresh['view']))
        self.enter(a,b,want='held')
        self.assertEqual(self.d.last['reason'],'dispute or retraction requires named reliance')
        current=self.act('a','review-basis',ask=a)
        self.act('da','proceed-on-record',ask=a,view=current['view'])
        self.enter(a,b)
        findings=self.act('a','dependent-acts',line='own',reference='subject one')
        self.assertTrue(findings['statements'][ref]['delivered'])
        self.assertEqual(len(findings['uses']),1)
        self.assertEqual(findings['unlinked'],'open')
        self.act('b','coverage-accepted','refused',line='own',reference='subject one',search=findings['search'])
        self.act('a','coverage-accepted',line='own',reference='subject one',search=findings['search'])
        report=self.inspect()
        self.assertTrue(report['rows'][0]['premises'][0]['challenges'])
        self.assertEqual(report['wholeLocalAccount']['attempts'],2)
        self.assertEqual(report['wholeLocalAccount']['destinationEntries'],1)

    def test_supplier_retraction_holds_before_entry_but_never_erases_a_delivered_row(self):
        ref=self.fact()
        batch=self.body(batch=2,premises=[ref])
        a=self.approve(batch)
        self.enter(a,batch)
        self.act('other','retract','refused',statement=ref)
        old=self.act('da','review-basis',ask=a)
        self.act('supplier','retract',statement=ref)
        self.enter(a,batch,1,want='held')
        self.assertEqual(len(self.s()['entries']),1)
        self.assertTrue(any(n['kind']=='premise retracted' for n in self.s()['notices'][self.k('a')]))
        self.act('a','proceed-on-record','refused',ask=a,view=old['view'])
        new=self.act('da','review-basis',ask=a)
        self.assertTrue(new['statements'][ref]['withdrawn'])
        self.act('a','proceed-on-record',ask=a,view=new['view'])
        self.enter(a,batch,1)
        self.assertEqual(self.s()['entries'][0]['kind'],'fulfilled')
        self.assertTrue(all(r['premises'][0]['withdrawn'] for r in self.inspect()['rows']))

    def test_independent_local_egress_while_receiving_database_missing(self):
        ref=self.fact()
        bell=self.d.bells['a']
        path=self.path.parent/'bell.vault'
        bell.save(path,self.d.pw)
        message=self.packet('custodian','dispute',line='own',subject=ref,targets=['act'],timing='now')
        shelf=self.path/'destination.sqlite'
        shelf.rename(self.path/'offline')
        try:
            slip=Entrance(self.path).leave(message)
            self.assertEqual(slip['entry'],'unconfirmed')
            listener=Bell.load(path,self.d.pw)
            self.assertEqual(listener.listen(self.path,self.r.book),
                             [{'status':'contradiction lodged','address':ref}])
            self.assertEqual(self.d.bells['b'].listen(self.path,self.r.book),[])
            self.assertNotIn(ref.encode(),next((self.path/'signals'/digest(bell.pub)).iterdir()).read_bytes())
        finally:
            (self.path/'offline').rename(shelf)
        self.r.reconcile()
        self.assertTrue(self.r.receipt(digest(message)))
        self.assertEqual(self.r.audit()['inbox'],0)
        self.assertTrue(self.act('a','retrieve',statement=ref,kind='examination')['view']['challenges'])

    def test_span_by_span_zero_struck_old_account_and_a_visible_blank(self):
        s=self.s()
        start=s['activation']['seq']
        spans=[dict(start=start,end=s['seq'],paths=['desk']),
               dict(start=start,end=s['seq'],paths=['south'])]
        report=self.act('a','report',line='own',spans=spans)
        self.assertEqual([v['justified'] for v in report['observations']],[True,False])
        self.assertIn('cannot be established',report['observations'][1]['statement'])
        ref=report['report']
        dispute=self.act('auditor','alert-omission',line='own',report=ref,span=0,
                       perceived='an arrival in that interval',basis='I was handling the collection')
        self.assertEqual(dispute['zero'],'withdrawn')
        self.assertFalse(dispute['decision'])
        current=self.act('a','inspect-report',report=ref)
        self.assertFalse(current['spans'][0]['justified'])
        self.assertEqual(current['original'],report['observations'])
        self.act('a','ask-set','refused',report=ref,choices=['select','unsure','cancel'])
        choices=['none','incomplete','premise disputed','unsure','leave']
        q=self.act('a','ask-set',report=ref,choices=choices)
        self.act('a','answer-set',question=q['question'],choice='leave',line='own')
        q2=self.act('a','ask-set',report=ref,choices=choices)
        self.assertEqual(q2['previousUnanswered'],1)
        self.act('a','answer-set',question=q2['question'],choice='none',line='own')
        b=self.body()
        a=self.approve(b)
        blank=self.act('a','account',sections=['rows','open','candidateAnchors'],since=ref,order='reverse')
        self.assertEqual(blank['openCount'],1)
        self.assertIn('not a live feed',blank['dated'])
        self.assertTrue(blank['completenessDisputes'])
        self.assertEqual(blank['sections']['rows'][0]['state'],'unresolved')
        self.assertTrue(blank['sections']['open'][0]['debt'])
        self.enter(a,b)
        later=self.act('a','account',sections=['rows','candidateAnchors'],since=blank['through'],order='forward')
        self.assertEqual(later['sections']['rows'][0]['state'],'fulfilled')
        self.assertIn('older commitment changed',later['sections']['candidateAnchors'][0]['because'])
        self.assertEqual(blank['sections']['rows'][0]['state'],'unresolved')
        self.act('a','account','held',sections=['rows'],since='never',order='forward')

    def test_retirement_is_personal_and_return_includes_obligations(self):
        result=self.answer(self.case())
        k=result['finding']
        self.act('voice','correct-finding',finding=k)
        self.act('a','retire-presentation',event=k)
        self.assertFalse(any(r['id']==k for r in self.act('a','account-front')['items']))
        self.assertTrue(self.act('a','one-event',event=k)['record']['withdrawn'])
        self.act('b','one-event','refused',event=k)
        self.act('a','report-loss')
        epoch=self.s()['people'][self.k('a')]['epoch']
        opened=self.act('a','begin-return',epoch=epoch,proof=self.device_proof(epoch=epoch),device=self.k('fresh'))
        res=self.returning('a',opened['opening'])
        self.assertTrue(res['account']['candidateAnchors'])
        self.assertEqual(res['account']['findings'][0]['claim'],k)
        self.assertNotIn('offers',res)
        self.assertTrue(self.act('fresh','return-account',sections=['findings'],order='reverse',since=0)['asOf'])

    def test_group_is_an_equation_with_a_maker_and_a_complete_local_trace(self):
        a=self.body('red',path='counter')
        self.enter(self.approve(a,('da','db')),a)
        b=self.body('blue',path='online')
        self.enter(self.approve(b,('da','db')),b)
        report=self.inspect('north')
        self.assertEqual(report['wholeLocalAccount'],{'proposalGroups':1,'occurrences':2,'attempts':2,
                                                       'destinationEntries':2,'unresolved':0})
        record=self.act('a','group-record',line='north')
        eq=record['relations'][0]
        self.assertEqual(eq['maker'],self.r.pins['services'][0])
        self.assertEqual(eq['paths'],['counter','online'])
        dispute=self.act('b','challenge-group',line='north',relation=eq['id'])
        self.assertEqual(dispute['trace']['occurrences'],['red','blue'])
        self.assertIn('blue-0',dispute['trace']['uses'])
        self.assertEqual(len(self.s()['entries']),2)
        self.act('c','group-record','refused',line='north')

    def test_appeal_and_amends_do_not_resolicit_or_reopen(self):
        b=self.body(path='counter')
        a=self.offer(b)
        no=self.act('a','no',line='north')
        before=len(self.s()['notices'][self.k('a')])
        appeal=self.act('b','appeal',line='north',subject=no['act'],targets=['use'],
                        grounds=dict(kind='scope',basis='counter'),sought='examine the mapping')
        self.assertFalse(appeal['referralToHolder'])
        self.assertEqual(len(self.s()['notices'][self.k('a')]),before)
        debt=self.act('requester','offer-amends',line='north',ask=a)['row']
        self.act('requester','receive-amends','refused',row=debt,conditional=True,invitation=False)
        self.assertNotIn(debt,self.s()['done'])
        receipt=self.act('requester','receive-amends',row=debt,conditional=False,invitation=True)
        self.assertTrue(receipt['invitationRemoved'])
        self.assertFalse(receipt['resumed'])
        self.assertEqual(self.s()['no']['north'][self.k('a')],no['act'])
        self.assertEqual(self.s()['entries'][0]['kind'],'fulfilled')
        self.assertEqual(len(self.s()['appeals']),1)
        self.assertEqual(self.r.audit()['promised'],1)

    def test_matching_local_copies_never_become_independent(self):
        for _ in range(2):
            observation=self.act('auditor','compare-copies',line='own')
        self.assertTrue(observation['examinationDue'])
        review=self.act('auditor','test-separation',line='own',action=True,loss=True,input=True,
                        egress=True,tests=['local-files'])
        self.assertFalse(review['corroborated'])
        evidence=self.act('a','independence',line='own')
        self.assertEqual(evidence['weight'],1)
        self.assertFalse(evidence['observation']['supported']['loss'])
