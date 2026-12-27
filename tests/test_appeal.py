from authority.codec import digest, wall, encode
from .common import Live, after


class Hearing(Live):
    def test_response_is_in_the_proceeding_only_and_repetition_cannot_restart_pursuit(self):
        request=self.offer(self.body('old',path='counter'))
        before=self.act('a','no',line='north')['act']
        s=self.s()
        personal=s['notices'][self.k('a')]
        data=dict(line='north',subject=before,targets=['use'],grounds={'kind':'scope','basis':'online'},
                  sought='check whether this path is covered')
        for n in range(2):
            wrong=self.act('b','appeal','refused',**{**data,'grounds':'please ask again'})
            self.assertEqual(wrong['price'],n+1)
            self.assertFalse(wrong['held'])
        first=self.act('b','appeal',**data)
        self.assertFalse(first['referralToHolder'])
        self.assertEqual(first['price'],0)
        key=first['appeal']
        self.assertEqual(self.s()['notices'][self.k('a')],personal)
        self.act('a','hear-appeal','refused',appeal=key)
        self.act('a','appeal-answer',appeal=key,answer='Please read the declared paths.')
        self.act('a','appeal-answer','refused',appeal=key,answer='Second response.')
        self.act('requester','appeal-room','refused',appeal=key)
        reading=self.act('b','appeal-room',appeal=key)
        self.assertEqual(reading['answer']['text'],'Please read the declared paths.')
        self.assertNotIn(self.k('a').encode(),encode(reading))
        self.assertEqual(self.act('b','hear-appeal',appeal=key)['result'],'confirmed on this record')
        repeated=self.act('b','appeal','refused',**{**data,'sought':'New packaging, same grounds.'})
        self.assertTrue(repeated['repeated'])
        data['grounds']['basis']='south'
        other=self.act('b','appeal',**data)
        self.assertEqual(other['price'],0)
        outcome=self.act('b','hear-appeal',appeal=other['appeal'])
        self.assertEqual(outcome['result'],'outside the declared coverage')
        self.assertFalse(outcome['noReversed'] or outcome['askedAgain'])
        self.assertEqual(self.s()['no']['north'][self.k('a')],before)
        self.assertEqual(self.s()['notices'][self.k('a')],personal)
        self.assertTrue(self.s()['asks'][request]['reported'])
        self.assertFalse(self.s()['entries'])

    def test_distant_effect_becomes_imminent_and_waits_for_examination(self):
        p=self.fact()
        b=self.body(delay=1950,premises=[p])
        a=self.approve(b)
        entitled=self.act('a','appeal',line='own',subject=a,targets=['premise'],
                          grounds={'kind':'premise','basis':p},sought='check the record')
        self.assertFalse(entitled['held'])
        self.enter(a,b,want='held')
        self.assertEqual(self.d.last['reason'],'imminent effect under appeal')
        self.assertFalse(self.s()['entries'])
        self.assertTrue(self.act('a','appeal-room',appeal=entitled['appeal'])['held'])
        self.act('a','hear-appeal',appeal=entitled['appeal'])
        self.enter(a,b)
        self.assertEqual(len(self.s()['entries']),1)

    def test_a_retracted_premise_can_win_and_never_rewrite_the_past(self):
        p=self.fact()
        b=self.body(batch=2,delay=1680,premises=[p])
        a=self.approve(b)
        self.enter(a,b)
        original=self.s()['entries'][0]
        appeal=self.act('a','appeal',line='own',subject=a,targets=['premise'],
                        grounds={'kind':'premise','basis':p},sought='examine this basis')
        self.assertTrue(appeal['held'])
        self.act('supplier','retract',statement=p)
        self.assertEqual(self.act('a','hear-appeal',appeal=appeal['appeal'])['result'],'premise retired')
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.enter(a,b,1,want='held')
        self.assertEqual(self.s()['entries'],[original])
        self.assertTrue(self.s()['facts'][p]['retracted'])

    def test_amends_reach_only_the_facility_and_the_debtor_sees_only_closure(self):
        a=self.offer(self.body())
        k=self.act('a','no',line='own')['act']
        debt=self.act('requester','offer-amends',line='own',ask=a)['row']
        self.act('other','receive-amends','refused',row=debt,conditional=False,invitation=False)
        self.act('requester','receive-amends','refused',row=debt,conditional=True,invitation=True)
        self.assertNotIn(debt,self.s()['done'])
        raw=self.packet('requester','receive-amends',row=debt,conditional=False,invitation=True)
        r=self.r.response(raw)['body']
        self.assertEqual(r['result'],{'row':debt,'closed':True})
        self.assertNotIn(self.k('a').encode(),encode(r))
        s=self.s()
        queued=[x for x in s['due'].values() if x['kind']=='correction credit received']
        self.assertEqual([x['recipient'] for x in queued],[self.k('a')])
        self.assertEqual(queued[0]['details'],dict(row=debt,reply=False,approach=False))
        self.assertEqual([x['price'] for x in s['invites']['own']],[1,2])
        self.assertFalse(any(x['scheduled'] or x['notices'] for x in s['invites']['own']))
        self.assertEqual(s['no']['own'][self.k('a')],k)
        self.assertEqual(s['entries'][0]['effect'],{'class':'correction credit'})


class Reversible(Live):
    def configure(self,t):
        t['lines']['own'].update(mode='private-pin',beneficiaries=[self.k('a')])

    def test_reversible_mark_owes_a_hearing_without_an_automatic_stay(self):
        p=self.fact()
        b=self.body(delay=1500,premises=[p])
        b['batch'][0]['recipient']=self.k('a')
        a=self.approve(b)
        after(max(0,b['batch'][0]['earliest']+35-wall()))
        key=self.act('a','appeal',line='own',subject=a,targets=['premise'],
                     grounds={'kind':'premise','basis':p},sought='see this again')
        self.assertFalse(key['held'])
        self.enter(a,b)
        self.act('a','hear-appeal',appeal=key['appeal'])
        self.assertEqual(len(self.s()['entries']),1)
        self.act('a','stop',line='own')
        self.assertFalse(self.act('a','pinned',line='own')['labels'])
