from authority.codec import Unavailable, digest, wall, verifies, encode
from authority.record import Register, Entrance, ALIASES, parse, root_of, join_statement
from .common import Live, Desk, after


class Recording(Live):
    def test_one_destination_names_two_entrances_another_undertakes_neither(self):
        first=self.body(path='online')
        other=self.body(occ='copy',path='counter')
        a=self.approve(first,('da','db'))
        duplicate=self.offer(other)
        local=self.act('a','no',line='north')
        self.assertEqual(local['covered'],['counter','online'])
        self.assertIn('It does not cover south',local['wording'])
        self.assertEqual({self.s()['asks'][i]['state'] for i in (a,duplicate)},{'closed'})
        self.assertIsNone(self.offer(self.body(occ='outside',path='south'),want='refused'))
        other=Desk(self.path.parent/'elsewhere',self.d.keys)
        other.t['lines']['north']['paths']=['other-counter']
        other.different=self.r.declare(self.t)
        other.act('prior','propose-setup','refused',terms=other.t,declaration=other.different)
        other.enroll()
        packet=self.packet('a','no',line='north')
        other.send(packet,'refused')
        self.assertFalse(other.state()['no']['north'])
        self.assertTrue(self.s()['no']['north'])
        self.assertEqual(other.r.audit()['localReplay'],'matched')

    def test_three_signed_committed_heads_are_read_before_confirming_even_on_a_quiet_day(self):
        p=self.packet('da','no',line='own')
        self.assertIsNone(self.r.confirmation(digest(p)))
        slip=Entrance(self.path).leave(p)
        self.assertEqual(slip['effect'],'unconfirmed')
        self.assertEqual(self.r.audit()['inbox'],1)
        self.assertIsNone(self.r.confirmation(digest(p)))
        self.r.reconcile()
        proof=self.r.confirmation(digest(p))
        b=proof['body']
        self.assertTrue(verifies(proof,self.r.pins['services'][2],'local-confirmation'))
        self.assertTrue(b['onTime'])
        self.assertLess(b['confirmed'],b['due'])
        self.assertLessEqual(b['recorded'],b['confirmed'])
        self.assertIn('all three local places',b['wording'])
        self.assertIn('still due',self.r.receipt(digest(p))['body']['result']['confirmation'])
        self.assertFalse(self.r.audit()['confirmationOutstanding'])
        import hashlib
        with self.r._connection() as db:
            n=self.silent_position(db,digest(p))
            head=self.r._checkpoint(db,n)
            fact=db.execute('SELECT fact FROM journal WHERE seq=?',(n,)).fetchone()[0]
            self.assertEqual(len(set(head['pad'])),3)
            self.assertEqual(head['batch'],root_of([hashlib.sha256(fact).hexdigest(),*head['pad']]))
            self.assertNotIn(self.k('a').encode(),encode(head))
            self.assertNotEqual(head['batch'],self.r._checkpoint(db,n+1)['batch'])

    def silent_position(self,db,ref):
        for seq,raw in db.execute('SELECT seq,fact FROM journal WHERE seq>0'):
            if self.r._decrypt(['event',seq],raw)['receipt']['body']['request']==ref:
                return seq
        self.fail('act missing')

    def test_two_states_of_one_failure_each_need_two_stores_and_a_fresh_inquiry(self):
        h=self.act('da','raise-failure',line='north',evidence='unconfirmed')['hold']
        u=self.reconsider(hold=h)
        v=self.reconsider('db','b',hold=h)
        self.assertNotEqual(u['state'],v['state'])
        for who,val in [('b',v),('a',u),('a',u),('b',v)]:
            k=self.k(who)
            read=self.act('reader','read-statement',hold=h,person=k,state=val['state'],pair=[2,0])
            self.assertEqual(read['statement'],val['statement'])
            self.assertNotIn('otherHoldsRemain',read)
            self.assertNotIn('evidence',read)
            self.assertEqual(set(read['statement']),{'key','recorded','when','wording'})
        self.assertEqual(len(self.s()['spentQueries']),4)
        self.act('reader','read-statement','refused',hold=h,person=self.k('b'),state=u['state'],pair=[1,0])
        self.act('reader','read-statement','refused',hold=h,person=self.k('b'),pair=[1,2])
        with self.r._connection() as db:
            token=digest(['clear',h,self.k('a'),u['state']])
            shares=[(i,parse(db.execute('SELECT part FROM '+table+'.pieces WHERE token=?',
                           (token,)).fetchone()[0])) for i,table in enumerate(ALIASES)]
            for i,left in enumerate(shares):
                with self.assertRaises(Unavailable):
                    join_statement(token,left,left)
                self.assertNotIn(self.k('da').encode(),encode(left[1]))
                q=join_statement(token,left,shares[(i+1)%3])
                self.assertTrue(verifies(q,self.r.pins['services'][0],'custody'))
                self.assertEqual(q['body']['statement'],u['statement'])

    def test_old_presentation_cannot_replace_new_loss_or_steal_the_open_device(self):
        premature=self.packet('a','recover',epoch=2,new=self.k('fresh'),proof=self.device_proof())
        after(30)
        self.act('a','report-loss')
        self.send(premature,'held')
        self.act('b','report-loss')
        r=self.act('a','begin-return',epoch=2,device=self.k('fresh'),proof=self.device_proof())
        self.act('b','recover','refused',new=self.k('fresh'),epoch=2,proof=self.device_proof(name='b'))
        self.act('a','recover','held',new=self.k('fresh2'),epoch=2,proof=self.device_proof(dev='fresh2'))
        bad=self.packet('a','own-return',opening=r['opening'])
        bad['body']['at']+=self.t['limits']['maximum']
        self.send(self.d.keys['a'].sign('act',bad['body']),'held')
        self.assertTrue(self.s()['people'][self.k('a')]['loss'])
        self.returning('a',r['opening'])
        self.assertEqual(self.s()['devices'][self.k('fresh')],self.k('a'))
        self.assertTrue(self.s()['people'][self.k('b')]['loss'])

    def test_expiry_by_receiving_service_alone_releases_and_notifies(self):
        b=self.body(delay=1400,window=1950)
        a=self.approve(b)
        until=b['batch'][0]['until']
        after(max(0,until+25-wall()))
        disk=Register(self.path,self.d.pw)
        disk.reconcile()
        s=self.s()
        self.assertEqual(s['entries'][0]['kind'],'released')
        self.assertEqual(s['entries'][0]['controller'],self.r.pins['services'][0])
        self.assertFalse(s['exposure']['own']['held'])
        self.assertIn('released',s['notices'][self.k('a')][-1]['wording'])
        self.enter(a,b,want='refused')
        self.r.reconcile()
        self.assertEqual(self.r.audit()['localEntries'],1)


