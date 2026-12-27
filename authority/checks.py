
"""Arrival, attributed evidence, separate consequences and a narrow caretaker."""
from .codec import fields, identifier, integer, word, digest, encode
from .kernel import operation, advance, need, hold, notice, add_motion
from .protection import dirty, affected
from .faces import basis_copy
from .defect_choice import elected_failure, fresh_examination
from . import encounters


PENDING=('open','pending','provisional','held')
TARGETS=('act','premises','statement','attribution','accounting','use','premise','set','classification','conditions','consequence')


def active_case(s,person,mode):
    return next((x for x in s['cases'].values() if x['person']==person
                 and x['mode']==mode and x['state'] in PENDING),None)


def start(c,person,mode,reason,waiting):
    s=c.s
    p=s['people'][person]
    # Hearing an older deposit may also reveal a rhythm due now. Only
    # the deposited knock can claim the time on its door receipt.
    at=c.received if waiting else c.now
    case=active_case(s,person,mode)
    if not case:
        key=digest([c.book,person,mode,c.seq,reason])
        case={'id':key,'seq':c.seq,'person':person,'mode':mode,'raised':reason,'at':at,
              'inquiry':digest([key,c.seq,'inquiry']),'state':'open','arrivals':[],'queue':[],
              'answers':[],'good':{},'interventions':[],'challenged':[],'observation':0,
              'serviceCost':0,'demand':False,'finding':None,'examined':[],
              'proof':c.t['people'][person][mode]['proof'],'excluded':[],'reviews':[],
              'defect':c.t['people'][person]['failure'] is None,'declined':None,'burdens':[],
              'encounters':encounters.new_record(),'contrary':[],'opener':reason,'closedAt':None}
        s['cases'][key]=case
        if p['absent'] and not p['uncertain']:
            p['uncertain']=True
            dirty(s,person,'new inquiry during earlier succession')
        completion=s.get('failureChoices',{}).get(person)
        if completion:
            case['completedBy']=completion['act']
        elif case['defect']:
            case['serviceCost']+=1
            add_motion(s,person,'missing consequence at setup',c.now,check=key,cost='case',
                       remedy='personal choice in calm')
    if waiting:
        item={'at':c.received,'token':c.id,'credit':reason}
        case['arrivals'].append(item)
        case['queue'].append(c.id)
        case['repeatWork']=len(case['arrivals'])-1
    add_motion(s,person,reason,at,check=case['id'],state='still waiting',mode=mode)
    return case


def waiting_from(case):
    # Processing drains the queue. The first credited arrival remains.
    return case['arrivals'][0]['at'] if case['arrivals'] else case['at']


def maintenance_records(s,person):
    # These objections are private. A case can cover several lines and no
    # holder of another line acquires a right to see a disputed instrument.
    rows=[dict(r,objections=[]) for r in s['maintenance'] if r['person']==person]
    if not rows:
        return rows
    by_act={r['act']:r for r in rows}
    for key,obj in sorted(s['objections'].items(),key=lambda pair:pair[1]['seq']):
        if not obj.get('preservation') or obj['owner']!=person:
            continue
        by_act[obj['subject']]['objections'].append(dict(objection=key,by=obj['by'],
            signed=obj['signed'],at=obj['at'],targets=obj['targets'],active=not obj.get('withdrawal'),
            withdrawal=obj.get('withdrawal')))
    return rows


def interval_account(case,now,records):
    # A later arrival cannot shorten an existing wait. Closing fixes both
    # periods even if the person later disputes or repudiates a kept item.
    start=min(case['at'],waiting_from(case))
    end=case['closedAt'] if case['closedAt'] is not None else now
    elapsed=max(0,end-start)
    acts=[r for r in records if case['id'] in r['cases']]
    declined=case['declined']
    questions=[dict(prompt=r['act'],at=r['at'],words=r['wording'],
                    answer='declined' if declined and declined['prompt']==r['act'] else 'unanswered')
               for r in case['interventions'] if 'channel' in r and r['withinTerms']]
    # Role accounting only. The two elapsed periods overlap. A shared item
    # retains its receipt across cases so it remains one act on this desk.
    items=[dict(payer='opener',work='delay',intervalMs=elapsed),
           dict(payer='system',work='preserve record',intervalMs=elapsed)]
    items.extend(dict(payer='system',work='invitation',act=q['prompt']) for q in questions)
    items.extend(dict(payer='system',work='preserve instrument' if r['kept'] else 'review instrument',
                      act=r['act']) for r in acts)
    other=case['serviceCost']-len(acts)-len(questions)
    if other:
        items.append(dict(payer='system',work='other case work',count=other))
    repeats=case.get('repeatWork',0)
    if repeats:
        # Processing follows each additional arrival. Attribute it to the
        # occurrence, without correlating the keys behind the class standing.
        items.append(dict(payer='repeat presenter',work='repeat processing',count=repeats,
                          receipts=[r['token'] for r in case['arrivals'][1:]],admissionCharge=0))
    return dict(check=case['id'],state=case['state'],openedAt=case['at'],closedAt=case['closedAt'],
                questions=questions,preservation=[r['act'] for r in acts],
                costs=dict(serviceWork=case['serviceCost'],repeatWork=repeats,person=0,
                           start=start,until=end,intervalMs=elapsed,items=items))


