import copy
import sqlite3
from contextlib import closing

from authority.codec import (Key, Invalid, Unavailable, encode, parse, digest, private_read, verifies,
                             vault_open, vault_save, wall)
from authority.terms import check_terms, FENCES, CLOSED, STATUS, APPLICATIONS, LIMITS
from authority.enrollment import Practice, exercise
from authority.record import Register, Entrance, receipt_ok, established
from .common import Live, after


class Starting(Live):
    active=False

    def test_real_keys_and_verifiable_receipt_in_separate_opening(self):
        file=self.path.parent/'prior.pk8'
        k=self.d.keys['prior']
        k.save(file,self.d.pw)
        self.assertEqual(file.stat().st_mode & 0o777,0o600)
        self.assertIn(b'ENCRYPTED PRIVATE KEY',private_read(file))
        with self.assertRaises(ValueError):
            Key.load(file,b'wrong encrypted password')
        k2=Key.load(file,self.d.pw)
        p=k2.act(self.r.book,'scope',{})
        self.send(p)
        self.send(p,'refused')
        r=Register(self.path,self.d.pw)
        reply=r.receipt(digest(p))
        self.assertEqual(reply['body']['seq'],1)
        self.assertTrue(receipt_ok(reply,r.pins['services'][0],r.book,p))
        self.assertFalse(receipt_ok(reply,k.pub,r.book,p))
        reply['body']['entries'].append('forged')
        self.assertFalse(receipt_ok(reply,r.pins['services'][0],r.book,p))
        self.assertEqual(r.audit()['seq'],2)

    def test_destination_only_exact_signed_terms_no_automatic_acceptance(self):
        proof=self.r.declare(self.t)
        changed=copy.deepcopy(self.t)
        changed['lines']['own']['paths']=['another-path']
        self.act('prior','propose-setup','refused',terms=changed,declaration=proof)
        self.act('stranger','propose-setup','refused',terms=self.t,declaration=proof)
        self.act('prior','propose-setup','refused',terms=self.t,
                 declaration=self.d.keys['prior'].sign('declaration',proof['body']))
        p=self.d.setup_offer()
        self.act('prior','activate','held',proposal=p)
        self.assertIsNone(self.s()['terms'])
        self.act('a','cancel-setup',proposal=p)
        self.act('prior','activate','refused',proposal=p)
        self.assertIsNone(self.s()['plan'])
        self.assertIn('failed',LIMITS[1])
        self.assertIn('[isolated-stop]',LIMITS[2])
        self.assertIn(p,self.s()['canceled'])

    def test_missing_calm_terms_and_incompatible_declarations(self):
        edits=[lambda t:t['people'][self.k('a')]['death'].pop('hold'),
               lambda t:t['people'][self.k('a')].pop('clearing'),
               lambda t:t['people'][self.k('a')].pop('read'),
               lambda t:t['people'][self.k('a')]['incapacity'].update(proof='dated death record'),
               lambda t:t['people'][self.k('a')].update(order=['death','incapacity']),
               lambda t:t['limits'].pop('batch'),lambda t:t['limits'].update(maximum=40),
               lambda t:t['lines']['north']['tiers']['critical'].update(trials=1),
               lambda t:t['lines']['north'].update(paths=['south']),
               lambda t:t.update(automatic=True),lambda t:t.update(independentEvidence='three witnesses'),
               lambda t:t.update(pairs=t['pairs']*2),lambda t:t['criteria'].update(unproven=[])]
        for edit in edits:
            t=copy.deepcopy(self.t)
            edit(t)
            with self.assertRaises(Invalid):
                check_terms(t)
        self.assertEqual(self.r.audit()['seq'],0)

    def test_private_rehearsal_none_and_signed_carry_out(self):
        v=Practice(self.t,self.k('a'))
        self.assertTrue(v.material['examples'])
        for n in ('no','none','yes','wait'):
            self.assertFalse(v.try_answer(n)['operatingAuthority'])
        for units,window,allow,tier in [(1,81,False,'everyday'),(2,82,True,'everyday'),
                                      (10,1000,True,'serious'),(41,8000,False,'critical')]:
            trial=exercise(self.t,self.k('a'),'own',units,window,True)
            self.assertEqual((trial['allowedByTheseFigures'],trial['tier']),(allow,tier))
        v.select('memo','not automatic')
        v.select('other','never crosses')
        with self.assertRaises(Invalid):
            v.exit_manifest(self.d.keys['b'],self.r.book,['memo'])
        packet=v.exit_manifest(self.d.keys['a'],self.r.book,['memo'])
        self.assertEqual(self.r.audit()['seq'],0)
        self.assertNotIn('other',packet['body']['items'])
        self.d.enroll()
        self.act('b','carry-in','refused',manifest=packet)
        self.act('a','carry-in',manifest=packet)
        self.act('a','carry-in','refused',manifest=packet)
        self.assertEqual(self.s()['notes'][digest(packet)]['items'],{'memo':'not automatic'})
        self.assertEqual(self.r.audit()['localEntries'],0)
        v2=Practice(self.t,self.k('a'))
        self.assertEqual('complete',v2.try_answer('leave')['exercise'])
        self.assertFalse(v2.material)

    def test_silent_invitee_requires_chosen_sufficient_accepted_alternative(self):
        h=self.t['people'][self.k('a')]['help']
        h['self']=False
        h['alternatives']=[[self.k('firstAid')]]
        with self.assertRaises(Invalid):
            check_terms(self.t)
        h['alternatives']=[[self.k('firstAid'),self.k('altAid')]]
        h['candidates'][self.k('altAid')]=[['red','power']]
        with self.assertRaises(Invalid):
            check_terms(self.t)
        h['candidates'][self.k('altAid')]=[['blue']]
        h['self']=True
        h['alternatives'].append([self.k('firstAid')])
        p=self.d.setup_offer()
        self.d.accept(p,skip=['altAid'])
        self.d.choose(p,'a',0,'refused')
        self.act('prior','activate','held',proposal=p)
        self.act('a','cancel-setup',proposal=p)
        self.d.enroll(skip=['altAid'],idx=1)
        self.assertEqual([self.k('firstAid')],self.s()['help'][self.k('a')]['roster'])
        self.assertNotIn(self.k('altAid'),self.s()['activation']['duties'])

    def test_scope_replay_clock_and_foreign_envelopes(self):
        wrong=self.d.keys['a'].act('another','scope',{})
        self.send(wrong,'refused')
        p=self.packet('prior','scope')
        p['body']['data']['extra']=True
        self.send(p,'refused')
        self.act('prior','scope','refused',unknown=True)
        self.act('prior','scope')
        self.assertIn('active',self.d.last['result'])
        self.assertFalse(established([3,7,9],[5,8,11],[6,7,11],10))
        self.assertFalse(established([3,7,9],[3,7,9],[40,7,9],10))
        self.assertTrue(established([3,7,9],[3,7,9],[4,8,10],10))
        for raw in (b'{"a":2,"a":3}',b'{"a":-0.5}',b'{"a":NaN}',b'{"t":9007199254740993}'):
            with self.assertRaises(Invalid):
                parse(raw)

    def test_no_parked_component_is_opened_by_the_implementation(self):
        self.assertEqual(len(CLOSED),53)
        self.assertTrue(all(a[1]==STATUS for a in APPLICATIONS.values()))
        for code in sorted(CLOSED):
            self.act('prior','parked','fenced' if code in FENCES else 'parked',question=code)
            self.assertEqual(code,self.d.last['reason'])
        self.assertFalse(self.s()['entries'])
        self.assertFalse(self.s()['people'])

    def test_one_file_gap_blocks_even_an_ordinary_read(self):
        self.act('prior','scope')
        with closing(sqlite3.connect(self.path/'witness.sqlite')) as db, db:
            db.execute('DELETE FROM heads WHERE seq=0')
        self.damaged=True
        with self.assertRaises(Unavailable):
            self.act('prior','scope')
        with self.assertRaises(Unavailable):
            self.r.audit()
