from authority.codec import digest, encode, verifies
from .common import Live


class DeliveryCounts(Live):
    def read(self,who='a',since=0,sections=None):
        options=dict(sections=sections,order='forward') if sections else {}
        packet=self.packet(who,'account',since=since,**options)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual((reply['body']['request'],reply['body']['status']),(digest(packet),'ok'))
        return reply['body']['result']

    def test_release_is_an_entry_even_if_nobody_attempted_delivery(self):
        b=self.body('released',delay=12000)
        ask=self.approve(b)
        self.read()
        self.act('a','release',ask=ask,row='released-0')
        report=self.inspect()
        rec=report['reconciliation']
        self.assertEqual(report['wholeLocalAccount']['destinationEntries'],1)
        self.assertEqual(rec['releaseRows'],['released-0'])
        current=self.read(since='last')
        self.assertEqual(current['sections']['rows'][0]['state'],'released')
        for counts in (rec,current['sections']['deliveryCounts']):
            self.assertEqual((counts['attempts'],counts['destinationEntries'],counts['receivedItems']),(0,1,0))
            self.assertTrue(counts['differentCounts'])
            self.assertTrue(counts['attemptsDifferFromEntries'])
            self.assertFalse(counts['attemptsDifferFromReceived'])
            self.assertEqual(counts['differences'],[dict(attempts=0,comparedWith='destinationEntries',count=1)])
        self.enter(ask,b,want='refused')
        updated=self.inspect()['reconciliation']
        self.assertTrue(updated['differentCounts'])
        self.assertFalse(updated['attemptsDifferFromEntries'])
        self.assertTrue(updated['attemptsDifferFromReceived'])
        self.assertEqual(updated['differences'],[dict(attempts=1,comparedWith='receivedItems',count=0)])

    def test_since_last_distinguishes_a_retry_on_a_closed_row_from_a_second_entry(self):
        b=self.body('repeat',delay=4500)
        ask=self.approve(b)
        self.enter(ask,b)
        original=self.read()
        self.assertFalse(original['sections']['deliveryCounts']['differentCounts'])
        self.enter(ask,b,want='refused')
        reading=self.read(since='last')
        self.assertEqual(reading['since'],original['through'])
        self.assertIn('not a live feed',reading['notice'])
        row,=reading['sections']['rows']
        self.assertEqual((row['row'],row['attempts'],row['attemptsInSpan']),('repeat-0',2,1))
        self.assertLess(row['entrySeq'],reading['since'])
        counts=reading['sections']['deliveryCounts']
        self.assertEqual((counts['attempts'],counts['destinationEntries'],counts['receivedItems']),(1,0,0))
        self.assertEqual(counts['attemptsWithoutMatchingRow'],0)
        self.assertEqual(len(counts['differences']),2)
        self.assertEqual(self.read(since='last')['sections']['rows'],[])
        reread=self.read(since=original['reading'],sections=['rows'])
        self.assertEqual(reread['sections'],dict(rows=[row]))
        self.assertEqual(self.inspect()['wholeLocalAccount']['destinationEntries'],1)

    def test_unmatched_attempts_are_counted_without_echoing_a_submitted_label(self):
        b=self.body('local',delay=12000)
        ask=self.approve(b)
        self.read()
        label=self.k('b')
        self.act('courier','deliver','refused',ask=ask,row=label,content=digest(b['batch'][0]))
        private=self.read(since='last',sections=['rows','deliveryCounts'])
        self.assertEqual(private['sections']['rows'],[])
        counts=private['sections']['deliveryCounts']
        self.assertEqual((counts['attempts'],counts['attemptsWithoutMatchingRow']),(1,1))
        for actor in ('requester','b','courier'):
            self.assertNotIn(self.k(actor).encode(),encode(private['sections']))
        self.assertEqual(self.read('b',sections=['deliveryCounts'])['sections']['deliveryCounts']['attempts'],0)
        self.act('requester','account','refused',since=0,sections=['deliveryCounts'],order='forward')
