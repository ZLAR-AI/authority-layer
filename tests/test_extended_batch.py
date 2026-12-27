from copy import deepcopy
import shutil
import subprocess
import sys

from authority.codec import digest, encode, parse, private_read, Unavailable, wall, write_new
from authority.record import Entrance, Register, receipt_ok
from .common import HOME, Live, after
from .test_admission import Concurrent


class Batches(Live):
    def delivery(self,a,row):
        return self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))

    def recovered(self,packet):
        disk=Register(self.path,self.d.pw)
        proof=disk.receipt(digest(packet))
        self.assertTrue(receipt_ok(proof,disk.pins['services'][0],disk.book,packet))
        self.assertEqual(proof['body']['status'],'ok')
        return proof['body']

    def interrupted(self,mode,packet):
        path=self.path.parent/(mode+digest(packet))
        write_new(path,encode(packet))
        proc=subprocess.run([sys.executable,'-B','-m','tests.child',str(self.path),mode,str(path)],
                            cwd=HOME,input=self.d.pw+b'\n',capture_output=True,timeout=60)
        self.assertEqual(proc.returncode,{'crash':71,'no-reply':72}[mode],proc.stderr[:400])
        self.assertFalse(proc.stdout)

    def test_one_review_three_named_recipient_entries_and_no_substitution(self):
        b=self.body('pages',batch=3,delay=3000)
        first,second,third=b['batch']
        second['recipient']=self.k('recipient2')
        third['until']+=10000
        self.offer({**b,'path':'south'},want='refused')
        a=self.offer(b)
        self.act('requester','commit','held',ask=a,basis=digest(b))
        self.assertFalse(self.s()['manifest'])
        basis=self.vote(a,b)
        answer=self.act('requester','commit',ask=a,basis=basis)
        self.assertEqual([x['lastPossibleEntry'] for x in answer['recall']],[r['until'] for r in b['batch']])
        self.assertEqual(self.offer({**b,'occurrence':'alias'}),a)
        changed=deepcopy(b)
        changed['batch'][1]['text']='replacement'
        self.offer(changed,want='refused')
        self.assertEqual(self.d.last['reason'],'occurrence or entry already bound')
        self.enter(a,b,want='held',atEntry=False)
        after(max(0,first['earliest']+30-wall()))
        for key,value in [('id','other'),('recipient',self.k('recipient2')),('units',2),
                          ('text','new'),('earliest',first['earliest']-1),('until',third['until'])]:
            self.act('courier','deliver','refused',ask=a,row=first['id'],content=digest({**first,key:value}))
        self.assertFalse(self.s()['entries'])
        for row in (third,first,second):
            self.send(self.delivery(a,row))
            self.assertEqual(self.d.last['entries'],[row['id']])
            who=self.d.lookup[row['recipient']]
            self.assertEqual(self.act(who,'read-shelf',row=row['id'])['content'],row['text'])
        self.act('recipient','read-shelf','refused',row=second['id'])
        s=self.s()
        self.assertEqual(len(s['asks']),1)
        self.assertEqual(sum(x['kind']=='review' for x in s['asks'][a]['traces']),1)
        self.assertEqual([e['kind'] for e in s['entries']],['fulfilled']*3)
        self.assertEqual({tuple(e['authority']) for e in s['entries']},
                         {tuple(s['manifest'][first['id']]['yeses'].values())})
        self.assertEqual((s['exposure']['own']['used'],s['exposure']['own']['held']),(3,0))
        self.assertFalse(self.r.outstanding()['body']['unresolved'])

    def test_stop_arrival_at_every_cut_closes_only_remaining_rows_across_reopening(self):
        for count in range(4):
            b=self.body('cut'+str(count),batch=3,delay=1800)
            a=self.approve(b)
            rows=b['batch']
            packets=[self.delivery(a,r) for r in rows]
            stop=self.packet('da','stop',line='own')
            after(max(0,rows[0]['earliest']+40-wall()))
            for packet in packets[:count]:
                self.send(packet)
            self.assertEqual(self.s()['exposure']['own']['held'],3-count)
            Entrance(self.path).leave(stop)
            if count<3:
                self.send(packets[count],'refused')
            else:
                self.r.reconcile()
            proof=self.recovered(stop)
            self.assertEqual(proof['entries'],[r['id'] for r in rows[count:]])
            previous={e['row']:e for e in proof['result']['earlierEntries']}
            for r in rows[:count]:
                self.assertEqual(previous[r['id']]['stopComparedToEntry'],'earlier')
                self.assertIsNone(previous[r['id']]['inFlightAtEntry'])
                self.assertFalse(previous[r['id']]['transmissionEstablished'])
            s=self.s()
            self.assertEqual([s['entries'][s['done'][r['id']]]['kind'] for r in rows],
                             ['fulfilled']*count+['released']*(3-count))
            self.assertEqual(s['exposure']['own']['held'],0)
            self.assertEqual(s['exposure']['own']['used'],sum(range(count+1)))
            self.reconsider()
            for row in rows:
                self.send(self.delivery(a,row),'refused')
            self.assertEqual(self.s()['entries'],s['entries'])
            self.assertFalse(self.r.outstanding()['body']['unresolved'])

    def test_exit_during_and_after_reservation_delivery_and_stop_recover_exact_receipts(self):
        b=self.body('resume',batch=3,delay=5500,window=90000)
        a=self.offer(b)
        commit=self.packet('requester','commit',ask=a,basis=self.vote(a,b))
        self.interrupted('crash',commit)
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.s()['exposure']['own']['held'],0)
        self.assertIsNone(self.r.receipt(digest(commit)))
        self.interrupted('no-reply',commit)
        self.assertEqual(self.recovered(commit)['result']['rows'],[r['id'] for r in b['batch']])
        self.assertEqual(self.s()['exposure']['own']['held'],3)
        row=b['batch'][0]
        packet=self.delivery(a,row)
        after(max(0,row['earliest']+30-wall()))
        self.interrupted('crash',packet)
        self.assertIsNone(self.r.receipt(digest(packet)))
        self.assertEqual(len(self.r.outstanding()['body']['unresolved']),3)
        self.assertFalse(self.s()['entries'])
        self.interrupted('no-reply',packet)
        self.assertEqual(self.recovered(packet)['entries'],[row['id']])
        stop=self.packet('a','stop',line='own')
        self.interrupted('crash',stop)
        self.assertFalse(self.s()['no']['own'])
        self.assertEqual(len(self.r.outstanding()['body']['unresolved']),2)
        self.interrupted('no-reply',stop)
        self.assertEqual(self.recovered(stop)['entries'],[r['id'] for r in b['batch'][1:]])
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(stop))
        self.assertEqual(self.act('recipient','read-shelf',row=row['id'])['content'],row['text'])
        for r in b['batch']:
            self.send(self.delivery(a,r),'refused')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','released','released'])
        self.assertEqual(self.s()['exposure']['own']['used'],1)
        self.assertFalse(self.r.outstanding()['body']['unresolved'])

    def test_lost_entry_reply_survives_missing_witness_and_expiry_of_the_other_row(self):
        b=self.body('late',batch=2,delay=1800,window=4300)
        a=self.approve(b)
        first,second=b['batch']
        p=self.delivery(a,first)
        late=self.delivery(a,second)
        after(max(0,first['earliest']+30-wall()))
        self.interrupted('no-reply',p)
        witness=self.path/'witness.sqlite'
        hidden=witness.with_suffix('.absent')
        witness.rename(hidden)
        try:
            with self.assertRaises((FileNotFoundError,Unavailable)):
                self.r.receipt(digest(p))
            with self.assertRaises((FileNotFoundError,Unavailable)):
                self.r.submit(late)
            after(max(0,second['until']+40-wall()))
        finally:
            hidden.rename(witness)
        self.assertEqual(self.recovered(p)['entries'],[first['id']])
        self.assertFalse(self.s()['no']['own'])
        self.assertEqual(self.s()['exposure']['own']['held'],1)
        disk=Register(self.path,self.d.pw)
        disk.reconcile()
        self.send(late,'refused')
        self.assertEqual(self.recovered(p)['entries'],[first['id']])
        self.act('a','release','refused',ask=a,row=first['id'])
        self.assertEqual(self.act('recipient','read-shelf',row=first['id'])['content'],first['text'])
        s=self.s()
        self.assertEqual([(e['id'],e['kind']) for e in s['entries']],
                         [(first['id'],'fulfilled'),(second['id'],'released')])
        self.assertEqual(s['entries'][1]['why'],'expired at receiver')
        self.assertEqual((s['exposure']['own']['held'],s['exposure']['own']['used']),(0,1))
        self.assertFalse(disk.outstanding()['body']['unresolved'])

    def test_crash_during_membership_change_preserves_all_or_none_of_the_prior_votes(self):
        b=self.body('changed',delay=2200)
        a=self.approve(b)
        before=self.s()
        change=self.packet('requester','affects',line='own',person=self.k('c'),evidence='another reader')
        self.interrupted('crash',change)
        self.assertEqual(before,self.s())
        self.interrupted('no-reply',change)
        self.assertFalse(self.recovered(change)['result']['priorVotes'])
        s=self.s()
        self.assertEqual(s['changes'][-1]['basis'],digest(change))
        self.assertEqual(s['controls']['own']['extra'],[self.k('c')])
        self.assertFalse(s['asks'][a]['votes'])
        self.assertEqual(before['manifest'],s['manifest'])
        self.enter(a,b,want='held')
        self.vote(a,b)
        self.enter(a,b,want='held')
        self.vote(a,b,'dc')
        self.enter(a,b)
        self.assertEqual(self.s()['entries'][0]['sizeAtEntry'],2)

    def test_withdrawal_survives_a_hold_clearance_and_device_replacement(self):
        b=self.body('through',batch=2,delay=2600)
        a=self.approve(b)
        first,second=b['batch']
        old=self.delivery(a,first)

        def verify_change(label,action):
            path=self.path.parent/label
            shutil.copytree(self.path,path)
            result=action()
            older=Register(path,self.d.pw)
            latest=parse(private_read(self.path/'retained'))
            self.assertFalse(older.compare(latest))
            shutil.copyfile(self.path/'retained',path/'retained')
            with self.assertRaises(Unavailable):
                Register(path,self.d.pw).audit()
            return result

        hold=verify_change('before-hold',lambda:
                self.act('a','raise-failure',line='own',evidence='missing confirmation'))['hold']
        self.enter(a,b,i=1,want='held')
        withdrawal=self.packet('a','release',ask=a,row=first['id'])
        self.assertEqual(self.s()['exposure']['own']['held'],2)
        verify_change('before-release',lambda:self.send(withdrawal))
        self.assertEqual(self.recovered(withdrawal)['entries'],[first['id']])
        self.assertEqual(self.s()['exposure']['own']['held'],1)
        self.reconsider(hold=hold)
        self.enter(a,b,i=1,want='held')
        self.vote(a,b)
        self.send(old,'refused')
        accepted=self.delivery(a,second)
        verify_change('before-entry',lambda:self.send(accepted))
        self.act('a','report-loss')
        verify_change('before-retirement',self.replacement)
        self.assertIn(self.k('da'),self.s()['retired'])
        self.act('da','stop','refused',line='own')
        self.assertEqual(self.recovered(accepted)['entries'],[second['id']])
        self.send(accepted,'refused')
        self.enter(a,b,want='refused')
        self.assertEqual([r['kind'] for r in self.s()['entries']],['released','fulfilled'])
        self.assertEqual(self.act('recipient','read-shelf',row=second['id'])['content'],second['text'])


