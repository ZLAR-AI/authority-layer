
"""A return requires a new live act. A pending contest grants no deciding office."""
from copy import deepcopy
from .codec import integer, identifier, digest
from .kernel import operation, need, hold, add_motion, notice
from .protection import dirty, new_device, replace_device, affected


def facilities(s,target):
    help=s['help'][target]
    plan=s['terms']['people'][target]['help']
    routes={h:[path for path in plan['candidates'][h] if not set(path)&set(help['down'])]
            for h in help['roster'] if h not in help['gone']}
    own=plan['self'] and not set(plan.get('personalPath',[])) & set(help['down'])
    return {'personal':own,'usable':[h for h in routes if routes[h]]}


@operation('position','cut-help','facility-loss','help-routes')
def position(c):
    target=c.d['person']
    h=c.s['help'].get(target)
    need(h,'not offered')
    current=facilities(c.s,target)
    plan=c.t['people'][target]['help']
    stamp=plan.get('checkedAt')
    current_map=stamp is None or (c.passed(stamp) and c.live(stamp+c.w['independence']))
    if c.op=='help-routes':
        c.expect('person')
        need(target==c.seat,'own arrangements')
        if not current_map:
            c.keep('held','current paths unestablished',personal=False,usable=[])
            return
        c.set('declared paths',**current)
        return
    if c.op=='facility-loss':
        c.expect('person facility')
        facility=c.d['facility']
        inventory={item for paths in c.t['people'][target]['help']['candidates'].values()
                   for path in paths for item in path}
        inventory.update(plan.get('personalPath',[]))
        need(c.seat==target and identifier(facility) and facility in inventory
             and facility not in h['down'],'own inventory only')
        h['down'].append(facility)
    else:
        c.expect('person')
        need(c.by in h['roster'] and c.by not in h['gone'],'mandate absent')
        row={'by':c.by,'at':c.now,'act':c.request,'role':'helper','task':c.op}
        if c.op=='cut-help':
            # Withdrawal is protected even if the proceeding has ended.
            h['gone'].append(c.by)
        else:
            # An accepted helper can position once in advance. A later proceeding
            # requires a new opening before it can receive new positioning.
            r=c.s['returns'].get(target)
            hold(current_map,'current paths unestablished')
            need(c.by in current['usable'] and not any(e['by']==c.by for e in h['positioned'])
                 and (not r or r['state']=='open' and c.live(r['at']+c.w['returnWindow'])),
                 'no available positioning task')
            c.fresh_after(r['at'] if r else c.s['activation']['at'])
            h['positioned'].append(row)
        h.setdefault('history',[]).append(row)
    add_motion(c.s,target,c.op,c.now,by=c.by,act=c.request)
    c.set('means only',declaration=False,transfer=False,charge=0)


def close_help(s,target,r):
    h=s['help'][target]
    r['helpers']=h.get('history',[])[h.get('through',0):]
    h['through']=len(h.get('history',[]))
    h['positioned']=[]
    step=s['ceremonies'].get(r['id'])
    if step and step['state'] in ('waiting','confirmed'):
        step['state']='closed'


@operation('acknowledge-help')
def acknowledge(c):
    # A local signed presentation for the person to use. No publication.
    c.expect('act')
    who=c.personal(seed=True)
    h=c.s['help'][who]
    ref=c.d['act']
    row=next((e for e in h.get('history',[])[:h.get('through',0)]
              if e['act']==ref and e['task']=='position'),None)
    r=c.s['returns'].get(who)
    need(r and r['state']=='complete' and row and row in r['helpers']
         and ref not in h.get('acknowledged',{}),'name one completed positioning')
    c.fresh_after(r['atReturn'])
    h.setdefault('acknowledged',{})[ref]=c.request
    c.set('personal acknowledgment',helper=row['by'],task=row['task'],published=False)


def bound_return(c,target,phase):
    s=c.s
    need(c.by==target and target in s['people'],'own live seed required')
    p=s['people'][target]
    hold(not p['competing'],'competing claims remain frozen')
    if phase!='open':
        r=s['returns'].get(target)
        need(r and r['state']=='open' and c.d['opening']==r['id'],'no current opening')
        return r
    return p


def sequester(c,target,r):
    s=c.s
    for access in s['disclosures']:
        if access['opening']==r['id']:
            access['sequestered']=True
            access['responsible']='local service'
            s['corrections'].append({'kind':'disclosure before freeze','cost':'service',
                                     'at':c.now,'disclosure':access['receipt'],'opening':r['id']})
            for claimant in (r['device'],r['other']):
                notice(s,claimant,'exposure before contest',c.now,when=access['at'],
                       classes=access['exposed'][target],cost='service',effect='no use or deciding authority')
            for recipient,classes in access['exposed'].items():
                notice(s,recipient,'exposure before contest',c.now,classes=classes,cost='service',
                       atRisk='a pending claimant may know this role',when=access['at'])
    notice(s,target,'claimants in conflict',c.now,hold='no resolution',scope='your return')


