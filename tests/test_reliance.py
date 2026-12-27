from authority.codec import digest, encode, wall
from authority.cadence import next_slot
from authority.duress import evaluation
from .common import Live, after


class Reliance(Live):
    def configure(self,t):
        t['limits']['notice']=2800 if self._testMethodName.startswith('test_a_known_date') else 280
        t['limits']['pair']=30000
        t['roles']['reader'].append(self.k('x0'))
        t['people'][self.k('a')]['read'].append(self.k('x0'))

    def read(self,ref,who='reader',kind='reliance',**options):
        return self.act(who,'retrieve',statement=ref,kind=kind,**options)

    def use(self,page,want='ok',who='reader',view=None):
        return self.act(who,'use-record',want,retrieval=page['retrieval'],statement=page['view']['id'],
                        shown=digest(view or page['view']))

    def derive(self,*refs,who='supplier',text='A summary',want='ok'):
        facts=self.s()['facts']
        end=min(facts[k]['until'] for k in refs)
        return self.act(who,'derive',want,line='own',text=text,until=end,
                        changedFrom=None,sources=list(refs)).get('statement')

    def notices(self,who='reader'):
        return self.act(who,'change-notices')['notices']

    def response(self,ref,kind,who='supplier',want='ok'):
        return self.act(who,'answer-premise',want,statement=ref,answer=kind,
                        detail='my account of the recorded statement',interest='I kept the handling fee.')

    def test_objection_is_complete_and_notes_and_endings_belong_to_the_signer(self):
        ref=self.fact()
        original=self.r.receipt(ref)
        clean=self.read(ref)
        x=self.dispute(ref,targets=['act'])
        self.assertFalse(x['admission'] or x['determination'])
        self.assertEqual(self.r.receipt(ref),original)
        self.assertTrue(self.r.confirmation(x['objection'])['body']['onTime'])
        self.act('b','dispute','refused',line='own',subject=ref,targets=['use'],timing='now')
        self.act('a','dispute','refused',line='own',subject=ref,targets=['admission'],timing='now')
        token=x['objection']
        self.act('custodian','withdraw-dispute','refused',objection=token)
        self.act('a','objection-note',objection=token,note='private note 705')
        self.act('auditor','objection-note','refused',objection=token)
        self.assertEqual(self.act('da','objection-note',objection=token)['notes'],['private note 705'])
        second=self.dispute(ref,targets=['accounting','attribution'])['objection']
        third=self.dispute(ref,targets=['set'])['objection']
        self.act('da','withdraw-dispute',objection=token)
        self.act('a','withdraw-dispute','refused',objection=token)
        current=self.read(ref,kind='examination')
        self.assertNotIn(b'private note 705',encode(current))
        self.assertEqual([w['targets'] for w in current['view']['challenges']],
                         [['act'],['accounting','attribution'],['set']])
        self.assertEqual([w['disputed'] for w in current['view']['challenges']],[False,True,True])
        self.act('a','withdraw-dispute',objection=second)
        self.act('a','withdraw-dispute',objection=third)
        self.use(clean,'held')
        latest=self.read(ref)
        self.assertEqual([w['ending'] for w in latest['view']['challenges']],['withdrawn']*3)
        self.assertEqual(latest['view']['text'],clean['view']['text'])
        self.use(clean,'held',view=latest['view'])
        self.use(latest)

    def test_one_examination_preserves_the_original_and_cannot_be_spent_or_replayed(self):
        ref=self.fact()
        clean=self.read(ref)
        self.dispute(ref,targets=['use'])
        packet=self.packet('x0','retrieve',kind='examination',statement=ref)
        page=self.send(packet)
        self.send(packet,'refused')
        self.assertEqual(page['kind'],'examination')
        self.assertEqual(page['view']['text'],clean['view']['text'])
        self.assertEqual(page['view']['challenges'][0]['targets'],['use'])
        self.assertEqual(page['check'],dict(operation='retrieve',statement=ref))
        self.assertIn('Unrecorded',page['limit'])
        self.assertGreaterEqual(page['asOf'],clean['asOf'])
        self.use(page,'refused',who='x0')
        self.use(clean,'refused',who='x0')
        self.act('b','retrieve','refused',statement=ref,kind='examination')
        self.assertFalse(self.notices('x0'))
        self.assertFalse(self.notices('stranger'))

    def test_retiring_a_statement_hides_only_the_personal_presentation(self):
        ref=self.fact()
        self.dispute(ref)
        self.act('a','retire-presentation',event=ref)
        for _ in range(2):
            self.assertNotIn(ref,[v['id'] for v in self.act('a','account-front')['items']])
            self.assertTrue(self.act('a','one-event',event=ref)['record']['warning'])
        self.assertTrue(self.read(ref)['view']['challenges'])

    def test_two_generations_inherit_disputes_and_only_live_reliance_gets_one_notice(self):
        root=self.fact('October claim')
        child=self.derive(root)
        summary=self.derive(child,text='Second summary')
        closed=self.read(root,'x0')
        self.act('reader','end-reliance','refused',retrieval=closed['retrieval'])
        self.act('x0','end-reliance',retrieval=closed['retrieval'])
        self.use(closed,'refused','x0')
        first=self.read(summary)
        self.read(summary)
        self.dispute(root,timing='now',targets=['accounting','use'])
        self.assertFalse(self.notices('x0'))
        self.assertEqual(self.notices(),[dict(status='statement contested',statement=summary,
                                               targets=['accounting','use'])])
        self.use(first,'held')
        for ref in (child,summary):
            page=self.read(ref)
            warning=page['view']['challenges'][0]
            self.assertEqual((warning['object'],warning['targets']),(root,['accounting','use']))
            for stripped in ([],[{'link':root}],[{**warning,'hidden':True}]):
                self.use(page,'held',view={**page['view'],'challenges':stripped})
            self.use(page)
        found=self.act('a','dependent-acts',line='own',reference='October')
        self.assertEqual(len(found['uses']),2)
        for record in found['uses']:
            self.assertEqual(record['reader'],self.k('reader'))
            self.assertEqual(record['uses'][0]['view']['challenges'],record['warning'])

    def test_a_challenge_to_the_signature_qualifies_only_that_authorization(self):
        root=self.fact()
        body=self.body(premises=[root],delay=7200)
        ask=self.approve(body)
        signed=self.s()['asks'][ask]['votes'][self.k('a')]['act']
        old=self.r.receipt(signed)
        self.dispute(signed,targets=['premise'])
        self.assertEqual(old,self.r.receipt(signed))
        self.assertFalse(self.read(root)['view']['challenges'])
        self.enter(ask,body,want='held')
        now=self.act('da','review-basis',ask=ask)
        self.assertEqual(now['disputes'][0]['object'],signed)
        self.act('a','proceed-on-record',ask=ask,view=now['view'])
        self.enter(ask,body)
        self.assertEqual(self.inspect()['rows'][0]['challenge'],now['disputes'])

    def test_a_row_dispute_stops_only_its_own_unreviewed_use(self):
        b=self.body(batch=2,delay=8000,window=90000)
        a=self.approve(b)
        before=self.act('a','review-basis',ask=a)
        target=b['batch'][1]['id']
        self.dispute(target,targets=['use'])
        self.enter(a,b,0)
        self.enter(a,b,1,want='held')
        self.act('da','proceed-on-record','refused',ask=a,view=before['view'])
        now=self.act('a','review-basis',ask=a)
        self.assertEqual([w['object'] for w in now['disputes']],[target])
        self.act('da','proceed-on-record',ask=a,view=now['view'])
        self.enter(a,b,1)
        clean=self.act('recipient','read-shelf',row=b['batch'][0]['id'])
        warned=self.act('recipient','read-shelf',row=target)
        self.assertEqual(clean['warnings'],[])
        self.assertEqual(warned['warnings'],now['disputes'])

    def test_a_correction_changes_the_view_and_never_substitutes_for_a_fresh_decision(self):
        ref=self.fact('Original wording')
        page=self.read(ref)
        self.use(page)
        body=self.body(premises=[ref],delay=7200)
        ask=self.approve(body)
        self.act('supplier','retract',statement=ref)
        self.assertEqual(self.notices()[0]['targets'],['retraction'])
        prior=self.act('a','review-basis',ask=ask)
        newer=self.fact('Corrected wording',prior=ref)
        self.response(ref,'confirmed')
        self.act('a','proceed-on-record','refused',view=prior['view'],ask=ask)
        updated=self.act('a','review-basis',ask=ask)
        life=updated['statements'][ref]['life'][ref]
        self.assertEqual([x['kind'] for x in life],['retraction','correction','confirmed'])
        self.assertEqual(life[1]['replacement'],newer)
        self.assertEqual(updated['statements'][ref]['text'],'Original wording')
        self.assertEqual(self.read(newer)['view']['changedFrom'],ref)
        self.enter(ask,body,want='held')
        self.act('da','proceed-on-record',view=updated['view'],ask=ask)
        self.enter(ask,body)
        self.assertEqual(self.inspect()['rows'][0]['original'][0][ref],page['view'])

    def test_signed_series_keeps_the_six_original_bases_and_reopens_coverage_at_seven(self):
        root=self.fact('Emergency notice')
        bodies=[]
        for i in range(6):
            b=self.body('case'+str(i),premises=[root],delay=18000,window=105000)
            b['batch'][0]['text']='Act immediately'
            ask=self.approve(b,who='a')
            bodies.append((ask,b))
            if i>=3:
                self.act('a','release',ask=ask,row=b['batch'][0]['id'])
        self.enter(*bodies[0])
        challenge=self.dispute(root)
        self.assertEqual(challenge['unlinked'],'open')
        self.assertLess(challenge['coverage']['fromSequence'],challenge['coverage']['through'])
        groups=challenge['relying']
        self.assertEqual([len(groups[k]) for k in ('delivered','pending','stopped')],[1,2,3])
        for rows in groups.values():
            for row in rows:
                self.assertEqual(row['warning'][0]['object'],root)
                presentation=row['atSigning'][0]['statements'][root]
                self.assertEqual(presentation['text'],'Emergency notice')
                self.assertEqual(presentation['challenges'],[])
        self.assertEqual(len(self.s()['facts'][root]['objections']),1)
        self.assertEqual(self.s()['notices'][self.k('supplier')][-1]['statement'],root)
        a,b=bodies[1]
        self.act('a','release',ask=a,row=b['batch'][0]['id'])
        a,b=bodies[2]
        now=self.act('a','review-basis',ask=a)
        self.act('a','proceed-on-record',ask=a,view=now['view'])
        self.enter(a,b)
        query=dict(line='own',reference='emergency')
        found=self.act('a','dependent-acts',**query)
        groups=found['statements'][root]
        self.assertEqual([len(groups[k]) for k in ('delivered','pending','stopped')],[2,0,4])
        self.assertEqual(sum(len(r['decisions']) for r in groups['delivered']),1)
        stale=self.act('a','dependent-acts',**query)['search']
        self.act('a','coverage-accepted',search=found['search'],**query)
        self.assertEqual(self.act('a','dependent-acts',**query)['unlinked'],'accepted by the reader')
        seventh=self.offer(self.body('later',premises=[root],delay=3000))
        self.act('a','coverage-accepted','held',search=stale,**query)
        after=self.act('a','dependent-acts',**query)
        self.assertEqual(after['accepted'],[found['search']])
        self.assertEqual(after['unlinked'],'open')
        pending=after['statements'][root]['pending']
        self.assertEqual(pending[0]['ask'],seventh)
        self.assertEqual(pending[0]['warning'][0]['object'],root)
        phrase=self.act('a','dependent-acts',line='own',reference='immediately')
        self.assertEqual(set(phrase['wordMatches']),{k for k,_ in bodies})
        self.assertFalse(phrase['statements'])
        self.assertIn('cannot prove motive',phrase['standard'])

    def test_supplier_answers_are_attributed_and_delivered_effects_stand(self):
        ref=self.fact()
        b=self.body(premises=[ref],delay=7200)
        a=self.approve(b)
        self.enter(a,b)
        old=self.s()['entries']
        self.dispute(ref)
        self.assertFalse(self.read(ref)['view']['life'])
        self.response(ref,'stand by')
        self.assertTrue(self.read(ref)['view']['challenges'])
        self.response(ref,'knowing silence',want='refused')
        self.response(ref,'error known')
        self.response(ref,'knowing silence')
        self.response(ref,'manufacture')
        self.act('supplier','retract',statement=ref)
        self.assertEqual(old,self.s()['entries'])
        life=self.inspect()['rows'][0]['premises'][0]['life'][ref]
        self.assertEqual([r['kind'] for r in life],
                         ['stand by','error known','knowing silence','manufacture','retraction'])
        self.assertTrue(all(r['by']==self.k('supplier') for r in life))
        self.assertEqual(len({r['act'] for r in life}),5)

    def test_false_retraction_is_still_a_hold_and_the_author_ends_the_pending_act(self):
        ref=self.fact()
        b=self.body(premises=[ref],delay=7200)
        a=self.approve(b)
        self.dispute(ref,who='custodian')
        now=self.act('a','review-basis',ask=a)
        self.act('a','proceed-on-record',view=now['view'],ask=a)
        delivery=self.packet('courier','deliver',ask=a,row=b['batch'][0]['id'],content=digest(b['batch'][0]))
        self.act('supplier','retract',statement=ref)
        self.response(ref,'false retraction')
        after(max(0,b['batch'][0]['earliest']+30-wall()))
        self.send(delivery,'held')
        self.assertEqual(self.d.last['reason'],'dispute or retraction requires named reliance')
        self.act('a','release',ask=a,row=b['batch'][0]['id'])
        self.assertEqual(self.s()['entries'][0]['kind'],'released')

    def test_coerced_retraction_has_a_correction_record_and_no_replay(self):
        ref=self.fact()
        b=self.body(premises=[ref],delay=7200)
        a=self.approve(b)
        target=self.act('supplier','retract',statement=ref)['act']
        self.act('supplier','claim',act=target,words='The withdrawal was forced.')
        v=self.act('x0','examination',act=target)
        items=[self.act('x'+str(i),'submit-evidence',act=target,kind=kind,
                    record='signed local observation '+kind,basis=digest(v['preserved'][-1]))['evidence']
               for i,kind in enumerate(self.t['criteria']['proven'])]
        v=self.act('x0','examination',act=target)
        packet=evaluation(self.r.book,v['case'],v['edition'],v['record'],'conclude-claim','proven',
                          'compared all signed exhibits and changes',items)
        peer=self.d.keys['x1'].sign('joint-examination',packet)
        self.act('x0','conclude-claim',act=target,packet=packet,second=peer)
        self.assertEqual(self.s()['corrections'][-1]['act'],target)
        self.assertEqual(self.s()['facts'][ref]['retracted'],target)
        self.enter(a,b,want='held')
        self.assertFalse(self.s()['entries'])

    def test_retired_device_cannot_receive_or_use_the_outstanding_reliance(self):
        ref=self.fact()
        page=self.read(ref,'da')
        self.act('a','report-loss')
        self.replacement()
        self.dispute(ref,timing='now')
        debts=list(self.s()['recalls'].values())
        self.assertEqual(len(debts),1)
        self.assertFalse(debts[0]['sent'])
        self.assertEqual(debts[0]['held'],'u-013')
        self.act('da','change-notices','refused')
        self.act('da','retrieve','refused',statement=ref,kind='reliance')
        self.use(page,'refused','da')
        self.use(page,'refused','fresh')
        self.assertFalse(self.notices('fresh'))

    def test_known_reader_without_a_copy_and_an_early_attempt_receive_minimum_notice(self):
        ref=self.fact()
        known=self.act('reader','expect-reliance',statement=ref)
        self.assertNotIn('view',known)
        self.dispute(ref,timing='now',targets=['accounting'])
        self.assertFalse(self.notices('x0'))
        self.assertEqual(self.notices(),[dict(status='statement contested',targets=['accounting'],statement=ref)])
        old=self.read(ref)
        self.dispute(ref,targets=['use'])
        self.assertEqual(len(self.notices()),1)
        self.use(old,'held')
        self.assertEqual(len(self.notices()),2)
        self.assertEqual(self.notices()[1],dict(status='statement contested',targets=['use'],statement=ref))
        self.use(self.read(ref))
        self.assertEqual(len(self.notices()),2)
        replacement=self.fact('Corrected account',prior=ref)
        self.use(self.read(ref),'held')
        self.use(self.read(replacement))

    def test_a_known_date_bounds_delay_and_the_undated_reader_waits_for_use(self):
        ref=self.fact()
        self.read(ref,expected=wall()+45000)
        page=self.read(ref,'x0')
        self.dispute(ref,targets=['use'])
        self.assertFalse(self.notices())
        self.assertFalse(self.notices('x0'))
        beat=self.t['limits']['notice']
        expected=next_slot(self.s(),wall())+2*beat-1
        self.act('reader','expect-reliance',statement=ref,expected=expected)
        after(max(0,expected-beat+45-wall()))
        self.r.reconcile()
        timed=next(v for v in self.s()['recalls'].values() if v['reader']==self.k('reader'))
        self.assertLess(timed['delivered'],expected)
        self.assertEqual(len(self.notices()),1)
        self.assertFalse(self.notices('x0'))
        self.use(page,'held','x0')
        self.assertEqual(len(self.notices('x0')),1)

    def test_correction_expiry_withdrawal_and_challenge_keep_the_same_notice_fields(self):
        ref=self.act('supplier','supply',line='own',text='Short window',until=wall()+4800,
                     changedFrom=None,sources=[])['statement']
        page=self.read(ref)
        token=self.dispute(ref,timing='rhythm')['objection']
        self.act('a','withdraw-dispute',objection=token)
        self.fact('Replacement',prior=ref)
        s=self.s()
        self.assertEqual(len([x for x in s['recalls'].values() if x['kind']!=['expiry']]),3)
        for row in s['recalls'].values():
            self.assertEqual((row['due']-s['activation']['at'])%self.t['limits']['notice'],0)
        after(max(0,page['view']['until']+40-wall()))
        self.r.reconcile()
        s=self.s()
        after(max(0,next_slot(s,wall())+40-wall()))
        self.r.reconcile()
        box=self.notices()
        self.assertEqual(len(box),4)
        self.assertEqual({x['targets'][0] for x in box},{'premise','withdrawal','correction','expiry'})
        self.assertTrue(all(set(x)=={'targets','statement','status'} for x in box))
        self.use(page,'held')

    def test_omission_and_interest_follow_exact_edges_without_changing_the_other_statements(self):
        refs=[self.fact(month+' returns recorded') for month in ('May','June','July')]
        other=[self.fact('Unrelated one'),self.fact('Unrelated two')]
        before=encode([self.read(k)['view'] for k in other])
        dependent=self.derive(refs[0])
        for ref in refs:
            token=self.dispute(ref,targets=['completeness'])['objection']
            self.act('a','omission-shape',objection=token,gap='One return is missing.')
            self.response(ref,'supplement','reader','refused')
            self.response(ref,'supplement')
        page=self.read(dependent)['view']
        self.assertEqual(page['challenges'][0]['gap'],'One return is missing.')
        self.assertEqual(page['life'][refs[0]][0]['interest'],'I kept the handling fee.')
        self.assertEqual(self.read(refs[0])['view']['text'],'May returns recorded')
        self.derive(*[refs[0]]*3,who='x0',want='refused')
        claim=self.derive(*refs,who='x0',text='Three statements have a contested omission.')
        self.dispute(claim,targets=['use'])
        child=self.derive(claim)
        self.assertEqual(self.read(claim)['view']['supplier'],self.k('x0'))
        self.assertEqual(len(self.read(child)['view']['challenges']),4)
        self.assertTrue(all(len(self.read(ref)['view']['challenges'])==1 for ref in refs))
        result=self.act('reader','challenged-statements',line='own',supplier=self.k('supplier'))
        self.assertEqual({r['id'] for r in result['statements']},set(refs))
        self.assertEqual(set(result),{'asOf','statements'})
        self.assertEqual(encode([self.read(k)['view'] for k in other]),before)


class InstitutionalWithdrawal(Live):
    def configure(self,t):
        t['roles']['supplier'].append(self.k('successor'))
        t['lines']['own']['institutional']={self.k('supplier'):self.k('successor')}

    def test_an_enrolled_successor_retracts_on_one_line_and_silence_ends_with_expiry(self):
        ref=self.fact()
        other=self.fact(line='north')
        self.act('successor','retract','refused',statement=other)
        b=self.body(premises=[ref],delay=8000,window=14000)
        a=self.approve(b)
        self.act('successor','retract',statement=ref)
        self.assertEqual(self.s()['facts'][ref]['life'][0]['by'],self.k('successor'))
        self.assertFalse(self.s()['facts'][other]['retracted'])
        self.enter(a,b,want='held')
        after(max(0,b['batch'][0]['until']+30-wall()))
        self.r.reconcile()
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        self.assertEqual(self.s()['entries'][0]['why'],'expired at receiver')
        self.assertEqual(self.s()['asks'][a]['state'],'closed')
