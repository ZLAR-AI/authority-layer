"""Named, revocable help with the work of receiving requests. No merits vote."""
from .codec import fields, identifier, verifies, digest, integer, unique, require
from .kernel import operation, advance, need, hold, notice, add_motion, protected
from .work import lookup, people, OPEN
from .ceremony import prepare, consume


KINDS=('pending requests','request escalations')


def check(t):
    support=t['roles']['support']
    for p in t['people'].values():
        plan=p['handling']
        require(fields(plan,'standIn agent alert untilMs volume scope slots')
            and (plan['standIn'] is None or plan['standIn'] in support)
            and (plan['agent'] is None or plan['agent'] in support)
            and not (plan['standIn'] and plan['agent']==plan['standIn'])
            and (plan['alert'] is None or plan['alert'] in t['roles']['operator'])
            and integer(plan['untilMs'],t['limits']['calm']+1,t['limits']['maximum'])
            and integer(plan['volume'],1,10000) and unique(plan['scope'],1,test=lambda x:x in KINDS)
            and type(plan['slots']) is list and len(plan['slots'])<=64,'choose bounded handling terms')
        last=0
        for slot in plan['slots']:
            require(fields(slot,'start end') and integer(slot['start'],last+1)
                    and integer(slot['end'],slot['start']+2*t['limits']['tolerance']+1),'separate slots')
            last=slot['end']
        require(bool(plan['slots'])==(p['batching']=='scheduled')==(p['presentation']['when']=='chosen slot'),
                'a scheduled presentation needs chosen times')


def live(c,row):
    p=c.s['people'][row['holder']]
    return row['state']=='active' and c.live(row['until']) and p['epoch']==row['epoch'] and not (
        p['loss'] or p['absent'] or p['competing'] or p['uncertain'] or c.s['no'][row['line']])


def interval(c,who,line,kind):
    if c.s['controls'][line]['claims']:
        return None
    return next((k for k,x in c.s['intervals'].items() if x['holder']==who and x['line']==line
        and kind in x['scope'] and live(c,x)),None)


def end(c,k,why):
    v=c.s['intervals'][k]
    v.update(state=why,ended=c.now)
    for x in c.s['routesPending'].values():
        if x['interval']==k and not x['handled']:
            x['interval']=None
            x['returned']=c.now
    notice(c.s,v['holder'],'temporary handling ended',c.now,reason=why,assignment=k,
           earlierActs=list(v['acts']),pending='your queue',authority=False)


@advance
def lapse(c):
    if not c.s['terms']:
        return
    for k,v in c.s['intervals'].items():
        if v['state']=='pending' and (not c.live(v['until']) or c.s['no'][v['line']] or
                v['epoch']!=c.s['people'][v['holder']]['epoch']):
            end(c,k,'expired or interrupted')
        elif v['state']=='active' and not live(c,v):
            end(c,k,'expired or interrupted')


