
"""Local reserve claims. The receiver closes every reserved unit on its own row."""
from .kernel import operation, need, hold, protected, notice
from .codec import digest, identifier, unique


def validate_draws(c,line,draws):
    need(type(draws) is dict and unique(list(draws)),'declare draws')
    for name,mode in draws.items():
        agreement=c.t['reserves'].get(name)
        need(agreement and line in agreement['lines'] and identifier(mode) and mode in agreement['costs']
             and (mode=='full' or mode in agreement['degrade']), 'draw outside agreement')


def cost(s,a,name):
    return s['terms']['reserves'][name]['costs'][a['body']['draws'][name]]


def affected_users(s,a):
    return protected(s,a['line'])


def target(s,name):
    # A named claim can still lose coverage when it has no request in the queue.
    lines=s['terms']['reserves'][name]['lines']
    return sorted({p for line in lines for p in protected(s,line)})


def pending(s,name):
    return sorted((a for a in s['asks'].values() if name in a['body']['draws']
                   and a['state'] in ('asked','review')),key=lambda a:a['id'])


def amount(s,a,name):
    return cost(s,a,name)*len(a['body']['batch'])


def terms(t,users,line):
    # Silence by an incoming holder cannot be converted to a warning election.
    return {t['protect'].get(p,'preserve') for p in users
            if line not in t.get('exceptions',{}).get(p,[])}


def inspect_draw(s,a,name):
    t=s['terms']['reserves'][name]
    r=s['reserves'][name]
    before=t['size']-r['reserved']-r['spent']
    use=amount(s,a,name)
    left=before-use
    users=target(s,name)
    waiting=[x for x in pending(s,name) if 'lostRecallAt' not in x]
    line=a['line']
    order=t['lines'][:t['lines'].index(line)+1]
    rules={k:terms(t,users,k) for k in order}
    rights=rules[line]
    totals=dict.fromkeys(order,0)
    peers=[]
    # A claim already barred by its own unwaivable floor cannot force a
    # second, smaller claim into owner arbitration. Never resize either one.
    for x in waiting:
        k=x['line']
        if k not in totals:
            continue
        n=amount(s,x,name)
        if n>before or (before-n<t['floor'] and 'preserve' in rules[k]):
            continue
        totals[k]+=n
        if k==line:
            peers.append(x)
    # Leave each earlier line its own coverage in agreement order. An exception
    # on one line cannot waive another's floor. Spending first must not turn an
    # earlier covered draw into one needing a fresh owner decision, either.
    def floor(k):
        return t['floor'] if rules[k] & {'preserve','ask'} else 0
    remaining=room=before
    for k in order[:-1]:
        if totals[k]:
            remaining-=totals[k]
            room=min(room,remaining-floor(k))
    same=totals[line]
    # Wait for a higher claim to settle before asking the owner to resolve a
    # shortfall based on capacity that has not yet been spent.
    priority=remaining<before and same>min(room,remaining-floor(line))
    contention=same>before-floor(line)
    # An answer covers just this pending comparison. Even a released reservation
    # changes its version. A tied cohort cannot receive two competing awards.
    comparison=digest([name,line,before,r.get('version',0),users,
                       [[x['id'],x['revision']] for x in waiting]])
    def choice(x):
        return digest([comparison,x['id']])
    code=choice(a)
    answer=r['exceptions'].get(code)
    reason='fits'
    if a['state']=='reserved':
        use=cost(s,a,name)*(len(a['body']['batch'])-len(a['spent']))
        left=before
        claim=r['obligations'][a['id']]
        reason=('new coverage terms missing' if set(users)-set(claim['coverage'])
                and claim['after']<t['floor'] else 'already reserved')
    elif 'lostRecallAt' in a:
        reason='recall budget elapsed'
    elif left<0:
        reason='capacity exhausted'
    elif left<t['floor'] and 'preserve' in rights:
        reason='an affected agreement protects this floor'
    elif priority:
        reason='higher priority pending'
    elif contention or (left<t['floor'] and 'ask' in rights):
        if answer=='keep floor':
            reason='owner kept the floor'
        elif answer=='accept':
            reason='owner accepted this shortfall'
        elif contention and any(r['exceptions'].get(choice(x))=='accept' for x in peers):
            reason='another claim was chosen'
        else:
            reason='owner decision needed'
    fallback={mode:{'requested':n*len(a['body']['batch']),
                    'after':before-n*len(a['body']['batch'])}
              for mode,n in t['costs'].items()
              if mode in t['degrade'] and n<cost(s,a,name)}
    return dict(capacity=before,after=left,floor=t['floor'],requested=use,
                basis=code,decision=reason,otherClaims=sum(x['id']!=a['id'] for x in waiting),
                fits=reason in ('fits','owner accepted this shortfall','already reserved'),
                lastUnit=left==0,fallback=fallback,
                change='A different draw needs its own review and signatures.')


