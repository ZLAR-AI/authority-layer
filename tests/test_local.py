from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
import io
import os
from pathlib import Path
import secrets
import tempfile
import unittest
import time

from authority import Key
from authority.__main__ import command_line, perform
from authority.codec import digest, parse, private_read, write_new, encode, wall, Invalid
from authority.record import Register, Entrance, established, sample
from .common import Live, after, PRIVATE


class CommandLine(unittest.TestCase):
    def test_private_command_surface_no_password_in_arguments(self):
        with tempfile.TemporaryDirectory(dir=PRIVATE) as t:
            path=Path(t)
            path.chmod(0o700)
            base=path.name+'/'
            pw=secrets.token_urlsafe(30)
            def call(*args):
                parsed=command_line().parse_args(list(args))
                with patch('getpass.getpass',return_value=pw):
                    return perform(parsed)
            write_new(path/'empty',b'{}')
            key=call('new-key',base+'root')['public']
            self.assertEqual(key,call('public',base+'root')['public'])
            pins=call('init',base+'desk',key)
            command=call('act',base+'desk',base+'root','scope',base+'empty')
            self.assertEqual(call('audit',base+'desk')['seq'],0)
            write_new(path/'command',encode(command))
            reply=call('submit',base+'desk',base+'command')
            self.assertNotIn('seq',reply['body'])
            self.assertFalse(reply['body']['result']['active'])
            write_new(path/'output',encode(reply))
            self.assertTrue(call('verify',base+'desk',base+'output')['signedByPinnedDesk'])
            answer=call('receipt',base+'desk',digest(command))
            self.assertEqual(answer['body']['book'],pins['book'])
            self.assertEqual(call('audit',base+'desk')['seq'],1)
            with self.assertRaises(Invalid):
                call('public','../external')
            for x in path.rglob('*'):
                self.assertFalse(x.stat().st_mode & 0o077)

    def test_stalled_rushed_and_rolled_back_observations_of_real_time(self):
        start=sample()
        after(60)
        middle=sample()
        after(60)
        end=sample()
        self.assertTrue(established(start,middle,end,15))
        for i in range(3):
            late=list(middle)
            late[i]=end[i]
            self.assertFalse(established(start,middle,late,15))
            stalled=list(end)
            stalled[i]=middle[i]
            self.assertFalse(established(start,middle,stalled,15))
            backwards=list(end)
            backwards[i]=start[i]
            self.assertFalse(established(start,middle,backwards,15))
        self.assertTrue(established(start,start,start,15))


class Pins(Live):
    def configure(self,t):
        p=t['lines']['own']
        p.update(mode='private-pin',beneficiaries=[self.k('a')],bound={self.k('a'):None})

    def test_unbounded_reversible_mark_is_removed_while_both_entries_survive(self):
        b=self.body()
        b['batch'][0]['recipient']=self.k('a')
        a=self.approve(b)
        delayed=self.packet('a','stop',line='own')
        self.enter(a,b)
        self.assertTrue(self.act('a','pinned',line='own')['labels'])
        self.act('a','read-shelf','refused',row='act1-0')
        self.send(delayed)
        self.assertEqual(self.act('a','pinned',line='own')['labels'],[])
        self.assertEqual([x['kind'] for x in self.s()['entries']],['fulfilled','reversed'])
        observed=self.inspect()
        self.assertEqual(observed['wholeLocalAccount']['destinationEntries'],2)
        self.assertEqual(self.r.audit()['promised'],2)


class Unconfirmed(Live):
    def configure(self,t):
        t['limits']['batch']=170

    def test_delayed_admission_records_failure_and_holds_even_after_reopen(self):
        box=Entrance(self.path)
        packet=self.packet('a','stop',line='north')
        out=box.leave(packet)
        self.assertIn('still due',out['notice'])
        after(265)
        self.r.reconcile()
        reply=self.r.receipt(digest(packet))
        self.assertIn('failure',reply['body']['result']['confirmation'])
        failure=next(iter(self.s()['failures']))
        self.reconsider('da','a','north')
        self.reconsider('da','a',hold=failure)
        self.assertTrue(self.act('b','protective-copy',line='north')['held'])
        self.reconsider('db','b',hold=failure)
        self.assertFalse(self.act('b','protective-copy',line='north')['held'])


class Privacy(Live):
    def configure(self,t):
        t['limits']['notice']=300
        t['people'][self.k('a')]['spare']=False

    def test_public_reply_no_custody_elsewhere_and_rhythm_does_not_leak(self):
        b=self.body(window=2200)
        a=self.offer(b)
        before=self.act('requester','show-work',ask=a)
        self.assertEqual(set(before),{'state','next','asOf'})
        stop=self.packet('da','no',line='own')
        answer=self.r.submit(stop)
        self.assertFalse(answer['body']['result']['ownCopy']['chosen'])
        from authority.protection import spare
        with self.assertRaises(Invalid):
            spare(self.path.parent/'spare',self.d.pw,stop,answer,self.r.pins,self.d.keys['da'])
        after(380)
        view=self.r.response(self.packet('requester','show-work',ask=a))
        self.assertEqual(view['body']['result']['state'],'under consideration')
        after(max(0,b['batch'][0]['until']+330-wall()))
        view=self.r.response(self.packet('requester','show-work',ask=a))
        self.assertEqual(view['body']['result']['state'],'not taken up')
        self.assertNotIn(self.k('a').encode(),encode(view))
        self.assertNotIn(b'entries',encode(view))
        self.assertNotIn(b'held',encode(view))
