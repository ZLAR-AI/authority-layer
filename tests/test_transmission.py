from authority.codec import digest, encode, verifies, wall
from authority.record import Entrance, Register, sample
from authority.screen import StopScreen
from .common import Live, after


class StopTiming(Live):
    def begin(self):
        self.work=self.body('held',delay=2500,batch=2,units=2,draws={'time':'full','ink':'small'})
        self.row,self.other=self.work['batch']
        self.ask=self.offer(self.work)
        self.key=self.d.keys['da']
        query=self.packet('da','review-ask',ask=self.ask)
        reply=self.r.response(query)
        self.screen=StopScreen.from_review(self.r.pins,query,reply,self.row['id'])
        review=reply['body']['result']
        after(max(0,review['step']['earliest']+10-wall()))
        consent=dict(ask=self.ask,review=digest(query),shown=digest(review['view']),until=self.row['until'])
        self.d.guard('a','yes',digest(query),consent)
        self.act('da','yes',**consent)
        self.committed=self.act('requester','commit',ask=self.ask,basis=review['view']['authority'])['at']
        self.stop=self.screen.sign(self.key)
        self.signed=self.stop['body']['at']
        self.assertIsNone(self.r.receipt(digest(self.stop)))
        self.assertFalse(self.r.audit()['inbox'])

    def caller(self,packet,desk=None):
        reply=(desk or self.r).response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(reply['body']['request'],digest(packet))
        self.assertEqual(reply['body']['status'],'ok')
        return reply['body']['result']

    def status(self,desk):
        read=self.screen.check(self.key,self.stop,desk.response)
        self.assertTrue(verifies(read['evidence'],self.r.pins['services'][0],'caller-reply'))
        result=read['evidence']['body']['result']
        self.assertEqual((result['stop'],result['row']),(digest(self.stop),self.row['id']))
        self.assertNotIn('inFlight',result)
        self.assertFalse(result['transmissionEstablished'])
        self.assertIsNone(result['breach'])
        return result

    def account(self,who='da'):
        return self.caller(self.packet(who,'account',since=0,sections=['notices','events','rows'],
                                        order='forward'))['sections']

    def check_record(self,arrival,entered,relation):
        history,=arrival['earlierEntries']
        self.assertEqual((history['row'],history['committed'],history['completed'],history['stopSigned']),
                         (self.row['id'],self.committed,entered,self.signed))
        self.assertEqual(history['stopComparedToEntry'],relation)
        self.assertIsNone(history['inFlightAtEntry'])
        self.assertFalse(history['transmissionEstablished'])
        self.assertNotIn('yeses',history)
        self.assertNotIn(self.row['text'].encode(),encode(history))
        self.assertEqual(history['reserveUse'],{'ink':1,'time':3})
        self.assertEqual(history['units'],2)
        account=self.account()
        event,=account['events']
        self.assertEqual(event['entries'],[history])
        self.assertEqual(event['stop'],arrival['received'])
        self.assertEqual([n['history'] for n in account['notices'] if n['kind']=='stop'],[[history]])
        self.assertEqual([r['state'] for r in account['rows']],['fulfilled','released'])
        desk=Register(self.path,self.d.pw)
        status=self.status(desk)
        self.assertEqual(status['state'],'entered')
        self.assertEqual(status['stopComparedToEntry'],relation)
        self.assertEqual((status['signedAt'],status['dispositionAt'],status['receivedAt']),
                         (self.signed,entered,arrival['received']))
        self.assertEqual(status['reserveUse'],history['reserveUse'])
        self.assertIn('cannot show when',status['delivery'])
        self.assertEqual(desk.audit()['localReplay'],'matched')
        return status

    def test_stop_kept_in_hand_preserves_the_entry_and_reserve_cost_without_claiming_dispatch(self):
        self.begin()
        entered=self.enter(self.ask,self.work)['effect']
        self.assertLess(self.signed+self.t['limits']['tolerance'],entered)
        held=self.status(self.r)
        self.assertFalse(held['recordedStop'])
        self.assertIsNone(held['stopComparedToEntry'])
        self.assertIsNone(held['signedAt'])
        self.assertEqual(held['dispositionAt'],entered)
        self.assertEqual(held['reserveUse'],{'ink':1,'time':3})
        arrival=self.caller(self.stop)
        result=self.check_record(arrival,entered,'earlier')
        self.assertIn('before entry',result['timingBasis'])
        self.assertLess(entered,result['receivedAt'])
        for who in ('a','b'):
            messages=[n for n in self.account(who)['notices'] if n['kind']=='reserve']
            updates={n['reserve']:n['remaining'] for n in messages if n['next'].startswith('The reserve was used.')}
            self.assertEqual(updates,{'ink':11,'time':9})
            for private in ('Recall failed',digest(self.stop),self.k('da'),self.row['id']):
                self.assertNotIn(private.encode(),encode(messages))
        self.assertFalse(self.account('db')['events'])
        self.assertFalse([n for n in self.account('c')['notices'] if n['kind']=='reserve'])

    def test_earlier_clock_reading_on_stop_preserves_facts_without_ranking_the_signature(self):
        self.begin()
        old=sample()
        entered=self.enter(self.ask,self.work)['effect']
        self.assertLess(old[0],entered)
        self.assertLess(self.signed+self.t['limits']['tolerance'],entered)
        class EarlierReading(Register):
            def _one(self,db,s,parent,packet,received=None,**options):
                if packet and packet['body']['op']=='stop':
                    received=wall()
                    options['observation']=old
                return super()._one(db,s,parent,packet,received,**options)
        arrival=self.caller(self.stop,EarlierReading(self.path,self.d.pw))
        self.assertEqual(arrival['effective'],self.signed)
        self.assertIn('hold',arrival['confirmation'])
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(self.stop))
        result=self.check_record(arrival,entered,'uncertain')
        self.assertTrue(result['clockEstablishedLocally'])
        self.assertFalse(result['copies']['onTime'])
        self.assertIn('cannot establish whether',result['delivery'])
        self.assertNotIn('signature is before',result['delivery'])
        self.assertNotIn(b'Recall failed',encode(self.account('b')['notices']))
        again=self.caller(self.screen.sign(self.key))
        self.assertEqual(again['earlierEntries'][0]['stopComparedToEntry'],'uncertain')

    def test_local_deposit_after_entry_dates_receipt_without_backdating_dispatch(self):
        self.begin()
        entered=self.enter(self.ask,self.work)['effect']
        after(self.t['limits']['tolerance']+10)
        left=Entrance(self.path).leave(self.stop)
        self.assertEqual(left['deposit'],digest(self.stop))
        self.assertEqual(left['entry'],'unconfirmed')
        self.assertEqual(left['copies'],2)
        self.assertEqual(self.r.audit()['inbox'],1)
        self.r.reconcile()
        answer=self.status(Register(self.path,self.d.pw))
        self.assertTrue(answer['recordedStop'])
        self.assertEqual(answer['stopComparedToEntry'],'earlier')
        self.assertEqual(answer['signedAt'],self.signed)
        self.assertEqual(answer['dispositionAt'],entered)
        self.assertGreater(answer['receivedAt'],entered)
        self.assertEqual(answer['receivedAt'],answer['copies']['received'])
        self.assertEqual(self.r.audit()['inbox'],0)
        self.assertEqual([r['state'] for r in self.account()['rows']],['fulfilled','released'])
