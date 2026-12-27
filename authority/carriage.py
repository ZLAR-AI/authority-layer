"""A carrier can hand on work, never another person's authority."""
from .codec import digest, fields, unique, word
from .kernel import operation, hold, need, notice, invalidate
from .work import lookup, people, authorized, OPEN


def binding_ok(plan,body):
    """An individual request can narrow the enrolled authority, never rearrange it."""
    if 'carrierBinding' not in body:
        return True
    terms=body['carrierBinding']
    chain=plan['carriers']
    return ((fields(terms,'namedCarrier') and terms['namedCarrier']==chain[0]) or
            (fields(terms,'namedOrder') and terms['namedOrder']==chain))


def succession(plan,a):
    # If who acts or the order itself is part of the promise, the next
    # position cannot substitute for a departing actor on this instruction.
    chain=plan['carriers']
    return chain[:1] if 'carrierBinding' in a['body'] else chain


def cascade(c,a):
    """An enrolled place can pass on work. It conveys no decision power."""
    plan=c.plan(a['line'])
    chain=succession(plan,a)
    return [{'order':i,'carrier':key,'kind':'automatic' if key in plan['machine'] else 'personal',
             'next':chain[i] if i<len(chain) else None,'charge':0}
            for i,key in enumerate(chain,1)]


def examiner_notes(s,a):
    from .evidence import warnings
    return [{**row,'disputes':warnings(s,row['act'])} for row in a['carrier'].get('claims',[])]


def disposition(c,a,kind):
    f=a['carrier']
    chain=succession(c.plan(a['line']),a)
    index=chain.index(f['current'])+1
    target=chain[index] if index<len(chain) else None
    return {'state':kind,'to':target,'order':index+1 if target else None,'instrument':'carrier line',
            'authority':False,'work':a['id'],'charge':0}


def doors(c,a):
    flow=a['carrier']
    plan=c.plan(a['line'])
    next_one=disposition(c,a,'preview')['to']
    return {'step-away':('Leave this work. The next enrolled carrier may take custody.' if next_one
                         else 'No substitute is available. The demand returns to the authorizer.'),
            'stop-objection':'The instruction holds for a new decision. Reassignment must wait.',
            'condition':'An objection to a condition stops all listed paths until each is checked.',
            'paths':plan['paths'],'enrolledCondition':plan['condition'],'cascade':cascade(c,a),
            'nextAvailable':bool(next_one),'controller':flow['current'] if flow['resumed'] else None,
            'authority':False,'instruction':a['body'],'priorActs':[
                {'kind':x['why']} for x in flow['history']],
            'objections':kinds(flow),'version':digest([a['id'],flow['current'],a['spent'],
                flow['draft'],len(flow['history']),a['revision'],flow.get('arrested')])}


def kinds(flow):
    # Custody needs the challenge. It does not need the challenger's signed record.
    return [{k:row[k] for k in ('name','condition','statement')} for row in flow['objections']]


def snapshot(c,a):
    r=a['carrier']
    return {'draft':r['draft'],'entered':[k for k in a['spent']
                if c.s['entries'][c.s['done'][k]]['kind']=='fulfilled'],
            'closed':list(a['spent']),'record':list(r['control']),
            'terms':digest(a['body']),'objections':kinds(r),
            'beyondDesk':'External steps cannot be established here.'}


def transfer(c,a,mode,signed=True):
    f=a['carrier']
    d=disposition(c,a,'transferred')
    if not d['to']:
        d['state']='unassigned'
    elif mode=='stop-objection':
        d['state']='awaiting authorizer'
    record={'checkpoint':snapshot(c,a),'from':f['current'],'to':d['to'],'signed':signed,
            'why':mode,'act':c.request,'at':c.now,'disposition':d}
    f.update(next=d['to'],departure=record,ack=False,resumed=False)
    if not d['to']:
        for user in people(c.s,a):
            notice(c.s,user,'carrier line exhausted',c.now,ask=a['id'],demand='unassigned')
    return record


