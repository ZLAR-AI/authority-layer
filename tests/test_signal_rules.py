from contextlib import contextmanager
import hashlib

from authority.codec import digest, encode, private_read, verifies, Invalid, Unavailable, wall
from authority.enrollment import review_material
from authority.record import Entrance, PATHS
from authority.routing import StopScreen
from .common import Live, after


class Hearing(Live):
    @contextmanager
    def withheld(self,*items):
        moved=[]
        try:
            for name in items:
                item=self.path/name
                hidden=self.path.parent/('away-'+item.parent.name+'-'+item.name)
                item.rename(hidden)
                moved.append((item,hidden))
            yield
        finally:
            for item,hidden in reversed(moved):
                hidden.rename(item)

    def caller(self,name,op,status='ok',**data):
        packet=self.packet(name,op,**data)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['status'],body['request']),(status,digest(packet)))
        return body['result']

    def files(self):
        return {p.relative_to(self.path):(p.stat().st_mtime_ns,hashlib.sha256(p.read_bytes()).digest())
                for p in self.path.rglob('*') if p.is_file()}

    def inbox(self,key='a'):
        return self.d.bells[key].listen(self.path,self.r.book)

    def challenge(self,ref,who='auditor',line='own'):
        return self.packet(who,'dispute',line=line,subject=ref,targets=['use'],timing='on use')

    def test_local_open_across_an_entry_boundary_changes_no_journal_clock_or_route(self):
        body=self.body('open','online',delay=2100,batch=2)
        first,last=body['batch']
        ask=self.offer(body)
        review=self.packet('da','review-ask',ask=ask)
        reply=self.r.response(review)
        screen=StopScreen.from_review(self.r.pins,review,reply,first['id'])
        terms=self.vote(ask,body)
        self.vote(ask,body,'db')
        self.act('requester','commit',ask=ask,basis=terms)
        self.enter(ask,body,want='held',atEntry=False)
        self.assertLess(self.d.last['at'],first['earliest'])
        before=self.caller('requester','show-work',ask=ask)
        self.assertEqual(screen.open()['effectUntil'],first['until'])
        state=self.s()
        files=self.files()
        for edge in (first['earliest'],first['earliest']+40):
            for _ in range(64):
                opened=screen.open()
                self.assertEqual(opened['button'],'Stop the next action')
                opened.update(button='unsent',effectUntil=0)
            after(max(0,edge-wall()))
            self.assertEqual(screen.open()['effectUntil'],first['until'])
            self.assertEqual(files,self.files())
            self.assertEqual(self.s(),state)
        self.assertEqual(self.caller('requester','show-work',ask=ask),before)
        self.enter(ask,body,atEntry=False)
        arrived=self.s()['entries'][0]
        self.assertGreaterEqual(arrived['at'],first['earliest'])
        self.assertLess(arrived['at'],first['until'])
        after(self.t['limits']['tolerance']+5)
        before=self.s()
        stop=screen.sign(self.d.keys['da'])
        self.assertIn('not confirmed',screen.signed_view(stop)['delivery'])
        self.assertEqual(self.s(),before)
        self.send(stop)
        final=screen.check(self.d.keys['da'],stop,self.r.response)
        self.assertTrue(final['recordedStop'])
        self.assertEqual((final['state'],final['signedAt'],final['dispositionAt']),
                         ('entered',stop['body']['at'],arrived['at']))
        self.enter(ask,body,1,want='refused')
        self.assertEqual([(v['id'],v['kind']) for v in self.s()['entries']],
                         [(first['id'],'fulfilled'),(last['id'],'released')])

    def test_each_remaining_spool_carries_the_stop_and_only_a_reliant_holder_sees_release(self):
        body=self.body('closed','counter',delay=2300,batch=3)
        ask=self.approve(body,('da','db'))
        view=self.caller('requester','show-work',ask=ask)
        start=self.s()['seq']
        door=Entrance(self.path)
        stops=[]
        for missing in PATHS:
            with self.withheld(missing):
                stop=self.packet('db','stop',line='north')
                stops.append(digest(stop))
                deposit=door.leave(stop)
                self.assertEqual((deposit['copies'],deposit['effect']),(1,'unconfirmed'))
                self.r.reconcile()
                confirmation=self.r.confirmation(digest(stop))
                self.assertTrue(verifies(confirmation,self.r.pins['services'][2],'local-confirmation'))
                self.assertTrue(confirmation['body']['onTime'])
                self.assertEqual(confirmation['body']['signed'],stop['body']['at'])
        self.assertEqual(self.caller('requester','show-work',ask=ask),view)
        def notices(key):
            return self.caller(key,'account',sections=['notices'],since=start,order='forward')['sections']['notices']
        other=notices('a')
        released=[m for m in other if m['kind']=='destination entry']
        self.assertEqual([(m['row'],m['disposition']) for m in released],
                         [(r['id'],'released') for r in body['batch']])
        for hidden in [*stops,self.k('b'),self.k('db'),'first','second']:
            self.assertNotIn(hidden.encode(),encode(other))
        self.assertFalse(any(m['kind'] in ('destination entry','stop') for m in notices('c')))
        self.assertEqual([m['stop'] for m in notices('b') if m['kind']=='stop'],stops)
        for i in range(3):
            self.enter(ask,body,i,want='refused')
        self.assertEqual(self.s()['exposure']['north']['used'],0)
        self.assertFalse(self.s()['no']['own'])
        wanted=self.body('other',delay=1600)
        self.enter(self.approve(wanted),wanted)
        self.assertEqual(self.s()['exposure']['own']['used'],1)

    def test_no_access_costs_wanted_work_then_one_unheard_stop_loses_after_repair(self):
        body=self.body('normal',batch=3,delay=1800)
        ask=self.approve(body)
        row=body['batch'][0]
        after(max(0,row['earliest']+40-wall()))
        door=Entrance(self.path)
        with self.withheld(*PATHS):
            state=self.s()
            with self.assertRaises(Unavailable):
                self.enter(ask,body,atEntry=False)
            self.assertEqual(self.s(),state)
            screen=StopScreen(self.r.book,'own')
            self.assertEqual(screen.open()['button'],'Stop the next action')
            isolated=screen.sign(self.d.keys['da'])
            with self.assertRaises(Unavailable):
                door.leave(isolated)
            with self.assertRaises(Unavailable):
                self.enter(ask,body,atEntry=False)
            self.assertEqual(self.s(),state)
            self.assertFalse(any((self.path/'waiting').iterdir()))
            self.assertIsNone(self.r.confirmation(digest(isolated)))
        after(self.t['limits']['tolerance']+5)
        for i in range(3):
            self.enter(ask,body,i)
        entries=self.s()['entries']
        self.assertEqual([r['kind'] for r in entries],['fulfilled']*3)
        self.assertFalse(self.s()['no']['own'])
        self.assertEqual(self.s()['exposure']['own']['used'],3)
        late=self.send(isolated)
        self.assertEqual([(r['stopComparedToEntry'],r['inFlightAtEntry']) for r in late['earlierEntries']],
                         [('earlier',None)]*3)
        self.assertEqual(self.s()['entries'],entries)

    def test_one_missing_receiver_or_two_missing_copies_leave_no_affirmative_result(self):
        body=self.body('stranded','online',delay=1600)
        ask=self.approve(body,('da','db'))
        after(max(0,body['batch'][0]['earliest']+40-wall()))
        with self.withheld('destination.sqlite'):
            with self.assertRaises((Unavailable,FileNotFoundError)):
                self.enter(ask,body,atEntry=False)
            stop=self.packet('b','no',line='north')
            slip=Entrance(self.path).leave(stop)
            self.assertEqual((slip['entry'],slip['effect'],slip['copies']),('unconfirmed','unconfirmed',2))
        self.assertEqual(self.r.audit()['localEntries'],0)
        self.assertFalse(self.s()['no']['north'])
        key=digest(stop)
        with self.withheld('first/'+key):
            with self.withheld('second/'+key):
                with self.assertRaises(Unavailable):
                    self.enter(ask,body,atEntry=False)
                self.assertFalse(self.s()['no']['north'])
                self.assertIsNone(self.r.confirmation(key))
                self.assertFalse(self.s()['entries'])
        self.enter(ask,body,want='refused')
        self.assertEqual(self.s()['no']['north'][self.k('b')],key)
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        with self.withheld('personal.sqlite','witness.sqlite'):
            with self.assertRaises((Unavailable,FileNotFoundError)):
                self.r.confirmation(key)
        self.assertTrue(self.r.confirmation(key)['body']['onTime'])

    def test_ordinary_desk_silence_does_not_control_the_minimal_slot_or_create_merits(self):
        review=review_material(self.t,self.k('a'))
        self.assertTrue(any('contradiction slot' in r and 'shares' in r for r in review['terms']['tradeoffs']))
        ref=self.fact()
        objection=self.challenge(ref)
        door=Entrance(self.path)
        original=self.s()
        with self.withheld('destination.sqlite','desk.vault','order',*PATHS):
            for _ in range(12):
                self.assertEqual(door.signal(objection),
                                 dict(localSignal=True,deskReceipt=False,independence=False))
            self.assertEqual(self.inbox(),[dict(status='contradiction lodged',address=ref)])
            self.assertEqual(self.inbox('b'),[])
            slot=self.path/'signals'/digest(self.d.bells['a'].pub)
            encrypted=private_read(next(slot.iterdir()))
            for value in (ref,self.k('auditor'),objection['signature'],'on use'):
                self.assertNotIn(value.encode(),encrypted)
        self.assertEqual(self.s(),original)
        self.assertFalse(self.caller('a','retrieve',statement=ref,kind='examination')['view']['challenges'])
        response=self.r.response(objection)
        self.assertTrue(verifies(response,self.r.pins['services'][0],'caller-reply'))
        proof=response['body']['result']
        self.assertEqual((proof['objection'],proof['separateSignal'],proof['determination']),
                         (digest(objection),True,False))
        self.assertEqual(self.s()['objections'][digest(objection)]['by'],self.k('auditor'))
        self.caller('supplier','objection-note','refused',objection=digest(objection))
        self.caller('supplier','retrieve','refused',statement=ref,kind='examination')
        self.caller('supplier','choose-presentation','refused',basis='witness identity')
        self.caller('supplier','withdraw-dispute','refused',objection=digest(objection))
        view=self.caller('a','retrieve',statement=ref,kind='examination')['view']
        self.assertEqual(view['text'],original['facts'][ref]['text'])
        self.assertEqual(view['challenges'],[dict(object=ref,targets=['use'],disputed=True)])
        self.assertNotIn(self.k('auditor').encode(),encode(view))
        self.assertEqual(self.inbox(),[dict(status='contradiction lodged',address=ref)])
        self.assertFalse(self.s()['routeLedger'])

    def test_reported_loss_freeze_and_stale_witness_card_cannot_open_a_writer_slot(self):
        ref=self.fact()
        path=self.path/'signals'/'card'
        old=private_read(path)
        door=Entrance(self.path)
        stale=self.challenge(ref,'da')
        self.act('a','report-loss')
        with self.assertRaises(Invalid):
            door.signal(stale)
        self.send(stale,'held')
        now=private_read(path)
        try:
            path.write_bytes(old)
            with self.assertRaises(Invalid):
                door.signal(stale)
        finally:
            path.write_bytes(now)
        self.assertFalse(self.inbox())
        self.assertTrue(door.signal(self.challenge(ref,'a'))['localSignal'])
        self.act('a','begin-return',epoch=2,device=self.k('fresh'),proof=self.device_proof())
        self.act('a','contest-return','held',epoch=2,device=self.k('fresh2'),proof=self.device_proof(dev='fresh2'))
        for who in ('a','da','fresh','fresh2'):
            with self.assertRaises(Invalid):
                door.signal(self.challenge(ref,who))
        self.assertEqual(len(self.inbox()),1)
        self.assertTrue(door.signal(self.challenge(ref,'custodian'))['localSignal'])
        self.assertEqual(len(self.inbox()),2)
        self.assertFalse(self.s()['objections'])

    def test_group_writers_are_bound_to_their_actual_presentations_and_recipients(self):
        b=self.body('same','counter',delay=9000)
        one=self.offer(b)
        self.assertEqual(one,self.offer({**b,'path':'online','occurrence':'repeat'}))
        relation=self.caller('a','group-record',line='north')['relations'][-1]['id']
        self.assertNotIn(relation.encode(),private_read(self.path/'signals'/'card'))
        door=Entrance(self.path)
        def protest(who,line='north'):
            return self.packet(who,'challenge-group',line=line,relation=relation)
        for packet in (protest('requester','own'),protest('recipient2'),protest('auditor'),
                       protest('other'),protest('c'),self.challenge(relation,'auditor','north')):
            with self.assertRaises(Invalid):
                door.signal(packet)
        self.assertFalse(self.inbox())
        self.act('a','affects',line='north',person=self.k('c'),evidence='also receives the effect')
        for who in ('requester','recipient','dc'):
            packet=protest(who)
            self.assertTrue(door.signal(packet)['localSignal'])
            self.send(packet)
            self.assertTrue(self.r.confirmation(digest(packet))['body']['signalFiled'])
        for who in 'abc':
            self.assertEqual(self.inbox(who),[dict(status='contradiction lodged',address=relation)]*3)
        self.assertEqual(len(self.s()['equations'][relation]['objections']),3)

    def test_damaged_duplicate_cannot_confirm_filing_or_hide_another_signal(self):
        first=self.fact(line='north')
        second=self.fact('A different local statement.',line='north')
        packet=self.challenge(first,line='north')
        door=Entrance(self.path)
        self.assertTrue(door.signal(packet)['localSignal'])
        slot=self.path/'signals'/digest(self.d.bells['a'].pub)
        path=next(slot.iterdir())
        original=private_read(path)
        try:
            path.write_bytes(original[:-1])
            self.assertFalse(door.signal(packet)['localSignal'])
            self.send(packet)
            self.assertFalse(self.r.confirmation(digest(packet))['body']['signalFiled'])
            self.assertTrue(door.signal(self.challenge(second,line='north'))['localSignal'])
            self.assertCountEqual(self.inbox(),[{'status':'unreadable local signal'},
                                                dict(status='contradiction lodged',address=second)])
            self.assertEqual(len(self.inbox('b')),2)
            self.assertEqual(self.s()['warnings'][first],[digest(packet)])
        finally:
            path.write_bytes(original)
        self.assertEqual(len(self.inbox()),2)
        self.assertFalse(self.r.confirmation(digest(packet))['body']['signalFiled'])


