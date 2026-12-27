
"""Routing under the person's terms. All request surfaces are pull-only."""
from .codec import MAX_INT, identifier, word, digest, fields, integer, unique, verifies, wall, require
from .kernel import operation, need, hold, park, notice, add_motion, advance
from .work import lookup, people, cutoffs, OPEN


from .screen import StopScreen


def presentation_open(c,person):
    """A voluntary private review still respects the chosen hours and recovery quiet."""
    p=c.s['people'][person]
    slots=c.t['people'][person]['handling']['slots']
    return (not p['loss'] and not p['competing'] and not p['absent']
            and c.s['returns'].get(person,{}).get('state') not in ('open','frozen')
            and (not p['returnAt'] or c.passed(p['returnAt']+c.w['quiet']))
            and (not slots or any(c.passed(x['start']) and c.live(x['end']) for x in slots)))


def presentation_basis(c,person):
    chosen=c.t['people'][person]
    return {'basis':'your own request at this private desk',
            'criteria':chosen['presentation'],'arrangement':c.s['activation']['proposal'],
            'hours':digest(chosen['handling']['slots']),
            'purpose':'Show the complete request when you choose to review it.'}


def select(plan,available,at,position):
    order=plan['order']
    i=position%len(order) if plan['invite']=='rotate' else 0
    ranked=order[i:]+order[:i]
    skips=[{'seat':k,'basis':available[k]['basis'],'until':available[k]['until'],
            'source':available[k]['act']} for k in ranked if k in available and available[k]['until']>at]
    paused={v['seat'] for v in skips}
    return [k for k in ranked if k not in paused],skips


def route(c,a):
    """Dispatch an ordinary request. No plant marker, expected route or prior votes enter selection."""
    s,line=c.s,a['line']
    p=c.plan(line)
    prior=s['routing'][line]
    ordered,skips=select(p,s['available'],c.now,prior['next'])
    record={'at':c.now,'seq':c.seq,'line':line,'rule':p['invite'],
            'position':prior['next'],'ordered':ordered,'skips':skips,
            'selection':'declared availability and enrolled order','ask':a['id']}
    s['routeLedger'].append(record)
    prior['next']+=1
    # Each private index binds the receiving copy to the complete request.
    # The copy establishes local placement only. Nothing reports opening it.
    for seat in ordered:
        s['people'][seat].setdefault('placements',{})[a['id']]={
            'at':c.now,'request':digest(a['body']),'standard':presentation_basis(c,seat)}
    return record


def route_view(plan,row,person):
    """Describe the signed seats by position only. Omit names, other matters and handling."""
    indexes={key:i for i,key in enumerate(plan['order'])}
    return dict(at=row['at'],line=row['line'],rule=row['rule'],ask=row['ask'],
                event=row.get('event','dispatch'),sequence=row['position'],
                positions=[indexes[key] for key in row['ordered']],
                myPosition=row['ordered'].index(person) if person in row['ordered'] else None,
                mySkip=[x['basis'] for x in row['skips'] if x['seat']==person],
                skipped=[dict(position=indexes[x['seat']],basis=x['basis'],until=x['until'],
                              source=x['source']) for x in row['skips']])


def personal_routes(s,person,lo,hi):
    """Private account window. No private review by another seat is observable here."""
    result=[]
    lines=s['terms']['lines']
    own={line for line,p in lines.items() if person in p['bound']}
    for line in sorted(own):
        for table in (s['routeLedger'],s['routing'][line].get('changes',())):
            for row in table:
                if row['line']==line and lo<row['seq']<=hi:
                    result.append((row['seq'],route_view(lines[line],row,person)))
    for key,r in s['review'].items():
        if (r.get('kind')=='offer' and r['person']==person and lo<r.get('seq',0)<=hi):
            a=s['asks'][r['id']]
            result.append((r['seq'],dict(at=r['at'],line=a['line'],ask=r['id'],
                event='personal review',review=key,selection=r['view']['selection'],
                view=digest(r['view']))))
    return [row for _,row in sorted(result,key=lambda pair:pair[0])]