@operation('offer-handover','accept-handover','handover','recall-handover')
def temporary(c):
    s,d=c.s,c.d
    if c.op=='offer-handover':
        c.expect('line receiver scope until volume')
        who=c.holder()
        chosen=c.t['people'][who]['handling']
        need(d['receiver'] and d['receiver']==chosen['standIn'] and
            unique(d['scope'],1,test=lambda k:k in chosen['scope'])
            and integer(d['until'],c.now+c.w['calm']+2*c.tol+1,c.now+chosen['untilMs'])
            and integer(d['volume'],1,chosen['volume']),'outside handling election')
        need(not s['no'][d['line']],'closed work')
        hold(not s['controls'][d['line']]['claims'],'duress claim outstanding')
        row={**d,'holder':who,'by':c.by,'epoch':s['people'][who]['epoch'],'at':c.now,
             'state':'pending','receiverAct':None,'acts':[],'spent':0}
        s['intervals'][c.request]=row
        step=prepare(c,who,'handover',c.request,c.now,{'offer':c.request})
        c.set('still personal',offer=c.request,step=step)
        return
    c.expect('offer')
    k=d['offer']
    v=s['intervals'].get(k)
    need(v,'no offered interval')
    if c.op=='recall-handover':
        need(c.seat==v['holder'] or c.by==v['receiver'],'your own interval')
        need(v['state'] in ('pending','active'),'no active handling')
        end(c,k,'recalled')
        c.set('ended',pending='your original facility',permission=False)
        return
    hold(not s['controls'][v['line']]['claims'],'duress claim outstanding')
    hold(v['state']=='pending' and c.live(v['until']) and v['epoch']==s['people'][v['holder']]['epoch']
         and not s['no'][v['line']],'no live interval')
    if c.op=='accept-handover':
        need(v['receiver']==c.by and not v['receiverAct'],'named stand-in only')
        c.fresh_after(v['at'])
        v['receiverAct']=c.request
        c.set('accepted, pending the holder',decision=False)
        return
    who=c.holder(v['line'])
    need(who==v['holder'] and c.by==v['by'],'personal appointment')
    hold(v['receiverAct'] and not any(interval(c,who,v['line'],scope) for scope in v['scope']),
         'a bounded, accepted and unoccupied interval is required')
    consume(c,who,k)
    v.update(state='active',activated=c.now,act=c.action(v['line'],'temporary handling',
             person=who,offer=k,scope=v['scope'],until=v['until']))
    c.set('limited handling',until=v['until'],decisions=False,scope=v['scope'])