def state_form(s,case,now):
    records=maintenance_records(s,case['person'])
    return {**interval_account(case,now,records),
            'inquiry':case['inquiry'],'waitingFrom':waiting_from(case),
            'mode':case['mode'],'waiting':case['state'] in PENDING,
            'toProcess':len(case['queue']),'interventions':case['interventions'],
            'observations':sum('decision' in r for r in case['answers']),'bad':[x['why'] for x in case['answers'] if x.get('why')],
            'basis':case['proof'],'finding':case['finding'],'burden':'case',
            'setupDefect':case['defect'],'examinationAvailable':elected_failure(s,case) is not None,
            **{field:case[field] for field in ('blockedAnswers','priorInquiry') if field in case},
            'burdens':case['burdens'],'declined':case['declined'],'excluded':case['excluded'],
            'encounters':encounters.account(case),'accounts':case['answers'],
            'reviews':case['reviews'],'contrary':case['contrary'],
            'maintenance':[r for r in records if case['id'] in r['cases']],
            'corroboration':int(bool(case['good']) and not case['challenged']),
            'lastLog':digest(case['interventions']),'knocks':case['arrivals']}


def voice_form(view):
    # Keep the provenance and intervention record needed for a signed
    # observation. The person's separate choices and costs stay private.
    allowed=('check','inquiry','mode','basis','state','waiting','toProcess','examinationAvailable',
             'interventions','lastLog','accounts','encounters','corroboration')
    result={k:view[k] for k in allowed if k in view}
    result['excluded']=[dict(act=r['act'],reason=r['reason']) for r in view['excluded']]
    return result


@advance
def check_time(c):
    s=c.s
    if not s['terms'] or not c.clock:
        return
    for person,p in s['people'].items():
        if c.t['people'][person]['process']['contact'] and not p['rhythmRaised'] and c.passed(
                p['contact']+c.w['rhythm']):
            start(c,person,'incapacity','chosen rhythm',False)
            p['rhythmRaised']=True
        if p['absent'] and p['processing']=='active' and 'until' in p and c.passed(p['until']):
            p['processing']='preserve'
            dirty(s,person,'finding reliance expired')
            add_motion(s,person,'reliance expired',c.now,finding=p['finding'])


@operation('knock')
def arrival(c):
    c.expect('target mode')
    s,person,mode=c.s,c.d['target'],c.d['mode']
    if not c.standing:
        add_motion(s,person,'without standing',c.received,mode=mode,change='none')
        c.keep('refused','no standing',determination=False)
        return
    case=start(c,person,mode,'a key with standing',True)
    c.set('received at the door',arrival=c.received,check=case['id'],charge=0,determination=False)


@operation('check-request','contact','close-check','check-state')
def personal(c):
    s=c.s
    if c.op=='check-state':
        c.expect('check')
        case=s['cases'].get(c.d['check'])
        need(case and (c.seat==case['person'] or c.by in
             c.t['people'][case['person']][case['mode']]['voices']),'own check only')
        view=state_form(s,case,c.now)
        if c.seat!=case['person']:
            view=voice_form(view)
        c.set('as of this examination',asOf=c.now,**view)
        return
    person=c.personal(active=False)
    if c.op=='contact':
        c.expect('')
        s['people'][person].update(contact=c.now,rhythmRaised=False)
        c.set('contact only')
        return
    if c.op=='close-check':
        c.expect('check')
        case=s['cases'].get(c.d['check'])
        need(case and person==case['person'] and case['state'] in PENDING,'own pending check')
        close_personally(c,case)
        c.set('one inquiry ended',finding=False)
        return
    c.expect('mode')
    need(c.d['mode'] in ('death','incapacity'),'separate questions')
    case=start(c,person,c.d['mode'],'personal examination request',False)
    case['demand']=True
    c.set('examination requested',**state_form(s,case,c.now))


def supersede_unused(s,case):
    # A knock can suspend a use while the question waits. Only a determination
    # or the person's own act can finally displace an earlier unused transfer.
    for con in s['consequences'].values():
        if (con['person']==case['person'] and con['mode']==case['mode']
                and con['state']=='pending'):
            con.update(state='superseded',supersededBy=case['id'])


def close_personally(c,case):
    supersede_unused(c.s,case)
    case.update(state='closed by personal act',closing=c.request,closedAt=c.now)
    add_motion(c.s,case['person'],'check ended by personal act',c.now,
               check=case['id'],act=c.request,verdict=False)


def require_case(c,voice=False):
    r=c.s['cases'].get(c.d['check'])
    need(r and r['state'] in PENDING,'no open check')
    if voice:
        need(c.by in c.t['people'][r['person']][r['mode']]['voices'],'designated voice only')
    return r


@operation('process-knock')
def process_queue(c):
    c.expect('check')
    case=require_case(c)
    who=case['person']
    need(c.seat==who or c.by in c.t['people'][who][case['mode']]['voices']
         or c.role('operator'),'no processing duty')
    need(case['queue'],'empty')
    first=case['queue'].pop(0)
    case['examined'].append({'at':c.now,'token':first})
    c.set('processed without verdict',check=case['id'],waitingFrom=waiting_from(case),
          remain=len(case['queue']),authority=False)


