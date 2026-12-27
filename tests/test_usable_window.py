from copy import deepcopy

from authority.client import accepted
from authority.codec import Invalid, digest, wall
from authority.work import try_duration
from .common import Live, after


class UsableWindow(Live):
    def review(self,ask):
        query=self.packet('da','review-ask',ask=ask)
        reply=self.r.response(query)
        review=accepted(self.r.pins,query,reply)
        altered=deepcopy(reply)
        altered['body']['result']['step']['timing']['coverThrough']-=1
        with self.assertRaises(Invalid):
            accepted(self.r.pins,query,altered)
        return review

    def choice(self,ask,review,until):
        return dict(ask=ask,review=review['review'],shown=digest(review['view']),until=until)

    def test_twenty_seconds_can_clear_the_floor_but_never_cover_this_request(self):
        body=self.body(delay=20000,window=45000)
        ask=self.offer(body)
        review=self.review(ask)
        step=review['step']
        timing=step['timing']
        end=body['batch'][0]['until']
        self.assertGreater(20000,timing['floorMs'])
        self.assertEqual(timing['firstSignAt'],step['earliest'])
        self.assertEqual(timing['lastSignAt'],review['view']['windows'][0]['budgetedSignBy']
                         -self.t['limits']['tolerance']-1)
        self.assertEqual(timing['coverThrough'],end)
        before=self.r.audit()
        for label in ('first','last'):
            sample=timing[label]
            at=timing[label+'SignAt']
            self.assertEqual(sample['shortest'],try_duration(timing,at,end-at))
            self.assertTrue(sample['shortest']['fitsTiming'])
            self.assertEqual(sample['shortest']['until'],end)
            self.assertEqual(sample['oneMsLess']['until'],end-1)
            self.assertFalse(sample['oneMsLess']['fitsTiming'])
            short=try_duration(timing,at,20000)
            self.assertFalse(short['fitsTiming'])
            self.assertIn('before the last possible entry',short['reason'])
            self.assertEqual(short['until'],at+20000)
            self.assertFalse(try_duration(timing,at,timing['maximumMs']+1)['fitsTiming'])
        self.assertEqual(before,self.r.audit())
        self.assertFalse(self.s()['asks'][ask]['votes'])
        after(max(0,step['earliest']+5-wall()))
        again=self.review(ask)
        self.assertEqual(again['view'],review['view'])
        self.assertGreater(again['step']['timing']['firstSignAt'],timing['firstSignAt'])
        self.act('da','yes','refused',**self.choice(ask,review,end-1))
        self.assertEqual(self.d.last['reason'],'your yes must cover the last possible entry')
        choice=self.choice(ask,review,end)
        self.d.guard('a','yes',review['review'],choice)
        packet=self.packet('da','yes',**choice)
        at=packet['body']['at']
        self.assertTrue(try_duration(timing,at,end-at)['fitsTiming'])
        self.assertEqual(self.send(packet)['until'],end)
        self.assertEqual(self.s()['asks'][ask]['votes'][self.k('a')]['until'],end)
        self.assertFalse(self.s()['manifest'])

    def test_a_second_look_needs_time_after_the_vote_and_the_review_can_end_first(self):
        w=self.t['limits']
        for delay in (20000,150000):
            body=self.body('large'+str(delay),units=30,delay=delay,window=200000)
            review=self.review(self.offer(body))
            self.assertTrue(review['view']['secondRequired'])
            step=review['step']
            timing=step['timing']
            wait=w['calm']+w['tolerance']
            self.assertEqual(timing['postVoteWaitMs'],wait)
            cutoff=review['view']['windows'][0]['budgetedSignBy']
            limit=min(cutoff-wait,step['until'])-w['tolerance']
            self.assertEqual(timing['lastSignAt'],limit-1)
            self.assertFalse(try_duration(timing,limit,200000)['fitsTiming'])
            self.assertFalse(try_duration(timing,step['earliest']-1,200000)['fitsTiming'])
            self.assertTrue(try_duration(timing,limit-1,200000)['fitsTiming'])
        self.assertFalse(any(a['kind']=='yes' for a in self.s()['authority'].values()))

    def test_too_late_is_visible_and_cannot_create_time_or_force_a_decision(self):
        body=self.body(delay=1200,window=45000)
        ask=self.offer(body)
        after(max(0,body['batch'][0]['earliest']-wall()))
        review=self.review(ask)
        timing=review['step']['timing']
        self.assertGreater(timing['firstSignAt'],timing['lastSignAt'])
        self.assertIsNone(timing['first'])
        self.assertIsNone(timing['last'])
        expired=try_duration(timing,wall(),45000)
        self.assertFalse(expired['fitsTiming'])
        self.assertEqual(expired['reason'],timing['reason'])
        choice=self.choice(ask,review,body['batch'][0]['until'])
        after(max(0,review['step']['earliest']+5-wall()))
        self.d.guard('a','yes',review['review'],choice)
        self.act('da','yes','held',**choice)
        self.assertEqual(self.d.last['reason'],'recall budget already spent')
        choice.pop('until')
        self.assertFalse(self.act('da','review-only',**choice)['decision'])
        self.assertFalse(self.s()['asks'][ask]['votes'] or self.s()['manifest'])

    def test_reserved_review_keeps_original_windows_but_covers_only_pending_entries(self):
        body=self.body(batch=3,delay=10000,window=50000)
        first,second,third=body['batch']
        first['until']-=20000
        third['until']-=10000
        ask=self.approve(body)
        manifest=self.s()['manifest']
        before=self.review(ask)
        timing=before['step']['timing']
        self.assertEqual(timing['coverThrough'],second['until'])
        self.assertEqual(timing['before'],first['until'])
        self.act('da','release',ask=ask,row=second['id'])
        self.act('da','release',ask=ask,row=first['id'])
        current=self.review(ask)
        self.assertEqual(current['view']['windows'],before['view']['windows'])
        remaining=current['step']['timing']
        self.assertEqual(remaining['coverThrough'],third['until'])
        self.assertEqual(remaining['lastSignAt'],third['until']-self.t['limits']['tolerance']-1)
        last=remaining['last']
        self.assertEqual(last['shortest']['durationMs'],current['view']['floorMs'])
        self.assertIn('minimum',last['oneMsLess']['reason'])
        self.assertEqual(self.s()['manifest'],manifest)

    def fact_until(self,end,text='The note is ready.'):
        return self.act('supplier','supply',line='own',text=text,until=end,
                        changedFrom=None,sources=[])['statement']

    def test_a_premise_can_expire_before_the_earliest_yes(self):
        end=wall()+1500
        fact=self.fact_until(end)
        body=self.body(delay=20000,premises=[fact])
        ask=self.offer(body)
        after(max(0,end+self.t['limits']['tolerance']+10-wall()))
        review=self.review(ask)
        step=review['step']
        timing=step['timing']
        self.assertEqual(timing['before'],end)
        self.assertGreater(timing['firstSignAt'],timing['lastSignAt'])
        self.assertIsNone(timing['first'])
        self.assertIsNone(timing['last'])
        self.assertFalse(try_duration(timing,step['earliest'],45000)['fitsTiming'])
        choice=self.choice(ask,review,body['batch'][0]['until'])
        after(max(0,step['earliest']+5-wall()))
        self.d.guard('a','yes',review['review'],choice)
        self.act('da','yes','held',**choice)
        self.assertEqual(self.d.last['reason'],'premise expired')
        self.assertFalse(self.s()['asks'][ask]['votes'] or self.s()['manifest'])

    def test_appointment_evidence_limits_a_second_look_without_shortening_the_commitment(self):
        w=self.t['limits']
        body=self.body(delay=15000,units=30)
        row=body['batch'][0]
        ask=self.approve(body)
        manifest=self.s()['manifest']
        end=row['earliest']+2*w['tolerance']+1
        fact=self.fact_until(end,'The carrier is available.')
        self.act('operator','appoint',ask=ask,carrier=self.k('courier'),ground='availability',premise=fact)
        review=self.review(ask)
        timing=review['step']['timing']
        self.assertTrue(review['view']['secondRequired'])
        self.assertEqual(timing['before'],end)
        self.assertEqual(timing['coverThrough'],row['until'])
        last=end-w['calm']-2*w['tolerance']-1
        self.assertEqual(timing['lastSignAt'],last)
        self.assertTrue(try_duration(timing,last,row['until']-last)['fitsTiming'])
        self.assertFalse(try_duration(timing,last+1,row['until']-last)['fitsTiming'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.assertEqual(self.s()['manifest'],manifest)

    def test_recheck_expiring_as_the_last_row_opens_cannot_cover_the_batch(self):
        from authority.carriage import observation
        body=self.body(batch=2,delay=15000)
        later=body['batch'][1]
        later['earliest']+=10000
        ask=self.approve(body)
        view=self.act('courier','carrier-doors',ask=ask)
        objection=self.packet('courier','carrier-no',ask=ask,shown=digest(view),
                              choice='stop-objection',condition='condition')
        self.send(objection)
        end=later['earliest']+2*self.t['limits']['tolerance']
        ref=digest(objection)
        fact=self.fact_until(end,observation('own','desk','fresh-basis',ref))
        self.act('supplier','recheck-condition',line='own',path='desk',fact=fact,objection=ref)
        step=self.review(ask)['step']
        timing=step['timing']
        self.assertEqual(timing['before'],end)
        self.assertIsNone(timing['first'])
        self.assertIsNone(timing['last'])
        self.assertFalse(try_duration(timing,step['earliest'],45000)['fitsTiming'])
        self.assertIn('before all pending items',timing['reason'])
        self.act('da','release',ask=ask,row=later['id'])
        remaining=self.review(ask)['step']['timing']
        self.assertEqual(remaining['before'],end)
        self.assertTrue(remaining['first']['shortest']['fitsTiming'])
        self.assertEqual(remaining['coverThrough'],body['batch'][0]['until'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
