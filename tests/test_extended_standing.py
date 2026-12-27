from copy import deepcopy

from authority.codec import digest, wall, verifies
from authority.record import Register, Entrance
from .common import Live, after
from .test_standing import earlier


class Existing(Live):
    def configure(self,t):
        now=wall()
        lease=dict(by=self.k('requester'),count=2,cap=6,step=60000,until=now+360000,
                   **{'from':now})
        for name,parent,life,cap,count in [('shelf',None,180000,6,3),('branch','shelf',5000,4,2)]:
            terms=dict(id=name,person=self.k('a'),operator=self.k('requester'),line='own',
                       recipient=self.k('recipient'),description='Add a private note to the shelf.',
                       end=now+life,idle=life,cap=cap,count=count,each=3,parent=parent,
                       lease=lease if not parent else None,**{'from':now})
            t['existing']['instructions'][name]=earlier(self.d,'a','instruction',terms)

    def listing(self,who='da',name='shelf'):
        packet=self.packet(who,'declared-authority')
        result=self.r.response(packet)
        self.assertTrue(verifies(result,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual((result['body']['request'],result['body']['status']),(digest(packet),'ok'))
        return next(r for r in result['body']['result']['rows'] if r['ref']=='own/instruction/'+name)

    def renewal(self):
        row=self.s()['instructions']['shelf']
        return dict(instruction='shelf',terms=row['sealed'],oldEnd=row['end'],newEnd=row['end']+60000)


class Continuity(Existing):
    def test_lost_device_preserves_pending_and_completed_units_until_fresh_decisions(self):
        body=self.body('pair',instruction='shelf',units=3,batch=2,delay=4500)
        ask=self.approve(body)
        self.enter(ask,body)
        first=self.s()['entries'][0]
        pending=self.packet('courier','deliver',ask=ask,row='pair-1',content=digest(body['batch'][1]))
        before=self.listing()
        self.assertEqual(before['exposure'],dict(completed=3,outstanding=3,remaining=0,
                                               pendingCount=1,usedCount=1,remainingCount=1))
        self.act('a','report-loss')
        self.act('da','review-ask','held',ask=ask)
        self.act('fresh','review-ask','refused',ask=ask)
        self.act('requester','renew','held',**self.renewal())
        self.enter(ask,body,1,want='held')
        self.replacement()
        self.act('da','review-ask','refused',ask=ask)
        now=self.listing('fresh')
        for field in ('terms','seal','exposure','until','history'):
            self.assertEqual(now[field],before[field])
        self.assertTrue(now['needsConfirmation'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
        proposal=self.renewal()
        renewed=self.act('requester','renew',**proposal)
        self.assertFalse(renewed['active'])
        self.act('requester','renew','held',**proposal)
        self.assertEqual(self.listing('fresh')['exposure'],before['exposure'])
        after(self.t['limits']['quiet']+self.t['limits']['tolerance']+5)
        self.vote(ask,body,'fresh')
        self.enter(ask,body,1,want='held')
        self.assertEqual(self.d.last['reason'],'instruction needs new authority')
        self.act('fresh','confirm-instruction',instruction='shelf',terms=before['seal'])
        self.send(pending,'held')
        self.assertEqual(self.d.last['reason'],'carry after commitment and current decision')
        self.enter(ask,body,1)
        self.assertEqual(first,self.s()['entries'][0])
        final=self.listing('fresh')
        self.assertEqual(final['exposure'],dict(completed=6,outstanding=0,remaining=0,
                                              pendingCount=0,usedCount=2,remainingCount=1))
        self.assertEqual(final['renewals'],1)
        self.assertEqual(final['until'],proposal['newEnd'])
        self.approve(self.body('extra',instruction='shelf',delay=12000),by=('fresh',),want='held')
        self.assertEqual(self.d.last['reason'],'standing allowance exhausted')
        self.act('a','enlarge-grant','parked',instruction='shelf',cap=7)
        self.assertEqual(self.listing('fresh')['exposure'],final['exposure'])
        self.assertEqual([r['id'] for r in self.s()['entries']],['pair-0','pair-1'])

    def test_foreign_release_and_changed_content_leave_the_exact_reservation_outstanding(self):
        body=self.body('note',instruction='shelf',units=3,delay=6500)
        row=body['batch'][0]
        row['text']='a'*100+' spring'
        ask=self.approve(body)
        initial=self.listing()
        self.assertEqual(initial['exposure']['outstanding'],3)
        self.assertEqual(self.offer(body),ask)
        for field,value in [('text','a'*100+' summer'),('units',2),('recipient',self.k('recipient2')),
                            ('until',row['until']+1),('earliest',row['earliest']-1)]:
            changed={**row,field:value}
            self.offer({**body,'batch':[changed]},want='refused')
            self.assertEqual(self.d.last['reason'],'occurrence or entry already bound')
            self.act('courier','deliver','refused',ask=ask,row=row['id'],content=digest(changed))
        self.act('courier','deliver','refused',ask=ask,row=row['id'],
                 content=digest({k:v for k,v in row.items() if k!='text'}))
        self.assertEqual(self.listing()['exposure'],initial['exposure'])
        other=Register.create(self.path.parent/'separate',self.k('prior'),self.d.pw)
        release=dict(ask=ask,row=row['id'])
        self.send(self.d.keys['da'].act(other.book,'release',release),'refused')
        self.send(self.d.keys['courier'].act(other.book,'deliver',{**release,'content':digest(row)}),'refused')
        self.assertEqual(other.audit()['localReplay'],'matched')
        self.assertEqual(self.listing()['exposure'],initial['exposure'])
        self.assertEqual([r['row'] for r in self.r.outstanding()['body']['unresolved']],['note-0'])
        self.act('da','release',**release)
        self.act('da','release','refused',**release)
        self.enter(ask,body,want='refused')
        self.assertEqual(self.listing()['exposure']['remaining'],6)
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released'])
        self.act('recipient','read-shelf','refused',row=row['id'])

    def test_expiry_during_freeze_outlasts_parent_renewal_and_personal_confirmation(self):
        child=self.listing(name='branch')
        parent=self.listing()
        renewed=self.act('requester','renew',**self.renewal())
        self.assertGreater(renewed['end'],parent['until'])
        self.assertLess(wall(),child['until'])
        hold=self.act('a','raise-failure',line='own',evidence='missing confirmation')['hold']
        self.act('da','confirm-instruction','held',instruction='branch',terms=child['seal'])
        after(max(0,child['until']+50-wall()))
        self.reconsider(hold=hold)
        self.act('da','confirm-instruction',instruction='shelf',terms=parent['seal'])
        self.act('da','confirm-instruction','held',instruction='branch',terms=child['seal'])
        later=self.listing(name='branch')
        self.assertEqual((later['until'],later['remainingLife']),(child['until'],0))
        self.assertIn('expired',later['blocks'][0]['why'])
        self.approve(self.body('expired',instruction='branch',delay=12000),want='held')
        self.assertEqual(self.d.last['reason'],'instruction needs new authority')
        live=self.body('active',instruction='shelf',delay=4000)
        self.enter(self.approve(live),live)
        self.assertEqual(self.listing()['exposure']['completed'],1)
        self.assertEqual(self.listing(name='branch')['exposure'],child['exposure'])
        self.assertEqual(set(self.s()['manifest']),{'active-0'})

    def test_renewal_preserves_recipient_operator_and_each_limit_and_withdrawal_is_terminal(self):
        for name,overrides,who in [('too-many',dict(units=4),'requester'),
                                   ('other-recipient',{},'requester'),('other-operator',{},'other')]:
            body=self.body(name,instruction='shelf',delay=12000,agent=who,**overrides)
            if name=='other-recipient':
                body['batch'][0]['recipient']=self.k('recipient2')
            self.approve(body,who=who,want='refused')
            self.assertEqual(self.d.last['reason'],'instruction does not cover these terms')
        self.assertFalse(self.s()['manifest'])
        body=self.body('booked',instruction='shelf',batch=2,units=2,delay=4500)
        ask=self.approve(body)
        self.enter(ask,body)
        data=self.renewal()
        self.act('requester','renew',**data)
        data=self.renewal()
        self.act('da','withdraw-instruction',instruction='shelf')
        self.act('requester','renew','refused',**data)
        self.act('da','confirm-instruction','refused',instruction='shelf',terms=data['terms'])
        self.enter(ask,body,1,want='refused')
        self.act('da','release','refused',ask=ask,row='booked-0')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','released'])
        self.assertEqual(self.listing()['exposure']['completed'],2)
        self.assertTrue(self.listing()['withdrawn'])
        self.assertTrue(self.act('a','scope')['active'])
        self.assertEqual(self.act('recipient','read-shelf',row='booked-0')['content'],body['batch'][0]['text'])


class Admission(Existing):
    active=False

    def test_prior_signatures_cannot_admit_an_orphan_an_expired_or_a_wider_child(self):
        for patch in [dict(cap=7),dict(count=4),dict(each=4),dict(parent='missing'),
                      dict(parent='branch'),dict(recipient=self.k('recipient2')),
                      dict(operator=self.k('other')),dict(end=wall()-1),dict(cap=None)]:
            terms=deepcopy(self.t)
            previous=terms['existing']['instructions']
            row=previous['branch']['terms']
            row.update(patch)
            if row['cap'] is None:
                del row['cap']
            previous['branch']=earlier(self.d,'a','instruction',row)
            self.act('prior','propose-setup','refused',terms=terms,declaration=self.r.declare(terms))
            self.assertIsNone(self.s()['plan'])
        changed=deepcopy(self.t)
        changed['existing']['instructions']['shelf']['terms']['description']='A different local action.'
        self.act('prior','propose-setup','refused',terms=changed,declaration=self.r.declare(changed))
        self.assertFalse(self.s()['instructions'])
        self.d.enroll()
        self.assertEqual(set(self.s()['instructions']),{'shelf','branch'})


class OneDestination(Live):
    def test_both_path_orders_require_current_separate_votes_for_one_exact_entry(self):
        for i,paths in enumerate([('counter','online'),('online','counter')]):
            body=self.body('joint'+str(i),path=paths[0],delay=5500)
            ask=self.offer(body)
            echo={**body,'path':paths[1],'occurrence':'echo'+str(i)}
            self.assertEqual(self.offer(echo),ask)
            person='da' if not i else 'fresh'
            vote=self.vote(ask,body,person)
            self.vote(ask,body,person)
            self.assertEqual(set(self.s()['asks'][ask]['votes']),{self.k('a')})
            self.act('dc','review-ask','refused',ask=ask)
            self.act('requester','commit','held',ask=ask,basis=vote)
            if not i:
                self.act('a','report-loss')
                self.replacement()
                self.assertFalse(self.s()['asks'][ask]['votes'])
                self.act('da','review-ask','refused',ask=ask)
                self.vote(ask,body,'db')
                self.act('requester','commit','held',ask=ask,basis=vote)
                after(self.t['limits']['quiet']+self.t['limits']['tolerance']+5)
                current=self.vote(ask,body,'fresh')
                self.assertNotEqual(current,vote)
                self.act('requester','commit','refused',ask=ask,basis=vote)
            else:
                current=self.vote(ask,body,'db')
            reservation=self.act('requester','commit',ask=ask,basis=current)
            window,=reservation['recall']
            row,=body['batch']
            w=self.t['limits']
            self.assertEqual(window['budgetedSignBy'],row['earliest']-w['travel']-w['tolerance'])
            self.assertLess(reservation['at'],window['budgetedSignBy'])
            self.assertGreaterEqual(reservation['yesExpiry'],row['until'])
            result=self.enter(ask,body)
            self.assertGreaterEqual(result['effect'],row['earliest'])
            self.assertLess(result['effect'],row['until'])
            self.assertEqual(result['recall'],window)
            self.assertEqual(len(set(result['authorizedBy'])),2)
            self.enter(ask,echo,want='refused')
            self.assertEqual(self.d.last['entries'],[])
        self.assertEqual([r['id'] for r in self.s()['entries']],['joint0-0','joint1-0'])
        self.assertEqual(self.s()['exposure']['north']['count'],2)

    def test_an_isolated_stop_loses_one_entry_and_stops_the_remaining_row_on_arrival(self):
        body=self.body('limited',batch=2,units=2,delay=4500)
        ask=self.approve(body)
        stop=self.packet('da','stop',line='own')
        entry=self.enter(ask,body)
        self.assertLess(stop['body']['at'],entry['effect'])
        Entrance(self.path).leave(stop)
        self.enter(ask,body,1,want='refused')
        notice=self.r.receipt(digest(stop))['body']
        self.assertEqual(notice['entries'],['limited-1'])
        prior,=notice['result']['earlierEntries']
        self.assertEqual(prior['stopComparedToEntry'],'earlier')
        self.assertIsNone(prior['inFlightAtEntry'])
        self.assertFalse(prior['transmissionEstablished'])
        self.assertEqual((prior['row'],prior['completed']),('limited-0',entry['effect']))
        self.assertEqual([r['kind'] for r in self.s()['entries']],['fulfilled','released'])
        self.assertEqual(self.s()['exposure']['own']['bound'],2)
        self.act('recipient','read-shelf','refused',row='limited-1')
        self.assertEqual(self.act('recipient','read-shelf',row='limited-0')['content'],body['batch'][0]['text'])

    def test_the_same_wait_survives_a_carrier_change_until_the_person_proceeds(self):
        from secrets import token_urlsafe
        body=self.body('held',delay=6000)
        ask=self.approve(body)
        vote=self.s()['asks'][ask]['votes'][self.k('a')]['act']
        secret=token_urlsafe(32)
        self.act('a','wait-channel',ask=ask,secretHash=digest(secret))
        wait=self.act('stranger','wait',ask=ask,secret=secret)
        doors=self.act('courier','carrier-doors',ask=ask)
        transfer=self.act('courier','carrier-no',ask=ask,shown=digest(doors),choice='step-away',condition='self')
        taken=self.act('second','take-custody',ask=ask,checkpoint=transfer['checkpoint'])
        self.act('second','resume-work','held',ask=ask,checkpoint=taken['checkpoint'])
        self.assertEqual(self.d.last['reason'],'waiting inside the original recall window')
        self.assertEqual(self.s()['asks'][ask]['pauses'][self.k('a')]['id'],wait['wait'])
        for who in ('courier','second','operator'):
            self.act(who,'proceed','refused',ask=ask,wait=wait['wait'])
        self.assertFalse(self.act('da','proceed',ask=ask,wait=wait['wait'])['extended'])
        self.act('second','resume-work',ask=ask,checkpoint=taken['checkpoint'])
        receipt=self.enter(ask,body,who='second')
        self.assertEqual(receipt['authorizedBy'],[vote])
        self.assertEqual(receipt['recall']['budgetedSignBy'],wait['until'])
        self.assertGreaterEqual(receipt['effect'],body['batch'][0]['earliest'])


class ImmutableTerms(Live):
    active=False

    def test_shorter_and_longer_routes_and_removing_a_stopper_cannot_use_old_terms(self):
        proof=self.r.declare(self.t)
        alternatives=[]
        for change in ('faster','slower','single','tighter'):
            terms=deepcopy(self.t)
            plan=terms['lines']['north']
            if change=='single':
                plan.update(holders=[self.k('a')],order=[self.k('a')],bound={self.k('a'):40})
                for reserve in terms['reserves'].values():
                    del reserve['protect'][self.k('b')]
            elif change=='tighter':
                plan['capacity']=80
            else:
                terms['limits']['travel']+=15 if change=='slower' else -15
            self.act('prior','propose-setup','refused',terms=terms,declaration=proof)
            self.assertEqual(self.d.last['reason'],'destination declaration required')
            alternatives.append((terms,self.r.declare(terms)))
        self.d.enroll()
        body=self.body('same',path='online',delay=15000)
        ask=self.offer(body)
        vote=self.vote(ask,body)
        for terms,declaration in alternatives:
            self.act('prior','propose-setup','parked',terms=terms,declaration=declaration)
            self.assertEqual(self.d.last['reason'],'u-048')
            self.act('requester','commit','held',ask=ask,basis=vote)
            self.assertEqual(self.d.last['reason'],'each affected signature required')
        self.assertEqual(self.s()['terms'],self.t)
        self.assertFalse(self.s()['manifest'])
        self.act('db','stop',line='north')
        self.act('requester','commit','refused',ask=ask,basis=vote)
        self.assertTrue(self.s()['no']['north'])
        for question in ('u-047','u-052','u-053','u-055'):
            self.act('prior','parked','parked',question=question)
            self.assertEqual(self.d.last['reason'],question)
        self.assertFalse(self.s()['entries'])