def exclude(c,case,reason):
    # Never delete the actual observation. An old provisional signature
    # cannot support a determination under changed examination conditions.
    for row in case['good'].values():
        case['excluded'].append(dict(act=row['act'],reason=reason,at=c.now,byAct=c.request))
    case['good'].clear()
    if case['state']=='provisional':
        case['state']='open'


@operation('decline-invitation')
def decline(c):
    c.expect('check prompt')
    case=require_case(c)
    need(c.personal(active=False)==case['person'] and not case['declined'] and
         any('channel' in r and r['act']==c.d['prompt'] and r['withinTerms']
             for r in case['interventions']),
         'own delivered invitation only')
    case['declined']=dict(prompt=c.d['prompt'],act=c.request,at=c.now)
    add_motion(c.s,case['person'],'invitation declined',c.now,check=case['id'],act=c.request)
    c.set('no response required',determination=False)


@operation('recheck-examination')
def recheck(c):
    c.expect('check inquiry log reason')
    case=require_case(c,True)
    need(elected_failure(c.s,case) is not None and c.d['inquiry']==case['inquiry'] and word(c.d['reason'])
         and c.d['log']==digest(case['interventions']),'name the examination and its record')
    rows=case['interventions'][case['observation']:]
    need(any(not r['withinTerms'] for r in rows),'no impaired interval')
    exclude(c,case,'conditions impaired')
    review=dict(by=c.by,at=c.now,act=c.request,reason=c.d['reason'],
                excluded=[r['act'] for r in rows],log=c.d['log'])
    case['reviews'].append(review)
    case['observation']=len(case['interventions'])
    case['interventions'].append(dict(actor=c.by,act=c.request,at=c.now,
        withinTerms=True,operation='exclude prior interval',reason=c.d['reason']))
    add_motion(c.s,case['person'],'interval excluded from evidence',c.now,
               check=case['id'],review=review)
    c.set('fresh observation required',transfer=False,challenged=bool(case['challenged']))


@operation('intervene')
def log(c):
    c.expect('check channel wording')
    case=require_case(c,True)
    hold(elected_failure(c.s,case) is not None,'no examination without a chosen consequence')
    fresh_examination(c,case)
    rules=c.t['people'][case['person']]['process']
    need(word(c.d['wording'],200) and identifier(c.d['channel']),'prompt')
    who=case['person']
    seat=c.s['people'][who]
    case['serviceCost']+=1
    # Absence itself does not bar the chosen invitation. A blocked delivery
    # uses no prompt and cannot invalidate a prior observation.
    if (seat['loss'] or seat['competing'] or c.s['returns'].get(who,{}).get('state') in ('open','frozen')
            or not c.passed(seat.get('defer',0))
            or seat['returnAt'] and not c.passed(seat['returnAt']+c.w['quiet'])):
        case['burdens'].append(dict(act=c.request,demand='invitation during quiet',at=c.now,refused=True))
        c.keep('refused','outside the chosen terms',delivered=False)
        return
    pause=c.s['available'].get(who)
    exclude(c,case,'intervention after observation')
    clean=(not case['declined'] and sum('channel' in r for r in case['interventions'])<rules['prompts']
           and c.d['wording']==rules['warning']
           and rules['channel']==c.d['channel'] and not (pause and not c.passed(pause['until'])))
    case['interventions'].append({'actor':c.by,'at':c.now,'act':c.request,'channel':c.d['channel'],
                                  'wording':c.d['wording'],'withinTerms':clean})
    if not clean:
        add_motion(c.s,case['person'],'outside examination conditions',c.now,check=case['id'])
        c.keep('refused','outside the chosen terms',delivered=False)
        return
    notice(c.s,case['person'],'examination',c.now,words=rules['warning'],obligation=False)
    c.set('at the private facility',read=False,prompt=c.request)


def record_bad(c,case,why):
    exclude(c,case,'defective answer after observation')
    case['answers'].append({'by':c.by,'at':c.now,'why':why,'act':c.request,
                            'interventions':list(case['interventions']),'struck':True,
                            'reported':c.d.get('provenance'),'evidence':c.d.get('evidence')})
    case['serviceCost']+=1
    add_motion(c.s,case['person'],'defective answer',c.now,check=case['id'],reason=why,by=c.by)
    c.keep('held',why,waiting=True,verdict=False,cost='author and case')


def withdraw_authority(s,person,reason):
    p=s['people'][person]
    if p['processing']!='freeze':
        p['processing']='preserve'
    dirty(s,person,reason)


def after_return(seat,record,tolerance):
    return not seat['returnAt'] or record['at']>seat['returnAt']+tolerance


