from copy import deepcopy

from authority.client import accepted, checked_reply
from authority.codec import Invalid, digest, wall
from authority.protection import holds_for
from authority.record import Register
from .common import Live, after


class PersonalHistory(Live):
    def configure(self,t):
        t['roles']['reader'].append(self.k('stranger'))
        t['people'][self.k('b')]['read']=[self.k('stranger')]

    def denied(self,packet):
        reply=self.r.response(packet)
        self.assertEqual(checked_reply(self.r.pins,reply,packet),dict(
            book=self.r.book,request=digest(packet),status='refused',reason='unavailable',result={}))

    def test_two_clearings_for_one_holder_require_distinct_signed_inquiries_in_both_orders(self):
        person,other=self.k('a'),self.k('b')
        first=self.act('a','raise-failure',line='north',evidence='first observation')['hold']
        early=self.reconsider(hold=first)
        one=dict(hold=first,person=person,state=early['state'],pair=[0,1])
        pending=self.packet('reader','read-statement',**one)
        neighbor=self.reconsider('db','b',hold=first)
        theirs=dict(hold=first,person=other,state=neighbor['state'],pair=[0,2])
        self.act('a','report-loss')
        self.replacement()
        second=self.act('fresh','raise-failure',line='north',evidence='second observation')['hold']
        late=self.reconsider('fresh','a',hold=second)
        two=dict(hold=second,person=person,state=late['state'],pair=[1,2])
        latest=self.act('fresh','raise-failure',line='north',evidence='still unresolved')['hold']
        standing={(second,other),(latest,person),(latest,other)}
        self.assertEqual(set(holds_for(self.s(),'north')),standing)
        for row,actor in ((early,'da'),(late,'fresh')):
            self.assertEqual(row['statement'],dict(key=self.k(actor),recorded=True,
                when=self.r.receipt(row['state'])['body']['at'],
                wording="the register's statement that this key lifted your hold at the time shown"))
        self.assertLess(early['statement']['when'],late['statement']['when'])
        self.d.r=self.r=Register(self.path,self.d.pw)
        for target,wrong in ((one,two),(two,one)):
            self.denied(self.packet('stranger','read-statement',**target))
            self.denied(self.packet('fresh','read-statement',**target))
            self.denied(self.packet('reader','read-statement',**dict(target,state=wrong['state'])))
            self.denied(self.packet('reader','read-statement',**dict(target,hold=latest)))
        self.denied(self.packet('reader','read-statement',**theirs))
        self.assertFalse(self.s()['spentQueries'])

        requests=[self.packet('reader','read-statement',**two),pending,
                  self.packet('reader','read-statement',**one),self.packet('reader','read-statement',**two)]
        uses=[]
        notices=[]
        for i,(target,row) in enumerate(((two,late),(one,early),(one,early),(two,late))):
            packet=requests[i]
            reply=self.r.response(packet)
            result=accepted(self.r.pins,packet,reply)
            self.assertEqual(set(reply['body']),{'book','request','status','reason','result'})
            self.assertEqual(reply['body']['reason'],'issuer statement only')
            self.assertEqual(set(result),{'statement','inquiry','asOf','dated','notice'})
            self.assertEqual(result['statement'],row['statement'])
            self.assertEqual(result['inquiry'],digest(packet))
            for different in requests:
                if different != packet:
                    with self.assertRaises(Invalid):
                        accepted(self.r.pins,different,reply)
            self.denied(packet)
            token=digest(['clear',target['hold'],person,target['state']])
            uses.append(dict(which=token,key=self.k('reader'),when=result['asOf'],request=digest(packet)))
            notices.append((target['hold'],target['state'],self.k('reader'),result['asOf'],digest(packet)))
        self.assertEqual(len({r['request'] for r in uses}),4)
        self.assertEqual(self.s()['spentQueries'],uses)
        with self.r._connection() as db:
            for use in uses:
                for pair in ([0,1],[1,2],[0,2]):
                    self.assertEqual(self.r._read_split(db,digest(['read',use['request']]),pair),use)

        packet=self.packet('stranger','read-statement',**theirs)
        result=accepted(self.r.pins,packet,self.r.response(packet))
        self.assertEqual(result['statement'],neighbor['statement'])
        separate=[(first,neighbor['state'],self.k('stranger'),result['asOf'],digest(packet))]
        for holder,expected in (('a',notices),('b',separate)):
            query=self.packet(holder,'account',since=0,sections=['notices'],order='forward')
            account=accepted(self.r.pins,query,self.r.response(query))
            self.assertEqual([(n['hold'],n['state'],n['reader'],n['at'],n['inquiry'])
                              for n in account['sections']['notices'] if n['kind']=='statement read'],expected)
        self.assertEqual(set(holds_for(self.s(),'north')),standing)
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])


    def test_two_surviving_states_of_the_same_personal_hold_are_read_in_both_orders(self):
        import shutil
        hold=self.act('da','raise-failure',line='own',evidence='initial loss')['hold']
        other=self.path.parent/'other'
        shutil.copytree(self.path,other)
        first=self.reconsider('da','a',hold=hold)
        self.d.r=self.r=Register(other,self.d.pw)
        self.assertEqual(holds_for(self.s(),'own'),[(hold,self.k('a'))])
        self.act('a','report-loss')
        self.replacement()
        second=self.reconsider('fresh','a',hold=hold)
        self.assertNotEqual(first['state'],second['state'])
        self.assertNotEqual(first['statement']['key'],second['statement']['key'])
        self.assertLess(first['statement']['when'],second['statement']['when'])
        locations=[(self.path,first),(other,second)]
        counts=[0,0]
        for i in (0,1,1,0):
            location,issued=locations[i]
            self.d.r=self.r=Register(location,self.d.pw)
            query={'hold':hold,'state':issued['state'],'person':self.k('a'),'pair':[i,2]}
            self.denied(self.packet('reader','read-statement',
                                    **dict(query,state=locations[1-i][1]['state'])))
            request=self.packet('reader','read-statement',**query)
            response=accepted(self.r.pins,request,self.r.response(request))
            self.assertEqual(response['statement'],issued['statement'])
            self.assertEqual(response['inquiry'],digest(request))
            self.denied(request)
            counts[i]+=1
            state=self.s()
            self.assertEqual(len(state['spentQueries']),counts[i])
            self.assertEqual(state['failures'][hold]['decisions'],{self.k('a'):issued['state']})
            self.assertFalse(state['manifest'] or state['entries'])
            self.assertEqual(self.r.audit()['localReplay'],'matched')
        self.assertEqual(counts,[2,2])


