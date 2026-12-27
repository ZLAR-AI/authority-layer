"""Omit delivery from signed local histories. No replacement input is fabricated.

The base is the actual disk replay. The retained requests have their original
arrival order, all three readings and the original signatures. The replay is
detached, uses no secret keys and cannot write to a destination. The unit is
one power of one signer in one history, also identifying joint inputs. A
missing identified signature removes its enclosing presentation, even when
that signer could have been omitted from a different submission. Rewriting
a signed envelope to remove one field would be an invalid comparison.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
from itertools import combinations
import json

from authority.kernel import initial, deadlines, load_operations, MAPS
from authority.window import replay as replay_step
from authority.ceremony import PURPOSES
from authority.faces import _READINGS
from authority.codec import digest, encode, Invalid, fields, integer
from authority.record import ordered


LABELS=('work','protection','proof','access','delay')
READ=_READINGS|set(('scope account-front one-event review-ask describe-clear describe-reopen '
       'show-work read-shelf comparison interest-record ready carrier-doors pinned authority-list '
       'review-report inspect-report return-copy review-index apply-finding combination grant-view '
       'schedule service-pressure pressure-terms answer-set receive-amends amends-status collect-amends appointment-record '
       'request-list check-state support-list escalations check-recovery service-summary').split())
WORK=set('entries manifest done exposure contracts seats grants instructions reserves assignments notes'.split())
PROTECTION=set(('no controls failures people devices retired staged ballots review invites approved carrier holds '
                'challenges cases findings returns help claims objections pauses reservations independent '
                'appeals interests privacy channels consequences confirmations closing ceremonies replacements '
                'assumptions relationships').split()) & set(MAPS)
DELAY=set('available routing routesPending due intervals'.split())


def source(register):
    with ordered(register.folder),register._connection() as db:
        state,_=register._latest(db)
        rows=[register._decrypt(['event',k],raw) for k,raw in db.execute(
            'SELECT seq,fact FROM journal WHERE seq>0 ORDER BY seq')]
    return state,rows


def name(row):
    return row['act'].get('body',{}).get('op','unverified')


def signature(x):
    # Signed-looking fields on rejected presentations may still be useful
    # to compare. A recorded field is not a claim that its signature passed.
    return fields(x,'by kind body signature') and type(x['by']) is str


def inputs(row):
    """One act may require a separately held signature or a whole signed offer."""
    act=row['act']
    op=name(row)
    who=act.get('by')
    if op=='knock':
        # The register receives a class arrival. Never infer a caller from timing.
        who=None
    data=act.get('body',{}).get('data',{})
    if op=='confirm-choice' and data.get('purpose') in PURPOSES:
        op+='.'+data['purpose']
    yield op,who
    for field,purpose in (('second','joint'),('witness','separate-witness'),
                          ('ticket','issue-place'),('proof','accept-replacement'),
                          ('manifest','personal-manifest'),('declaration','declare-coverage'),
                          ('service','acknowledge-diversion'),('reply','prior-answer'),
                          ('claimed','earlier-account')):
        item=data.get(field)
        if signature(item):
            if field=='proof' and item.get('kind')!='take-device':
                purpose='present-proof'
            yield purpose+'.'+op,item['by']
    if op=='exercise-index' and type(data.get('signatures')) is dict:
        for packet in data['signatures'].values():
            if signature(packet):
                yield 'joint-index',packet['by']
    if op=='compare-submission' and signature(data.get('submission')):
        # Comparing a signed answer requires a copy of it, even after the
        # original was recorded. Remove its enclosing filing intact. Losing
        # the retained copy is distinct from never receiving the original.
        copy=data['submission']
        yield 'present-submission.'+op,copy['by']
        answer=copy.get('body')
        supplied=answer.get('data') if type(answer) is dict else None
        if type(supplied) is dict and signature(supplied.get('ticket')):
            yield 'present-place.'+op,supplied['ticket']['by']
    if op=='record-warning' and signature(data.get('presentation')):
        yield 'encounter-warning',data['presentation']['by']
    if op=='entry-aborted' and signature(data.get('presentation')):
        yield 'attempt.'+data['step'],data['presentation']['by']
    if op=='present-duties' and type(data.get('consents')) is list:
        for packet in data['consents']:
            if signature(packet):
                yield 'duty-in-bundle',packet['by']
    if op=='propose-setup' and type(data.get('terms')) is dict:
        old=data['terms'].get('existing')
        if type(old) is dict:
            for role in ('instructions','delegations'):
                records=old.get(role)
                if type(records) is dict:
                    for grant in records.values():
                        if type(grant) is dict:
                            for part in ('prior','personal'):
                                if signature(grant.get(part)):
                                    yield 'preceding-'+role+'.'+part,grant[part]['by']


def powers(events):
    ordered_actors=defaultdict(list)
    for row in events:
        for op,who in inputs(row):
            if who not in ordered_actors[op]:
                ordered_actors[op].append(who)
    masks=defaultdict(int)
    for i,row in enumerate(events):
        for op,who in inputs(row):
            cohort=ordered_actors[op]
            key=op if len(cohort)==1 else op+'@'+str(cohort.index(who)+1)
            masks[key]|=1<<i
    return dict(sorted(masks.items()))


def observation(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).digest()


def project(s,answers):
    def columns(names):
        return {k:s[k] for k in names}
    # Keep the facts and their effect times. A different journal position can
    # affect a cited proof or reading. A mere missing nonce is not a verdict.
    entries=[{k:v for k,v in r.items() if k!='seq'} for r in s['entries']]
    due={n:{k:v for k,v in r.items() if k!='seq'} for n,r in s['manifest'].items()}
    work=observation([columns(WORK-{'entries','manifest'}),entries,due,bool(s['terms']),
        s.get('creditUptake'),s.get('combinationCounts'),
        {k:[v['state'],v['spent'],v.get('commitment'),v.get('agents')] for k,v in s['asks'].items()}])
    protection=observation([columns(PROTECTION),s['batchDue'],s['clock'],
        s['activation'],s['plan'],s['canceled'],s.get('latestNo'),s.get('earlyExits'),s.get('failureChoices'),
        {k:[v['votes'],v['pauses'],v['carrier'],v.get('accepted'),v.get('conditions'),
            v.get('interests'),v['revision']] for k,v in s['asks'].items()}])
    # Later features add their own records. Retain every such field as
    # evidence unless a more specific comparison includes it. Never count
    # the simple loss of a nonce or the progress of the clock by itself.
    accounted=(WORK|PROTECTION|DELAY|{'spent','times','journalMoments','seq','pins','asks','clock','terms',
        'activation','batchDue','plan','canceled','latestNo','earlyExits','failureChoices','creditUptake','combinationCounts'})
    proof=observation([columns(set(s)-accounted),s['asks']])
    access=observation(answers)
    delay=observation([columns(DELAY),
         {k:v['queue'] for k,v in s['cases'].items()},
         {k:[a['at'],a.get('closedAt')] for k,a in s['asks'].items()}])
    return work,protection,proof,access,delay


def change(a,b):
    return sum((1<<i) for i,(x,y) in enumerate(zip(a,b,strict=True)) if x!=y)


def explain(code):
    return [name for i,name in enumerate(LABELS) if code&(1<<i)]


def crossover(reads):
    # Record comparisons the real execution actually made. Every comparison
    # identifies its chronological point and direction, without absolute times.
    counts=Counter()
    marks=defaultdict(set)
    for seq,side,limit,point,known,result in reads:
        outcome='unknown' if not known else 'met' if result else 'missed'
        counts[side+' '+outcome]+=1
        marks[limit].add((side,outcome))
    return {'comparisons':dict(sorted(counts.items())),'distinct':len(marks),
            'observedBothSides':sum(any((side,'met') in x and (side,'missed') in x
                                  for side in ('after','before')) for x in marks.values())}


def traced(base,events,omitted,prior=None,check=False):
    s=deepcopy(base)
    saved=dict(prior or {})
    answers=[]
    timeline=[]
    def split(token,pair):
        if (type(pair) is not list or len(pair)!=2 or not all(integer(i,0,2) for i in pair)
                or pair[0]==pair[1] or token not in saved):
            raise Invalid('unavailable statement')
        return saved[token]
    with deadlines() as observed:
        for i,row in enumerate(events):
            if omitted&(1<<i):
                continue
            s,out,shares=replay_step(s,row,split,strict=check)
            if check:
                original=row['receipt']['body']
                # A supplementary personal receipt requires an actual service key.
                # Register.audit has verified it on disk before this comparison.
                if 'personalReceipt' in original['result']:
                    sub=original['result'].copy()
                    sub.pop('personalReceipt')
                    original=dict(original,result=sub)
                if encode(out)!=encode(original):
                    raise AssertionError(('result drift',name(row),i))
            saved.update(shares)
            op=name(row)
            if op in READ:
                answers.append((i,op,out['status'],out['reason'],out['result']))
            # Keep a step record where a legal check actually used time. This
            # records a changed gate even when two final balances happen to agree.
            if observed:
                timeline.append((i,[(side,end,point,known,result) for _,side,end,point,known,result in observed]))
                observed.clear()
            s=json.loads(json.dumps(s,sort_keys=True))
    return project(s,answers),s,saved,timeline


def measure(register,identifier,setup=False):
    orig,events=source(register)
    return replay(register.pins,digest(orig),events,identifier,setup)


def replay(pins,original_hash,events,identifier,setup=False):
    load_operations()
    if not events:
        return None
    base=initial(pins)
    split={}
    fixed=0
    if not setup:
        # Separate activation histories in the suite remove the enrollment
        # powers too. The working desk starts from its own recorded enrollment.
        finish=next((i for i,r in enumerate(events) if name(r)=='activate' and
                    r['receipt']['body']['status']=='ok'),None)
        if finish is None or finish==len(events)-1:
            setup=True
        else:
            fixed=finish+1
            _,base,split,_=traced(base,events[:fixed],0,check=True)
            events=events[fixed:]
    masks=powers(events)
    keys=list(masks)
    controls,state,_,timeline=traced(base,events,0,split,check=True)
    baseline_hash=digest(state)
    if baseline_hash!=original_hash:
        raise AssertionError('replay did not match before withholding '+identifier)
    record=crossover([(i,*comp) for i,compares in timeline for comp in compares])
    dates={i:observation(steps) for i,steps in timeline}
    record['positions']=len(dates)
    origin=events[0]['clocks'][0]
    # Relative times retain the direction and the measured margin of every
    # comparison. A repeated comparison at one position has a multiplicity.
    record['tested']=[[i,name(events[i]),side,end-origin,point-origin,
            'unknown' if not known else 'met' if result else 'missed',count]
            for i,steps in timeline
            for (side,end,point,known,result),count in Counter(steps).items()]
    record['checkedCrossings']=sum(1 for e in events if name(e) in ('commit','deliver')
        and e['receipt']['body']['status']=='ok'
        and 'window' in e['receipt']['body']['result'])
    record['rolledBack']=sum(name(e)=='entry-aborted' for e in events)
    # Equal masks receive the identical counterfactual, e.g. both signatures
    # are mandatory in a joint delivery. Never invent a partly signed packet.
    combinations_seen={0:(controls,dates)}
    def observe(mask):
        if mask not in combinations_seen:
            result,_,_,when=traced(base,events,mask,split)
            combinations_seen[mask]=(result,{i:observation(steps) for i,steps in when})
        return combinations_seen[mask]
    def contrast(first,second=0):
        left,dates1=observe(first)
        right,dates2=observe(second)
        times=sum(dates1.get(k)!=dates2.get(k) for k in dates1.keys()|dates2.keys())
        return change(left,right),times
    n=len(keys)
    verdict={}
    for k in keys:
        differences=[]
        codes=[]
        counts=Counter()
        timing=0
        for peer in [None]+keys:
            if peer==k:
                codes.append(0)
                continue
            prior=masks[peer] if peer else 0
            code,different=contrast(prior|masks[k],prior)
            if code and (not differences or peer is None):
                differences.append({'with':peer,'change':explain(code)})
            codes.append(code)
            counts.update(explain(code))
            timing+=different
        verdict[k]={'counts':dict(counts),'differences':differences,
                    'withhold':any(code&15 for code in codes),'comparisons':bytes(codes).hex(),
                    'affectedGates':timing,'deliveries':masks[k].bit_count()}
    all_mask=(1<<len(events))-1
    absent,dates_changed=contrast(all_mask)
    # Triangular baseline distances allow the cut table to be checked without
    # recording private state, raw readings, signer identifiers or answers.
    pair_codes=bytes(contrast(masks[k]|masks[p])[0] for k,p in combinations(keys,2))
    return {'case':identifier,'baselineState':baseline_hash,
            'type':'setup' if setup else 'working desk','events':len(events),
            'activationPrefix':fixed,'readings':len(events)*3,'timing':record,
            'runs':1+n+n*(n-1)//2+int(n>2),'distinctHistories':len(combinations_seen),
            'singles':n,'pairs':n*(n-1)//2,'powers':verdict,'againstControl':pair_codes.hex(),
            'allAbsent':explain(absent),'allGatesChanged':dates_changed,
            'measuredMs':events[-1]['clocks'][0]-events[0]['clocks'][0]}
