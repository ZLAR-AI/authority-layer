from contextlib import closing
from pathlib import Path
import os
import shutil
import sqlite3
import subprocess
import sys
import time

from authority.codec import (Unavailable, Invalid, parse, encode, digest, private_read, write_new,
                             verifies, wall)
from authority.record import Entrance, Register, receipt_ok, sample
from .common import Live, after, HOME


class Storage(Live):
    def child(self,mode,*args):
        return subprocess.Popen([sys.executable,'-B','-m','tests.child',str(self.path),mode,*map(str,args)],
                                cwd=HOME,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)

    def wait_child(self,child,code=0,password=True):
        out,err=child.communicate(self.d.pw+b'\n' if password else None,timeout=60)
        self.assertEqual(child.returncode,code,err.decode()[:400])
        return parse(out) if out else None

    def test_two_independent_interpreters_and_nonce_conflict(self):
        b=self.body()
        a=self.approve(b)
        row=b['batch'][0]
        gate=self.path.parent/'go'
        children=[]
        for i in range(2):
            p=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
            file=self.path.parent/('input'+str(i))
            write_new(file,encode(p))
            name='ready'+str(i)
            worker=self.child('race',file,gate,name)
            worker.stdin.write(self.d.pw+b'\n')
            worker.stdin.flush()
            children.append((worker,p,self.path.parent/name))
        limit=time.monotonic()+30
        while not all(f.exists() for _,_,f in children):
            self.assertLess(time.monotonic(),limit)
            after(10)
        after(max(0,row['earliest']+30-wall()))
        write_new(gate,b'go')
        seen=[]
        for w,p,k in children:
            result=self.wait_child(w,password=False)
            self.assertTrue(receipt_ok(result,self.r.pins['services'][0],self.r.book,p))
            seen.append(result['body']['status'])
        self.assertEqual(sorted(seen),['ok','refused'])
        self.assertEqual(self.wait_child(self.child('audit'))['localEntries'],1)
        self.assertEqual(self.r.audit()['localEntries'],1)
        self.assertEqual(len(self.s()['entries']),1)

    def test_process_dies_during_write_or_after_commit_before_reply(self):
        b=self.body()
        a=self.approve(b)
        row=b['batch'][0]
        p=self.packet('courier','deliver',ask=a,row=row['id'],content=digest(row))
        file=self.path.parent/'input'
        write_new(file,encode(p))
        after(max(0,row['earliest']+20-wall()))
        self.wait_child(self.child('crash',file),71)
        disk=Register(self.path,self.d.pw)
        self.assertIsNone(disk.receipt(digest(p)))
        self.assertEqual(disk.audit()['localEntries'],0)
        self.assertEqual(len(disk.outstanding()['body']['unresolved']),1)
        self.wait_child(self.child('no-reply',file),72)
        disk=Register(self.path,self.d.pw)
        original=disk.receipt(digest(p))
        self.assertTrue(receipt_ok(original,disk.pins['services'][0],disk.book,p))
        self.assertEqual(original['body']['entries'],[row['id']])
        self.assertEqual(disk.audit()['localEntries'],1)
        self.assertEqual(disk.outstanding()['body']['unresolved'],[])
        self.send(p,'refused')
        self.assertEqual(len(self.s()['entries']),1)

    def test_disagreement_on_one_fragment_stops_new_use(self):
        hold=self.act('a','raise-failure',line='own',evidence='a lost observation')['hold']
        self.reconsider(hold=hold)
        self.damaged=True
        with closing(sqlite3.connect(self.path/'personal.sqlite')) as db,db:
            db.execute('DELETE FROM pieces')
        with self.assertRaises(Unavailable):
            self.act('a','scope')
        with self.assertRaises(Unavailable):
            Register(self.path,self.d.pw).audit()

    def test_missing_closing_evidence_yields_named_debt_never_a_zero(self):
        b=self.body()
        self.enter(self.approve(b),b)
        self.damaged=True
        with closing(sqlite3.connect(self.path/'destination.sqlite')) as db,db:
            db.execute('DELETE FROM shelf')
        with self.assertRaises(Unavailable):
            self.r.audit()
        output=self.r.outstanding()
        self.assertTrue(verifies(output,self.r.pins['services'][0],'evidence-inventory'))
        self.assertFalse(output['body']['authority'])
        self.assertEqual(output['body']['unresolved'][0]['row'],'act1-0')
        self.assertEqual(output['body']['unresolved'][0]['status'],'unresolved')
        with self.assertRaises(Unavailable):
            self.enter(next(iter(self.d.t['lines'])),b)

    def test_local_lower_bound_catches_database_rewind_but_all_copies_can_rewind(self):
        copy=self.path.parent/'snapshot'
        shutil.copytree(self.path,copy)
        original=self.r.audit()
        self.act('da','no',line='north')
        newer=parse(private_read(self.path/'retained'))
        self.assertTrue(self.r.compare(newer))
        other=Register(copy,self.d.pw)
        self.assertEqual(other.audit(),original)
        self.assertFalse(other.compare(newer))
        shutil.copyfile(self.path/'retained',copy/'retained')
        with self.assertRaises(Unavailable):
            Register(copy,self.d.pw).audit()
        shutil.copyfile(copy/'destination.sqlite',self.path/'destination.sqlite')
        self.damaged=True
        with self.assertRaises(Unavailable):
            self.r.audit()

    def test_wrong_key_tamper_loss_of_paths_and_receipt_partition(self):
        cmd=self.packet('a','no',line='own')
        other={**cmd,'body':{**cmd['body'],'data':{'line':'north'}}}
        self.send(other,'refused')
        self.assertFalse(self.s()['no']['north'])
        narrow=self.r.response(cmd)
        self.assertTrue(verifies(narrow,self.r.pins['services'][0],'caller-reply'))
        self.assertNotIn('seq',narrow['body'])
        self.assertNotIn('entries',narrow['body'])
        files=[self.path/p for p in ('first','second')]
        for f in files:
            f.rename(f.with_suffix('.gone'))
        try:
            with self.assertRaises(Unavailable):
                self.act('a','scope')
            with self.assertRaises(Unavailable):
                Entrance(self.path).leave(self.packet('b','no',line='north'))
        finally:
            for f in files:
                f.with_suffix('.gone').rename(f)
        self.assertTrue(self.s()['no']['own'])

    def test_slow_storage_cannot_push_admission_past_a_real_deadline(self):
        b=self.body(delay=1000,window=1950)
        a=self.approve(b)
        r=b['batch'][0]
        class Slow(Register):
            def _append(self,*args):
                tip=super()._append(*args)
                after(max(0,r['until']+45-wall()))
                return tip
        slow=Slow(self.path,self.d.pw)
        after(max(0,r['earliest']+30-wall()))
        packet=self.packet('courier','deliver',ask=a,row=r['id'],content=digest(r))
        with self.assertRaises(Unavailable):
            slow.submit(packet)
        self.assertEqual(self.r.audit()['localEntries'],1)
        self.assertEqual(self.s()['exposure']['own']['held'],0)
        self.assertIsNone(self.r.receipt(digest(packet)))
        self.act('operator','scope')
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        self.assertEqual(len(self.s()['entries']),1)


