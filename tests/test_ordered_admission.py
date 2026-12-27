from collections import Counter
from copy import deepcopy
from itertools import permutations
from secrets import token_urlsafe

from authority.codec import digest, wall
from authority.kernel import decide
from authority.record import Register, receipt_ok, sample, valid_packet
from .common import Live, after


EVENTS=('X1','X2','release','Y','wait','Z','unreachable')
X_EVENTS=('X1','X2','release')
PAUSED='waiting inside the original recall window'
FULL='limit reached'


def first_x(prefix):
    return next((event for event in prefix if event in X_EVENTS),None)


def y_outcome(prefix):
    if 'Y' not in prefix:
        return None
    earlier=prefix[:prefix.index('Y')]
    if 'wait' in earlier:
        return PAUSED
    return 'reserved' if first_x(earlier)=='release' else FULL


class OrderedAdmission(Live):
    def configure(self,t):
        t['lines']['own'].update(capacity=3,bound={self.k('a'):3})
        t['limits'].update(fresh=600000,maximum=750000)

    def prepare(self):
        x=self.body('X',units=2,delay=3000,window=660000)
        z=self.body('Z',units=1,delay=3000,window=660000)
        y=self.body('Y',units=2,delay=600000,window=660000)
        ax=self.approve(x)
        az=self.approve(z)
        ay=self.offer(y)
        unsigned=self.s()
        basis=self.vote(ay,y)
        secret=token_urlsafe(32)
        self.act('a','wait-channel',ask=ay,secretHash=digest(secret))
        self.ay=ay
        self.rows={a['occurrence']:a['batch'][0] for a in (x,y,z)}
        self.holder=self.k('a')
        after(max(0,max(self.rows[k]['earliest'] for k in ('X','Z'))+40-wall()))

        def delivery(ask,key):
            row=self.rows[key]
            return self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))

        self.packets={
            'X1':delivery(ax,'X'),'X2':delivery(ax,'X'),
            'release':self.packet('a','release',ask=ax,row='X-0'),
            'Y':self.packet('requester','commit',ask=ay,basis=basis),
            'wait':self.packet('stranger','wait',ask=ay,secret=secret),
            'Z':delivery(az,'Z'),
            'unreachable':self.packet('da','availability',basis='unreachable',until=wall()+660000)}
        self.ids={k:digest(p) for k,p in self.packets.items()}
        self.assertEqual(len(set(self.ids.values())),7)
        for packet in self.packets.values():
            self.assertTrue(valid_packet(packet,self.r.book))
        seed=self.s()
        self.votes={k:seed['asks'][a]['votes'][self.holder]['act']
                    for k,a in [('X',ax),('Z',az),('Y',ay)]}
        self.assertEqual(len(set(self.votes.values())),3)
        self.assertEqual(set(seed['manifest']),{'X-0','Z-0'})
        self.assertEqual(seed['exposure']['own']['held'],3)

        released,reply=self.branch(unsigned,'release')
        self.assertEqual((reply['status'],released['exposure']['own']['held']),('ok',1))
        denied,reply=self.branch(released,'Y')
        self.assertEqual((reply['status'],reply['reason']),('held','each affected signature required'))
        self.assertNotIn('Y-0',denied['manifest'])
        return seed

    def branch(self,state,event):
        snapshot=deepcopy(state)
        read=sample()
        result,reply,shares=decide(snapshot,self.packets[event],read[0],read,None)
        self.assertFalse(shares)
        self.assertTrue(result['clock'])
        return result,reply

    def check_step(self,state,reply,prefix):
        event=prefix[-1]
        winner=first_x(prefix)
        y=y_outcome(prefix)
        reserved=y=='reserved'
        if event=='release':
            expect=('ok','release received',['X-0']) if winner==event else (
                'refused','open own row required',[])
        elif event in ('X1','X2'):
            expect=('ok','recipient entry',['X-0']) if winner==event else (
                'refused','no live reservation',[])
        elif event=='Y':
            expect=('ok' if reserved else 'held',y,[])
        else:
            expect={'wait':('ok','paused within the same horizon',[]),
                    'Z':('ok','recipient entry',['Z-0']),
                    'unreachable':('ok','current declaration recorded',[])}[event]
        self.assertEqual(reply['request'],self.ids[event])
        self.assertEqual((reply['status'],reply['reason'],reply['entries']),expect,prefix)
        self.assertEqual(state['seq'],reply['seq'])
        entries=[]
        for step in prefix:
            if step==winner or step=='Z':
                key='Z' if step=='Z' else 'X'
                row=self.rows[key]
                if step=='release':
                    entries.append(('X-0','released',None,[]))
                else:
                    entries.append((row['id'],'fulfilled',
                        dict(recipient=row['recipient'],content=row['text']),[self.votes[key]]))
        self.assertEqual([(e['id'],e['kind'],e['effect'],e['authority'])
                          for e in state['entries']],entries,prefix)
        self.assertEqual(state['done'],{e[0]:i for i,e in enumerate(entries)})
        self.assertEqual(set(state['manifest']),{'X-0','Z-0'}|({'Y-0'} if reserved else set()))
        if reserved:
            self.assertEqual(state['manifest']['Y-0']['yeses'],{self.holder:self.votes['Y']})
            self.assertEqual(state['asks'][self.ay]['commitment'],self.ids['Y'])
        ledger=state['exposure']['own']
        used=2*int(winner in ('X1','X2'))+int('Z' in prefix)
        held=2*int(winner is None)+int('Z' not in prefix)+2*int(reserved)
        self.assertEqual((ledger['used'],ledger['held'],ledger['bound']),(used,held,used+held),prefix)
        self.assertLessEqual(used+held,3)
        self.assertEqual(ledger['count'],sum(e[1]=='fulfilled' for e in entries))
        wait=state['asks'][self.ay]['pauses'].get(self.holder)
        self.assertEqual(wait and wait['id'],self.ids['wait'] if 'wait' in prefix else None)
        if wait:
            self.assertEqual(wait['vote'],self.votes['Y'])
        route=state['routing']['own'].get('current',{}).get(self.ay)
        if 'unreachable' in prefix:
            self.assertEqual(route['ordered'],[])
            self.assertEqual([s['source'] for s in route['skips']],[self.ids['unreachable']])
        else:
            self.assertIsNone(route)

    def recorded_order(self):
        order=('unreachable','release','X1','Y','wait','X2','Z')
        saved={}
        def submit(desk,event):
            packet=self.packets[event]
            reply=desk.submit(packet)
            self.assertTrue(receipt_ok(reply,self.r.pins['services'][0],self.r.book,packet))
            return reply
        for n,event in enumerate(order,1):
            saved[event]=submit(self.r,event)
            self.check_step(self.s(),saved[event]['body'],order[:n])
        disk=Register(self.path,self.d.pw)
        for event in order:
            retry=submit(disk,event)['body']
            self.assertEqual((retry['status'],retry['reason'],retry['entries']),
                             ('refused','already presented',[]))
            self.assertEqual(disk.receipt(self.ids[event]),saved[event])
        self.assertEqual(disk.audit()['localEntries'],2)
        self.assertEqual([p['row'] for p in disk.outstanding()['body']['unresolved']],['Y-0'])
        for key in ('X-0','Y-0'):
            self.act('recipient','read-shelf','refused',row=key)
        self.assertEqual(self.act('recipient','read-shelf',row='Z-0')['content'],self.rows['Z']['text'])

    def test_all_5040_local_orders_of_withdrawal_wait_capacity_routing_and_entry(self):
        seed=self.prepare()
        seen=set()
        winners=Counter()
        outcomes=Counter()
        steps=0

        def visit(state,prefix,winner=None,y=None):
            nonlocal steps
            if len(prefix)==len(EVENTS):
                seen.add(prefix)
                winners[winner]+=1
                outcomes[y]+=1
                return
            for event in EVENTS:
                if event in prefix:
                    continue
                child,answer=self.branch(state,event)
                path=prefix+(event,)
                steps+=1
                self.check_step(child,answer,path)
                won=event in X_EVENTS and answer['status']=='ok'
                visit(child,path,event if won else winner,answer['reason'] if event=='Y' else y)

        visit(seed,())
        self.assertEqual(steps,13699)
        self.assertEqual(seen,set(permutations(EVENTS)))
        self.assertEqual(len(seen),5040)
        self.assertEqual(winners,Counter(X1=1680,X2=1680,release=1680))
        self.assertEqual(outcomes,Counter({PAUSED:2520,FULL:2016,'reserved':504}))
        self.assertEqual(self.s(),seed)
        self.recorded_order()