def refresh_routes(c,changed=None):
    """Capture changes in availability without recording which desk was opened."""
    s=c.s
    for sent in s['routeLedger']:
        key=sent['ask']
        a=s['asks'][key]
        if a['state'] not in OPEN:
            continue
        line=a['line']
        plan=c.plan(line)
        if changed is not None and changed not in plan['order']:
            continue
        first=a['route']
        ledger=s['routing'][line]
        current=ledger.get('current',{}).get(key,first)
        if changed is None and not any(x['until']<=c.now for x in current['skips']):
            continue
        order,skips=select(plan,s['available'],c.now,first['position'])
        if order==current['ordered'] and skips==current['skips']:
            continue
        update=dict(first,seq=c.seq,at=c.now,ordered=order,skips=skips,
                    event='declaration' if changed else 'expiry',
                    through=c.seq if changed else c.seq-1)
        ledger.setdefault('changes',[]).append(update)
        ledger.setdefault('current',{})[key]=update


@advance
def refresh_expirations(c):
    if c.s['terms'] and c.clock and c.s['available']:
        refresh_routes(c)


@operation('availability')
def availability(c):
    c.expect('basis until')
    person=c.personal()
    need(c.d['basis'] in ('pause','leave','unreachable','available')
         and integer(c.d['until'],1) and c.live(c.d['until']),'declared availability only')
    c.s['people'][person].setdefault('declarations',[]).append(
        dict(c.d,at=c.now,seq=c.seq,act=c.request))
    if c.d['basis']=='available':
        c.s['available'].pop(person,None)
    else:
        c.s['available'][person]={'basis':c.d['basis'],'until':c.d['until'],'at':c.now,'act':c.request}
    refresh_routes(c,person)
    c.set('current declaration recorded')


@operation('schedule')
def schedule(c):
    c.expect('line')
    c.require('scheduler')
    p=c.plan()
    # No join key or per-member count for a requester holding the second role.
    if c.role('agent'):
        c.set('declared availability only',schedule='ordinary routing',membership='withheld')
        return
    c.set('declared availability only',dates=sorted(v['until'] for k,v in c.s['available'].items()
                                                    if k in p['order'] and c.live(v['until'])))


def routing_error(c,plan,row,position):
    # Reconstruct from the signed declaration histories, independently of the
    # dispatch selector and the mutable current-availability table.
    s=c.s
    order=plan['order']
    seats=order if plan['invite']!='rotate' else [
        order[(position+n)%len(order)] for n in range(len(order))]
    expected,missing=[],[]
    for seat in seats:
        history=s['people'][seat].get('declarations',[])
        last=next((x for x in reversed(history) if x['seq']<=row.get('through',row['seq']-1)),None)
        if last and last['basis']!='available' and last['until']>row['at']:
            missing.append(dict(seat=seat,basis=last['basis'],until=last['until'],source=last['act']))
        else:
            expected.append(seat)
    if (row['rule']!=plan['invite'] or row['ordered']!=expected or row['position']!=position
            or row['skips']!=missing or row['selection']!='declared availability and enrolled order'):
        return 'route or declaration mismatch'


def route_fault(c,plan,row,position):
    issue=routing_error(c,plan,row,position)
    if issue:
        return issue
    s=c.s
    key=row['ask']
    a=s['asks'].get(key)
    if not a or a.get('route')!=row or a['at']!=row['at'] or a['line']!=row['line']:
        return 'dispatch missing or changed'
    for seat in plan['order']:
        copy=s['people'][seat].get('placements',{}).get(key)
        if seat not in row['ordered']:
            if copy:
                return 'copy sent during a declared absence'
            continue
        expected_copy={'at':a['at'],'request':digest(a['body']),
                       'standard':presentation_basis(c,seat)}
        if copy!=expected_copy:
            return 'missing or altered local copy'
    return None


