
"""One deterministic transition for a locked receiver transaction or its replay."""
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
from .codec import (Invalid, Unavailable, fields, identifier, integer, public, word,
                    digest, verifies, encode)
from .terms import FENCES, CLOSED, LOCAL
from .record import established, PRIORITY


_readings=ContextVar('recorded_deadlines',default=None)


@contextmanager
def deadlines():
    """Record only comparisons actually made in this caller's context."""
    seen=[]
    handle=_readings.set(seen)
    try:
        yield seen
    finally:
        _readings.reset(handle)


OPS = {}
ADVANCE = []
BEFORE = []
SETUP = {'propose-setup','cancel-setup','accept-duty','present-duties','start-setup','choose-setup',
         'confirm-setup','activate','scope','parked','confirm-choice','private-exit'}
MAPS = ('spent people failures clearings staged ballots review no invites devices retired '
        'asks arrivals equations relations tickets pressure repeats routing available approved manifest exposure '
        'carrier challengers holds facts questions cases exams returns help claims '
        'contracts statements objections reliance recalls privacy concessions transfers '
        'motions motionDebits investigations grants instructions notices choices pauses seats '
        'reservations independent due appeals groups notes interests readings proofs '
        'obstruction intervals routesPending ceremonies replacements assignments answers assumptions authority warnings channels reserves findings confirmations '
        'consequences closing done controls').split()
LISTS = ('entries chronology conflicts disclosures maintenance routeLedger spentQueries '
         'changes assistance refusalUse actions echoes corrections workLog events').split()


def initial(pins):
    s = {name:{} for name in MAPS}
    s.update({name:[] for name in LISTS})
    s.update(pins=pins, seq=0, times=pins['created'], terms=None, plan=None,
             clock=True, failureAt=None, activation=None, canceled=[], initialAnchor=None,batchDue=None)
    return s


def operation(*names):
    def add(func):
        for name in names:
            if name in OPS:
                raise RuntimeError(name)
            OPS[name]=func
        return func
    return add


def advance(func):
    ADVANCE.append(func)
    return func


def before(func):
    BEFORE.append(func)
    return func


class Halt(Exception):
    def __init__(self, reason, status, detail):
        self.reason, self.status, self.detail = reason, status, detail


def need(ok, reason='inadmissible', status='refused', **detail):
    if not ok:
        raise Halt(reason,status,detail)


def hold(ok, reason='held', **detail):
    need(ok, reason, 'held', **detail)


def park(code):
    need(code in CLOSED, 'unsupported question')
    raise Halt(code,'fenced' if code in FENCES else 'parked',{})


def admitted_knock(s,p,arrival_ref,when):
    # One-use reference is independent of the standing credential. No free text.
    b = p['body']
    data = b['data']
    target = data.get('target')
    mode = data.get('mode')
    if not (fields(data,'target mode') and public(target) and target in s['people']
            and mode in ('incapacity','death')):
        data = {}
    return {'book':s['pins']['book'], 'op':'knock', 'id':arrival_ref,
            'at':when, 'data':data,
            'standing':bool(s['terms'] and p['by'] in s['terms']['roles']['knocker'])}


def protected(s, line):
    return list(dict.fromkeys(list(s['terms']['lines'][line]['bound'])+
                              s['controls'].get(line,{}).get('extra',[])))


def current(s,key):
    if key in s['people']:
        return key
    person = s['devices'].get(key)
    if person and s['people'][person]['device']==key:
        return person
    return None


def add_motion(s, person, event, when, **details):
    s['motions'].setdefault(person,[]).append(dict(seq=s['seq'], at=when, event=event, **details))


def notice(s, person, kind, now, **details):
    # Delivery to a private local facility never implies the reader saw it.
    s['notices'].setdefault(person,[]).append(dict(seq=s['seq'], at=now, kind=kind, **details))


def invalidate(s,line,reason):
    """A change in authority or in promised conditions never mints fresh authority."""
    for a in s['asks'].values():
        if a['line']==line and a['state'] in ('asked','reserved','review'):
            a['revision']+=1
            a['votes']={}
            a['cause']=reason
    for row in s['instructions'].values():
        if row['line']==line:
            row['stale']=True


