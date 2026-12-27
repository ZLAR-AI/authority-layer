from authority import verifies
from authority.codec import wall
from .common import Live, after


class KnockDates(Live):
    def lodge(self,person):
        packet=self.packet('bell','knock',target=self.k(person),mode='incapacity')
        receipt=self.r.lodge_knock(packet)
        self.assertTrue(verifies(receipt,self.r.pins['services'][0],'door-receipt'))
        self.assertTrue(receipt['body']['standing'])
        self.assertEqual(receipt['body']['charge'],0)
        return receipt['body']['received']


class ArrivalDates(KnockDates):
    def test_personal_opening_and_first_credited_knock_keep_separate_dates(self):
        request=self.case()
        opened=self.d.last['at']
        key=request['check']
        self.assertEqual(request['waitingFrom'],opened)
        self.act('stranger','knock','refused',target=self.k('a'),mode='incapacity')
        after(10)
        first=self.lodge('a')
        after(10)
        second=self.lodge('a')
        self.assertLess(opened,first)
        self.assertLess(first,second)
        answer=self.answer(request,want='held')
        self.assertTrue(answer['provisional'])
        self.assertEqual(answer['waitingFrom'],first)
        self.assertFalse(self.s()['findings'] or self.s()['consequences'])
        state=self.act('a','check-state',check=key)
        self.assertEqual((state['openedAt'],state['waitingFrom']),(opened,first))
        self.assertEqual([knock['at'] for knock in state['knocks']],[first,second])
        self.assertEqual(state['costs']['intervalMs'],state['asOf']-opened)
        self.assertEqual(state['costs']['person'],0)
        for left in (1,0):
            result=self.act('operator','process-knock',check=key)
            self.assertEqual((result['remain'],result['waitingFrom']),(left,first))
        final=self.act('voice','conclude-check',check=key,inquiry=request['inquiry'])
        self.assertFalse(final['transfer'])
        closed=self.d.last['at']
        view=self.act('a','check-state',check=key)
        self.assertEqual((view['openedAt'],view['waitingFrom']),(opened,first))
        self.assertEqual(view['costs']['intervalMs'],closed-opened)
        self.assertFalse(view['waiting'])


class DelayedHearing(KnockDates):
    def configure(self,t):
        for person in ('b','c'):
            t['people'][self.k(person)]['process']['contact']=True
        t['limits']['rhythm']=1500

    def test_delayed_deposit_cannot_backdate_another_persons_chosen_rhythm(self):
        due={}
        for person in ('b','c'):
            self.act(person,'contact')
            due[person]=self.d.last['at']+self.t['limits']['rhythm']
        arrival=self.lodge('b')
        self.assertLess(arrival,min(due.values()))
        after(max(0,max(due.values())+self.t['limits']['tolerance']+30-wall()))
        self.r.reconcile()
        for person in ('b','c'):
            motion=self.act(person,'motion',since=0)['events']
            raised,=[row for row in motion if row['event']=='chosen rhythm']
            self.assertGreaterEqual(raised['at'],due[person])
            row=self.act(person,'check-state',check=raised['check'])
            if person=='b':
                self.assertEqual([item['at'] for item in row['knocks']],[arrival])
                self.assertEqual(row['waitingFrom'],arrival)
                self.assertEqual(row['costs']['intervalMs'],row['asOf']-arrival)
            else:
                self.assertFalse(row['knocks'])
                self.assertEqual((row['openedAt'],row['waitingFrom']),(raised['at'],raised['at']))
                self.assertEqual(row['costs']['intervalMs'],row['asOf']-raised['at'])
            self.assertTrue(row['waiting'])
            self.assertFalse(row['finding'])
            self.assertEqual(row['costs']['person'],0)