def examine(s,a):
    return {name:inspect_draw(s,a,name) for name in sorted(a['body']['draws'])}


NEXT={
    'new coverage terms missing':'The new claim has no exception. This draw waits.',
    'recall budget elapsed':'The recall window has passed. This claim no longer competes for capacity.',
    'capacity exhausted':'Wait for capacity or sign a smaller request.',
    'an affected agreement protects this floor':'Restore coverage or sign a smaller request.',
    'higher priority pending':'Wait for the earlier priority to clear.',
    'another claim was chosen':'Wait for the chosen claim to clear.',
    'owner decision needed':'Only this reserve owner can decide the shortfall.',
    'owner kept the floor':'The owner kept the floor. Review a different request.',
}


def alert(s,name,view,now,required=False):
    for user in target(s,name):
        box=s['notices'][user]
        old=len(box)
        notice(s,user,'reserve',now,reserve=name,capacity=view['capacity'],floor=view['floor'],
               remaining=view['after'],otherClaims=view['otherClaims'],openClaims=len(pending(s,name)),
               next=NEXT.get(view['decision'],view['decision']))
        if required:
            hold(len(box)==old+1 and box[-1]['kind']=='reserve' and box[-1]['reserve']==name
                 and box[-1]['seq']==s['seq'],'reserve warning missing')


def warn(s,a,now):
    for name in sorted(a['body']['draws']):
        if a['state']=='closed':
            t=s['terms']['reserves'][name]
            r=s['reserves'][name]
            left=t['size']-r['spent']-r['reserved']
            view=dict(capacity=left,floor=t['floor'],after=left,otherClaims=len(pending(s,name)),
                      decision='Claim closed. Check remaining capacity.')
        else:
            view=inspect_draw(s,a,name)
        alert(s,name,view,now)
        notify_contention(s,name,a['id'],now)


def notify_contention(s,name,source,now):
    # A higher or tied request may have changed the outcome of an earlier one.
    # Send one warning for each distinct change, without naming any request.
    ledger=s['reserves'][name]
    old=ledger.get('outcomes',{})
    current={}
    sent=set()
    for item in pending(s,name):
        row=inspect_draw(s,item,name)
        key=item['id']
        reason=row['decision']
        current[key]=reason
        if key!=source and reason!=old.get(key) and reason not in sent:
            alert(s,name,row,now)
            sent.add(reason)
    ledger['outcomes']=current


def joined(c,line):
    # A newcomer can depend on another line's claim even if this line is idle.
    s=c.s
    for name,t in sorted(c.t['reserves'].items()):
        if line not in t['lines']:
            continue
        for key,item in sorted(s['asks'].items()):
            if name in item['body']['draws'] and item['state'] in ('asked','reserved','review'):
                alert(s,name,inspect_draw(s,item,name),c.now)


def reserve(c,a):
    s=c.s
    draws=examine(s,a)
    hold(all(x['fits'] for x in draws.values()),'reserve shortfall')
    for name,view in draws.items():
        hold(all(c.passed(x['at']) for x in pending(s,name) if 'lostRecallAt' not in x),'reserve order still uncertain')
        alert(s,name,view,c.now,required=True)
    for name,v in draws.items():
        r=s['reserves'][name]
        r['reserved']+=v['requested']
        r['version']=r.get('version',0)+1
        r.setdefault('obligations',{})[a['id']]=dict(
            reserved=v['requested'],spent=0,released=0,after=v['after'],basis=v['basis'],
            coverage=target(s,name),at=c.now,request=c.request)


