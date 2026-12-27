from authority.codec import digest, wall, encode
from .common import Live, after


def earlier(d,who,kind,body):
    return {'terms':body,
        'prior':d.keys['prior'].sign('preceding-'+kind,body),
        'personal':d.keys[who].sign('previous-'+kind,body)}


class Continuing(Live):
    def configure(self,t):
        now=wall()
        lease=dict(by=self.k('requester'),count=2,cap=6,step=240000,**{'from':now,'until':now+900000})
        for name,parent,cap,idle in [('daily',None,6,160000),('short','daily',4,500),
                                     ('sibling','daily',4,120000),('fixed',None,5,120000)]:
            b=dict(id=name,person=self.k('a'),operator=self.k('requester'),line='own',
                recipient=self.k('recipient'),description='Place this declared class of local notes.',
                end=now+300000,idle=idle,cap=cap,count=5,each=4,
                lease=lease if name=='daily' else None,parent=parent,**{'from':now})
            t['existing']['instructions'][name]=earlier(self.d,'a','instruction',b)

    def renew(self,k='daily',want='ok',changed=None):
        r=self.s()['instructions'][k]
        return self.act('requester','renew',want,instruction=k,terms=changed or r['sealed'],
                        oldEnd=r['end'],newEnd=r['end']+240000)

    def test_same_lease_same_account_across_pending_completed_and_withdrawn(self):
        b=self.body(instruction='daily',units=3,delay=1500)
        a=self.approve(b)
        self.renew(want='held',changed='other policy')
        self.renew('fixed',want='held')
        renewed=self.renew()
        self.assertEqual((renewed['outstanding'],renewed['remaining']),(3,3))
        self.enter(a,b)
        second=self.renew()
        self.assertEqual((second['completed'],second['outstanding'],second['remaining']),(3,0,3))
        self.renew(want='held')
        child=self.body('child',instruction='sibling',units=4)
        self.approve(child,want='held')
        self.assertEqual(self.d.last['reason'],'standing allowance exhausted')
        self.act('a','issue-grant','parked')
        self.act('a','enlarge-grant','parked')
        self.act('b','withdraw-instruction','refused',instruction='daily')
        self.act('da','withdraw-instruction',instruction='daily')
        self.assertTrue(self.s()['activation'])
        self.renew(want='refused')
        later=self.act('a','account',since=0,sections=['instructions'],order='forward')['sections']['instructions']
        row=next(x for x in later if x['id']=='daily')
        self.assertEqual(row['completed'],3)
        self.assertEqual(row['renewals'],2)
        self.assertTrue(row['withdrawn'])
        self.assertEqual(len(later),4)
        self.assertEqual(row['screen'],'Stop the next action')

    def test_idle_and_freeze_need_new_explicit_confirmation(self):
        b=self.body(instruction='short',window=45000,delay=4500)
        a=self.offer(b)
        v=self.vote(a,b)
        self.act('requester','commit','held',ask=a,basis=v)
        terms=self.s()['instructions']['short']['sealed']
        self.act('da','confirm-instruction',instruction='short',terms=terms)
        self.act('requester','commit',ask=a,basis=v)
        after(540)
        self.enter(a,b,want='held')
        self.act('da','confirm-instruction',instruction='short',terms=terms)
        self.enter(a,b)
        s=self.s()
        self.assertEqual(s['instructions']['daily']['used'],1)
        self.assertEqual(s['instructions']['short']['used'],1)
        fault=self.act('a','raise-failure',line='own',evidence='a protection was unavailable')
        self.act('da','confirm-instruction','held',instruction='short',terms=terms)
        self.act('a','withdraw-instruction',instruction='sibling')
        self.reconsider(hold=fault['hold'])
        self.assertTrue(self.s()['instructions']['sibling']['withdrawn'])
        self.assertTrue(self.s()['instructions']['daily']['stale'])
        self.act('da','confirm-instruction','refused',instruction='sibling',
                 terms=self.s()['instructions']['sibling']['sealed'])
        later=self.body('later',instruction='daily')
        self.approve(later,want='held')

    def test_phone_change_does_not_restore_capacity_or_extend_earlier_deadline(self):
        b=self.body(instruction='daily',units=3)
        a=self.approve(b)
        self.enter(a,b)
        before=self.s()['instructions']['daily']
        self.act('a','report-loss')
        self.replacement()
        after_state=self.s()['instructions']['daily']
        self.assertEqual(before['end'],after_state['end'])
        self.assertEqual(before['used'],after_state['used'])
        self.act('da','withdraw-instruction','refused',instruction='daily')
        self.act('fresh','withdraw-instruction',instruction='daily')
        self.assertFalse(self.s()['instructions']['fixed']['withdrawn'])


