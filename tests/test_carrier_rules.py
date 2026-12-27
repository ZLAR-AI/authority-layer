from copy import deepcopy
from authority.carriage import observation
from authority.codec import digest, encode, wall, verifies
from authority.record import Entrance
from .common import Live, after


class CarrierRules(Live):
    def configure(self,t):
        t['limits']['notice']=90000

    def start(self,**options):
        body=self.body(**{'delay':5800,'window':115000,**options})
        return self.approve(body),body

    def choice(self,a,who='courier',reason='self',**extra):
        v=self.act(who,'carrier-doors',ask=a)
        self.assertIn('step-away',v)
        self.assertIn('stop-objection',v)
        return self.packet(who,'carrier-no',ask=a,shown=digest(v),condition=reason,
                           choice='step-away' if reason=='self' else 'stop-objection',**extra)

    def switch(self,a,who,ref):
        ready=self.act(who,'ready',ask=a)
        self.assertFalse(ready['begun'])
        self.assertEqual(ready['checkpoint'],ref['checkpoint'])
        take=self.act(who,'take-custody',ask=a,checkpoint=ready['checkpoint'])
        self.assertEqual(ready['preview'],take['inherited'])
        self.assertFalse(take['authority'] or take['warranty'])
        self.act(who,'resume-work',ask=a,checkpoint=take['checkpoint'])
        return take

    def carry(self,a,b,who='courier'):
        row=b['batch'][0]
        return self.packet(who,'deliver',ask=a,row=row['id'],content=digest(row))

    def caller(self,a):
        packet=self.packet('requester','show-work',ask=a)
        response=self.r.response(packet)
        self.assertTrue(verifies(response,self.r.pins['services'][0],'caller-reply'))
        body=response['body']
        self.assertEqual(body['request'],digest(packet))
        return {k:v for k,v in body.items() if k!='request'}

    def test_signed_departure_blocks_old_and_premature_succession_packets(self):
        a,b=self.start()
        old=self.carry(a,b)
        ahead=self.carry(a,b,'second')
        early=self.act('da','review-ask',ask=a)['view']
        view=self.act('courier','carrier-doors',ask=a)
        paths=early['inheritance']['cascade']
        self.assertEqual(paths,view['cascade'])
        self.assertEqual([r['carrier'] for r in paths],list(map(self.k,['courier','second','machine'])))
        self.assertEqual([r['kind'] for r in paths],['personal','personal','automatic'])
        self.assertEqual([r['next'] for r in paths],[self.k('second'),self.k('machine'),None])
        self.act('operator','carrier-no','refused',ask=a,choice='step-away',condition='self',shown=digest(view))
        release=self.packet('courier','carrier-no',ask=a,choice='step-away',condition='self',shown=digest(view))
        ref=self.send(release)
        self.assertEqual(ref['disposition'],dict(state='transferred',to=self.k('second'),order=2,
                          instrument='carrier line',authority=False,work=a,charge=0))
        self.send(release,'refused')
        self.act('machine','take-custody','refused',ask=a,checkpoint=ref['checkpoint'])
        self.act('second','take-custody','refused',ask=a,checkpoint=digest(view))
        self.switch(a,'second',ref)
        self.send(old,'refused')
        after(max(0,b['batch'][0]['earliest']+50-wall()))
        self.send(ahead,'held')
        self.assertEqual(self.d.last['reason'],'new carrier must act after resumption')
        self.assertFalse(self.s()['entries'])
        receipt=self.enter(a,b,who='second')
        self.assertEqual(receipt['controller'],self.k('second'))
        self.enter(a,b,who='second',want='refused')
        self.assertEqual(len(self.s()['entries']),1)

    def test_rule_survives_a_second_stop_and_automatic_completion_without_charging_refusers(self):
        a,b=self.start(draws={'ink':'small'})
        before=self.caller(a)
        original=self.s()['asks'][a]['votes'][self.k('a')]['act']
        transfer=self.send(self.choice(a,reason='rule'))
        self.assertEqual(transfer['disposition']['state'],'awaiting authorizer')
        ready=self.act('second','ready',ask=a)
        self.assertIn('challenge the rule',ready['objections'][0]['statement'])
        self.assertNotIn(self.k('courier').encode(),encode(ready['objections']))
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertEqual(self.s()['reserves']['ink']['reserved'],1)
        self.act('second','take-custody','held',ask=a,checkpoint=transfer['checkpoint'])
        self.act('machine','take-custody','refused',ask=a,checkpoint=transfer['checkpoint'])
        self.assertEqual(self.caller(a),before)
        self.act('b','appointment-record','refused',ask=a)
        for purpose in ('aggregate','routing','downtime','performance'):
            self.act('courier','carrier-account','refused',ask=a,purpose=purpose)
            self.act('a','refusal-use','refused',line='own',purpose=purpose)
        self.act('second','carrier-account','refused',ask=a,person=self.k('courier'))
        fresh=self.act('da','review-ask',ask=a)
        shown=dict(fresh['view'],priorObjections=[])
        self.act('da','yes','held',ask=a,review=fresh['review'],shown=digest(shown),
                 until=b['batch'][0]['until'])
        self.assertIn('presentation changed',self.d.last['reason'])
        self.vote(a,b)
        self.switch(a,'second',transfer)
        again=self.send(self.choice(a,'second','instruction'))
        heard=self.act('da','review-ask',ask=a)['view']['priorObjections']
        self.assertEqual([x['condition'] for x in heard],['rule','instruction'])
        self.act('machine','take-custody','held',ask=a,checkpoint=again['checkpoint'])
        self.vote(a,b)
        self.switch(a,'machine',again)
        own=self.act('courier','carrier-account',ask=a)
        self.assertEqual([x['kind'] for x in own['acts']],['stop-objection'])
        receipt=self.enter(a,b,who='machine')
        self.assertEqual(receipt['controller'],self.k('machine'))
        self.assertEqual(receipt['agreement'],self.s()['activation']['proposal'])
        self.assertEqual(receipt['kind'],'automatic')
        self.assertNotIn(original,receipt['authorizedBy'])
        self.assertEqual(self.act('courier','carrier-account',ask=a),own)
        self.assertEqual(self.act('machine','carrier-account',ask=a)['acts'],[])
        self.assertEqual(self.s()['reserves']['ink']['spent'],1)

    def test_path_specific_checks_and_last_retraction_after_second_carrier_objects(self):
        b=self.body(path='counter',delay=9500,window=115000)
        a=self.approve(b,('da','db'))
        sibling=self.body('sibling',path='online',delay=9500,window=115000)
        other=self.approve(sibling,('da','db'))
        self.switch(a,'second',self.send(self.choice(a)))
        signed=self.choice(a,'second','condition')
        change=self.send(signed)
        self.assertTrue(all(not self.s()['asks'][key]['votes'] for key in (a,other)))
        self.enter(other,sibling,want='held',atEntry=False)
        self.assertEqual(self.d.last['reason'],'unresolved conditions')
        ref=digest(signed)
        def recheck(path,fact,want='ok',who='supplier'):
            return self.act(who,'recheck-condition',want,line='north',path=path,fact=fact,objection=ref)
        def proof(path):
            return self.fact(observation('north',path,'fresh-basis',ref),'north')
        recheck('counter',self.fact('Some other observation','north'),'refused')
        left=proof('counter')
        recheck('counter',left,'refused','operator')
        self.assertFalse(recheck('counter',left)['allPaths'])
        recheck('online',left,'refused')
        self.act('supplier','retract',statement=left)
        right=proof('online')
        self.assertFalse(recheck('online',right)['allPaths'])
        left=proof('counter')
        self.assertTrue(recheck('counter',left)['allPaths'])
        self.assertFalse(self.s()['controls']['north']['conditions'])
        for key in (a,other):
            self.assertEqual(self.s()['asks'][key]['conditions'][-1]['references'],
                             {'online':right,'counter':left})
        self.vote(a,b)
        self.vote(a,b,'db')
        self.switch(a,'machine',change)
        pending=self.carry(a,b,'machine')
        self.act('supplier','retract',statement=right)
        self.send(pending,'held')
        self.assertEqual(self.d.last['reason'],'recheck expired')
        self.assertFalse(self.s()['entries'])

    def test_unobservable_condition_deposited_before_destination_holds_without_substitute(self):
        a,b=self.start()
        pending=self.carry(a,b)
        signed=self.choice(a,reason='condition',statement='A separate archive has no prior copy.')
        slip=Entrance(self.path).leave(signed)
        self.assertEqual(slip['copies'],2)
        self.assertEqual(slip['effect'],'unconfirmed')
        self.send(pending,'held')
        ref=digest(signed)
        self.assertEqual(self.r.receipt(ref)['body']['status'],'ok')
        self.assertIsNotNone(self.r.confirmation(ref))
        wrong=self.fact(observation('own','desk','fresh-basis',ref))
        self.act('supplier','recheck-condition','held',line='own',path='desk',objection=ref,fact=wrong)
        self.assertIn('outside',self.d.last['reason'])
        self.assertEqual(self.s()['controls']['own']['conditions'][0]['condition'],
                         signed['body']['data']['statement'])
        self.assertFalse(self.s()['entries'])

    def test_forged_relabel_cannot_interrupt_or_redirect_the_prepared_work(self):
        b=self.body(delay=7200,window=115000)
        a=self.offer(b)
        authority=self.vote(a,b)
        premature=self.carry(a,b)
        after(30)
        committed=self.act('requester','commit',ask=a,basis=authority)
        self.assertLess(premature['body']['at'],committed['at'])
        step=self.act('courier','work-draft',ask=a,draft='local preparation only')
        signed=self.choice(a,reason='rule')
        altered=deepcopy(signed)
        altered['body']['data'].update(choice='step-away',condition='self')
        self.send(altered,'refused')
        self.assertEqual(self.s()['asks'][a]['carrier']['objections'],[])
        after(max(0,b['batch'][0]['earliest']+50-wall()))
        self.send(premature,'held')
        self.assertEqual(self.d.last['reason'],'carry after commitment and current decision')
        self.assertFalse(self.s()['entries'])
        receipt=self.enter(a,b)
        self.assertEqual(receipt['controller'],self.k('courier'))
        acts=self.act('a','appointment-record',ask=a)
        self.assertEqual(acts['controller'][0]['act'],step['step'])
        self.assertEqual([x['event'] for x in acts['controller']],['draft','entered'])
        self.assertEqual(acts['decisions'],[])

    def test_unsigned_checkpoint_preserves_draft_and_later_report_retires_approval(self):
        a,b=self.start()
        step=self.act('courier','work-draft',ask=a,draft='prepared page')
        self.act('operator','unsigned-transfer','refused',ask=a,reason='unreachable')
        self.act('da','unsigned-transfer','refused',ask=a,reason='slow')
        ref=self.act('da','unsigned-transfer',ask=a,reason='unable')
        taken=self.switch(a,'second',ref)
        self.assertFalse(taken['signed'])
        self.assertEqual(taken['releaseReason'],'unable')
        self.assertEqual(taken['inherited']['draft'],'prepared page')
        self.assertIn('cannot be established',taken['inherited']['beyondDesk'])
        previous=self.carry(a,b,'second')
        report=self.packet('operator','report-carrier-effect',ask=a,step=step['step'],
                           observation='A prior copy is reported outside this desk.')
        fact=self.send(report)['report']
        self.send(report,'refused')
        self.assertFalse(fact['verified'])
        self.assertEqual(fact['workedBy'],self.k('courier'))
        self.assertEqual(self.s()['asks'][a]['carrier']['history'][0]['checkpoint'],taken['inherited'])
        self.enter(a,b,who='second',want='held',atEntry=False)
        self.assertEqual(self.act('da','review-ask',ask=a)['view']['statedConditions'][-1],fact)
        self.vote(a,b)
        after(max(0,b['batch'][0]['earliest']+50-wall()))
        self.assertLess(previous['body']['at'],self.s()['asks'][a]['votes'][self.k('a')]['received'])
        self.send(previous,'held')
        self.assertEqual(self.d.last['reason'],'carry after commitment and current decision')
        self.assertFalse(self.s()['entries'])
        self.assertEqual(self.enter(a,b,who='second')['controller'],self.k('second'))

    def test_stale_view_freezes_both_axes_then_clarification_and_withdrawal(self):
        a,b=self.start()
        stale=self.choice(a)
        self.act('courier','work-draft',ask=a,draft='changed after presentation')
        self.assertFalse(self.send(stale)['spendable'])
        current=self.act('courier','carrier-doors',ask=a)
        act=dict(ask=a,choice='stop-objection',condition='rule',shown=digest(current))
        self.act('second','clarify','refused',**act)
        self.act('courier','carrier-no','refused',**act)
        self.act('da','unsigned-transfer','refused',ask=a,reason='unable')
        self.assertEqual(self.act('courier','carrier-account',ask=a)['acts'],[])
        ref=self.act('courier','clarify',**act)
        self.assertEqual([x['name'] for x in self.s()['asks'][a]['carrier']['objections']],
                         ['unnamed','stop-objection'])
        for _ in range(2):
            self.assertFalse(self.act('second','ready',ask=a)['begun'])
            self.act('second','take-custody','held',ask=a,checkpoint=ref['checkpoint'])
        self.act('db','release','refused',ask=a,row='act1-0')
        self.assertEqual(self.act('da','release',ask=a,row='act1-0')['demand'],'retired')
        self.act('second','take-custody','refused',ask=a,checkpoint=ref['checkpoint'])
        self.assertEqual([r['kind'] for r in self.s()['entries']],['released'])

    def test_expiry_allows_naming_only_and_another_line_has_no_inherited_refusals(self):
        a,b=self.start(window=8300)
        v=self.act('courier','carrier-doors',ask=a)
        self.act('courier','carrier-no',ask=a,choice='decline',condition='self',shown=digest(v))
        after(max(0,b['batch'][0]['until']+60-wall()))
        named=self.act('courier','clarify',ask=a,choice='step-away',condition='self',shown=digest(v))
        self.assertEqual(named['demand'],'closed')
        self.assertFalse(self.s()['asks'][a]['carrier']['departure'])
        self.assertEqual([r['kind'] for r in self.s()['entries']],['released'])
        self.act('second','ready','refused',ask=a)
        self.act('da','release','refused',ask=a,row='act1-0')
        fresh=self.offer(self.body('another',path='annex',delay=5200))
        self.assertEqual(self.act('courier','carrier-doors',ask=fresh)['priorActs'],[])
        self.assertFalse(self.act('c','appointment-record',ask=fresh)['decisions'])
        self.act('c','appointment-record','refused',ask=a)
        self.assertEqual(self.act('a','appointment-record',ask=a)['decisions'][0]['kind'],'step-away')

    def test_hesitation_arrest_and_line_exhaustion_leave_a_named_open_demand(self):
        a,b=self.start()
        for event in ('hesitate','arrest'):
            result=self.act('courier','carrier-state',ask=a,event=event)
            self.assertFalse(result['refusal'])
        self.assertFalse(self.s()['asks'][a]['carrier']['departure'])
        self.enter(a,b,want='held',atEntry=False)
        self.assertIn('custody',self.d.last['reason'])
        self.assertFalse(self.act('courier','carrier-account',ask=a)['acts'])
        self.switch(a,'second',self.send(self.choice(a)))
        self.switch(a,'machine',self.send(self.choice(a,'second')))
        last=self.act('machine','carrier-doors',ask=a)
        self.assertFalse(last['nextAvailable'])
        self.assertIn('No substitute',last['step-away'])
        response=self.send(self.choice(a,'machine','rule'))
        self.assertEqual(response['disposition'],dict(state='unassigned',work=a,order=None,to=None,
                         authority=False,instrument='carrier line',charge=0))
        record=self.act('a','appointment-record',ask=a)
        self.assertEqual([x['by'] for x in record['decisions']],list(map(self.k,['courier','second','machine'])))
        self.assertEqual([x['event'] for x in record['controller'][:2]],['hesitate','arrest'])
        self.assertTrue(any(x.get('demand')=='unassigned' and x.get('ask')==a
                            for x in self.s()['notices'][self.k('a')]))
        self.act('operator','appoint','refused',ask=a,carrier=self.k('machine'),ground='succession',premise=None)
        self.assertFalse(self.s()['entries'])
        self.assertEqual(self.s()['asks'][a]['state'],'reserved')

    def test_unlisted_switch_holds_then_only_the_existing_order_can_resume(self):
        a,b=self.start()
        ref=self.send(self.choice(a))
        before=self.act('courier','carrier-account',ask=a)
        self.act('a','change-stoppers','parked',line='own')
        self.act('operator','force-automation','parked',ask=a)
        self.assertEqual(self.d.last['reason'],'u-012')
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.act('machine','take-custody','refused',ask=a,checkpoint=ref['checkpoint'])
        self.act('second','take-custody','held',ask=a,checkpoint=ref['checkpoint'])
        view=self.act('da','review-ask',ask=a)['view']
        change=view['statedConditions'][-1]
        self.assertEqual(change['departure'],'step-away')
        self.assertIn('remove a person',change['consequence'])
        self.assertIsNone(view['lastController'])
        self.vote(a,b)
        self.switch(a,'second',ref)
        self.assertEqual(self.act('courier','carrier-account',ask=a),before)
        self.assertEqual(self.s()['asks'][a]['carrier']['current'],self.k('second'))

    def test_selection_in_either_direction_is_refused_and_the_examiner_owns_the_pattern(self):
        a,b=self.start()
        self.act('courier','declare-conflict',ask=a,basis='a private prior obligation')
        current=self.s()['asks'][a]['votes']
        support=[]
        for office,ground in [('courier','let pass'),('second','avoid scruple'),('machine','likely to refuse')]:
            denial=self.act('operator','appoint','refused',ask=a,carrier=self.k(office),ground=ground,premise=None)
            support.append(denial['act'])
        self.act('operator','appoint','refused',ask=a,carrier=self.k('second'),ground='succession',
                 premise=None,pledge=True)
        self.assertEqual(self.s()['asks'][a]['votes'],current)
        table=self.act('operator','appoint',ask=a,carrier=self.k('courier'),ground='enrolled order',premise=None)
        self.assertFalse(table['decisionBearing'])
        self.assertEqual(self.s()['asks'][a]['votes'],current)
        args=dict(ask=a,kind='appointment pattern',subject=self.k('operator'),support=support,
                  statement='The three attempted appointments sought specific results.')
        self.act('operator','carrier-claim','refused',**args)
        claim=self.act('x0','carrier-claim',**args)
        self.dispute(claim['claim'],targets=['use'])
        self.send(self.choice(a))
        rec=self.act('a','appointment-record',ask=a)
        self.assertEqual([x['accepted'] for x in rec['selection']],[False,False,False,True])
        self.assertEqual(rec['selection'][-1]['agreement'],self.s()['activation']['proposal'])
        self.assertNotIn(b'private prior obligation',encode(rec))
        self.assertEqual(rec['decisions'][0]['by'],self.k('courier'))
        self.assertEqual(rec['claims'][0]['by'],self.k('x0'))
        self.assertEqual(rec['claims'][0]['support'],support)
        self.assertTrue(rec['claims'][0]['disputes'])
        self.assertEqual(self.s()['asks'][a]['carrier']['next'],self.k('second'))

    def test_likelihood_is_disputable_but_only_actual_new_standing_changes_the_set(self):
        a,b=self.start()
        self.switch(a,'second',self.send(self.choice(a)))
        first=self.act('da','review-ask',ask=a)['view']
        ref=self.fact('Additional help may be available.')
        claim=self.act('x0','carrier-claim',ask=a,kind='likely inheritor',subject=self.k('b'),
                       support=[ref],statement='May receive this demand.')
        self.dispute(claim['claim'],targets=['premise'])
        after_claim=self.act('da','review-ask',ask=a)['view']
        for key in ('membership','persons','tier','authority','inheritance'):
            self.assertEqual(first[key],after_claim[key])
        self.assertEqual(after_claim['examinerClaims'][0]['by'],self.k('x0'))
        self.assertTrue(after_claim['examinerClaims'][0]['disputes'])
        self.act('db','review-ask','refused',ask=a)
        self.act('requester','affects',line='own',person=self.k('b'),evidence='now holds an interest')
        self.assertTrue(any(x['kind']=='membership changed' for x in self.s()['notices'][self.k('b')]))
        self.enter(a,b,who='second',want='held',atEntry=False)
        self.assertFalse(self.s()['asks'][a]['votes'])
        after_change=self.act('da','review-ask',ask=a)['view']
        self.assertNotEqual(after_change['membership'],first['membership'])
        self.vote(a,b,'db')
        self.enter(a,b,who='second',want='held',atEntry=False)
        self.assertIn('signature',self.d.last['reason'])
        self.vote(a,b)
        final=self.enter(a,b,who='second')
        self.assertEqual(len(final['authorizedBy']),2)
        self.assertEqual(final['controller'],self.k('second'))

    def test_terminal_holder_stop_retires_without_advancing_pending_succession(self):
        a,b=self.start()
        signed=self.choice(a)
        ref=self.send(signed)
        self.assertFalse(self.act('second','ready',ask=a)['begun'])
        stop=self.act('a','no',line='own')
        self.assertEqual(stop['demand'],'retired')
        self.assertIn('act1',stop['retired'])
        self.send(signed,'refused')
        self.act('second','take-custody','refused',ask=a,checkpoint=ref['checkpoint'])
        self.assertFalse(self.s()['asks'][a]['carrier']['history'])
        self.assertEqual([r['kind'] for r in self.s()['entries']],['released'])


