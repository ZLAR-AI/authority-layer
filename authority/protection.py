
"""Personal stops, seed continuity, clearing and narrow custody."""

from .codec import (require, fields, integer, word, encode, digest, public, verifies, Key,
                    vault_save, vault_open, checked, sync_dir)
from .kernel import (need, hold, operation, notice,
                     fault, invalidate)
from .record import receipt_ok, valid_packet
from .terms import CLEARING, LOCAL


def affected(s,person):
    return [k for k,v in s['terms']['lines'].items() if person in v['bound']
            or person in s['controls'][k]['extra']]


def retire_stage(s,token,status):
    row=s['staged'][token]
    if row['status']=='waiting':
        row['status']=status
        choice=s['ceremonies'][token]
        if choice['state'] in ('waiting','confirmed'):
            choice['state']=status


def retire_recovery(s,person):
    choice=s['ceremonies'].get(s['replacements'].get(person))
    if choice and choice['state'] in ('waiting','confirmed'):
        choice['state']='retired'


def dirty(s,person,why):
    s['people'][person]['epoch']+=1
    for line in affected(s,person):
        invalidate(s,line,why)
    retire_recovery(s,person)
    for token,row in s['staged'].items():
        if row['person']==person:
            retire_stage(s,token,'retired')


def suspended(s,person):
    p=s['people'][person]
    return any(p[x] for x in ('loss','competing','uncertain','withdrawn'))


def attributed(c,target,power):
    s,t=c.s,c.t
    need(public(target) and target in s['people'],'unavailable')
    p=s['people'][target]
    if c.seat==target:
        c.personal()
        if power=='clear':
            need(t['people'][target]['clearing'],'separate clearing power absent')
        return
    mode=p['absent']
    need(mode in ('death','incapacity'),'unavailable')
    terms=t['people'][target][mode]
    need(terms['successor']==c.by and terms[power],'unavailable')
    from .checks import basis_history, present_basis
    from .defect_choice import elected_failure
    case=s['cases'][s['findings'][p['finding']]['check']]
    if (suspended(s,target) or p['processing']!='active' or not c.live(p['until'])
            or elected_failure(s,case) is None):
        hold(False,'succession suspended',basisHistory=basis_history(s,p['finding']))
    return present_basis(c,p['finding'])


def holds_for(s,line):
    return [(failure,person) for failure,v in s['failures'].items() if v['line']==line
            for person in v['protects'] if person not in v['decisions']]


def disposition(s,line):
    return {'stopped':bool(s['no'][line]),'remainingHolds':len(holds_for(s,line))}


SIGNING_ORDER={
    'earlier':'The time on your signature is before entry.',
    'later':'The item entered before you signed this stop, according to the recorded times.',
    'same interval':'The times are too close to tell whether you signed before entry.',
    'uncertain':'The clock readings cannot establish whether you signed before entry.',
}


def entry_use(s,row):
    """A holder sees the quantities used by this entry, without the recipient's content."""
    from .reserve import cost
    if row['kind']!='note':
        return {}
    ask=s['asks'][row['ask']]
    return {'units':row['units'],
            'reserveUse':{name:cost(s,ask,name) for name in sorted(ask['body']['draws'])}}


def chronology(s,line,signed,tol,received=None):
    result=[]
    for k,row in s['manifest'].items():
        if row.get('line')!=line:
            continue
        e=s['entries'][s['done'][k]] if k in s['done'] else None
        if e and e['kind']=='fulfilled':
            when=e['at']
            # A later recovery cannot restore the time between entry and a clock failure.
            comparable=(s['clock'] and (s['failureAt'] or 0)<e['seq'] and
                        (received is None or (max(signed,when)<=received+tol
                                              and received<=s['times'][0]+tol)))
            rel=('uncertain' if not comparable else 'earlier' if signed+tol<when else
                 'later' if signed>when+tol else 'same interval')
            result.append({'row':k,'committed':row['at'],'completed':when,'stopSigned':signed,
                           'stopComparedToEntry':rel,'inFlightAtEntry':False if rel=='later' else None,
                           'transmissionEstablished':False,**entry_use(s,row),
                           'timingBasis':SIGNING_ORDER[rel]+' Dispatch is unobserved.',
                           'yeses':row.get('signTimes',[])})
    return result


def latest_stop(s,line,person):
    # The first act still explains why work ended. A later signed no must
    # nevertheless invalidate any review of the earlier refusal.
    first=s['no'][line].get(person)
    return s.get('latestNo',{}).get(line,{}).get(person,first) if first else None