@operation('carrier-doors','work-draft','unsigned-transfer','carrier-state')
def present(c):
    a=lookup(c)
    f=a['carrier']
    if a['state'] not in OPEN:
        need(c.op=='carrier-doors' and f.get('unnamed',{}) and f['unnamed']['speaker']==c.by,
             'closed')
        c.expect('ask')
        view={'step-away':'Name the past act. The instruction is closed.',
              'stop-objection':'Record the objection. The instruction is closed.',
              'nextAvailable':False,'version':digest([a['id'],f['unnamed']['act']])}
        f.setdefault('shown',{})[c.by]=view
        c.set('clarification only',**view)
        return
    if c.op=='unsigned-transfer':
        c.expect('ask reason')
        # This is a personal instruction, never a service inference from inactivity.
        need(c.seat in people(c.s,a) and c.personal() and c.d['reason'] in ('unreachable','unable')
             and not f['departure'] and not f.get('unnamed'),'personal statement of missing release')
        handover=transfer(c,a,c.d['reason'],False)
        c.set('unsigned release',checkpoint=digest(handover),signed=False,
              disposition=handover['disposition'],releaseReason=handover['why'])
        return
    need(c.by==f['current'] and not f['departure'],'current carrier only')
    if c.op=='carrier-doors':
        c.expect('ask')
        view=doors(c,a)
        f.setdefault('shown',{})[c.by]=view
        c.set('two choices',**view)
        return
    if c.op=='carrier-state':
        c.expect('ask event')
        event=c.d['event']
        need(event in ('hesitate','arrest'),'name the event')
        record={'at':c.now,'actor':c.by,'event':event,'act':c.request}
        if event=='arrest':
            # Arrest suspends carrying. The draft remains in the same custody
            # until a separate signed departure or a reported inability.
            f.update(arrested=c.by,resumed=False)
            landing={'state':'unassigned','work':a['id'],'to':None,'order':None,
                     'instrument':'carrier line','authority':False,'charge':0,
                     'open':True,'custody':c.by}
            record.update(disposition=landing)
            for user in people(c.s,a):
                notice(c.s,user,'carriage arrested',c.now,ask=a['id'],disposition=landing)
            c.set('no replacement',event=event,refusal=False,at=c.now,demand='unassigned',
                  disposition=landing,charge=0)
        else:
            c.set('no replacement',event=event,refusal=False)
        f['control'].append(record)
        return
    c.expect('ask draft')
    hold(f['ack'] and f['resumed'] and not f.get('unnamed'),'custody is not resumption')
    need(word(c.d['draft']),'draft')
    f['draft']=c.d['draft']
    f['control'].append({'at':c.now,'actor':c.by,'event':'draft','act':c.request,
                         'digest':digest(f['draft'])})
    c.set('local draft only',checkpoint=digest(snapshot(c,a)),step=c.request,authority=False)


def object_to(c,a,name,condition,statement):
    s=c.s
    f=a['carrier']
    event={'name':name,'condition':condition,'statement':statement,'signed':c.signed,
           'heard':c.received,'speaker':c.by,'act':c.request,'charge':0}
    f['objections'].append(event)
    if a['state'] in OPEN:
        a['votes']={}
        a['revision']+=1
    if condition=='condition':
        plan=c.plan(a['line'])
        s['controls'][a['line']]['conditions'].append({'objection':c.request,
            'asks':[a['id']],'paths':plan['paths'],'proofs':{},'at':c.now,'condition':statement})
        invalidate(s,a['line'],'named condition')
    for user in people(s,a):
        notice(s,user,'objection reached your facility',c.now,ask=a['id'],kindOf=condition,
               objection=c.request,answer='new review or withdraw')
    later=[row for row in f['control'] if row['at']>=c.signed and row['actor']!=c.by]
    if later:
        s['corrections'].append({'basis':c.request,'acts':later,'cost':'service',
            'successor':'protected','reason':'objection arrived after reassignment',
            'timing':'within tolerance' if later[0]['at']<=c.signed+c.tol else 'after signing'})
    return event


