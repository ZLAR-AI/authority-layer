
"""Purpose-limited local work. The collection admits one explicitly named row at a time.

The complete batch, including all exposure, is checked and reserved together before
any entry. No work unit unlocks the next and no unused allowance resets on silence.
"""
from .codec import (digest, fields, identifier, integer, unique, public, word, verifies, encode, require)
from .kernel import (operation, advance, hold, need, notice, park, fault, invalidate, add_motion,
                     protected)
from .terms import keyset, LEVELS
from .protection import holds_for, suspended, refusal_scope
from . import reserve, interests

REQUEST = 'path occurrence batch draws premises pursuit instruction'
ITEM = 'id recipient text units earliest until'
OPEN = ('asked','review','reserved')


def lookup(c):
    a=c.s['asks'].get(c.d.get('ask'))
    need(a,'unknown work')
    return a


def cost(a):
    return sum(x['units'] for x in a['body']['batch'])


def find_line(t,path):
    return next((k for k,p in t['lines'].items() if path in p['paths']),None)


def people(s,a):
    return reserve.affected_users(s,a)


def interruption(s,line,person):
    return s['terms']['lines'][line]['bound'].get(person,s['terms']['people'][person]['incomingBounds'][line])


def reserve_coverage(s,a):
    return {name:reserve.target(s,name) for name in a['body']['draws']}


def structure(s,a):
    from .terms import burden
    from .carriage import succession
    plan=s['terms']['lines'][a['line']]
    return burden(s['terms'],a['line'],interests.stake(s,a),succession(plan,a),a['body']['draws'],reserve_coverage(s,a))


def level(s,a):
    line=a['line']
    p=s['terms']['lines'][line]
    ledger=s['exposure'][line]
    # Non-personal proposals never raise a tier. Count signed personal proposals once.
    personal={x['id']:cost(x) for x in s['asks'].values()
              if x['line']==line and x['state'] in ('asked','review') and x['own'] and x is not a}
    units=ledger['used']+ledger['held']+sum(personal.values())
    if a['state']!='reserved':
        units+=cost(a)
    from .terms import weigh
    from .carriage import succession
    return weigh(s['terms'],line,units,interests.stake(s,a),s['controls'][line]['floor'],
                 succession(p,a),a['body']['draws'],reserve_coverage(s,a))


def basis(s,a):
    return digest([a['body'],a['revision'],a['line'],interests.stake(s,a),interests.describe(s,a,membership=True),structure(s,a),s['terms']['lines'][a['line']]['carriers'],
                   reserve_coverage(s,a),a['carrier']['objections'],a['conditions'],
                   s['activation']['proposal'],a.get('assignment')])


def cutoffs(s,a):
    w=s['terms']['limits']
    return [{'row':row['id'],'entryNoEarlierThan':row['earliest'],
             'budgetedSignBy':row['earliest']-w['travel']-w['tolerance'],
             'travelMs':w['travel'],'lastPossibleEntry':row['until'],'destination':'admission at this desk',
             'guarantee':'No stop travel time is guaranteed. A received stop before admission governs.'}
            for row in a['body']['batch']]


def pursuit(c,line,body):
    steps=body['pursuit']
    need(keyset(steps,1) and set(steps)<=set(c.t['roles']['agent']),'authorized pursuit list')
    return {k:'open' for k in steps}


def check_body(c,b):
    from .terms import optional
    need(optional(b,REQUEST,'carrierBinding spans') and identifier(b['path']) and identifier(b['occurrence'])
         and type(b['batch']) is list and 0<len(b['batch'])<=32
         and unique(b['premises']) and (b['instruction'] is None or identifier(b['instruction'])),
         'exact request required')
    line=find_line(c.t,b['path'])
    need(line,'outside our declared paths')
    p=c.plan(line)
    if 'spans' in b:
        from .standing import chain, bindings
        need(b['instruction'] and b['spans'] and b['spans']==bindings(chain(c.s,b['instruction'])),
             'exact repetition spans required')
    if 'carrierBinding' in b:
        from .carriage import binding_ok
        need(binding_ok(p,b),'invalid carrier binding')
    reserve.validate_draws(c,line,b['draws'])
    for row in b['batch']:
        need(fields(row,ITEM) and identifier(row['id']) and len(row['id'])<64 and row['recipient'] in p['beneficiaries']
             and word(row['text'],4096) and integer(row['units'],1,p['capacity'])
             and integer(row['earliest'],1) and integer(row['until'],1)
             and row['until'] > row['earliest']+2*c.tol
             and row['until'] <= c.now+c.w['maximum']
             and row['earliest'] > c.high+c.w['travel']+2*c.tol,'unusable or unnamed crossing')
    need(unique([r['id'] for r in b['batch']],1),'one identity per effect')
    return line


def introduction(c,a):
    from .routing import route
    record=route(c,a)
    record['ask']=a['id']
    a['route']=record
    c.s['asks'][a['id']]=a
    reserve.warn(c.s,a,c.now)
    if a['own']:
        c.s['controls'][a['line']]['floor']=level(c.s,a)