@operation('field-requests','support-list','handle-request')
def handling(c):
    d,s=c.d,c.s
    if c.op=='field-requests':
        c.expect('holder line')
        who=d['holder']
        c.plan()
        need(who in protected(s,d['line']),'outside declared operation')
        personal=c.t['people'][who]
        plan=personal['handling']
        need(c.by==plan['agent'] and 'pending requests' in plan['scope'],'directly chosen agent only')
        hold(not s['no'][d['line']] and not s['controls'][d['line']]['claims']
             and not any(s['people'][who][key]
             for key in ('loss','absent','competing','uncertain')),'stopped')
        clock=s['activation']['at']
        index=max(0,(c.now-clock)//c.w['period'])
        previous=sum(r.get('count',0) for r in s['assistance'] if r['kind']=='fielded'
                     and r['person']==who and r['period']==index)
        filed=[]
        for a in sorted(s['asks'].values(),key=lambda a:(a['at'],a['id'])):
            if (a['line']==d['line'] and a['state'] in OPEN and who not in a['votes']
                    and who not in a.get('fielded',{}) and previous+len(filed)<plan['volume']):
                a.setdefault('fielded',{})[who]={'act':c.request,'at':c.now,'by':c.by}
                filed.append(a['id'])
        count=len(filed)
        s['assistance'].append({'at':c.now,'kind':'fielded','person':who,'by':c.by,'line':d['line'],
                                'count':count,'act':c.request,'period':index,'items':filed})
        c.set('filed for personal judgment',count=count,permission=False,automated=True)
        return
    k=d['offer']
    v=s['intervals'].get(k)
    need(v and v['receiver']==c.by,'only the designated receiver')
    if not live(c,v):
        add_motion(s,v['holder'],'handling outside the interval',c.now,by=c.by,act=c.request)
        c.keep('refused','no live appointment',authority=False)
        return
    hold(not s['controls'][v['line']]['claims'],'handling unavailable')
    c.fresh_after(v['activated'])
    # A reference obtained elsewhere does not extend the signed list. Escalations
    # beyond the remaining allowance stay with the holder from the outset.
    escalations=[x for _,x in sorted((r['at'],x) for x,r in s['routesPending'].items()
        if r['interval']==k and not r['handled'] and s['asks'][r['ask']]['state']=='asked')]
    cap=v['volume']-v['spent']
    pending=[ref for _,ref in sorted((a['at'],ref) for ref,a in s['asks'].items()
        if a['line']==v['line'] and a['state']=='asked' and v['holder'] not in a['votes']
        and 'pending requests' in v['scope'] and k not in a.get('handled',{}))]
    allowed={'request escalations':escalations[:cap],
             'pending requests':pending[:max(0,cap-len(escalations))]}
    if c.op=='support-list':
        c.expect('offer')
        c.set('limited work',escalations=allowed['request escalations'],
              requests=allowed['pending requests'],decision=False,until=v['until'])
        return
    c.expect('offer item kind')
    item=d['item']
    if d['kind'] not in v['scope'] or item not in allowed[d['kind']]:
        add_motion(s,v['holder'],'handling outside accepted scope',c.now,by=c.by,act=c.request)
        c.keep('refused','bounded work only',authority=False)
        return
    if d['kind']=='request escalations':
        s['routesPending'][item]['handled']=c.request
    else:
        s['asks'][item].setdefault('handled',{})[k]=c.request
    v['spent']+=1
    v['acts'].append({'by':c.by,'act':c.request,'at':c.now,'kind':d['kind'],'item':item})
    if v['spent']==v['volume']:
        end(c,k,'volume reached')
    c.set('filed, no judgment',record=c.request,permission=False)


@operation('escalate-request','escalations','acknowledge-escalation','call-help','load-alerts','handling-account')
def relief(c):
    d,s=c.d,c.s
    if c.op=='load-alerts':
        c.expect('')
        c.require('operator')
        c.set('capacity requested',alerts=[{'kind':'additional capacity requested'}
             for r in s['assistance'] if r.get('alert')==c.by])
        return
    if c.op=='escalate-request':
        c.expect('ask')
        a=lookup(c)
        need(a['by']==c.by and a['state']=='asked' and not s['no'][a['line']],'pending request only')
        # Receipt inquiry only. A no or a challenge to the foundation of an
        # existing order belongs to the appeal proceeding, never this route.
        need(not a.get('escalation'),'one acknowledgment per pending request')
        a['escalation']=c.request
        for who in people(s,a):
            k=interval(c,who,a['line'],'request escalations')
            if k:
                v=s['intervals'][k]
                pending=sum(r['interval']==k and not r['handled'] and s['asks'][r['ask']]['state']=='asked'
                            for r in s['routesPending'].values())
                if pending>=v['volume']-v['spent']:
                    k=None
            s['routesPending'][digest([who,c.request])]={'holder':who,'ask':a['id'],'at':c.now,
                                                         'interval':k,'handled':None}
        c.set('received by the register',permission=False)
        return
    if c.op=='acknowledge-escalation':
        c.expect('item')
        who=c.personal()
        r=s['routesPending'].get(d['item'])
        need(r and r['holder']==who and not r['interval'] and not r['handled']
             and s['asks'][r['ask']]['state']=='asked','pending personal inquiry only')
        c.fresh_after(r['at'])
        r['handled']=c.request
        add_motion(s,who,'inquiry acknowledged',c.now,by=c.by,act=c.request,item=d['item'])
        c.set('acknowledged',permission=False)
        return
    if c.op=='escalations':
        c.expect('')
        who=c.personal()
        c.set('receipt inquiries',pending=[k for k,v in s['routesPending'].items()
            if v['holder']==who and not v['interval'] and not v['handled'] and
            s['asks'][v['ask']]['state']=='asked'])
        return
    if c.op=='handling-account':
        c.expect('')
        who=c.personal()
        hold(s['returns'].get(who,{}).get('state')!='open','use the limited return copy')
        c.set('personal accounting',asOf=c.now,**history(s,who))
        return
    who=c.holder()
    if 'receiver' in d:
        add_motion(s,who,'nomination refused',c.now,act=c.request,by=c.by)
        c.keep('refused','the receiver alone can elect receipt',permission=False)
        return
    c.expect('line mandate')
    chosen=c.t['people'][who]['handling']
    need(c.t['people'][who]['assist'],'not elected')
    receipt=s['interests'].get(d['mandate'])
    if d['mandate'] is not None:
        need(receipt and receipt['person']!=who and not receipt['closed'] and
             receipt['terms']['line']==d['line'] and c.live(receipt['terms']['until']) and
             c.passed(receipt['at']+c.w['calm']),'no current signed capacity')
    pending=sorted((a for a in s['asks'].values() if a['line']==d['line'] and a['state']=='asked'
                    and who not in a['votes'] and not any(a['id'] in v['traffic']
                        for v in s['interests'].values())),key=lambda a:(a['at'],a['id']))
    moved=[]
    if receipt:
        for a in pending:
            if accepts(c,d['mandate'],a):
                charge_receiver(c,d['mandate'],a)
                moved.append(a['id'])
    row={'kind':'capacity request','person':who,'line':d['line'],'at':c.now,'by':c.by,
         'act':c.request,'alert':chosen['alert'],'disposition':'chosen receipt' if moved else 'absorbed',
         'mandate':d['mandate'],'count':len(moved),'items':moved,'absorbed':len(pending)-len(moved),
         'additionalCapacityProven':False,'coverage':'Local receipt counts only. Work and outside load unknown.'}
    s['assistance'].append(row)
    c.set('limited help',disposition=row['disposition'],moved=len(moved),alertFiled=bool(row['alert']),
          finding='additional capacity unproved',permission=False)


def history(s,person):
    return {'coverage':'Your local account only. Other receiver loads and outside diversions are unknown.',
            'handling':[{'state':v['state'],'scope':v['scope'],'line':v['line'],'until':v['until'],
                         'spent':v['spent'],'acts':v['acts'],'receiver':v['receiver']}
                     for v in s['intervals'].values() if v['holder']==person],
            'relief':[r for r in s['assistance'] if r['person']==person],
            'received':[{'mandate':k,'terms':v['terms'],'handled':v['traffic'],'ended':v['closed'],
                         'loads':v['loads'],'stopped':v.get('stopped')}
                        for k,v in s['interests'].items() if v['person']==person]}


def accepts(c,key,a):
    """Both the source and the helper must use the same receipt budget."""
    v=c.s['interests'][key]
    t=v['terms']
    p=c.s['people'][v['person']]
    if (v['closed'] or not c.live(t['until']) or not c.passed(v['at']+c.w['calm'])
            or p['epoch']!=v['epoch'] or p['loss'] or p['absent'] or p['competing'] or p['uncertain']
            or c.s['no'][a['line']] or a['state']!='asked' or a['line']!=t['line']
            or v['person'] in people(c.s,a)
            or a['by'] not in t['sources'] or len(v['traffic'])>=t['volume']):
        return False
    # No second transfer of the same work, even on another signed mandate.
    if any(a['id'] in r['traffic'] for r in c.s['interests'].values()):
        return False
    return sum(not c.passed(x['at']+t['windowMs']) for x in v['loads']) < t['burst']


def charge_receiver(c,key,a):
    v=c.s['interests'][key]
    v['traffic'].append(a['id'])
    v['loads'].append(dict(ask=a['id'],at=c.now,act=c.request,via=c.op,answer=None))
    notice(c.s,v['person'],'chosen receipt',c.now,request=a['id'],authority=False)


@operation('pressure-terms','end-pressure','receive-pressure','answer-pressure')
def pressure(c):
    from .terms import keyset
    d,s=c.d,c.s
    if c.op=='pressure-terms':
        explicit='burst' in d or 'windowMs' in d
        c.expect('line sources volume until'+(' burst windowMs' if explicit else ''))
        person=c.personal()
        c.plan()
        need(c.t['people'][person]['pressure'] and keyset(d['sources'],1)
             and set(d['sources'])<=set(c.t['roles']['agent']) and integer(d['volume'],1)
             and integer(d['until'],1) and c.live(d['until']-c.w['calm'])
             and person not in protected(s,d['line']),'no personal mandate')
        t={**d}
        if explicit:
            need(integer(t['burst'],1,t['volume']) and integer(t['windowMs'],1),
                 'state the burst and rolling window')
        else:
            # A single total can all arrive at once. No additional burst limit was chosen.
            t.update(burst=d['volume'],windowMs=c.w['period'])
        # One destination for each line and source. There is no under-load
        # choice among eligible recipients, including after the first cap binds.
        need(not any(not v['closed'] and c.live(v['terms']['until'])
                     and v['terms']['line']==d['line'] and (v['person']==person
                         or set(t['sources']) & set(v['terms']['sources']))
                     for v in s['interests'].values()),'overlapping receipt terms')
        s['interests'][c.request]={'person':person,'terms':t,'traffic':[],'loads':[],
                 'closed':False,'at':c.now,'epoch':s['people'][person]['epoch']}
        c.set('receipt only',mandate=c.request,proxy=False)
        return
    if c.op=='receive-pressure' and 'predictedCompliance' in d and c.role('operator'):
        s['assistance'].append(dict(kind='selection refused',at=c.now,by=c.by,
                                    person=None,act=c.request,count=0))
        c.keep('refused','selection by predicted compliance is forbidden',permission=False)
        return
    key=d['mandate']
    v=s['interests'].get(key)
    if c.op=='end-pressure':
        c.expect('mandate')
        need(v and c.seat==v['person'] and not v['closed'],'own live mandate')
        v.update(closed=True,stopped=dict(at=c.received,act=c.request,by=c.by))
        c.set('ended',demand='absorbed',fee=0)
        return
    c.expect('mandate ask')
    a=lookup(c)
    if c.op=='answer-pressure':
        who=c.personal()
        need(v and who==v['person'] and not v['closed'] and c.live(v['terms']['until'])
             and s['people'][who]['epoch']==v['epoch'] and a['state']=='asked'
             and who not in people(s,a) and not s['no'][a['line']],'own current receipt only')
        row=next((r for r in v['loads'] if r['ask']==a['id']),None)
        need(row and not row['answer'],'one acknowledgment only')
        c.fresh_after(row['at'])
        row['answer']=dict(at=c.now,by=c.by,act=c.request,authority=False)
        c.set('your acknowledgment only',**row['answer'])
        return
    need(a['by']==c.by and v and accepts(c,key,a),'outside the received scope')
    charge_receiver(c,key,a)
    c.set('notification only',permission=False)


@operation('report-diversion','challenge-diversion','service-pressure')
def diversion(c):
    """Examine existing facts. This route cannot send even a suggestion."""
    s,d=c.s,c.d
    if c.op=='service-pressure':
        c.expect('')
        c.require('operator')
        reports=[v for v in s['assistance'] if v['kind']=='reported diversion']
        c.set('aggregate local counts only',
              coverage='Local receipts and reports. Outside loads and added capacity are unknown.',
              chosen=sum(len(v['traffic']) for v in s['interests'].values()),
              diversionsReported=len(reports),challenged=sum(bool(v['challenge']) for v in reports),
              steeringRefused=sum(v['kind']=='selection refused' for v in s['assistance']),
              absorbedAtCalls=sum(v.get('absorbed',0) for v in s['assistance']))
        return
    person=c.personal()
    if c.op=='challenge-diversion':
        c.expect('report')
        row=next((x for x in s['assistance'] if x['kind']=='reported diversion'
                  and x['person']==person and x['act']==d['report']),None)
        need(row and not row['challenge'],'own unchallenged report')
        row['challenge']=dict(by=c.by,act=c.request,at=c.now)
        c.set('disputed',authority=False)
        return
    c.expect('kind occurrence service')
    proof=d['service']
    need(d['kind'] in ('copied','suggested name','referral') and identifier(d['occurrence']),
         'name a reported diversion')
    body=dict(book=c.book,recipient=person,kind=d['kind'],occurrence=d['occurrence'])
    need(proof is None or (fields(proof,'by kind body signature')
         and proof['by'] in c.t['roles']['operator'] and proof['body']==body
         and verifies(proof,proof['by'],'diversion-record')),'operator acknowledgment mismatch')
    need(not any(v['kind']=='reported diversion' and v['person']==person and
                 v['occurrence']==d['occurrence'] for v in s['assistance']),'already reported')
    row=dict(person=person,at=c.now,act=c.request,by=c.by,kind='reported diversion',
             form=d['kind'],occurrence=d['occurrence'],operator=proof['by'] if proof else None,
             challenge=None,count=1,authority=False)
    s['assistance'].append(row)
    c.set('reported by receiver',report=c.request,acknowledged=bool(proof),authority=False)