class PersonalCost(Live):
    def configure(self,t):
        t['people'][self.k('a')]['valuation']['own']='critical'

    def test_one_critical_unit_needs_the_full_cost_display_even_with_a_separate_confirmation(self):
        request=self.body('personal-minimum',units=1,delay=20000)
        ask=self.offer(request)
        for change in ('omit','reduce','intact'):
            query=self.packet('da','review-ask',ask=ask)
            review=accepted(self.r.pins,query,self.r.response(query))
            view=review['view']
            self.assertEqual(view['offer']['batch'][0]['units'],1)
            self.assertEqual((view['yourValuation'],view['tier']),('critical','critical'))
            self.assertEqual(view['tierCost'],dict(exercises=3,second=True,localStores=3,
                                                    separateInstrument=True,costToPerson=0))
            shown=deepcopy(view)
            if change=='omit':
                del shown['tierCost']
            if change=='reduce':
                shown['tierCost']['exercises']=1
            self.act('reviewer','second-look',ask=ask,basis=view['authority'])
            after(max(0,review['step']['earliest']+5-wall()))
            data=dict(ask=ask,review=review['review'],shown=digest(shown),
                      until=request['batch'][0]['until']+5000)
            self.d.guard('a','yes',review['review'],data)
            if change!='intact':
                self.act('da','yes','held',**data)
                self.assertEqual(self.d.last['reason'],'presentation changed')
                self.assertFalse(self.s()['asks'][ask]['votes'])
                self.act('aExit','private-exit',occasion=review['review'])
            else:
                signed=self.act('da','yes',**data)
                vote=self.s()['asks'][ask]['votes'][self.k('a')]
                self.assertEqual((vote['act'],vote['tier'],vote['shown']),(signed['act'],'critical',digest(view)))
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])