class Combinations(Live):
    def configure(self,t):
        for name,person,holder,line,n,scope in [
              ('first','a','requester','own',2,'local collection index'),
              ('second','b','requester','north',1,'local collection index'),
              ('third','c','other','east',1,'local collection index'),
              ('missing','a','requester','own',4,None)]:
            terms=dict(id=name,person=self.k(person),line=line,weight=n,holder=self.k(holder),
                       end=wall()+120000,scope=scope)
            t['existing']['delegations'][name]=earlier(self.d,person,'delegation',terms)

    def join(self,n,who,want='ok'):
        v=self.act(who,'grant-view',grant=n)
        if v['step']:
            after(max(0,v['step']['earliest']+5-wall()))
            self.d.guard(who,'participate',v['review'],dict(grant=n,review=v['review'],shown=digest(v['view'])))
        res=self.act(who,'participate',want,grant=n,review=v['review'],shown=digest(v['view']))
        return v['view']

    def test_decisive_crossing_each_grantor_notified_and_history_not_unwound(self):
        self.assertFalse(self.join('first','a')['decisive'])
        marginal=self.join('second','b')
        self.assertEqual(marginal['existing']['weight'],2)
        self.assertEqual(marginal['delta'],1)
        self.assertTrue(marginal['decisive'])
        self.assertNotIn(self.k('a').encode(),encode(marginal))
        for who in 'ab':
            self.assertTrue(any(n['kind']=='combined power became decisive' for n in self.s()['notices'][self.k(who)]))
        live=self.act('requester','combination')['totals']
        self.assertTrue(live['decisive'])
        self.assertTrue(all(live[k]['total']=='protected' for k in ('grantors','exercisers','withdrawers')))
        self.act('requester','exercise-index',ids=['first','second'],index='research',signatures={})
        self.act('b','withdraw-grant',grant='second')
        self.assertTrue(self.s()['seats']['research'])
        self.act('requester','exercise-index','held',ids=['first','second'],index='after',signatures={})
        self.join('missing','a','held')
        self.assertEqual(self.act('requester','combination')['totals']['weight'],2)
        self.join('third','c')
        ids=['first','third']
        self.act('requester','exercise-index','refused',ids=ids,index='joint',signatures={})
        decision=self.act('requester','review-index',ids=ids,index='joint')['decision']
        co=self.d.keys['other'].sign('joint-index',decision)
        self.act('requester','exercise-index',ids=ids,index='joint',review=decision['occasion'],signatures={self.k('other'):co})
        self.assertEqual(len(self.s()['seats']['joint']['by']),2)


class Selection(Live):
    def test_prohibited_selection_and_two_signed_acts(self):
        b=self.body(delay=2400)
        a=self.offer(b)
        ref=self.fact('The enrolled first carrier is available.')
        self.act('courier','declare-conflict',ask=a,basis='specific prior work on this request')
        self.act('operator','appoint','refused',ask=a,carrier=self.k('second'),
                 ground='likely to decline',premise=ref)
        selected=self.act('operator','appoint',ask=a,carrier=self.k('courier'),
                          ground='enrolled order',premise=ref)
        self.assertTrue(selected['decisionBearing'])
        auth=self.vote(a,b)
        self.act('requester','commit',ask=a,basis=auth)
        self.enter(a,b)
        rec=self.act('a','appointment-record',ask=a)
        self.assertEqual(rec['selection'][1]['by'],self.k('operator'))
        self.assertFalse(rec['selection'][0]['accepted'])
        self.assertEqual(rec['controller'][0]['actor'],self.k('courier'))
        self.dispute(selected['act'],targets=['use'])
        self.assertTrue(self.s()['asks'][a]['assignment']['challenged'])
        self.assertEqual(self.s()['entries'][0]['kind'],'fulfilled')

class PersonalAccount(Live):
    configure=Continuing.configure

    def test_personal_listing_and_instructions_share_the_same_parent_and_inactivity_limits(self):
        def read():
            brief=self.r.response(self.packet('a','account',since=0,sections=['instructions'],order='forward'))
            rows=brief['body']['result']['sections']['instructions']
            detail=self.r.response(self.packet('a','declared-authority'))
            entries=detail['body']['result']['rows']
            plans={r['terms']['id']:r for r in entries if r['kind']=='instruction'}
            for row in rows:
                same=plans[row['id']]
                for key in ('dormant','sharedUnits','sharedCount','needsConfirmation','blocks','stop'):
                    self.assertEqual(row[key],same[key])
                self.assertEqual(row['stale'],same['needsConfirmation'])
                self.assertNotIn('This runs until',row['lapse'])
            return {r['id']:r for r in rows}
        short=self.s()['instructions']['short']
        after(max(0,short['last']+short['terms']['idle']+20-wall()))
        plans=read()
        self.assertTrue(plans['short']['needsConfirmation'])
        self.assertFalse(plans['sibling']['blocks'])
        self.act('da','withdraw-instruction',instruction='daily')
        plans=read()
        for name in ('daily','short','sibling'):
            self.assertIn('cannot start',plans[name]['lapse'])
            self.assertTrue(any(x['instruction']=='daily' and 'withdrawn' in x['why']
                                 for x in plans[name]['blocks']))
        self.assertFalse(plans['fixed']['blocks'])