def admit(c,by,line,b,own,act):
    from .equations import register, compare, DUPLICATE
    s=c.s
    p=c.plan(line)
    agents=pursuit(c,line,b)
    occurrence=b['occurrence']
    # A source cannot squat on another source's reference. The actual receiving
    # row can enter at most once, even if two uncommitted requests named it.
    earlier=[x for x in s['asks'].values() if x['own']==own and x['line']==line]
    arrived=s['arrivals'][act]
    previous=next((x for x in earlier if compare(s['arrivals'][x['id']],arrived,DUPLICATE)=='together'),None)
    if previous:
        old=previous['id']
        register(s,act,old,'copy',c.now)
        s['echoes'].append({'by':by,'of':old,'at':c.now,'birth':act})
        c.set('received',ask=old,occurrence=occurrence)
        return
    if (any(x['by']==by and x['body']['occurrence']==occurrence for x in earlier)
        or any(row['id'] in s['manifest'] for row in b['batch'])):
        s['arrivals'][act]['outcome']='conflicting reference'
        c.keep('refused','occurrence or entry already bound')
        return
    carrier=p['carriers'][0]
    a={'id':act,'at':c.now,'by':by,'own':own,'line':line,'body':b,'state':'asked',
       'start':protected(s,line),'startedAt':c.seq,'votes':{},'revision':0,'cause':None,'agents':agents,
       'carrier':{'current':carrier,'history':[],'objections':[],'ready':[],'control':[],
                  'next':None,'departure':None,'ack':True,'resumed':True,'draft':None},
       'conditions':[],'reviewer':{},'pauses':{},'traces':[],'spent':[],'initial':None,
       'quietUntil':s['pins']['created'][0],'commitment':None,'accepted':{},'reported':False}
    from .standing import stale_span
    if s['no'][line] or stale_span(s,b):
        # A new ID cannot grow a new pursuit. No one is interrupted.
        reason='concluded by refusal' if s['no'][line] else 'no current span'
        a.update(state='closed',cause=reason,reported=True,closedAt=c.now)
        a['agents']={k:reason for k in agents}
        s['asks'][act]=a
        s['echoes'].append({'by':by,'blocked':act,'line':line,'at':c.now})
    else:
        introduction(c,a)
        # Give the requester a way to name exactly this version before
        # anyone reads it. Keep the private basis inside the receiving desk.
        # A delayed allowance also preserves the original act as its id.
        a['originalBasis']=basis(s,a)
    register(s,act,act,'presented' if a['state']=='asked' else 'closed',c.now)
    c.set('received',ask=act,occurrence=occurrence)


@operation('ask')
def ask(c):
    from .attention import price, budget
    from .equations import capture
    c.expect('request ticket')
    b=c.d['request']
    line=check_body(c,b)
    own=c.seat and c.seat in protected(c.s,line)
    pursuit(c,line,b)
    if own:
        c.personal()
        need(c.d['ticket'] is None,'self initiated')
        capture(c,line,b,None)
    else:
        c.require('agent')
        need(c.by in b['pursuit'],'own ticket')
        seat=price(c,line,b,c.d['ticket'])
        row=capture(c,line,b,seat)
        if not budget(c,line,b,seat):
            if c.s['no'][line]:
                c.s['pressure'][line]['waiting'][-1]['state']='concluded by refusal'
                row['outcome']='concluded by refusal'
            c.keep('held','allowance delay',cost='source',ticket=digest(c.d['ticket']))
            return
    admit(c,c.by,line,b,bool(own),c.request)


def examined(c,a):
    from .evidence import presentation
    for f in a['body']['premises']:
        row=c.s['facts'].get(f)
        need(row and row.get('line')==a['line'],'named basis unavailable')
    return presentation(c.s,a)


def premise_ends(state,a):
    """The dated facts required for both a vote and the destination checks."""
    refs=set(a['body']['premises'])
    for condition in a['conditions']:
        refs.update(condition.get('references',{}).values())
    appointment=(a.get('assignment') or {}).get('premise')
    if appointment:
        refs.add(appointment)
    return [state['facts'][key]['until'] for key in sorted(refs)]


def basis_ok(c,a,voting=False):
    from .evidence import state_digest, warnings, needs_review, qualified
    facts=examined(c,a)
    for ref,b in facts.items():
        hold(c.live(b['until']),'premise expired')
    for condition in a['conditions']:
        for fact in condition.get('references',{}).values():
            f=c.s['facts'][fact]
            hold(not qualified(c.s,fact) and c.live(f['until']),'recheck expired')
    if not voting and needs_review(c.s,a,c.d.get('row')):
        latest=state_digest(c.s,a)
        for seat,vote in a['votes'].items():
            ack=a['accepted'].get(seat,{})
            hold(ack.get('snapshot')==latest and ack.get('vote')==vote['act'],
                 'dispute or retraction requires named reliance')
    if a.get('assignment'):
        hold(not a['assignment']['challenged'],'appointment premise challenged')
        ref=a['assignment'].get('premise')
        if ref:
            hold(not qualified(c.s,ref) and c.live(c.s['facts'][ref]['until']),'appointment evidence changed')


