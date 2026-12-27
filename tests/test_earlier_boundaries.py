from copy import deepcopy

from authority.client import Election, accepted, review
from authority.codec import Invalid, digest, encode, wall
from authority.enrollment import exercise
from authority.screen import StopScreen
from .common import Live, after


STATEMENT="the register's statement that this key lifted your hold at the time shown"
CUSTODY=('Even without your copy, three stores keep pieces of a clearing receipt. '
         'Two together can recover the key and time the register reported. '
         'Each inquiry is recorded. Deleting your copy leaves those pieces.')
LIMIT=('This is '+STATEMENT+'. It cannot prove a hold actually lifted or that anyone was free. '
       'It cannot show whether anyone understood or paid attention.')


class TermsOnScreen(Live):
    active=False

    def test_missing_custody_text_or_overstated_attribution_cannot_open_the_election(self):
        self.t['people'][self.k('b')].update(clearing=False,read=[])
        proposal=self.packet('prior','propose-setup',terms=self.t,declaration=self.r.declare(self.t))
        reply=self.r.response(proposal)
        election=Election(self.r.pins,proposal,reply)
        self.d.accept(election.id)
        for who,reader,can_lift in [('a',[self.k('reader')],True),('b',[],False)]:
            key=self.k(who)
            shown=review(self.t,key)
            card=shown['review']
            self.assertEqual(card['attribution'],STATEMENT)
            self.assertEqual((card['readingPower'],card['clearingPower']),(reader,can_lift))
            self.assertNotRegex(encode(card).decode().lower(),
                                'proof that you cleared|can never be hidden|you freely|you understood')
            for text in (CUSTODY,LIMIT):
                self.assertIn(text,reply['body']['result']['disclosures'])
                self.assertIn(text,card['terms']['tradeoffs'])
            for field in ('custody','limit','attribution'):
                changed=deepcopy(shown)
                if field=='attribution':
                    changed['review']['attribution']='proof that you cleared'
                else:
                    changed['review']['terms']['tradeoffs'].remove(CUSTODY if field=='custody' else LIMIT)
                changed.update(material=digest(changed['review']),risks=digest(changed['review']['terms']['tradeoffs']))
                with self.assertRaises(Invalid):
                    election.start(key,changed)
                self.act(who,'start-setup','refused',proposal=election.id,material=changed['material'])
                self.assertNotIn(key,self.s()['plan']['start'])
            packet=self.packet(who,'start-setup',**election.start(key,shown))
            original=accepted(self.r.pins,packet,self.r.response(packet))
            self.assertEqual(original['manifest'],digest(card['exitManifest']))
            self.assertEqual(self.s()['plan']['start'][key]['material'],shown['material'])
        self.act('prior','activate','held',proposal=election.id)
        self.act('b','cancel-setup',proposal=election.id)
        self.assertIsNone(self.s()['plan'])
        self.assertFalse(self.s()['terms'] or self.s()['people'] or self.s()['entries'])

    def test_enrolled_quotes_match_three_live_reviews_and_a_fourth_request_waits_at_that_rate(self):
        line=self.t['lines']['own']
        line.update(attention=6,fee=2)
        line['bound'][self.k('a')]=100
        line['tiers']['critical']['from']=100
        line['tiers']['critical']['trials']=4
        key=self.k('a')
        displayed=review(self.t,key)['review']
        shown=displayed['terms']['protection']['own']
        self.assertEqual(shown['allowance'],dict(name='own',issuer=self.k('requester'),
                         fee=2,limit=6,periodMs=self.t['limits']['period']))
        self.assertEqual(displayed['terms']['terms']['order'],['incapacity','death'])
        examples=((1,'everyday',1),(10,'serious',2),(100,'critical',4))
        quotes={units:exercise(self.t,key,'own',units,20000,False) for units,_,_ in examples}
        self.assertFalse(self.s()['plan'] or self.s()['terms'] or self.s()['entries'])
        proposal=self.d.setup_offer()
        for which in ('order','price','depth'):
            altered=deepcopy(displayed)
            if which=='order':
                altered['terms']['terms']['order'].reverse()
            elif which=='price':
                altered['terms']['protection']['own']['allowance']['fee']=1
            else:
                altered['terms']['protection']['own']['tier']['critical']['trials']=1
            self.act('a','start-setup','refused',proposal=proposal,material=digest(altered))
        self.assertFalse(self.s()['plan']['start'])
        self.act('a','cancel-setup',proposal=proposal)
        self.d.enroll()
        packet=self.packet('a','personal-declarations')
        declared=accepted(self.r.pins,packet,self.r.response(packet))['manifest']
        self.assertEqual(declared,displayed['exitManifest'])
        enrolled=declared['covered']['own']
        self.assertEqual((enrolled['requestBudget'],enrolled['pricePerRequest']),(6,2))
        self.assertEqual(declared['personal']['order'],['incapacity','death'])
        for units,tier,depth in examples:
            quote=quotes[units]
            self.assertTrue(quote['allowedByTheseFigures'])
            self.assertEqual(quote['tier'],tier)
            ask=self.offer(self.body('each'+str(units),units=units,delay=20000))
            packet=self.packet('da','review-ask',ask=ask)
            view=accepted(self.r.pins,packet,self.r.response(packet))['view']
            self.assertEqual(view['tier'],tier)
            self.assertEqual(view['floorMs'],quote['threshold'])
            self.assertEqual(view['secondRequired'],quote['secondLook'])
            self.assertEqual(enrolled['tierTerms'][tier]['trials'],depth)
            self.assertEqual(view['tierCost'],dict(exercises=depth,second=tier=='critical',
                             localStores=3,separateInstrument=True,costToPerson=0))
        self.offer(self.body('waiting',delay=20000),want='held')
        packet=self.packet('a','allowance',line='own')
        use=accepted(self.r.pins,packet,self.r.response(packet))
        self.assertEqual((use['limit'],use['spent'],use['debit']),(6,6,2))
        self.assertEqual([v['price'] for v in use['charges']],[2]*4)
        self.assertEqual(sum(v['deducted'] is not None for v in use['charges']),3)
        self.assertEqual(len(self.s()['pressure']['own']['waiting']),1)
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])


