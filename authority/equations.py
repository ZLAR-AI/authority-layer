"""Two presentations can share protection and still have two histories.

Only the destination's signed path map equates obligations. A second, much
narrower comparison asks whether two presentations requested exactly the same
write. Neither test assumes two signers are related.
"""
from .codec import digest, identifier
from .kernel import operation, need, hold, notice, protected

DUTY='protect the declared obligation'
DUPLICATE='prevent a repeated use of the same entry'
STANDARD='Compare only the signed destination declaration and the exact receiving marks.'


def identity(body):
    # An occurrence reference and an entrance may change without changing the write.
    # An item id is the receiving mark. Its units, content, recipient and window
    # must agree too. No text search supplies a match.
    parts=[body[k] for k in ('batch','draws','premises','instruction')]
    if 'spans' in body:
        parts.append({'spans':body['spans']})
    if 'carrierBinding' in body:
        parts.append(body['carrierBinding'])
    return digest(parts)


def compare(first,second,purpose):
    together=first['line']==second['line']
    if purpose==DUPLICATE:
        together=together and first['entry']==second['entry']
    return 'together' if together else 'separate'


def capture(c,line,body,seat):
    arrived={'act':c.request,'by':c.by,'at':c.received,'seq':c.seq,'line':line,
         'occurrence':body['occurrence'],'path':body['path'],'ask':None,
         'basis':c.s['activation']['proposal'],'entry':identity(body),
         'rows':[r['id'] for r in body['batch']],'recipients':sorted({r['recipient'] for r in body['batch']}),
         'ticket':seat,'outcome':'waiting'}
    c.s['arrivals'][c.request]=arrived
    return arrived


def writers(s,r):
    first,second=(s['arrivals'][token] for token in r['births'])
    return {first['by'],second['by'],*first['recipients'],*second['recipients']}


def issue(s,first,other,purpose,by,act,now,claim=None):
    line=first['line']
    relation=digest(['equation',first['act'],other['act'],purpose,act])
    assert relation not in s['equations']
    pairs=['occurrence','path','entry','rows','recipients','by','ticket','act']
    record={'id':relation,'left':first['occurrence'],'right':other['occurrence'],
       'births':[first['act'],other['act']],'line':line,'paths':[first['path'],other['path']],
       'basis':s['activation']['proposal'],'maker':by,'at':now,'standard':STANDARD,'purpose':purpose,
       'different':[k for k in pairs if first[k]!=other[k]],
       'shared':[k for k in pairs if first[k]==other[k]],'same':line,
       'status':'claim' if claim else 'declared','objections':[],'history':[],
       'relation':claim or compare(first,other,purpose),'act':act,'operative':claim is None}
    s['equations'][relation]=record
    s['relations'].setdefault(line,[]).append(relation)
    return record


def register(s,act,ask,outcome,now):
    row=s['arrivals'][act]
    line=row['line']
    row.update(ask=ask,outcome=outcome)
    history=s['groups'].setdefault(line,[])
    if history:
        first=s['arrivals'][history[0]['act']]
        issue(s,first,row,DUTY,s['pins']['services'][0],act,now)
        if outcome=='copy':
            issue(s,s['arrivals'][ask],row,DUPLICATE,s['pins']['services'][0],act,now)
    history.append({'ask':ask,'path':row['path'],'occurrence':row['occurrence'],'act':act,
                   'at':row['at'],'basis':row['basis'],'birth':row['seq'],'outcome':outcome})


def equations(s,line):
    return [s['equations'][k] for k in s['relations'].get(line,[])]