class SizeBound(Live):
    def test_storage_limit_rolls_back_entry_and_keeps_the_waiting_stop_in_place(self):
        from unittest.mock import patch
        from authority import record
        body=self.body('full',delay=2400)
        ask=self.approve(body)
        row,=body['batch']
        after(max(0,row['earliest']+25-wall()))
        delivery=self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))
        before=self.s()
        stop=self.packet('a','stop',line='own')
        ref=digest(stop)
        self.assertEqual(record.STORED_BYTES,128*1024*1024)
        with patch.object(record,'STORED_BYTES',len(encode(before))):
            with self.assertRaisesRegex(Unavailable,'readback limit'):
                self.r.submit(delivery)
            self.assertEqual(before,self.s())
            self.assertIsNone(self.r.receipt(digest(delivery)))
            slip=Entrance(self.path).leave(stop)
            self.assertEqual((slip['copies'],slip['effect']),(2,'unconfirmed'))
            with self.assertRaisesRegex(Unavailable,'readback limit'):
                self.r.reconcile()
            self.assertTrue((self.path/'waiting'/ref).is_file())
            self.assertIsNone(self.r.receipt(ref))
            self.assertEqual(self.s(),before)
            self.assertEqual(Register(self.path,self.d.pw).audit()['localEntries'],0)
        fresh=Register(self.path,self.d.pw)
        fresh.reconcile()
        self.assertEqual(fresh.receipt(ref)['body']['status'],'ok')
        self.assertEqual(fresh.submit(delivery)['body']['status'],'refused')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released'])
        self.assertEqual(fresh.audit()['inbox'],0)
