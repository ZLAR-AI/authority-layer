
"""Constraints on instruments brought to the desk. No grant issuance or enlargement."""
from .codec import (require, word, identifier, verifies, digest, fields, integer,
                    unique)
from .kernel import operation, advance, need, hold, park, notice
from .protection import affected, suspended, holds_for


def instrument(packet,person,kind,name,prior):
    require(fields(packet,'terms prior personal') and fields(packet['terms'],name),'exact instrument')
    b=packet['terms']
    require(verifies(packet['prior'],prior,'preceding-'+kind,b) and
            verifies(packet['personal'],b[person],'previous-'+kind,b),'previous grants only')
    return b


def validate(t,prior,at):
    existing=t['existing']
    require(fields(existing,'instructions delegations indexThreshold')
            and integer(existing['indexThreshold'],1,1000000),'existing instruments')
    for group in ('instructions','delegations'):
        require(type(existing[group]) is dict and unique(list(existing[group])),'instrument name')
    for name,packet in existing['instructions'].items():
        names='id person operator line recipient description from end idle cap count each lease parent'
        if 'spanCount' in packet['terms']:
            names+=' spanCount'
        b=instrument(packet,'person','instruction',names,prior)
        line=t['lines'].get(b['line'])
        require(line and name==b['id'] and b['person'] in line['holders']
                and b['operator'] in t['roles']['agent'] and b['recipient'] in line['beneficiaries']
                and word(b['description']) and all(integer(b[k],1) for k in
                ('from','end','idle','cap','count','each'))
                and b['from']<=at<b['end'] and b['idle']<=b['end']-b['from']
                and b['each']<=b['cap']<=line['capacity'] and b['count']<=line['uses'],
                'bounded existing instruction')
        if 'spanCount' in b:
            # The two earlier signers chose both the first count and the largest
            # later count. No ordinary instruction can opt in after admission.
            reserved={prior,*t['people'],*(p['device'] for p in t['people'].values())}
            reserved.update(k for group in t['roles'].values() for k in group)
            require(integer(b['spanCount'],1,min(b['count']-1,b['cap'])) and b['recipient'] not in reserved,
                    'separate named beneficiary and bounded repetition required')
        lease=b['lease']
        if lease is not None:
            require((fields(lease,'by count cap from until step') or
                         fields(lease,'by count cap from until span step')) and lease['by']==b['operator']
                and all(integer(lease[k],1) for k in ('count','cap','from','until','step'))
                and b['from']<=lease['from']<min(b['end'],lease['until'])
                and integer(lease.get('span',lease['until']),b['end']+1),
                'renewal terms')
        if b['parent'] is not None:
            parent=existing['instructions'].get(b['parent'])
            require(parent and b['parent']!=name,'parent required')
            x=parent['terms']
            require(x['parent'] is None and all(b[k]==x[k] for k in ('person','line','recipient','operator'))
                    and b['from']>=x['from'] and all(b[k]<=x[k] for k in ('end','cap','each','count','idle')),
                    'no delegation beyond its parent')
    for name,packet in existing['delegations'].items():
        b=instrument(packet,'person','delegation','id person line weight holder end scope',prior)
        require(name==b['id'] and b['person'] in t['lines'][b['line']]['holders']
            and b['holder'] in t['roles']['agent'] and integer(b['end'],at+1)
            and b['scope'] in ('local collection index',None)
            and integer(b['weight'],1,1000000),'previous limited delegation')


def attach(s,t):
    for k,p in t['existing']['instructions'].items():
        b=p['terms']
        s['instructions'][k]={'terms':b,'person':b['person'],'line':b['line'],'used':0,'held':0,
               'count':0,'pending':0,'end':b['end'],'last':b['from'],'stale':False,'renewals':0,
               'withdrawn':None,'history':[],'confirmed':None,'sealed':digest(p)}
        if 'spanCount' in b:
            row=s['instructions'][k]
            row['span']=dict(grant=row['sealed'],start=0,count=b['spanCount'],closed=None)
            row['petition']=None
    for k,p in t['existing']['delegations'].items():
        s['grants'][k]={'terms':p['terms'],'active':False,'withdrawn':False,'sealed':digest(p)}


def chain(s,name):
    item=s['instructions'].get(name)
    need(item,'no existing instruction')
    parent=item['terms']['parent']
    return [item]+([s['instructions'][parent]] if parent else [])


def barred(s,line):
    u=s['controls'][line]
    return any([s['no'][line],holds_for(s,line),u['claims'],u['conditions'],u['frozen'],
                u['conflicts'],u['stopped'],u.get('uncertainEntry')])


def limit(row):
    # The lease must cover this cap. It can neither lower nor raise it.
    return row['terms']['cap']


def balance(row):
    return dict(completed=row['used'],outstanding=row['held'],
                remaining=limit(row)-row['used']-row['held'],usedCount=row['count'],
                pendingCount=row['pending'],remainingCount=row['terms']['count']-row['count']-row['pending'])


