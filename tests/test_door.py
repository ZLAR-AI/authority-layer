from concurrent.futures import ThreadPoolExecutor

from authority import door, Register, Unavailable, verifies
from authority.codec import digest, wall, encode, private_read
from authority.record import WindowLost, sample, ordered
from tools.withhold import source
from .common import Live, after


class Hearing(Live):
    def test_the_standing_gate_receives_when_both_work_and_storage_are_busy(self):
        target=dict(target=self.k('a'),mode='incapacity')
        packet=self.packet('bell','knock',**target)
        closed=self.path/'destination.sqlite'
        inactive=self.path/'away'
        closed.rename(inactive)
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                with ordered(self.path):
                    lodged=pool.submit(self.r.lodge_knock,packet).result(timeout=10)
                    wrong=self.r.lodge_knock(self.packet('stranger','knock',**target))
                    self.assertFalse(wrong['body']['standing'])
                    self.assertTrue(verifies(lodged,self.r.pins['services'][0],'door-receipt'))
                    mark=lodged['body']['received']
                    self.assertTrue(lodged['body']['standing'])
                    self.assertFalse(lodged['body']['determination'])
                    self.assertEqual(lodged['body']['charge'],0)
                    self.assertEqual(len(door.snapshot(self.r)),2)
                    for name in door.snapshot(self.r):
                        raw=private_read(self.path/'arrivals'/'pending'/name)
                        self.assertNotIn(packet['by'].encode(),raw)
                        self.assertNotIn(digest(packet).encode(),raw)
        finally:
            inactive.rename(closed)
        after(45)
        actual=Register(self.path,self.d.pw)
        actual.reconcile()
        self.assertFalse(door.snapshot(actual))
        s,rows=source(actual)
        case,=s['cases'].values()
        self.assertEqual(case['at'],mark)
        self.assertEqual(case['state'],'open')
        self.assertEqual(len(case['queue']),1)
        self.assertTrue(any(m['event']=='without standing' for m in s['motions'][self.k('a')]))
        heard=[v for v in rows if v['act'].get('kind')=='arrival']
        self.assertEqual(len(heard),2)
        self.assertLess(mark,heard[0]['clocks'][0])
        for data in (packet['by'],packet['body']['id'],packet['signature'],digest(packet),self.k('stranger')):
            self.assertNotIn(data.encode(),encode(heard))

    def test_a_knock_arriving_during_the_tentative_finding_leaves_only_a_provisional_answer(self):
        case=self.case()
        requested=self.packet('voice','check-answer',**self.reply_data(case))
        knock=self.packet('bell','knock',target=self.k('a'),mode='incapacity')
        submitter=self.r
        class Interleaved(Register):
            seen=None
            def _one(self,*args,**kw):
                result=super()._one(*args,**kw)
                if result[2]['body']['request']==digest(requested) and self.seen is None:
                    if result[2]['body']['status']!='ok':
                        raise AssertionError('no tentative verdict')
                    self.seen=submitter.lodge_knock(knock)
                return result
        worker=Interleaved(self.path,self.d.pw)
        receipt=worker.submit(requested)['body']
        self.assertEqual(receipt['status'],'held')
        self.assertTrue(receipt['result']['provisional'])
        self.assertFalse(self.s()['findings'])
        self.assertFalse(self.s()['consequences'])
        observed=self.act('a','check-state',check=case['check'])
        self.assertTrue(observed['waiting'])
        self.assertEqual(observed['toProcess'],1)
        self.assertEqual(observed['knocks'][0]['at'],worker.seen['body']['received'])
        self.assertEqual(observed['openedAt'],case['openedAt'])
        self.assertEqual(observed['waitingFrom'],worker.seen['body']['received'])
        self.assertEqual(receipt['result']['waitingFrom'],observed['waitingFrom'])
        self.assertEqual(self.r.receipt(digest(requested))['body'],receipt)

    def test_foreground_duty_releases_the_due_reservation_without_a_personal_appeal(self):
        b=self.body(delay=1550,window=2050)
        self.approve(b)
        last=b['batch'][0]['until']
        self.assertLess(wall(),last)
        summary=self.r.attend(last+2000)
        self.assertFalse(summary['authority'] or summary['continuing'])
        self.assertGreaterEqual(summary['passes'],2)
        entry,=self.s()['entries']
        self.assertGreaterEqual(entry['at'],last)
        self.assertEqual(entry['kind'],'released')
        self.assertEqual(self.s()['exposure']['own']['held'],0)
        self.assertTrue(any(r['kind']=='destination entry' and r['disposition']=='released'
                            for r in self.s()['notices'][self.k('a')]))

    def test_an_older_real_observation_at_last_check_is_a_durable_hold_after_reopening(self):
        b=self.body(delay=1800,window=22000)
        a=self.approve(b)
        row=b['batch'][0]
        earlier=sample()
        class InterruptedClock(Register):
            def _confirm_window(self,state,body,clocks,limits):
                if not earlier[0]<clocks[0]:
                    raise AssertionError('the earlier observation must precede this attempt')
                raise WindowLost('time uncertain during entry',clocks,earlier,row['until'])
        probe=InterruptedClock(self.path,self.d.pw)
        after(max(0,row['earliest']+40-wall()))
        p=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        with self.assertRaisesRegex(Unavailable,'time uncertain'):
            probe.submit(p)
        disk=Register(self.path,self.d.pw)
        self.assertEqual(disk.audit()['localReplay'],'matched')
        s=self.s()
        self.assertFalse(s['clock'])
        self.assertEqual(set(f['line'] for f in s['failures'].values()),set(self.t['lines']))
        self.assertEqual(s['exposure']['own']['held'],0)
        entry,=s['entries']
        self.assertEqual((entry['kind'],entry['why']),('released','time failed'))
        self.assertIsNone(disk.receipt(digest(p)))
        self.send(p,'refused')
        self.assertTrue(self.s()['failures'])
        self.assertEqual(len(self.s()['entries']),1)