def review_figures(s,a,person):
    """Keep the original offer intact and count only unfinished work at a second review."""
    line=a['line']
    plan=s['terms']['lines'][line]
    ledger=s['exposure'][line]
    limit=interruption(s,line,person)
    available=plan['capacity']-ledger['used']-ledger['held']
    total=cost(a)
    pending=total
    reserved=0
    detail={}
    if a['state']=='reserved':
        # Use this commitment's settlements, not other requests with similar row names.
        status={'pending':[],'fulfilled':[],'released':[]}
        for row in a['body']['batch']:
            key=row['id']
            kind=s['entries'][s['done'][key]]['kind'] if key in a['spent'] else 'pending'
            status[kind].append({'row':key,'units':row['units']})
        pending=sum(item['units'] for item in status['pending'])
        reserved=pending
        detail={'reservation':status}
    # The line already counts reserved units against both capacity and the
    # interruption bound. Entry moves them from held to used without a new debit.
    exposure_elsewhere=ledger['bound']-reserved
    isolated=(pending if limit is None and plan['mode']=='private-pin'
              else min(pending,max(0,(limit or 0)-exposure_elsewhere)))
    figures=dict(allUnits=total,capacityBefore=available,after=available-(pending-reserved),
                 onSilence='no new authority',onIsolation=isolated)
    if detail:
        figures.update(pendingUnits=pending,alreadyReservedUnits=reserved)
    return detail,figures


def show(c,a,person):
    from .evidence import warnings
    from .routing import presentation_basis
    from .carriage import cascade, examiner_notes, succession, kinds
    from .foreground import access_status
    from .terms import shortest
    from .group import label
    s=c.s
    p=c.plan(a['line'])
    tier=level(s,a)
    assigned=p['tiers'][tier]
    inception=s['people'][person]
    grants=s['exposure'][a['line']]
    detail,figures=review_figures(s,a,person)
    return {**label(p),'authority':basis(s,a),'offer':a['body'],'line':a['line'],'tier':tier,
            'secondRequired':assigned['second'],'persons':len(interests.stake(s,a)),'interests':interests.describe(s,a),
            'membership':digest(interests.stake(s,a)),'exposed':len(p['inheritors']),
            'inheritance':{'weighing':structure(s,a),'cascade':cascade(c,a),'carrierOrder':succession(p,a),
                           'substitution':'No substitute is authorized.' if 'carrierBinding' in a['body'] else 'Enrolled order only.','reserveClaims':sorted(a['body']['draws']),
                           'successions':'per separate condition choices','obligation':a['line']},
            'unanimity':'If the work enters, everyone required for this entry agreed.',
            'yourInterruptionLimit':interruption(s,a['line'],person),'priorExposure':grants['bound'],
            'refusalScope':refusal_scope(c.t,a['line']),
            'noGuaranteedStop':True,'windows':cutoffs(s,a),'effect':p['mode'],
            **detail,'results':[dict(trial=i+1,**figures) for i in range(assigned['trials'])],
            'floorMs':shortest(c.w,assigned['second']),
            'yourValuation':c.t['people'][person]['valuation'][a['line']],
            'tierCost':{'exercises':assigned['trials'],'second':assigned['second'],
                        'localStores':3,'separateInstrument':True,'costToPerson':0},
            'selection':presentation_basis(c,person),
            'epoch':inception['epoch'],'reserves':reserve.examine(s,a),
            'priorObjections':kinds(a['carrier']),'accessStatus':access_status(s,person,a['line']),'basisRecord':examined(c,a),
            'disputes':warnings(s,a['id']),
            'lastController':None if a['carrier']['departure'] else a['carrier']['current'],'statedConditions':a['conditions'],'examinerClaims':examiner_notes(s,a),
            'choices':['yes','no','none','leave','wait'],'assignment':a.get('assignment')}


def _through(rows):
    return max((row['until'] for row in rows),default=None)


def try_duration(timing,at,duration_ms):
    """Local arithmetic on a verified review step. No clock read, signature or desk request."""
    require(integer(at,1) and integer(duration_ms,1) and integer(at+duration_ms),'time and duration in milliseconds')
    end=at+duration_ms
    minimum=max(timing['floorMs'],timing['coverThrough']-at)
    if 'reason' in timing:
        reason=timing['reason']
    elif at<timing['firstSignAt']:
        reason='Too early for this review or your chosen maximum.'
    elif at>timing['lastSignAt']:
        reason='Too late to leave time for all pending work under this review.'
    elif duration_ms<timing['floorMs']:
        reason='Shorter than the minimum for this tier.'
    elif end<timing['coverThrough']:
        reason='Your yes would end before the last possible entry.'
    elif duration_ms>timing['maximumMs']:
        reason='Longer than your chosen maximum.'
    else:
        reason=None
    return dict(signAt=at,durationMs=duration_ms,until=end,minimumMs=minimum,
                fitsTiming=reason is None,reason=reason)