def reasons(c,row):
    s,p,line=c.s,row['person'],row['line']
    return [why for why,state in (
        ('withdrawn',row['withdrawn']),('expired',c.passed(row['end'])),
        ('time uncertain',not c.live(row['end']) and not c.passed(row['end'])),
        ('suspended',barred(s,line) or suspended(s,p) or s['people'][p]['absent']),
        ('personal confirmation due',idle(c,row)),
        ('new span required','span' in row and row['span']['closed']),
        ('span committed','span' in row and not row['span']['closed'] and not share(row)),
        ('count committed',not balance(row)['remainingCount']),
        ('units committed',not balance(row)['remaining'])) if state]



def idle(c,row):
    return row['stale'] or not c.live(row['last']+row['terms']['idle'])


def roles(row):
    # In this personal instrument the same holder has three distinct roles.
    # Every other affected seat keeps its separate stop over the whole line.
    person=row['person']
    return dict(authorizedBy=person,canStop=person,livesThrough=person)


def personal_spans(s,body,person):
    # A co-holder retains the right to stop the line without receiving
    # another person's private approval history or identity in their copy.
    rows={name:dict(grant=ref,roles=roles(s['instructions'][name]))
          for name,ref in body.get('spans',{}).items() if s['instructions'][name]['person']==person}
    return {'repetition':rows} if rows else {}


def record(instruction,event,at,**detail):
    if 'span' in instruction:
        detail.update(span=instruction['span']['grant'],roles=roles(instruction))
    instruction['history'].append(dict(event=event,at=at,**detail))


def share(row):
    remaining=balance(row)['remainingCount']
    if 'span' not in row:
        return remaining
    grant=row['span']
    return 0 if grant['closed'] else min(remaining,grant['start']+grant['count']-row['count']-row['pending'])


def bindings(linked):
    """An occurrence names the exact authorization for each repeating instrument."""
    return {r['terms']['id']:r['span']['grant'] for r in linked if 'span' in r}


def stale_span(s,body):
    name=body['instruction']
    if name not in s['instructions']:
        return False
    linked=chain(s,name)
    return (body.get('spans',{})!=bindings(linked) or
            any('span' in x and x['span']['closed'] for x in linked))


def retire_petition(c,r,why):
    p=r['petition']
    if p:
        if p.get('review'):
            guard=c.s['ceremonies'][p['review']]
            if guard['state'] in ('waiting','confirmed'):
                guard['state']='retired'
        record(r,why,c.now,petition=p['id'])
        r['petition']=None


def close_span(c,r,why):
    from .work import retire_one
    retire_petition(c,r,'petition retired')
    grant=r['span']
    if grant['closed']:
        return
    grant.update(closed=why,closedAt=c.now)
    record(r,'span ended',c.now,why=why)
    name=r['terms']['id']
    for a in c.s['asks'].values():
        if a['state'] in ('asked','review','reserved') and a['body'].get('spans',{}).get(name)==grant['grant']:
            # A completed count has no outstanding row. The last delivery
            # is still writing its own receipt. Never retire it as a release.
            if a['state']!='reserved' or why!='count reached':
                retire_one(c,a,why)
    for q in c.s['pressure'][r['line']]['waiting']:
        if q['state']=='waiting' and q['request'].get('spans',{}).get(name)==grant['grant']:
            q['state']='span ended'
            c.s['arrivals'][q['act']]['outcome']=q['state']


def stop_spans(c,line,act=None):
    for r in c.s['instructions'].values():
        if r['line']==line and 'span' in r and (act is None or act==r['span']['grant']):
            close_span(c,r,'stopped')


def exit_span(c,token,guard):
    r=c.s['instructions'][c.s['review'][token]['instruction']]
    if guard['state']=='used':
        if guard['signed']==r['span']['grant'] and not r['span']['closed']:
            close_span(c,r,'private withdrawal')
        else:
            guard['lateExit']=c.request
    elif r['petition'] and r['petition'].get('review')==token:
        retire_petition(c,r,'private withdrawal')


def span_basis(c,r):
    # Even if all the numbers return to their earlier values, an intervening
    # stop, confirmation, reservation or lease change ends this opportunity.
    linked=chain(c.s,r['terms']['id'])
    return digest([c.s['activation']['proposal'],c.s['exposure'][r['line']],
        [[v['sealed'],v['end'],v['withdrawn'],v['confirmed'],v['stale'],v.get('lastFreeze'),
          v.get('span'),balance(v),len(v['history'])] for v in linked]])


def fits(c,r,count):
    from .terms import shortest
    linked=chain(c.s,r['terms']['id'])
    person,line=r['person'],r['line']
    if (not r['span']['closed'] or r['pending'] or barred(c.s,line)
            or suspended(c.s,person) or c.s['people'][person]['absent']):
        return False
    ledger=c.s['exposure'][line]
    plan=c.plan(line)
    pending=sum(1 for k,v in c.s['manifest'].items() if v.get('line')==line and k not in c.s['done'])
    if (count>plan['uses']-ledger['count']-pending or
            count>plan['capacity']-ledger['used']-ledger['held']):
        return False
    for x in linked:
        account=balance(x)
        if (x['withdrawn'] or idle(c,x) or not c.live(x['end']-shortest(c.w,False)) or
                count>account['remaining'] or count>account['remainingCount'] or
                (x is not r and count>share(x))):
            return False
    return True


