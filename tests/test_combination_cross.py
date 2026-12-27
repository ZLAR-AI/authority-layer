from authority.codec import encode, wall
from authority.standing import CROSSING, DOMAIN
from .common import after
from .test_grant_limits import GrantHelpers
from .test_standing import earlier


class Crossing(GrantHelpers):
    def configure(self,t):
        super().configure(t)
        self.add(t,'heldTwice')
        self.add(t,'outside','c','other',line='east')
        self.add(t,'left','c',line='east')
        self.add(t,'last','b',line='north',units=3)

    def test_held_grantor_gets_one_crossing_for_both_grants_but_no_extra_power(self):
        self.join('one')
        self.join('heldTwice')
        self.act('da','stop',line='own')
        self.join('outside','c')
        self.join('left','c')
        self.act('dc','withdraw-grant',grant='left')
        self.assertEqual(self.join('two','b')['after'],2)
        review,data=self.view('last','b')
        view=review['view']
        self.assertEqual((view['existing']['weight'],view['delta'],view['after']),(2,3,5))
        self.assertTrue(view['decisive'])
        self.assertEqual(view['tier'],'critical')
        self.assertFalse(self.inbox('a'))
        self.confirm(review,data,'b')
        self.act('b','participate',**data)
        panel=self.caller('requester','combination')
        event=panel['history'][-1]
        self.assertEqual((event['event'],event['earlier'],event['nowWeight']),('decisive',2,5))
        self.assertEqual(panel['totals']['weight'],5)
        self.assertFalse(self.s()['seats'])
        self.assertFalse(self.inbox('c'))
        self.assertFalse(self.caller('other','combination')['totals']['decisive'])
        a=self.caller('da','declared-authority')
        b=self.caller('db','declared-authority')
        self.assertEqual(a['notices'],b['notices'])
        self.assertEqual(len(a['notices']),1)
        letter=a['notices'][0]
        self.assertEqual((letter['kind'],letter['scope'],letter['reference']),
                         (CROSSING,DOMAIN,event['reference']))
        self.assertEqual(letter['choice'],'withdraw your grant')
        for who in 'abc':
            self.assertNotIn(self.k(who).encode(),encode([letter,panel,view]))
        for name in ('one','heldTwice'):
            row=next(r for r in a['rows'] if r['ref']=='own/grant/'+name)
            self.assertEqual((row['status'],row['notices']),('held',[event['reference']]))
        self.assertTrue(a['check']['matchedWithinManifest'])
        held=next(r for r in a['rows'] if r['ref']=='own/grant/one')
        self.dispute(held['participation'],targets=['accounting'])
        self.assertEqual(self.caller('db','declared-authority')['notices'],[dict(letter,disputed=True)])
        self.assertEqual(self.caller('requester','combination')['history'][-1],dict(event,disputed=True))
        self.act('requester','exercise-index','held',ids=['one','last'],index='blocked',signatures={})
        result=self.caller('da','withdraw-grant',grant='heldTwice')
        self.assertEqual((result['cost'],result['totals']['weight']),(0,5))
        self.act('requester','exercise-index',ids=['two','last'],index='carried',signatures={})
        self.assertEqual(self.s()['seats']['carried']['units'],5)
        self.assertEqual(len(self.inbox('a')),1)

    def test_stop_changes_marginal_and_reopening_crosses_before_exercise(self):
        self.join('one')
        self.join('two','b')
        before,data=self.view('three','c')
        self.assertTrue(before['view']['decisive'])
        self.confirm(before,data,'c')
        self.act('da','stop',line='own')
        self.act('c','participate','held',**data)
        self.assertEqual(self.d.last['reason'],'combination changed')
        now=self.join('three','c')
        self.assertEqual((now['existing']['weight'],now['delta'],now['after']),(2,1,3))
        self.assertFalse(now['decisive'])
        self.assertFalse(self.inbox('c'))
        self.reconsider()
        panel=self.caller('requester','combination')
        event=panel['history'][-1]
        self.assertEqual((event['event'],event['earlier'],event['nowWeight']),('decisive',3,5))
        for who in 'abc':
            self.assertEqual([x['reference'] for x in self.inbox(who)],[event['reference']])
        ids=['one','two','three']
        self.act('requester','exercise-index',ids=ids,index='first',signatures={})
        pending=self.packet('requester','exercise-index',ids=ids,index='later',signatures={})
        self.assertEqual(self.caller('db','withdraw-grant',grant='two')['totals']['weight'],3)
        self.send(pending,'held')
        self.assertEqual(self.caller('requester','combination')['history'][-1]['event'],'ceased')
        self.assertEqual(list(self.s()['seats']),['first'])
        self.assertTrue(self.s()['seats']['first']['inherited'])


