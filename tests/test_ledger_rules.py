from contextlib import closing
from copy import deepcopy
import shutil
import sqlite3

from authority.codec import digest, parse, private_read, Unavailable, verifies, wall
from authority.equations import DUTY, DUPLICATE
from authority.record import Register, receipt_ok
from .common import Live, after


class Ledger(Live):
    def caller(self, who, op, status='ok', **data):
        packet=self.packet(who,op,**data)
        signed=self.r.response(packet)
        self.assertTrue(verifies(signed,self.r.pins['services'][0],'caller-reply'))
        result=signed['body']
        self.assertEqual((result['request'],result['status']),(digest(packet),status))
        return result['result']

    def test_two_crossed_promises_stay_open_until_their_own_receiver_closes_each(self):
        left=self.body('left',delay=6500)
        first=self.approve(left)
        right=self.body('right',delay=6500)
        second=self.approve(right)
        release=self.packet('a','release',ask=first,row='left-0')
        altered=deepcopy(release)
        altered['body']['data']['row']='right-0'
        self.send(altered,'refused')
        self.act('requester','release','refused',ask=first,row='left-0')
        self.act('a','release','refused',ask=first,row='right-0')
        self.act('a','release','refused',ask=second,row='never-promised')
        self.act('courier','deliver','refused',ask=first,row='right-0',content=digest(right['batch'][0]))
        self.act('courier','deliver','refused',ask=second,row='left-0',content=digest(left['batch'][0]))
        pending=self.inspect()
        self.assertEqual(pending['wholeLocalAccount']['unresolved'],2)
        self.assertEqual(pending['reconciliation']['releases'],0)
        self.assertTrue(all(r['closure'] and r['debt'] for r in pending['rows']))
        self.assertEqual([r['row'] for r in pending['reconciliation']['deliveryAttempts']],['right-0','left-0'])
        self.assertEqual(len(self.r.outstanding()['body']['unresolved']),2)
        self.assertIn('not a live feed',pending['notice'])
        self.send(release)
        self.assertEqual(self.d.last['entries'],['left-0'])
        self.send(release,'refused')
        self.assertEqual(self.d.last['entries'],[])
        self.assertEqual([r['row'] for r in self.r.outstanding()['body']['unresolved']],['right-0'])
        self.enter(first,left,want='refused')
        self.enter(second,right)
        self.act('a','release','refused',ask=second,row='right-0')
        self.assertEqual(self.r.outstanding()['body']['unresolved'],[])
        self.assertEqual(set(self.s()['asks'][first]['agents'].values()),{'concluded'})
        self.assertEqual(set(self.s()['asks'][second]['agents'].values()),{'achieved'})
        report=self.inspect()
        self.assertEqual([(x['row'],x['observed']) for x in report['rows']],
                         [('left-0','released'),('right-0','fulfilled')])
        self.assertEqual(report['wholeLocalAccount']['destinationEntries'],2)
        self.assertEqual(report['reconciliation']['receivedItems'],1)
        self.assertEqual(report['reconciliation']['releases'],1)
        self.assertEqual(report['wholeLocalAccount']['unresolved'],0)
        self.assertTrue(receipt_ok(self.r.receipt(digest(release)),self.r.pins['services'][0],self.r.book,release))

    def test_two_destinations_restored_from_one_pending_row_cannot_see_the_other_write(self):
        b=self.body('pending',delay=6000)
        a=self.approve(b)
        row=b['batch'][0]
        path=self.path.parent/'earlier'
        shutil.copytree(self.path,path)
        fork=Register(path,self.d.pw)
        self.assertEqual(fork.audit()['localEntries'],0)
        self.assertEqual(len(fork.outstanding()['body']['unresolved']),1)
        self.enter(a,b)
        first=self.d.last
        packet=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        notice=fork.submit(packet)
        self.assertTrue(receipt_ok(notice,fork.pins['services'][0],fork.book,packet))
        self.assertEqual(notice['body']['status'],'ok')
        self.assertNotEqual(first['request'],notice['body']['request'])
        self.assertEqual(first['entries'],notice['body']['entries'])
        self.assertEqual(self.inspect()['reconciliation']['receivedItems'],1)
        span=dict(start=self.s()['activation']['seq'],end=notice['body']['seq'],paths=['desk'])
        read=self.packet('a','report',line='own',spans=[span])
        report=fork.submit(read)
        self.assertTrue(receipt_ok(report,fork.pins['services'][0],fork.book,read))
        evidence=report['body']['result']['reconciliation']
        self.assertEqual(evidence['receivedItems'],1)
        self.assertNotEqual(evidence['deliveryAttempts'][0]['attempt'],
                            self.inspect()['reconciliation']['deliveryAttempts'][0]['attempt'])
        self.assertEqual(Register(path,self.d.pw).audit()['localEntries'],1)
        self.assertEqual(self.r.audit()['localEntries'],1)
        self.assertFalse(fork.compare(parse(private_read(self.path/'retained'))))
        self.assertFalse(self.r.compare(parse(private_read(path/'retained'))))

    def test_loss_of_manifest_or_entry_on_a_copy_blocks_an_exact_count(self):
        b=self.body('record',delay=6000)
        self.enter(self.approve(b),b)
        for name,table in [('witness','manifest'),('destination','shelf')]:
            path=self.path.parent/name
            shutil.copytree(self.path,path)
            with closing(sqlite3.connect(path/(name+'.sqlite'))) as db,db:
                db.execute('DELETE FROM '+table+' WHERE id=?',('record-0',))
                self.assertEqual(db.total_changes,1)
            damaged=Register(path,self.d.pw)
            with self.assertRaises(Unavailable):
                damaged.audit()
            inventory=damaged.outstanding()
            self.assertTrue(verifies(inventory,self.r.pins['services'][0],'evidence-inventory'))
            self.assertFalse(inventory['body']['authority'])
            gap,=inventory['body']['unresolved']
            self.assertEqual((gap['row'],gap['status']),('record-0','unresolved'))
            self.assertIn('commitment copy' if name=='witness' else 'closing evidence',gap['why'])
            with self.assertRaises(Unavailable):
                damaged.submit(self.packet('a','release',ask=next(iter(self.s()['asks'])),row='record-0'))
        self.assertEqual(self.inspect()['reconciliation']['receivedItems'],1)

    def test_two_equal_texts_enter_separately_and_a_later_interest_cannot_sign_for_the_past(self):
        b=self.body('pair',batch=2,delay=6000)
        first,second=b['batch']
        second['text']=first['text']
        a=self.approve(b)
        self.assertEqual(self.caller('a','allowance',line='own')['spent'],1)
        self.enter(a,b)
        first_packet=self.d.last['request']
        self.enter(a,b,i=1)
        record=self.s()
        self.assertEqual(len(record['entries']),2)
        self.assertEqual(record['entries'][0]['effect'],record['entries'][1]['effect'])
        self.assertNotEqual(record['entries'][0]['seq'],record['entries'][1]['seq'])
        before=self.caller('a','everyone',ask=a)
        self.assertTrue(before['matching'])
        self.act('a','affects',line='own',person=self.k('b'),evidence='another reader of the same notes')
        self.act('b','review-ask','held',ask=a)
        later=self.caller('b','everyone',ask=a)
        self.assertIsNone(later['own'])
        self.assertEqual(later['history'],before['history'])
        self.assertEqual([row['size'] for row in later['history']],[1,1])
        self.assertEqual(later['arriving']['size'],2)
        dispute=self.dispute('pair-0',who='b',targets=('accounting','use'))
        self.assertFalse(dispute['determination'])
        self.assertEqual(self.s()['objections'][dispute['objection']]['by'],self.k('b'))
        self.assertEqual(self.s()['entries'],record['entries'])
        report=self.inspect()
        rec=report['reconciliation']
        self.assertEqual((rec['distinctAsks'],len(rec['deliveryAttempts']),rec['receivedItems']),(1,2,2))
        self.assertEqual(rec['deliveryAttempts'][0]['act'],first_packet)
        self.assertEqual(len({x['attempt'] for x in rec['deliveryAttempts']}),2)
        self.assertEqual([x['effectCount'] for x in report['rows']],[1,1])
        self.assertEqual(report['rows'][0]['challenge'][0]['targets'],['accounting','use'])
        self.assertFalse(report['rows'][1]['challenge'])
        read=self.caller('recipient','read-shelf',row='pair-0')
        self.assertTrue(read['warnings'][0]['disputed'])
        self.assertEqual(read['content'],first['text'])

    def test_a_late_seat_between_two_entries_changes_only_the_remaining_authority(self):
        b=self.body('crossing',batch=2,delay=6500)
        a=self.approve(b)
        before=self.s()
        original=before['manifest']['crossing-1']
        self.enter(a,b)
        self.act('requester','affects',line='own',person=self.k('c'),evidence='shared interest')
        change=self.d.last['request']
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.enter(a,b,i=1,want='held')
        early=self.caller('c','everyone',ask=a)
        self.assertEqual(early['scope'],a)
        self.assertEqual(early['changes'][0]['basis'],change)
        self.assertEqual(early['started']['size'],1)
        self.assertEqual(early['arriving']['size'],2)
        self.assertLessEqual(early['started']['at'],early['changes'][0]['at'])
        self.assertLessEqual(early['changes'][0]['at'],early['arriving']['at'])
        self.assertIsNone(early['own'])
        self.assertIsNone(early['matching'])
        notices=self.caller('dc','account',since=0,sections=['notices'],order='forward')
        notice,=[r for r in notices['sections']['notices'] if r['kind']=='membership changed']
        self.assertEqual(notice['next'],'fresh decision required')
        current=self.vote(a,b)
        self.assertNotEqual(current,original['basis'])
        self.enter(a,b,i=1,want='held')
        self.assertIsNone(self.caller('a','everyone',ask=a)['matching'])
        self.assertEqual(self.vote(a,b,'dc'),current)
        self.enter(a,b,i=1)
        s=self.s()
        first,second=s['entries']
        self.assertEqual(first['decisionSource'],original['basis'])
        self.assertEqual(first['authority'],list(original['yeses'].values()))
        self.assertEqual(second['decisionSource'],current)
        self.assertEqual(second['source'],original['basis'])
        self.assertEqual({s['authority'][x]['owner'] for x in second['authority']},{self.k('a'),self.k('c')})
        self.assertFalse(set(first['authority']) & set(second['authority']))
        self.assertLess(notice['seq'],second['seq'])
        after_join=self.caller('dc','everyone',ask=a)
        self.assertEqual([(e['row'],e['size'],e['matching']) for e in after_join['history']],
                         [('crossing-0',1,True),('crossing-1',2,True)])
        self.assertEqual(early['history'],after_join['history'][:1])
        for i,row in enumerate(after_join['history'],1):
            self.assertEqual((row['required'],row['agreed']),(i,i))
            self.assertEqual(row['difference'],'none at this entry')
            self.assertEqual(row['signedSet'],row['requiredSet'])
            self.assertEqual(row['actRecord'],digest(s['entries'][i-1]['authority']))
        self.assertEqual(after_join['history'][0]['requiredSet'],after_join['started']['requiredSet'])
        self.assertEqual(after_join['history'][1]['requiredSet'],after_join['arriving']['requiredSet'])
        self.assertNotEqual(after_join['history'][0]['signedSet'],after_join['history'][1]['signedSet'])
        self.assertEqual(after_join['own']['act'],s['asks'][a]['votes'][self.k('c')]['act'])
        self.caller('requester','everyone','refused',ask=a)
        self.caller('requester','publish-agreement','refused',ask=a)

    def test_new_protection_on_the_second_reserve_holds_both_draws_even_after_fresh_votes(self):
        body=self.body('paired',batch=4,draws={'ink':'small','time':'full'},delay=9200)
        ask=self.offer(body)
        choice,=self.act('b','reserve-account',name='time')['open']
        self.assertEqual(choice['decision'],'owner decision needed')
        self.act('b','reserve-choice',name='time',ask=ask,basis=choice['basis'],answer='accept')
        basis=self.vote(ask,body)
        self.act('requester','commit',ask=ask,basis=basis)
        self.act('a','affects',line='own',person=self.k('c'),evidence='new user of time and ink')
        self.vote(ask,body)
        self.vote(ask,body,'dc')
        before=self.s()
        self.assertEqual(set(before['asks'][ask]['votes']),{self.k('a'),self.k('c')})
        for name,cost,left in [('ink',4,8),('time',12,0)]:
            record=before['reserves'][name]['obligations'][ask]
            self.assertEqual((record['reserved'],record['after']),(cost,left))
            self.assertNotIn(self.k('c'),record['coverage'])
        self.enter(ask,body,want='held')
        self.assertEqual(self.d.last['reason'],'new coverage terms missing')
        after_attempt=self.s()
        self.assertFalse(after_attempt['entries'])
        self.assertEqual(after_attempt['reserves'],before['reserves'])
        self.assertEqual(self.inspect()['wholeLocalAccount']['unresolved'],4)
        self.act('c','no',line='own')
        final=self.s()
        self.assertEqual([x['kind'] for x in final['entries']],['released']*4)
        for name,cost in [('ink',4),('time',12)]:
            book=final['reserves'][name]
            self.assertEqual((book['reserved'],book['spent']),(0,0))
            self.assertEqual(book['obligations'][ask]['released'],cost)

    def test_the_original_floor_exception_cannot_be_spent_against_an_incoming_seat(self):
        b=self.body('last',batch=4,draws={'ink':'full'},delay=8000)
        a=self.offer(b)
        opening,=self.act('a','reserve-account',name='ink')['open']
        self.assertEqual(opening['decision'],'owner decision needed')
        self.act('a','reserve-choice',name='ink',ask=a,basis=opening['basis'],answer='accept')
        basis=self.vote(a,b)
        self.act('requester','commit',ask=a,basis=basis)
        self.act('a','affects',line='own',person=self.k('c'),evidence='new shared use of this reserve')
        review=self.act('dc','review-ask',ask=a)['view']
        self.assertEqual(review['persons'],2)
        draw=review['reserves']['ink']
        self.assertEqual((draw['after'],draw['requested'],draw['floor']),(0,12,2))
        self.vote(a,b)
        self.vote(a,b,'dc')
        self.enter(a,b,want='held')
        self.assertEqual(self.d.last['reason'],'new coverage terms missing')
        self.assertEqual(self.act('a','reserve-account',name='ink')['spent'],0)
        self.assertEqual(self.inspect()['wholeLocalAccount']['unresolved'],4)
        self.act('a','no',line='own')
        self.assertEqual([x['observed'] for x in self.inspect()['rows']],['released']*4)
        self.assertEqual(self.act('a','reserve-account',name='ink')['reserved'],0)
        self.assertTrue(all(v=='concluded by refusal' for v in self.s()['asks'][a]['agents'].values()))

    def test_the_declined_set_cannot_be_restarted_by_either_door_or_the_next_agent(self):
        b=self.body('declined',path='counter',batch=2,delay=16000)
        b['pursuit'].append(self.k('other'))
        a=self.approve(b,('da','db'))
        self.act('requester','no','refused',line='north')
        self.act('a','affects',line='north',person=self.k('c'),evidence='shared responsibility')
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertEqual(self.vote(a,b),self.vote(a,b,'db'))
        self.assertIsNone(self.caller('dc','everyone',ask=a)['own'])
        no=self.act('da','no',line='north')
        self.assertEqual(no['retired'],['declined'])
        self.assertEqual(self.d.last['entries'],['declined-0','declined-1'])
        original=self.s()['asks'][a]
        self.assertEqual(original['closedBy'],no['act'])
        self.assertEqual(original['agents'],{k:'concluded by refusal' for k in b['pursuit']})
        self.assertEqual(original['traces'][-1]['confirmed'],sorted(b['pursuit']))
        self.assertTrue(original['reported'])
        self.assertEqual(self.offer({**b,'path':'online','occurrence':'new-heading'}),a)
        for i in range(2):
            cut=self.body('slice'+str(i),path='online',delay=18000,agent='other')
            cut['batch'][0]['text']=b['batch'][i]['text']
            key=self.offer(cut,'other')
            self.assertEqual(set(self.s()['asks'][key]['agents'].values()),{'concluded by refusal'})
            self.act('db','review-ask','held',ask=key)
            self.act('other','commit','refused',ask=key,basis='new wording')
        self.assertFalse(self.caller('db','request-list')['offers'])
        self.assertFalse(self.act('dc','group-reminders',ask=a)['reminders'])
        self.assertFalse(self.act('requester','next-in-line',line='north')['expired'])
        self.assertTrue(self.reconsider(line='north')['available'])
        self.assertEqual(self.s()['asks'][a],original)
        self.assertFalse(self.caller('da','request-list')['offers'])
        self.assertEqual(self.inspect('north')['reconciliation']['receivedItems'],0)
        fresh=self.offer(self.body('distinct',path='desk',delay=12000))
        self.assertEqual(self.s()['asks'][fresh]['state'],'asked')
        self.assertFalse(self.s()['asks'][fresh]['votes'])
        self.assertEqual(self.act('a','allowance',line='north')['spent'],4)

    def test_an_incapacitated_seat_stays_in_the_count_and_return_cannot_restore_its_vote(self):
        b=self.body('waiting',path='online',delay=30000)
        a=self.offer(b)
        earlier=self.vote(a,b)
        old=self.s()['asks'][a]['votes'][self.k('a')]['act']
        self.apply(self.answer(self.case()))
        self.assertFalse(self.s()['asks'][a]['votes'])
        view=self.caller('db','everyone',ask=a)
        self.assertEqual(view['started']['size'],2)
        self.assertEqual(view['arriving']['size'],2)
        self.assertEqual(view['changes'][0]['to'],'incapacity')
        self.assertIsNone(view['matching'])
        balance=self.caller('db','allowance',line='north')
        self.assertEqual((balance['grantors'],balance['withdrawers'],balance['exercisers']),(2,1,1))
        self.act('nextCare','review-ask','refused',ask=a)
        self.act('a','review-ask','held',ask=a)
        self.vote(a,b,'db')
        self.act('requester','commit','held',ask=a,basis=earlier)
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        self.act('a','own-return',opening=opening)
        current=self.caller('a','everyone',ask=a)
        self.assertIsNone(current['own'])
        self.assertEqual(current['difference'],'open')
        self.assertEqual(current['arriving']['required'],2)
        self.assertEqual([r['kind'] for r in current['changes']],['transition','personal return'])
        self.assertFalse(current['changes'][-1]['earlierAgreementCarried'])
        self.assertEqual(self.s()['authority'][old]['by'],self.k('da'))
        self.act('requester','commit','held',ask=a,basis=earlier)
        self.assertFalse(self.s()['manifest'])

    def test_two_presenters_one_exact_entry_two_charges_and_a_late_retry(self):
        b=self.body('original',path='online',delay=12000)
        ask=self.offer(b)
        copy={**b,'path':'counter','occurrence':'renamed','pursuit':[self.k('other')]}
        self.assertEqual(self.offer(copy,'other'),ask)
        copy_id=self.d.last['request']
        self.assertNotEqual(ask,copy_id)
        s=self.s()
        first,second=(s['arrivals'][k] for k in (ask,copy_id))
        self.assertEqual(first['entry'],second['entry'])
        self.assertNotEqual(first['ticket'],second['ticket'])
        self.assertEqual([s['tickets'][r['ticket']]['request'] for r in (first,second)],[ask,copy_id])
        self.assertEqual(len(s['asks']),1)
        self.assertEqual(len(s['routeLedger']),1)
        history=self.caller('da','group-record',line='north')
        self.assertEqual([r['act'] for r in history['rows']],[ask,copy_id])
        self.assertEqual([r['occurrence'] for r in history['rows']],['original','renamed'])
        self.assertEqual([r['birth'] for r in history['rows']],[first['seq'],second['seq']])
        duty,repeat=history['relations']
        self.assertEqual([duty['purpose'],repeat['purpose']],[DUTY,DUPLICATE])
        self.assertNotEqual(duty['id'],repeat['id'])
        self.assertEqual(repeat['births'],[ask,copy_id])
        self.assertEqual(repeat['different'],['occurrence','path','by','ticket','act'])
        self.assertEqual(repeat['shared'],['entry','rows','recipients'])
        self.assertEqual(repeat['maker'],self.r.pins['services'][0])
        self.assertEqual(repeat['basis'],s['activation']['proposal'])
        self.assertTrue(repeat['standard'])
        for caller,act in [('requester',ask),('other',copy_id)]:
            price=self.caller(caller,'allowance',line='north')
            charge,=price['charges']
            self.assertEqual((charge['by'],charge['act'],charge['price']),(self.k(caller),act,1))
            self.assertEqual(price['spent'],1)
            self.assertEqual(price['repeatCharges'],0)
            self.assertIsNone(price['grantors'])
            relation=self.caller(caller,'group-record',line='north')['relations'][-1]
            self.assertEqual(relation['id'],repeat['id'])
            self.assertFalse({'births','paths','maker','left','right'} & relation.keys())
        self.caller('recipient2','group-record','refused',line='north')
        price=self.caller('db','allowance',line='north')
        self.assertEqual((price['grantors'],price['withdrawers'],price['exercisers'],price['spent']),(2,2,2,2))
        terms=self.vote(ask,b)
        self.vote(ask,b,'db')
        self.act('other','commit','refused',ask=ask,basis=terms)
        self.act('requester','commit',ask=ask,basis=terms)
        self.enter(ask,b)
        self.enter(ask,b,want='refused')
        account=self.inspect('north')['reconciliation']
        self.assertEqual([(r['ref'],r['outcome']) for r in account['births']],
                         [('original','presented'),('renamed','copy')])
        self.assertEqual((account['distinctAsks'],len(account['deliveryAttempts']),account['receivedItems']),(1,2,1))
        self.assertTrue(account['differentCounts'])
        self.assertEqual(len({r['attempt'] for r in account['deliveryAttempts']}),2)
        altered=deepcopy(self.r.response(self.packet('a','group-record',line='north')))
        self.assertTrue(verifies(altered,self.r.pins['services'][0],'caller-reply'))
        altered['body']['result']['rows'].pop()
        self.assertFalse(verifies(altered,self.r.pins['services'][0],'caller-reply'))
        self.caller('a','group-record','refused',line='north',collapse=True)
        self.assertEqual(self.caller('a','group-record',line='north')['rows'],history['rows'])
        audit=self.caller('b','audit-equations',line='north')
        self.assertEqual((audit['planted'],audit['errors'],audit['against']),(3,0,'service'))
        self.assertFalse(audit['measuresPeople'])
        self.assertEqual(self.caller('da','group-record',line='north')['relations'],history['relations'])
        self.caller('other','challenge-group',line='north',relation=repeat['id'])
        reviewed=self.caller('a','examine-equation',line='north',relation=repeat['id'])
        self.assertEqual(reviewed['trace']['charges'],{self.k('requester'):1,self.k('other'):1})
        self.assertEqual(self.s()['equations'][repeat['id']]['status'],'examined')
        self.assertEqual(self.caller('b','allowance',line='north')['charges'],price['charges'])
        self.assertEqual(len(self.s()['entries']),1)

    def test_disputed_duplicate_correction_preserves_a_prior_entry_and_a_separate_hold(self):
        b=self.body('earlier',delay=6500)
        one=self.approve(b)
        self.enter(one,b)
        b2=self.body('next',delay=7000)
        b2['batch'][0]['text']=b['batch'][0]['text']
        two=self.approve(b2)
        self.assertEqual(self.s()['exposure']['own']['held'],1)
        duty,=self.caller('da','group-record',line='own')['relations']
        claim=self.act('requester','assert-equation',line='own',first=one,second=two,proposal='together')
        self.assertEqual((claim['effect'],claim['range']),(False,[1,2]))
        relation=claim['relation']
        self.act('a','challenge-group','refused',line='own',relation=two)
        self.act('a','challenge-group','refused',line='north',relation=relation)
        self.act('a','challenge-group','refused',line='own',relation=relation,purpose=DUTY)
        self.assertFalse(self.s()['controls']['own']['conflicts'])
        challenge=self.caller('recipient','challenge-group',line='own',relation=relation)
        self.assertEqual(challenge['trace'],{'relation':relation,'effect':'held'})
        self.enter(two,b2,want='held')
        self.assertEqual(self.d.last['reason'],'unresolved conditions')
        original=self.act('a','challenge-group',line='own',relation=duty['id'])['trace']
        self.assertEqual(original['pastEntries'],['earlier-0'])
        self.assertEqual(original['outstanding'],['next-0'])
        self.assertEqual(original['distinctProposals'],[1,2])
        third=self.offer(self.body('third',delay=26000))
        self.act('requester','commit','held',ask=third,basis=relation)
        self.act('a','no',line='own')
        no=self.s()['no']['own']
        price=self.caller('a','allowance',line='own')
        ruling=self.act('a','examine-equation',line='own',relation=relation)
        self.assertFalse(ruling['authority'])
        trace=ruling['trace']
        self.assertEqual((trace['before'],trace['after']),('together','separate'))
        self.assertEqual(trace['distinctProposals'],[2,2])
        self.assertIn(duty['id'],trace['neighbors'])
        self.assertIn(third,trace['uses'])
        self.assertEqual(trace['charges'],{self.k('requester'):2})
        self.assertEqual(trace['standingStops'],1)
        self.assertEqual(trace['pastEntries'],['earlier-0','next-0'])
        self.assertEqual(trace['outstanding'],[])
        self.assertEqual(self.caller('a','allowance',line='own')['charges'],price['charges'])
        remaining=self.act('a','examine-equation','held',line='own',relation=duty['id'])['trace']
        self.assertEqual(remaining['distinctProposals'],[1,2])
        self.assertIn(third,remaining['uses'])
        self.assertEqual(self.s()['no']['own'],no)
        self.assertEqual([r['relation'] for r in self.s()['controls']['own']['conflicts']],[duty['id']])
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','released'])
        revised=self.s()['equations'][relation]
        self.assertEqual(revised['status'],'corrected')
        self.assertEqual(revised['objections'][0]['by'],self.k('recipient'))
        self.assertEqual(len(revised['history']),2)
        self.assertNotIn(third,revised['history'][0]['uses'])
        self.assertIn(third,revised['history'][1]['uses'])
        self.assertEqual(set(self.s()['manifest']),{'earlier-0','next-0'})
        self.enter(two,b2,want='refused')

    def test_equal_terms_in_distinct_declarations_give_the_issuer_no_cross_line_equation(self):
        b=self.body('matching',delay=24000)
        first=self.offer(b)
        second=self.offer({**b,'path':'counter'})
        self.assertNotEqual(first,second)
        arrivals=self.s()['arrivals']
        self.assertEqual(arrivals[first]['entry'],arrivals[second]['entry'])
        for line in ('own','north'):
            self.act('requester','assert-equation','refused',line=line,first=first,second=second,proposal='together')
            self.assertFalse(self.caller('a','group-record',line=line)['relations'])
            self.assertEqual(self.caller('a','allowance',line=line)['spent'],1)
        self.assertFalse(self.s()['equations'])
        self.assertFalse(self.s()['manifest'])
        self.assertFalse([v for v in self.s()['authority'].values() if v['kind'] in ('yes','commit')])

    def test_an_expired_proposal_cannot_settle_the_challenged_declaration(self):
        b=self.body('first',delay=2200,window=4100)
        first=self.offer(b)
        later=self.offer(self.body('last',delay=17000))
        relation,=self.caller('a','group-record',line='own')['relations']
        original=self.act('a','challenge-group',line='own',relation=relation['id'])['trace']
        self.assertEqual(original['distinctProposals'],[1,2])
        after(max(0,b['batch'][0]['until']+50-wall()))
        pending=self.act('da','examine-equation','held',line='own',relation=relation['id'])['trace']
        self.assertEqual(pending['distinctProposals'],[1,2])
        self.assertTrue({first,later}<=set(pending['uses']))
        self.assertEqual(self.s()['asks'][first]['cause'],'lapsed')
        self.assertFalse(self.s()['manifest'])
        self.assertTrue(self.s()['controls']['own']['conflicts'])