def petition_live(c,r):
    p=r.get('petition')
    return bool(p and c.live(p['until']) and p['basis']==span_basis(c,r) and fits(c,r,p['count']))


@operation('petition-span')
def petition(c):
    from .attention import outside_place
    from .facility import retire_approach
    c.expect('instruction opening count ticket')
    name=c.d['instruction']
    r=chain(c.s,name)[0]
    t=r['terms']
    need('span' in r and c.by==t['recipient'],'named beneficiary only')
    count=c.d['count']
    need(integer(count,1,t['spanCount']),'outside the enrolled span')
    outside_place(c,r['person'])
    if c.s['no'][r['line']] or any(x['withdrawn'] for x in chain(c.s,name)):
        retire_approach(c,dict(line=r['line']),'petition after refusal')
        if r['person'] not in c.s['no'][r['line']] and any(x['withdrawn'] for x in chain(c.s,name)):
            from .kernel import add_motion
            price=len(c.s['invites'][r['line']])
            add_motion(c.s,r['person'],'attempt after a no',c.now,line=r['line'],count=price,price=price)
        c.keep('held','concluded by refusal',permission=False)
        return
    source=c.s['review'].get(c.d['opening'])
    if not (source and source.get('kind')=='span opening' and source['by']==c.by and
            source['instruction']==name and source['basis']==span_basis(c,r) and
            c.live(source['at']+c.w['review']) and not r['petition'] and fits(c,r,count)):
        c.keep('held','no current opening',permission=False)
        return
    c.fresh_after(source['at'])
    until=min(r['end'],c.now+c.w['review'])
    record(r,c.op,c.now,by=c.by,act=c.request,count=count,until=until)
    r['petition']=dict(id=c.request,at=c.now,count=count,until=until,basis=span_basis(c,r))
    c.set('petition recorded',petition=c.request,permission=False)


@operation('review-span','yes-span')
def decide_span(c):
    from .ceremony import prepare, consume
    from .routing import presentation_open
    first=c.op=='review-span'
    c.expect('instruction petition' if first else 'instruction petition review shown')
    name=c.d['instruction']
    linked=chain(c.s,name)
    r=linked[0]
    t=r['terms']
    need('span' in r and c.personal()==t['person'],'own repeating instruction')
    p=r['petition']
    hold(petition_live(c,r) and c.d['petition']==p['id'],'fresh beneficiary petition required')
    hold(presentation_open(c,r['person']),'outside the personal presentation window')
    c.fresh_after(p['at'])
    if first:
        need(not p.get('review'),'already presented')
        view=dict(instruction=name,terms=t,seal=r['sealed'],previous=r['span']['grant'],
            by=t['recipient'],roles=roles(r),petition=p['id'],count=p['count'],until=p['until'],
            limits=[dict(id=x['terms']['id'],seal=x['sealed'],end=x['end'],exposure=balance(x),
                         currentCount=share(x)) for x in linked],
            statement='Only this count can start. The lifetime limits and ending date do not change.',
            requirement='Each occurrence needs a separate decision. Silence starts nothing.',
            control='Stop the next action',stop=dict(op='withdraw-instruction',instruction=name))
        exact=dict(instruction=name,petition=p['id'],review=c.request,shown=digest(view))
        step=prepare(c,r['person'],'yes-span',c.request,c.now,exact)
        step['until']=min(step['until'],p['until'])
        hold(step['earliest']+c.tol<step['until'],'no time for a protected choice')
        c.s['ceremonies'][c.request]['expires']=step['until']
        c.s['review'][c.request]=dict(kind='span',instruction=name,by=c.by,view=view)
        p['review']=c.request
        c.set('one span only',review=c.request,view=view,step=step)
        return
    token=c.d['review']
    review=c.s['review'].get(token)
    need(review and token==p.get('review') and review['by']==c.by and
         c.d['shown']==digest(review['view']),'review this exact span first')
    consume(c,r['person'],token)
    act=c.action(r['line'],c.op,instruction=name,petition=p['id'],count=p['count'],terms=r['sealed'])
    r['span']=dict(grant=act,start=r['count'],count=p['count'],closed=None)
    r['petition']=None
    record(r,c.op,c.now,act=act,by=c.by,petition=p['id'],count=p['count'],until=r['end'],**balance(r))
    c.set('one bounded span',act=act,instruction=name,petition=p['id'],count=p['count'],
          terms=r['sealed'],roles=roles(r),end=r['end'],exposure=balance(r))


def check_use(c,a,committing):
    name=a['body']['instruction']
    batch=a['body']['batch']
    amount=sum(r['units'] for r in batch)
    linked=chain(c.s,name)
    hold(a['body'].get('spans',{})==bindings(linked),'different repetition span')
    for row in linked:
        t=row['terms']
        need(t['line']==a['line'] and (t['id']!=name or t['operator']==a['by'])
             and all(r['recipient']==t['recipient'] and r['units']<=t['each'] for r in batch),
             'instruction does not cover these terms')
        hold(not row['withdrawn'] and c.live(row['end']) and not idle(c,row)
             and all(r['until']<=row['end'] for r in batch),'instruction needs new authority')
        if 'span' in row:
            hold(not row['span']['closed'] and (not committing or len(batch)<=share(row)),
                 'repetition span unavailable')
        if committing:
            hold(row['used']+row['held']+amount<=limit(row) and
                 row['pending']+row['count']+len(batch)<=t['count'],'standing allowance exhausted')
            row['held']+=amount
            row['pending']+=len(batch)
            record(row,'reserved',c.now,ask=a['id'],amount=amount)