class UnacceptedCarrier(Live):
    active=False

    def test_no_default_heir_or_unaccepted_carrier_is_enrolled(self):
        self.d.enroll(skip=('second',),want='held')
        self.assertIn('accepted duty',self.d.last['reason'])
        self.assertIsNone(self.s()['activation'])
        self.assertIsNone(self.s()['terms'])
        self.act('second','take-custody','refused',ask='absent',checkpoint='none')


class SoleCarrier(Live):
    def configure(self,t):
        t['lines']['own'].update(carriers=[self.k('courier')],machine=[])

    def test_single_enrolled_carrier_has_no_substitute_even_for_an_operator(self):
        b=self.body(delay=6500,window=115000)
        a=self.approve(b)
        view=self.act('courier','carrier-doors',ask=a)
        self.assertFalse(view['nextAvailable'])
        self.assertEqual(len(view['cascade']),1)
        transfer=self.act('courier','carrier-no',ask=a,choice='step-away',condition='self',shown=digest(view))
        self.assertEqual(transfer['demand'],'unassigned')
        self.act('second','ready','refused',ask=a)
        self.act('operator','appoint','refused',ask=a,carrier=self.k('second'),ground='succession',premise=None)
        self.act('operator','force-automation','parked',ask=a)
        self.act('machine','take-custody','refused',ask=a,checkpoint=transfer['checkpoint'])
        self.assertFalse(self.s()['asks'][a]['carrier']['next'])
        self.assertFalse(self.s()['entries'])