def check_plant(c,item,rows):
    row=rows.get(item['ask'])
    if row is None:
        return 'expected request missing' if c.passed(item['due']) else 'pending'
    s=c.s
    a=s['asks'].get(item['ask'])
    if not a or digest(a['body'])!=item['request']:
        return 'request differs from the expected whole'
    if row['at']>item['due'] or row['seq']<=item['seq']:
        return 'outside the announced interval'
    ticket=s['tickets'].get(s['arrivals'][a['id']]['ticket'])
    if a['own'] or not ticket or ticket['request']!=a['id'] or ticket['drawn']!=row['at']:
        return 'ordinary debit missing'
    if row['ordered']!=item['order']:
        return 'order differs from the prior expectation'
    return 'matched'


@operation('routing-ledger','canary')
def audit_route(c):
    plan=c.plan()
    line=c.d['line']
    who=c.holder()
    hold(c.s['returns'].get(who,{}).get('state') not in ('open','frozen'),'use the limited return copy')
    need(who in plan['bound'],'your own presentations are in your account')
    hold(c.signed>c.s['people'][who].get('readAfter',0),'sign again to read the current record')
    tests=c.s['routing'][line].setdefault('expectations',{}).setdefault(who,{})
    if c.op=='canary' and not fields(c.d,'line'):
        c.expect('line ask request order due')
        d=c.d
        need(all(identifier(d[k]) and len(d[k])==64 for k in ('ask','request'))
             and unique(d['order'],test=lambda seat:seat in plan['order'])
             and integer(d['due'],1) and c.live(d['due'])
             and d['ask'] not in c.s['arrivals'] and d['ask'] not in tests,
             'declare the exact paid check before intake')
        tests[d['ask']]=dict(d,seq=c.seq)
    else:
        c.expect('line')
    rows=[r for r in c.s['routeLedger'] if r['line']==line]
    by_id={r['ask']:r for r in rows}
    faults={}
    for i,row in enumerate(rows):
        issue=route_fault(c,plan,row,i)
        if issue:
            faults[row['ask']]=issue
    for key,a in c.s['asks'].items():
        if a['line']==line and 'route' in a and key not in by_id:
            faults[key]='missing dispatch'
    updates=c.s['routing'][line].get('changes',[])
    most_recent={}
    for change in updates:
        first=by_id.get(change['ask'])
        if (not first or change['seq']<=first['seq'] or change['line']!=line
                or routing_error(c,plan,change,first['position'])):
            faults[change['ask']]='later route or declaration mismatch'
        most_recent[change['ask']]=change
    current=c.s['routing'][line].get('current',{})
    for key in set(most_recent)|set(current):
        if current.get(key)!=most_recent.get(key):
            faults[key]='latest routing history is incomplete'
    plants={key:check_plant(c,tests[key],by_id) for key in sorted(tests)}
    for key,result in plants.items():
        if result not in ('matched','pending'):
            faults[key]=result
        elif key in faults:
            plants[key]=faults[key]
    # The holder can check their own pre-decision presentations against the
    # signed standard and the trace. No one obtains another person's handling.
    mine=[]
    for ref,r in sorted(c.s['review'].items(),key=lambda pair:pair[1].get('seq',0)):
        if r.get('kind')!='offer' or r['person']!=who or r['id'] not in by_id:
            continue
        a=c.s['asks'][r['id']]
        receipt=dict(at=r['at'],review=ref,ask=r['id'],view=digest(r['view']),
                     selection=r['view'].get('selection'))
        mine.append(receipt)
        slots=c.t['people'][who]['handling']['slots']
        if (receipt['selection']!=presentation_basis(c,who) or r['view'].get('offer')!=a['body']
                or (slots and not any(x['start']<=r['at']<x['end'] for x in slots))
                or not any(t['kind']=='review' and t['at']==r['at'] and t['view']==receipt['view']
                           for t in a['traces'])):
            faults[r['id']]='presentation does not match the signed standard'
    c.set('your routing history',asOf=c.now,checks=len(rows),deviations=sorted(faults),
          findings=faults,plants=plants,presentations=mine,
          order=[route_view(plan,r,who) for r in rows],
          changes=[route_view(plan,r,who) for r in updates])