def repeat_account(s,line,since=0,signer=None):
    """Distinguish the price of each presentation from its classification.

    An exact copy can have come from somebody else. Only the same presenter's
    later, paid request can count as that presenter's repetition. A challenged
    comparison suspends the attribution and preserves each ticket's own price.
    """
    ordered=sorted((v for v in s['arrivals'].values() if v['line']==line and v['ticket']
                    and (not signer or v['by']==signer)),key=lambda v:v['seq'])
    links={row['births'][1]:row for row in equations(s,line)
           if row['purpose']==DUPLICATE and row['operative']}
    seen={}
    charges=[]
    for v in ordered:
        token=v['act']
        place=s['tickets'][v['ticket']]
        if not place['drawn'] or place['drawn']<since:
            continue
        origin=token
        pending=False
        link=links.get(token)
        if link:
            pending=link['status']=='disputed'
            if link['relation']=='together' or pending:
                origin=link['births'][0]
        prior=seen.setdefault((v['by'],origin),[])
        # An unresolved link can neither prove a repetition nor establish
        # that a later presenter owes a second charge on its strength.
        repeat=bool(prior) and not pending and any(prior)
        held=bool(prior) and not repeat
        charges.append({'act':token,'by':v['by'],'recorded':place['fee'],
            'fromTerms':s['terms']['lines'][line]['fee'],'repeat':repeat,'held':held})
        prior.append(not pending)
    return charges


def derived(s,r):
    line=r['line']
    items=repeat_account(s,line)
    # The initially signed tariff here has no additional grouping surcharge.
    # A withdrawn classification never refunds an unrelated signed request.
    return dict(presentations=len(items),originalUnits=sum(x['recorded'] for x in items),
                recomputedUnits=sum(x['fromTerms'] for x in items),
                repetitionUnits=sum(x['fromTerms'] for x in items if x['repeat']),
                disputedUnits=sum(x['fromTerms'] for x in items if x['held']),
                disputedUses=sum(x['relation']==r['id'] for x in s['controls'][line]['conflicts']),
                otherHoldsContinue=True,extraCharge=0,
                rule='One place for each signed presentation. Repetition is a classification of that same charge.')


def analysis(s,r):
    line=r['line']
    delivered=[x['id'] for x in s['entries'] if x.get('line')==line]
    pending=[k for k,row in s['manifest'].items() if row['line']==line and k not in s['done']]
    approvals=sorted(k for k,row in s['authority'].items() if row['line']==line)
    births=[v['act'] for v in sorted(s['arrivals'].values(),key=lambda v:v['seq']) if v['line']==line]
    attempts=[r['act'] for r in s['actions'] if r.get('kind')=='attempt' and
              r.get('ask') in s['asks'] and s['asks'][r['ask']]['line']==line and 'act' in r]
    others=sorted(x['id'] for x in equations(s,line)
                  if x['id']!=r['id'] and set(x['births']) & set(r['births']))
    first,last=(s['arrivals'][k] for k in r['births'])
    sources={x['by'] for x in (first,last) if x['ticket']}
    spent={k:sum(a['fee'] for a in s['tickets'].values() if a['by']==k and a['drawn']
                    and a['request'] in r['births']) for k in sources}
    unknown=bool(r['status'] in ('claim','disputed','declaration disputed'))
    return {'relation':r['id'],'basis':r['basis'],'occurrences':[a['occurrence'] for a in s['groups'][line]],
          'uses':births+approvals+delivered+pending+attempts,'neighbors':others,'pricing':derived(s,r),
          'distinctProposals':[1,2] if unknown else ([1,1] if r['relation']=='together' else [2,2]),
          'payer':'each presenter for that presenter’s own signed requests','charges':spent,
          'standingStops':len(s['no'][line]),'pastEntries':delivered,'outstanding':pending,
          'future':'later presentations stay in this trace','unseen':'outside activity remains open',
          'effect':'no protection removed'}


def personal_view(s,line):
    rows=s['groups'].get(line,[])
    links=equations(s,line)
    pending=s['controls'][line]['conflicts']
    return dict(rows=rows,relations=links,disputed=[analysis(s,s['equations'][r['relation']])
             for r in pending],purpose='Protection only. Each destination entry is accounted separately.')