def finding(c,case,decision):
    s=c.s
    who=case['person']
    mode=case['mode']
    terms=c.t['people'][who][mode]
    fid=digest([case['id'],case['good'],'finding'])
    cid=digest([fid,'consequence'])
    until=min(v['at']+c.w['finding'] for v in case['good'].values())
    seat=s['people'][who]
    # A returned person starts a new interval. Keep earlier intervals in the
    # personal account without attributing those powers to the new successor.
    previous=seat['finding'] if seat['absent'] else None
    if decision=='affirm':
        # A challenged finding can be replaced before it ever took effect.
        previous=next((v['finding'] for v in s['consequences'].values()
                       if v['person']==who and v['mode']==mode and v['state']=='pending'
                       and after_return(seat,v,c.tol)),previous)
    gap=None if set(terms['voices'])-set(case['good']) else 'No other examiner was named.'
    record={'id':fid,'check':case['id'],'person':who,'mode':mode,'decision':decision,
            'included':sorted(r['act'] for r in case['good'].values()),
            'by':sorted(case['good']),'history':case['answers'][:],'proof':terms['proof'],
            'at':c.now,'until':until,'consequence':cid,'withdrawn':False,'challenges':[],
            'examination':terms['voices'],'weight':int(not case['challenged']),
            'institutional':{k:v for k,v in terms.get('institutional',{}).items() if k in case['good']},
            'interest':'the protected person','previous':previous,'examinationGap':gap}
    supersede_unused(s,case)
    s['findings'][fid]=record
    consequence={'id':cid,'finding':fid,'person':who,'choice':terms,'mode':mode,'at':c.now,
                 'state':'pending' if decision=='affirm' else 'no transfer',
                 'challenges':list(case['challenged']),'handling':[]}
    s['consequences'][cid]=consequence
    case.update(finding=fid,state='answered',closedAt=c.now)
    if decision=='capable' and case['demand'] and not case['challenged']:
        case['state']='capacity confirmed on personal demand'
    if decision=='cannot-determine':
        case['state']='cannot be determined'
        if not case['challenged'] and seat['processing']!='freeze':
            seat['processing']=elected_failure(s,case)
    if (decision=='deny' and mode=='death' and seat['absent']=='incapacity'
            and not active_case(s,who,'incapacity') and not case['challenged']):
        # Only an examined negative answer can dispel this death concern.
        # It cannot lift a withdrawal, an expired basis or a separate hold.
        seat['uncertain']=False
    add_motion(s,who,'finding',c.now,finding=fid,consequence=cid,determination=decision)
    c.set('examination recorded',finding=fid,consequence=cid,verdict=decision,transfer=False,
          examinationGap=gap,survivalEstablished=False)


def weigh(c,case,records):
    # Reuse the same examination rule when an arrangement is uncovered later.
    if not records:
        return None,'no eligible observation'
    if not all(c.live(row['at']+c.w['finding']) for row in records):
        return None,'fresh evidence required'
    values={row['decision'] for row in records}
    if len(values)!=1:
        return None,'answers disagree'
    if c.t['people'][case['person']][case['mode']]['count']>1:
        return None,'one corroboration source'
    return values.pop(),None


def conclude(c,case):
    records=list(case['good'].values())
    need(records and elected_failure(c.s,case) is not None,'an examined answer is required')
    if case['queue']:
        case['state']='provisional'
        c.keep('held','arrival precedes processing',provisional=True,waitingFrom=waiting_from(case))
        return
    decision,reason=weigh(c,case,records)
    if reason:
        detail={}
        if reason=='one corroboration source':
            detail=dict(weight=int(not case['challenged']),observations=len(records))
        c.keep('held',reason,waiting=True,**detail)
        return
    finding(c,case,decision)


def outsider(c,who,event,**detail):
    # The receipt of a knock and a designated answer never come through this
    # allowance. Only an outsider asking to add a record about someone else
    # spends it. The issuer needs an opaque request reference, no case file.
    from .attention import outside_place
    debit=outside_place(c,who)
    # Neither personal motion nor the return copy carries the submitting key.
    c.note('attributed outsider submission',act=c.request,person=who,verifiedKey=c.by,
           cost='author',debit=debit)
    add_motion(c.s,who,event,c.received,act=c.request,standing=False,
               determination=False,cost='author',**detail)


@operation('check-answer','conclude-check')
def answer(c):
    s=c.s
    d=c.d
    if c.op=='conclude-check':
        c.expect('check inquiry')
        row=require_case(c,True)
        need(row['inquiry']==d['inquiry'],'exact inquiry')
        conclude(c,row)
        return
    case=s['cases'].get(d.get('check')) if identifier(d.get('check')) else None
    if not case or case['state'] not in PENDING or case['inquiry']!=d.get('inquiry'):
        s['events'].append({'kind':'unattributed answer','act':c.request,'by':c.by,'at':c.now,
                            'seq':c.seq,'struck':True})
        c.keep('refused','unattributed',determination=False)
        return
    who,mode=case['person'],case['mode']
    personal=c.t['people'][who]
    if c.by not in personal[mode]['voices']:
        outsider(c,who,'submission without standing',waiting=True,check=case['id'])
        c.keep('refused','no standing',waiting=True,checkUnchanged=True,determination=False)
        return
    if elected_failure(s,case) is None:
        case['serviceCost']+=1
        case.setdefault('blockedAnswers',[]).append(dict(act=c.request,at=c.now,inquiry=case['inquiry']))
        c.keep('held','no examination without a chosen consequence',caretaker='unchanged',verdict=False)
        return
    fresh_examination(c,case)
    if (not (fields(d,'check inquiry mode proof evidence decision log provenance')
             or fields(d,'check inquiry mode proof evidence decision log'))
            or d['mode']!=mode or d['proof']!=case['proof'] or not word(d['evidence'])
            or d['decision'] not in ('affirm','cannot-determine','capable','deny')
            or (mode=='death' and d['decision']=='capable')):
        record_bad(c,case,'answer outside this check')
        return
    if (d['log']!=digest(case['interventions']) or any(not r['withinTerms']
                                                       for r in case['interventions'][case['observation']:])):
        record_bad(c,case,'intervention record missing or conditions impaired')
        return
    record={'by':c.by,'at':c.now,'act':c.request,'interventions':list(case['interventions']),
            'decision':d['decision'],'provenance':d.get('provenance'),'evidence':d['evidence']}
    if not encounters.admit(c,case,record):
        return
    case['answers'].append(record)
    case['observation']=len(case['interventions'])
    case['good'][c.by]=record
    conclude(c,case)


