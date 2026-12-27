from copy import deepcopy
from itertools import product

from authority.codec import digest, encode, Invalid, verifies, wall
from authority.enrollment import review_material
from authority.group import joint, WAIT
from authority.terms import check_terms
from .common import Live, after


class Replies:

    def reply(self,who,op,want='ok',**data):
        packet=self.packet(who,op,**data)
        signed=self.r.response(packet)
        self.assertTrue(verifies(signed,self.r.pins['services'][0],'caller-reply'))
        r=signed['body']
        self.assertEqual((r['request'],r['status']),(digest(packet),want))
        return r['result']

class PrivateWords(Replies,Live):
    def test_one_holder_speaking_neither_confirms_that_vote_nor_names_another(self):
        b=self.body('thanks','counter',delay=17000)
        a=self.offer(b)
        self.vote(a,b,'da')
        self.assertEqual(set(self.s()['asks'][a]['votes']),{self.k('a')})
        self.reply('requester','holder-statement','refused',ask=a,words='I approved.')
        self.reply('c','holder-statement','refused',ask=a,words='I approved.')
        self.reply('a','holder-statement','refused',ask=a,words='The others approved.')
        self.reply('a','holder-statement','refused',ask=a,words='I approved.',person=self.k('b'))
        original=self.s()['asks'][a]
        for n in 'ba':
            v=self.reply(n,'holder-statement',ask=a,words='I approved.')
            self.assertEqual(v,dict(act=v['act'],published=False,confirmed=False,authority=False))
            self.assertEqual(self.s()['motions'][self.k(n)][-1]['act'],v['act'])
            other=self.k('b' if n=='a' else 'a')
            self.assertNotIn(v['act'].encode(),encode(self.s()['motions'][other]))
        current=self.s()['asks'][a]
        self.assertEqual({k:v for k,v in current.items() if k!='selfStatements'},original)
        self.assertEqual(len(current['selfStatements']),2)
        self.reply('requester','commit','held',ask=a,basis=current['votes'][self.k('a')]['basis'])
        self.assertFalse(self.s()['manifest'])
        self.assertFalse(self.s()['disclosures'])
        self.assertNotIn('totals',self.reply('db','closed-totals',ask=a))

    def test_list_petitions_pay_and_only_the_matter_waits_on_the_common_clock(self):
        a=self.offer(self.body('price','counter',delay=23000))
        request=self.reply('requester','show-work',ask=a)
        self.assertEqual(request['state'],'under consideration')
        for who in ('a','requester'):
            for i in range(1,10):
                option=({'group':[self.k('b')]},{'confirm':self.k('b')},{})[i%3]
                answer=self.reply(who,'publish-agreement','refused',ask=a,**option)
                self.assertEqual(answer,dict(**request,cost=i,wait=WAIT))
                self.assertNotIn(self.k('b').encode(),encode(answer))
        self.assertEqual(self.s()['asks'][a]['listPetitions'],{self.k('a'):9,self.k('requester'):9})
        self.reply('db','no',line='north')
        self.assertEqual(self.reply('a','publish-agreement','refused',ask=a),
                         dict(**request,cost=10,wait=WAIT))
        self.assertEqual(self.reply('requester','show-work',ask=a),request)
        self.assertFalse(self.s()['disclosures'])