def _timing_examples(state,a,view,step):
    """Use the actual review bounds. Only this occasion varies as the person reads again."""
    w=state['terms']['limits']
    rows=view['offer']['batch']
    evidence=premise_ends(state,a)
    limits={r['id']:r['until'] for r in rows}
    if 'reservation' in view:
        remaining={r['row'] for r in view['reservation']['pending']}
        rows=[r for r in rows if r['id'] in remaining]
        # The commitment already exists. A new yes cannot reset its recall
        # or delivery windows. Leave time for even the first pending expiry.
        limits={key:min(limits[key],state['manifest'][key]['expires']) for key in remaining}
        deadline=min(limits.values())
        next_step='entry of the item due first'
    else:
        deadline=min(cut['budgetedSignBy'] for cut in view['windows'])
        next_step='reservation before the recall cutoff'
    # A shorter-lived fact can close the next step. It cannot shrink the
    # coverage promised by a yes, or move any row's agreed opening time.
    deadline=min([deadline,*evidence])
    through=_through(rows)
    tol=w['tolerance']
    # With coincident readings, passed(start) includes start + tolerance.
    # live(end) excludes end - tolerance. The post-vote wait applies to the
    # next step, while the review itself needs to be live only for signing.
    wait=w['calm']+tol if view['secondRequired'] else 0
    first=max(step['earliest'],through-w['maximum'])
    last=min(step['until'],deadline-wait)-tol-1
    timing=dict(simulationOnly=True,floorMs=view['floorMs'],maximumMs=w['maximum'],
                coverThrough=through,firstSignAt=first,lastSignAt=last,
                nextStep=next_step,before=deadline,postVoteWaitMs=wait,toleranceMs=tol,
                assumption='These examples assume the clocks agree and no time is lost in transit or writing. '
                           'Separate confirmation, any required second look, continuing authority and live checks still apply.',
                choice='Your yes must cover the last possible pending entry. It is never extended. You can leave without signing.')
    if first>last:
        timing.update(first=None,last=None,reason='No time remains to cover all pending work under this review.')
    elif any(r['earliest']+2*tol>=min([limits[r['id']],*evidence]) for r in rows):
        # Even with no delay, the earliest passed(open) must still be live(end).
        timing.update(firstSignAt=None,lastSignAt=None,first=None,last=None,
                      reason='A required fact or commitment expires before all pending items can enter.')
    else:
        for label,at in (('first',first),('last',last)):
            minimum=max(view['floorMs'],through-at)
            timing[label]=dict(shortest=try_duration(timing,at,minimum),
                               oneMsLess=try_duration(timing,at,minimum-1))
    return timing


@operation('review-ask')
def review(c):
    c.expect('ask')
    a=lookup(c)
    person=c.personal()
    need(person in people(c.s,a),'outside decision')
    hold(a['state'] in OPEN and not c.s['no'][a['line']],'no open pursuit')
    from .routing import presentation_open
    hold(presentation_open(c,person),'outside the personal presentation window')
    a['premiseViews']=examined(c,a)
    v=show(c,a,person)
    token=c.request
    c.s['review'][token]={'seq':c.seq,'kind':'offer','person':person,'by':c.by,'at':c.now,'id':a['id'],
                          'view':v,'used':False}
    a['traces'].append({'kind':'review','at':c.now,'view':digest(v),'selection':v['selection']})
    from .ceremony import prepare
    step=prepare(c,person,'yes',token,c.now)
    step['timing']=_timing_examples(c.s,a,v,step)
    c.set('your choice',review=token,view=v,step=step)


@operation('second-look')
def second(c):
    c.expect('ask basis')
    c.require('reviewer')
    a=lookup(c)
    need(a['state'] in OPEN and c.d['basis']==basis(c.s,a),'exact act required')
    a['reviewer']={'by':c.by,'at':c.now,'basis':c.d['basis'],'act':c.request}
    c.set('separate review only',granted=False)


def prior_choice(c,a,person):
    r=c.s['review'].get(c.d['review'])
    need(r and r['kind']=='offer' and not r['used'] and r['by']==c.by and r['id']==a['id']
         and r['person']==person,'own review first')
    hold(c.live(r['at']+c.w['review']),'review lapsed')
    c.fresh_after(r['at'])
    v=r['view']
    hold(digest(v)==digest(show(c,a,person)) and c.d['shown']==digest(v),'presentation changed')
    r['used']=True
    return v