@operation('challenge-group','group-record','assert-equation','examine-equation')
def relation(c):
    line=c.d['line']
    c.plan()
    s=c.s
    holder=c.seat in protected(s,line)
    if c.op=='group-record':
        c.expect('line')
        links=equations(s,line)
        if holder:
            c.set('occurrences retained',asOf=c.now,**personal_view(s,line))
        else:
            links=[r for r in links if c.by in writers(s,r)]
            need(links,'no applicable relationship')
            c.set('your equations only',asOf=c.now,relations=[{k:r[k] for k in
                ('id','purpose','at','standard','status','relation','different','shared')} for r in links])
        return
    if c.op=='assert-equation':
        c.expect('line first second proposal')
        a,b=(s['arrivals'].get(c.d[name]) for name in ('first','second'))
        need(a and b and a['line']==b['line']==line and a['act']!=b['act'] and a['ask'] and b['ask']
             and (holder or c.by in (a['by'],b['by'])) and c.d['proposal'] in ('together','separate'),
             'name two known presentations')
        # A disputed interpretation can be filed. It cannot spend, change a
        # price, select a different destination or settle the certified map.
        claim=issue(s,a,b,DUPLICATE,c.by,c.request,c.now,c.d['proposal'])
        c.set('attributed claim only',relation=claim['id'],range=[1,2],effect=False)
        return
    c.expect('line relation')
    r=s['equations'].get(c.d['relation'])
    need(r and r['line']==line and (holder or c.by in writers(s,r)),'named equation')
    conflicts=s['controls'][line]['conflicts']
    if c.op=='challenge-group':
        r['status']='disputed'
        r['objections'].append({'by':c.by,'at':c.received,'act':c.request})
        conflicts.append({'relation':r['id'],'act':c.request})
        trace={**analysis(s,r),'at':c.now,'objection':c.request}
        r['history'].append(trace)
        for who in protected(s,line):
            notice(s,who,'equation held for examination',c.now,line=line,relation=r['id'])
        c.set('relation disputed',trace=trace if holder else {'relation':r['id'],'effect':'held'})
        return
    need(holder and r['status']=='disputed','open challenge and affected holder required')
    if r['purpose']==DUTY:
        # The destination cannot certify its own challenged declaration by
        # reading it again. Keep the conflict until separate evidence exists.
        c.keep('held','destination declaration remains disputed',trace=analysis(s,r))
        return
    expected=compare(*(s['arrivals'][token] for token in r['births']),DUPLICATE)
    original=r['relation']
    before=derived(s,r)
    r.update(status='examined' if original==expected else 'corrected',relation=expected)
    conflicts[:]=[x for x in conflicts if x['relation']!=r['id']]
    now={**analysis(s,r),'at':c.now,'review':c.request,'before':original,'after':expected,
         'underChallenge':before,'priorDecisionReplayed':False,
         'releasedEquationHolds':before['disputedUses'],
         'reason':'The two original entry marks and their exact receiving terms were compared.'}
    r['history'].append(now)
    for person in protected(s,line):
        notice(s,person,'comparison complete',c.now,relation=r['id'],result=r['status'])
    c.set('comparison complete',trace=now,authority=False)


def canaries(line,classify=compare):
    """The same relation must accept a renamed copy and reject each false match."""
    first={'line':line,'entry':'exact','occurrence':'first'}
    probes=[(dict(first,occurrence='renamed'),'together'),
            (dict(first,entry='different'),'separate'),
            (dict(first,line=None),'separate')]
    scores={}
    for expectation,name in [('together','missed'),('separate','falseMatches')]:
        rows=[r for r,want in probes if want==expectation]
        errors=sum(classify(first,x,DUPLICATE)!=expectation for x in rows)
        scores[name]=dict(errors=errors,total=len(rows),rate=[errors,len(rows)])
    return scores


@operation('audit-equations')
def audit(c):
    c.expect('line')
    person=c.holder(active=False)
    line=c.d['line']
    s=c.s
    actual=[r for r in equations(s,line) if r['status'] in ('declared','corrected','examined')]
    discrepancies=[r['id'] for r in actual if
        compare(*(s['arrivals'][token] for token in r['births']),r['purpose'])!=r['relation']]
    scores=canaries(line,compare)
    n=sum(r['total'] for r in scores.values())
    errors=sum(r['errors'] for r in scores.values())
    c.note('service comparison',line=line,reviewer=person,errors=errors+len(discrepancies),
           observations=len(actual),planted=n,scores=scores)
    c.set('classifier audit only',discrepancies=discrepancies,planted=n,errors=errors,
          asOf=c.now,against='service',measuresPeople=False,scores=scores)