def settle_use(c,a,entry,consumed):
    now=c.now
    for row in chain(c.s,a['body']['instruction']):
        row['held']-=entry['units']
        row['pending']-=1
        need(row['held']>=0 and row['pending']>=0,'no reservation to settle')
        if consumed:
            row['used']+=entry['units']
            row['count']+=1
            row['last']=now
        record(row,'entered' if consumed else 'released',now,row=entry['id'],amount=entry['units'])
        if 'span' in row and consumed and not row['pending'] and not share(row):
            close_span(c,row,'count reached')


@operation('withdraw-instruction','confirm-instruction','renew','issue-grant','enlarge-grant')
def manage(c):
    if c.op in ('issue-grant','enlarge-grant'):
        park('u-048')
    name=c.d['instruction']
    s=c.s
    r=chain(s,name)[0]
    t=r['terms']
    need(not r['withdrawn'],'withdrawn')
    if c.op=='withdraw-instruction':
        c.expect('instruction')
        need(c.seat==t['person'],'own instruction')
        r['withdrawn']=c.received
        for child in s['instructions'].values():
            if 'span' in child and (child is r or child['terms']['parent']==name):
                close_span(c,child,'instruction withdrawn')
        from .work import retire_one
        for a in s['asks'].values():
            which=a['body']['instruction']
            if which in s['instructions'] and a['state'] in ('asked','review','reserved') and (
                    name==which or s['instructions'][which]['terms']['parent']==name):
                retire_one(c,a,'standing instruction withdrawn')
        for q in s['pressure'][t['line']]['waiting']:
            which=q['request']['instruction']
            if q['state']=='waiting' and which in s['instructions'] and (
                    name==which or s['instructions'][which]['terms']['parent']==name):
                q['state']='concluded by refusal'
                s['arrivals'][q['act']]['outcome']=q['state']
    else:
        hold(not barred(s,t['line']) and not suspended(s,t['person']) and
             not s['people'][t['person']]['absent'] and
             all(c.live(x['end']) and not x['withdrawn'] for x in chain(s,name)),
             'expired or suspended')
        if any('span' in x for x in chain(s,name)):
            c.fresh_after(max(x.get('lastFreeze',0) for x in chain(s,name)))
        if c.op=='confirm-instruction':
            c.expect('instruction terms')
            need(c.personal()==t['person'] and c.d['terms']==r['sealed'],'own exact existing terms')
            since=max(r.get('lastFreeze',0),r['last'],s['activation']['at'])
            if not c.live(r['last']+t['idle']):
                since=max(since,r['last']+t['idle']-c.tol)
            c.fresh_after(since)
            r.update(stale=False,last=c.now,confirmed=c.request)
        else:
            c.expect('instruction terms oldEnd newEnd')
            lease=t['lease']
            hold(lease and c.by==lease['by'] and c.d['terms']==r['sealed'] and
                 integer(c.d['oldEnd'],1) and c.d['oldEnd']==r['end'] and integer(c.d['newEnd'],1) and
                 c.d['newEnd']==r['end']+lease['step'] and c.d['newEnd']<=lease.get('span',lease['until'])
                 and c.live(lease['until']) and c.passed(lease['from']) and r['renewals']<lease['count']
                 and limit(r)<=lease['cap'],'outside the renewal lease')
            c.fresh_after(max(lease['from'],s['activation']['at'],r.get('renewedAt',0)))
            if t['parent']:
                hold(c.d['newEnd']<=s['instructions'][t['parent']]['end'],'parent ends earlier')
            r['renewals']+=1
            r['renewedAt']=c.now
            r['end']=c.d['newEnd']
    record(r,c.op,c.now,by=c.by,act=c.request,until=r['end'],**balance(r))
    extension=dict(priorEnd=c.d['oldEnd'],newEnd=c.d['newEnd']) if c.op=='renew' else {}
    c.action(t['line'],c.op,instruction=name,**extension)
    c.set('continuing account',**balance(r),end=r['end'],withdrawn=r['withdrawn'],
          active=not any(reasons(c,x) for x in chain(s,name)))


@advance
def freezes(c):
    if c.s['terms']:
        for r in c.s['instructions'].values():
            if (barred(c.s,r['line']) or not c.clock or suspended(c.s,r['person'])
                    or c.s['people'][r['person']]['absent']):
                r['stale']=True
                r['lastFreeze']=c.now
            if 'span' in r and not r['pending'] and c.passed(r['end']):
                close_span(c,r,'instruction expired')
            elif r.get('petition') and not petition_live(c,r):
                retire_petition(c,r,'petition ended')

        for holder in sorted({v['terms']['holder'] for v in c.s['grants'].values() if v['active']}):
            observe(c,holder)


DOMAIN='local collection index'
CROSSING='combined power became decisive'
JOINT='combined power used jointly'