@operation('yes')
def yes(c):
    c.expect('ask review shown until')
    a=lookup(c)
    person=c.personal()
    # Only the matching signed proceed may shorten a wait. The clock hook
    # removes expired waits before this decision. A delayed yes does neither.
    hold(person not in a['pauses'],'waiting inside the original recall window')
    v=prior_choice(c,a,person)
    s=c.s
    line=a['line']
    x=c.d['until']
    need(integer(x,1) and x-c.signed>=v['floorMs'] and x-c.signed<=c.w['maximum']
         and c.live(x),'yes too short, expired or too long')
    hold(not s['no'][line] and a['state'] in OPEN and not holds_for(s,line)
         and not s['controls'][line]['claims'],'held')
    hold(not a['carrier'].get('unnamed') and not s['controls'][line]['conditions'],'conditions unresolved')
    if a['state']!='reserved':
        hold(all(c.live(cut['budgetedSignBy']) for cut in v['windows']),'recall budget already spent')
    through=_through(row for row in a['body']['batch'] if row['id'] not in s['done'])
    need(through is not None and x>=through,'your yes must cover the last possible entry')
    basis_ok(c,a,voting=True)
    if v['secondRequired']:
        hold(c.passed(s['review'][c.d['review']]['at']+c.w['calm']),'calm second look required')
    from .ceremony import consume
    consume(c,person,c.d['review'])
    access=v['accessStatus']
    token=c.action(line,'yes',ask=a['id'],until=x,holder=person,basis=v['authority'],
                   conditions=access['condition'],accessStatus=access)
    a.setdefault('presented',{})[token]={'person':person,'at':c.now,'statements':v['basisRecord'],
                                          'view':c.d['shown'],'terms':v['authority']}
    a['votes'][person]={'act':token,'at':c.signed,'received':c.received,'by':c.by,'until':x,
                        'epoch':v['epoch'],'basis':v['authority'],'tier':v['tier'],
                        'shown':c.d['shown'],'reserves':v['reserves'],'membership':v['membership']}
    c.set('signed',act=token,until=x,terms=v['authority'],delivery='unconfirmed')


@operation('reject-set','review-only')
def none(c):
    c.expect('ask review shown')
    a=lookup(c)
    who=c.personal()
    prior_choice(c,a,who)
    if c.op=='reject-set':
        a['conditions'].append({'kind':'set rejected','at':c.now,'act':c.request})
        a['votes']={}
        a['revision']+=1
        retire_one(c,a,'declined the set')
    c.set('review complete',permission=False,record=c.request,decision=c.op=='reject-set')


def per_row(a,k):
    return next((x for x in a['body']['batch'] if x['id']==k),None)


def finish_agents(a,outcome):
    a['agents']={key:outcome for key in a['agents']}
    a['reported']=True


def close_row(c,a,row,kind,why):
    s=c.s
    line=a['line']
    k=row['id']
    ledger=s['exposure'][line]
    consumed=kind=='fulfilled'
    ledger['held']-=row['units']
    if consumed:
        ledger['used']+=row['units']
        ledger['count']+=1
    else:
        ledger['bound']-=row['units']
    reserve.settle(s,a,consumed)
    if a['body']['instruction'] is not None:
        from .standing import settle_use
        settle_use(c,a,row,consumed)
    entry=c.entry(k,kind,ask=a['id'],line=line,
                  decisionSource=basis(s,a) if consumed else None,
                  burdenAtEntry=structure(s,a) if consumed else None,
                  membershipAtEntry=digest(interests.stake(s,a)) if consumed else None,
                  requiredAtEntry=sorted(people(s,a)) if consumed else [],
                  sizeAtEntry=len(interests.stake(s,a)) if consumed else None,
                  controller=c.by if consumed else s['pins']['services'][0],
                  authority=[a['votes'][p]['act'] for p in sorted(a['votes'])] if consumed else [],
                  source=s['manifest'][k]['basis'],why=why,units=row['units'],
                  effect={'recipient':row['recipient'],'content':row['text']} if consumed else None)
    if consumed:
        from .routing import account_for_wait
        account_for_wait(c,a,entry)
    if consumed and c.plan(line)['mode']=='private-pin':
        s['notes'][k]={'person':row['recipient'],'label':row['text'],'state':'pinned','source':k}
    a['spent'].append(k)
    interests.announce(c,a,kind)
    if len(a['spent'])==len(a['body']['batch']):
        a['state']='closed'
        a['closedAt']=c.now
        a['cause']=why
        finish_agents(a,'achieved' if all(s['entries'][s['done'][i]]['kind']=='fulfilled'
                                      for i in a['spent']) else 'concluded')
    for person in people(s,a):
        notice(s,person,'destination entry',c.now,row=k,commitment=s['manifest'][k]['at'],
               disposition=kind,reason=why,wording='The collection recorded this item.' if consumed else
               'This item did not enter the collection. The destination released its reservation.',
               through=c.now,remaining=ledger['held'])
    reserve.warn(s,a,c.now)
    return entry


