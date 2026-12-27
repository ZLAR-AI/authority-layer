from authority.codec import digest, encode, verifies, wall
from .common import Live, after


class LateAccounts(Live):
    def caller(self,who,op,want='ok',**data):
        packet=self.packet(who,op,**data)
        response=self.r.response(packet)
        self.assertTrue(verifies(response,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(response['body']['request'],digest(packet))
        self.assertEqual(response['body']['status'],want,response['body']['reason'])
        return response['body']['result']

    def test_two_real_entries_bound_unmarked_observations_without_collapsing_either(self):
        b=self.body('copies',batch=2,delay=5200,window=90000)
        first,second=b['batch']
        second['text']=first['text']
        ask=self.approve(b)
        self.enter(ask,b)
        self.enter(ask,b,1)
        before=self.s()
        one,two=before['entries']
        self.assertNotEqual(one['id'],two['id'])
        self.assertEqual(one['effect'],two['effect'])
        data=dict(ask=ask,content=digest(one['effect']))
        for actor,row in [('second',None),('courier','never')]:
            self.act(actor,'delivery-observation','refused',row=row,**data)
        free=[self.act('courier','delivery-observation',row=None,**data)['observation'] for _ in range(2)]
        receipt=self.inspect()
        row,=receipt['reconciliation']['observations']
        self.assertEqual(row['unmarked'],free)
        self.assertFalse(row['copies'])
        self.assertIsNone(row['total'])
        self.assertEqual(row['range'],[1,2])
        self.assertEqual(row['burden'],self.k('courier'))
        self.assertIn('No additional liability',row['reliance'])
        self.assertEqual(receipt['wholeLocalAccount']['destinationEntries'],2)
        self.assertEqual(receipt['wholeLocalAccount']['attempts'],2)
        personal=self.caller('a','account',since=0,sections=['observations'],order='forward')
        self.assertEqual(personal['sections']['observations'],[row])
        marks=[self.act('courier','delivery-observation',row=r['id'],**data)['observation']
               for r in (one,one,two)]
        current,=self.inspect()['reconciliation']['observations']
        self.assertEqual(current['copies'],[dict(act=marks[1],copyOf=marks[0],row=one['id'])])
        self.assertEqual(current['marks'],{one['id']:marks[0],two['id']:marks[2]})
        self.assertEqual(current['unmarked'],free)
        self.assertEqual(current['range'],[2,2])
        self.assertEqual(current['unmarkedRange'],[1,2])
        self.assertEqual(current['burden'],row['burden'])
        self.assertEqual(current['reliance'],row['reliance'])
        self.assertIsNone(row['total'])
        after_state=self.s()
        for name in ('entries','actions','groups','authority','exposure','manifest','pressure'):
            self.assertEqual(before[name],after_state[name])

    def test_accepting_an_unanswered_credit_is_personal_and_never_releases_the_debtor(self):
        req=self.offer(self.body('remedy',path='online',delay=45000,window=95000))
        key=self.act('requester','offer-amends',ask=req,line='north')['row']
        def view(actor):
            return self.caller(actor,'account',since=0,sections=['open','rows'],order='forward')
        before=view('da')
        row,=before['sections']['open']
        fields=dict(line='north',row=key,reading=before['reading'],shown=digest(row))
        for actor in ('b','custodian','requester'):
            self.act(actor,'accept-uncertainty','refused',**fields)
        self.act('da','accept-uncertainty','refused',**{**fields,'shown':digest([])})
        previous=self.s()
        accepted=self.act('da','accept-uncertainty',**fields)
        self.assertFalse(accepted['authority'] or accepted['entry'])
        self.act('da','accept-uncertainty','refused',**fields)
        own=view('a')
        self.assertEqual((own['openCount'],own['answersOwed']),(1,0))
        blank,=own['sections']['open']
        self.assertEqual(blank['state'],'unresolved')
        self.assertIsNone(blank['debt'])
        self.assertEqual(blank['accepted']['act'],accepted['acceptance'])
        other=view('b')
        self.assertEqual(other['answersOwed'],1)
        self.assertNotIn(accepted['acceptance'].encode(),encode(other))
        self.assertFalse(self.act('requester','amends-status',row=key)['closed'])
        self.assertEqual(self.r.outstanding()['body']['unresolved'][0]['row'],key)
        state=self.s()
        for name in ('manifest','entries','authority','done','exposure','no'):
            self.assertEqual(previous[name],state[name])
        self.act('requester','receive-amends',row=key,conditional=False,invitation=False)
        later=view('a')
        self.assertEqual((later['openCount'],later['answersOwed']),(0,0))
        observed,=later['sections']['rows']
        self.assertEqual(observed['state'],'fulfilled')
        self.assertEqual(observed['accepted'],blank['accepted'])
        self.act('b','accept-uncertainty','refused',line='north',row=key,reading=other['reading'],
                 shown=digest(other['sections']['open'][0]))

    def test_challenging_a_missing_return_anchor_adds_a_private_reading_beside_the_original(self):
        fact=self.fact('A record worth asking about')
        hidden=self.fact('A retired detail')
        self.act('a','retire-presentation',event=hidden)
        self.act('a','report-loss')
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',device=self.k('fresh'),epoch=epoch,
                         proof=self.device_proof(epoch=epoch))['opening']
        original=self.returning('a',opening)['account']
        ref=original['edition']
        first=self.r.receipt(ref)
        self.assertEqual(first['body']['result']['account'],original)
        self.assertNotIn(fact,[v['state'] for v in original['candidateAnchors']])
        self.assertNotIn(hidden.encode(),encode(original))
        data=dict(edition=ref,anchor=fact,basis='I need the original record of this condition.')
        self.act('b','challenge-telling','refused',**data)
        self.act('operator','challenge-telling','refused',**data)
        later=self.fact('New record')
        self.act('fresh','challenge-telling','refused',**{**data,'anchor':later})
        response=self.caller('fresh','challenge-telling',**data)
        correction=response['challenge']
        self.assertEqual(correction['corrects'],ref)
        self.assertEqual(correction['answerable'],original['head']['by'])
        self.assertEqual(correction['earlierSignificance'],'not determined')
        self.assertTrue(correction['omittedFromSuggestions'])
        self.assertEqual(response['originalCandidates'],original['candidateAnchors'])
        self.assertTrue(any(v['state']==fact for v in response['sections']['candidateAnchors']))
        self.assertFalse(response['authority'])
        self.assertEqual(first,self.r.receipt(ref))
        self.assertEqual(self.caller('fresh','one-event',event=hidden)['history']['text'],'A retired detail')
        for actor,expected in [('a',[correction]),('b',[])]:
            own=self.caller(actor,'account',since=0,sections=['corrections'],order='forward')
            self.assertEqual(own['sections']['corrections'],expected)
        self.assertNotIn(hidden.encode(),encode(self.caller('a','account-front')))

    def test_other_holder_cannot_probe_private_vote_or_handover_even_after_entry(self):
        hand=self.act('a','offer-handover',line='north',receiver=self.k('relief'),
                      scope=['pending requests'],until=wall()+45000,volume=1)
        offer=hand['offer']
        self.act('relief','accept-handover',offer=offer)
        after(max(0,hand['step']['earliest']+10-wall()))
        self.d.guard('a','handover',offer,{'offer':offer})
        self.act('a','handover',offer=offer)
        delegation=self.d.last['request']
        self.act('a','recall-handover',offer=offer)
        b=self.body('sealed',path='online',delay=8500,window=95000)
        ask=self.offer(b)
        self.vote(ask,b)
        yes=self.s()['asks'][ask]['votes'][self.k('a')]['act']
        def check():
            other=self.caller('b','account',since=0,sections=['acts','events','rows','notices','candidateAnchors'],
                              order='forward')
            front=self.caller('b','account-front')
            for key in (yes,delegation):
                self.assertNotIn(key.encode(),encode(other))
                self.assertNotIn(key.encode(),encode(front))
                self.caller('b','one-event','refused',event=key)
                self.caller('b','account','held',since=key)
        check()
        basis=self.vote(ask,b,'db')
        self.act('requester','commit',ask=ask,basis=basis)
        opened=self.caller('a','account',since=0,sections=['open'],order='forward')
        self.act('a','accept-uncertainty','refused',line='north',row='sealed-0',reading=opened['reading'],
                 shown=digest(opened['sections']['open'][0]))
        self.enter(ask,b)
        check()
        self.assertEqual(self.caller('a','one-event',event=yes)['record']['kind'],'yes')
        self.assertEqual(self.caller('a','one-event',event=delegation)['record']['kind'],'temporary handling')
        self.assertEqual(len(self.s()['entries']),1)
        self.act('b','stop',line='north')
        result=self.caller('b','account',since=0,sections=['events','notices'],order='forward')['sections']
        prior,=result['events'][0]['entries']
        self.assertTrue(self.s()['chronology'][0]['entries'][0]['yeses'])
        self.assertNotIn('yeses',prior)
        self.assertEqual(prior['row'],'sealed-0')
        notice,=[r for r in result['notices'] if r['kind']=='stop']
        self.assertEqual(notice['history'],[prior])