def set_aside_extension(c,target):
    # Later renewals build on this interval. The earlier life can only
    # contract here. Neither the total cap nor the renewal count resets.
    from .work import retire_one
    s=c.s
    context=target['context']
    name=context['instruction']
    r=s['instructions'][name]
    affected=[row for row in s['instructions'].values() if row is r or row['terms']['parent']==name]
    for row in affected:
        end=min(row['end'],context['priorEnd'])
        if row['end']>end:
            row.update(end=end,renewedAt=c.now+1,stale=True)
            record(row,'extension set aside',c.now,act=target['id'],until=end,**balance(row))
            if 'span' in row:
                retire_petition(c,row,'extension set aside')
    for a in s['asks'].values():
        inst=s['instructions'].get(a['body']['instruction'])
        if (inst and inst in affected and a['state'] in ('asked','review','reserved')
                and any(item['until']>inst['end'] for item in a['body']['batch'])):
            retire_one(c,a,'extension set aside')


def available(c,v):
    t=v['terms']
    p=t['person']
    return (v['active'] and not v['withdrawn'] and c.live(t['end']) and t['scope']==DOMAIN
            and not barred(c.s,t['line']) and not suspended(c.s,p) and not c.s['people'][p]['absent'])


def holding(c,holder=None):
    return [v for v in c.s['grants'].values() if v['active'] and not v['withdrawn']
            and (holder is None or v['terms']['holder']==holder)]


def counts(c,group):
    live=[v for v in group if available(c,v)]
    back=[v for v in group if not c.s['people'][v['terms']['person']]['competing']
          and not c.s['people'][v['terms']['person']]['absent'] and c.live(v['terms']['end'])]
    return dict(granted=len(group),exercisable=len(live),withdrawable=len(back),
        grantors=len({v['terms']['person'] for v in group}),
        exercisers=len({v['terms']['holder'] for v in live}),
        withdrawers=len({v['terms']['person'] for v in back}))


def combined(c,holder):
    group=holding(c,holder)
    weight=sum(v['terms']['weight'] for v in group if available(c,v))
    threshold=c.t['existing']['indexThreshold']
    # Exact counts stay in the local record. Suppress consistently, including
    # at zero. Give only bounds implied by disclosed power and the declared limit.
    upper=128
    panels={key:dict(total='protected',minimum=int(weight>0 and key not in ('withdrawers','withdrawable')),
                     maximum=min(upper,weight) if key=='exercisable' else upper)
            for key in counts(c,group)}
    return dict(**panels,weight=weight,threshold=threshold,scope=DOMAIN,decisive=weight>=threshold)


def inform(c,group,kind,ref):
    for person in sorted({v['terms']['person'] for v in group}):
        notice(c.s,person,kind,c.now,scope=DOMAIN,choice='withdraw your grant',reference=ref)
        for row in group:
            if row['terms']['person']==person:
                row.setdefault('expectedNotices',[]).append(ref)


def observe(c,holder):
    """Record changes at the receiver, including the first observation of expiry or a hold."""
    c.s['combinationCounts']=counts(c,holding(c))
    group=holding(c,holder)
    active=[v for v in group if available(c,v)]
    old=next((e for e in reversed(c.s['events']) if e['kind']=='combination'
              and e['operator']==holder and 'nowWeight' in e),None)
    now=sum(v['terms']['weight'] for v in active)
    before=old['nowWeight'] if old else 0
    threshold=c.t['existing']['indexThreshold']
    if before==now:
        return
    first=before<threshold<=now
    ceased=before>=threshold>now
    ref=digest([c.book,c.seq,holder,before,now])
    c.note('combination',operator=holder,reference=ref,earlier=before,nowWeight=now,
           event='decisive' if first else 'ceased' if ceased else 'power changed',
           decisive=now>=threshold)
    if first:
        # A hold removes weight but leaves a standing grant. Its grantor still
        # needs the crossing notice and the option to withdraw while on hold.
        existing=[v for v in group if v['terms']['scope']==DOMAIN and c.live(v['terms']['end'])]
        inform(c,existing,CROSSING,ref)


def disputed(s,ref):
    # A challenge to a contributing participation follows the related
    # crossing or joint use, without disclosing who raised it or when.
    return any(ref in r.get('expectedNotices',[]) and s['warnings'].get(r.get('participation'))
               for r in s['grants'].values())


def revision(c):
    # The receipt for the presented combination binds the state, including
    # earlier crossings. An intervening reversal cannot restore this occasion.
    return digest([c.book,c.s['activation']['proposal'],
        [[name,v.get('participation'),v.get('withdrawal'),available(c,v),
          bool(c.s['warnings'].get(v.get('participation')))]
         for name,v in sorted(c.s['grants'].items())],
        [e['reference'] for e in c.s['events'] if e['kind']=='combination' and 'reference' in e]])