class Ordering(Concurrent):
    def configure(self,t):
        t['lines']['own'].update(capacity=5,bound={self.k('a'):5})

    def test_competing_whole_reservations_cannot_both_take_the_last_three_of_five(self):
        jobs=[]
        for name in ('left','right'):
            b=self.body(name,units=3,delay=15000)
            a=self.offer(b)
            jobs.append(self.packet('requester','commit',ask=a,basis=self.vote(a,b)))
        winner,loser=self.compete(jobs)
        self.assertEqual((winner['status'],loser['status'],loser['reason']),('ok','held','limit reached'))
        s=self.s()
        self.assertEqual(list(s['manifest']),winner['result']['rows'])
        self.assertEqual((s['exposure']['own']['held'],s['exposure']['own']['bound']),(3,3))
        row,=winner['result']['rows']
        retire=self.packet('a','release',ask=s['manifest'][row]['ask'],row=row)
        waiting=next(p['body']['data'] for p in jobs if digest(p)==loser['request'])
        self.act('requester','commit','held',**waiting)
        self.assertEqual(self.d.last['reason'],'limit reached')
        self.send(retire)
        self.assertEqual(self.d.last['entries'],[row])
        self.assertEqual(self.s()['exposure']['own']['held'],0)
        self.act('requester','commit',**waiting)
        self.assertEqual(self.s()['exposure']['own']['held'],3)
        self.assertEqual(self.s()['entries'][0]['kind'],'released')

    def test_competing_withdrawal_and_entry_leave_one_immutable_disposition(self):
        b=self.body('race',delay=1800)
        a=self.approve(b)
        row=b['batch'][0]
        release=self.packet('a','release',ask=a,row=row['id'])
        deliver=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        after(max(0,row['earliest']+30-wall()))
        first,second=self.compete([release,deliver])
        self.assertEqual((first['status'],second['status']),('ok','refused'))
        self.assertEqual((first['entries'],second['entries']),([row['id']],[]))
        consumed=first['request']==digest(deliver)
        self.enter(a,b,want='refused')
        self.act('a','release','refused',ask=a,row=row['id'])
        s=self.s()
        entry,=s['entries']
        self.assertEqual(entry['kind'],'fulfilled' if consumed else 'released')
        self.assertEqual((s['exposure']['own']['held'],s['exposure']['own']['used']),(0,int(consumed)))
        self.act('recipient','read-shelf','ok' if consumed else 'refused',row=row['id'])

    def test_exact_same_signed_packet_raced_twice_keeps_the_first_signed_receipt(self):
        b=self.body('same',delay=1800)
        a=self.approve(b)
        row=b['batch'][0]
        p=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        after(max(0,row['earliest']+30-wall()))
        first,second=self.compete([p,p])
        self.assertEqual((first['status'],second['reason']),('ok','already presented'))
        self.assertEqual((first['entries'],second['entries']),([row['id']],[]))
        disk=Register(self.path,self.d.pw)
        receipt=disk.receipt(digest(p))
        self.assertTrue(receipt_ok(receipt,disk.pins['services'][0],disk.book,p))
        self.assertEqual(receipt['body'],first)
        self.assertEqual(disk.audit()['localEntries'],1)

    def test_membership_change_racing_entry_governs_in_destination_order(self):
        b=self.body('update',delay=1800)
        a=self.approve(b)
        row=b['batch'][0]
        change=self.packet('requester','affects',line='own',person=self.k('c'),evidence='additional reader')
        delivery=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        after(max(0,row['earliest']+30-wall()))
        first,second=self.compete([change,delivery])
        self.assertEqual(first['status'],'ok')
        if first['request']==digest(change):
            self.assertEqual(second['status'],'held')
            self.assertFalse(self.s()['entries'])
            self.assertFalse(self.s()['asks'][a]['votes'])
            self.vote(a,b)
            self.vote(a,b,'dc')
            self.enter(a,b)
            size=2
        else:
            self.assertEqual(second['status'],'ok')
            self.assertEqual(first['entries'],[row['id']])
            size=1
        s=self.s()
        self.assertEqual(s['controls']['own']['extra'],[self.k('c')])
        entry,=s['entries']
        self.assertEqual(entry['sizeAtEntry'],size)
        self.assertEqual(s['exposure']['own']['used'],1)