class ChosenLimits(Live):
    def configure(self,t):
        t['lines']['own'].update(mode='private-pin',bound={self.k('a'):1},beneficiaries=[self.k('a')])

    def test_explicit_interruption_bound_applies_even_to_a_reversible_pin(self):
        b=self.body(delay=2000)
        b['batch'][0]['recipient']=self.k('a')
        a=self.approve(b)
        next_one=self.body('second',delay=6000)
        next_one['batch'][0]['recipient']=self.k('a')
        other=self.offer(next_one)
        view=self.act('da','review-ask',ask=other)['view']
        self.assertEqual(view['yourInterruptionLimit'],1)
        self.assertEqual(view['results'][0]['onIsolation'],0)
        proposed=self.vote(other,next_one)
        self.act('requester','commit','held',ask=other,basis=proposed)
        self.assertEqual(self.d.last['reason'],'no remaining interruption allowance')
        self.enter(a,b)
        self.assertEqual(self.s()['exposure']['own']['bound'],1)
        self.act('da','stop',line='own')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','reversed'])
        self.assertEqual(len(self.s()['manifest']),2)


class LastObservation(Live):
    def test_commit_and_last_door_observation_share_one_place_in_the_arrival_order(self):
        import contextlib
        import fcntl
        case=self.case()
        observed=[]
        book=self.path
        filename=book/'arrivals'/'order'

        def probe(phase):
            with filename.open('rb') as other:
                try:
                    fcntl.flock(other,fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    observed.append(phase)
                    return
                fcntl.flock(other,fcntl.LOCK_UN)
                raise AssertionError('admission order ended early')

        class Probe(Register):
            @contextlib.contextmanager
            def _connection(worker):
                with super()._connection() as db:
                    worker.done=False
                    yield db
                    if worker.done:
                        self.assertTrue(db.in_transaction)
                        probe('immediately before commit')
                if worker.done:
                    probe('immediately after commit')
            def _one(worker,*args,**kw):
                result=super()._one(*args,**kw)
                if result[2]['body']['status']=='ok' and result[2]['body']['request']==digest(packet):
                    worker.done=True
                return result

        packet=self.packet('voice','check-answer',**self.reply_data(case))
        worker=Probe(book,self.d.pw)
        result=worker.submit(packet)['body']
        self.assertEqual(result['status'],'ok')
        self.assertEqual(observed,['immediately before commit','immediately after commit'])
        receipt=self.r.lodge_knock(self.packet('bell','knock',target=self.k('a'),mode='incapacity'))
        self.assertTrue(receipt['body']['standing'])
        self.apply(result['result'],want='held')
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])
        self.assertFalse(door.snapshot(self.r))
