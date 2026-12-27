from authority.codec import digest, wall, encode
from .common import Live, after


class Carriers(Live):
    def decline(self,a,name='courier',kind='step-away',condition='self'):
        choices=self.act(name,'carrier-doors',ask=a)
        self.assertIn('step-away',choices)
        self.assertIn('stop-objection',choices)
        return self.act(name,'carrier-no',ask=a,choice=kind,condition=condition,shown=digest(choices))

    def test_two_transfers_no_implicit_resume_and_automatic_attribution(self):
        b=self.body(batch=2)
        a=self.approve(b)
        self.enter(a,b)
        self.act('courier','work-draft',ask=a,draft='state after the first local entry')
        transfer=self.decline(a)
        self.act('machine','take-custody','refused',ask=a,checkpoint=transfer['checkpoint'])
        self.act('second','take-custody','refused',ask=a,checkpoint='different')
        take=self.act('second','take-custody',ask=a,checkpoint=transfer['checkpoint'])
        self.assertIn('act1-0',take['inherited']['entered'])
        self.assertIn('first local entry',take['inherited']['draft'])
        self.enter(a,b,1,'second','held')
        self.act('second','resume-work',ask=a,checkpoint=take['checkpoint'])
        next_one=self.decline(a,'second')
        get=self.act('machine','take-custody',ask=a,checkpoint=next_one['checkpoint'])
        self.act('machine','resume-work',ask=a,checkpoint=get['checkpoint'])
        receipt=self.enter(a,b,1,'machine')
        self.assertEqual(receipt['kind'],'automatic')
        self.assertEqual(receipt['controller'],self.k('machine'))
        self.assertEqual([e['controller'] for e in self.s()['entries']],[self.k('courier'),self.k('machine')])
        self.assertEqual([e['kind'] for e in self.s()['actions']],['attempt','step-away','attempt','step-away','attempt'])
        self.act('requester','refusal-use','refused',line='own',purpose='aggregate delays')

    def test_objection_suspends_spending_until_fresh_authorizer_hearing(self):
        b=self.body()
        a=self.approve(b)
        earlier=self.s()['asks'][a]['votes'][self.k('a')]['act']
        transfer=self.decline(a,kind='stop-objection',condition='rule')
        self.assertFalse(self.act('second','ready',ask=a)['begun'])
        self.act('second','take-custody','held',ask=a,checkpoint=transfer['checkpoint'])
        self.act('second','resume-work','refused',ask=a,checkpoint=transfer['checkpoint'])
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.vote(a,b)
        take=self.act('second','take-custody',ask=a,checkpoint=transfer['checkpoint'])
        self.assertEqual(take['inherited']['objections'][0]['condition'],'rule')
        self.act('second','resume-work',ask=a,checkpoint=take['checkpoint'])
        payment=self.enter(a,b,who='second')
        self.assertNotIn(earlier,payment['authorizedBy'])
        self.assertEqual([e['kind'] for e in self.s()['actions']],['stop-objection','attempt'])

    def test_unnamed_refusal_and_service_cannot_change_agreement(self):
        b=self.body()
        a=self.approve(b)
        view=self.act('courier','carrier-doors',ask=a)
        self.act('courier','carrier-no',ask=a,choice='decline',condition='self',shown=digest(view))
        self.enter(a,b,want='held',atEntry=False)
        self.assertEqual([e['kind'] for e in self.s()['actions']],['attempt'])
        self.act('other','clarify','refused',ask=a,choice='step-away',condition='self',shown=digest(view))
        tr=self.act('courier','clarify',ask=a,choice='step-away',condition='self',shown=digest(view))
        self.act('operator','force-automation','parked',ask=a)
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.act('machine','take-custody','refused',ask=a,checkpoint=tr['checkpoint'])
        self.assertTrue(self.s()['asks'][a]['carrier']['objections'])
        self.assertEqual(self.s()['actions'][-1]['kind'],'step-away')

    def test_delayed_objection_after_unsigned_transfer_charges_service(self):
        b=self.body()
        a=self.approve(b)
        view=self.act('courier','carrier-doors',ask=a)
        signed=self.packet('courier','carrier-no',ask=a,choice='stop-objection',condition='rule',shown=digest(view))
        after(25)
        tr=self.act('da','unsigned-transfer',ask=a,reason='unreachable')
        self.assertFalse(tr['signed'])
        get=self.act('second','take-custody',ask=a,checkpoint=tr['checkpoint'])
        self.act('second','resume-work',ask=a,checkpoint=get['checkpoint'])
        self.send(signed)
        self.enter(a,b,who='second',want='held')
        self.assertEqual(self.s()['corrections'][0]['cost'],'service')
        self.assertFalse(self.s()['entries'])