def refusal_scope(terms,line):
    paths=list(terms['lines'][line]['paths'])
    omit=list(terms['uncovered'])+[path for n in sorted(terms['lines'])
                                  if n!=line for path in terms['lines'][n]['paths']]
    wording='This no covers '+', '.join(paths)+'. '
    wording+=('It does not cover '+', '.join(omit)+'.' if omit else 'Other destinations are outside this desk.')
    return {'line':line,'covered':paths,'outside':omit,'wording':wording,
            'effect':'This applies to all pending work on this line and keeps new work on hold. '
                     'An item already disclosed stays disclosed.'}


@operation('no','stop')
def end(c):
    c.expect('line')
    s,line=c.s,c.d['line']
    p=c.plan()
    person=c.personal(active=False)
    need(person in p['bound'] or person in s['controls'][line]['extra'],'outside this undertaking')
    first=person not in s['no'][line]
    token=c.action(line,c.op,newEffect=first,repeatCost=int(not first))
    s.setdefault('latestNo',{}).setdefault(line,{})[person]=token
    if first:
        s['no'][line][person]=token
        # A new stop still interrupts an outstanding critical replacement.
        # Repeating a standing refusal cannot keep restarting recovery.
        for guard in s['ceremonies'].values():
            if (guard['who']==person and guard['purpose'] in ('recover','own-return')
                    and guard['state'] in ('confirmed','waiting')):
                guard['state']='stopped'
        invalidate(s,line,'stopped')
    for key,row in s['staged'].items():
        if row['line']==line and row['kind']=='reopen' and row['person']==person:
            retire_stage(s,key,'retired')
    prior=chronology(s,line,c.signed,c.tol,c.received)
    s['chronology'].append({'act':token,'event':'stop','seen':c.received,'entries':prior})
    closed=[]
    if first:
        from .reserve import missed
        from .work import retire
        for instr in s['instructions'].values():
            if instr['line']==line:
                instr['stale']=True
                instr['lastFreeze']=c.received
        closed=retire(c,line,'stopped')
        from .standing import stop_spans
        stop_spans(c,line)
        missed(c,prior)
    scope=refusal_scope(c.t,line)
    statement=scope['wording']
    notice(s,person,'stop',c.now,statement=statement,stop=token,history=prior,demand='retired',
           confirmation='submitted for local confirmation')
    c.set('stopped',act=token,effective=c.signed,received=c.received,covered=scope['covered'],outside=scope['outside'],
          wording=statement,earlierEntries=prior,demand='retired',retired=closed,
          newEffect=first,repeatCost=int(not first))


@operation('protective-copy')
def checkpoint(c):
    c.expect('line')
    line=c.d['line']
    p=c.holder(active=False)
    c.set('personal checkpoint',holder=c.by,line=line,
          latest=latest_stop(c.s,line,p),held=any(w==p for k,w in holds_for(c.s,line)),
          epoch=c.s['people'][p]['epoch'],assumption=LOCAL)


@operation('report-loss')
def lost(c):
    c.expect('')
    p=c.personal(active=False)
    s=c.s
    if not s['people'][p]['loss']:
        s['people'][p].update(loss=True,lossAt=c.now)
        dirty(s,p,'reported loss')
    c.set('reconsideration paused',oldDecisions='stand')


def new_device(c,person,key,proof,link):
    s=c.s
    require(public(key),'new key')
    offices={k for group in c.t['roles'].values() for k in group}
    reserved=set(s['people'])|set(s['retired'])|set(s['devices'])|set(s['pins']['services'])|offices
    reserved.update(s['activation']['duties'])
    for p in c.t['people'].values():
        reserved.update(p['help']['candidates'])
        reserved.add(p['signal'])
    for plan in c.t['lines'].values():
        reserved.update(plan['beneficiaries'])
    for who,token in s['replacements'].items():
        pending=s['ceremonies'][token]
        if (who!=person and pending['state'] in ('waiting','confirmed')
                and not c.passed(pending['expires'])):
            reserved.add(pending['new'])
    reserved.update(row['device'] for who,row in s['returns'].items() if who!=person
                    and row['state'] in ('open','frozen'))
    reserved.update(row['other'] for row in s['returns'].values() if row['state']=='frozen')
    reserved.add(s['pins']['prior'])
    need(key not in reserved,'fresh separate device required')
    need(verifies(proof,key,'take-device',{'book':c.book,'root':person,'link':link}),
         'new device did not accept')


def replace_device(s,person,key,at):
    p=s['people'][person]
    old=p['device']
    s['retired'][old]=at
    del s['devices'][old]
    s['devices'][key]=person
    p.update(device=key,loss=False)
    dirty(s,person,'device changed')
    return old