def fault(s, line, name, at, details):
    key = digest([s['seq'],line,name,details])
    people = protected(s,line)
    s['failures'][key]={'line':line,'cause':name,'details':details,'at':at,'seq':s['seq'],
                        'protects':people,'decisions':{}}
    for person in people:
        notice(s,person,'personal-hold',at,line=line,cause=name,hold=key)
    invalidate(s,line,name)
    return key


def timing(s,clocks):
    ref = s['pins']['created']
    w = (s.get('terms') or (s['plan'] or {}).get('terms') or {}).get('limits')
    if w is None:
        return True,clocks[0],clocks[0]
    ok = established(ref,s['times'],clocks,w['tolerance'])
    readings = [ref[0]+x-y for x,y in zip(clocks,ref,strict=True)]
    return ok,min(readings),max(readings)


class Context:
    def __init__(self,s,accepted,received,clocks,split):
        self.s, self.book, self.now, self.received = s,s['pins']['book'],clocks[0],received
        self.clocks,self.split,self.seq = clocks,split,s['seq']
        self.t = s['terms'] or (s['plan'] or {}).get('terms') or {}
        self.w = self.t.get('limits',{})
        self.status,self.reason,self.out,self.claims = 'ok','recorded',{},[]
        self.packet=accepted
        self.key=accepted.get('by')
        self.by=self.key
        self.request=digest(accepted)
        self.standing=None
        if 'invalid' in accepted:
            self.request=accepted['invalid']
            self.op,self.d,self.id,self.signed='',{},None,None
        else:
            b=accepted['body']
            if accepted['kind']=='arrival':
                self.standing=b['standing']
                self.by=None
            self.op,self.d,self.id,self.signed=b['op'],b['data'],b['id'],b['at']
        self.seat = current(s,self.by)
        self.clock,self.low,self.high=timing(s,clocks)
        self.tol=self.w.get('tolerance',0)

    def expect(self, names):
        need(fields(self.d,names),'fields')

    def personal(self, seed=False, active=True):
        need(self.seat and (not seed or self.by==self.seat),'personal signature required')
        p = self.s['people'][self.seat]
        if active:
            hold(not p['absent'] and not p['competing'] and not p['loss'],'authority suspended')
        return self.seat

    def role(self, name):
        return self.by in self.t['roles'][name]

    def require(self, name):
        need(self.role(name),'no standing')

    def plan(self,line=None):
        line = self.d.get('line') if line is None else line
        need(identifier(line) and line in self.t['lines'],'line')
        return self.t['lines'][line]

    def holder(self, line=None, active=True):
        plan=self.plan(line)
        person=self.personal(active=active)
        chosen=self.d['line'] if line is None else line
        need(person in protected(self.s,chosen),'outside this undertaking')
        return person

    def live(self,end):
        ok=self.clock and self.high+self.tol < end
        observations=_readings.get()
        if observations is not None:
            observations.append((self.seq,'before',end,self.high+self.tol,self.clock,ok))
        return ok

    def passed(self,end):
        ok=self.clock and self.low-self.tol >= end
        observations=_readings.get()
        if observations is not None:
            observations.append((self.seq,'after',end,self.low-self.tol,self.clock,ok))
        return ok

    def fresh_after(self,when):
        hold(self.clock and self.signed >= when and self.received >= when
             and self.now >= when and self.signed <= self.received+self.tol
             and self.signed <= self.high+self.tol and self.live(self.signed+self.w['fresh']),
             'fresh signature required')

    def set(self,reason='recorded',**out):
        self.reason,self.out=reason,out

    def keep(self,status,reason,**out):
        self.status=status
        self.set(reason,**out)

    def note(self,category,**data):
        self.s['events'].append(dict(seq=self.seq,at=self.now,kind=category,**data))

    def action(self,line,kind,**context):
        token=self.request
        self.s['authority'][token]={'id':token,'kind':kind,'line':line,'by':self.by,'owner':self.seat,
                                    'at':self.signed,'received':self.received,'seq':self.seq,
                                    'context':context}
        return token

    def due(self,k,kind,**body):
        need(identifier(k) and k not in self.s['manifest'],'duplicate commitment')
        self.s['manifest'][k]=dict(id=k,kind=kind,at=self.now,seq=self.seq,**body)

    def entry(self,k,kind,**body):
        need(k in self.s['manifest'] and k not in self.s['done'],'already closed')
        row=dict(id=k,kind=kind,at=self.now,seq=self.seq,**body)
        self.s['done'][k]=len(self.s['entries'])
        self.s['entries'].append(row)
        return row