def marginal(c,v):
    t=v['terms']
    old=combined(c,t['holder'])
    addition=t['weight'] if t['scope'] else None
    total=old['weight']+addition if addition else None
    tips=bool(addition and old['weight']<old['threshold']<=total)
    # This is only an upper bound, even for a suspended contribution. Nobody
    # has agreed to act together. A joint power exists only at the named act.
    remaining=[x['terms'] for x in holding(c) if c.live(x['terms']['end'])]
    possible=bool(addition and sum(x['weight'] for x in remaining)+addition>=old['threshold'])
    joint=possible and any(x['holder']!=t['holder'] for x in remaining)
    critical=possible or c.t['people'][t['person']]['valuation'][t['line']]=='critical'
    if not addition:
        message='Scope undeclared. Combined power cannot be computed.'
    elif tips:
        message='This is the decisive grant for the local collection index. The operator can decide alone.'
    elif old['decisive']:
        message='The operator already has decisive power over the local collection index.'
    else:
        message='This grant alone would leave the operator below the decision threshold.'
    if joint:
        message+=' Other operators could combine contributions only by signing the same decision.'
    return dict(existing=old,delta=addition,after=total,decisive=tips,jointPossible=joint,
        asPresented=v['sealed'],scope=t['scope'],line=t['line'],operator=t['holder'],until=t['end'],
        tier='critical' if critical else 'everyday',message=message,revision=revision(c),
        disputed=any(c.s['warnings'].get(r.get('participation')) for r in holding(c,t['holder'])))


def decide_index(c):
    s=c.s
    ids,index=c.d['ids'],c.d['index']
    need(unique(ids,1) and identifier(index) and index not in s['seats'],'new local index')
    rows=[s['grants'].get(n) for n in ids]
    need(all(rows),'unknown contribution')
    operators={x['terms']['holder'] for x in rows}
    need(c.by in operators,'each actual controller')
    units=sum(v['terms']['weight'] for v in rows)
    hold(all(available(c,r) for r in rows) and units>=c.t['existing']['indexThreshold'],'not decisive')
    if c.op=='review-index':
        c.expect('ids index')
        body=dict(book=c.book,scope=DOMAIN,ids=ids,index=index,revision=revision(c),occasion=c.request,
                  at=c.now,units=units,operators=len(operators))
        s['review'][c.request]=dict(kind='index',who=c.by,body=body)
        c.set('one index decision',decision=body)
        return
    signed=c.d['signatures']
    need(type(signed) is dict and set(signed)==operators-{c.by},'each actual controller')
    if len(operators)>1:
        c.expect('ids index signatures review')
        r=s['review'].get(c.d['review'])
        need(r and r.get('kind')=='index' and r['who']==c.by,'joint decision required')
        body=r['body']
        hold(body['index']==index and body['ids']==ids and body['revision']==revision(c)
             and c.live(body['at']+c.w['review']),'joint decision changed')
        c.fresh_after(body['at'])
        need(all(verifies(signed[o],o,'joint-index',body) for o in signed),'each actual controller')
    else:
        c.expect('ids index signatures')
        c.fresh_after(max(v['joinedAt'] for v in rows))
    fact=dict(at=c.now,ids=ids,by=sorted(operators),act=c.request,units=units,scope=DOMAIN,
              participations=[r['participation'] for r in rows],
              proofs=sorted(digest(p) for p in signed.values()),inherited=True)
    s['seats'][index]=fact
    for actor in sorted(operators):
        c.note('combination',operator=actor,event='exercised',index=index,reference=c.request,
               joint=len(operators)>1,units=units)
    if len(operators)>1:
        inform(c,rows,JOINT,c.request)
    c.set('local index recorded',combination=ids,operators=len(operators),units=units)


@operation('grant-view','participate','withdraw-grant','combination','review-index','exercise-index')
def combination(c):
    s=c.s
    if c.op=='combination':
        c.expect('')
        c.require('agent')
        c.set('declared effect only',asOf=c.now,totals=combined(c,c.by),
              history=[dict({k:v for k,v in x.items() if k not in ('seq','operator')},
                            disputed=disputed(s,x.get('reference')))
                       for x in s['events'] if x['kind']=='combination' and x['operator']==c.by])
        return
    if c.op in ('review-index','exercise-index'):
        c.require('agent')
        decide_index(c)
        return
    v=s['grants'].get(c.d['grant'])
    need(v and v['terms']['person']==c.seat and not v['withdrawn'],'own existing grant only')
    t=v['terms']
    who=t['holder']
    if c.op=='withdraw-grant':
        c.expect('grant')
        before=combined(c,who)
        v.update(withdrawn=True,withdrawal=c.request,withdrawnAt=c.received)
        after=combined(c,who)
        c.action(t['line'],c.op,grant=t['id'])
        c.note('combination',operator=who,event='withdrawn',earlier=before['weight'],
               ceased=before['decisive'] and not after['decisive'])
        observe(c,who)
        c.set('withdrawn prospectively',totals=after,cost=0)
        return
    c.personal()
    need(not v['active'] and c.live(t['end']),'already entered or expired')
    hold(not barred(s,t['line']) and not suspended(s,c.seat),'grant suspended')
    if 'setAsideAt' in v:
        c.fresh_after(v['setAsideAt']+1)
    view=marginal(c,v)
    if c.op=='grant-view':
        c.expect('grant')
        s['review'][c.request]={'who':c.by,'at':c.now,'grant':c.d['grant'],'view':view}
        step=None
        if view['tier']=='critical' and t['scope']:
            from .ceremony import prepare
            data=dict(grant=t['id'],review=c.request,shown=digest(view))
            step=prepare(c,c.seat,'participate',c.request,c.now,data)
        c.set('review the combination',review=c.request,view=view,step=step)
        return
    c.expect('grant review shown')
    shown=s['review'].get(c.d['review'])
    hold(shown and shown.get('who')==c.by and shown.get('grant')==c.d['grant']
        and shown['at']>v.get('setAsideAt',0)
        and shown['view']==view and c.d['shown']==digest(view)
        and c.live(shown['at']+c.w['review']),'combination changed')
    if not t['scope']:
        c.keep('held','undeclared scope, combination not computable')
        return
    c.fresh_after(shown['at'])
    if view['tier']=='critical':
        from .ceremony import consume
        consume(c,c.seat,c.d['review'])
    v.update(active=True,participation=c.request,joinedAt=c.now)
    c.action(t['line'],c.op,grant=t['id'])
    c.note('combination',operator=who,event='participation')
    observe(c,who)
    c.set('existing scope only',decisive=view['decisive'],authorityAdded=False)


