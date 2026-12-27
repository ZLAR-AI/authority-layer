"""The price is one signed, single-use place in a finite local allowance.

The issuer and the owner of an allowance cannot obtain a person's decision by
spending it. Remaining queue positions carry the original signed request.
"""
from .codec import digest, fields, identifier, integer, verifies
from .kernel import need, hold, operation, protected


def price(c,line,request,proof):
    p=c.plan(line)
    need(fields(proof,'by kind body signature') and verifies(proof,p['issuer'],'attention')
         and fields(proof['body'],'book caller request id until'),'unfunded request')
    signed=proof['body']
    need(signed['book']==c.book and signed['caller']==c.by and signed['request']==digest(request)
         and identifier(signed['id']) and integer(signed['until'],1) and c.live(signed['until']),
         'wrong place or request')
    seat=digest([c.book,p['issuer'],signed['id']])
    need(seat not in c.s['tickets'],'spent place')
    c.s['tickets'][seat]={'by':c.by,'line':line,'fee':p['fee'],'at':c.now,'expires':signed['until'],
                          'request':c.request,'proof':digest(proof),'drawn':None}
    return seat


def advance_period(c,line):
    purse=c.s['pressure'][line]
    width=c.w['period']
    if c.passed(purse['period']+width):
        steps=(c.low-c.tol-purse['period'])//width
        purse.update(period=purse['period']+steps*width,charged=0,repeat={})
    return purse


def expire(c,purse):
    for row in purse['waiting']:
        if (row['state']=='waiting' and
            (not c.live(row['until']) or any(not c.live(r['earliest']-c.w['travel']-c.tol)
                                             for r in row['request']['batch']))):
            row['state']='expired'
            c.s['arrivals'][row['act']]['outcome']='expired'


def eligible(purse,p,by):
    return purse['charged']+p['fee']<=p['attention']


def debit(c,purse,p,by,seat):
    ticket=c.s['tickets'][seat]
    need(ticket['by']==by and ticket['drawn'] is None and c.live(ticket['expires']),'unusable place')
    ticket['drawn']=c.now
    purse['repeat'][by]=purse['repeat'].get(by,0)+1
    purse['charged']+=p['fee']


def budget(c,line,body,seat):
    p=c.plan(line)
    purse=advance_period(c,line)
    expire(c,purse)
    prior=any(r['state']=='waiting' and eligible(purse,p,r['by']) for r in purse['waiting'])
    if prior or not eligible(purse,p,c.by):
        purse['waiting'].append({'id':seat,'by':c.by,'at':c.now,'request':body,'act':c.request,
                 'state':'waiting','until':c.s['tickets'][seat]['expires']})
        return False
    debit(c,purse,p,c.by,seat)
    return True


@operation('next-in-line')
def resume_queue(c):
    from .work import admit
    c.expect('line')
    line=c.d['line']
    p=c.plan()
    need(c.by==p['issuer'],'purse operator')
    purse=advance_period(c,line)
    expire(c,purse)
    live=[r for r in purse['waiting'] if r['state']=='waiting']
    if not live:
        c.set('nothing waiting',expired=sum(r['state']=='expired' for r in purse['waiting']))
        return
    queued=next((r for r in live if eligible(purse,p,r['by'])),None)
    if not queued:
        c.keep('held','allowance delay')
        return
    queued['state']='presented'
    debit(c,purse,p,queued['by'],queued['id'])
    admit(c,queued['by'],line,queued['request'],False,queued['act'])


@operation('allowance')
def account(c):
    c.expect('line')
    line=c.d['line']
    plan=c.plan()
    holder=c.seat in protected(c.s,line)
    need(holder or c.role('agent'),'no allowance here')
    purse=advance_period(c,line)
    ledger=[dict(presented=t['at'],by=t['by'],price=t['fee'],deducted=t['drawn'],
                 act=t['request']) for t in c.s['tickets'].values() if t['line']==line
                 and (holder or c.by==t['by'])]
    from .equations import repeat_account
    breakdown=repeat_account(c.s,line,purse['period'],None if holder else c.by)
    # Sort explicitly. Reopening a canonical JSON image reorders its object keys.
    ledger.sort(key=lambda x:(x['presented'],x['act']))
    c.set('attention account',fromMs=purse['period'],period=c.w['period'],
        limit=plan['attention'],debit=plan['fee'],
        grantors=len(protected(c.s,line)) if holder else None,
        withdrawers=len([k for k in protected(c.s,line) if not c.s['people'][k]['absent']]) if holder else None,
        exercisers=len({x['by'] for x in ledger if x['deducted']}) if holder else None,
        repeatCharges=sum(x['repeat'] for x in breakdown),
        repeatChargesHeld=sum(x['held'] for x in breakdown),
        groupingSurcharge=0,
        basis='A single enrolled allowance covers these requests. Each signature is its own act.',
        protected='An objection or a personal decision never spends this allowance.',
        charges=ledger,spent=purse['charged'] if holder else sum(
            x['price'] for x in ledger if x['deducted'] and x['deducted']>=purse['period']))

def outside_place(c,person):
    """Consume a single paid motion using the subject's prior election."""
    rule=c.t['people'][person]['process']['outside']
    proof=c.d.get('ticket')
    need(fields(proof,'by kind body signature') and verifies(proof,rule['issuer'],'motion-place')
         and fields(proof['body'],'book caller request id until units'),'signed motion place required')
    t=proof['body']
    demand={k:v for k,v in c.d.items() if k!='ticket'}
    need(t['book']==c.book and t['caller']==c.by and t['request']==digest([c.op,demand])
         and identifier(t['id']) and integer(t['until'],1) and c.live(t['until'])
         and integer(t['units'],1) and t['units']==rule['fee'],'motion place mismatch')
    origin=c.s['activation']['at']
    width=c.w['period']
    period=origin+max(0,(c.low-c.tol-origin)//width)*width
    ledger=c.s['motionDebits']
    seat=digest([c.book,rule['issuer'],t['id']])
    need(seat not in ledger,'motion place already spent')
    spent=sum(row['units'] for row in ledger.values() if row['person']==person and row['period']==period)
    need(spent+rule['fee']<=rule['allowance'],'outside motion allowance exhausted')
    ledger[seat]={'person':person,'period':period,'at':c.now,'proof':digest(proof),
                  'units':rule['fee'],'act':c.request}
    return seat