def recovery_step(w,occasion,since):
    # This comparison needs only the occasion and the chosen intervals.
    # An answer to an earlier proposal cannot be an input.
    return dict(occasion=occasion,kind='recover',earliest=since+w['calm']+w['tolerance'],
                until=since+w['review'],tier='critical',
                confirmation='Your separate instrument can confirm only this choice. You can still leave.')


@operation('check-recovery')
def check_recovery(c):
    # A private, optional check of a signed presentation. Never a recovery step.
    c.expect('reply')
    person=c.personal(active=False)
    reply=c.d['reply']
    issuer=c.s['pins']['services'][0]
    need(verifies(reply,issuer,'caller-reply'),'signed local reply required')
    body=reply['body']
    ref=body.get('request')
    row=c.s['ceremonies'].get(ref)
    need(body.get('book')==c.book and body.get('status')=='ok' and row
         and row['who']==person and row['purpose']=='recover','your own recovery reply required')
    expected=recovery_step(c.w,ref,row['since'])
    standard=dict(book=c.book,request=ref,status='ok',reason='no device changed',
                  result=dict(step=expected))
    matched=encode(standard)==encode(body)
    if not matched:
        # No arbitrary service text or earlier decisions enter the notice.
        proof=digest(reply)
        if not any(r.get('kind')=='recovery discrepancy' and r.get('proof')==proof
                   for r in c.s['corrections']):
            c.s['corrections'].append(dict(kind='recovery discrepancy',proof=proof,
                act=c.request,at=c.now,against=issuer,cost='service',occasion=ref))
            notice(c.s,person,'recovery discrepancy',c.now,proof=proof,against=issuer,
                   cost='service',wording='The signed screen differs. No additional step is required.')
    c.set('recovery comparison',matched=matched,step=expected,
          current=row['state']=='waiting' and c.live(row['expires']))


@operation('recover','stage-recovery')
def recover(c):
    c.expect('new proof epoch')
    person=c.personal(seed=True,active=False)
    s=c.s
    p=s['people'][person]
    need(p['loss'] and not (p['absent'] or p['competing']) and integer(c.d['epoch'],1)
         and p['epoch']==c.d['epoch'],'current loss and epoch required')
    c.fresh_after(p['lossAt'])
    hold(not s['returns'].get(person,{}).get('state')=='open','finish the registered return')
    new_device(c,person,c.d['new'],c.d['proof'],p['epoch'])
    from .ceremony import prepare,consume
    if c.op=='stage-recovery':
        retire_recovery(s,person)
        s['replacements'][person]=c.request
        step=prepare(c,person,'recover',c.request,c.now,c.d)
        s['ceremonies'][c.request]['new']=c.d['new']
        expected=recovery_step(c.w,c.request,c.now)
        need(encode(step)==encode(expected),'recovery terms differ')
        c.set('no device changed',step=expected)
        return
    consume(c,person,s['replacements'].get(person))
    previous=replace_device(s,person,c.d['new'],c.now)
    for line in affected(s,person):
        s['changes'].append(dict(line=line,kind='instrument replaced',at=c.now,seq=c.seq,
                                  basis=digest(['membership change',c.request]),earlierAgreementCarried=False))
    p['returnAt']=c.now
    c.set('device retired',retired=previous,epoch=p['epoch'],noRetired=False,limits='unchanged',
          quietMs=c.w['quiet'],standing='Your refusals and holds stand. Nothing else needs your answer.')


@operation('raise-failure')
def raise_failure(c):
    c.expect('line evidence')
    line=c.d['line']
    c.holder(active=False)
    need(word(c.d['evidence']),'state the discrepancy')
    key=fault(c.s,line,'personal report of a discrepancy',c.now,{'reported':c.d['evidence']})
    c.set('hold recorded',hold=key)


def failure(c):
    v=c.s['failures'].get(c.d.get('hold'))
    need(v and c.d['person'] in v['protects'],'unavailable')
    return v


def explain(v,person):
    return {'line':v['line'],'failure':v['cause'],'time':v['at'],'person':person,
            'unknown':'This desk cannot establish independent survival or the facts outside this record.',
            'lifting':'Lifting removes only this hold. Earlier events and every other hold stand.',
            'attribution':CLEARING}