def instruction_view(c,row):
    t=row['terms']
    linked=chain(c.s,t['id'])
    blocks=[dict(instruction=r['terms']['id'],why=reasons(c,r)) for r in linked if reasons(c,r)]
    lease=t['lease']
    repetition={}
    span='It stops at the count shown. The ending date moves only under an existing renewal lease.'
    if 'span' in row:
        p=row['petition'] if petition_live(c,row) else None
        grant=row['span']
        repetition=dict(repetition=dict(**grant,used=row['count']-grant['start'],
            pending=row['pending'],remaining=share(row),petition=p['id'] if p else None,
            requested=p['count'] if p else None,answerBy=p['until'] if p else None))
        if any(x['withdrawn'] or c.passed(x['end']) or x['count']>=x['terms']['count']
               or x['used']>=limit(x) for x in linked):
            span='This instruction cannot continue. Its remaining authority has ended.'
        elif grant['closed']:
            span='This span ended. A new span needs the beneficiary’s petition and your fresh yes.'
        else:
            unit=' action.' if grant['count']==1 else ' actions.'
            span='This span covers up to '+str(grant['count'])+unit+' It stops unless renewed.'
    return dict(terms=t,seal=row['sealed'],age=c.now-t['from'],remainingLife=max(0,row['end']-c.now),
        until=row['end'],last=row['last'],dormant=not c.live(row['last']+t['idle']),
        needsConfirmation=idle(c,row),renewals=row['renewals'],withdrawn=row['withdrawn'],
        leaseRemaining=lease['count']-row['renewals'] if lease else None,
        blocks=blocks,exposure=balance(row),history=row['history'],
        sharedUnits=min(balance(x)['remaining'] for x in linked),
        sharedCount=min(share(x) for x in linked),roles=roles(row),**repetition,
        control='Stop the next action',stop=dict(op='withdraw-instruction',instruction=t['id']),
        span=span,
        requirement='Each occurrence also needs fresh personal decisions and room on the line.')


@operation('instruction-status')
def status(c):
    c.expect('instruction')
    r=chain(c.s,c.d['instruction'])[0]
    t=r['terms']
    span=dict(count=t['count'],end=r['end'])
    extra={}
    repeating=bindings(chain(c.s,t['id']))
    if repeating:
        extra['spans']=repeating
    if 'span' in r:
        span.update(count=r['span']['count'],lifetime=t['count'],maximum=t['spanCount'])
    if 'span' in r and c.by==t['recipient']:
        basis=span_basis(c,r)
        opening=digest(['one span',c.request,c.now,basis])
        c.s['review'][opening]=dict(kind='span opening',instruction=t['id'],by=c.by,at=c.now,basis=basis)
        extra['opening']=opening
    else:
        need(c.by==t['operator'],'only the named operator')
    c.set('continuation requires a request',control='Ask again' if not repeating or 'opening' in extra
          else 'Only the beneficiary can ask again',asOf=c.now,mayAct=False,**extra,
          span=span,lapse='It stops unless renewed.',
          requirement='A request cannot replace the person’s decision or extend a limit.')


def grant_view(c,row):
    t=row['terms']
    state=('withdrawn' if row['withdrawn'] else 'expired' if c.passed(t['end']) else
           'scope unknown' if t['scope'] is None else 'not participating' if not row['active'] else
           'live' if available(c,row) else 'held')
    exercised=[dict(index=k,at=f['at'],joint=len(f['by'])>1,units=f['units'],inherited=f['inherited'])
               for k,f in sorted(c.s['seats'].items()) if t['id'] in f['ids']]
    # No issuance date is asserted by an imported delegation.
    return dict(terms=t,seal=row['sealed'],status=state,participation=row.get('participation'),
        since=row.get('joinedAt'),issued=None,remainingLife=max(0,t['end']-c.now),
        withdrawnAt=row.get('withdrawnAt'),exercised=exercised,
        notices=row.get('expectedNotices',[]),withdraw=dict(op='withdraw-grant',grant=t['id']),
        disputed=any(disputed(c.s,ref) for ref in row.get('expectedNotices',[])),
        combination=combined(c,t['holder']) if state in ('live','held') else None)


