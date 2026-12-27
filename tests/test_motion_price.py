from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from authority.codec import digest,encode,Key,verifies,wall,Invalid
from .common import Live, after


class Paid(Live):
    def configure(self,t):
        if self._testMethodName.endswith('later_period'):
            t['limits']['period']=2400
        t['people'][self.k('a')]['process']['outside']['allowance']=4
        t['people'][self.k('a')]['incapacity']['voices']=[self.k('voice')]

    def paid(self,who,case,**extra):
        return self.paid_motion(who,'check-answer',**self.reply_data(case,**extra))

    def public(self,packet):
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        r=reply['body']
        self.assertEqual(r['request'],digest(packet))
        self.assertEqual(r['status'],'refused')
        return r

    def attempts(self):
        return [e for e in self.act('a','motion',since=0)['events']
                if e['event']=='submission without standing']

    def test_an_exhausted_outside_allowance_does_not_delay_a_knock_or_designated_answer(self):
        case=self.case()
        prepared=self.packet('voice','check-answer',**self.reply_data(case))
        ref=case['check']
        before=self.s()['cases'][ref]
        for who in ('db','other'):
            r=self.public(self.paid(who,case,votes=10000,closed=True))
            self.assertEqual(r['reason'],'no standing')
            v=r['result']
            self.assertTrue(v['waiting'] and v['checkUnchanged'])
            self.assertFalse(v['standing'] or v['determination'])
            self.assertIn('asOf',v)
            for key in ('a','b','db','other','voice'):
                self.assertNotIn(self.k(key).encode(),encode(r))
            self.assertNotIn(ref.encode(),encode(r))
        self.public(self.paid(Key.new(),case,decision='deny'))
        self.assertEqual(len(self.attempts()),2)
        self.assertEqual(self.s()['cases'][ref],before)
        self.assertEqual(sum(x['units'] for x in self.s()['motionDebits'].values()),4)
        self.assertFalse(self.s()['pressure']['own']['charged'])
        self.assertEqual(self.send(prepared)['verdict'],'affirm')
        self.assertEqual(len(self.s()['motionDebits']),2)
        knock=self.act('bell','knock',target=self.k('a'),mode='death')
        self.assertEqual(knock['charge'],0)
        self.assertTrue(self.act('a','check-state',check=knock['check'])['waiting'])
        self.act('da','no',line='own')
        self.assertTrue(self.s()['no']['own'])

    def test_motion_place_is_for_one_verified_signer_one_inquiry_and_one_presentation(self):
        first=self.case()
        second=self.case(mode='death')
        data=self.reply_data(first)
        no_price=self.packet('b','check-answer',**data)
        self.assertEqual(self.public(no_price)['result'],{})
        valid=self.paid('b',first)
        ticket=valid['body']['data']['ticket']
        bad=deepcopy(ticket)
        bad['body']['units']=0
        for changed in (bad, self.d.keys['other'].sign('motion-place',ticket['body']),
                        self.d.keys['requester'].sign('motion-place',dict(ticket['body'],units=1)),
                        self.d.keys['requester'].sign('motion-place',dict(ticket['body'],until=wall()-200)),
                        self.d.keys['requester'].sign('motion-place',dict(ticket['body'],book='elsewhere'))):
            self.public(self.packet('b','check-answer',ticket=changed,**data))
        self.public(self.packet('b','check-answer',ticket=ticket,**self.reply_data(second)))
        self.public(self.packet('b','check-answer',ticket=ticket,**dict(data,decision='deny')))
        self.public(self.packet('other','check-answer',ticket=ticket,**data))
        self.public(dict(valid,by=self.k('other')))
        self.assertEqual(self.attempts(),[])
        self.assertFalse(self.s()['motionDebits'])
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies=list(pool.map(self.r.submit,[valid]*8))
        self.assertEqual(sum(r['body']['reason']=='no standing' for r in replies),1)
        self.public(self.packet('b','check-answer',ticket=ticket,**data))
        self.assertEqual(len(self.s()['motionDebits']),1)
        self.assertEqual(len(self.attempts()),1)
        self.assertNotIn(self.k('b').encode(),encode(self.attempts()))
        self.assertTrue(all(self.act('a','check-state',check=x['check'])['waiting']
                            for x in (first,second)))

    def test_price_is_required_for_a_wrong_withdrawal_but_the_original_issuer_needs_none(self):
        approved=self.answer(self.case())
        self.apply(approved)
        target={'finding':approved['finding']}
        good=self.packet('voice','correct-finding',**target)
        self.act('other','correct-finding','refused',**target)
        self.assertFalse(self.s()['motionDebits'])
        wrong=self.paid_motion('other','correct-finding',**target)
        self.assertTrue(self.send(wrong,'refused')['findingStands'])
        record=self.act('a','motion',since=0)
        rejected=next(r for r in record['events'] if r['event']=='no standing to withdraw')
        self.assertNotIn(self.k('other').encode(),encode(record))
        investigation=self.act('a','investigate',act=rejected['act'])['reference']
        self.assertEqual(self.s()['investigations'][investigation]['verifiedKey'],self.k('other'))
        self.assertTrue(self.send(self.paid_motion('voice2','correct-finding',**target),
                                  'refused')['findingStands'])
        self.send(self.paid_motion(Key.new(),'correct-finding',**target),'refused')
        self.assertEqual(len(self.s()['motionDebits']),2)
        self.assertFalse(self.s()['findings'][target['finding']]['withdrawn'])
        self.send(good)
        self.assertTrue(self.s()['findings'][target['finding']]['withdrawn'])

    def test_price_is_elected_and_one_consumed_place_cannot_return_in_a_later_period(self):
        from authority.terms import check_terms,describe
        holder=self.k('a')
        chosen=describe(self.t,holder)['outsideMotions']
        self.assertEqual((chosen['fee'],chosen['allowance']),(2,4))
        for field,value in [('fee',0),('fee',5),('allowance',False),('issuer',self.k('stranger'))]:
            terms=deepcopy(self.t)
            terms['people'][holder]['process']['outside'][field]=value
            with self.assertRaises(Invalid):
                check_terms(terms)
        case=self.case()
        first=self.paid('other',case)
        self.assertTrue(self.public(first)['result']['waiting'])
        end=self.s()['activation']['at']+self.t['limits']['period']
        after(max(0,end-wall()+30))
        ticket=first['body']['data']['ticket']
        self.assertEqual(self.public(self.packet('other','check-answer',ticket=ticket,
                         **self.reply_data(case)))['result'],{})
        self.assertEqual(len(self.s()['motionDebits']),1)
        self.assertTrue(self.public(self.paid('other',case))['result']['waiting'])
        self.assertEqual(len({v['period'] for v in self.s()['motionDebits'].values()}),2)
