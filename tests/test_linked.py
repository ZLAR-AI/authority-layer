from copy import deepcopy
import secrets

from authority.codec import Unavailable, digest, encode, verifies, wall
from authority.record import Entrance, Register
from .common import Desk, Live, after


class Linked(Live):
    def caller(self,packet,want='ok',desk=None):
        register=desk or self.r
        answer=register.response(packet)
        self.assertTrue(verifies(answer,register.pins['services'][0],'caller-reply'))
        body=answer['body']
        self.assertEqual(body['book'],register.book)
        self.assertEqual(body['request'],digest(packet))
        self.assertIn(body['status'],(want,) if isinstance(want,str) else want)
        return body['result']

    def signed_commit(self,body):
        ask=self.offer(body)
        basis=self.vote(ask,body)
        self.assertEqual(self.vote(ask,body,'db'),basis)
        return ask,self.packet('requester','commit',ask=ask,basis=basis)

    def carrier(self,ask,b):
        row=b['batch'][0]
        return self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))

    def unavailable(self,packet):
        witness=self.path/'witness.sqlite'
        offline=self.path/'offline'
        witness.rename(offline)
        try:
            with self.assertRaises((Unavailable,OSError)):
                self.r.response(packet)
        finally:
            offline.rename(witness)
        self.assertIsNone(self.r.receipt(digest(packet)))

    def test_identical_elections_in_two_books_share_neither_a_vote_nor_a_stop(self):
        other=Desk(self.path.parent/'separate',self.d.keys)
        other.t=deepcopy(self.t)
        other.act('prior','propose-setup','refused',terms=other.t,declaration=self.r.declare(self.t))
        other.enroll()
        self.assertNotEqual(other.r.book,self.r.book)
        self.assertNotEqual(other.r.pins['services'],self.r.pins['services'])
        self.assertEqual(other.state()['terms'],self.s()['terms'])
        self.assertNotEqual(other.state()['activation']['proposal'],self.s()['activation']['proposal'])
        for code in ('u-004','u-043','u-044','u-057'):
            other.act('prior','parked','parked',question=code)
            self.assertEqual((other.last['reason'],other.last['result']),(code,{}))
        b=self.body(path='online',delay=4500)
        ask,commit=self.signed_commit(b)
        other.send(commit,'refused')
        self.assertFalse(other.state()['manifest'])
        refusal=other.packet('a','no',line='north')
        other.send(refusal)
        self.send(refusal,'refused')
        self.assertFalse(self.s()['no']['north'])
        self.assertEqual(other.state()['no']['north'],{self.k('a'):digest(refusal)})
        self.send(commit)
        self.enter(ask,b)
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled'])
        self.assertFalse(other.state()['entries'])
        self.assertEqual(Register(other.path,other.pw).audit()['localReplay'],'matched')

    def test_each_signer_can_stop_both_entrances_before_commit_and_old_votes_stay_dead(self):
        for who in 'ab':
            for path in ('counter','online'):
                b=self.body(who+path,path=path,delay=18000)
                ask,signed=self.signed_commit(b)
                packet=self.packet(who,'stop',line='north')
                if path=='online':
                    (self.path/'first').rename(self.path/'down')
                    try:
                        self.assertEqual(Entrance(self.path).leave(packet)['copies'],1)
                    finally:
                        (self.path/'down').rename(self.path/'first')
                else:
                    self.send(packet)
                self.assertEqual(self.caller(signed,'held'),{'next':'Use show-work for the dated outcome.'})
                stop=self.r.receipt(digest(packet))['body']['result']
                self.assertEqual(stop['covered'],['counter','online'])
                self.assertIn('south',stop['outside'])
                self.assertEqual(self.s()['asks'][ask]['votes'],{})
                self.assertEqual(self.s()['no']['north'],{self.k(who):digest(packet)})
                self.assertFalse(self.reconsider('d'+who,who,'north')['granted'])
                self.act('requester','commit','refused',**signed['body']['data'])
                self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_missing_witness_strands_commit_and_delivery_and_the_waiting_stop_wins(self):
        b=self.body(path='counter',delay=4500)
        ask,commit=self.signed_commit(b)
        self.unavailable(commit)
        self.assertFalse(self.s()['manifest'])
        self.send(commit)
        before=self.s()['manifest']
        signed=self.carrier(ask,b)
        after(max(0,b['batch'][0]['earliest']+30-wall()))
        self.unavailable(signed)
        self.assertFalse(self.s()['entries'])
        self.assertEqual(self.s()['manifest'],before)
        stop=self.packet('b','stop',line='north')
        Entrance(self.path).leave(stop)
        self.send(signed,'refused')
        s=self.s()
        self.assertEqual([e['kind'] for e in s['entries']],['released'])
        self.assertEqual(s['exposure']['north']['held'],0)
        self.assertEqual(s['no']['north'],{self.k('b'):digest(stop)})
        self.assertLess(self.r.receipt(digest(stop))['body']['seq'],self.d.last['seq'])

    def test_after_a_new_interest_all_three_confirmations_can_still_be_stopped(self):
        b=self.body(path='counter',delay=4500)
        ask=self.approve(b,('da','db'))
        before=self.carrier(ask,b)
        self.act('requester','affects',line='north',person=self.k('c'),evidence='shared interest')
        self.assertFalse(self.s()['asks'][ask]['votes'])
        after(max(0,b['batch'][0]['earliest']+30-wall()))
        self.send(before,'held')
        for device in ('da','db','dc'):
            self.vote(ask,b,device)
        self.assertEqual(set(self.s()['asks'][ask]['votes']),{self.k(n) for n in 'abc'})
        later=self.carrier(ask,b)
        self.act('db','no',line='north')
        self.send(later,'refused')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released'])

    def test_reopening_grants_no_vote_and_either_path_still_needs_its_own_exact_terms(self):
        for signer in 'ab':
            self.act(signer,'no',line='north')
        stage=self.reconsider(line='north',end=False)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        self.act('da','reopen','held',stage=stage)
        self.d.guard('a','reopen',stage,dict(stage=stage),'refused',peer=None)
        self.d.guard('a','reopen',stage,dict(stage=stage))
        signed=self.packet('da','reopen',stage=stage)
        self.unavailable(signed)
        self.assertEqual(len(self.s()['no']['north']),2)
        first=self.send(signed)
        self.assertFalse(first['granted'] or first['available'])
        self.assertFalse(self.reconsider('db','b','north')['granted'])
        self.assertFalse(self.s()['manifest'])
        one=self.body('first',path='counter',delay=18000)
        two=self.body('second',path='online',delay=18000)
        a,packet=self.signed_commit(one)
        b,other=self.signed_commit(two)
        for ask,wrong in ((a,other),(b,packet)):
            self.act('requester','commit','refused',ask=ask,basis=wrong['body']['data']['basis'])
            self.assertEqual(self.d.last['reason'],'exact terms only')
        self.assertFalse(self.s()['manifest'])
        self.send(packet)
        self.send(other)
        self.assertEqual(set(self.s()['manifest']),{'first-0','second-0'})
        self.act('a','stop',line='north')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released','released'])

    def test_late_relay_cannot_extend_either_window_and_a_signed_stop_keeps_the_first_entry(self):
        work=[]
        for occ,path in (('first','online'),('next','counter')):
            b=self.body(occ,path=path,delay=4200)
            ask=self.approve(b,('da','db'))
            token=secrets.token_urlsafe(32)
            self.act('a','wait-channel',ask=ask,secretHash=digest(token))
            work.append((ask,b,self.packet('stranger','wait',ask=ask,secret=token)))
        after(max(0,work[-1][1]['batch'][0]['earliest']+30-wall()))
        for ask,b,p in work:
            self.send(p,'refused')
            self.assertEqual(self.d.last['reason'],'outside recall horizon')
            self.assertFalse(self.s()['asks'][ask]['pauses'])
        self.enter(*work[0][:2])
        first=self.s()['entries'][0]
        stop=self.act('b','stop',line='north')
        self.assertEqual([r['row'] for r in stop['earlierEntries']],['first-0'])
        self.enter(*work[1][:2],want='refused')
        self.assertEqual(self.s()['entries'][0],first)
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled','released'])

    def test_both_elected_helpers_can_position_in_turn_but_only_the_person_returns(self):
        who=self.k('a')
        pair=[self.k(n) for n in ('firstAid','altAid')]
        self.assertEqual(self.s()['activation']['choices'][who]['roster'],pair)
        self.apply(self.answer(self.case()))
        epoch=self.s()['people'][who]['epoch']
        opening=self.act('a','begin-return',device=self.k('fresh'),epoch=epoch,
                         proof=self.device_proof(epoch=epoch))['opening']
        self.act('firstAid','position',person=who)
        self.act('a','facility-loss',person=who,facility='red')
        self.assertEqual(self.act('a','help-routes',person=who)['usable'],[self.k('altAid')])
        self.act('firstAid','position','refused',person=who)
        self.act('altAid','position',person=who)
        self.act('altAid','own-return','refused',opening=opening)
        r=self.act('a','own-return',opening=opening)
        self.assertEqual([v['by'] for v in r['helpers']],pair)
        self.assertEqual(r['declarant'],who)
        self.assertFalse(self.s()['entries'])

    def test_two_recoveries_preserve_a_stop_and_the_middle_device_cannot_move_to_either_holder(self):
        stop=self.act('da','stop',line='north')['act']
        old=self.packet('da','account',since=0)
        self.act('a','report-loss')
        details=dict(new=self.k('fresh'),epoch=2,proof=self.device_proof())
        step=self.act('a','stage-recovery',**details)['step']
        self.caller(self.packet('b','account',since=0))
        after(max(0,step['earliest']+10-wall()))
        self.d.guard('a','recover',step['occasion'],details)
        self.caller(self.packet('a','account',since=0))
        self.act('a','recover',**details)
        middle=self.packet('fresh','account-front')
        self.act('a','report-loss')
        self.replacement(dev='fresh2',epoch=4)
        self.assertEqual(self.caller(old,'refused'),{})
        self.assertEqual(self.caller(middle,'refused'),{})
        self.assertEqual(self.act('fresh2','protective-copy',line='north')['latest'],stop)
        self.assertEqual(self.act('a','one-event',event=stop)['record']['id'],stop)
        self.act('prior','propose-setup','parked',terms=self.t,declaration=self.r.declare(self.t))
        self.assertEqual(self.d.last['reason'],'u-048')
        for name in 'ab':
            self.act(name,'report-loss')
            epoch=self.s()['people'][self.k(name)]['epoch']
            self.act(name,'stage-recovery','refused',new=self.k('fresh'),epoch=epoch,
                     proof=self.device_proof(name,'fresh',epoch))
            self.assertEqual(self.d.last['reason'],'fresh separate device required')
        self.assertEqual(self.s()['no']['north'],{self.k('a'):stop})

    def test_a_prior_signed_read_cannot_reveal_a_later_personal_refusal_or_objection(self):
        old=[self.packet('a','account',since=0),self.packet('da','account-front'),
             self.packet('a','protective-copy',line='own')]
        after(30)
        stop=self.act('a','no',line='own')['act']
        for packet in old:
            with self.subTest(kind=packet['body']['op']):
                self.assertEqual(self.caller(packet,('held','refused')),{})
        fresh=self.caller(self.packet('a','account',since=0))
        self.assertIn(stop,[r['id'] for r in fresh['sections']['acts']])
        self.assertEqual(self.caller(self.packet('da','protective-copy',line='own'))['latest'],stop)
        fact=self.fact()
        single=self.packet('a','one-event',event=fact)
        directed=self.packet('da','account',since=0,order='reverse',sections=['statements'])
        after(30)
        self.dispute(fact)
        for packet in (single,directed):
            with self.subTest(kind=packet['body']['op']):
                self.assertEqual(self.caller(packet,('held','refused')),{})
        self.assertTrue(self.caller(self.packet('a','one-event',event=fact))['record']['warning'])

    def test_other_holders_reads_survive_private_exit_and_public_no_and_replay_stays_spent(self):
        private=self.packet('b','account',since=0,sections=['acts','events','directions'],order='forward')
        self.act('a','stop',line='north')
        stage=self.reconsider(line='north',end=False)
        self.act('aExit','private-exit',occasion=stage)
        first=self.caller(private)
        self.assertEqual(first['sections'],dict(acts=[],events=[],directions=[]))
        self.assertEqual(first['reading'],digest(private))
        self.assertNotIn(stage.encode(),encode(first))
        self.assertEqual(self.caller(private,'refused',Register(self.path,self.d.pw)),{})
        next_query=self.packet('b','account',since=0,sections=['acts','events','directions'],order='forward')
        ref=self.act('da','no',line='north')['act']
        second=self.caller(next_query)
        self.assertFalse(second['sections']['acts'] or second['sections']['events'])
        self.assertNotIn(ref.encode(),encode(second))
        self.assertEqual([v['act'] for v in second['sections']['directions']],[digest(private)])
        self.assertEqual(self.caller(self.packet('b','one-event',event=ref),'refused'),{})
        self.assertEqual(self.caller(self.packet('a','one-event',event=ref))['record']['id'],ref)

    def test_no_cross_reader_or_duplicate_commit_after_reopening_the_same_book(self):
        self.act('a','no',line='north')
        stage=self.reconsider(line='north',end=False)
        after(55)
        self.d.guard('a','reopen',stage,dict(stage=stage))
        self.assertFalse(self.act('da','reopen',stage=stage)['granted'])
        body=self.body(path='counter',delay=5200)
        ask,commit=self.signed_commit(body)
        other=self.caller(self.packet('b','account',since=0,sections=['acts','events'],order='forward'))
        self.assertFalse([r for r in other['sections']['acts'] if r['kind'] in ('no','reopen')])
        self.assertNotIn(stage.encode(),encode(other))
        self.act('firstAid','position',person=self.k('b'))
        row=self.act('requester','offer-amends',line='north',ask=ask)['row']
        self.assertEqual(self.s()['manifest'][row]['personFacility'][self.k('b')],'private')
        original=self.s()['activation']
        self.act('prior','propose-setup','parked',terms=self.t,declaration=self.r.declare(self.t))
        self.assertEqual(self.d.last['reason'],'u-048')
        self.assertEqual(self.s()['activation'],original)
        self.send(commit)
        other_handle=Register(self.path,self.d.pw)
        before=self.s()['manifest']
        self.assertEqual(self.caller(commit,'held',other_handle),{'next':'Use show-work for the dated outcome.'})
        self.assertEqual(other_handle.receipt(digest(commit))['body']['reason'],'reserved')
        self.assertEqual(before,self.s()['manifest'])
        self.enter(ask,body)
        self.assertEqual([v['kind'] for v in self.s()['entries']],['fulfilled'])
        self.assertEqual(other_handle.audit()['localReplay'],'matched')

    def test_missing_custody_blocks_personal_read_and_deposited_stop_and_objection_can_wait(self):
        fact=self.fact(line='north')
        packet=self.packet('b','account',since=0)
        stop=self.packet('b','stop',line='north')
        objection=self.packet('a','dispute',line='north',subject=fact,targets=['use'],timing='now')
        witness=self.path/'witness.sqlite'
        offline=self.path/'offline'
        witness.rename(offline)
        try:
            with self.assertRaises((Unavailable,OSError)):
                self.r.response(packet)
            for note in (stop,objection):
                self.assertEqual(Entrance(self.path).leave(note)['effect'],'unconfirmed')
        finally:
            offline.rename(witness)
        self.assertIsNone(self.r.receipt(digest(packet)))
        self.r.reconcile()
        self.assertEqual(self.s()['no']['north'],{self.k('b'):digest(stop)})
        self.assertEqual(self.r.receipt(digest(objection))['body']['status'],'ok')
        new=self.caller(self.packet('b','account',since=0))
        self.assertIn(digest(stop),[r['id'] for r in new['sections']['acts']])
        self.assertTrue(new['sections']['statements'][0]['challenges'])

    def test_after_reopening_private_exit_and_loss_each_end_the_pending_vote(self):
        self.act('a','no',line='north')
        self.assertFalse(self.reconsider(line='north')['granted'])
        ask,signed=self.signed_commit(self.body('withdrawn',path='counter',delay=18000))
        s=self.s()
        vote=s['asks'][ask]['votes'][self.k('b')]['act']
        token=next(k for k,r in s['ceremonies'].items() if r['signed']==vote)
        Entrance(self.path).leave(self.packet('bExit','private-exit',occasion=token))
        self.send(signed,'refused')
        self.assertEqual(self.s()['asks'][ask]['state'],'closed')
        self.assertFalse(self.s()['no']['north'])
        self.act('db','describe-reopen','refused',person=self.k('b'),line='north')
        other,attempt=self.signed_commit(self.body('lost',path='online',delay=18000))
        self.act('b','report-loss')
        self.send(attempt,'held')
        self.assertFalse(self.s()['asks'][other]['votes'])
        self.replacement('b')
        self.act('requester','commit','held',**attempt['body']['data'])
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_an_isolated_second_stop_loses_after_reopening_and_fresh_joint_votes(self):
        self.act('b','stop',line='north')
        self.assertFalse(self.reconsider('db','b','north')['granted'])
        body=self.body(path='counter',delay=4800)
        ask=self.approve(body,('da','db'))
        stop=self.packet('b','stop',line='north')
        for name in ('first','second'):
            (self.path/name).rename(self.path/(name+'-missing'))
        try:
            with self.assertRaises(Unavailable):
                Entrance(self.path).leave(stop)
        finally:
            for name in ('first','second'):
                (self.path/(name+'-missing')).rename(self.path/name)
        self.assertIsNone(self.r.receipt(digest(stop)))
        self.enter(ask,body)
        earlier=self.send(stop)['earlierEntries'][0]
        self.assertEqual(earlier['stopComparedToEntry'],'earlier')
        self.assertIsNone(earlier['inFlightAtEntry'])
        self.assertFalse(earlier['transmissionEstablished'])
        self.assertEqual([e['kind'] for e in self.s()['entries']],['fulfilled'])


class FirstReading(Live):
    active=False

    def test_presigned_account_and_device_copy_cannot_cross_the_first_activation(self):
        old=[self.packet('a','account',since=0),self.packet('da','protective-copy',line='own')]
        self.d.enroll()
        activation=self.s()['activation']
        for packet in old:
            self.assertLess(packet['body']['at'],activation['at'])
            answer=self.r.response(packet)
            self.assertTrue(verifies(answer,self.r.pins['services'][0],'caller-reply'))
            reply=answer['body']
            self.assertEqual((reply['request'],reply['status'],reply['result']),(digest(packet),'held',{}))
        self.assertFalse(self.s().get('directions',{}).get(self.k('a')))
        current=self.act('a','account',since=0,order='forward',sections=['standing'])
        self.assertEqual(current['sections']['standing']['arrangement'],activation['proposal'])
        self.assertIsNone(self.act('da','protective-copy',line='own')['latest'])