class Joint(Replies,Live):
    def configure(self,t):
        self.expand_north(t,6)
        t['lines']['north'].update(invite='all',totals=dict(minimum=2,groups=[
            [1,2,3,4,5,6],[1,2,3,4,5]]))
        t['limits']['notice']=130

    def test_elected_totals_count_once_and_the_second_would_name_a_silent_holder(self):
        terms=self.t['lines']['north']
        schedule=terms['totals']
        review=review_material(self.t,self.k('a'))
        label=review['terms']['protection']['north']['closedTotals']
        self.assertEqual(label,review['exitManifest']['covered']['north']['closedTotals'])
        self.assertEqual(label['minimum'],2)
        self.assertIn('other answers',label['measure'])
        self.assertIn('changed terms',label['measure'])
        for changed in [dict(minimum=1),dict(minimum=True),dict(groups=[[1,2,3,3]]),
                        dict(groups=[[1,2,3,9]]),dict(groups=[[1,2,3,False]]),dict(target='b')]:
            t=deepcopy(self.t)
            t['lines']['north']['totals'].update(changed)
            with self.assertRaises(Invalid):
                check_terms(t)
        b=self.body('whole','counter',delay=8500,window=9000)
        a=self.offer(b)
        self.assertEqual(self.act('a','review-ask',ask=a)['view']['closedTotals'],label)
        actors=('da','db','dseat0','dseat4')
        for n in actors:
            self.vote(a,b,n)
        present=self.s()['asks'][a]
        order=terms['order']
        signed={i for i,k in enumerate(order,1) if k in present['votes']}
        self.assertEqual(signed,{1,2,3,7})
        self.assertEqual(set(range(1,9))-signed,{4,5,6,8})
        before=self.reply('b','closed-totals',ask=a)
        self.assertEqual(before['state'],'under consideration')
        self.assertNotIn('totals',before)
        self.reply('dseat5','no',line='north')
        self.assertFalse(self.s()['asks'][a]['votes'])
        stopped=self.reply('b','closed-totals',ask=a)
        self.assertEqual(stopped['state'],'under consideration')
        self.assertNotIn('totals',stopped)
        self.assertIsNone(self.reply('b','everyone',ask=a)['own'])
        self.assertNotIn('closedReport',self.s()['asks'][a])
        until=b['batch'][0]['until']
        after(max(0,until+160-wall()))
        self.reply('requester','closed-totals','refused',ask=a)
        self.reply('c','closed-totals','refused',ask=a)
        self.reply('b','closed-totals','refused',ask=a,positions=[1,2,6])
        one=self.reply('a','closed-totals',ask=a)
        self.assertEqual(one['totals']['rows'],[dict(group=1,size=6,originalApprovals=3)])
        self.assertEqual(one['totals']['through'],until)
        self.assertEqual(one['totals'],self.reply('dseat5','closed-totals',ask=a)['totals'])
        for key in order:
            self.assertNotIn(key.encode(),encode(one))
        record=self.s()['asks'][a]['closedReport']
        self.assertEqual(record['through'],until)
        self.assertGreaterEqual(record['at'],until)
        self.assertEqual(record['issued'],one['totals']['rows'])
        self.assertEqual([r['priorOverlap'] for r in record['examination']],[False,True])
        for cell in schedule['groups']:
            _,alone=joint(dict(groups=[cell],minimum=2),signed)
            self.assertEqual(alone[0]['originalApprovals'],3)
        self.assertEqual(set(schedule['groups'][0])-set(schedule['groups'][1]),{6})
        self.assertEqual(record['examination'][0]['approvals']-record['examination'][1]['approvals'],0)
        self.assertEqual(self.reply('b','publish-agreement','refused',ask=a)['state'],'not taken up')
        self.reply('a','holder-statement',ask=a,words='I approved.')
        self.assertNotIn('totals',self.reply('b','closed-totals',ask=a))
        self.assertEqual(self.s()['asks'][a]['closedReport'],record)
        self.assertFalse(self.s()['manifest'])

    def test_joint_suppression_itself_leaves_two_possibilities_for_every_other_position(self):
        for seats,groups in [(4,[[1,2,3,4]]),(8,[[1,2,3,4,5,6],[1,2,3,4,5]]),
                             (8,[[1,2,3,4],[5,6,7,8]]),(8,[[2,3,4,5],[1,2,3,4],[5,6,7,8]])]:
            worlds={}
            terms=dict(groups=groups,minimum=2)
            for votes in product([0,1],repeat=seats):
                yes={i for i,v in enumerate(votes,1) if v}
                _,visible=joint(terms,yes)
                if all(votes):
                    self.assertFalse(visible)
                for i,own in enumerate(votes):
                    worlds.setdefault((i,own,encode(visible)),[]).append(votes)
            self.assertEqual(sum(map(len,worlds.values())),seats*2**seats)
            for (index,own,_),cases in worlds.items():
                for other in range(seats):
                    values={r[other] for r in cases}
                    self.assertEqual(values,{own} if other==index else {0,1})
        a=self.offer(self.body('suppressed','counter',delay=3500))
        self.assertNotIn('totals',self.reply('a','closed-totals',ask=a))


