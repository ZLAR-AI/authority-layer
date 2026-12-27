from authority.codec import digest, encode, verifies
from .common import Live


class IncomingWarning(Live):
    def configure(self,t):
        t['reserves']['ink'].update(size=10,floor=4,costs=dict(full=7,small=5),
                                    protect={self.k('a'):'warn',self.k('b'):'warn'})

    def read(self,who,op,**data):
        request=self.packet(who,op,**data)
        reply=self.r.response(request)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['book'],body['request'],body['status']),
                         (self.r.book,digest(request),'ok'))
        return body['result']

    def notices(self,who,kind):
        sections=self.read(who,'account',since=0,sections=['notices'],order='forward')['sections']
        return [x for x in sections['notices'] if x['kind']==kind]

    def check_claim(self,ask,reserved,spent,released):
        book=self.read('a','reserve-account',name='ink')
        self.assertEqual((book['capacity'],book['floor'],book['reserved'],book['spent']),
                         (10,4,reserved,spent))
        self.assertEqual(book['commitments'],[dict(claim=ask,reserved=reserved,
                                                   spent=spent,released=released)])
        self.assertFalse(book['open'])

    def test_incoming_holder_with_warning_terms_receives_notice_and_confirms_before_one_debit(self):
        elected=self.read('b','personal-declarations')['manifest']
        self.assertNotIn('own',elected['covered'])
        terms=elected['reserves']['ink']
        self.assertEqual((terms['terms'],terms['size'],terms['floor'],terms['costs']['full']),
                         ('warn',10,4,7))
        self.assertFalse(terms['exceptions'])
        body=self.body('incoming',draws={'ink':'full'},delay=5000,window=90000)
        row,=body['batch']
        ask=self.offer(body)
        self.act('db','review-ask','refused',ask=ask)
        warning,=self.notices('db','reserve')
        self.assertEqual((warning['reserve'],warning['capacity'],warning['remaining'],
                          warning['floor'],warning['openClaims']),('ink',10,3,4,1))
        self.assertFalse(self.s()['manifest'])
        original=self.vote(ask,body)
        self.act('requester','commit',ask=ask,basis=original)
        manifest=self.s()['manifest'][row['id']]
        self.assertLess(warning['seq'],manifest['seq'])
        self.assertEqual(set(manifest['yeses']),{self.k('a')})
        self.check_claim(ask,7,0,0)
        charge=self.read('a','allowance',line='own')
        self.assertEqual(charge['spent'],1)
        self.assertEqual([t['act'] for t in charge['charges']],[ask])

        self.act('da','affects',line='own',person=self.k('b'),evidence='A new shared interest.')
        joined=self.d.last['seq']
        self.assertGreater(joined,manifest['seq'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
        notice,=self.notices('db','membership changed')
        self.assertEqual((notice['seq'],notice['line'],notice['next']),
                         (joined,'own','fresh decision required'))
        alerts=self.notices('db','reserve')
        current,=[x for x in alerts if x['seq']==joined]
        self.assertEqual((current['reserve'],current['remaining'],current['floor'],current['next']),
                         ('ink',3,4,'already reserved'))
        for value in (self.k('a'),self.k('b'),ask,row['text']):
            self.assertNotIn(value.encode(),encode([alerts,notice]))
        self.assertFalse(self.notices('c','reserve'))
        self.assertEqual(self.read('b','personal-declarations')['manifest'],elected)
        view=self.read('db','review-ask',ask=ask)['view']
        self.assertEqual((view['persons'],view['offer']),(2,body))
        draw=view['reserves']['ink']
        self.assertEqual((draw['requested'],draw['after'],draw['floor'],draw['fits']),(7,3,4,True))
        self.assertNotEqual(view['authority'],original)
        self.enter(ask,body,want='held')
        self.assertEqual(self.d.last['reason'],'each affected signature required')
        self.assertEqual(self.vote(ask,body,'db'),view['authority'])
        self.enter(ask,body,want='held')
        self.assertEqual(self.d.last['reason'],'each affected signature required')
        self.assertFalse(self.s()['entries'])
        self.check_claim(ask,7,0,0)
        self.assertEqual(self.vote(ask,body,'da'),view['authority'])
        votes=self.s()['asks'][ask]['votes']
        self.assertEqual(set(votes),{self.k('a'),self.k('b')})
        self.assertNotEqual(votes[self.k('a')]['act'],manifest['yeses'][self.k('a')])

        result=self.enter(ask,body)
        entry,=self.s()['entries']
        self.assertEqual((entry['id'],entry['kind'],entry['source'],entry['decisionSource']),
                         (row['id'],'fulfilled',original,view['authority']))
        self.assertEqual(entry['membershipAtEntry'],view['membership'])
        self.assertEqual(entry['authority'],[votes[p]['act'] for p in sorted(votes)])
        self.assertEqual(result['authorizedBy'],entry['authority'])
        self.assertLess(joined,entry['seq'])
        outcome,=self.notices('db','destination entry')
        self.assertEqual((outcome['seq'],outcome['row'],outcome['disposition']),
                         (entry['seq'],row['id'],'fulfilled'))
        self.enter(ask,body,want='refused')
        self.assertEqual(self.s()['entries'],[entry])
        self.check_claim(ask,0,7,0)
        self.assertEqual(self.read('db','allowance',line='own')['charges'],charge['charges'])
        self.assertEqual(self.s()['exposure']['own']['used'],1)
        self.assertFalse(self.s()['reserves']['ink']['exceptions'])

    def test_an_incoming_holder_without_an_election_cannot_inherit_the_same_warning(self):
        self.assertNotIn('ink',self.read('c','personal-declarations')['manifest']['reserves'])
        body=self.body('no-election',draws={'ink':'full'},delay=4000,window=90000)
        ask=self.approve(body)
        self.assertFalse(self.notices('dc','reserve'))
        self.act('da','affects',line='own',person=self.k('c'),evidence='A new shared interest.')
        notice,=self.notices('dc','reserve')
        self.assertEqual((notice['remaining'],notice['floor'],notice['next']),
                         (3,4,'The new claim has no exception. This draw waits.'))
        self.assertEqual(self.vote(ask,body,'dc'),self.vote(ask,body,'da'))
        self.enter(ask,body,want='held')
        self.assertEqual(self.d.last['reason'],'new coverage terms missing')
        self.assertFalse(self.s()['entries'])
        self.check_claim(ask,7,0,0)
        self.act('c','release',ask=ask,row=body['batch'][0]['id'])
        self.check_claim(ask,0,0,7)
        entry,=self.s()['entries']
        self.assertEqual(entry['kind'],'released')
        self.assertIsNone(entry['effect'])
