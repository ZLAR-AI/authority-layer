from copy import deepcopy

from authority.codec import Unavailable, digest, wall
from authority.record import Register, WindowLost, receipt_ok
from tools.withhold import source, measure
from authority.window import replay
from authority.kernel import initial
from tests.common import Live, after


class Observations(Live):
    def test_successful_crossings_have_a_signed_checked_time_and_replay_discards_a_different_bound(self):
        b=self.body('live',delay=2000)
        a=self.approve(b)
        m=self.s()['manifest']['live-0']
        self.enter(a,b)
        r=Register(self.path,self.d.pw)
        s,events=source(r)
        matches=[e for e in events if e['act']['body']['op'] in ('commit','deliver')]
        self.assertEqual(len(matches),2)
        for e in matches:
            act=e['act']
            copy=r.receipt(digest(act))
            self.assertTrue(receipt_ok(copy,r.pins['services'][0],r.book,act))
            check=copy['body']['result']['window']
            self.assertEqual(check['admission'],e['clocks'])
            self.assertTrue(all(a<=b for a,b in zip(e['clocks'],check['observed'],strict=True)))
            self.assertLess(check['through'],check['expires'])
            self.assertIn('Storage completion time is unknown',check['meaning'])
        self.assertEqual(matches[0]['receipt']['body']['request'],m['commitment'])
        self.assertEqual(check['expires'],b['batch'][0]['until'])
        self.assertEqual(s['times'],check['observed'])
        prior=initial(r.pins)
        for e in events[:-1]:
            prior,_,_=replay(prior,e,None)
        for k in ('expires','through'):
            damaged=deepcopy(matches[1])
            damaged['receipt']['body']['result']['window'][k]+=1
            with self.assertRaisesRegex(Unavailable,'different deadline'):
                replay(deepcopy(prior),damaged,None)
        trial=measure(r,'two checks')
        self.assertGreater(trial['timing']['comparisons']['before met'],1)
        self.assertEqual(r.audit()['localEntries'],1)

    def test_a_delay_while_sealing_cannot_lose_the_only_delivery_attempt(self):
        body=self.body('delay',delay=2100,window=3800)
        ask=self.approve(body)
        row=body['batch'][0]
        class DelayAfterObservation(Register):
            def _seal(self,*args,**kw):
                head=super()._seal(*args,**kw)
                if kw.get('finish'):
                    after(max(0,row['until']+45-wall()))
                return head
        slow=DelayAfterObservation(self.path,self.d.pw)
        after(max(0,row['earliest']+40-wall()))
        p=self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))
        with self.assertRaisesRegex(WindowLost,'window changed'):
            slow.submit(p)
        disk=Register(self.path,self.d.pw)
        self.assertEqual(disk.audit()['localReplay'],'matched')
        self.assertIsNone(disk.receipt(digest(p)))
        report=self.inspect()
        attempt,=report['reconciliation']['deliveryAttempts']
        self.assertEqual(attempt['outcome'],'rolled back before entry')
        self.assertEqual(attempt['act'],digest(p))
        self.assertEqual(attempt['by'],p['by'])
        self.assertEqual(report['reconciliation']['receivedItems'],0)
        self.assertEqual(report['reconciliation']['releases'],1)
        self.assertEqual(report['wholeLocalAccount']['attempts'],1)
        self.assertLessEqual(attempt['at'],row['until'])
        self.send(p,'refused')
        second=self.inspect()
        self.assertEqual(second['wholeLocalAccount']['attempts'],2)
        first,retried=second['reconciliation']['deliveryAttempts']
        self.assertEqual(first['act'],retried['act'])
        self.assertNotEqual(first['attempt'],retried['attempt'])
        self.assertEqual(second['reconciliation']['receivedItems'],0)
        self.assertEqual(len(self.s()['entries']),1)
        trial=measure(disk,'aborted')
        self.assertIn('attempt.deliver',trial['powers'])
        self.assertIn('entry-aborted',trial['powers'])

    def test_real_reading_between_admission_and_stage_cannot_hide_a_backward_last_step(self):
        from unittest.mock import patch
        from authority.record import sample
        body=self.body('ordered',delay=2500,window=24000)
        ask=self.approve(body)
        row=body['batch'][0]
        after(max(0,row['earliest']+40-wall()))
        p=self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))
        admission=sample()
        after(12)
        between=sample()
        after(13)
        staged=sample()
        self.assertTrue(all(a<b<c for a,b,c in zip(admission,between,staged,strict=True)))
        with patch('authority.record.sample',side_effect=[admission,staged,between]):
            with self.assertRaisesRegex(WindowLost,'time uncertain'):
                self.r.submit(p)
        disk=Register(self.path,self.d.pw)
        s,events=source(disk)
        self.assertEqual(disk.audit()['localReplay'],'matched')
        self.assertIsNone(disk.receipt(digest(p)))
        self.assertFalse(s['clock'])
        self.assertEqual(s['times'],staged)
        aborted,=[e['act']['body']['data'] for e in events if e['act']['body']['op']=='entry-aborted']
        self.assertEqual([aborted[k] for k in ('began','staged','observed')],[admission,staged,between])
        release,=s['entries']
        self.assertEqual((release['kind'],release['why']),('released','time failed'))
        self.assertEqual(set(f['line'] for f in s['failures'].values()),set(self.t['lines']))
        self.assertEqual(s['exposure']['own']['held'],0)
        result=self.inspect()
        self.assertEqual(result['wholeLocalAccount']['attempts'],1)
        self.assertEqual(result['reconciliation']['receivedItems'],0)
        self.send(p,'refused')
        self.assertEqual(self.s()['entries'],[release])
        self.assertEqual(measure(disk,'staged reversal')['timing']['rolledBack'],1)

    def test_successful_last_reading_is_the_next_events_floor_after_reopening(self):
        from unittest.mock import patch
        from authority.record import sample
        body=self.body('latest',delay=2400,window=33000)
        ask=self.approve(body)
        row=body['batch'][0]
        after(max(0,row['earliest']+40-wall()))
        packet=self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))
        first=sample()
        after(11)
        next_one=sample()
        after(12)
        wrong=sample()
        after(13)
        final=sample()
        with patch('authority.record.sample',side_effect=[first,next_one,final]):
            self.send(packet)
        disk=Register(self.path,self.d.pw)
        self.assertEqual(disk.audit()['localReplay'],'matched')
        evidence=disk.receipt(digest(packet))['body']['result']['window']
        self.assertEqual([evidence[k] for k in ('admission','staged','observed')],[first,next_one,final])
        self.assertEqual(self.s()['times'],final)
        self.assertTrue(all(a<b<c for a,b,c in zip(next_one,wrong,final,strict=True)))
        with patch('authority.record.sample',side_effect=[wrong]):
            disk.submit(self.packet('a','scope'))
        s=self.s()
        self.assertFalse(s['clock'])
        self.assertEqual(s['times'],final)
        self.assertTrue(s['failures'])
        self.assertEqual([x['kind'] for x in s['entries']],['fulfilled'])
        self.assertEqual(disk.audit()['localReplay'],'matched')
