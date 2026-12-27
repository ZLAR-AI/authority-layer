from authority.codec import digest, encode, wall
from .common import Live, after
from .test_standing import earlier


class RepeatSpans(Live):
    def configure(self,t):
        now=wall()
        t['lines']['own']['paths'].append('other-desk')
        t['lines']['own']['attention']=20
        lease=dict(by=self.k('requester'),count=1,cap=5,step=60000,
                   until=now+450000,**{'from':now})
        for name,parent,cap,count,span in [
                ('serial',None,5,3,2),('table',None,4,4,2),('branch','table',4,4,1),
                ('sibling','table',4,4,None),('ordinary',None,4,4,None)]:
            b=dict(id=name,person=self.k('a'),operator=self.k('requester'),line='own',
                   recipient=self.k('recipient'),description='Place private local notes for this reader.',
                   end=now+300000,idle=180000,cap=cap,count=count,each=2,
                   lease=lease if name=='serial' else None,parent=parent,**{'from':now})
            if span is not None:
                b['spanCount']=span
            t['existing']['instructions'][name]=earlier(self.d,'a','instruction',b)

    def row(self,name='serial'):
        return self.s()['instructions'][name]

    def status(self,name='serial',who='requester'):
        return self.act(who,'instruction-status',instruction=name)

    def body_for(self,occ,name='serial',**kw):
        return dict(self.body(occ,instruction=name,**kw),spans=self.status(name)['spans'])

    def use(self,occ,name='serial',**kw):
        b=self.body_for(occ,name,**kw)
        a=self.approve(b)
        for i in range(len(b['batch'])):
            self.enter(a,b,i)
        return a

    def propose(self,name='serial',count=1,who='recipient',opening=None):
        if opening is None:
            opening=self.status(name,'recipient')['opening']
        return self.paid_motion(who,'petition-span',instruction=name,opening=opening,count=count)

    def petition(self,name='serial',count=1,want='ok'):
        return self.send(self.propose(name,count),want).get('petition')

    def review(self,petition,name='serial'):
        reply=self.act('da','review-span',instruction=name,petition=petition)
        after(max(0,reply['step']['earliest']+3-wall()))
        return dict(instruction=name,petition=petition,review=reply['review'],shown=digest(reply['view']))

    def guard(self,choice):
        self.d.guard('a','yes-span',choice['review'],choice)

    def continue_count(self,name='serial',count=1):
        choice=self.review(self.petition(name,count),name)
        self.guard(choice)
        return self.act('da','yes-span',**choice)

    def confirm(self,name='serial'):
        return self.act('da','confirm-instruction',instruction=name,terms=self.row(name)['sealed'])

    def renew(self,want='ok'):
        row=self.row()
        return self.act('requester','renew',want,instruction='serial',terms=row['sealed'],
                        oldEnd=row['end'],newEnd=row['end']+60000)

    def test_two_then_one_only_under_a_new_beneficiary_petition_and_protected_yes(self):
        old=self.row()
        first=self.use('first',units=2)
        self.petition(want='held')
        b=self.body_for('second',path='other-desk',delay=2400,units=2)
        a=self.approve(b)
        self.petition(want='held')
        self.assertEqual(self.row()['pending'],1)
        self.enter(a,b)
        self.assertEqual(self.row()['span']['closed'],'count reached')
        late=self.body_for('late')
        stale=self.offer(late)
        self.assertEqual(self.s()['asks'][stale]['state'],'closed')
        self.act('da','review-ask','held',ask=stale)
        self.assertEqual(len(self.s()['entries']),2)
        self.petition(count=2,want='held')
        petition=self.petition()
        self.petition(want='held')
        self.confirm()
        self.act('da','review-span','held',instruction='serial',petition=petition)
        petition=self.petition()
        choice=self.review(petition)
        self.act('da','yes-span','held',**choice)
        self.d.guard('a','yes-span',choice['review'],choice,'refused',peer=None)
        self.guard(choice)
        self.act('da','yes-span','refused',**dict(choice,shown=old['sealed']))
        self.act('a','yes-span','refused',**choice)
        yes=self.packet('da','yes-span',**choice)
        granted=self.send(yes)
        self.assertEqual(granted['act'],digest(yes))
        self.assertEqual(granted['petition'],petition)
        from authority.protection import spare, present_spare
        local=self.path.parent/'span.receipt'
        spare(local,self.d.pw,yes,self.r.receipt(digest(yes)),self.r.pins,self.d.keys['da'])
        copy=present_spare(local,self.d.pw,self.d.keys['da'],self.r.pins)
        self.assertEqual(copy['receipt']['body']['result'],
                         {key:granted[key] for key in ('act','instruction','petition','count','terms','end')})
        self.assertEqual((granted['terms'],granted['end'],granted['count']),(old['sealed'],old['end'],1))
        self.assertEqual(granted['exposure'],dict(completed=4,outstanding=0,remaining=1,
                                                usedCount=2,pendingCount=0,remainingCount=1))
        self.assertTrue(self.r.confirmation(granted['act'])['body']['onTime'])
        self.send(yes,'refused')
        self.act('da','yes-span','held',**choice)
        self.assertIsNone(self.offer(late,want='refused'))
        last=self.use('last')
        s=self.s()
        self.assertEqual([s['asks'][k]['body']['spans']['serial'] for k in (first,a,last)],
                         [old['sealed'],old['sealed'],granted['act']])
        self.assertEqual([e['kind'] for e in s['entries']],['fulfilled']*3)
        account=self.act('da','account',sections=['acts','rows'],since=0,order='forward')['sections']
        self.assertEqual([item['repetition']['serial']['grant'] for item in account['rows']],
                         [old['sealed'],old['sealed'],granted['act']])
        yeses=[item for item in account['acts'] if item['kind']=='yes-span']
        self.assertEqual([item['petition'] for item in yeses],[petition])
        self.assertEqual(yeses[0]['roles'],granted['roles'])
        self.assertEqual((self.row()['count'],self.row()['used']),(3,5))
        self.petition(want='held')
        self.assertEqual(self.renew()['remainingCount'],0)
        self.assertFalse(self.row()['petition'])
        self.assertEqual(self.row()['terms'],old['terms'])
        self.assertEqual(self.row()['sealed'],old['sealed'])

    def test_stop_lift_and_confirmation_never_reopen_a_petition_yes_or_earlier_work(self):
        self.use('two',batch=2)
        choice=self.review(self.petition())
        self.guard(choice)
        old=self.packet('da','yes-span',**choice)
        before=self.propose()
        self.act('da','stop',line='own')
        self.assertIsNone(self.row()['petition'])
        during=self.propose()
        for _ in range(2):
            caller=self.r.response(self.propose())['body']
            self.assertEqual(caller['result'],dict(permission=False))
            self.assertEqual(caller['status'],'received')
        self.assertEqual([r['price'] for r in self.s()['invites']['own']],[1,2])
        self.assertEqual([r['price'] for r in self.s()['motions'][self.k('a')]
                          if r['event']=='attempt after a no'],[1,2])
        self.assertFalse(any(x['notices'] for x in self.s()['invites']['own']))
        self.reconsider()
        self.petition(want='held')
        self.confirm()
        self.send(before,'held')
        self.send(during,'held')
        self.send(old,'held')
        self.assertIsNone(self.row()['petition'])
        fresh=self.continue_count()
        self.act('da','yes-span','held',**choice)
        self.assertNotEqual(fresh['petition'],choice['petition'])
        self.use('third')
        self.assertEqual(self.row()['count'],3)

    def test_midspan_stop_releases_the_reservation_and_retires_the_unspent_yes(self):
        first=self.body_for('held',delay=8000)
        a=self.approve(first)
        old=self.body_for('old')
        pending=self.offer(old)
        v=self.vote(pending,old)
        self.act('da','no',line='own')
        self.assertEqual(self.row()['span']['closed'],'stopped')
        self.assertEqual([x['kind'] for x in self.s()['entries']],['released'])
        self.assertEqual(self.row()['pending'],0)
        self.assertEqual(self.s()['asks'][pending]['agents'][self.k('requester')],'concluded by refusal')
        self.reconsider()
        self.confirm()
        blocked=self.offer(self.body_for('no-restart'))
        self.assertEqual(self.s()['asks'][blocked]['state'],'closed')
        self.continue_count()
        self.act('requester','commit','refused',ask=pending,basis=v)
        self.enter(a,first,want='refused',atEntry=False)
        self.use('allowed')
        self.assertEqual(self.row()['count'],1)
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released','fulfilled'])

    def test_lease_cannot_restart_the_count_or_adopt_an_old_span_review(self):
        self.use('pair',batch=2)
        choice=self.review(self.petition())
        self.guard(choice)
        old=self.row()
        renewal=self.renew()
        self.assertFalse(renewal['active'])
        self.assertEqual(renewal['usedCount'],2)
        self.assertEqual(renewal['end'],old['end']+60000)
        self.act('da','yes-span','held',**choice)
        self.renew('held')
        fresh=self.continue_count()
        self.assertEqual(self.row()['renewals'],1)
        self.assertEqual(fresh['end'],renewal['end'])
        self.assertEqual(fresh['exposure']['usedCount'],2)
        self.assertEqual(self.row()['terms'],old['terms'])
        self.renew('held')
        self.assertEqual(self.row()['span']['grant'],fresh['act'])
        self.act('a','issue-grant','parked')
        self.act('requester','enlarge-grant','parked')

    def test_child_obeys_the_shared_parent_span_and_sibling_reservations(self):
        self.use('child','branch')
        sibling=self.body_for('second','sibling',delay=4000)
        a=self.approve(sibling)
        self.assertEqual(self.row('table')['pending'],1)
        self.petition('branch',want='held')
        self.petition('table',want='held')
        self.enter(a,sibling)
        self.petition('branch',want='held')
        self.continue_count('table',2)
        self.continue_count('branch')
        old=self.body_for('childagain','branch')
        self.assertEqual(set(old['spans']),{'branch','table'})
        self.offer(dict(old,spans={'branch':old['spans']['branch']}),want='refused')
        self.use('childagain','branch',units=2)
        self.petition('branch',want='held')
        self.assertEqual((self.row('table')['count'],self.row('table')['used']),(3,4))
        self.assertEqual(self.row('branch')['count'],2)
        self.act('da','withdraw-instruction',instruction='table')
        self.petition('branch',want='held')
        self.assertFalse(self.row('branch')['withdrawn'])
        self.assertFalse(self.row('ordinary')['withdrawn'])

    def test_only_the_named_beneficiary_can_ask_and_only_the_person_can_continue(self):
        self.use('pair',batch=2)
        screen=self.status(who='recipient')
        self.assertEqual(screen['control'],'Ask again')
        self.assertFalse(screen['mayAct'])
        self.assertNotIn(self.k('a').encode(),encode(screen))
        for wrong in ('requester','other','recipient2','da','a'):
            self.send(self.propose(who=wrong,opening=screen['opening']),'refused')
        self.act('recipient','instruction-status','refused',instruction='ordinary')
        self.send(self.propose('ordinary',opening=screen['opening']),'refused')
        for bad in (0,False,True,3):
            self.send(self.propose(count=bad,opening=screen['opening']),'refused')
        request=self.propose(opening=screen['opening'])
        self.act('recipient','petition-span','refused',**dict(request['body']['data'],end=wall()+100000))
        self.act('recipient','petition-span','refused',**dict(request['body']['data'],ticket=None))
        self.send(request)
        self.send(request,'refused')
        for wrong in ('requester','recipient','b'):
            self.act(wrong,'review-span','refused',instruction='serial',petition=digest(request))
        choice=self.review(digest(request))
        self.guard(choice)
        self.act('aExit','private-exit',occasion=choice['review'])
        self.act('da','yes-span','held',**choice)
        self.act('da','review-span','held',instruction='serial',petition=digest(request))
        self.assertIsNone(self.row()['petition'])
        second=self.review(self.petition())
        self.guard(second)
        for wrong in ('requester','recipient','b'):
            self.act(wrong,'yes-span','refused',**second)
        self.act('da','yes-span',**second)
        work=self.body_for('third',delay=8000)
        self.approve(work)
        self.act('aExit','private-exit',occasion=second['review'])
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','fulfilled','released'])
        self.assertEqual(self.row()['span']['closed'],'private withdrawal')
        self.assertEqual(self.row()['used'],2)

    def test_the_person_can_see_each_span_and_stop_it_even_during_a_freeze(self):
        self.use('two',batch=2)
        p=self.petition()
        def read():
            brief=self.r.response(self.packet('da','account',since=0,sections=['instructions'],order='forward'))
            detail=self.r.response(self.packet('a','declared-authority'))
            one=next(r for r in brief['body']['result']['sections']['instructions'] if r['id']=='serial')
            other=next(r for r in detail['body']['result']['rows'] if r['ref']=='own/instruction/serial')
            for field in ('roles','span','repetition','stop','blocks','history','sharedCount'):
                self.assertEqual(one[field],other[field])
            self.assertEqual(one['roles'],{k:self.k('a') for k in ('authorizedBy','canStop','livesThrough')})
            self.assertTrue(all(x['roles']==one['roles'] for x in one['history']))
            self.assertEqual(one['screen'],'Stop the next action')
            return one
        self.assertEqual(read()['repetition']['petition'],p)
        choice=self.review(p)
        self.guard(choice)
        key=self.act('a','raise-failure',line='own',evidence='Protection was late.')['hold']
        self.act('da','yes-span','held',**choice)
        self.petition(want='held')
        self.reconsider(hold=key)
        self.confirm()
        self.act('da','yes-span','held',**choice)
        self.continue_count()
        active=read()
        self.assertEqual(active['sharedCount'],1)
        self.act('a','raise-failure',line='own',evidence='Protection failed again.')
        self.act('da','withdraw-instruction',instruction=active['stop']['instruction'])
        self.assertTrue(read()['withdrawn'])
        self.petition(want='held')
        self.renew('refused')


