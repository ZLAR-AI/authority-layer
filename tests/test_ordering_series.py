import subprocess
import sys
import unittest

from authority.codec import digest, encode, parse, wall, write_new
from authority.record import Register, receipt_ok
from .common import HOME, after
from .test_admission import Concurrent


class OrderingSeries(Concurrent):
    def configure(self,t):
        t['lines']['own'].update(capacity=10,bound={self.k('a'):10})
        t['people'][self.k('c')]['incomingBounds']['own']=3

    @staticmethod
    def finish_child(child):
        try:
            Concurrent.finish_child(child)
        finally:
            for stream in (child.stdin,child.stdout,child.stderr):
                if stream and not stream.closed:
                    stream.close()

    def serial(self,packet,label):
        path=self.path.parent/label
        write_new(path,encode(packet))
        proc=subprocess.run([sys.executable,'-B','-m','tests.child',str(self.path),'present',str(path)],
            cwd=HOME,input=self.d.pw+b'\n',capture_output=True,timeout=60)
        self.assertEqual(proc.returncode,0,proc.stderr[:300])
        answer=parse(proc.stdout)
        self.assertTrue(receipt_ok(answer,self.r.pins['services'][0],self.r.book,packet))
        return answer['body']

    def snapshot(self,a):
        s=self.s()
        return {k:s[k] for k in ('entries','done','manifest','changes','exposure','controls')} | {
            'request':s['asks'][a]}

    def trial(self,case,reverse,overlap):
        b=self.body('ordered',units=6,delay=2000,window=100000)
        a=self.approve(b)
        row=b['batch'][0]
        key=row['id']
        promised=self.s()['manifest'][key]
        deliver=self.packet('courier','deliver',ask=a,row=key,content=digest(row))
        if case=='affected_person':
            rival=self.packet('requester','affects',line='own',person=self.k('c'),
                              evidence='the additional seat shares this burden')
            packets=[rival,deliver]
        else:
            self.assertEqual(case,'release')
            rival=self.packet('a','release',ask=a,row=key)
            packets=[deliver,rival]
        if reverse:
            packets.reverse()
        after(max(0,row['earliest']+45-wall()))
        if overlap:
            original=self.compete(packets)
        else:
            original=[self.serial(p,'serial'+str(i)) for i,p in enumerate(packets)]
            self.assertEqual([r['request'] for r in original],[digest(p) for p in packets])
        first,second=original
        self.assertLess(first['seq'],second['seq'])
        self.assertCountEqual([r['request'] for r in original],[digest(p) for p in packets])
        entered=first['request']==digest(deliver)
        expected={
            ('affected_person',False):('held','each affected signature required',[],6,0),
            ('affected_person',True):('ok','delivery needs a new review',['fulfilled'],0,6),
            ('release',False):('refused','no live reservation',['released'],0,0),
            ('release',True):('refused','open own row required',['fulfilled'],0,6),
        }[case,entered]
        status,reason,kinds,held,used=expected
        first_reason='recipient entry' if entered else (
            'delivery needs a new review' if case=='affected_person' else 'release received')
        self.assertEqual((first['status'],first['reason']),('ok',first_reason))
        self.assertEqual((second['status'],second['reason']),(status,reason))
        self.assertEqual(first['entries'],[key] if kinds else [])
        self.assertEqual(second['entries'],[])
        before=self.snapshot(a)
        self.assertEqual(before['manifest'],{key:promised})
        self.assertEqual([e['kind'] for e in before['entries']],kinds)
        self.assertEqual(before['done'],{key:0} if kinds else {})
        ledger=before['exposure']['own']
        self.assertEqual((ledger['held'],ledger['used'],ledger['bound'],ledger['count']),
                         (held,used,held+used,int(entered)))
        self.assertEqual(before['request']['state'],'closed' if kinds else 'reserved')
        if case=='affected_person':
            self.assertEqual(before['controls']['own']['extra'],[self.k('c')])
            self.assertEqual([r['basis'] for r in before['changes']],[digest(rival)])
            if not entered:
                self.assertFalse(before['request']['votes'])
        else:
            self.assertFalse(before['changes'])
        if kinds:
            entry,=before['entries']
            self.assertEqual((entry['id'],entry['seq'],entry['ask'],entry['units']),(key,first['seq'],a,6))
            self.assertEqual(entry['effect'],dict(recipient=row['recipient'],content=row['text']) if entered else None)
            if entered:
                self.assertEqual(entry['authority'],list(promised['yeses'].values()))
                self.assertEqual(entry['sizeAtEntry'],1)
                self.assertGreaterEqual(entry['at'],row['earliest'])
                self.assertLess(entry['at'],row['until'])
        for i,p in enumerate(packets):
            retry=self.serial(p,'retry'+str(i))
            self.assertEqual((retry['status'],retry['reason'],retry['entries']),
                             ('refused','already presented',[]))
        disk=Register(self.path,self.d.pw)
        self.assertEqual(self.snapshot(a),before)
        for packet in packets:
            evidence=disk.receipt(digest(packet))
            self.assertTrue(receipt_ok(evidence,self.r.pins['services'][0],self.r.book,packet))
            self.assertEqual(evidence['body'],next(r for r in original if r['request']==digest(packet)))
        self.assertEqual(disk.audit()['localEntries'],len(kinds))
        self.assertEqual([r['row'] for r in disk.outstanding()['body']['unresolved']],[key] if held else [])
        result=self.act('recipient','read-shelf','ok' if entered else 'refused',row=key)
        if entered:
            self.assertEqual(result['content'],row['text'])
        else:
            self.assertFalse(result)
        report=self.inspect()
        self.assertEqual(report['reconciliation']['receivedItems'],int(entered))
        self.assertEqual(report['wholeLocalAccount']['attempts'],2)
        self.assertEqual(report['wholeLocalAccount']['unresolved'],int(bool(held)))
        if held:
            self.vote(a,b)
            self.vote(a,b,'dc')
            self.enter(a,b,want='held')
            self.assertEqual(self.d.last['reason'],'missing interruption allowance')
            self.assertEqual(self.s()['entries'],[])
            self.assertEqual(self.s()['exposure']['own']['held'],6)
        if __name__=='__main__':
            print(self._testMethodName,'entered' if entered else 'held' if held else 'released',flush=True)

    def test_bound_and_delivery_serial_01(self):
        self.trial('affected_person',False,False)

    def test_bound_and_delivery_serial_02(self):
        self.trial('affected_person',True,False)

    def test_bound_and_delivery_overlap_01(self):
        self.trial('affected_person',False,True)

    def test_bound_and_delivery_overlap_02(self):
        self.trial('affected_person',True,True)

    def test_bound_and_delivery_overlap_03(self):
        self.trial('affected_person',False,True)

    def test_bound_and_delivery_overlap_04(self):
        self.trial('affected_person',True,True)

    def test_bound_and_delivery_overlap_05(self):
        self.trial('affected_person',False,True)

    def test_bound_and_delivery_overlap_06(self):
        self.trial('affected_person',True,True)

    def test_bound_and_delivery_overlap_07(self):
        self.trial('affected_person',False,True)

    def test_bound_and_delivery_overlap_08(self):
        self.trial('affected_person',True,True)

    def test_bound_and_delivery_overlap_09(self):
        self.trial('affected_person',False,True)

    def test_bound_and_delivery_overlap_10(self):
        self.trial('affected_person',True,True)

    def test_bound_and_delivery_overlap_11(self):
        self.trial('affected_person',False,True)

    def test_bound_and_delivery_overlap_12(self):
        self.trial('affected_person',True,True)

    def test_delivery_and_withdrawal_serial_01(self):
        self.trial('release',False,False)

    def test_delivery_and_withdrawal_serial_02(self):
        self.trial('release',True,False)

    def test_delivery_and_withdrawal_overlap_01(self):
        self.trial('release',False,True)

    def test_delivery_and_withdrawal_overlap_02(self):
        self.trial('release',True,True)

    def test_delivery_and_withdrawal_overlap_03(self):
        self.trial('release',False,True)

    def test_delivery_and_withdrawal_overlap_04(self):
        self.trial('release',True,True)

    def test_delivery_and_withdrawal_overlap_05(self):
        self.trial('release',False,True)

    def test_delivery_and_withdrawal_overlap_06(self):
        self.trial('release',True,True)

    def test_delivery_and_withdrawal_overlap_07(self):
        self.trial('release',False,True)

    def test_delivery_and_withdrawal_overlap_08(self):
        self.trial('release',True,True)

    def test_delivery_and_withdrawal_overlap_09(self):
        self.trial('release',False,True)

    def test_delivery_and_withdrawal_overlap_10(self):
        self.trial('release',True,True)

    def test_delivery_and_withdrawal_overlap_11(self):
        self.trial('release',False,True)

    def test_delivery_and_withdrawal_overlap_12(self):
        self.trial('release',True,True)


if __name__=='__main__':
    unittest.main()