@operation('scope','parked')
def scope(c):
    if c.op=='parked':
        c.expect('question')
        park(c.d['question'])
    c.expect('')
    c.set('local',scope=LOCAL,active=bool(c.s['terms']))


PERSONAL_READS=frozenset((
    'account return-account report one-event motion retrieve group-record account-front review-basis review-span '
    'my-next-slot check-slot closed-totals holder-statement publish-agreement check-account-front check-state check-request '
    'read-finding dependent-acts protective-copy routing-ledger declared-authority use-record '
    'challenged-statements rely-report review-report allowance inspect-report everyone '
    'personal-declarations carrier-account handling-account stop-status challenge-telling check-telling accept-uncertainty ask-set interest-record'
).split())


def protect_later_records(c,s):
    """An old signed request cannot carry a later personal decision out."""
    if not s['terms'] or c.status not in ('ok','held'):
        return
    targets=set()
    # An answer rejecting an offered list or its premise can itself file
    # the objection. Protect all of its holders just as on direct filing.
    filed=c.status=='ok' and c.request in s['objections']
    if filed or c.op in ('no','stop','yes','yes-span','clear','reopen','withdraw-instruction','withdraw-grant',
                'private-exit','own-return','report-loss','recover','complete-failure-choice','dispute','raise-failure',
                'withdraw-dispute','claim','challenge-basis','conditions','appeal','objection',
                'challenge-preservation','answer-change','decline-invitation','close-check','case-stop',
                'contest-return','alert-omission','lodge-objection','challenge-group','retract'):
        if c.seat:
            targets.add(c.seat)
        if c.request in s['authority']:
            targets.add(s['authority'][c.request].get('context',{}).get('person'))
        if c.request in s['objections']:
            claim=s['objections'][c.request]
            if claim.get('line') in s['terms']['lines']:
                targets.update(protected(s,claim['line']))
            targets.add(claim.get('maker'))
        if c.op=='retract' and c.status=='ok' and c.d.get('statement') in s['facts']:
            targets.update(protected(s,s['facts'][c.d['statement']]['line']))
        if c.op=='private-exit':
            targets.add(s['ceremonies'].get(c.d.get('occasion'),{}).get('who'))
    for p in targets:
        if p in s['people']:
            s['people'][p]['readAfter']=max(s['people'][p].get('readAfter',0),c.now)


def process(c):
    s=c.s
    need(c.op and c.op in OPS,'unverified or unsupported operation')
    need(s['terms'] or c.op in SETUP,'not enrolled')
    if c.seat and s['terms']:
        position=s['people'][c.seat]
        if position['competing']:
            need(c.op in ('no','stop','cancel-reopen','cancel-clear','own-return','contest-return',
                          'request-test','resolve-return','exposure-notice','report-loss','private-exit','scope','parked'),
                 'competing claims remain frozen','fenced')
        if position['loss'] and c.by!=c.seat:
            need(c.op in ('no','stop','cancel-reopen','cancel-clear','report-loss','recover','scope','parked'),
                 'reported device loss','held')
        # Recognition returns the act with its *current* challenges.
        # The other exits reveal no later record and remain available.
        reading=c.op in PERSONAL_READS or (c.op=='answer-set' and c.d.get('choice')=='recognize')
        if reading:
            hold(c.signed>position.get('readAfter',s['activation']['at']) and c.signed<=c.received+c.tol
                 and c.received-c.signed<c.w['fresh'],'sign again to read the current record')
        r=s['returns'].get(c.seat)
        if r and (
                r['state']=='open' or r['state']=='expired without change'
                and any(position.get(k) for k in ('absent','loss','uncertain','withdrawn'))):
            need(not reading and c.op!='read-shelf',
                 'use the limited return copy','held')
    if c.op not in PRIORITY and c.op not in ('confirm-copies','settle-due','entry-aborted','knock','scope','parked','account','report','show-work',
                                            'protective-copy','stop-status','check-state','return-account','read-shelf',
                                            'inspection','motion','read-statement','describe-clear'):
        hold(not s['batchDue'],'local confirmation outstanding')
        hold(c.clock, 'time not established')
        need(c.signed <= c.received+c.tol and c.signed <= c.high+c.tol,'future signature')
        if c.w:
            need(c.live(c.signed+c.w['fresh']),'stale signature')
    for function in BEFORE:
        function(c)
    OPS[c.op](c)