class BoundedHearing(Live):
    def configure(self,t):
        t['lines']['own']['bound'][self.k('a')]=1
        t['lines']['east'].update(mode='private-pin',beneficiaries=[self.k('c')],bound={self.k('c'):None})

    def test_one_disclosure_consumes_its_whole_limit_and_a_pin_waits_for_actual_undo(self):
        disclosure=self.body('one',delay=1800)
        first=self.approve(disclosure)
        pin=self.body('pin','annex',delay=1800)
        pin['batch'][0]['recipient']=self.k('c')
        second=self.approve(pin,('dc',))
        stop=self.packet('c','stop',line='east')
        self.enter(first,disclosure)
        self.enter(second,pin)
        self.assertEqual(self.s()['exposure']['own']['bound'],1)
        self.approve(self.body('too-many',delay=2200),want='held')
        self.assertEqual(self.d.last['reason'],'no remaining interruption allowance')
        self.assertNotIn('too-many-0',self.s()['manifest'])
        door=Entrance(self.path)
        hidden=self.path/'destination.sqlite'
        saved=self.path.parent/'receiver'
        hidden.rename(saved)
        try:
            self.assertEqual(door.leave(stop)['effect'],'unconfirmed')
            with self.assertRaises((Unavailable,FileNotFoundError)):
                self.r.reconcile()
        finally:
            saved.rename(hidden)
        self.assertEqual(self.s()['notes']['pin-0']['state'],'pinned')
        self.assertIsNone(self.r.confirmation(digest(stop)))
        self.r.reconcile()
        self.assertEqual(self.s()['notes']['pin-0']['state'],'undone')
        self.assertEqual([x['kind'] for x in self.s()['entries']],['fulfilled','fulfilled','reversed'])
        self.assertFalse(self.act('c','pinned',line='east')['labels'])
        self.assertEqual(self.act('recipient','read-shelf',row='one-0')['content'],disclosure['batch'][0]['text'])
