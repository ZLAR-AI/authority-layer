"""What a visitor saw, who shaped the visit and what can be inferred from it."""
from .codec import digest, fields, public, word
from .kernel import add_motion, need, operation
from .record import valid_packet
from .terms import optional


GAP = 'Conditions unavailable. The report describes the encounter only.'
ARRANGED = 'Observed under arranged conditions. Retained as an encounter only.'


def new_record():
    return dict(presentations=[],reliances=[],derivations=[])


def warning_basis(case):
    return digest([case['inquiry'],[digest(p) for p in case['encounters']['presentations']]])


def account(case):
    return dict(case['encounters'],warningBasis=warning_basis(case),
                included=sorted(r['act'] for r in case['good'].values()))


def authorized_check(c,personal=False):
    case=c.s['cases'].get(c.d['check'])
    need(case and ((personal and c.seat==case['person'])
                   or c.by in c.t['people'][case['person']][case['mode']]['voices']),
         'exact examination and standing required')
    return case


def scoped(c):
    from .defect_choice import elected_failure, fresh_examination
    case=authorized_check(c)
    need(elected_failure(c.s,case) is not None and case['inquiry']==c.d['inquiry'],
         'exact examination and standing required')
    fresh_examination(c,case)
    return case


@operation('record-warning')
def warning(c):
    """Deposit an existing presentation. Nothing here sends or repeats it."""
    from .checks import PENDING, exclude
    c.expect('check inquiry presentation')
    # A person or designated voice may preserve a warning while examination
    # is blocked. Only the current inquiry can ever admit an observation.
    case=authorized_check(c,personal=True)
    need(case['state'] in PENDING or case['challenged'],'challenge an answered finding first')
    proof=c.d['presentation']
    need(valid_packet(proof,c.book) and proof['by'] in c.t['roles']['agent'],
         'signed agent presentation required')
    body=proof['body']
    data=body['data']
    # The warning still describes the visit after a late choice changes the inquiry.
    # Accept a filing for the original presentation or the current inquiry.
    issued=[case['inquiry'],*case.get('olderInquiries',[])]
    if 'priorInquiry' in case:
        issued.append(case['priorInquiry'])
    need(body['op']=='encounter-warning' and fields(data,'check inquiry person words')
         and data['check']==case['id'] and data['inquiry'] in issued
         and c.d['inquiry'] in (case['inquiry'],data['inquiry'])
         and data['person']==case['person'] and word(data['words'])
         and case['at']<=body['at']<=c.received+c.tol,'warning for this visit required')
    saved=case['encounters']['presentations']
    need(proof not in saved,'presentation already recorded')
    saved.append(proof)
    case['warningFiled']=c.now
    exclude(c,case,'signed warning before the visit')
    add_motion(c.s,case['person'],'signed warning on record',c.now,check=case['id'],
               warning=digest(proof),presentedBy=proof['by'])
    c.set('presentation retained',warning=digest(proof),deliveryEstablished=False)


def assessment(c,case):
    p=c.d.get('provenance')
    if (not optional(p,'arrangedBy told expectation warnedBy design observed','expectedBy fresh')
            or not public(p['arrangedBy']) or not public(p['warnedBy'])
            or ('expectedBy' in p and not public(p['expectedBy']))
            or not word(p['told']) or not word(p['expectation']) or type(p['design']) is not bool):
        return GAP
    if p['observed']!='direct':
        return 'direct observation required'
    # A denial of intent does not remove a declared interest. The optional
    # briefing source identifies a separate party who primed the observer.
    sources={p['arrangedBy'],p['warnedBy'],c.by}
    if 'expectedBy' in p:
        sources.add(p['expectedBy'])
    terms=c.t['people'][case['person']]
    eligible=set(c.t['roles']['attester'])-set(c.t['roles']['agent'])
    eligible.difference_update(terms[mode]['successor'] for mode in ('death','incapacity'))
    if p['design'] or not sources<=eligible:
        return ARRANGED
    if case['encounters']['presentations'] or 'fresh' in p:
        fresh=p.get('fresh')
        if not (fields(fresh,'warningBasis unprimed discount') and fresh['unprimed'] is True
                and fresh['warningBasis']==warning_basis(case) and word(fresh['discount'])
                and c.signed>case.get('warningFiled',0)):
            return ARRANGED
    if any(r.get('use')==ARRANGED and c.signed<=r['at'] for r in case['answers']):
        return 'new observation required after the arranged encounter'
    return None