@operation('begin-return','contest-return')
def opening(c):
    if c.op=='begin-return' and 'lodging' in c.d:
        c.expect('device proof epoch lodging')
        h=c.d['lodging']
        need(identifier(h) and len(h)==64 and all(i in 'abcdef0123456789' for i in h) and
             h not in c.s['channels'],'one personal objection channel')
    else:
        c.expect('device proof epoch')
    s,target=c.s,c.by
    p=bound_return(c,target,'open')
    k=c.d['device']
    need(integer(c.d['epoch'],1) and c.d['epoch']==p['epoch'],'current epoch required')
    new_device(c,target,k,c.d['proof'],p['epoch'])
    r=s['returns'].get(target)
    if r and r['state']=='complete' and c.op=='contest-return':
        # The return stands. No interval, deadline or deciding office is introduced.
        r['contests'][c.request]={'arrival':c.received,'claim':k,'response':None,
                                   'seq':c.seq,'return':r['act']}
        add_motion(s,target,'contest of completed return',c.received,contest=c.request)
        c.set('open contest to the restored seat',contest=c.request,changed=False)
        return
    if r and r['state']=='open':
        need(k!=r['device'],'already presented')
        p['competing']=True
        dirty(s,target,'competing claims')
        r.update(state='frozen',other=k,second=c.request,arrived=c.received)
        close_help(s,target,r)
        sequester(c,target,r)
        c.keep('held','competing claims remain frozen',standing='no deciding office')
        return
    need(c.op=='begin-return','no return to contest')
    hold(p['loss'] or p['absent'] or p['withdrawn'] or p['uncertain'],'no absent authority')
    c.fresh_after(max(p.get('lossAt',0),p.get('returnAt') or 0,s['activation']['at']))
    s['returns'][target]={'id':c.request,'at':c.now,'state':'open','device':k,'proof':c.d['proof'],
                          'epoch':p['epoch'],'contests':r['contests'] if r else {}}
    if c.d.get('lodging'):
        s['channels'][c.d['lodging']]={'person':target,'opening':c.request,'used':False,
                                        'purpose':'objection only'}
    step=None
    if p['loss'] and not (p['absent'] or p['withdrawn'] or p['uncertain']):
        from .ceremony import prepare
        step=prepare(c,target,'own-return',c.request,c.now,{'opening':c.request})
        s['returns'][target]['replacement']=True
    c.set('return started',opening=c.request,disclosed=False,step=step)


@operation('request-test','resolve-return')
def no_resolver(c):
    c.expect('person')
    target=c.d['person']
    need(target in c.s['people'] and c.s['people'][target]['competing'],'no competing return')
    if c.op=='request-test':
        c.keep('refused','no different result is available',testsRequired=0,freeze='standing')
    else:
        c.keep('fenced','no resolver',freeze='standing')


@operation('answer-contest')
def answer_contest(c):
    acting=c.d.get('answer')=='act'
    c.expect('contest answer act' if acting else 'contest answer')
    who=c.personal(seed=True)
    r=c.s['returns'].get(who)
    need(r and r['state']=='complete' and c.d['answer'] in ('acknowledge','refuse','act'),'personal answer')
    dispute=r['contests'].get(c.d['contest'])
    need(dispute and dispute['response'] is None,'no open contest')
    c.fresh_after(dispute['arrival'])
    response={'act':c.request,'response':c.d['answer'],'at':c.now}
    if acting:
        act=c.s['authority'].get(c.d['act'])
        need(act and act['owner']==who and act['by']==who and act['seq']>dispute['seq']
             and act['at']>=dispute['arrival'],'name your own subsequent signed act')
        response['linked']=c.d['act']
    dispute['response']=response
    add_motion(c.s,who,'answered contest',c.now,contest=c.d['contest'],answer=response)
    c.set('your answer recorded',changed=False)


