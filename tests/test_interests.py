from authority.codec import digest, encode, verifies
from authority.record import Entrance, receipt_ok
from .common import Live


class Interests(Live):
    def call(self,who,op,want='ok',**fields):
        packet=self.packet(who,op,**fields)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        result=reply['body']
        self.assertEqual((result['request'],result['status']),(digest(packet),want))
        return result['result']

    def declare(self,ask,by='requester',person='c'):
        result=self.call(by,'affected-interest',ask=ask,person=self.k(person),
                         evidence='shared interest in the private collection')
        self.assertFalse(result['coverage'] or result['authority'] or result['vote'])
        ref=result['interest']
        confirmation=self.r.confirmation(ref)
        self.assertTrue(verifies(confirmation,self.r.pins['services'][2],'local-confirmation'))
        self.assertTrue(confirmation['body']['onTime'])
        reading=self.call(person,'interest-record',ask=ask,interest=ref)
        self.assertEqual(digest(reading['notice']),result['notice'])
        self.assertEqual(reading['notice']['interest'],ref)
        self.assertFalse(reading['outcomes'])
        return ref,reading['notice']

    def test_nonvoting_interest_disputes_use_and_challenges_attachment_before_fresh_decisions(self):
        b=self.body('restricted',path='counter',units=4,delay=5000,window=90000)
        a=self.approve(b,('da','db'))
        original=self.s()['asks'][a]
        old={v['act'] for v in original['votes'].values()}
        self.assertEqual({v['tier'] for v in original['votes'].values()},{'everyday'})
        ref,notice=self.declare(a)
        self.assertEqual(notice['pending'],1)
        self.assertEqual(notice['effect'],'disclose')
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.enter(a,b,want='held',atEntry=False)
        for op,data in [('no',dict(line='north')),('review-ask',dict(ask=a)),
                        ('everyone',dict(ask=a)),('release',dict(ask=a,row='restricted-0')),
                        ('review-basis',dict(ask=a)),('allowance',dict(line='north'))]:
            self.call('dc',op,'refused',**data)
        binding=dict(ask=a,interest=ref)
        self.call('b','interest-record','refused',**binding)
        self.call('b','interest-dispute','refused',**binding)
        self.call('c','interest-challenge','refused',**binding,
                  consequence=notice['consequence'],grounds='dislike')
        self.call('c','interest-challenge','refused',**binding,consequence=a,grounds='wrong person')
        stale=self.act('da','review-ask',ask=a)
        self.assertEqual(stale['view']['persons'],3)
        self.assertEqual(stale['view']['tier'],'serious')
        self.assertEqual(stale['view']['interests']['nonvoting'],1)
        self.assertEqual(stale['view']['interests']['required'],2)
        self.vote(a,b,'db')
        signed=self.s()['asks'][a]['votes']
        use=self.call('dc','interest-dispute',**binding)
        self.assertEqual(self.s()['asks'][a]['votes'],signed)
        self.assertFalse(use['authority'] or use['determination'])
        self.act('da','yes','held',ask=a,review=stale['review'],shown=digest(stale['view']),
                 until=b['batch'][0]['until']+5000)
        self.vote(a,b,'db')
        latest=self.s()['asks'][a]['votes']
        challenge=self.call('c','interest-challenge',**binding,
                            consequence=notice['consequence'],grounds='wrong person')
        self.assertFalse(challenge['determination'] or challenge['authority'])
        self.assertEqual(self.s()['asks'][a]['votes'],latest)
        self.assertEqual(self.s()['warnings'][a],[use['objection'],challenge['objection']])
        self.assertFalse(self.s()['no']['north'])
        for person in ('da','db'):
            shown=self.act(person,'review-ask',ask=a)['view']
            self.assertEqual([w['targets'] for w in shown['disputes']],[['use'],['use']])
            events=shown['interests']['changes']
            self.assertEqual([e['kind'] for e in events],
                             ['interest added','use challenged','consequence challenged'])
            self.assertEqual(events[-1]['grounds'],'wrong person')
            self.assertNotIn(self.k('c').encode(),encode(shown['interests']))
            self.vote(a,b,person)
        self.enter(a,b,want='held')
        self.assertEqual(self.d.last['reason'],'dispute or retraction requires named reliance')
        for person in ('da','db'):
            fresh=self.act(person,'review-basis',ask=a)
            self.act(person,'proceed-on-record',ask=a,view=fresh['view'])
        self.enter(a,b,want='held')
        self.assertEqual(self.d.last['reason'],'attachment requires a separate warrant determination')
        self.assertFalse(self.s()['entries'])
        self.assertTrue(challenge['separateWarrantRequired'])
        self.call('operator','determine-interest','refused',ask=a,answer='cleared')
        self.act('a','release',ask=a,row=b['batch'][0]['id'])
        entry,=self.s()['entries']
        self.assertEqual(entry['kind'],'released')
        self.assertIn(challenge['objection'],self.s()['warnings'][a])
        self.assertTrue(old<=self.s()['authority'].keys())

    def test_use_alone_allows_named_reliance_after_the_newcomer_sees_the_interest(self):
        b=self.body('restricted',path='counter',units=4,delay=4000,window=90000)
        a=self.approve(b,('da','db'))
        old={v['act'] for v in self.s()['asks'][a]['votes'].values()}
        ref,notice=self.declare(a)
        binding=dict(ask=a,interest=ref)
        self.call('dc','interest-dispute',**binding)
        for person in ('da','db'):
            shown=self.act(person,'review-ask',ask=a)['view']
            self.vote(a,b,person)
        for person in ('da','db'):
            fresh=self.act(person,'review-basis',ask=a)
            self.act(person,'proceed-on-record',ask=a,view=fresh['view'])
        self.enter(a,b)
        s=self.s()
        entry,=s['entries']
        self.assertLess(notice['seq'],entry['seq'])
        self.assertEqual(entry['sizeAtEntry'],3)
        self.assertEqual({s['authority'][x]['owner'] for x in entry['authority']},
                         {self.k('a'),self.k('b')})
        self.assertTrue(old.isdisjoint(entry['authority']))
        self.assertTrue(old<=s['authority'].keys())
        self.assertEqual(entry['membershipAtEntry'],shown['membership'])
        matched,=self.call('db','everyone',ask=a)['history']
        self.assertEqual((matched['size'],matched['required'],matched['agreed']),(3,2,2))
        self.assertEqual(matched['signedSet'],matched['requiredSet'])
        self.assertNotEqual(matched['requiredSet'],matched['basis'])
        for person in ('a','b','c','da','db','dc'):
            self.assertNotIn(self.k(person).encode(),encode(matched))
        personal=self.call('dc','interest-record',**binding)
        self.assertEqual([x['disposition'] for x in personal['outcomes']],['fulfilled'])
        self.assertEqual([x['kind'] for x in personal['changes']],['use'])
        inbox=self.call('c','account',since=0,sections=['notices'],order='forward')['sections']
        self.assertEqual([r['disposition'] for r in inbox['notices'] if r['kind']=='interest outcome'],
                         ['fulfilled'])
        for item in ('a','b','da','db','recipient'):
            self.assertNotIn(self.k(item).encode(),encode([personal,inbox]))
        self.assertNotIn(b['batch'][0]['text'].encode(),encode([personal,inbox]))
        self.assertNotIn(b'restricted-0',encode([personal,inbox]))
        self.act('dc','end-interest','refused',**binding)
        self.assertEqual(s['entries'],self.s()['entries'])

    def test_an_intervening_interest_invalidates_the_old_review_even_when_the_set_returns(self):
        b=self.body('earlier',delay=23000)
        a=self.offer(b)
        initial=self.act('da','review-ask',ask=a)
        old=self.vote(a,b)
        original=self.s()['asks'][a]['votes'][self.k('a')]['act']
        other=self.offer(self.body('separate',delay=25000))
        separate=self.vote(other,self.s()['asks'][other]['body'])
        self.act('other','affected-interest','refused',ask=a,person=self.k('c'),evidence='claim')
        self.act('a','affected-interest','refused',ask=a,person=self.k('a'),evidence='claim')
        self.act('a','affected-interest','refused',ask=a,person=self.k('c'),evidence='claim',vote=True)
        ref,notice=self.declare(a,by='da')
        self.assertEqual(notice['ask'],a)
        self.act('c','interest-record','refused',ask=other,interest=ref)
        self.act('c','end-interest','refused',ask=other,interest=ref)
        self.act('requester','end-interest','refused',ask=a,interest=ref)
        self.act('da','end-interest','refused',ask=a,interest=ref)
        self.act('requester','commit','held',ask=a,basis=old)
        before=self.act('a','review-ask',ask=a)['view']
        self.assertEqual(before['persons'],2)
        self.assertNotEqual(before['membership'],initial['view']['membership'])
        self.assertEqual(self.s()['asks'][other]['votes'][self.k('a')]['basis'],separate)
        later=self.vote(a,b)
        self.assertFalse(self.call('dc','end-interest',ask=a,interest=ref)['coverageChanged'])
        self.act('c','end-interest','refused',ask=a,interest=ref)
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertIn(original,self.s()['authority'])
        new=self.act('a','review-ask',ask=a)['view']
        self.assertEqual(new['membership'],initial['view']['membership'])
        self.assertEqual(new['persons'],1)
        self.assertNotIn(new['authority'],(old,later))
        self.assertTrue(self.call('c','interest-record',ask=a,interest=ref)['ended'])
        self.act('da','yes','held',ask=a,review=initial['review'],shown=digest(initial['view']),
                 until=b['batch'][0]['until']+5000)
        self.act('requester','commit','held',ask=a,basis=old)
        fresh=self.vote(a,b)
        self.act('requester','commit','refused',ask=a,basis={'original':digest(b)})
        self.assertEqual(self.d.last['reason'],'exact original terms only')
        self.assertFalse(self.s()['manifest'])
        self.act('requester','commit',ask=a,basis=fresh)
        self.act('a','release',ask=a,row='earlier-0')
        self.assertFalse(self.call('dc','interest-record',ask=a,interest=ref)['outcomes'])
        self.act('requester','affected-interest','refused',ask=a,person=self.k('c'),evidence='late')
        self.assertEqual(len(self.s()['entries']),1)

    def test_a_voluntary_interest_cannot_be_used_to_shed_subsequent_coverage(self):
        b=self.body('shared',delay=5000)
        a=self.offer(b)
        ref,_=self.declare(a)
        self.act('requester','affected-interest','refused',ask=a,person=self.k('c'),evidence='repeat')
        v=self.vote(a,b)
        self.act('requester','commit',ask=a,basis=v)
        self.act('a','affects',line='own',person=self.k('c'),evidence='now covered')
        self.act('dc','end-interest','refused',ask=a,interest=ref)
        self.assertIn(self.k('c'),self.s()['controls']['own']['extra'])
        review=self.act('a','review-ask',ask=a)['view']
        self.assertEqual((review['persons'],review['interests']['required']),(2,2))
        self.assertEqual(review['interests']['nonvoting'],0)
        self.vote(a,b)
        self.enter(a,b,want='held')
        self.vote(a,b,'dc')
        self.enter(a,b)
        actual=self.s()['entries'][0]
        self.assertEqual((actual['sizeAtEntry'],len(actual['authority'])),(2,2))

    def test_prior_interest_challenge_halts_the_remaining_row_and_discloses_no_earlier_work(self):
        b=self.body('private',batch=2,delay=3800)
        a=self.approve(b)
        self.enter(a,b)
        first=self.s()['entries'][0]
        ref,notice=self.declare(a)
        self.assertEqual(notice['pending'],1)
        self.assertLess(first['seq'],notice['seq'])
        self.vote(a,b)
        query=self.packet('dc','interest-record',ask=a,interest=ref)
        objection=self.packet('dc','interest-challenge',ask=a,interest=ref,
                              consequence=notice['consequence'],grounds='wrong time')
        deposit=Entrance(self.path).leave(objection)
        self.assertEqual(deposit['deposit'],digest(objection))
        self.assertTrue(deposit['copies'])
        self.enter(a,b,i=1,want='held')
        receipt=self.r.receipt(digest(objection))
        self.assertTrue(receipt_ok(receipt,self.r.pins['services'][0],self.r.book,objection))
        self.assertEqual(receipt['body']['status'],'ok')
        self.assertEqual(set(self.s()['asks'][a]['votes']),{self.k('a')})
        self.assertEqual(self.s()['entries'],[first])
        self.send(query,'held')
        self.act('a','no',line='own')
        personal=self.call('dc','interest-record',ask=a,interest=ref)
        self.assertEqual([r['disposition'] for r in personal['outcomes']],['released'])
        self.assertNotIn(b'private-0',encode(personal))
        self.assertNotIn(b'private-1',encode(personal))
        self.assertNotIn(self.k('a').encode(),encode(personal))
        self.assertNotIn(b'stopped',encode(personal))
        self.assertEqual(self.s()['entries'][0],first)
        self.assertEqual(self.s()['entries'][1]['kind'],'released')

    def test_disputed_use_after_fresh_confirmation_needs_reliance_without_another_vote(self):
        b=self.body('earlier-yes',path='counter',units=4,delay=4400)
        a=self.approve(b,('da','db'))
        original=self.s()['asks'][a]['votes']
        ref,notice=self.declare(a)
        self.assertFalse(self.s()['asks'][a]['votes'])
        for who in ('da','db'):
            self.vote(a,b,who)
        before=self.s()['asks'][a]
        self.assertFalse(set(v['act'] for v in original.values()) &
                         set(v['act'] for v in before['votes'].values()))
        stale=self.act('da','review-basis',ask=a)
        self.assertFalse(stale['disputes'])
        self.act('da','proceed-on-record',ask=a,view=stale['view'])
        self.call('dc','interest-dispute',ask=a,interest=ref)
        after=self.s()['asks'][a]
        for field in ('revision','votes','reviewer'):
            self.assertEqual(before[field],after[field])
        self.assertFalse(after['accepted'])
        self.act('da','proceed-on-record','refused',ask=a,view=stale['view'])
        for who in ('da','db'):
            self.enter(a,b,want='held')
            self.assertEqual(self.d.last['reason'],'dispute or retraction requires named reliance')
            now=self.act(who,'review-basis',ask=a)
            self.assertNotEqual(now['view'],stale['view'])
            warning,=now['disputes']
            self.assertEqual(warning['interestTarget'],'use')
            self.assertFalse(warning['separateWarrantRequired'])
            self.act(who,'proceed-on-record',ask=a,view=now['view'])
        self.enter(a,b)
        entry,=self.s()['entries']
        self.assertEqual(set(entry['authority']),{v['act'] for v in before['votes'].values()})
        self.assertLess(notice['seq'],entry['seq'])
        self.assertEqual(entry['sizeAtEntry'],3)