def listed(c,a,person):
    plan=c.plan(a['line'])
    if person not in plan['order']:
        # New affected people and reserve owners retain their independent say.
        return True
    current=c.s['routing'][a['line']].get('current',{}).get(a['id'],a['route'])
    order,skipped=current['ordered'],current['skips']
    if plan['invite']=='all':
        return not skipped and all(presentation_open(c,k) for k in order)
    return person==next((k for k in order if k not in a['votes']),None)


@operation('request-list','defer','my-task')
def requests(c):
    person=c.personal()
    if c.op=='my-task':
        c.expect('task')
        need(identifier(c.d['task']),'task')
        # No read of an ask, a threshold or a queue occurs before the task is available.
        c.s['workLog'].append({'at':c.now,'seq':c.seq,'person':person,'extraSteps':0,
                              'blocks':0,'basis':'unrelated task entered without serving a request'})
        from .foreground import open_task
        c.set('open',**open_task(c.d['task']))
        return
    if c.op=='defer':
        c.expect('until')
        until=c.d['until']
        need(until is None or (integer(until) and (until==0 or c.live(until))),'personal deferral')
        c.s['people'][person]['defer']=MAX_INT if until is None else until
        c.set('resumed' if until==0 else 'set aside',fee=0,permission=False)
        return
    c.expect('')
    p=c.s['people'][person]
    quiet=p.get('defer',0)
    offers=[]
    available=c.s['available'].get(person)
    if (c.passed(quiet) and (not available or c.passed(available['until']))
            and presentation_open(c,person)):
        from .assistance import interval
        for a in sorted(c.s['asks'].values(),key=lambda x:(x['at'],x['id'])):
            if (a['state'] in OPEN and person in people(c.s,a) and person not in a['votes']
                    and listed(c,a,person) and not interval(c,person,a['line'],'pending requests')):
                # The person chose to return. Keep the earlier skip and the reason
                # the original obligation was included again. No verdict is inferred.
                if person not in a['route']['ordered'] and person in c.plan(a['line'])['order']:
                    a.setdefault('requestedAfterSkip',{}).setdefault(person,c.now)
                offers.append(a['id'])
    c.set('your chosen time',asOf=c.now,offers=offers,selection=c.t['people'][person]['presentation'])


@operation('show-work')
def external(c):
    c.expect('ask')
    a=lookup(c)
    need(c.by==a['by'] or c.by in a['agents'],'own work only')
    c.set('work',**work_state(c,a))