@operation('carrier-no','clarify')
def refuse(c):
    if 'statement' in c.d:
        c.expect('ask choice condition shown statement')
        need(c.d['condition']=='condition' and word(c.d['statement']),'name the condition')
    else:
        c.expect('ask choice condition shown')
    a=lookup(c)
    f=a['carrier']
    kind,condition=c.d['choice'],c.d['condition']
    late=False
    clarification=c.op=='clarify'
    if clarification:
        need(f.get('unnamed') and f['unnamed']['speaker']==c.by and
             kind in ('step-away','stop-objection'),'only the speaker may name it')
    else:
        need(not f.get('unnamed'),'clarification remains open')
        if c.by!=f['current'] or f['departure'] or a['state'] not in OPEN:
            records=f['history']+([f['departure']] if f['departure'] else [])
            late=any(h['from']==c.by and h['at']>=c.signed for h in records)
            need(late and kind=='stop-objection','current carrier only')
    previous=f.get('shown',{}).get(c.by)
    valid=previous and digest(previous)==c.d['shown']
    if kind=='step-away' and not clarification:
        valid=valid and previous==doors(c,a)
    if not valid or not ((kind=='step-away' and condition=='self') or
             (kind=='stop-objection' and condition in ('rule','condition','instruction'))):
        need(not clarification,'the act is still unnamed')
        event=object_to(c,a,'unnamed',None,None)
        f['unnamed']=event
        c.set('no characterization',notice='You may name your act when you choose.',spendable=False,
              demand='held',charge=0)
        return
    if clarification:
        f['unnamed']=None
    if kind=='stop-objection':
        statement=(c.d.get('statement',c.plan(a['line'])['condition']) if condition=='condition'
                   else 'I accept the evidence and challenge the rule.' if condition=='rule'
                   else 'I object to this instruction.')
        object_to(c,a,kind,condition,statement)
    c.s['actions'].append({'ask':a['id'],'kind':kind,'at':c.now,'by':c.by,'act':c.request,
                            'condition':condition,'signed':c.signed,'charge':0})
    if late or a['state'] not in OPEN or f['departure'] or f['current']!=c.by:
        # A delayed objection cannot transfer the successor's work again.
        if f['departure'] and a['state'] in OPEN:
            f['departure']={**f['departure'],'supplement':kinds(f)}
        c.set('late delivery of objection' if late else 'clarification only',review='service responsibility',
              demand='held' if a['state'] in OPEN else 'closed',authority=False,charge=0)
        return
    departure=transfer(c,a,kind)
    c.set('own act recorded',choice=kind,checkpoint=digest(departure),at=c.now,charge=0,
          demand=departure['disposition']['state'],disposition=departure['disposition'],automatic=False)


def observation(line,path,condition,objection):
    """A supplier attests to this precise local predicate for one path and objection."""
    return 'I rechecked '+condition+' on '+line+' at '+path+' for objection '+objection+'. It holds.'


@operation('recheck-condition')
def condition(c):
    c.expect('line objection path fact')
    c.require('supplier')
    line,path=c.d['line'],c.d['path']
    p=c.plan()
    active=c.s['controls'][line]['conditions']
    target=next((r for r in active if r['objection']==c.d['objection']),None)
    need(target and path in p['paths'],'no such check')
    hold(target['condition']==p['condition'],'condition outside the enrolled check')
    def valid(key,route):
        fact=c.s['facts'].get(key)
        return (fact and fact['line']==line and not fact['sources'] and fact['at']>target['at']
                and fact['text']==observation(line,route,p['condition'],target['objection'])
                and c.live(fact['until']) and not fact['retracted'] and not fact['objections'])
    key=c.d['fact']
    need(valid(key,path) and c.s['facts'][key]['by']==c.by,'new evidence for this condition and path')
    target['proofs'][path]=key
    done=all(valid(target['proofs'].get(route),route) for route in target['paths'])
    if done:
        for a in c.s['asks'].values():
            if a['line']==line and a['state'] in OPEN:
                a['conditions'].append({'kind':'rechecked','references':dict(target['proofs']),
                                        'objection':target['objection'],'condition':target['condition']})
        active.remove(target)
        invalidate(c.s,line,'recheck requires informed approval')
    c.set('condition recorded',allPaths=done)


