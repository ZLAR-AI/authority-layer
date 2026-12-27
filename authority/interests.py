"""Interests in one pending consequence, separate from authority over a line."""
from .codec import digest, word
from .kernel import hold, need, notice, operation, protected

GROUNDS=('wrong person','wrong time','wrong moment','outside scope','outside purpose','unsupported','disproportionate')


def active(a):
    return sorted((r for r in a.get('interests',{}).values() if not r['end']),
                  key=lambda r:r['seq'])


def stake(s,a):
    covered=protected(s,a['line'])
    return covered+[r['person'] for r in active(a) if r['person'] not in covered]


def describe(s,a,*,membership=False):
    """No keys, free text, mutable mailbox state or running clock enter a review."""
    if not a.get('interests'):
        return {}
    covered=protected(s,a['line'])
    return dict(nonvoting=len(stake(s,a))-len(covered),required=len(covered),
                changes=[x for x in a['interestEvents'] if not membership or
                         x['kind'] in ('interest added','interest ended')],
                rule='An interest alone grants notice and challenge. Only covered holders decide.')


def check(c,a):
    """The signed admission receipt commits to the exact private notice.

    Confirm the prior recording and the notice in the recipient's own facility.
    No acknowledgment from that person is required or inferred.
    """
    # A review of disputed use cannot adjudicate a challenged attachment.
    # This local arrangement has no authorized warrant determiner. Losing
    # coverage, ending an interest or waiting out a deadline clears no warrant.
    challenged=[c.s['objections'][key] for r in a.get('interests',{}).values()
                for key in r['objections'] if c.s['objections'][key]['interestTarget']=='consequence']
    hold(not challenged,'attachment requires a separate warrant determination')
    for r in active(a):
        proof=c.s['confirmations'].get(r['id'])
        notices=c.s['notices'][r['person']]
        hold(proof and proof['by']==c.s['pins']['services'][2] and proof['act']==r['id']
             # A late confirmation separately installs the ordinary timing hold.
             and proof['recorded']==r['at'] and proof['confirmed']<=c.now+c.tol and r['seq']<c.seq
             and any(n['seq']==r['seq'] and digest(n)==r['notice'] for n in notices),
             'prior interest notice not confirmed')


def announce(c,a,kind):
    """Do not give a nonvoting reader the row name, release reason or remaining capacity."""
    for r in active(a):
        person=r['person']
        if person not in protected(c.s,a['line']):
            notice(c.s,person,'interest outcome',c.now,interest=r['id'],disposition=kind)
            r['outcomes'].append(dict(at=c.now,disposition=kind))
            mark(c,person)


def mark(c,person):
    p=c.s['people'][person]
    p['readAfter']=max(p.get('readAfter',0),c.now)


def change(c,a,r,kind,**fields):
    # An intervening change matters even if the membership later returns to
    # its original value. Retain prior signatures in the authority journal.
    a['revision']+=1
    a['votes']={}
    a['reviewer']={}
    a['accepted']={}
    a.setdefault('interestEvents',[]).append(dict(kind=kind,at=c.now,act=c.request,**fields))
    for p in protected(c.s,a['line']):
        mark(c,p)
        notice(c.s,p,'pending interest changed',c.now,ask=a['id'],change=kind,
               next='Read the changed terms before deciding again.')
    mark(c,r['person'])


def pending(c):
    a=c.s['asks'].get(c.d['ask'])
    need(a and a['state'] in ('asked','review','reserved'),'pending work required')
    return a