class Late(Live):
    def configure(self,t):
        t['limits']['batch']=360

    def test_interruption_after_commit_before_confirmation_never_reports_a_timely_no(self):
        class CrashAfterCommit(Register):
            def _publish(self,s,pointer,separate=None):
                raise OSError('test interruption before final confirmation')
        disk=CrashAfterCommit(self.path,self.d.pw)
        p=self.packet('a','stop',line='own')
        with self.assertRaises(OSError):
            disk.submit(p)
        self.assertTrue(self.r.audit()['confirmationOutstanding'])
        self.assertIsNone(self.r.confirmation(digest(p)))
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(p))
        after(420)
        self.act('a','scope')
        proof=self.r.confirmation(digest(p))['body']
        self.assertFalse(proof['onTime'])
        self.assertIn('hold',proof['wording'])
        self.assertEqual(len(self.s()['failures']),1)
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(p))
        self.assertEqual(len(self.s()['chronology']),1)

    def test_new_stakeholder_has_their_own_forward_protection(self):
        old=self.act('a','raise-failure',line='own',evidence='earlier')['hold']
        self.act('a','affects',line='own',person=self.k('c'),evidence='new burden')
        h=self.act('c','raise-failure',line='own',evidence='current')['hold']
        self.assertNotIn(self.k('c'),self.s()['failures'][old]['protects'])
        self.assertIn(self.k('c'),self.s()['failures'][h]['protects'])
        self.act('a','describe-clear','refused',person=self.k('c'),hold=h)
        self.act('dc','no',line='own')
        self.assertTrue(self.act('c','protective-copy',line='own')['latest'])
        self.assertTrue(self.reconsider('dc','c',hold=h)['otherHoldsRemain'])