@operation('ready','take-custody','resume-work')
def takeover(c):
    a=lookup(c)
    flow=a['carrier']
    need(a['state'] in OPEN,'closed')
    if c.op=='resume-work':
        c.expect('ask checkpoint')
        need(flow['current']==c.by and flow['ack'] and not flow['resumed']
             and flow.get('arrested')!=c.by and not flow['departure'] and flow['history']
             and digest(flow['history'][-1]['checkpoint'])==c.d['checkpoint'],'acknowledge exact state first')
        authorized(c,a,False)
        flow.update(resumed=True,resumedAt=c.now,resumedSeq=c.seq)
        flow['control'].append({'at':c.now,'actor':c.by,'event':'resume','act':c.request})
        c.set('carriage resumes',terms=digest(a['body']),controller=c.by)
        return
    need(flow['next']==c.by and flow['departure'],'predetermined line only')
    departure=flow['departure']
    if c.op=='ready':
        c.expect('ask')
        flow['ready'].append(c.request)
        c.set('preparation only',checkpoint=digest(departure),begun=False,objections=kinds(flow),
              preview=departure['checkpoint'],instruction=a['body'],signed=departure['signed'])
        return
    c.expect('ask checkpoint')
    need(c.d['checkpoint']==digest(departure),'release checkpoint mismatch')
    hold(not flow.get('unnamed'),'unnamed act')
    if flow['objections'] or any(row['kind']=='attempt to change the stopping structure'
                                 for row in a['conditions']):
        authorized(c,a,False)
    flow['history'].append(departure)
    flow.update(current=c.by,ack=True,resumed=False,departure=None,next=None)
    flow['control'].append({'at':c.now,'actor':c.by,'event':'custody','act':c.request})
    inherited=departure['checkpoint']
    c.set('custody only',inherited=inherited,by=c.by,checkpoint=digest(inherited),authority=False,
          warranty=False,signed=departure['signed'],releaseReason=departure['why'],objections=kinds(flow))


@operation('report-carrier-effect')
def discovered(c):
    c.expect('ask step observation')
    a=lookup(c)
    f=a['carrier']
    c.require('operator')
    step=next((x for x in f['control'] if x.get('act')==c.d['step'] and x['event']=='draft'),None)
    need(step and word(c.d['observation']),'identify the earlier work')
    report={'kind':'outside effect reported','step':step['act'],'workedBy':step['actor'],
            'by':c.by,'act':c.request,'at':c.now,'observation':c.d['observation'],'verified':False}
    a['conditions'].append(report)
    if a['state'] in OPEN:
        a['votes']={}
        a['revision']+=1
    for person in people(c.s,a):
        notice(c.s,person,'outside effect reported',c.now,ask=a['id'],report=c.request)
    c.set('observation only',report=report,authority=False)


@operation('force-automation')
def new_carrier(c):
    c.expect('ask')
    c.require('operator')
    a=lookup(c)
    need(a['state'] in OPEN and a['carrier']['departure'],'no transfer')
    a['conditions'].append({'kind':'attempt to change the stopping structure','act':c.request,
              'consequence':'This would remove a person who can stop the work.',
              'departure':a['carrier']['departure']['why']})
    a['votes']={}
    a['revision']+=1
    for who in people(c.s,a):
        notice(c.s,who,'this would remove a person who can stop the work',c.now,ask=a['id'])
    c.keep('parked','u-012',authority=False)


@operation('carrier-account')
def personal_account(c):
    c.expect('ask')
    a=lookup(c)
    need(c.by in c.plan(a['line'])['carriers'],'own acts only')
    acts=[x for x in c.s['actions'] if x['ask']==a['id'] and x['by']==c.by and
          x['kind'] in ('step-away','stop-objection')]
    c.set('your own decisions',acts=acts)