class Retired(Replies,Live):
    def configure(self,t):
        self.expand_north(t,2)
        t['lines']['north'].update(invite='all',totals=dict(minimum=2,groups=[[1,2,3,4]]))
        t['limits']['notice']=130

    def proposal(self,name,actors):
        body=self.body(name,'counter',delay=9000,window=9600)
        ask=self.offer(body)
        for actor in actors:
            self.vote(ask,body,actor)
        return ask,body

    def read_closed(self,ask):
        offer=self.s()['asks'][ask]
        until=offer['body']['batch'][0]['until']
        beat=self.t['limits']['notice']
        after(max(0,until+beat+self.t['limits']['tolerance']+10-wall()))
        result=self.reply('a','closed-totals',ask=ask)
        self.assertEqual(result['state'],'not taken up')
        self.assertGreaterEqual(result['asOf'],until)
        self.assertEqual((result['asOf']-offer['at'])%beat,0)
        for key in self.t['lines']['north']['order']:
            self.assertNotIn(key.encode(),encode(result))
        current=self.reply('a','everyone',ask=ask)
        self.assertIsNone(current['own'])
        self.assertIsNone(current['matching'])
        self.assertFalse(current['history'])
        return {k:v for k,v in result.items() if k not in ('asOf','dated')}

    def test_unreserved_unanimity_lapses_like_one_original_yes(self):
        alone,_=self.proposal('alone',('da',))
        full,_=self.proposal('full',('da','db','dseat0','dseat1'))
        for ask,count in ((alone,1),(full,4)):
            self.assertEqual(len(self.s()['asks'][ask]['votes']),count)
            self.assertTrue(self.reply('a','everyone',ask=ask)['own'])
            self.assertEqual(self.reply('requester','show-work',ask=ask)['state'],'under consideration')
            self.assertNotIn('totals',self.reply('a','closed-totals',ask=ask))
        first=self.read_closed(alone)
        self.assertNotIn('totals',first)
        self.assertEqual(self.read_closed(full),first)
        for ask,count in ((alone,1),(full,4)):
            history=self.s()['asks'][ask]
            self.assertEqual(history['cause'],'lapsed')
            self.assertIsNone(history['commitment'])
            self.assertEqual(history['closedReport']['examination'][0]['approvals'],count)
        self.assertFalse(self.s()['manifest'])

    def test_changed_terms_withhold_the_same_count_with_or_without_a_new_yes(self):
        premise=self.fact('The enrolled first carrier is available.',line='north')
        same,_=self.proposal('same',('da','db','da'))
        waiting,_=self.proposal('waiting',('da','db'))
        answered,body=self.proposal('answered',('da','db'))
        for ask in (waiting,answered):
            original=self.reply('a','everyone',ask=ask)['own']
            self.assertTrue(original)
            selected=self.act('operator','appoint',ask=ask,carrier=self.k('courier'),
                              ground='enrolled order',premise=premise)
            self.assertTrue(selected['decisionBearing'])
            self.assertIsNone(self.reply('a','everyone',ask=ask)['own'])
            self.assertNotEqual(self.reply('a','review-ask',ask=ask)['view']['authority'],original['basis'])
        self.vote(answered,body,'dseat0')
        self.assertFalse(self.s()['asks'][waiting]['votes'])
        self.assertEqual(set(self.s()['asks'][answered]['votes']),{self.k('seat0')})
        control=self.read_closed(same)
        self.assertEqual(control['totals']['rows'],[dict(group=1,size=4,originalApprovals=2)])
        self.assertEqual(len(self.s()['asks'][same]['presented']),3)
        withheld=self.read_closed(waiting)
        self.assertNotIn('totals',withheld)
        self.assertEqual(self.read_closed(answered),withheld)
        for ask in (waiting,answered):
            self.assertNotIn('closedReport',self.s()['asks'][ask])
        self.assertFalse(self.s()['manifest'])
