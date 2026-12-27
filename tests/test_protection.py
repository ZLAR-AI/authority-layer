from authority.codec import Key, digest, Invalid, Unavailable, encode, parse, verifies, wall
from authority.protection import spare, present_spare, destroy_spare, holds_for
from authority.record import Entrance, Register, join_statement
from .common import Live, after


class Protect(Live):
    def test_stop_survives_loss_receipt_and_cannot_reopen_other_person(self):
        a=self.act('da','no',line='north')
        self.assertEqual(a['covered'],['counter','online'])
        self.assertIn('south',a['outside'])
        self.assertEqual(a['demand'],'retired')
        self.act('db','no',line='north')
        self.act('dc','no','refused',line='north')
        self.act('a','report-loss')
        self.act('da','describe-reopen','held',line='north',person=self.k('a'))
        self.act('da','recover','refused',new=self.k('fresh'),epoch=2,proof=self.device_proof())
        self.replacement()
        self.assertIn(self.k('da'),self.s()['retired'])
        self.act('da','describe-reopen','refused',line='north',person=self.k('a'))
        self.assertEqual(self.act('fresh','protective-copy',line='north')['latest'],a['act'])
        self.act('fresh','describe-reopen','refused',line='north',person=self.k('b'))
        self.assertFalse(self.reconsider('fresh','a','north')['available'])
        self.assertTrue(self.reconsider('db','b','north')['available'])
        self.assertEqual(self.s()['no']['north'],{})
        self.assertEqual(len(self.s()['authority']),4)

    def test_personal_hold_threshold_pairs_replay_and_cancel(self):
        key=self.act('da','raise-failure',line='north',evidence='unconfirmed copy')['hold']
        self.assertEqual(len(holds_for(self.s(),'north')),2)
        self.act('operator','describe-clear','refused',hold=key,person=self.k('a'))
        self.act('b','describe-clear','refused',hold=key,person=self.k('a'))
        st=self.reconsider(hold=key,end=False)
        self.act('a','cancel-clear',stage=st)
        self.act('da','clear','refused',stage=st)
        out=self.reconsider(hold=key)
        self.assertTrue(out['otherHoldsRemain'])
        self.assertEqual(len(holds_for(self.s(),'north')),1)
        self.assertFalse(self.reconsider('db','b',hold=key)['otherHoldsRemain'])
        self.assertIn(key,self.s()['failures'])
        query=dict(hold=key,person=self.k('a'),state=out['state'],pair=[0,0])
        self.act('reader','read-statement','refused',**query)
        for pair in ([0,1],[0,2],[2,1]):
            query['pair']=pair
            self.act('da','read-statement','refused',**query)
            pkt=self.packet('reader','read-statement',**query)
            reply=self.send(pkt)
            self.assertEqual(reply['statement'],out['statement'])
            self.assertEqual(reply['statement']['key'],self.k('da'))
            self.send(pkt,'refused')
        self.assertEqual(len(self.s()['spentQueries']),3)
        self.act('reader','read-statement','refused',**{**query,'person':self.k('b')})
        self.act('reader','read-statement','refused',**{**query,'state':'missing'})
        self.assertNotIn(b'unconfirmed copy',(self.path/'destination.sqlite').read_bytes())
        self.assertNotIn(self.k('da').encode(),(self.path/'witness.sqlite').read_bytes())

    def test_clearing_personal_copy_is_optional_and_destroyed_locally(self):
        k=self.act('a','raise-failure',line='own',evidence='held for me')['hold']
        stage=self.reconsider(hold=k,end=False)
        after(52)
        self.d.guard('a','clear',stage,dict(stage=stage))
        act=self.packet('da','clear',stage=stage)
        rec=self.r.submit(act)
        self.assertEqual(rec['body']['status'],'ok')
        path=self.path.parent/'one.vault'
        pins=self.r.pins
        spare(path,self.d.pw,act,rec,pins,self.d.keys['da'])
        replay=present_spare(path,self.d.pw,self.d.keys['da'],pins)
        self.assertEqual(replay['act'],act)
        self.assertEqual(replay['receipt'],rec['body']['result']['personalReceipt'])
        with self.assertRaises(Unavailable):
            present_spare(path,self.d.pw,self.d.keys['db'],pins)
        destroy_spare(path,self.d.pw,self.d.keys['da'],pins)
        self.assertFalse(path.exists())
        row=self.act('reader','read-statement',hold=k,person=self.k('a'),
                     state=rec['body']['result']['state'],pair=[1,2])
        self.assertEqual(row['statement'],rec['body']['result']['statement'])

    def test_offline_stop_one_route_and_outstanding_marker(self):
        box=Entrance(self.path)
        (self.path/'first').rename(self.path/'off')
        stop=self.packet('a','stop',line='own')
        slip=box.leave(stop)
        self.assertEqual(slip['copies'],1)
        self.assertEqual(slip['effect'],'unconfirmed')
        (self.path/'second').rename(self.path/'off2')
        with self.assertRaises(Unavailable):
            self.act('prior','scope')
        (self.path/'off').rename(self.path/'first')
        with self.assertRaises(Unavailable):
            self.act('prior','scope')
        (self.path/'off2').rename(self.path/'second')
        self.r.reconcile()
        self.assertEqual(self.r.audit()['inbox'],0)
        self.assertEqual(self.r.receipt(digest(stop))['body']['status'],'ok')
        box.leave(stop)
        self.r.reconcile()
        self.assertEqual(len(self.s()['chronology']),1)

    def test_competing_claims_freeze_and_exposure_without_test_or_verdict(self):
        self.act('firstAid','position',person=self.k('a'))
        self.act('altAid','cut-help',person=self.k('a'))
        self.act('a','report-loss')
        opening=self.act('a','begin-return',epoch=2,device=self.k('fresh'),proof=self.device_proof())['opening']
        self.act('firstAid','own-return','refused',opening=opening)
        content=self.act('a','return-copy',opening=opening)['copy']
        self.act('a','contest-return','held',epoch=2,device=self.k('fresh2'),proof=self.device_proof(dev='fresh2'))
        st=self.s()
        self.assertEqual(st['disclosures'][0]['view'],content)
        self.assertTrue(st['disclosures'][0]['sequestered'])
        self.assertTrue(st['notices'][self.k('firstAid')])
        self.act('a','own-return','held',opening=opening)
        self.act('operator','resolve-return','fenced',person=self.k('a'))
        self.assertEqual(self.act('operator','request-test','refused',person=self.k('a'))['testsRequired'],0)
        self.act('a','no',line='own')
        self.assertTrue(self.s()['people'][self.k('a')]['competing'])

    def test_late_contest_never_reopens_and_a_helper_can_never_return(self):
        self.act('a','no',line='own')
        self.act('a','facility-loss',person=self.k('a'),facility='red')
        self.act('firstAid','position','refused',person=self.k('a'))
        self.act('altAid','position',person=self.k('a'))
        self.act('a','report-loss')
        r=self.act('a','begin-return',epoch=2,device=self.k('fresh'),proof=self.device_proof())
        self.act('altAid','own-return','refused',opening=r['opening'])
        returned=self.returning('a',r['opening'])
        self.assertEqual(returned['declarant'],self.k('a'))
        self.assertIn('own',returned['stopped'])
        contest=self.act('a','contest-return',epoch=3,device=self.k('fresh2'),
                         proof=self.device_proof(dev='fresh2',epoch=3))
        self.assertFalse(contest['changed'])
        self.assertEqual(self.s()['returns'][self.k('a')]['state'],'complete')
        self.act('altAid','answer-contest','refused',contest=contest['contest'],answer='acknowledge')
        self.act('a','answer-contest',contest=contest['contest'],answer='refuse')
        self.assertIn(self.k('a'),self.s()['no']['own'])