def retire_one(c,a,why):
    if a['state']=='reserved':
        for row in a['body']['batch']:
            if row['id'] not in c.s['done']:
                close_row(c,a,row,'released',why)
    a['state']='closed'
    a['closedAt']=c.now
    a['cause']=why
    a['votes']={}
    a['revision']+=1
    reserve.warn(c.s,a,c.now)
    finish_agents(a,'concluded by refusal' if why in ('stopped','declined the set') else 'concluded')
    a['traces'].append({'at':c.now,'kind':'retired','reason':why,'confirmed':sorted(a['agents'])})


def retire(c,line,why):
    retired=[]
    for a in c.s['asks'].values():
        if a['line']==line and a['state'] in OPEN:
            if why=='stopped':
                a['closedBy']=c.request
            retire_one(c,a,why)
            retired.append(a['body']['occurrence'])
    for row in c.s['pressure'][line]['waiting']:
        if row['state']=='waiting':
            row['state']='concluded by refusal'
            c.s['arrivals'][row['act']]['outcome']='concluded by refusal'
    if c.plan(line)['mode']=='private-pin':
        for e in list(c.s['entries']):
            ref=e['id']
            if (e['line']==line and ref in c.s['notes'] and c.s['notes'][ref].get('state')=='pinned'):
                key=digest([ref,c.request,'undo'])
                c.due(key,'undo',line=line,source=ref)
                c.s['notes'][ref]['state']='undone'
                c.entry(key,'reversed',line=line,controller=c.by,why='private pin undone',
                        effect={'removed':ref},authority=[c.request])
                notice(c.s,e['effect']['recipient'],'private pin undone',c.now,row=ref,reversal=key)
    return retired


@advance
def lapse(c):
    if not c.s['terms']:
        return
    for a in c.s['asks'].values():
        if a['state']=='reserved':
            for row in a['body']['batch']:
                if row['id'] in c.s['done']:
                    continue
                term=c.s['manifest'][row['id']]
                if not c.clock or c.passed(min(row['until'],term['expires'])):
                    close_row(c,a,row,'released','time failed' if not c.clock else 'expired at receiver')
        elif a['state'] in ('asked','review') and c.passed(min(r['until'] for r in a['body']['batch'])):
            retire_one(c,a,'lapsed')
        elif (a['state'] in ('asked','review') and a['body']['draws']
              and 'lostRecallAt' not in a and
              c.passed(min(w['budgetedSignBy'] for w in cutoffs(c.s,a)))):
            # The work remains inspectable through its own expiry. Once even
            # the earliest clock is past the recall budget, it cannot compete.
            a['lostRecallAt']=c.now
            reserve.warn(c.s,a,c.now)


def authorized(c,a,committing):
    s,line=c.s,a['line']
    plan=c.plan(line)
    controls=s['controls'][line]
    hold(not s['no'][line] and not holds_for(s,line),'refusal or hold')
    hold(not controls.get('uncertainEntry'),'conflicting signed destination evidence')
    hold(not controls['claims'] and not controls['conflicts'] and not controls['conditions']
         and not controls['frozen'] and not controls['stopped'],'unresolved conditions')
    if committing:
        hold(not controls.get('newDependence'),'unclassified reserve')
    else:
        reserve.recheck(c,a)
    hold(c.clock,'time not established')
    basis_ok(c,a)
    expected=people(s,a)
    interests.check(c,a)
    hold(set(a['votes'])==set(expected),'each affected signature required')
    hold(not any(r['ask']==a['id'] and r['held'] for r in s['appeals'].values()),
         'imminent effect under appeal')
    hold(not a['carrier'].get('unnamed'),'unnamed objection still open')
    if not committing:
        for who in expected:
            cap=interruption(s,line,who)
            if cap is not None or plan['mode']=='disclose':
                hold(cap is not None and cap>=s['exposure'][line]['bound'],'missing interruption allowance')
    digest_now=basis(s,a)
    tier=level(s,a)
    for who in expected:
        vote,seat=a['votes'][who],s['people'][who]
        hold(not suspended(s,who) and not seat['absent'],'personal authority unavailable')
        if committing:
            # A changed claim can invalidate both the draw and the wider review.
            # Preserve the reason for the hold without identifying a new claimant.
            hold(vote['reserves']==reserve.examine(s,a),'reserve changed')
        hold(vote['basis']==digest_now and vote['epoch']==seat['epoch']
             and vote['membership']==digest(interests.stake(s,a)) and c.live(vote['until'])
             and LEVELS.index(vote['tier'])>=LEVELS.index(tier),'new review required')
        if plan['tiers'][vote['tier']]['second']:
            second=a['reviewer']
            hold(second and second['basis']==digest_now and c.live(second['at']+c.w['review'])
                 and c.passed(vote['received']+c.w['calm']),'separate participant and calm interval')
    if a['body']['instruction'] is not None:
        from .standing import check_use
        check_use(c,a,committing)
    for pause in a['pauses'].values():
        hold(c.passed(pause['horizon']),'waiting inside the original recall window')
    return digest_now