class ReceivingClock(Live):
    def test_final_deadline_rollback_and_first_durable_expiry_are_distinct(self):
        b=self.body('deadline',delay=2000,window=3900)
        a=self.approve(b)
        row=b['batch'][0]
        p=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        class SlowDisk(Register):
            def _confirm_window(self,*args):
                after(max(0,row['until']+50-wall()))
                return super()._confirm_window(*args)
        receiver=SlowDisk(self.path,self.d.pw)
        before=self.s()
        after(max(0,row['earliest']+30-wall()))
        with self.assertRaisesRegex(Unavailable,'window changed during entry'):
            receiver.submit(p)
        self.assertGreater(wall(),row['until'])
        disk=Register(self.path,self.d.pw)
        self.assertIsNone(disk.receipt(digest(p)))
        self.assertGreater(self.s()['times'][0],before['times'][0])
        self.assertGreater(self.s()['times'][0],row['until'])
        self.assertEqual(disk.audit()['localEntries'],1)
        observation=self.s()['events'][-1]
        self.assertEqual(observation['kind'],'crossing rolled back')
        self.assertEqual(observation['request'],digest(p))
        self.assertEqual(observation['observed'],self.s()['times'])
        self.send(p,'refused')
        self.assertEqual(self.d.last['entries'],[])
        self.assertGreater(self.s()['times'][0],row['until'])
        late=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        answer=Register(self.path,self.d.pw).submit(late)
        self.assertTrue(receipt_ok(answer,self.r.pins['services'][0],self.r.book,late))
        self.assertEqual((answer['body']['status'],answer['body']['entries']),('refused',[]))
        entry,=self.s()['entries']
        self.assertEqual((entry['kind'],entry['why']),('released','expired at receiver'))

    def test_both_entrances_absent_preserve_each_obligation_until_a_stop_can_arrive(self):
        pair=self.body('pair',path='counter',delay=3500,batch=2)
        a=self.approve(pair,('da','db'))
        self.assertEqual(self.offer({**pair,'path':'online','occurrence':'again'}),a)
        independent=self.body('other',delay=3500)
        other=self.approve(independent)
        self.act('requester','affects',line='north',person=self.k('c'),evidence='additional reader')
        stop=self.packet('b','stop',line='north')
        after(max(0,independent['batch'][0]['earliest']+30-wall()))
        paths=[self.path/n for n in ('first','second')]
        for path in paths:
            path.rename(path.with_suffix('.absent'))
        try:
            with self.assertRaises(Unavailable):
                self.enter(other,independent)
            with self.assertRaises(Unavailable):
                Entrance(self.path).leave(stop)
            self.assertFalse(self.s()['no']['north'])
            self.assertEqual(len(self.r.outstanding()['body']['unresolved']),3)
        finally:
            for path in paths:
                path.with_suffix('.absent').rename(path)
        self.enter(a,pair,want='held')
        Entrance(self.path).leave(stop)
        self.enter(a,pair,want='refused')
        self.enter(a,pair,i=1,want='refused')
        self.enter(other,independent)
        s=self.s()
        self.assertEqual([(e['id'],e['kind']) for e in s['entries']],
                         [('pair-0','released'),('pair-1','released'),('other-0','fulfilled')])
        self.assertEqual(s['no']['north'][self.k('b')],digest(stop))
        self.assertFalse(s['no']['own'])
        self.assertFalse(self.r.outstanding()['body']['unresolved'])