@operation('affected-interest')
def declare(c):
    c.expect('ask person evidence')
    a=pending(c)
    line=a['line']
    if c.by!=c.plan(line)['issuer']:
        c.holder(line)
    person=c.d['person']
    need(person in c.t['people'] and person not in stake(c.s,a) and word(c.d['evidence']),
         'an unrepresented enrolled interest is required')
    c.fresh_after(a['at'])
    rows=[x for x in a['body']['batch'] if x['id'] not in a['spent']]
    need(rows,'no pending effect')
    consequence=digest([c.book,a['id'],c.request,rows])
    private=dict(ask=a['id'],interest=c.request,consequence=consequence,
                 effect=c.plan(line)['mode'],pending=len(rows),
                 earliest=min(x['earliest'] for x in rows),until=max(x['until'] for x in rows),
                 rights=['interest-record','interest-dispute','interest-challenge','end-interest'],
                 message='This pending work affects your interest. You may contest its use or consequence. No vote or response is required.')
    notice(c.s,person,'affected interest',c.now,**private)
    hold(c.s['notices'].get(person),'private notice required')
    actual=c.s['notices'][person][-1]
    hold(actual==dict(seq=c.seq,at=c.now,kind='affected interest',**private),
         'private notice required')
    r=dict(id=c.request,person=person,at=c.now,seq=c.seq,by=c.by,
           evidence=digest(c.d['evidence']),notice=digest(actual),consequence=consequence,
           objections=[],outcomes=[],end=None)
    a.setdefault('interests',{})[c.request]=r
    change(c,a,r,'interest added')
    c.set('notice recorded privately',interest=c.request,notice=r['notice'],vote=False,
          coverage=False,authority=False)


@operation('interest-record','interest-dispute','interest-challenge','end-interest')
def own(c):
    challenge=c.op=='interest-challenge'
    c.expect('ask interest consequence grounds' if challenge else 'ask interest')
    s=c.s
    a=s['asks'].get(c.d['ask'])
    who=c.personal(active=c.op in ('end-interest','interest-record'))
    r=a and a.get('interests',{}).get(c.d['interest'])
    need(r and r['person']==who,'own interest only')
    c.fresh_after(r['at'])
    if c.op=='interest-record':
        hold(c.signed>s['people'][who].get('readAfter',0),'sign again to read the current record')
        original=next((n for n in s['notices'][who] if n['seq']==r['seq']
                       and digest(n)==r['notice']),None)
        hold(original,'private notice unavailable')
        items=[dict(act=k,at=s['objections'][k]['at'],kind=s['objections'][k]['interestTarget'],
                    withdrawn=bool(s['objections'][k].get('withdrawal'))) for k in r['objections']]
        c.set('your interest',asOf=c.now,notice=original,changes=items,
              ended=bool(r['end']),outcomes=r['outcomes'],authority=False)
        return
    need(not r['end'],'interest ended')
    pending(c)
    if c.op=='end-interest':
        need(who not in protected(s,a['line']),'coverage cannot be surrendered here')
        r['end']=dict(act=c.request,at=c.now,by=c.by)
        change(c,a,r,'interest ended')
        c.set('your interest ended',authority=False,coverageChanged=False)
        return

    # The affected set has not changed. Neither road can cancel a holder's
    # choice. Reliance now needs its own signed decision on the updated basis.
    kind='consequence' if challenge else 'use'
    if challenge:
        need(c.d['consequence']==r['consequence'] and c.d['grounds'] in GROUNDS,
             'name the consequence and the challenged attachment')
    ground=c.d['grounds'] if challenge else None
    prior=(s['objections'][k] for k in r['objections'])
    need(not any(x['interestTarget']==kind and x['grounds']==ground and not x.get('withdrawal')
                 for x in prior),'already recorded for this interest')
    obj=dict(subject=a['id'],targets=['use'],signed=c.signed,at=c.received,by=c.by,
             owner=who,line=a['line'],timing='on use',seq=c.seq,interestTarget=kind,
             interest=r['id'],consequence=r['consequence'],grounds=ground)
    s['objections'][c.request]=obj
    s['warnings'].setdefault(a['id'],[]).append(c.request)
    r['objections'].append(c.request)
    a['interestEvents'].append(dict(kind=kind+' challenged',at=c.now,act=c.request,grounds=ground))
    a['accepted']={}
    for p in protected(s,a['line']):
        mark(c,p)
        notice(s,p,'pending interest challenged',c.now,ask=a['id'],target=kind,
               next=('The consequence requires its own determination.' if challenge else
                     'Review the dispute before deciding whether to rely on this act.'))
    mark(c,who)
    from .evidence import signal_reliance
    signal_reliance(c,a['id'],obj['targets'],'on use')
    c.set('warrant held' if challenge else 'disputed use',objection=c.request,target=kind,authority=False,
          determination=False,separateWarrantRequired=challenge)