@operation('return-copy')
def return_copy(c):
    c.expect('opening')
    target=c.by
    r=bound_return(c,target,'open-copy')
    s=c.s
    c.fresh_after(r['at'])
    hold(c.live(r['at']+c.w['returnWindow']) and r['epoch']==s['people'][target]['epoch'],
         'opening needs renewal')
    # A minimal personal extract, attributed at the moment of disclosure.
    data={'asOf':c.now,'through':c.seq,'scope':'your own live stops, holds and means of help',
          'stops':{n:s['no'][n][target] for n in affected(s,target) if target in s['no'][n]},
          'holds':[k for k,v in s['failures'].items()
                   if target in v['protects'] and target not in v['decisions']],
          'positioned':deepcopy(s['help'][target]['positioned']),'notice':'This is not a live feed.'}
    exposed={target:['own stops','holds','assistance']}
    for entry in data['positioned']:
        exposed[entry['by']]=['positioning role']
    s['disclosures'].append({'opening':r['id'],'at':c.now,'view':data,'receipt':c.request,
                             'directed':c.by,'seq':c.seq,
                             'exposed':exposed,'sequestered':False})
    c.set('personal disclosure',copy=data)


@operation('own-return')
def restore(c):
    c.expect('opening')
    target=c.by
    r=bound_return(c,target,'restore')
    s=c.s
    p=s['people'][target]
    c.fresh_after(r['at'])
    hold(c.live(r['at']+c.w['returnWindow']) and r['epoch']==p['epoch'],'opening needs renewal')
    if r.get('replacement'):
        from .ceremony import consume
        consume(c,target,r['id'])
    past=p['absent']
    new_device(c,target,r['device'],r['proof'],p['epoch'])
    interrupted=[{'stage':key,'by':v['by'],'kind':v['kind'],'at':v['at'],
                  'outcome':'retired without effect'}
                 for key,v in s['staged'].items() if v['person']==target and v['status']=='waiting']
    # Only the automatic disposition under a succession ends with it. An
    # actual clearing has its own signed act and is never undone here.
    dispositions={v['act']:k for k,v in s['consequences'].items() if v.get('person')==target
                  and 'atUse' in v and v['choice']['hold']=='end'}
    restored=[]
    for key,v in s['failures'].items():
        prior=v['decisions'].get(target)
        if prior in dispositions:
            restored.append({'hold':key,'transition':prior,'basis':dispositions[prior]})
            del v['decisions'][target]
    previous=replace_device(s,target,r['device'],c.now)
    p.update(absent=None,withdrawn=False,uncertain=False,returnAt=c.now,processing='active')
    for case in s['cases'].values():
        if case.get('person')==target and case['state'] in ('open','provisional','held','pending'):
            case.update(state='superseded by the personal act',closedAt=c.now)
    r.update(state='complete',atReturn=c.now,act=c.request)
    close_help(s,target,r)
    c.action(None,'return',person=target,prior=past,lines=affected(s,target),
             retired=previous,instrument=r['device'],interrupted=interrupted,restoredHolds=restored)
    for line in affected(s,target):
        c.note('returned',person=target,line=line,previous=past)
        s['changes'].append(dict(line=line,kind='personal return',at=c.now,seq=c.seq,
                                  basis=digest(['membership change',c.request]),earlierAgreementCarried=False))
    from .account import telling, bind_telling
    account=telling(c,target,p['accountFrom'])
    account['interrupted']=interrupted
    account['restoredHolds']=restored
    account['acts'].sort(key=lambda row:row['seq'])
    sequence={m['finding']:m['seq'] for m in s['motions'][target] if m['event']=='succession'}
    account['succession']=[{'basis':k,'seq':sequence[v['finding']],'at':v['atUse'],'signedBy':v['by'],'act':v['act'],
                            'attestedBy':s['findings'][v['finding']]['by'],'mode':v['mode']}
                           for k,v in s['consequences'].items() if v.get('person')==target
                           and 'atUse' in v and v['finding'] not in s['privacy'].get(target,{})]
    account['succession'].sort(key=lambda row:row['seq'])
    p['accountFrom']=c.seq
    c.set('returned',declarant=target,helpers=r['helpers'],instrument=r['device'],retired=previous,
          at=c.signed,restored='present authority only',account=account,
          assumption='The seed signed this act. This desk establishes no fact beyond that signature.',
          stopped=[k for k in affected(s,target) if target in s['no'][k]],earlierActs='stand')
    bind_telling(c,target)


@operation('restart-return','cancel-return')
def restart(c):
    c.expect('opening')
    r=bound_return(c,c.by,'restart')
    if c.op=='restart-return':
        hold(c.passed(r['at']+c.w['returnWindow']),'existing opening')
    else:
        c.fresh_after(r['at'])
        r['canceledBy']=c.request
    close_help(c.s,c.by,r)
    r['state']='expired without change'
    c.set('opening closed',authority=False)


@operation('exposure-notice')
def exposure(c):
    c.expect('')
    own=[row for row in c.s['notices'].get(c.by,[]) if row['kind']=='exposure before contest']
    need(own,'no notice at this address')
    c.set('exposure only',events=own,accessGranted=False)