class PriorTerms(Live):
    active=False
    configure=RepeatSpans.configure

    def test_the_span_and_separate_recipient_must_already_be_in_both_signed_terms(self):
        from copy import deepcopy
        for key,value in [('spanCount',True),('spanCount',0),('spanCount',3),('spanCount',5),
                          ('recipient',self.k('requester')),('recipient',self.k('a')),
                          ('recipient',self.k('da')),('allowReset',True)]:
            t=deepcopy(self.t)
            row=t['existing']['instructions']['serial']['terms']
            row[key]=value
            if key=='recipient':
                t['lines']['own']['beneficiaries'].append(value)
            t['existing']['instructions']['serial']=earlier(self.d,'a','instruction',row)
            self.act('prior','propose-setup','refused',terms=t,declaration=self.r.declare(t))
            self.assertIsNone(self.s()['plan'])
        t=deepcopy(self.t)
        t['existing']['instructions']['ordinary']['terms']['spanCount']=1
        self.act('prior','propose-setup','refused',terms=t,declaration=self.r.declare(t))
        self.d.enroll()
        self.assertNotIn('span',self.s()['instructions']['ordinary'])
        self.act('prior','propose-setup','parked',terms=t,declaration=self.r.declare(t))


class RealExpiry(Live):
    row=RepeatSpans.row
    status=RepeatSpans.status
    propose=RepeatSpans.propose
    petition=RepeatSpans.petition
    review=RepeatSpans.review
    guard=RepeatSpans.guard
    renew=RepeatSpans.renew

    def configure(self,t):
        now=wall()
        lease=dict(by=self.k('requester'),count=1,cap=5,step=60000,
                   until=now+1200,span=now+110000,**{'from':now})
        b=dict(id='serial',person=self.k('a'),operator=self.k('requester'),line='own',
               recipient=self.k('recipient'),description='Place a single local note at a time.',
               end=now+14000,idle=14000,cap=5,count=3,each=2,spanCount=1,
               lease=lease,parent=None,**{'from':now})
        t['existing']['instructions']['serial']=earlier(self.d,'a','instruction',b)

    def test_a_personal_count_cannot_revive_an_expired_lease_or_an_expired_instruction(self):
        first=self.row()
        work=dict(self.body('first',instruction='serial',delay=2300,window=8200),
                  spans=self.status()['spans'])
        a=self.approve(work)
        self.enter(a,work)
        self.assertGreater(wall(),first['terms']['lease']['until'])
        self.renew('held')
        choice=self.review(self.petition())
        self.guard(choice)
        self.assertEqual(self.row()['renewals'],0)
        after(max(0,first['end']-wall()+25))
        self.act('da','yes-span','held',**choice)
        self.renew('held')
        self.petition(want='held')
        self.act('da','confirm-instruction','held',instruction='serial',terms=first['sealed'])
        self.assertEqual(self.row()['end'],first['end'])
        self.assertEqual(self.row()['renewals'],0)
        self.assertEqual(self.row()['count'],1)
        self.assertFalse(self.row()['petition'])
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled'])