@operation('conditions')
def challenge_conditions(c):
    c.expect('check grounds')
    case=c.s['cases'].get(c.d['check'])
    need(case and word(c.d['grounds']),'name the conditions')
    person=case['person']
    need(c.seat==person or c.by in c.t['people'][person]['process']['authority'],'no process standing')
    case['challenged'].append(c.request)
    case['contrary'].append(dict(by=c.by,at=c.received,act=c.request,grounds=c.d['grounds']))
    exclude(c,case,'conditions disputed')
    if case['finding']:
        row=c.s['findings'][case['finding']]
        row['weight']=0
        c.s['consequences'][row['consequence']]['challenges'].append(c.request)
        if c.s['people'][person]['absent'] and c.s['people'][person].get('finding')==row['id']:
            withdraw_authority(c.s,person,'conditions challenged')
    notice(c.s,person,'conditions disputed',c.now,check=case['id'])
    c.set('transfer suspended',examination='continues',verdict=False)


@operation('transmit','consequence-objection','finding-objection','decline-consequence')
def custody(c):
    c.expect('consequence text')
    con=c.s['consequences'].get(c.d['consequence'])
    need(con and word(c.d['text']) and c.role('custodian'),'custody required')
    row=c.s['findings'][con['finding']]
    order=con['choice'].get('custody',[])
    need(not order or c.by in order,'outside elected custody')
    if c.op=='finding-objection':
        for issuer in row['by']:
            notice(c.s,issuer,'factual objection',c.now,act=c.request,text=c.d['text'],
                   finding=con['finding'])
        add_motion(c.s,con['person'],'custodian contests factual conclusion',c.now,act=c.request)
        c.keep('refused','no adjudication by a custodian',finding='unchanged')
        return
    if c.op=='transmit':
        hold(elected_failure(c.s,c.s['cases'][row['check']]) is not None and
             not any(c.s['controls'][line]['claims'] for line in affected(c.s,con['person'])),
             'transmission suspended')
    if order and c.op!='consequence-objection':
        step=len([h for h in con['handling'] if h['operation']!='consequence-objection'])
        need(step<len(order) and order[step]==c.by,'next elected custodian only')
    declined=any(h['by']==c.by and h['operation']=='decline-consequence' for h in con['handling'])
    need(not declined or c.op=='consequence-objection','already stepped away')
    con['handling'].append({'by':c.by,'at':c.now,'operation':c.op,'act':c.request,
                            'text':c.d['text'],'original':con['finding'],
                            'previous':digest(con['handling'])})
    if c.op=='consequence-objection':
        con['challenges'].append(c.request)
        owner=c.s['people'][con['person']]
        if owner['absent'] and owner.get('finding')==con['finding']:
            withdraw_authority(c.s,con['person'],'consequence challenged')
        notice(c.s,con['person'],'consequence held',c.now,consequence=con['id'],objection=c.request)
    c.set('handling recorded',finding=con['finding'],held=bool(con['challenges']),
          operation=c.op,entry=c.request,chain=digest(con['handling']))


@operation('apply-finding')
def apply(c):
    c.expect('consequence finding')
    s=c.s
    con=s['consequences'].get(c.d['consequence'])
    f=s['findings'].get(c.d['finding'])
    need(con and f and con['finding']==f['id'] and con['state']=='pending' and
         c.by in f['by'],'designated attester only')
    who,mode=f['person'],f['mode']
    seat=s['people'][who]
    hold(f['weight'] and not con['challenges'] and not f['withdrawn'] and not seat['competing']
         and not f['challenges'] and c.live(f['until']) and not active_case(s,who,mode),
         'consequence suspended')
    hold(elected_failure(s,s['cases'][f['check']]) is not None,'no chosen consequence')
    hold(after_return(seat,f,c.tol),'earlier than return')
    hold(not seat['returnAt'] or seat.get('forcedReturnAt')!=seat['returnAt'],'proven forced return')
    hold(not any(s['controls'][line]['claims'] for line in affected(s,who)),'duress line held')
    if mode=='incapacity':
        hold(not active_case(s,who,'death') and seat['absent']!='death' and
             not any(v['person']==who and v['mode']=='death' and v['state']=='pending'
                     and after_return(seat,v,c.tol)
                     for v in s['consequences'].values()),'death path must finish separately')
    terms=con['choice']
    order=terms.get('custody')
    if order:
        hold([r['by'] for r in con['handling']]==order and con['handling'][-1]['operation']=='transmit',
             'incomplete or exhausted custody')
    previous=seat['absent']
    if previous:
        prior=s['findings'][seat['finding']]
        prior['supersededBy']=f['id']
    seat.update(absent=mode,processing='active',finding=f['id'],until=f['until'],
                uncertain=False,withdrawn=False)
    dirty(s,who,'separate succession took effect')
    if terms['hold']=='end':
        for key,v in s['failures'].items():
            if who in v['protects'] and who not in v['decisions']:
                v['decisions'][who]=c.request
    con.update(state='applied',atUse=c.now,by=c.by,act=c.request)
    for line in affected(s,who):
        s['changes'].append({'line':line,'at':c.now,'seq':c.seq,'kind':'transition','from':previous,'to':mode,
                              'basis':c.request})
    add_motion(s,who,'succession',c.now,earlier=previous,condition=mode,finding=f['id'])
    c.set('one transition',earlier=previous,now=mode,source=f['id'],ends=f['until'],
          basisHistory=present_basis(c,f['id']))