@operation('describe-clear','describe-reopen')
def describe(c):
    who=c.d['person']
    clearing=c.op=='describe-clear'
    c.expect('person hold' if clearing else 'person line')
    kind='clear' if clearing else 'reopen'
    history=attributed(c,who,kind)
    if clearing:
        v=failure(c)
        need(who not in v['decisions'],'already lifted')
        shown=explain(v,who)
    else:
        p=c.plan()
        line=c.d['line']
        stop=latest_stop(c.s,line,who)
        need(stop,'no act to reconsider')
        shown={'line':line,'stop':stop,'covered':p['paths'],
               'lifting':'Your own no ends only. No permission is granted and no old vote revives.'}
    if history is not None:
        hold(not c.s['controls'][shown['line']]['claims'],'duress claim outstanding')
        shown['basisHistory']=history
    token=c.request
    c.s['review'][token]={'by':c.by,'at':c.now,'person':who,'subject':c.d,'shown':shown,
                          'kind':kind,'epoch':c.s['people'][who]['epoch'],'used':False}
    c.set('review',review=token,shown=shown)


def recheck(c,r,kind):
    s=c.s
    person=r['person']
    history=attributed(c,person,kind)
    if history is not None:
        hold(not s['controls'][r['shown']['line']]['claims'],'duress claim outstanding')
    hold(c.live(r['at']+c.w['review']) and s['people'][person]['epoch']==r['epoch'],'review lapsed')
    hold(encode(history)==encode(r['shown'].get('basisHistory')),'basis changed')
    if kind=='reopen':
        need(latest_stop(s,r['shown']['line'],person)==r['shown']['stop'],'different or missing refusal')
    else:
        need(person not in s['failures'][r['subject']['hold']]['decisions'],'already lifted')
    return {} if history is None else {'basisHistory':history}


@operation('stage-clear','stage-reopen')
def stage(c):
    c.expect('review shown')
    s=c.s
    r=s['review'].get(c.d['review'])
    kind=c.op.split('-')[1]
    need(r and r['kind']==kind and not r['used'] and r['by']==c.by
         and c.d['shown']==digest(r['shown']),'your own exact review required')
    person=r['person']
    basis=recheck(c,r,kind)
    c.fresh_after(r['at'])
    r['used']=True
    token=c.request
    s['staged'][token]={'person':person,'by':c.by,'line':r['shown']['line'],'kind':kind,'at':c.now,
                        'review':c.d['review'],'status':'waiting','signed':c.signed}
    from .ceremony import prepare
    step=prepare(c,c.seat or c.by,kind,token,c.now,{'stage':token})
    c.set('staged only',stage=token,after=c.now+c.w['calm']+c.tol,expires=r['at']+c.w['review'],step=step,
          **basis)


@operation('cancel-clear','cancel-reopen')
def cancel(c):
    c.expect('stage')
    row=c.s['staged'].get(c.d['stage'])
    need(row and row['status']=='waiting' and row['kind']==c.op.split('-')[1]
         and (c.seat==row['person'] or c.by==row['by']),'own stage only')
    retire_stage(c.s,c.d['stage'],'canceled')
    c.set('closed privately')


@operation('clear','reopen')
def finish(c):
    c.expect('stage')
    s=c.s
    row=s['staged'].get(c.d['stage'])
    need(row and row['by']==c.by and row['status']=='waiting'
         and row['kind']==c.op,'no active personal stage')
    r=s['review'][row['review']]
    person,line=row['person'],row['line']
    basis=recheck(c,r,c.op)
    hold(c.passed(row['at']+c.w['calm']),'calm interval')
    c.fresh_after(row['at']+c.w['calm']+c.tol)
    hold(not s['controls'][line]['claims'],'duress claim outstanding')
    from .ceremony import consume
    consume(c,c.seat or c.by,c.d['stage'])
    row['status']='applied'
    # A second occasion about the same old act cannot be carried forward.
    for sibling,other in s['staged'].items():
        if (other['kind']==c.op and s['review'][other['review']]['subject']==r['subject']):
            retire_stage(s,sibling,'retired')
    if c.op=='reopen':
        previous=s['no'][line].pop(person)
        latest=s.get('latestNo',{}).get(line,{}).pop(person,previous)
        token=c.action(line,'reopen',person=person,previous=previous,reviewed=latest,**basis)
        invalidate(s,line,'new consideration only')
        c.set('your no withdrawn',act=token,granted=False,
              available=not s['no'][line] and not holds_for(s,line),**basis)
    else:
        ref=r['subject']['hold']
        v=s['failures'][ref]
        state=c.action(line,'clear',hold=ref,person=person,**basis)
        v['decisions'][person]=state
        s['clearings'][state]={'hold':ref,'person':person,'at':c.now,'by':c.by}
        token=digest(['clear',ref,person,state])
        statement={'wording':CLEARING,'key':c.by,'when':c.now,'recorded':True}
        c.claims.append((token,statement))
        invalidate(s,line,'a hold was lifted')
        c.set('personal hold lifted',hold=ref,state=state,statement=statement,
              otherHoldsRemain=bool(holds_for(s,line)),granted=False,**basis)


