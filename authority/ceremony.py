"""Separately enrolled instruments. No inference that a signer was free.

An exit never needs the second instrument. One actor chooses the exact act.
Another instrument may confirm that occasion only. It cannot sign the choice.
"""
from .codec import fields, digest, public, require
from .kernel import operation, need, hold
from .record import valid_packet

CRITICAL=('confirm-setup','recover','own-return','clear','reopen','handover','participate',
          'yes-span','complete-failure-choice')
PURPOSES=CRITICAL+('yes',)


def verify_election(t):
    party=set(t['people'])
    for person in t['people'].values():
        party.update(person[m]['successor'] for m in ('death','incapacity') if person[m]['successor'])
    protection=t['safety']
    require(type(protection) is dict and set(protection)==party,'separate safety choices')
    # Every enrolled reviewer can give a second look on work. Check the
    # entire set, including reviewers who sign no setup ceremony.
    used=party|{key for role,keys in t['roles'].items() if role!='reviewer' for key in keys}
    for line in t['lines'].values():
        used.update(line['beneficiaries'])
    for p in t['people'].values():
        used.update({p['signal'],p['device'],*p['help']['candidates']})
    reviewers=set(t['roles']['reviewer'])
    require(not reviewers.intersection(used),'separate reviewer required')
    used.update(reviewers)
    for v in protection.values():
        require(fields(v,'confirm exit witness') and v['witness'] in reviewers,
                'specific critical witness')
        for name in ('confirm','exit'):
            require(public(v[name]) and v[name] not in used,'separate personal instrument required')
            used.add(v[name])


def reference(seat,purpose,trigger,data):
    """This public description grants no independent right to propose or sign."""
    return {'holder':seat,'purpose':purpose,'occasion':trigger,'terms':digest(data)}


def fingerprint(value):
    return type(value) is str and len(value)==64 and all(ch in '0123456789abcdef' for ch in value)


def early_key(c,who,trigger):
    return digest([c.book,digest(c.t),who,trigger])


def prepare(c,who,purpose,trigger,when,exact=None):
    """Open a single opportunity after the live presentation."""
    need(trigger not in c.s['ceremonies'] and purpose in PURPOSES,'occasion unavailable')
    # The opening packet is the occasion. A received exit can precede
    # that packet. Refusal rolls back the proposed stage in the same write.
    hold(early_key(c,who,trigger) not in c.s.get('earlyExits',{}),'inactive choice')
    c.s['ceremonies'][trigger]={'purpose':purpose,'who':who,'since':when,'state':'waiting',
            'choice':digest(exact) if exact is not None else None,'evidence':None,'signed':None,
            'expires':when+c.w['review'],'arrangement':digest(c.t)}
    return {'occasion':trigger,'kind':purpose,'earliest':when+c.w['calm']+c.tol,
            'until':when+c.w['review'],'tier':'critical' if purpose in CRITICAL else 'as shown',
            'confirmation':'Your separate instrument can confirm only this choice. You can still leave.'}


def schedule(c,key,choice):
    row=c.s['ceremonies'].get(key)
    need(row and row['arrangement']==digest(c.t),'exact live review')
    need(row['state']=='waiting' and (row['choice'] is None or row['choice']==choice),'inactive choice')
    start=row['since']+c.w['calm']
    hold(c.passed(start) and c.live(row['expires']),'outside private decision time')
    c.fresh_after(start+c.tol)
    return row


@operation('confirm-choice')
def confirm(c):
    c.expect('occasion purpose holder terms witness')
    v=c.d
    actor=c.t['safety'].get(v['holder'])
    need(actor and actor['confirm']==c.by and v['purpose'] in PURPOSES
         and fingerprint(v['terms']),'separately chosen confirmation only')
    token=v['occasion']
    row=schedule(c,token,v['terms'])
    need(row['purpose']==v['purpose'] and row['who']==v['holder'],'different occasion')
    if row['purpose']=='confirm-setup':
        plan=c.s['plan']
        need(plan and plan['choices'].get(row['who'],{}).get('id')==token,'election has ended')
        hold(c.live(c.t['enrollmentEnds']),'election ended')
    if row['purpose']=='complete-failure-choice':
        from .defect_choice import available
        available(c,row['who'],row['epoch'])
    earliest_signature=c.signed
    if row['purpose'] in CRITICAL:
        witness=v['witness']
        label={k:v[k] for k in ('occasion','purpose','holder','terms')}
        need(valid_packet(witness,c.book) and witness['by']==actor['witness'] and
            witness['body']['op']=='critical-presence' and witness['body']['data']==label,
            'critical witness must name the same occasion')
        stamp=witness['body']['at']
        hold(stamp>=row['since']+c.w['calm']+c.tol and stamp<=min(c.now,c.received,c.signed)+c.tol and
             c.live(stamp+c.w['fresh']),'witness outside the private interval')
        earliest_signature=min(stamp,c.signed)
    else:
        need(v['witness'] is None,'use the enrolled work review')
    row.update(state='confirmed',choice=v['terms'],evidence=c.request,confirmed=c.now,
               validUntil=earliest_signature+c.w['fresh'])
    c.set('occasion only',permission=False)


def consume(c,who,key):
    row=c.s['ceremonies'].get(key)
    need(row and row['purpose']==c.op and row['who']==who and row['arrangement']==digest(c.t),
         'current occasion required')
    hold(row['state']=='confirmed' and row['choice']==digest(c.d) and c.live(row['expires'])
         and c.live(row['validUntil']),'separate, exact, live confirmation required')
    c.fresh_after(row['confirmed'])
    row.update(state='used',signed=c.request)


@operation('private-exit')
def leave(c):
    c.expect('occasion')
    token=c.d['occasion']
    row=c.s['ceremonies'].get(token)
    if row is None:
        # Index only a digest, and only against this instrument's own
        # holder. Receipt does not establish that a stage exists or will.
        who=next((k for k,v in c.t.get('safety',{}).items() if v['exit']==c.by),None)
        need(who and fingerprint(token),'your own exit only')
        key=early_key(c,who,token)
        early=c.s.setdefault('earlyExits',{})
        need(key not in early,'already received')
        early[key]={'who':who,'occasion':token,'exit':c.request,'at':c.received}
        c.set('received',permission=False)
        return
    need(row['arrangement']==digest(c.t) and
         c.t.get('safety',{}).get(row['who'],{}).get('exit')==c.by,'your own exit only')
    need(row['state'] in ('waiting','confirmed','used'),'no active occasion')
    who=row['who']
    if row['purpose']=='confirm-setup':
        p=c.s['plan']
        need(p and p['choices'].get(who,{}).get('id')==token,'election has ended')
        c.s['canceled'].append(p['id'])
        c.s['plan']=None
    elif row['purpose']=='yes-span':
        from .standing import exit_span
        exit_span(c,token,row)
    elif row['purpose']=='yes' and row['state']=='used':
        s=c.s
        a=s['asks'][s['review'][token]['id']]
        # A changed vote cannot hide the original authority still in flight.
        pending=any(key not in s['done'] and entry.get('ask')==a['id']
                    and entry.get('yeses',{}).get(who)==row['signed']
                    for key,entry in s['manifest'].items())
        if a['state']=='closed' or not (pending or a['votes'].get(who,{}).get('act')==row['signed']):
            need('lateExit' not in row,'already received')
            row['lateExit']=c.request
            c.set('received',permission=False)
            return
        from .work import retire_one
        retire_one(c,a,'private withdrawal')
    else:
        need(row['state']!='used','already acted')
    row.update(state='canceled',exit=c.request)
    c.set('received',permission=False)