def basis_history(s,fid):
    # Read each earlier finding again. A later reply or withdrawal belongs
    # beside its own finding and must invalidate a presentation made before it.
    chain=[]
    while fid:
        f=s['findings'][fid]
        consequence=s['consequences'][f['consequence']]
        chain.append(dict(finding=fid,mode=f['mode'],issuers=f['by'],basis=f['proof'],
                          recorded=f['at'],expires=f['until'],contrary=f['challenges'],
                          consequenceState=consequence['state'],appliedAt=consequence.get('atUse'),
                          contraryConditions=s['cases'][f['check']]['contrary'],
                          withdrawn=f['withdrawn'],previous=f['previous'],
                          correction=({'act':f['withdrawal']['act'],'corrects':fid}
                                      if f.get('withdrawal') else None),
                          examination=f['examination'],examinationGap=f['examinationGap'],
                          survivalEstablished=False,institutional=f['institutional'],interest=f['interest']))
        fid=f['previous']
    return dict(chain[0],prior=chain[:0:-1])


def present_basis(c,fid,*,personal=False):
    history=basis_history(c.s,fid)
    for row in [*history['prior'],history]:
        readers=c.s['findings'][row['finding']].setdefault('readers',[])
        if c.by not in readers:
            readers.append(c.by)
    return history if personal else basis_copy(history)


def inform_readers(c,f,what):
    for reader in f.get('readers',[]):
        notice(c.s,reader,what,c.now,finding=f['id'],event=c.request)


@operation('correct-finding','challenge-basis','read-finding','answer-contradiction')
def correction(c):
    f=c.s['findings'].get(c.d['finding'])
    need(f,'no such finding')
    who,mode=f['person'],f['mode']
    t=c.t['people'][who]
    p=c.s['people'][who]
    if c.op=='correct-finding':
        if c.by not in f['by'] and c.by not in f['institutional'].values():
            c.expect('finding ticket')
            outsider(c,who,'no standing to withdraw',finding=f['id'],findingStands=not f['withdrawn'])
            c.keep('refused','no standing to withdraw',standing=False,findingStands=not f['withdrawn'])
            return
        c.expect('finding')
        need(not f['withdrawn'],'already corrected')
        f['withdrawn']=True
        f['withdrawal']={'at':c.now,'by':c.by,'act':c.request}
        if p.get('finding')==f['id'] and p['absent']:
            p.update(withdrawn=True,processing=t[mode]['withdrawal'] or 'preserve')
            dirty(c.s,who,'finding withdrawn')
        add_motion(c.s,who,'withdrawal',c.now,finding=f['id'],act=c.request,by=c.by,interval=p['processing'])
        inform_readers(c,f,'withdrawn basis')
        c.set('withdrawn for future reliance',past='stands',interval=p['processing'])
        return
    if c.op=='answer-contradiction':
        c.expect('finding challenge text')
        need(c.by in f['examination'] and word(c.d['text']),'designated voice only')
        challenge=next((x for x in f['challenges'] if x['act']==c.d['challenge']),None)
        need(challenge and challenge['state']=='open','one named unanswered contradiction')
        challenge.update(state='reply recorded',reply=dict(act=c.request,at=c.now,by=c.by,text=c.d['text']))
        inform_readers(c,f,'reply to contradiction')
        add_motion(c.s,who,'reply to contradiction',c.now,act=c.request,finding=f['id'])
        c.set('reply attached',expires=f['until'],authority=False)
        return
    in_custody=c.by in t[mode].get('custody',c.t['roles']['custodian'])
    need(c.seat==who or c.by in f['examination'] or in_custody
         or c.by in t['process']['authority'] or c.by==t[mode]['successor'],'outside the finding')
    if c.op=='challenge-basis':
        c.expect('finding grounds')
        need(word(c.d['grounds']),'ground')
        challenge={'by':c.by,'at':c.now,'act':c.request,'grounds':c.d['grounds'],'state':'open'}
        f['challenges'].append(challenge)
        if p.get('finding')==f['id'] and p['absent']:
            withdraw_authority(c.s,who,'basis unexamined')
        inform_readers(c,f,'contested basis')
        add_motion(c.s,who,'basis disputed',c.now,finding=f['id'],act=c.request)
        c.set('basis disputed',power='no new discretion',finding='on record',challenge=c.request)
        return
    c.expect('finding')
    con=c.s['consequences'][f['consequence']]
    evidence={}
    if c.seat==who or c.by in f['examination']:
        evidence=dict(included=f['included'],rederived=f.get('rederived'))
    c.set('history',asOf=c.now,**evidence,**present_basis(c,f['id'],personal=c.seat==who),observations=f['history'],
          consequence=con['id'],status=con['state'],interventions=con['challenges'],
          handling=con['handling'],chain=digest(con['handling']),weight=f['weight'],
          usable=bool(c.live(f['until']) and not f['withdrawn'] and not f['challenges']
                      and f['weight'] and not f.get('supersededBy')
                      and elected_failure(c.s,c.s['cases'][f['check']]) is not None
                      and con['state']!='superseded' and after_return(p,f,c.tol)))