class Reserve(Live):
    def configure(self,t):
        for x in t['reserves'].values():
            x.update(size=4,floor=2)

    def test_joint_shortfall_needs_each_owner_not_one_of_two(self):
        b=self.body(delay=4100,draws={'ink':'full','time':'full'})
        a=self.offer(b)
        v=self.act('da','review-ask',ask=a)
        for val in v['view']['reserves'].values():
            self.assertEqual(val['after'],1)
            self.assertEqual(val['decision'],'owner decision needed')
        self.vote(a,b)
        state=self.s()
        self.act('requester','commit','held',ask=a,basis=v['view']['authority'])
        self.assertEqual(self.d.last['reason'],'reserve shortfall')
        self.assertFalse(self.s()['manifest'])
        for name,owner in [('ink','a'),('time','b')]:
            entry=self.act(owner,'reserve-account',name=name)['open'][0]
            self.act('c','reserve-choice','refused',name=name,ask=a,basis=entry['basis'],answer='accept')
            self.act(owner,'reserve-choice',name=name,ask=a,basis=entry['basis'],answer='accept')
            if name=='ink':
                self.vote(a,b)
                self.act('requester','commit','held',ask=a,basis=v['view']['authority'])
        auth=self.vote(a,b)
        self.act('requester','commit',ask=a,basis=auth)
        self.assertEqual(self.act('a','reserve-account',name='ink')['reserved'],3)
        self.act('a','release',ask=a,row='act1-0')
        self.assertEqual(self.act('a','reserve-account',name='ink')['reserved'],0)
        self.assertEqual(self.act('b','reserve-account',name='time')['spent'],0)
        self.assertEqual(state['notices'][self.k('c')],[])

    def test_unknown_dependency_holds_only_new_draws_no_live_terms(self):
        b=self.body(draws={'ink':'small'})
        a=self.approve(b)
        self.act('a','discover-reserve','parked',line='own',name='paper',depends=['own','north'])
        self.enter(a,b)
        new=self.body('again',draws={'ink':'small'})
        self.approve(new,want='held')
        self.assertEqual(self.d.last['reason'],'unclassified reserve')
        self.assertEqual(self.s()['reserves']['ink']['spent'],1)
        self.assertEqual(self.r.audit()['localEntries'],1)
        self.assertFalse(self.s()['notices'][self.k('c')])


class Pressure(Live):
    def configure(self,t):
        t['people'][self.k('c')]['pressure']=True

    def test_chosen_bounded_receipt_one_key_no_proxy(self):
        b=self.body()
        a=self.offer(b)
        self.act('requester','receive-pressure','refused',mandate='guessed',ask=a)
        self.act('a','pressure-terms','refused',line='own',sources=[self.k('requester')],volume=2,until=wall()+28000)
        m=self.act('c','pressure-terms',line='own',sources=[self.k('requester')],volume=1,
                   until=wall()+60000)['mandate']
        after(65)
        self.assertFalse(self.act('requester','receive-pressure',mandate=m,ask=a)['permission'])
        self.act('c','review-ask','refused',ask=a)
        self.act('other','receive-pressure','refused',mandate=m,ask=a)
        self.act('requester','receive-pressure','refused',mandate=m,ask=self.offer(self.body('two')))
        self.assertEqual(self.act('dc','end-pressure',mandate=m)['fee'],0)
        self.assertEqual(len(self.s()['interests'][m]['traffic']),1)