def decide(s,accepted,received,clocks,split):
    load_operations()
    s['seq']+=1
    start=len(s['entries'])
    c=Context(s,accepted,received,clocks,split)
    highwater=s['times']
    if c.op=='entry-aborted' and c.by==s['pins']['services'][2] and s['terms']:
        # The savepoint was rolled back. Preserve the readings at admission
        # and after staging when explaining a failed terminal comparison.
        before=[c.d['began']]
        if c.d['staged'] is not None:
            before.append(c.d['staged'])
        for reading in before+[clocks]:
            c.clock=c.clock and established(s['pins']['created'],highwater,reading,c.tol)
            highwater=[max(a,b) for a,b in zip(highwater,reading,strict=True)]
    if s['terms'] and not c.clock and s['clock']:
        s['failureAt']=c.seq
        for line in s['terms']['lines']:
            fault(s,line,'time not established',c.now,{'reads':clocks,'preceding':s['times']})
    s['clock']=c.clock
    s['times']=[max(a,b) for a,b in zip(highwater,clocks,strict=True)]
    # One bound for every processing position, including refused presentations.
    # The journal supplies the readings again at replay. Never take a caller's
    # signature date as the time at which a change entered this history.
    s.setdefault('journalMoments',[]).append([c.low-c.tol,c.high+c.tol] if c.clock else None)
    for hook in ADVANCE:
        hook(c)
    replay=False
    if c.id:
        slot=digest([c.by,c.id])
        replay=slot in s['spent']
        if not replay:
            s['spent'][slot]=c.request
    # A refused presentation still consumes its nonce. Keep independent time events.
    c.s=deepcopy(s)
    # Views must not refer to the pre-transition copy when a handler writes.
    c.t=c.s['terms'] or (c.s['plan'] or {}).get('terms') or {}
    try:
        need(not replay,'already presented')
        process(c)
        s=c.s
    except Halt as err:
        c.keep(err.status,err.reason,**err.detail)
        c.claims=[]
    except (Invalid,TypeError,KeyError,IndexError,AttributeError,ValueError) as err:
        # All malformed input has the same outward answer. Programming faults in
        # tests can be located by inspecting their private exceptions in a debugger.
        c.keep('refused',str(err) if type(err) is Invalid else 'invalid input')
        c.claims=[]
    from .confirmation import open_batch
    open_batch(c,s)
    protect_later_records(c,s)
    if c.status=='ok' and c.seat and s['terms'] and s['people'][c.seat]['competing'] and c.op in ('no','stop'):
        c.out={k:v for k,v in c.out.items() if k in ('effective','received','demand','act','confirmation')}
    if c.status=='ok' and c.seat and s['terms'] and c.op in ('yes','yes-span','no','stop','stage-clear',
            'clear','stage-reopen','reopen','protective-copy','withdraw-instruction','complete-failure-choice'):
        c.out['ownCopy']={'key':c.by,'chosen':s['terms']['people'][c.seat]['spare']}
    return s, {'book':c.book,'seq':c.seq,'at':c.now,'request':c.request,'status':c.status,
               'reason':c.reason,'result':c.out,'entries':[r['id'] for r in s['entries'][start:]]}, c.claims


def load_operations():
    from . import enrollment, protection, returns, work, routing, carriage, checks, duress, evidence, presentation, account, facility, standing, powers, confirmation, ceremony, appeals, assistance, foreground, attention, equations, cadence, interests, group, shifts