def recheck(c,a):
    # Commit made this amount unavailable to all later claimants. At entry,
    # verify the original coverage and the remaining amount, without charging twice.
    s=c.s
    for name in sorted(a['body']['draws']):
        r=s['reserves'][name]
        t=s['terms']['reserves'][name]
        claim=r.get('obligations',{}).get(a['id'])
        remaining=cost(s,a,name)*(len(a['body']['batch'])-len(a['spent']))
        hold(claim and claim['request']==a['commitment'] and claim['reserved']==remaining
             and remaining<=r['reserved']<=t['size']-r['spent'],'reserve no longer covered')
        joined=set(target(s,name))-set(claim['coverage'])
        hold(not joined or claim['after']>=t['floor'],'new coverage terms missing')
        alert(s,name,inspect_draw(s,a,name),c.now,required=True)


def settle(s,a,delivered):
    for name in a['body']['draws']:
        r=s['reserves'][name]
        n=cost(s,a,name)
        item=r['obligations'][a['id']]
        item['reserved']-=n
        item['spent' if delivered else 'released']+=n
        r['reserved']-=n
        if delivered:
            r['spent']+=n
        r['version']+=1


@operation('reserve-account','reserve-choice')
def owner(c):
    c.expect('name' if c.op=='reserve-account' else 'name ask basis answer')
    name=c.d['name']
    agreement=c.t['reserves'].get(name)
    need(agreement and c.personal()==agreement['owner'],'reserve owner')
    rows=[{'claim':a['id'],'line':a['line'],**examine(c.s,a)[name]} for a in pending(c.s,name)]
    if c.op=='reserve-account':
        r=c.s['reserves'][name]
        c.set('claims',asOf=c.now,reserved=r['reserved'],spent=r['spent'],open=rows,
              floor=agreement['floor'],capacity=agreement['size'],
              commitments=[dict(claim=key,reserved=v['reserved'],spent=v['spent'],released=v['released'])
                           for key,v in sorted(r.get('obligations',{}).items())])
        return
    selected=next((r for r in rows if r['claim']==c.d['ask']),None)
    need(selected and selected['basis']==c.d['basis'] and selected['decision']=='owner decision needed'
         and c.d['answer'] in ('accept','keep floor'),'no such open choice')
    c.s['reserves'][name]['exceptions'][selected['basis']]=c.d['answer']
    claim=c.s['asks'][c.d['ask']]
    alert(c.s,name,inspect_draw(c.s,claim,name),c.now)
    notify_contention(c.s,name,claim['id'],c.now)
    c.set('one reserve only',authorizedWork=False)


@operation('discover-reserve')
def discovered(c):
    c.expect('line name depends')
    c.holder()
    line=c.d['line']
    name=c.d['name']
    need(identifier(name) and name not in c.t['reserves'] and unique(c.d['depends'],1)
         and set(c.d['depends'])<=set(c.t['lines']) and line in c.d['depends'],'dependency')
    affected=set()
    for other in c.d['depends']:
        control=c.s['controls'][other]
        need(name not in control.get('newDependence',[]),'already recorded')
        control.setdefault('newDependence',[]).append(name)
        control.setdefault('priorClaims',{})[name]=sorted(
            x['id'] for x in c.s['asks'].values() if x['line']==other and x['state']=='reserved')
        affected.update(protected(c.s,other))
    for person in sorted(affected):
        notice(c.s,person,'reserve discovered',c.now,reserve=name,decision='new degrading draws wait')
    c.keep('parked','u-012',existing='previously reserved claims stand',new='hold')


def missed(c,prior):
    """Tell dependents what capacity remains. They need no information about the stop."""
    s=c.s
    reached=set()
    for row in prior:
        if row['stopComparedToEntry']!='later':
            reached.update(row.get('reserveUse',{}))
    for name in sorted(reached):
        t=s['terms']['reserves'][name]
        r=s['reserves'][name]
        free=t['size']-r['spent']-r['reserved']
        for user in target(s,name):
            notice(s,user,'reserve',c.now,reserve=name,capacity=free,floor=t['floor'],
                   remaining=free,otherClaims=len(pending(s,name)),openClaims=len(pending(s,name)),
                   next='The reserve was used. Check the remaining capacity and open claims.')


def validate_agreement(row,people,plans):
    from .codec import require
    choices=row['exceptions']
    require(type(choices) is dict and set(choices)<=set(row['protect']) and
            all(unique(lines,1) and set(lines)<=set(row['lines']) for lines in choices.values()),
            'exceptions need a holder and a line in this agreement')