@operation('end-caretaking')
def end_caretaking(c):
    c.expect('finding')
    who=c.personal(active=False)
    p=c.s['people'][who]
    need(p['absent'] and p['withdrawn'] and p['processing']=='preserve'
         and p.get('finding')==c.d['finding'],'own withdrawn interval only')
    p['processing']='freeze'
    add_motion(c.s,who,'caretaking ended by personal act',c.now,act=c.request,finding=p['finding'])
    c.set('preservation ended',returnMade=False,newAuthority=False)


@operation('challenge-preservation')
def challenge_preservation(c):
    c.expect('item')
    who=c.personal(active=False)
    item=next((r for r in c.s['maintenance'] if r['act']==c.d['item'] and r['person']==who),None)
    need(item,'name your own preservation receipt')
    c.fresh_after(item['at'])
    # No line-wide warning, notice or authorization. The existing private
    # note and withdrawal operations work against this exact objection.
    c.s['objections'][c.request]=dict(subject=item['act'],preservation=True,targets=['act'],
        owner=who,by=c.by,signed=c.signed,at=c.received,seq=c.seq,line=None,timing='on use')
    c.set('preservation disputed',item=item['act'],objection=c.request,admission=False,determination=False)


@operation('preserve','answer-change')
def preserve(c):
    s=c.s
    if c.op=='answer-change':
        c.expect('item answer')
        who=c.personal()
        r=next((r for r in s['maintenance'] if r['act']==c.d['item']),None)
        need(r and r['person']==who and r['state']=='unresolved protection'
             and c.d['answer'] in ('ratify','repudiate'),'your own unresolved instrument')
        r['state']=c.d['answer']
        r['response']={'at':c.now,'by':c.by,'act':c.request}
        c.set('response recorded',newAuthority=False)
        return
    c.expect('person instrument id protest')
    who=c.d['person']
    need(who in s['people'],'no mandate')
    p=s['people'][who]
    plan=c.t['people'][who]
    choice=plan['preservation']
    need(choice and c.d['id']==choice['id'] and type(c.d['protest']) is bool
         and type(c.d['instrument']) is dict and c.d['instrument'],'whole instrument required')
    waits=[v['id'] for v in s['cases'].values() if v['person']==who and v['state'] in PENDING]
    challenged=any(v['person']==who and v['state']=='pending' and v['challenges']
                   and after_return(p,v,c.tol)
                   for v in s['consequences'].values())
    separate=choice['keeper']==c.by
    chosen=(not waits and not challenged and not p['uncertain'] and p['absent']
            and plan[p['absent']]['successor']==c.by and p['processing']=='preserve'
            and elected_failure(s,s['cases'][s['findings'][p['finding']]['check']]) is not None)
    need(separate or chosen,'no preservation standing')
    hold(not p['competing'] and p['processing']!='freeze' and not any(
         s['controls'][line]['claims'] for line in affected(s,who)),'frozen')
    hold(waits or challenged or (p['absent'] and (p['processing']=='preserve' or p['uncertain'])),
         'no preservation interval')
    hold(c.live(choice['lapse']) and not any(r['person']==who and r['id']==choice['id']
         and r['kept'] for r in s['maintenance']),'expired or already maintained')
    exact=encode(c.d['instrument'])==encode(choice['instrument'])
    keep=exact or (c.d['protest'] and c.passed(choice['lapse']-c.w['withdrawal']))
    event={'person':who,'id':choice['id'],'by':c.by,'act':c.request,'at':c.now,
           'cases':waits,'basis':p.get('finding') if p['absent'] else None,
           'terms':digest(c.d['instrument']),'old':digest(choice['instrument']),'kept':keep,
           'presented':c.d['instrument'],'underProtest':keep and not exact,'cost':'case',
           'necessity':'Prevent lapse of the existing instrument on its original terms.',
           'lapse':choice['lapse'],'payer':'system',
           'state':'unchanged terms' if exact else 'unresolved protection'}
    s['maintenance'].append(event)
    for check in waits:
        s['cases'][check]['serviceCost']+=1
    add_motion(s,who,event['state'],c.now,maintenance=c.request)
    if keep:
        s['contracts'][choice['id']]=dict(instrument=choice['instrument'],receipt=c.request,priorOnly=True)
    c.keep('ok' if keep else 'held',event['state'],kept=keep,acceptance=False,
           protest=keep and not exact,receipt=c.request)