def work_state(c,a):
    # A standard clocked answer describes work. The signing metadata on internal
    # journal receipts is not part of the requester-facing envelope.
    rhythm=c.w['notice']
    slot=max(0,(c.now-a['at'])//rhythm)
    outcome='under consideration'
    through=a['at']+slot*rhythm
    if slot:
        entries=[c.s['entries'][c.s['done'][k]] for k in a['spent']]
        present=any(e['kind']=='fulfilled' and e['at']<=through for e in entries)
        reserved=any(item in c.s['manifest'] and c.s['manifest'][item].get('ask')==a['id']
                     and c.s['manifest'][item]['at']<=through
                     and (item not in c.s['done'] or c.s['entries'][c.s['done'][item]]['at']>through)
                     for item in (x['id'] for x in a['body']['batch']))
        # Never report an early private ending. A silent proposal may still
        # reserve after this beat, even after an unsuccessful attempt.
        until=max(row['until'] for row in a['body']['batch'])
        if present:
            outcome='entered'
        elif reserved:
            outcome='reserved'
        elif through>=until and c.passed(until):
            outcome='not taken up'
    from .faces import utc
    next_step=('No outcome to report. Check again at '+utc(through+rhythm)+'.'
               if outcome=='under consideration' else
               'Check for entry at '+utc(through+rhythm)+'.' if outcome=='reserved' else
               'nothing more to do')
    return dict(state=outcome,next=next_step,asOf=through)


@operation('refusal-use','change-stoppers','choose-presentation','authority-list')
def limits(c):
    if c.op=='change-stoppers':
        c.expect('line')
        c.holder()
        park('u-012')
    if c.op=='authority-list':
        park('u-024')
    if c.op=='refusal-use':
        c.expect('line purpose')
        person=c.holder(active=False)
        need(c.d['purpose']=='my account','refusal use prohibited')
        c.set('your own act',act=c.s['no'][c.d['line']].get(person))
        return
    need(False,'no authority to select a presentation by measured state')


def change_key(c,line,token,ref):
    """Compare to a premise from the very work retired by this stop."""
    from .evidence import warnings, linked
    s=c.s
    fact=s['facts'].get(ref)
    if (not fact or fact['line']!=line or not fact['changedFrom']
            or fact['at']<=s['authority'][token]['received']+c.tol or warnings(s,ref)
            or any(s['facts'][k]['retracted'] or not c.live(s['facts'][k]['until'])
                   for k in linked(s,ref))):
        return None
    old=fact['changedFrom']
    if not any(a.get('closedBy')==token and old in a['body']['premises']
               for a in s['asks'].values() if a['line']==line):
        return None
    # Re-signing an identical assertion, changing whitespace, extending the
    # statement's life or using another agent does not make the change new.
    normalize=lambda value:' '.join(value.split())
    now=normalize(fact['text'])
    if now==normalize(s['facts'][old]['text']):
        return None
    return digest([line,fact['by'],old,now])


def next_invitation(c,after):
    start=c.s['activation']['at']
    width=c.w['invitation']
    return start+((after-start)//width+1)*width


@advance
def deliver_changes(c):
    s=c.s
    if not s['terms'] or not c.clock or c.op in ('no','stop','retract','dispute','report-loss'):
        return
    for line,rows in s['invites'].items():
        for row in rows:
            for person,item in row.get('scheduled',{}).items():
                if item['state']!='waiting' or not c.passed(item['due']):
                    continue
                # A later signature on the same standing no has its own receipt.
                # Only a change of the underlying protection can replace this token.
                token=item['stop']
                if (s['no'][line].get(person)!=token
                        or change_key(c,line,token,row['fact'])!=item['change']):
                    item['state']='withdrawn'
                    continue
                holder=s['people'][person]
                off=s['available'].get(person)
                if (not presentation_open(c,person) or not c.passed(holder.get('defer',0))
                        or (off and not c.passed(off['until']))):
                    item['due']=next_invitation(c,c.high+c.tol)
                    continue
                row['notices'][person]=token
                item.update(state='delivered',at=c.now)
                notice(s,person,'a changed fact',c.now,fact=row['fact'],ask=False,
                       due=item['due'],prior=s['facts'][row['fact']]['changedFrom'],
                       stop=token,channel='private',authority=False)


@operation('invite-again')
def invitation(c):
    c.expect('line fact')
    line=c.d['line']
    c.require('agent')
    c.plan()
    s=c.s
    ref=c.d['fact']
    need(ref is None or identifier(ref),'named statement only')
    rows=s['invites'].setdefault(line,[])
    trial={'by':c.by,'at':c.now,'fact':ref,'price':len(rows)+1,'notices':{},'scheduled':{}}
    rows.append(trial)
    for person,token in s['no'][line].items():
        contract=c.t['people'][person]['invitations']
        add_motion(s,person,'attempt after a no',c.now,line=line,count=len(rows),price=trial['price'])
        if contract['kind']!='material' or c.by not in contract['keys']:
            continue
        key=change_key(c,line,token,ref)
        prior=[r['scheduled'][person] for r in rows[:-1] if person in r['scheduled']
               and r['scheduled'][person]['state']!='withdrawn']
        if (not key or len(prior)>=contract['maximum'] or any(x['change']==key for x in prior)
                or (prior and (prior[-1]['state']=='waiting'
                               or not c.passed(prior[-1]['at']+c.w['invitation'])))):
            continue
        trial['scheduled'][person]=dict(stop=token,change=key,state='waiting',
                                      due=next_invitation(c,c.high+c.tol))
    c.set('no invitation sent',price=trial['price'])


@operation('group-reminders')
def reminders(c):
    """A pull-only common bulletin. No choice of recipient, delivery tracking or vote filter."""
    c.expect('ask')
    a=lookup(c)
    who=c.personal()
    need(who in people(c.s,a),'your proceeding only')
    rhythm=c.w['reminder']
    since=max(a['at'],max((v['at'] for v in c.s['changes']
                          if v['line']==a['line'] and v['at']>=a['at']),default=0))
    beats=[]
    if (a['state']=='asked' and presentation_open(c,who)
            and c.passed(c.s['people'][who].get('defer',0))
            and c.passed(c.s['available'].get(who,{}).get('until',0))):
        for index in range(1,3):
            at=since+index*rhythm
            if c.passed(at):
                beats.append(dict(at=at,ask=a['id'],words='The matter awaits the required acts.'))
    c.set('common bulletin',reminders=beats)


@operation('wait-channel','wait','proceed')
def wait(c):
    s=c.s
    a=lookup(c)
    if c.op=='wait-channel':
        c.expect('ask secretHash')
        who=c.personal()
        need(who in a['votes'] and a['state'] in OPEN and identifier(c.d['secretHash'])
             and len(c.d['secretHash'])==64 and c.d['secretHash'] not in s['channels'],'own unused channel')
        s['channels'][c.d['secretHash']]={'ask':a['id'],'person':who,'epoch':s['people'][who]['epoch'],
                                        'used':False,'act':a['votes'][who]['act']}
        c.set('attributable for this wait only')
        return
    if c.op=='proceed':
        c.expect('ask wait')
        who=c.personal()
        p=a['pauses'].get(who)
        need(p and p['id']==c.d['wait'] and c.signed>=p['at'] and c.live(p['horizon'])
             and a['state'] in OPEN and a['votes'].get(who,{}).get('act')==p['vote'],
             'personal wait only')
        a['traces'].append(dict(kind='signed proceed',at=c.now,wait=p['id'],act=c.request))
        notice(s,who,'wait ended by you',c.now,ask=a['id'],wait=p['id'],act=c.request)
        del a['pauses'][who]
        c.set('wait ended',extended=False)
        return
    c.expect('ask secret')
    channel=s['channels'].get(digest(c.d['secret']))
    need(channel and not channel['used'] and channel.get('ask')==a['id'] and word(c.d['secret'],160)
         and len(c.d['secret'])>=32,'unattributed relay')
    who=channel['person']
    need(who in a['votes'] and a['votes'][who]['act']==channel['act'] and
         channel['epoch']==s['people'][who]['epoch'],'retired channel')
    channel['used']=True
    horizons=[x['budgetedSignBy'] for x in cutoffs(s,a) if x['row'] not in s['done']]
    if not horizons or a['state'] not in OPEN or c.received>min(horizons):
        c.keep('refused','outside recall horizon')
        return
    end=min(horizons)
    # Repetition cannot buy time or change whose signature is needed.
    if who in a['pauses']:
        end=min(end,a['pauses'][who]['horizon'])
    a['pauses'][who]={'at':c.received,'horizon':end,'id':c.request,'vote':channel['act']}
    notice(s,who,'wait received',c.now,ask=a['id'],wait=c.request,until=end,
           original=channel['act'],permission=False)
    a['traces'].append({'kind':'wait','id':c.request,'seq':c.seq,'at':c.received,'horizon':end})
    c.set('paused within the same horizon',wait=c.request,until=end,signatureChanged=False)


@advance
def wait_end(c):
    if not c.s['terms']:
        return
    for a in c.s['asks'].values():
        for who,p in list(a['pauses'].items()):
            if not c.passed(p['horizon']) and a['state'] in OPEN:
                continue
            outcome='original horizon reached' if a['state'] in OPEN else 'work retired'
            a['traces'].append(dict(kind=outcome,at=c.now,wait=p['id']))
            notice(c.s,who,'wait concluded',c.now,ask=a['id'],wait=p['id'],outcome=outcome)
            del a['pauses'][who]


def wait_counts(s):
    """Private service review of the whole desk. No caller, grouping or filter."""
    return {'waits':sum(t['kind']=='wait' for a in s['asks'].values() for t in a['traces'])}


_WAIT_METRIC='Local entries completed before the agreed window'


def account_for_wait(c,a,entry):
    """Check an actual entry against the signed earliest time. This cannot release a hold."""
    if entry['kind']!='fulfilled':
        return
    s,row=c.s,entry['id']
    earliest=s['manifest'][row]['recall']['entryNoEarlierThan']
    if entry['at']>=earliest or not c.live(earliest):
        return
    waits={t['id'] for t in a['traces'] if t['kind']=='wait' and t['seq']<entry['seq']}
    if not waits:
        return
    # Count the completed row once, however many signals preceded it. Only
    # the service's observable gain enters the record. Its motive is unknown.
    premise=dict(metric=_WAIT_METRIC,completedEarly=1,entryNoEarlierThan=earliest,
                 observed=entry['at'],latestEstimate=c.high+c.tol)
    event=dict(kind='service breach',breach='raced',against=s['pins']['services'][0],
               row=row,at=entry['at'],seq=entry['seq'],premise=premise)
    a['traces'].append(event)
    for who in people(s,a):
        if any(n['kind']=='wait received' and n['wait'] in waits for n in s['notices'][who]):
            notice(s,who,'service entered early after your wait',c.now,row=row,
                   entryNoEarlierThan=earliest,observed=entry['at'],waived=False)


def compare_wait_pace(waited,silent,row):
    """Private paired replay of one commitment, never an input to a decision.

    Only a crossing before the signed window demonstrates acceleration here.
    Different times within that window can come from the carrier or the host.
    """
    pledge=waited['manifest'].get(row)
    require(pledge and pledge['kind']=='note' and pledge==silent['manifest'].get(row)
            and waited['pins']==silent['pins'],'same local commitment required')
    ask=pledge['ask']
    def observed(s,with_wait):
        require(row in s['done'],'completed entry required')
        entry=s['entries'][s['done'][row]]
        require(entry['kind']=='fulfilled' and entry['id']==row and entry['ask']==ask,
                'completed entry required')
        signals=[t for t in s['asks'][ask]['traces'] if t['kind']=='wait']
        require((any(t['seq']<entry['seq'] for t in signals) if with_wait else not signals),
                'one received wait and one silent comparison required')
        return entry
    actual,control=observed(waited,True),observed(silent,False)
    require(all(actual[k]==control[k] for k in ('authority','controller','decisionSource','effect')),
            'the decision and effect must match')
    window=pledge['recall']
    earliest=window['entryNoEarlierThan']
    require(earliest<=control['at']<window['lastPossibleEntry'],'silent entry outside its window')
    require(actual['at']<window['lastPossibleEntry'],'entry after expiry')
    gain=int(actual['at']<earliest)
    if gain:
        require(any(t['kind']=='service breach' and t['breach']=='raced' and t['row']==row
                    and t['seq']==actual['seq'] and t['premise']['latestEstimate']<earliest
                    for t in waited['asks'][ask]['traces']),'early entry needs a confirmed clock reading')
    return dict(metric=_WAIT_METRIC,entryNoEarlierThan=earliest,observed=actual['at'],
                silent=control['at'],gain=gain,breach='raced' if gain else None,
                against=waited['pins']['services'][0] if gain else None)
