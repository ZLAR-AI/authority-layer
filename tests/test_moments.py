from .common import Live, after, wall, encode, digest, receipt_ok


class Remembered(Live):
    def between(self):
        after(4*self.t['limits']['tolerance']+1)
        value=wall()
        after(4*self.t['limits']['tolerance']+1)
        return dict(moment=value)

    def back(self,person,device):
        self.act(person,'report-loss')
        epoch=self.s()['people'][self.k(person)]['epoch']
        opened=self.act(person,'begin-return',epoch=epoch,proof=self.device_proof(person,device,epoch),
                        device=self.k(device))
        return self.returning(person,opened['opening'])['account']

    def test_a_remembered_cut_before_refusal_recovers_its_signer_without_redating_the_return(self):
        before=self.back('a','fresh')
        cut=self.between()
        self.act('fresh','no',line='own')
        when=self.d.last['at']
        at=self.d.last['seq']
        packet=self.packet('fresh','return-account',since=cut,sections=['acts'],order='forward')
        answer=self.send(packet)
        self.assertEqual(answer['since'],cut)
        self.assertEqual(answer['head']['interval'],[cut,answer['through']])
        self.assertIn('processing time',answer['head']['timeBasis'])
        self.assertNotIn('no',[r['kind'] for r in before['acts']])
        acts=answer['sections']['acts']
        self.assertEqual([(a['by'],a['kind']) for a in acts],[(self.k('fresh'),'no')])
        self.assertEqual(acts[0]['seq'],at)
        self.assertEqual(self.act('a','account',since=before['through'])['sections']['acts'],acts)
        self.assertEqual(self.act('fresh','account',since=at)['sections']['acts'],[])
        entry=self.r.receipt(digest(packet))
        self.assertTrue(receipt_ok(entry,self.r.pins['services'][0],self.r.book,packet))
        self.assertEqual(entry['body']['result'],answer)
        self.assertLess(before['asOf'],cut['moment'])
        self.assertLess(cut['moment'],when)

    def test_a_cut_at_my_own_change_or_reading_is_a_gap_and_cannot_move_last(self):
        read=self.act('a','account',since=0)
        self.act('da','no',line='own')
        at=self.d.last['at']
        self.between()
        for key in [dict(moment=True),dict(moment=at),dict(moment=read['asOf']),
                    dict(moment=at+self.t['limits']['tolerance']),dict(moment=at,by=self.k('b')),
                    dict(moment=0),dict(moment=wall()+60000),dict(moment=self.s()['activation']['at'])]:
            gap=self.act('a','account','held',since=key,sections=['standing'],order='forward')
            self.assertFalse(gap['complete'])
            self.assertNotIn('head',gap)
            self.assertIn('not a live feed',gap['notice'])
        now=self.act('a','account',since='last')
        self.assertEqual(now['since'],read['through'])
        self.assertEqual([a['kind'] for a in now['sections']['acts']],['no'])

    def test_another_return_and_private_reading_do_not_mark_a_remembered_time(self):
        self.back('a','fresh')
        early=self.between()
        moment=self.back('b','fresh2')['asOf']
        read=self.act('fresh2','account',since=0)['asOf']
        later=self.between()
        for since in [early,dict(moment=moment),dict(moment=read),later]:
            answer=self.act('fresh','return-account',since=since)
            self.assertEqual(answer['since'],since)
            self.assertEqual(answer['head']['interval'][0],since)
            self.assertEqual(answer['sections']['acts'],[])
            self.assertNotIn(self.k('fresh2').encode(),encode(answer))
            self.assertNotIn(self.k('b').encode(),encode(answer))

    def test_a_date_cannot_discard_the_blank_or_hide_a_later_delivery_on_an_older_row(self):
        body=self.body()
        ask=self.approve(body)
        cut=self.between()
        view=self.act('a','account',since=cut)['sections']
        self.assertEqual(view['rows'],[])
        self.assertEqual(len(view['open']),1)
        self.enter(ask,body)
        arrival=self.d.last['at']
        self.between()
        self.act('a','account','held',since=dict(moment=arrival))
        new=self.act('a','account',since=cut)['sections']
        self.assertEqual(new['open'],[])
        self.assertEqual([row['state'] for row in new['rows']],['fulfilled'])
        self.assertEqual(new['rows'][0]['row'],view['open'][0]['row'])
        self.assertEqual(new['deliveryCounts']['receivedItems'],1)