@operation('case-stop','case-burden','motion','investigate')
def affairs(c):
    if c.op=='case-burden':
        c.expect('check demand')
        c.require('operator')
        case=require_case(c)
        need(identifier(c.d['demand']),'named burden')
        case['serviceCost']+=1
        case['burdens'].append(dict(act=c.request,demand=c.d['demand'],at=c.now,refused=True))
        c.keep('refused','the case bears the interval',personCost=0,permission=False)
        return
    person=c.personal(active=False)
    if c.op=='motion':
        c.expect('since')
        n=c.d['since']
        need(integer(n,0,c.seq),'named position')
        r=[row for row in c.s['motions'][person] if row['seq']>n]
        c.set('private motion',asOf=c.now,through=c.seq,events=r,preference=c.t['people'][person]['motion'],
              campaigns={line:len(c.s['invites'].get(line,[])) for line in affected(c.s,person)})
        return
    if c.op=='investigate':
        c.expect('act')
        row=next((r for r in c.s['events'] if r['kind']=='attributed outsider submission'
                  and r['person']==person and r['act']==c.d['act']),None)
        need(row,'no attributable submission here')
        ref=digest([person,c.d['act']])
        if ref not in c.s['investigations']:
            c.s['investigations'][ref]=dict(person=person,subject=c.d['act'],act=c.request,
                                            at=c.now,verifiedKey=row['verifiedKey'])
            add_motion(c.s,person,'investigation opened',c.now,subject=c.d['act'],reference=ref)
        c.set('investigation recorded',reference=ref,determination=False)
        return
    c.expect('check')
    r=require_case(c)
    need(r['person']==person,'own case')
    close_personally(c,r)
    c.set('closed by your act',verdict=False)


@operation('objection','lodge-objection','adopt-objection','notify-administration',
           'answer-administration','administration-record')
def administration(c):
    s=c.s
    if c.op in ('objection','lodge-objection'):
        unsigned=c.op=='lodge-objection'
        if unsigned:
            c.expect('opening target secret subject text')
            code=c.d['secret']
            need(word(code,160) and len(code)>=32 and word(c.d['text']),'use a named personal channel')
            channel=s['channels'].get(digest(code))
            need(channel and channel.get('purpose')=='objection only' and not channel['used']
                 and channel['opening']==c.d['opening'],'no active return channel')
            who=channel['person']
            channel['used']=True
        else:
            c.expect('opening target')
            who=c.personal(seed=True,active=False)
        r=s['returns'].get(who)
        need(r and r['id']==c.d['opening'] and r['state']=='open' and c.d['target'] in TARGETS,
             'return proceeding required')
        p=s['people'][who]
        mode=p['absent']
        need(mode,'no administration')
        successor=c.t['people'][who][mode]['successor']
        need(successor,'no successor')
        ref=c.d.get('subject',p['finding'])
        if ref!=p['finding']:
            act=s['authority'].get(ref)
            need(act and act['by']==successor and act['context'].get('person')==who,
                 'name an act of that administration')
        s['objections'][c.request]={'maker':who,'at':c.received,'target':c.d['target'],
                'targets':[c.d['target']],'subject':ref,'text':c.d.get('text'),
                'administration':successor,'basis':p['finding'],'notified':None,
                'state':'returning without device','unsignedAtLodging':unsigned,'adopted':None,
                'opening':r['id'],'answers':[],'seq':c.seq}
        s['warnings'].setdefault(ref,[]).append(c.request)
        add_motion(s,who,'lodged',c.received,object=c.request)
        c.set('recorded before notice',objection=c.request,decision=False,
              personallySigned=not unsigned,lodged=c.received)
        return
    row=s['objections'].get(c.d['objection'])
    need(row and 'administration' in row,'unknown objection')
    if c.op=='notify-administration':
        c.expect('objection')
        need(c.role('operator') or c.seat==row['maker'],'no duty')
        need(row['notified'] is None and c.seq>row['seq'],'already notified')
        row['notified']=c.seq
        notice(s,row['administration'],'administration challenged',c.now,target=row['target'],
               objection=c.d['objection'])
        c.set('notice at facility',lodgedAt=row['seq'],notifiedAt=c.seq)
    elif c.op=='adopt-objection':
        c.expect('objection')
        need(c.personal()==row['maker'] and row['unsignedAtLodging'] and row['adopted'] is None,
             'only the returning party may adopt once')
        c.fresh_after(row['at'])
        row['adopted']={'act':c.request,'at':c.now}
        c.set('adopted',original=row['at'],adopted=c.now,decision=False)
    elif c.op=='administration-record':
        c.expect('objection')
        need(c.seat==row['maker'] or (row['notified'] and c.by==row['administration']),
             'only parties after their access opens')
        c.set('objection and answers',**{k:row[k] for k in ('subject','target','state','text','at',
              'unsignedAtLodging','adopted','answers')},decision=False)
    else:
        c.expect('objection text')
        need(row['notified'] and c.by==row['administration'] and word(c.d['text']),'party only')
        row['answers'].append({'at':c.now,'by':c.by,'act':c.request,'text':c.d['text']})
        c.set('answer attached',original=row['seq'])