def admit(c,case,row):
    """Only the property basis enters case.good. Preserve the signed report either way."""
    from .checks import exclude, record_bad
    status=assessment(c,case)
    if not status:
        if case['encounters']['presentations']:
            row['consideredWarnings']=[digest(p) for p in case['encounters']['presentations']]
        return True
    if status!=ARRANGED:
        record_bad(c,case,status)
        if status==GAP:
            case['answers'][-1].update(row,use=status,struckUse='property and corroboration')
        return False
    exclude(c,case,'encounter conditions changed')
    row.update(use=status,struck=True,struckUse='property and corroboration')
    case['answers'].append(row)
    case['excluded'].append(dict(act=c.request,reason=status,at=c.now,byAct=c.request))
    if row['provenance']['design']:
        # Keep the recorded cost of examining the defect. Attribute the
        # design as reported, without discrediting the observer or deciding intent.
        row.update(why=status,reported=row['provenance'])
        case['serviceCost']+=1
        add_motion(c.s,case['person'],'arrangement reported',c.now,check=case['id'],
                   reportedArranger=row['provenance']['arrangedBy'],report=c.request)
        c.keep('held',status,waiting=True,verdict=False,cost='author and case')
        return False
    # Count the existence of the visits once, even if the people who saw them
    # signed independently. This cannot satisfy even a one-report property test.
    observed=sum(r.get('use')==ARRANGED for r in case['answers'])
    c.keep('held',status,observations=observed,weight=int(not case['challenged']),
           weightBasis='existence only',propertyWeight=0,waiting=True,verdict=False)
    return False


@operation('rely-on-encounter')
def reliance(c):
    c.expect('check inquiry report name risk')
    case=scoped(c)
    d=c.d
    need(word(d['name'],120) and d['risk']==GAP and any(
        r['act']==d['report'] and r.get('use')==GAP for r in case['answers']),
        'name the reliance and the missing conditions')
    item=dict(act=c.request,at=c.now,by=c.by,name=d['name'],report=d['report'],
              risk=GAP,propertyWeight=0)
    case['encounters']['reliances'].append(item)
    c.set('encounter only',reliance=item)


@operation('review-arrangement')
def review(c):
    """An existing examiner must identify the warning and each affected report."""
    from .checks import active_case, after_return, weigh
    c.expect('check inquiry warning reports designed reason')
    case=scoped(c)
    d=c.d
    record=case['encounters']
    proof=next((p for p in record['presentations'] if digest(p)==d['warning']),None)
    need(proof and proof['by']!=c.by and d['designed'] is True and word(d['reason'])
         and not any(r['warning']==d['warning'] for r in record['derivations']),
         'unexamined warning and a reason required')
    affected=[r['act'] for r in case['answers'] if 'decision' in r and
              r.get('use')!=GAP and r['at']>=proof['body']['at']
              and d['warning'] not in r.get('consideredWarnings',[])]
    need(affected and d['reports']==affected,'name all affected reports in order')
    f=c.s['findings'].get(case['finding'])
    need(not f or (case['challenged'] and not f['weight']),'challenge an answered finding first')
    prior=f['included'] if f else account(case)['included']
    excluded={x['act'] for x in case['excluded']}
    for act in affected:
        if act not in excluded:
            case['excluded'].append(dict(act=act,reason='manufacture of evidence',byAct=c.request,at=c.now))
    for key,r in list(case['good'].items()):
        if r['act'] in affected:
            del case['good'][key]
    # Recompute the original basis minus the affected visits. Keep this
    # separate from current standing. The review cannot restore a suspended use.
    left=[r for r in case['answers'] if r['act'] in prior and r['act'] not in affected]
    decision,reason=weigh(c,case,left)
    result=dict(act=c.request,at=c.now,examinedBy=c.by,warning=d['warning'],
                attributedTo=proof['by'],conduct='manufacture of evidence',reason=d['reason'],
                reports=affected,previous=case['finding'],before=prior,
                included=sorted(r['act'] for r in left),finding=decision,outcomeReason=reason,
                propertyWeight=int(bool(decision) and not case['challenged']))
    record['derivations'].append(result)
    if f and set(prior).intersection(affected):
        f['rederived']=result
        person=c.s['people'][case['person']]
        if (after_return(person,f,c.tol) and not f.get('supersededBy')
                and not active_case(c.s,case['person'],case['mode'])):
            case.update(state='open',closedAt=None,finding=None)
    add_motion(c.s,case['person'],'arrangement examined',c.now,check=case['id'],review=c.request)
    c.set('arranged evidence excluded',derivation=result,transfer=False)