@operation('commit')
def commit(c):
    c.expect('ask basis')
    a=lookup(c)
    need(a['by']==c.by and a['state']=='asked','only this pending request')
    s,line=c.s,a['line']
    p=c.plan(line)
    digest_now=authorized(c,a,True)
    submitted=c.d['basis']
    if fields(submitted,'original'):
        # A re-review may authorize a changed version. This reference cannot.
        need(submitted['original']==digest(a['body']) and a.get('originalBasis')==digest_now,
             'exact original terms only')
    else:
        need(submitted==digest_now,'exact terms only')
    windows=cutoffs(s,a)
    hold(all(c.live(x['budgetedSignBy']) for x in windows),'no remaining recall budget')
    ledger=s['exposure'][line]
    n=cost(a)
    pending=sum(1 for key,v in s['manifest'].items() if v.get('line')==line and key not in s['done'])
    hold(ledger['held']+ledger['used']+n<=p['capacity'] and
         ledger['count']+pending+len(windows)<=p['uses'],'limit reached')
    # This desk cannot guarantee arrival of a remote or disconnected stop. Bind every
    # irreversible effect to the entire calm limit even when both inboxes are present.
    for person in people(s,a):
        bound=interruption(s,a['line'],person)
        if bound is not None or p['mode']=='disclose':
            hold(bound is not None and ledger['bound']+n<=bound,'no remaining interruption allowance')
    need(all(row['id'] not in s['manifest'] for row in a['body']['batch']),'already promised')
    reserve.reserve(c,a)
    ledger['held']+=n
    ledger['bound']+=n
    a.update(state='reserved',commitment=c.request,initial=digest_now)
    reserve.warn(s,a,c.now)
    expires=min(v['until'] for v in a['votes'].values())
    votes={who:v['act'] for who,v in a['votes'].items()}
    token=c.action(line,'commit',ask=a['id'],votes=votes)
    for row,window in zip(a['body']['batch'],windows,strict=True):
        c.due(row['id'],'note',ask=a['id'],line=line,commitment=token,occurrence=a['body']['occurrence'],
              content=digest(row),basis=digest_now,expires=expires,recall=window,yeses=votes,
              signTimes=sorted(v['at'] for v in a['votes'].values()),units=row['units'])
    c.s['controls'][line]['floor']=level(s,a)
    c.set('reserved',commitment=token,at=c.now,recall=windows,yesExpiry=expires,
          effect='none yet',rows=[row['id'] for row in a['body']['batch']])


@operation('deliver')
def deliver(c):
    c.expect('ask row content')
    a=lookup(c)
    carrier=a['carrier']
    need(c.by==carrier['current'],'only the current carrier')
    row=per_row(a,c.d['row'])
    need(row and c.d['content']==digest(row),'crossing absent or changed')
    key=row['id']
    s=c.s
    need(a['state']=='reserved' and key in s['manifest'] and key not in s['done'],'no live reservation')
    m=s['manifest'][key]
    need(m['ask']==a['id'] and m['content']==digest(row),'not this commitment')
    hold(carrier['ack'] and carrier['resumed'] and not carrier['departure'],'custody alone is insufficient')
    if carrier['history']:
        hold(c.signed>=carrier.get('resumedAt',c.now+1),'new carrier must act after resumption')
    authorized(c,a,False)
    hold(c.signed>=m['at'] and all(c.signed>=v['received'] for v in a['votes'].values()),
         'carry after commitment and current decision')
    hold(c.passed(row['earliest']) and c.live(row['until']) and c.live(m['expires']),
         'outside the approved entry window')
    entry=close_row(c,a,row,'fulfilled','entry at destination')
    a['carrier']['control'].append({'actor':c.by,'at':c.now,'row':key,'event':'entered'})
    c.set('recipient entry',row=key,controller=entry['controller'],kind='automatic'
          if c.by in c.plan(a['line'])['machine'] else 'personal',authorizedBy=entry['authority'],
          agreement=s['activation']['proposal'],committed=m['at'],recall=m['recall'],yesExpiry=m['expires'],effect=c.now)


@operation('release')
def release(c):
    c.expect('ask row')
    a=lookup(c)
    row=per_row(a,c.d['row'])
    need(c.seat in people(c.s,a) and row and a['state']=='reserved'
         and row['id'] not in c.s['done'],'open own row required')
    close_row(c,a,row,'released','permanently withdrawn at destination')
    c.set('release received',row=row['id'],at=c.now,demand='retired')


@operation('read-shelf')
def shelf(c):
    c.expect('row')
    row=c.d['row']
    need(row in c.s['done'],'no local item here')
    entry=c.s['entries'][c.s['done'][row]]
    need(entry['kind']=='fulfilled' and entry['effect']['recipient']==c.by
         and c.plan(entry['line'])['mode']=='disclose','no local item here')
    from .evidence import warnings
    c.set('at this recipient',warnings=warnings(c.s,row),asOf=c.now,row=row,content=entry['effect']['content'],at=entry['at'])