def line_view(c,line,person):
    from .work import interruption
    s=c.s
    plan=c.plan(line)
    state=s['exposure'][line]
    pending=[key for key,v in s['manifest'].items() if v.get('line')==line and key not in s['done']]
    return dict(paths=plan['paths'],effect=plan['mode'],subject=plan['subject'],condition=plan['condition'],
        roles=dict(mustDecide=True,canStop=True,affected=True),control='Stop the next action',
        stop=dict(op='stop',line=line),myNo=s['no'][line].get(person),held=barred(s,line),
        personalHolds=[ref for ref,p in holds_for(s,line) if p==person],
        interruptionBound=interruption(s,line,person),exposure=state,pending=pending,
        capacity=plan['capacity'],remainingUnits=plan['capacity']-state['used']-state['held'],
        uses=plan['uses'],remainingCount=plan['uses']-state['count']-len(pending),
        required='Every affected person must approve the exact work. A no or hold prevents entry.')


def approval_view(c,act):
    context=act['context']
    a=c.s['asks'][context['ask']]
    entries=[dict(row=k,at=e['at'],kind=e['kind']) for k in a['spent']
             if act['id'] in (e:=c.s['entries'][c.s['done'][k]]).get('authority',[])]
    vote=a['votes'].get(c.seat,{})
    return dict(when=act['at'],until=context['until'],terms=context['basis'],request=a['id'],
        **personal_spans(c.s,a['body'],c.seat),
        instruction=a['body']['instruction'],state=a['state'],entries=entries,
        rows=[dict(id=x['id'],units=x['units'],earliest=x['earliest'],until=x['until'])
              for x in a['body']['batch']],currentVote=vote.get('act')==act['id'] and
              a['state']!='closed' and c.live(context['until']))


def compare_declared(manifest,rows,notices,changes):
    """Compare a dated personal listing with its local commitments, even if a copy is incomplete."""
    missing,conflicts,seen=set(),set(),set()
    if manifest is None:
        missing.add('manifest')
    expected=set(manifest or [])
    for row in rows:
        ref=row['ref']
        if ref in seen or ref not in expected:
            conflicts.add(ref)
        seen.add(ref)
    missing.update(expected-seen)
    if changes is None:
        missing.add('changes')
    due={k for row in rows for k in row.get('notices',[])}
    debt=sorted(due-{n['reference'] for n in notices})
    return dict(missing=sorted(missing),conflicts=sorted(conflicts),missingNotices=debt,
        matchedWithinManifest=bool(expected) and not (missing or conflicts or debt),
        completeOutsideManifest='unproved')


@operation('declared-authority')
def declared(c):
    """Only this holder's local declaration. No query for another holder or for all doors."""
    if c.d:
        c.expect('since')
    person=c.personal()
    s=c.s
    lines=sorted(affected(s,person))
    rows=[]
    expected=[]
    for line in lines:
        ref=line+'/line'
        expected.append(ref)
        rows.append(dict(ref=ref,line=line,kind='line',**line_view(c,line,person)))
    for family,kind,table,render in (
            ('instructions','instruction','instructions',instruction_view),
            ('delegations','grant','grants',grant_view)):
        for name,packet in sorted(c.t['existing'][family].items()):
            t=packet['terms']
            if t['person']!=person:
                continue
            ref=t['line']+'/'+kind+'/'+name
            expected.append(ref)
            r=s[table].get(name)
            if r and r['sealed']==digest(packet):
                rows.append(dict(ref=ref,line=t['line'],kind=kind,**render(c,r)))
    for key,act in sorted(s['authority'].items()):
        if act['owner']==person and act['kind']=='yes':
            ref=act['line']+'/approval/'+key
            expected.append(ref)
            rows.append(dict(ref=ref,line=act['line'],kind='approval',**approval_view(c,act)))
    notices=[dict({k:v for k,v in item.items() if k!='seq'},disputed=disputed(s,item['reference']))
             for item in s['notices'][person]
             if item['kind'] in (CROSSING,JOINT)]
    # Bind each reading to its holder and compare substantive changes, excluding the running clock.
    current={row['ref']:digest({k:v for k,v in row.items() if k not in ('age','remainingLife')})
             for row in rows}
    previous=s['review'].get(c.d.get('since'))
    changes=sorted(current) if 'since' not in c.d else None
    if previous and previous.get('kind')=='declared' and previous['person']==person:
        former=previous['summary']
        changes=sorted(key for key in set(former)|set(current) if former.get(key)!=current.get(key))
    s['review'][c.request]=dict(kind='declared',person=person,summary=current)
    unknown=['This desk cannot discover unlisted or departed doors, or prove coverage outside its declaration.',
             'Local copies share a host. Matching copies can omit the same grant.',
             'The original age of an imported delegation is unknown.',
             'Local placement of a notice cannot prove it was seen.']
    c.set('declared personal authority only',asOf=c.now,checkpoint=c.request,
          mayAct=False,liveFeed=False,rows=rows,manifest=expected,changes=changes,notices=notices,
          check=compare_declared(expected,rows,notices,changes),unknown=unknown,uncovered=c.t['uncovered'])