@operation('read-statement')
def inquiry(c):
    c.expect('hold person state pair')
    c.require('reader')
    failure(c)
    s,person,state=c.s,c.d['person'],c.d['state']
    need(c.by in c.t['people'][person]['read'],'unavailable')
    m=s['clearings'].get(state)
    need(m and m['hold']==c.d['hold'] and m['person']==person,'unavailable')
    c.fresh_after(m['at'])
    token=digest(['clear',c.d['hold'],person,state])
    pair=c.d['pair']
    need(type(pair) is list and len(pair)==2 and all(integer(i,0,2) for i in pair)
         and pair[0]!=pair[1],'two different custodians required')
    statement=c.split(token,pair)
    read={'which':token,'key':c.by,'when':c.now,'request':c.request}
    s['spentQueries'].append(read)
    c.claims.append((digest(['read',c.request]),read))
    notice(s,person,'statement read',c.now,inquiry=c.request,reader=c.by,hold=c.d['hold'],state=state)
    c.set('issuer statement only',statement=statement,inquiry=c.request)


# Only the individual's evidence goes into the optional file. A service receipt
# can contain entries from other matters or releases triggered by the same clock.
_PERSONAL = {
    'yes':'act until terms delivery',
    'yes-span':'act instruction petition count terms end',
    'complete-failure-choice':'act failure determination granted',
    'no':'act effective received demand',
    'stop':'act effective received demand',
    'stage-clear':'stage after expires',
    'stage-reopen':'stage after expires',
    'clear':'state statement granted',
    'reopen':'act granted',
    'protective-copy':'line latest held epoch',
    'withdraw-instruction':'withdrawn',
}


def personal_body(act,body):
    """Called by the receiving signer after admission and again during replay."""
    result=body['result']
    if body['status']!='ok' or not result.get('ownCopy') or not act.get('by'):
        return None
    op=act['body']['op']
    if op not in _PERSONAL or result['ownCopy']!={'key':act['by'],'chosen':True}:
        return None
    own={name:result[name] for name in _PERSONAL[op].split()}
    return {'book':body['book'],'request':body['request'],'at':body['at'],'op':op,
            'key':act['by'],'result':own}


def _assert_personal(v,key,pins):
    require(fields(v,'act receipt') and isinstance(key,Key)
            and valid_packet(v['act'],pins['book']) and key.pub==v['act']['by']
            and verifies(v['receipt'],pins['services'][0],'personal-copy'),'own signed evidence required')
    act=v['act']
    b=v['receipt']['body']
    op=act['body']['op']
    require(op in _PERSONAL and fields(b,'book request at op key result')
            and b['book']==pins['book'] and b['request']==digest(act) and b['op']==op
            and b['key']==key.pub and integer(b['at'],1) and fields(b['result'],_PERSONAL[op]),
            'your exact act and personal receipt required')
    values=b['result']
    require(all(type(value) in (str,int,bool,type(None)) for name,value in values.items()
                if name!='statement'),'personal fields only')
    if op=='clear':
        require(encode(values['statement'])==encode({'key':key.pub,'when':b['at'],
                'wording':CLEARING,'recorded':True}),'only the named issuer statement')


def spare(path,password,act,receipt,pins,key):
    """Keep a signed personal receipt without copying the desk's full envelope."""
    issuer=pins['services'][0]
    require(valid_packet(act,pins['book']) and isinstance(key,Key) and key.pub==act['by']
            and (receipt_ok(receipt,issuer,pins['book'],act)
                 or verifies(receipt,issuer,'caller-reply')),'signed receipt required')
    b=receipt['body']
    require(b.get('status')=='ok' and b.get('book')==pins['book'] and b.get('request')==digest(act)
            and b['result'].get('ownCopy')=={'key':key.pub,'chosen':True},
            'own act, elected retention and issued receipt required')
    v={'act':act,'receipt':b['result'].get('personalReceipt')}
    _assert_personal(v,key,pins)
    vault_save(path,password,v,['personal',key.pub,pins['book']])


def present_spare(path,password,key,pins):
    require(isinstance(key,Key),'personal signing key required')
    v=vault_open(path,password,['personal',key.pub,pins['book']])
    _assert_personal(v,key,pins)
    return v


def destroy_spare(path,password,key,pins):
    present_spare(path,password,key,pins)
    p=checked(path)
    p.unlink()
    sync_dir(p.parent)