class SignedReadings(Live):
    def received(self,who,op,**data):
        packet=self.packet(who,op,**data)
        return accepted(self.r.pins,packet,self.r.response(packet))

    def test_each_successor_keeps_their_own_reported_key_and_time_in_the_return(self):
        person=self.k('a')
        holds=[self.act('a','raise-failure',line='own',evidence=text)['hold']
               for text in ('first interruption','second interruption','third interruption')]
        completed=[]
        for hold,mode,actor in zip(holds[:2],('incapacity','death'),('nextCare','nextHouse'),strict=True):
            self.apply(self.answer(self.case(mode=mode)))
            if mode=='death':
                self.act('nextCare','describe-clear','refused',hold=hold,person=person)
            shown=self.received(actor,'describe-clear',person=person,hold=hold)
            self.assertEqual(shown['shown']['attribution'],STATEMENT)
            stage=self.received(actor,'stage-clear',review=shown['review'],shown=digest(shown['shown']))
            after(max(0,stage['after']+10-wall()))
            self.d.guard(actor,'clear',stage['stage'],dict(stage=stage['stage']))
            saved=self.received(actor,'clear',stage=stage['stage'])
            self.assertFalse(saved['granted'])
            expected=dict(key=self.k(actor),wording=STATEMENT,recorded=True,
                          when=self.r.receipt(saved['state'])['body']['at'])
            self.assertEqual(saved['statement'],expected)
            self.act(actor,'read-statement','refused',hold=hold,person=person,state=saved['state'],pair=[1,2])
            completed.append((hold,saved['state'],expected))
        epoch=self.s()['people'][person]['epoch']
        opening=self.received('a','begin-return',device=self.k('fresh'),epoch=epoch,
                              proof=self.device_proof(epoch=epoch))['opening']
        before=self.received('a','return-copy',opening=opening)['copy']
        self.assertEqual(before['holds'],[holds[-1]])
        self.assertNotIn('acts',before)
        result=self.received('a','own-return',opening=opening)
        self.assertEqual((result['restored'],result['earlierActs']),('present authority only','stand'))
        account=result['account']
        self.assertEqual([e['mode'] for e in account['succession']],['incapacity','death'])
        self.assertEqual([(a['id'],a['custody']) for a in account['acts'] if a['kind']=='clear'],
                         [(key,expected) for _,key,expected in completed])
        for hold,key,expected in completed:
            queried=self.received('reader','read-statement',hold=hold,person=person,state=key,pair=[0,2])
            self.assertEqual(queried['statement'],expected)
            self.assertGreater(queried['asOf'],expected['when'])
        self.assertEqual(len(self.s()['spentQueries']),2)
        self.assertFalse(self.s()['failures'][holds[-1]]['decisions'])
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_delayed_stop_inquiry_stays_dated_and_a_missing_reader_cannot_repeat_the_last_answer(self):
        request=self.body(delay=20000)
        ask=self.offer(request)
        row=request['batch'][0]
        query=self.packet('da','review-ask',ask=ask)
        review_reply=self.r.response(query)
        screen=StopScreen.from_review(self.r.pins,query,review_reply,row['id'])
        key=self.d.keys['da']
        stop=screen.sign(key)
        def return_after_closure(packet):
            delayed=self.r.response(packet)
            self.assertEqual(accepted(self.r.pins,packet,delayed)['state'],'unconfirmed')
            accepted(self.r.pins,stop,self.r.response(stop))
            self.assertEqual(self.s()['asks'][ask]['state'],'closed')
            return delayed
        first=screen.check(key,stop,return_after_closure)
        self.assertEqual(first['state'],'unconfirmed')
        self.assertFalse(first['recordedStop'])
        self.assertIn('not a live feed',first['dated'])
        self.assertEqual(first['dated'],first['evidence']['body']['result']['dated'])
        self.assertEqual(first['asOf'],first['evidence']['body']['result']['asOf'])
        current=screen.check(key,stop,self.r.response)
        self.assertEqual(current['state'],'prevented')
        self.assertEqual(current['firstUnconfirmed']['asOf'],first['asOf'])
        self.assertLess(first['asOf'],current['asOf'])
        self.assertTrue(current['recordedStop'])
        prior=self.r.audit()
        original=self.path/'destination.sqlite'
        missing=original.with_suffix('.away')
        original.rename(missing)
        try:
            unavailable=screen.check(key,stop,self.r.response)
            self.assertEqual(unavailable['state'],'unconfirmed')
            self.assertIsNone(unavailable['evidence'])
            self.assertIn('not a live feed',unavailable['dated'])
            self.assertEqual(unavailable['stop'],digest(stop))
            self.assertEqual(unavailable['effectUntil'],row['until'])
        finally:
            missing.rename(original)
        self.assertEqual(self.r.audit(),prior)
        again=screen.check(key,stop,self.r.response)
        self.assertEqual(again['state'],'prevented')
        self.assertNotEqual(again['evidence']['body']['request'],current['evidence']['body']['request'])
        self.assertEqual(again['firstUnconfirmed'],current['firstUnconfirmed'])
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])