class Expiring(GrantHelpers):
    def configure(self,t):
        now=wall()
        self.end=now+8000
        self.add(t,'shared',end=self.end)
        self.add(t,'short',end=self.end)
        self.add(t,'stopped','b',line='north')
        for i in range(9):
            self.add(t,'live'+str(i),'c',line='east')
        t['existing']['indexThreshold']=9
        lease=dict(by=self.k('requester'),count=1,cap=4,step=60000,until=now+240000,
                   **{'from':now})
        terms=dict(id='shared',person=self.k('a'),operator=lease['by'],line='own',
                   recipient=self.k('recipient'),description='Place a local note.',
                   end=now+120000,idle=100000,cap=4,count=1,each=4,
                   lease=lease,parent=None,**{'from':now})
        t['existing']['instructions']['shared']=earlier(self.d,'a','instruction',terms)

    def test_same_name_renewal_does_not_extend_grants_or_merge_the_three_counts(self):
        self.join('shared')
        self.join('short')
        state=self.s()
        grant=state['grants']['shared']
        instruction=state['instructions']['shared']
        old=instruction['end']
        change=dict(instruction='shared',oldEnd=old,newEnd=old+60000)
        self.act('requester','renew','held',terms=grant['sealed'],**change)
        self.act('requester','renew','refused',instruction='short',terms=state['grants']['short']['sealed'],
                 oldEnd=self.end,newEnd=self.end+60000)
        renewed=self.caller('requester','renew',terms=instruction['sealed'],**change)
        self.assertEqual(renewed['end'],old+60000)
        self.assertEqual(self.s()['grants'],state['grants'])
        self.join('stopped','b')
        self.act('db','stop',line='north')
        after(max(0,self.end+2*self.t['limits']['tolerance']-wall()))
        for i in range(9):
            if i==8:
                before=self.s()['combinationCounts']
            view=self.join('live'+str(i),'c')
            self.assertEqual((view['existing']['weight'],view['after'],view['decisive']),(i,i+1,i==8))
        counts=self.s()['combinationCounts']
        self.assertEqual(counts,dict(granted=12,exercisable=9,withdrawable=10,
                                    grantors=3,exercisers=1,withdrawers=2))
        panel=self.caller('requester','combination')
        self.assertEqual(panel['totals']['weight'],9)
        for face,actual in ((panel['totals'],counts),(view['existing'],before)):
            for field,value in actual.items():
                self.assertEqual(face[field]['total'],'protected')
                self.assertLessEqual(face[field]['minimum'],value)
                self.assertGreaterEqual(face[field]['maximum'],value)
        for who in 'ab':
            self.assertNotIn(self.k(who).encode(),encode([panel,view]))
        own=self.caller('da','declared-authority')
        self.assertFalse(own['notices'])
        rows={row['ref']:row for row in own['rows']}
        self.assertEqual(rows['own/instruction/shared']['until'],old+60000)
        self.assertEqual(rows['own/grant/shared']['status'],'expired')
        self.assertEqual(rows['own/grant/short']['status'],'expired')
        self.assertEqual([len(self.inbox(who)) for who in 'bc'],[1,1])
        self.act('requester','exercise-index','held',index='mixed',
                 ids=['shared']+['live'+str(i) for i in range(8)],signatures={})
        self.act('db','withdraw-grant',grant='stopped')
        self.assertEqual(self.s()['combinationCounts'],dict(granted=11,exercisable=9,
                         withdrawable=9,grantors=2,exercisers=1,withdrawers=1))
