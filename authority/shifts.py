"""Local eligibility after a declared absence and a purpose-limited comparison.

A shift here is the next time the desk may resume ordinary scheduling. The
scheduler still receives only the declared dates. Neither the work nor
scheduling can consult the comparison, which is evidence about the service.
"""
from .codec import digest, fields, identifier, integer, verifies
from .faces import narrow
from .kernel import operation, need, notice


@operation('my-next-slot')
def own_slot(c):
    """Issue a dated copy of one person's date on the availability roster."""
    c.expect('line')
    person=c.holder()
    plan=c.plan()
    absence=c.s['available'].get(person)
    need(person in plan['order'] and absence and c.live(absence['until']),'no personal absence')
    c.fresh_after(absence['at'])
    body=dict(line=c.d['line'],asOf=c.now,declaration=absence['act'],availableFrom=absence['until'])
    c.set('next date on the declared roster',**body)
    expected=narrow(c.op,dict(book=c.book,request=c.request,status=c.status,reason=c.reason,result=c.out),
                    {'at':c.now})
    c.s.setdefault('slotCopies',{})[c.request]=dict(person=person,seq=c.seq,baseline=expected)


def difference(s,line,start):
    """Compare one return date on one line. No refusal identities leave the audit.

    One record per person and declaration. A corrected reading can close a
    discrepancy prospectively, never remove it. Only an actual dated
    reply submitted for comparison supplies an observation. A missing response
    is unknown. This result cannot establish cause or the source of a leak.
    """
    by_person={}
    for row in s.get('slotReviews',[]):
        if row['line']==line and row['expected']==start:
            person=s['slotCopies'][row['issue']]['person']
            if row['declared']!=s['people'][person]['declarations'][-1]['act']:
                continue
            older=by_person.get(person)
            if older and s['slotCopies'][older['issue']]['seq']>s['slotCopies'][row['issue']]['seq']:
                continue
            by_person[person]=row
    sides={'approved':[],'refused':[]}
    for person,row in by_person.items():
        issue=s['slotCopies'][row['issue']]
        original=next((a for a in sorted(s['authority'].values(),key=lambda a:-a['seq'])
                       if a['line']==line and a['kind'] in ('yes','no','stop')
                       and a['owner']==person and a['seq']<issue['seq']),None)
        if original is None or row['reported'] is None:
            continue
        side='approved' if original['kind']=='yes' else 'refused'
        sides[side].append((row,original['id']))
    pairs=0
    discrepancies=0
    sources={}
    for left,act in sides['refused']:
        for right,other in sides['approved']:
            pairs+=1
            if left['reported']==right['reported']:
                continue
            discrepancies+=1
            for row,ref in ((left,act),(right,other)):
                if row['reported']!=row['expected']:
                    sources[row['issue']]=dict(earlierAct=ref,declaration=row['declared'],copy=row['issue'],
                                               review=row['review'],proof=row['proof'])
    return dict(pairs=pairs,differences=discrepancies,sources=list(sources.values()),
                unknown=len(by_person)-sum(map(len,sides.values())))


@operation('check-slot')
def check_slot(c):
    """No caller can ask for a person, a comparison group, its size or a verdict on it."""
    c.expect('reply')
    person=c.personal(active=False)
    s=c.s
    seal=s['pins']['services'][0]
    proof=c.d['reply']
    need(verifies(proof,seal,'caller-reply'),'signed roster reading required')
    b=proof['body']
    need(fields(b,'book request status reason result') and b['book']==c.book and
         identifier(b['request']) and b['status']=='ok','signed roster reading required')
    issue=s.get('slotCopies',{}).get(b['request'])
    need(issue and issue['person']==person,'your roster reading only')
    actual=issue['baseline']
    expected=actual['result']
    reply=b['result']
    key=digest(proof)
    rows=s.setdefault('slotReviews',[])
    prior=next((x for x in rows if x['proof']==key),None)
    line=expected['line']
    when=expected['availableFrom']
    if not prior:
        # A malformed signed output is also a service error. Never accept its
        # words, identity or dates into the roster, even for the supplied line.
        issued=reply.get('availableFrom') if type(reply) is dict else None
        dated=integer(issued,1) and digest(dict(expected,availableFrom=issued))==digest(reply)
        reported=issued if dated and b['reason']==actual['reason'] else None
        matched=digest(actual)==digest(b)
        prior=dict(review=c.request,at=c.now,line=line,proof=key,issue=b['request'],
                   declared=expected['declaration'],expected=when,reported=reported,matched=matched)
        rows.append(prior)
        if not matched:
            notice(s,person,'scheduling discrepancy',c.now,review=c.request,proof=key,
                   against='service',correction=expected)
        result=difference(s,line,when)
        if result['differences']:
            # Correct every affected date against its own declaration, including
            # when both sides moved. Keep the original proof and each answer.
            answer=[dict(issue=item['copy'],availableFrom=when) for item in result['sources']]
            s.setdefault('slotFindings',[]).append(dict(against='service',at=c.now,review=c.request,
                       comparison=result,answer=answer,scope='signed next dates on this desk'))
    c.set('your roster comparison',matched=prior['matched'],review=prior['review'],
          against=None if prior['matched'] else 'service',original=expected,authority=False)
