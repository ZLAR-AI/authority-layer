from copy import deepcopy
import shutil

from authority.client import checked_reply
from authority.codec import digest, encode, verifies, wall
from authority.record import Register
from .common import Live, after


class Faces(Live):
    def configure(self,t):
        t['limits'].update(notice=120000)
        t['lines']['own'].update(attention=1)

    def read(self, actor, op, want='ok', **fields):
        act = self.packet(actor, op, **fields)
        signed = self.r.response(act)
        reply = checked_reply(self.r.pins, signed, act)
        self.assertEqual(signed['kind'], 'caller-reply')
        self.assertEqual(set(reply), {'request','book','status','reason','result'})
        self.assertEqual(reply['status'], want)
        return reply['result']

    def finish(self, name, who, kind, **subject):
        review = self.read(name,'describe-'+kind,person=self.k(who),**subject)
        staged = self.read(name,'stage-'+kind,review=review['review'],shown=digest(review['shown']))
        token = staged['stage']
        after(max(0,staged['after']+10-wall()))
        self.d.guard(who,kind,token,dict(stage=token))
        return self.read(name,kind,stage=token)

    def test_both_personal_clearings_and_withdrawals_hide_the_other_position(self):
        hold = self.read('a','raise-failure',line='north',evidence='check the account')['hold']
        keys = []
        for name, who in (('da','a'),('db','b')):
            result = self.finish(name,who,'clear',hold=hold)
            self.assertEqual(set(result),{'state','statement','granted','personalReceipt','ownCopy'})
            self.assertFalse(result['granted'])
            self.assertEqual(result['statement']['key'],self.k(name))
            self.assertEqual(self.s()['failures'][hold]['decisions'][self.k(who)],result['state'])
            receipt = result['personalReceipt']
            self.assertTrue(verifies(receipt,self.r.pins['services'][0],'personal-copy'))
            self.assertEqual(receipt['body']['result']['state'],result['state'])
            keys.append(result['state'])
            self.assertNotIn(hold.encode(),encode(result))
        self.assertEqual(len(self.s()['clearings']),2)
        for name, who in (('da','a'),('db','b')):
            self.read(name,'no',line='north')
        for name, who in (('db','b'),('da','a')):
            result = self.finish(name,who,'reopen',line='north')
            self.assertEqual(set(result),{'act','granted','personalReceipt','ownCopy'})
            self.assertFalse(result['granted'])
            self.assertNotIn(self.k(who),self.s()['no']['north'])
        self.assertFalse(self.s()['no']['north'])
        own = self.read('da','account',since=0,sections=['acts'],order='forward')
        self.assertIn(keys[0].encode(),encode(own))
        self.assertNotIn(keys[1].encode(),encode(own))
        self.assertEqual(self.read('b','read-statement','refused',hold=hold,
                                  person=self.k('a'),state=keys[0],pair=[1,2]),{})

    def test_same_signed_work_queue_and_presentation_probes_across_three_private_histories(self):
        ask = self.offer(self.body('first',delay=90000,window=150000))
        self.offer(self.body('waiting',delay=90000,window=150000),want='held')
        queries = [self.packet('requester',op,**data) for op,data in (
            ('show-work',dict(ask=ask)),('commit',dict(ask=ask,basis='unknown')),
            ('schedule',dict(line='own')),('escalate-request',dict(ask=ask)),
            ('next-in-line',dict(line='own')),('publish-agreement',dict(ask=ask)),
            ('choose-presentation',dict(voice='based on responses')),
            ('show-work',dict(ask=ask,seen=True)),('show-work',dict(ask=ask)))]
        replies = []
        queue = []
        for i,private in enumerate((None,self.packet('a','defer',until=None),
                                     self.packet('a','no',line='own'))):
            path = self.path.parent/('history'+str(i))
            shutil.copytree(self.path,path)
            desk = Register(path,self.d.pw)
            if private:
                self.assertEqual(checked_reply(desk.pins,desk.response(private),private)['status'],'ok')
            observed = []
            for packet in queries:
                signed = desk.response(packet)
                reply = checked_reply(desk.pins,signed,packet)
                self.assertNotIn(self.k('a').encode(),encode(reply))
                self.assertFalse({'seq','entries','at'} & reply.keys())
                observed.append(encode(signed))
            replies.append(observed)
            raw = desk.receipt(digest(queries[4]))['body']
            queue.append(raw['status'])
            self.assertEqual(Register(path,self.d.pw).audit()['localReplay'],'matched')
        self.assertEqual(queue,['held','held','ok'])
        self.assertEqual(replies[0],replies[1])
        self.assertEqual(replies[0],replies[2])

    def test_signed_personal_reports_carry_their_own_date_and_no_foreign_presentations(self):
        ask = self.offer(self.body('pending','counter',delay=80000,window=160000))
        review = self.read('da','review-ask',ask=ask)
        reports = [('a','routing-ledger',dict(line='north')),('a','handling-account',{}),
                   ('b','routing-ledger',dict(line='north')),('db','motion',dict(since=0)),
                   ('a','protective-copy',dict(line='north')),('a','allowance',dict(line='north')),
                   ('courier','carrier-account',dict(ask=ask)),('a','request-list',{}),
                   ('a','everyone',dict(ask=ask)),('a','account',dict(since='missing'))]
        for actor,op,data in reports:
            packet = self.packet(actor,op,**data)
            signed = self.r.response(packet)
            body = checked_reply(self.r.pins,signed,packet)
            result = body['result']
            self.assertEqual(body['status'],'held' if op=='account' else 'ok',op)
            self.assertEqual(result['asOf'],self.r.receipt(digest(packet))['body']['at'])
            self.assertIn('This is not a live feed.',result['dated'])
            if op=='account':
                self.assertFalse(result['complete'])
                self.assertIn('cannot be established',body['reason'])
            if op=='routing-ledger':
                mine = result['presentations']
                if actor=='a':
                    self.assertEqual(mine[0]['review'],review['review'])
                    self.assertEqual(mine[0]['selection'],review['view']['selection'])
                else:
                    self.assertEqual(mine,[])
                    self.assertNotIn(review['review'].encode(),encode(result))
            changed = deepcopy(signed)
            changed['body']['result'].pop('dated')
            self.assertFalse(verifies(changed,self.r.pins['services'][0],'caller-reply'))

    def test_challenging_a_relationship_cannot_reveal_a_stop_or_reconstruct_a_signer_list(self):
        statement = self.fact(line='north')
        b = self.body('earlier','counter',delay=80000,window=160000,premises=[statement])
        ask = self.offer(b)
        self.offer(self.body('later','counter',delay=80000,window=160000))
        self.vote(ask,b)
        vote = self.s()['asks'][ask]['votes'][self.k('a')]['act']
        reads = self.read('db','dependent-acts',line='north',reference=statement)
        self.assertEqual(reads['statements'][statement]['pending'][0]['ask'],ask)
        self.assertNotIn(vote.encode(),encode(reads))
        stop = self.read('da','stop',line='north')['act']
        relation = self.read('a','group-record',line='north')['relations'][0]['id']
        objection = self.packet('da','challenge-group',line='north',relation=relation)
        signed = self.r.response(objection)
        own = checked_reply(self.r.pins,signed,objection)['result']
        self.assertEqual(own['trace']['relation'],relation)
        views = [self.read('db','group-record',line='north'),
                 self.read('db','account',since=0,sections=['equations'],order='forward'),
                 self.read('db','examine-equation','held',line='north',relation=relation)]
        saved = self.s()['equations'][relation]
        self.assertEqual(saved['objections'][0]['act'],digest(objection))
        self.assertEqual(saved['history'][0]['standingStops'],1)
        self.assertIn(stop,saved['history'][0]['uses'])
        self.assertEqual(views[0]['relations'][0]['status'],'disputed')
        for view in views:
            for ref in (vote,stop,digest(objection),self.k('da'),'standingStops'):
                self.assertNotIn(ref.encode(),encode(view))

    def test_examination_keeps_the_signed_basis_without_exposing_a_second_holders_stop(self):
        hold = self.read('a','raise-failure',line='north',evidence='examine this hold')['hold']
        act = self.finish('da','a','clear',hold=hold)['state']
        other = self.read('db','no',line='north')['act']
        claim = self.packet('da','claim',act=act,words='I was pressured.',details=['One signature.'])
        checked_reply(self.r.pins,self.r.response(claim),claim)
        copy = self.read('x0','examination',act=act)
        self.assertEqual(copy['reports'][0]['report'],digest(claim))
        self.assertEqual(copy['reports'][0]['words'],'I was pressured.')
        self.assertEqual(copy['reports'][0]['details'],['One signature.'])
        self.assertEqual(copy['preserved'][0]['action']['id'],act)
        preserved = self.s()['claims'][act]['preserved'][-1]
        self.assertEqual(preserved['protection']['north'][self.k('b')],other)
        self.assertEqual(copy['basis'],digest(preserved))
        for view in (copy,self.read('b','examination',act=act)):
            for ref in (self.k('a'),self.k('da'),self.k('b'),self.k('db'),other,hold):
                self.assertNotIn(ref.encode(),encode(view))
        proof = self.read('x0','submit-evidence',act=act,kind='record',
                          record='A signed observation.',basis=copy['basis'])
        self.assertEqual(self.s()['claims'][act]['evidence'][0]['act'],proof['evidence'])
        self.assertEqual(self.s()['no']['north'],{self.k('b'):other})

    def test_outsider_knock_cannot_be_used_as_a_membership_directory(self):
        reports = []
        for target in ('a','fresh','b','stranger'):
            act = self.packet('other','knock',target=self.k(target),mode='incapacity')
            report = checked_reply(self.r.pins,self.r.response(act),act)
            self.assertEqual(report['status'],'refused')
            self.assertFalse(report['result']['determination'])
            reports.append({k:v for k,v in report.items() if k!='request'})
        self.assertTrue(all(r==reports[0] for r in reports))
        self.assertFalse(self.s()['cases'])
        self.assertTrue(any(r['event']=='without standing'
                            for r in self.read('a','motion',since=0)['events']))