def agreement(s,a,entry):
    """Recompute the historical match from the actual signatures at entry.

    Compare protected sets internally. A partial count would disclose earlier
    choices. Only a completed match can state a count on both sides.
    """
    required=entry['requiredAtEntry']
    acts=[s['authority'].get(k) for k in entry['authority']]
    valid=all(r and r['kind']=='yes' and r['line']==a['line'] and r['seq']<entry['seq']
              and r['context']['ask']==a['id'] and r['context']['basis']==entry['decisionSource']
              and r['context']['holder']==r['owner'] and r['context']['until']>entry['at']
              for r in acts)
    match=bool(required and valid and sorted(r['owner'] for r in acts)==required and
               len(required)==len(set(required)))
    return dict(row=entry['id'],at=entry['at'],size=entry['sizeAtEntry'],basis=entry['membershipAtEntry'],
                approvalBasis=entry['decisionSource'],matching=match if match else None,
                required=len(required),agreed=len(acts) if match else None,
                requiredSet=digest(required),signedSet=digest(required) if match else None,
                actRecord=digest(entry['authority']) if match else None,
                difference='none at this entry' if match else 'open')


@operation('publish-agreement','everyone')
def group(c):
    a=lookup(c)
    need(c.seat in people(c.s,a) or c.by==a['by'],'not your work')
    if c.op=='publish-agreement':
        from .group import petition
        return petition(c,a)
    c.expect('ask')
    # No current vote count, names, or partition of silent seats. The
    # condition for entry permits no omissions for absence or delegation.
    need(c.seat in people(c.s,a),'no partition for the requester')
    start,end=a['start'],interests.stake(c.s,a)
    required=sorted(people(c.s,a))
    history=[agreement(c.s,a,r)
             for row in a['spent'] for r in [c.s['entries'][c.s['done'][row]]] if r['kind']=='fulfilled']
    acts=[a['votes'][p]['act'] for p in sorted(a['votes'])]
    current=(sorted(a['votes'])==required and
             any(row['matching'] and row['actRecord']==digest(acts) for row in history) and
             all(v['basis']==basis(c.s,a) and c.live(v['until']) and
                 v['epoch']==c.s['people'][p]['epoch'] for p,v in a['votes'].items()))
    changes=[r for r in c.s['changes'] if r['line']==a['line'] and r['seq']>a['startedAt']]
    c.set('membership examination',asOf=c.now,history=history,
          started={'at':a['at'],'basis':digest(start),'size':len(start),'requiredSet':digest(sorted(start))},
          arriving={'at':c.now,'basis':digest(end),'size':len(end),'required':len(required),
                    'requiredSet':digest(required)},changes=changes,scope=a['id'],
          absence='Every covered seat remains required. No waiver for absence or silence.',
          difference='none for the recorded entry' if current else 'open',
          matching=True if current else None,interests=interests.describe(c.s,a),
          participation='No partition is reported.',own=a['votes'].get(c.seat))


@operation('affects')
def new_person(c):
    c.expect('line person evidence')
    line=c.d['line']
    p=c.plan()
    who=c.d['person']
    need(c.by==p['issuer'] or c.seat in p['bound'],'present stake')
    need(who in c.t['people'] and who not in p['bound'] and word(c.d['evidence']),'new affected seat')
    control=c.s['controls'][line]
    need(who not in control['extra'],'already known')
    control['extra'].append(who)
    c.s['changes'].append({'line':line,'kind':'additional affected seat','at':c.now,'seq':c.seq,'basis':c.request})
    invalidate(c.s,line,'new affected person')
    reserve.joined(c,line)
    for k in list(p['bound'])+control['extra']:
        notice(c.s,k,'membership changed',c.now,line=line,next='fresh decision required')
    c.set('delivery needs a new review',priorVotes=False)


@operation('preparation')
def prepare(c):
    c.expect('title text')
    c.personal()
    need(word(c.d['title'],120) and word(c.d['text']),'private draft')
    c.s['notes'][c.request]={'person':c.seat,'items':c.d,'status':'private only'}
    c.set('prepared',material=c.request,custodyTransferred=False)


@operation('separate-operation','forward','message-complete')
def no_extension(c):
    if c.op=='forward':
        park('Forward')
    if c.op=='message-complete':
        park('Completion')
    need(False,'every new consequence requires explicit cover')


@operation('pinned')
def pins(c):
    c.expect('line')
    person=c.holder(active=False)
    need(c.plan()['mode']=='private-pin','private pins only')
    labels=[row['label'] for k,row in c.s['notes'].items() if row.get('state')=='pinned'
            and row['person']==person and c.s['manifest'][k]['line']==c.d['line']]
    c.set('current private pins',asOf=c.now,labels=labels)
