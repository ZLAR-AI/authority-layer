from copy import deepcopy
import secrets

from authority.codec import digest, verifies, wall, Unavailable
from authority.record import Register, Entrance, receipt_ok
from .common import Live, after


class Movement(Live):
    def configure(self,t):
        t['limits']['notice']=90000

    def caller(self,packet,status='ok'):
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        b=reply['body']
        self.assertEqual(set(b),{'book','request','status','reason','result'})
        self.assertEqual((b['book'],b['request'],b['status']),(self.r.book,digest(packet),status))
        return b['result']

    def recover_reply(self,packet):
        key=digest(packet)
        self.assertIsNone(self.r.receipt(key))
        self.r.response(packet)
        disk=Register(self.path,self.d.pw)
        result=disk.receipt(key)
        self.assertTrue(receipt_ok(result,self.r.pins['services'][0],self.r.book,packet))
        self.assertEqual(result['body']['status'],'ok')
        return result

    def request(self,b):
        ticket=self.d.keys['requester'].sign('attention',dict(book=self.r.book,
            caller=self.k('requester'),request=digest(b),id=secrets.token_hex(16),until=wall()+60000))
        return self.packet('requester','ask',request=b,ticket=ticket)

    def delivery(self,a,row):
        return self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))

    def test_reopen_after_lost_creation_vote_delivery_and_account_replies(self):
        b=self.body('resume',delay=3800)
        row=b['batch'][0]
        create=self.request(b)
        created=self.recover_reply(create)
        a=created['body']['result']['ask']
        again=self.caller(self.request(b))
        self.assertEqual(again,dict(ask=a,occurrence=b['occurrence']))
        self.assertEqual(list(self.s()['asks']),[a])
        self.assertEqual(self.s()['pressure']['own']['charged'],2)
        review=self.caller(self.packet('da','review-ask',ask=a))
        after(max(0,review['step']['earliest']+10-wall()))
        vote=dict(ask=a,review=review['review'],shown=digest(review['view']),until=row['until']+1000)
        self.d.guard('a','yes',review['review'],vote)
        decision=self.packet('da','yes',**vote)
        signed=self.recover_reply(decision)
        self.assertTrue(self.s()['review'][review['review']]['used'])
        replacement=self.packet('da','yes',**vote)
        self.assertFalse(receipt_ok(signed,self.r.pins['services'][0],self.r.book,replacement))
        self.caller(replacement,'refused')
        self.assertEqual(self.s()['asks'][a]['votes'][self.k('a')]['act'],digest(decision))
        receipt=self.caller(self.packet('requester','commit',ask=a,basis=review['view']['authority']))
        self.assertEqual(set(receipt),{'commitment','at','recall','effect','rows'})
        self.assertEqual(receipt['effect'],'none yet')
        self.assertEqual(self.s()['entries'],[])
        after(max(0,row['earliest']+50-wall()))
        deliver=self.delivery(a,row)
        saved=self.recover_reply(deliver)
        self.assertEqual(saved['body']['entries'],[row['id']])
        self.assertEqual(saved['body']['result']['authorizedBy'],[digest(decision)])
        self.assertFalse(receipt_ok(saved,self.r.pins['services'][0],self.r.book,self.delivery(a,row)))
        self.assertFalse(self.caller(self.packet('requester','read-shelf',row=row['id']),'refused'))
        self.assertEqual(self.caller(self.packet('recipient','read-shelf',row=row['id']))['content'],row['text'])
        s=self.s()
        report=self.packet('da','report',line='own',spans=[dict(start=s['activation']['seq'],
                            end=s['seq'],paths=['desk'])])
        recorded=self.recover_reply(report)
        account=recorded['body']['result']
        self.assertEqual(account['reconciliation']['distinctAsks'],1)
        self.assertEqual(account['reconciliation']['receivedItems'],1)
        attempt,=account['reconciliation']['deliveryAttempts']
        self.assertEqual(attempt['act'],digest(deliver))
        self.assertEqual(attempt['seq'],saved['body']['seq'])
        self.assertEqual(attempt['attempt'],digest([attempt['seq'],digest(deliver)]))
        self.assertEqual(self.r.receipt(digest(report)),recorded)
        self.caller(report,'refused')
        self.assertEqual(list(self.s()['proofs']),[digest(report)])
        self.assertEqual(self.r.audit()['localEntries'],1)

    def test_destination_compares_each_changed_field_and_the_original_occurrence(self):
        b=self.body('identity',delay=3500)
        a=self.offer(b)
        row=b['batch'][0]
        for change in (dict(text='replacement'),dict(recipient=self.k('recipient2')),
                       dict(earliest=row['earliest']+900),dict(until=row['until']+2400)):
            other=deepcopy(b)
            other['batch'][0].update(change)
            self.caller(self.request(other),'refused')
            self.assertEqual(self.s()['asks'][a]['body'],b)
        self.assertEqual(len(self.s()['asks']),1)
        v=self.vote(a,b)
        self.act('requester','commit',ask=a,basis=v)
        after(max(0,row['earliest']+50-wall()))
        for field,value in [('text','replacement'),('recipient',self.k('recipient2')),
                            ('earliest',row['earliest']+900),('until',row['until']+2400)]:
            attempt=self.delivery(a,{**row,field:value})
            self.caller(attempt,'refused')
            self.assertFalse(self.r.receipt(digest(attempt))['body']['entries'])
        self.assertEqual(len(self.r.outstanding()['body']['unresolved']),1)
        self.assertFalse(self.s()['entries'])
        evidence=self.recover_reply(self.delivery(a,row))
        self.assertEqual(evidence['body']['result']['row'],row['id'])
        for other in (self.delivery(a,{**row,'id':'another'}),self.delivery(a,{**row,'text':'replacement'})):
            self.assertFalse(receipt_ok(evidence,self.r.pins['services'][0],self.r.book,other))
        self.assertEqual(self.s()['entries'][0]['effect'],dict(recipient=row['recipient'],content=row['text']))
        self.caller(self.packet('recipient2','read-shelf',row=row['id']),'refused')
        self.assertEqual(self.inspect()['wholeLocalAccount']['attempts'],5)

    def test_operator_claims_do_not_make_or_erase_the_recipient_entry(self):
        b=self.body('claim',delay=3200)
        a=self.approve(b)
        row=b['batch'][0]
        prep=self.act('courier','work-draft',ask=a,draft='prior preparation')['step']
        def claim(text):
            return self.packet('operator','report-carrier-effect',ask=a,step=prep,observation=text)
        success=claim('Success was reported.')
        report=self.recover_reply(success)
        statement=report['body']['result']
        self.assertFalse(statement['authority'])
        self.assertFalse(statement['report']['verified'])
        self.assertEqual(statement['report']['by'],self.k('operator'))
        self.assertEqual(statement['report']['workedBy'],self.k('courier'))
        self.assertEqual(report['body']['entries'],[])
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.caller(self.delivery(a,row),'held')
        self.assertEqual(self.r.outstanding()['body']['unresolved'][0]['row'],row['id'])
        self.caller(self.packet('recipient','read-shelf',row=row['id']),'refused')
        self.vote(a,b)
        after(max(0,row['earliest']+50-wall()))
        action=self.delivery(a,row)
        self.r.response(action)
        for text in ('Failure was reported.','The result is unknown.'):
            adverse=claim(text)
            self.assertFalse(receipt_ok(report,self.r.pins['services'][0],self.r.book,adverse))
            result=self.caller(adverse)
            self.assertFalse(result['report']['verified'])
            self.assertFalse(result['authority'])
            self.assertEqual(self.s()['exposure']['own']['used'],1)
        effect=self.r.receipt(digest(action))
        self.assertTrue(receipt_ok(effect,self.r.pins['services'][0],self.r.book,action))
        self.assertEqual(effect['body']['entries'],[row['id']])
        self.assertEqual(self.caller(self.packet('recipient','read-shelf',row=row['id']))['content'],row['text'])
        self.assertEqual(self.inspect()['reconciliation']['receivedItems'],1)
        self.assertEqual(len(self.s()['asks'][a]['conditions']),3)

    def test_lost_delivery_reply_then_device_retirement_closes_both_old_entrances(self):
        b=self.body('rotate',batch=2,delay=2800)
        a=self.approve(b)
        first,last=b['batch']
        after(max(0,first['earliest']+45-wall()))
        delivery=self.delivery(a,first)
        self.r.response(delivery)
        report=self.inspect()
        ref=report['report']
        self.caller(self.packet('da','inspect-report',report=ref))
        stale=self.packet('da','review-ask',ask=a)
        lookup=self.packet('da','inspect-report',report=ref)
        self.act('a','report-loss')
        self.replacement()
        self.caller(lookup,'refused')
        self.caller(stale,'refused')
        self.caller(self.packet('da','inspect-report',report=ref),'refused')
        self.caller(self.packet('da','review-ask',ask=a),'refused')
        self.caller(self.delivery(a,last),'held')
        self.caller(self.delivery(a,first),'refused')
        restored=self.caller(self.packet('fresh','inspect-report',report=ref))
        self.assertEqual(restored['original'],report['observations'])
        prior=self.r.receipt(digest(delivery))
        self.assertTrue(receipt_ok(prior,self.r.pins['services'][0],self.r.book,delivery))
        self.assertEqual(prior['body']['entries'],[first['id']])
        self.assertEqual(self.caller(self.packet('recipient','read-shelf',row=first['id']))['content'],first['text'])
        self.caller(self.packet('fresh','stop',line='own'))
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','released'])
        self.assertEqual(self.s()['exposure']['own']['used'],1)

    def test_full_intake_still_takes_stop_and_objection_and_holds_closure_through_correction(self):
        claim=self.fact('The first version.')
        b=self.body('filled',delay=22000,premises=[claim])
        a=self.approve(b)
        for i in range(7):
            self.offer(self.body('other'+str(i),delay=22000))
        self.offer(self.body('later',delay=22000),want='held')
        self.assertEqual(self.s()['pressure']['own']['charged'],8)
        earlier=self.caller(self.packet('requester','show-work',ask=a))
        waiting=self.delivery(a,b['batch'][0])
        stop=self.packet('a','stop',line='own')
        objection=self.packet('custodian','dispute',line='own',subject=claim,targets=['act'],timing='now')
        for packet in (stop,objection):
            self.assertEqual(Entrance(self.path).leave(packet)['effect'],'unconfirmed')
        self.caller(waiting,'refused')
        for packet in (stop,objection):
            saved=self.r.receipt(digest(packet))
            self.assertTrue(receipt_ok(saved,self.r.pins['services'][0],self.r.book,packet))
            self.assertEqual(saved['body']['status'],'ok')
        self.assertIn(digest(objection),self.s()['facts'][claim]['objections'])
        self.assertFalse(self.caller(self.packet('custodian','read-shelf',row='filled-0'),'refused'))
        self.assertFalse(self.caller(self.packet('custodian','protective-copy',line='own'),'refused'))
        corrected=self.fact('The corrected version.',prior=claim)
        self.assertEqual(self.s()['facts'][corrected]['changedFrom'],claim)
        self.assertEqual(self.caller(self.packet('requester','show-work',ask=a)),earlier)
        copy=self.caller(self.packet('a','protective-copy',line='own'))
        self.assertEqual(copy['latest'],digest(stop))
        s=self.s()
        self.assertEqual(s['pressure']['own']['charged'],8)
        self.assertEqual(s['pressure']['own']['waiting'][0]['state'],'concluded by refusal')
        self.assertTrue(all(x['state']=='closed' for x in s['asks'].values()))
        self.assertEqual([e['kind'] for e in s['entries']],['released'])
        self.assertEqual(s['entries'][0]['seq'],self.r.receipt(digest(stop))['body']['seq'])

    def test_two_personal_waits_and_all_three_original_receiving_windows(self):
        b=self.body('promised',path='counter',batch=3,delay=4400)
        for i,row in enumerate(b['batch']):
            row['earliest']+=i*1300
            row['until']+=i*1300
        a=self.offer(b)
        basis=self.vote(a,b)
        self.vote(a,b,'db')
        terms=self.caller(self.packet('requester','commit',ask=a,basis=basis))
        original=self.s()['manifest']
        votes=self.s()['asks'][a]['votes']
        self.assertEqual(len(votes),2)
        self.assertEqual(len(original),3)
        self.assertEqual(len(self.r.outstanding()['body']['unresolved']),3)
        for row,window in zip(b['batch'],terms['recall'],strict=True):
            saved=original[row['id']]
            self.assertEqual(saved['yeses'],{k:v['act'] for k,v in votes.items()})
            self.assertEqual(saved['recall'],window)
            self.assertEqual(saved['content'],digest(row))
            self.assertEqual(window['entryNoEarlierThan'],row['earliest'])
            self.assertEqual(window['lastPossibleEntry'],row['until'])
            self.assertLess(terms['at'],window['budgetedSignBy'])
            self.assertEqual(window['budgetedSignBy']+window['travelMs']+
                             self.t['limits']['tolerance'],row['earliest'])
            self.assertGreaterEqual(saved['expires'],row['until'])
        def pause(name,index):
            secret=secrets.token_urlsafe(32)
            self.act(name,'wait-channel',ask=a,secretHash=digest(secret))
            relay=self.packet('stranger','wait',ask=a,secret=secret)
            self.assertEqual(self.caller(relay,'received'),{'permission':False})
            own=self.s()['asks'][a]['pauses'][self.k(name)]
            self.assertEqual(own['horizon'],terms['recall'][index]['budgetedSignBy'])
            self.assertEqual(own['id'],digest(relay))
            return digest(relay)
        first=pause('a',0)
        second=pause('b',0)
        self.act('a','proceed','refused',ask=a,wait=second)
        self.act('a','proceed',ask=a,wait=first)
        self.assertEqual(list(self.s()['asks'][a]['pauses']),[self.k('b')])
        self.enter(a,b,atEntry=False,want='held')
        self.assertIn('waiting',self.d.last['reason'])
        for i,row in enumerate(b['batch']):
            if i:
                self.enter(a,b,i,atEntry=False,want='held')
                self.assertEqual(self.d.last['reason'],'outside the approved entry window')
            result=self.enter(a,b,i)
            self.assertEqual(result['recall'],terms['recall'][i])
            self.assertGreaterEqual(result['effect'],row['earliest'])
            self.assertLess(result['effect'],row['until'])
            self.assertCountEqual(result['authorizedBy'],[v['act'] for v in votes.values()])
            if i==0:
                self.assertFalse(self.s()['asks'][a]['pauses'])
                pause('b',1)
                self.enter(a,b,1,atEntry=False,want='held')
                self.act('b','proceed',ask=a,wait=self.s()['asks'][a]['pauses'][self.k('b')]['id'])
        self.assertEqual(self.s()['manifest'],original)
        self.assertEqual(self.r.outstanding()['body']['unresolved'],[])
        self.assertEqual(self.inspect('north')['reconciliation']['receivedItems'],3)

    def test_two_entries_survive_lost_replies_and_a_stop_after_the_last_read(self):
        b=self.body('sequence',batch=3,delay=3000)
        a=self.approve(b)
        one,two,three=b['batch']
        after(max(0,one['earliest']+50-wall()))
        acted=[self.delivery(a,row) for row in (one,two)]
        for packet in acted:
            self.r.response(packet)
        current=self.caller(self.packet('a','account',sections=['rows'],since=0,order='forward'))
        self.assertEqual(current['openCount'],1)
        late=self.delivery(a,three)
        stop=self.packet('da','stop',line='own')
        self.r.response(stop)
        disk=Register(self.path,self.d.pw)
        self.caller(late,'refused')
        self.assertEqual(disk.receipt(digest(late))['body']['entries'],[])
        for packet,row in zip(acted+[stop],b['batch'],strict=True):
            receipt=disk.receipt(digest(packet))
            self.assertTrue(receipt_ok(receipt,self.r.pins['services'][0],self.r.book,packet))
            self.assertEqual(receipt['body']['entries'],[row['id']])
            self.assertEqual(disk.receipt(digest(packet)),receipt)
            self.caller(self.delivery(a,row),'refused')
        self.assertEqual(disk.outstanding()['body']['unresolved'],[])
        self.assertEqual(self.caller(self.packet('a','protective-copy',line='own'))['latest'],digest(stop))
        self.assertEqual([x['kind'] for x in self.s()['entries']],['fulfilled','fulfilled','released'])
        for row in (one,two):
            self.assertEqual(self.caller(self.packet('recipient','read-shelf',row=row['id']))['content'],row['text'])
        self.caller(self.packet('recipient','read-shelf',row=three['id']),'refused')
        self.assertEqual(self.s()['exposure']['own']['used'],2)
        self.assertEqual(self.s()['exposure']['own']['held'],0)

    def test_pending_expiry_and_late_commitment_cannot_spend_a_timely_vote(self):
        pending=self.body('pending',delay=2900,window=4000)
        p=self.offer(pending)
        review=self.act('da','review-ask',ask=p)
        other=self.body('late',delay=2900,window=30000)
        a=self.offer(other)
        basis=self.vote(a,other)
        commit=self.packet('requester','commit',ask=a,basis=basis)
        self.assertLess(commit['body']['at'],other['batch'][0]['earliest'])
        after(max(0,pending['batch'][0]['until']+75-wall()))
        self.assertEqual(self.caller(commit,'held'),dict(next='Use show-work for the dated outcome.'))
        self.assertEqual(self.r.receipt(digest(commit))['body']['reason'],'no remaining recall budget')
        self.assertEqual(self.s()['asks'][p]['cause'],'lapsed')
        self.assertFalse(self.s()['review'][review['review']]['used'])
        self.assertIn(p,self.s()['arrivals'])
        self.assertFalse(self.s()['manifest'])
        self.assertFalse(self.s()['entries'])
        self.assertEqual(self.s()['pressure']['own']['charged'],2)

    def test_missing_destination_gives_no_save_and_reopen_retains_hold_and_stop(self):
        hold=self.act('a','raise-failure',line='own',evidence='confirmation uncertain')['hold']
        create=self.request(self.body('unavailable',delay=20000))
        stop=self.packet('da','stop',line='own')
        source=self.path/'destination.sqlite'
        missing=self.path/'offline'
        source.rename(missing)
        try:
            with self.assertRaises((FileNotFoundError,Unavailable)):
                self.r.response(create)
            deposit=Entrance(self.path).leave(stop)
            self.assertEqual(deposit['entry'],'unconfirmed')
        finally:
            missing.rename(source)
        disk=Register(self.path,self.d.pw)
        disk.reconcile()
        self.assertIsNone(disk.receipt(digest(create)))
        self.assertTrue(receipt_ok(disk.receipt(digest(stop)),self.r.pins['services'][0],self.r.book,stop))
        self.assertFalse(self.s()['arrivals'])
        self.assertFalse(self.s()['manifest'])
        self.assertFalse(self.s()['entries'])
        self.assertIn(hold,self.s()['failures'])
        result=self.caller(self.packet('a','protective-copy',line='own'))
        self.assertTrue(result['held'])
        self.assertEqual(result['latest'],digest(stop))

    def test_local_evidence_does_not_open_parked_restore_confirmation_or_case_terms(self):
        for question in ('u-051','u-054','u-058','u-057','u-047','Completion'):
            command=self.packet('operator','parked',question=question)
            self.assertEqual(self.caller(command,'parked'),{})
            self.assertEqual(self.r.receipt(digest(command))['body']['reason'],question)
        self.assertFalse(self.s()['manifest'])
        self.assertFalse(self.s()['entries'])

    def test_interrupted_review_vote_and_entry_leave_only_the_committed_attempts(self):
        class Interrupted(Register):
            def _append(self,*args):
                super()._append(*args)
                raise OSError('interrupted before commit')
        broken=Interrupted(self.path,self.d.pw)

        def abort(packet):
            before=self.r.audit()
            with self.assertRaisesRegex(OSError,'interrupted before commit'):
                broken.response(packet)
            self.assertEqual(Register(self.path,self.d.pw).audit(),before)
            self.assertIsNone(self.r.receipt(digest(packet)))

        b=self.body('atomic',delay=5500)
        row=b['batch'][0]
        create=self.request(b)
        abort(create)
        self.assertFalse(self.s()['arrivals'])
        self.assertFalse(self.s()['tickets'])
        a=self.caller(create)['ask']
        read=self.packet('da','review-ask',ask=a)
        abort(read)
        self.assertNotIn(digest(read),self.s()['review'])
        self.assertNotIn(digest(read),self.s()['ceremonies'])
        review=self.caller(read)
        vote=dict(ask=a,review=review['review'],shown=digest(review['view']),until=row['until']+1000)
        after(max(0,review['step']['earliest']+10-wall()))
        self.d.guard('a','yes',review['review'],vote)
        choice=self.packet('da','yes',**vote)
        abort(choice)
        self.assertFalse(self.s()['review'][digest(read)]['used'])
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.caller(choice)
        self.caller(choice,'refused')
        self.assertEqual(self.s()['asks'][a]['votes'][self.k('a')]['act'],digest(choice))
        self.act('requester','commit',ask=a,basis=review['view']['authority'])
        after(max(0,row['earliest']+50-wall()))
        attempted=self.delivery(a,row)
        abort(attempted)
        account=self.inspect()
        self.assertFalse(account['reconciliation']['deliveryAttempts'])
        self.assertEqual(account['wholeLocalAccount']['unresolved'],1)
        self.caller(attempted)
        self.assertEqual(self.inspect()['wholeLocalAccount']['attempts'],1)
        self.assertEqual(len(self.s()['entries']),1)

    def test_overlapping_reference_across_signers_and_a_reused_private_nonce(self):
        ref=self.fact()
        request=self.request(self.body('shared',delay=18000,premises=[ref]))
        self.caller(request)
        identifier=request['body']['id']
        def shared(name,op,**data):
            body=self.packet(name,op,**data)['body']
            return self.d.keys[name].sign('act',{**body,'id':identifier})
        correction=shared('supplier','supply',line='own',text='Correction.',until=wall()+60000,
                          changedFrom=ref,sources=[])
        objection=shared('da','dispute',line='own',subject=ref,targets=['act'],timing='now')
        stop=shared('a','stop',line='own')
        for p in (correction,objection,stop):
            self.caller(p)
        self.assertIn(digest(objection),self.s()['facts'][ref]['objections'])
        self.assertEqual(self.s()['facts'][digest(correction)]['changedFrom'],ref)
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(stop))
        self.assertEqual(self.s()['asks'][digest(request)]['state'],'closed')
        reused=shared('da','stop',line='north')
        self.caller(reused,'refused')
        self.assertEqual(self.r.receipt(digest(reused))['body']['reason'],'already presented')
        self.assertFalse(self.s()['no']['north'])
        fresh=self.packet('da','stop',line='north')
        self.caller(fresh)
        self.assertEqual(self.s()['no']['north'][self.k('a')],digest(fresh))