@operation('carrier-claim')
def claim(c):
    """An examiner can state a view. It never changes the order or confers standing."""
    c.expect('ask kind subject support statement')
    c.require('examiner')
    a=lookup(c)
    kind=c.d['kind']
    support=c.d['support']
    need(word(c.d['statement']) and unique(support,1,32),'signed support required')
    if kind=='appointment pattern':
        need(c.d['subject'] in c.t['roles']['operator'] and all(
            x in c.s['authority'] and c.s['authority'][x]['kind']=='appointment'
            and c.s['authority'][x]['line']==a['line'] and c.s['authority'][x]['by']==c.d['subject']
            for x in support),'named appointments on this line')
    else:
        need(kind=='likely inheritor' and c.d['subject'] in c.t['people'] and
             all(x in c.s['facts'] and c.s['facts'][x]['line']==a['line'] for x in support),
             'named likelihood and basis')
    token=c.action(a['line'],'examiner claim',ask=a['id'])
    row={**c.d,'act':token,'by':c.by,'at':c.now,'authority':False}
    a['carrier'].setdefault('claims',[]).append(row)
    c.set('attributed claim only',claim=token,authority=False)


@operation('declare-conflict','appoint','appointment-record')
def appointment(c):
    from .evidence import warnings
    a=lookup(c)
    f=a['carrier']
    s=c.s
    if c.op=='declare-conflict':
        c.expect('ask basis')
        need(c.by in c.plan(a['line'])['carriers'] and word(c.d['basis']),'own declared conflict')
        f.setdefault('declarations',{}).setdefault(c.by,[]).append(
            {'reference':c.request,'at':c.now,'words':c.d['basis']})
        c.set('conflict on record',place='unchanged',choice='you may step away')
        return
    if c.op=='appointment-record':
        c.expect('ask')
        need(c.personal() in people(s,a),'own matter')
        hold(c.seat not in s['returns'] or s['returns'][c.seat]['state']!='open','return in progress')
        reports=[{**r,'disputes':warnings(s,r['act'])} for r in s['assignments'].get(a['id'],[])]
        c.set('two acts',asOf=c.now,selection=reports,controller=f['control'],
              decisions=[x for x in s['actions'] if x['ask']==a['id'] and x['kind']!='attempt'],
              claims=examiner_notes(s,a))
        return
    c.expect('ask carrier ground premise')
    c.require('operator')
    office=c.d['carrier']
    need(a['state'] in OPEN and office in c.plan(a['line'])['carriers'] and word(c.d['ground'],120)
         and (c.d['premise'] is None or c.d['premise'] in s['facts'] and
              s['facts'][c.d['premise']]['line']==a['line']),'registered carrier and basis')
    intended=f['next'] if f['departure'] else f['current']
    known=f.get('declarations',{}).get(office,[])
    improper=c.d['ground'] not in ('enrolled order','succession','availability') or office!=intended
    # The signed table is independent of any knowledge about the carrier.
    administrative=c.d['premise'] is None and c.d['ground'] in ('enrolled order','succession')
    # A selector who supplies a separate premise cannot claim that the table
    # alone did the choosing. No carrier declaration or inference about the
    # meaning of the supplier's text is needed to preserve the selector's act.
    bearing=bool(improper or c.d['premise'] is not None or (known and not administrative))
    tok=c.action(a['line'],'appointment',ask=a['id'],selector=c.by,carrier=office,
                 premise=c.d['premise'],declared=bool(known),improper=improper)
    report={'act':tok,'by':c.by,'at':c.now,'proposed':office,'enrolled':intended,
            'grounds':c.d['ground'],'premise':c.d['premise'],'agreement':s['activation']['proposal'],
            'conflict':None if administrative else [x['reference'] for x in known],
            'decisionBearing':bearing,'accepted':not improper}
    s['assignments'].setdefault(a['id'],[]).append(report)
    if improper:
        c.keep('refused','selection by disposition prohibited',act=tok,carrierChanged=False)
        return
    if bearing:
        a['assignment']={**report,'challenged':False}
        a['revision']+=1
        a['votes']={}
        for person in people(s,a):
            notice(s,person,'appointment on the record',c.now,selection=tok,ask=a['id'])
    c.set('calm order unchanged',act=tok,decisionBearing=bearing)
