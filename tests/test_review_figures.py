from secrets import token_urlsafe

from authority.codec import digest, verifies, wall
from .common import Live, after


class ReviewFigures(Live):
    def configure(self,t):
        t['lines']['own'].update(capacity=6,bound={self.k('a'):6})
        t['lines']['east'].update(mode='private-pin',beneficiaries=[self.k('c')],
                                  bound={self.k('c'):None})

    def caller(self,packet,status='ok'):
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['book'],body['request'],body['status']),
                         (self.r.book,digest(packet),status))
        return body['result']

    def another_yes(self,ask,review,until):
        data=dict(ask=ask,review=review['review'],shown=digest(review['view']),until=until)
        after(max(0,review['step']['earliest']+5-wall()))
        self.d.guard('a','yes',review['review'],data)
        return self.packet('da','yes',**data)

    def pause(self,ask):
        secret=token_urlsafe(32)
        self.act('a','wait-channel',ask=ask,secretHash=digest(secret))
        relay=self.packet('stranger','wait',ask=ask,secret=secret)
        self.assertEqual(self.caller(relay,'received'),{'permission':False})
        pause=self.s()['asks'][ask]['pauses'][self.k('a')]
        self.assertEqual(pause['id'],digest(relay))
        return pause

    def test_signed_review_separates_fulfilled_released_and_pending_units_without_a_second_debit(self):
        body=self.body('mixed',batch=3,delay=3200)
        first,second,last=body['batch']
        second['units']=2
        last.update(units=3,until=first['until']-1000)
        ask=self.approve(body)
        original=self.s()['manifest']
        review=self.caller(self.packet('da','review-ask',ask=ask))
        before=review['view']
        self.assertEqual(before['offer'],body)
        self.assertEqual(before['windows'],[original[r['id']]['recall'] for r in body['batch']])
        trial,=before['results']
        self.assertEqual((trial['capacityBefore'],trial['after'],trial['onIsolation']),(0,0,6))
        earlier=self.another_yes(ask,review,first['until'])
        self.enter(ask,body)
        self.caller(earlier,'held')
        self.assertEqual(self.r.receipt(digest(earlier))['body']['reason'],'presentation changed')
        mid=self.caller(self.packet('da','review-ask',ask=ask))['view']
        self.assertEqual(mid['results'][0]['onIsolation'],5)
        self.act('da','release',ask=ask,row=second['id'])
        current=self.caller(self.packet('da','review-ask',ask=ask))
        view=current['view']
        self.assertEqual((view['offer'],view['windows']),(body,before['windows']))
        self.assertEqual(view['reservation'],dict(fulfilled=[dict(row=first['id'],units=1)],
            released=[dict(row=second['id'],units=2)],pending=[dict(row=last['id'],units=3)]))
        trial,=view['results']
        self.assertEqual((trial['allUnits'],trial['pendingUnits'],trial['alreadyReservedUnits']),(6,3,3))
        self.assertEqual((view['priorExposure'],trial['capacityBefore'],trial['after'],trial['onIsolation']),
                         (4,2,2,3))
        yes=self.another_yes(ask,current,last['until'])
        self.caller(yes)
        self.assertEqual(self.s()['manifest'],original)
        self.assertEqual(self.enter(ask,body,2)['authorizedBy'],[digest(yes)])
        self.assertEqual(self.s()['exposure']['own']['used'],4)
        self.assertEqual([r['kind'] for r in self.s()['entries']],['fulfilled','released','fulfilled'])

    def test_reversible_pin_review_counts_only_the_unfinished_reservation(self):
        body=self.body('pins',path='annex',batch=2,delay=12000)
        for row in body['batch']:
            row['recipient']=self.k('c')
        body['batch'][0]['units']=3
        ask=self.approve(body,by=('dc',))
        self.act('dc','release',ask=ask,row='pins-0')
        view=self.caller(self.packet('dc','review-ask',ask=ask))['view']
        self.assertIsNone(view['yourInterruptionLimit'])
        self.assertEqual(view['reservation']['pending'],[{'row':'pins-1','units':1}])
        trial,=view['results']
        self.assertEqual((trial['capacityBefore'],trial['after'],trial['onIsolation']),(99,99,1))
        self.act('dc','stop',line='east')
        self.assertEqual([r['kind'] for r in self.s()['entries']],['released','released'])

    def test_delayed_yes_cannot_end_a_personal_wait_before_reservation(self):
        body=self.body('joint',path='counter',delay=12000)
        ask=self.offer(body)
        basis=self.vote(ask,body)
        person=self.k('a')
        original=self.s()['asks'][ask]['votes'][person]
        review=self.caller(self.packet('da','review-ask',ask=ask))
        late=self.another_yes(ask,review,body['batch'][0]['until'])
        wait=self.pause(ask)
        self.assertLessEqual(late['body']['at'],wait['at'])
        self.caller(late,'held')
        self.assertEqual(self.vote(ask,body,'db'),basis)
        self.act('requester','commit','held',ask=ask,basis=basis)
        self.assertEqual(self.d.last['reason'],'waiting inside the original recall window')
        self.assertFalse(self.s()['manifest'])
        state=self.s()['asks'][ask]
        self.assertEqual(state['pauses'][person],wait)
        self.assertEqual(state['votes'][person],original)
        self.assertFalse(self.act('da','proceed',ask=ask,wait=wait['id'])['extended'])
        self.act('requester','commit',ask=ask,basis=basis)
        self.assertEqual(self.s()['manifest']['joint-0']['yeses'][person],original['act'])
        self.act('db','stop',line='north')

    def test_wait_ends_on_the_original_clock_and_reapproval_cannot_move_entry(self):
        body=self.body('clock',delay=3200)
        ask=self.approve(body)
        original=self.s()['manifest']['clock-0']
        wait=self.pause(ask)
        self.assertEqual(wait['horizon'],original['recall']['budgetedSignBy'])
        review=self.caller(self.packet('da','review-ask',ask=ask))
        self.caller(self.another_yes(ask,review,body['batch'][0]['until']),'held')
        self.assertEqual(self.s()['asks'][ask]['pauses'][self.k('a')],wait)
        after(max(0,wait['horizon']+self.t['limits']['tolerance']+10-wall()))
        fresh=self.caller(self.packet('da','review-ask',ask=ask))
        self.assertFalse(self.s()['asks'][ask]['pauses'])
        new=self.another_yes(ask,fresh,body['batch'][0]['until'])
        self.caller(new)
        self.assertEqual(self.s()['manifest']['clock-0'],original)
        entry=self.enter(ask,body)
        self.assertEqual(entry['authorizedBy'],[digest(new)])
        self.assertEqual(entry['recall'],original['recall'])
        self.assertGreaterEqual(entry['effect'],body['batch'][0]['earliest'])
