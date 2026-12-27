
"""A claim interrupts reliance. Receipt, proof, consequence and history remain distinct."""
from .codec import fields, word, digest, identifier, verifies, unique, integer
from .kernel import operation, need, hold, park, notice, protected, invalidate
from .work import retire_one


def schedule(c,case):
    # A clock ambiguity cannot assign the finding to either side of the boundary.
    if not c.clock or case['state']=='closed':
        return None
    if c.live(case['switch']):
        return 0
    if c.passed(case['switch']) and c.live(case['end']):
        return 1
    return None


def window(c,case):
    # Both concluding pairs get the enrolled interval. Neither a hearing nor a new report restarts either clock.
    case['switch']=c.received+c.w['pair']
    case['end']=case['switch']+c.w['pair']
    case['windows'].append(dict(start=c.received,switch=case['switch'],end=case['end'],
                                request=c.request,by=c.by))


def preserve(s,action):
    subject=s['authority'][action]
    lines=subject['context'].get('lines',[subject['line']])
    return {'action':subject,'arrangement':digest(s['terms']),'through':s['seq'],
            'commitments':{k:digest(v) for k,v in s['manifest'].items() if v.get('line') in lines},
            'effects':{e['id']:digest(e) for e in s['entries'] if e.get('line') in lines},
            'protection':{n:dict(s['no'][n]) for n in lines},
            'earlier':{k:digest(v) for k,v in s['authority'].items() if v['line'] in lines}}


def freeze(c,case):
    for line in case['lines']:
        entries=c.s['controls'][line]['claims']
        if case['id'] not in entries:
            entries.append(case['id'])
        for instr in c.s['instructions'].values():
            if instr['line']==line:
                instr['stale']=True


def accounts(c,case):
    return list(dict.fromkeys([p for line in case['lines'] for p in protected(c.s,line)]))


def reader(c,subject):
    # Only the restored person's elected reader can petition about that
    # return. This confers neither access to the dossier nor a finding.
    return (subject['kind']=='return' and
            c.by in c.t['people'][subject['context']['person']]['read'])


def challenge(c,case):
    need(c.seat in accounts(c,case) or c.by==case['original']['by'],'no standing')


def get(c):
    case=c.s['claims'].get(c.d.get('act'))
    need(case,'unknown case')
    return case


def packet_basis(case,turn):
    return digest({'id':case['id'],'edition':case['edition'],'preserved':case['preserved'],
                   'reports':case['reports'],'additions':case['additions'],
                   'hearings':case['hearings'],'evidence':case['evidence'],
                   'classifications':case['classifications'],'findings':case['findings'],
                   'contrary':case['contrary'],'challenges':case['challenges'],
                   'windows':case['windows'],'turn':turn,'cutoff':case['cutoff'],
                   'cannot':case['cannot'],'pending':case['pending']})


def needs_review(case,turn):
    if case['edition']==1 or case['state']=='closed':
        return False
    last=case['classifications'][-1] if case['classifications'] else {}
    return (case['needsReview'] or last.get('edition')!=case['edition'] or
            last.get('by')!=turn or last.get('round')!=len(case['windows']))


@operation('reopen-examination')
def reopen(c):
    c.expect('act')
    case=get(c)
    if not c.role('examiner'):
        challenge(c,case)
    need(case['state']=='open','no live examination')
    hold(c.passed(case['end']),'window still open')
    c.fresh_after(case['end'])
    window(c,case)
    c.set('same examination',case=case['id'],switch=case['switch'],end=case['end'],
          cutoff=case['cutoff'],finding=None)


def addition(c,case,kind,value):
    event={'kind':kind,'id':c.request,'by':c.by,'value':value,'at':c.received}
    case['additions'].append(event)
    case['pending'].append(c.request)
    freeze(c,case)
    return event


@operation('claim')
def report(c):
    extra=c.d.get('details',[])
    c.expect('act words details' if 'details' in c.d else 'act words')
    need(type(extra) is list and all(word(x,16000) for x in extra),'additional account')
    s=c.s
    action=c.d['act']
    body=c.d['words']
    need(word(body,16000),'record the report in your own words')
    subject=s['authority'].get(action)
    need(subject,'act unavailable')
    lines=subject['context'].get('lines',[subject['line']])
    need(c.by==subject['by'] or reader(c,subject) or c.seat and any(c.seat in protected(s,line)
                                              or c.seat in s['controls'][line]['extra'] for line in lines),
         'standing required')
    record={'report':c.request,'by':c.by,'words':body,'details':extra,'signed':c.signed,'received':c.received}
    if action not in s['claims']:
        key=digest(['examination',action,c.book])
        s['claims'][action]={'original':subject,'act':action,'id':key,'at':c.received,'lines':lines,
             'state':'open','windows':[],'seen':{},'cutoff':c.received+c.w['evidence'],
             'preserved':[preserve(s,action)],'reports':[record],'additions':[],'hearings':[],
             'evidence':[],'contrary':[],'challenges':[],'classifications':[],'findings':[],
             'pending':[],'edition':1,'needsReview':False,'cannot':[],'proven':False}
        case=s['claims'][action]
        window(c,case)
    else:
        case=s['claims'][action]
        case['reports'].append(record)
        case['preserved'].append(preserve(s,action))
        if case['state']=='closed':
            case['edition']+=1
            case['state']='open'
            case['needsReview']=True
        else:
            addition(c,case,'further report',record)
    record['edition']=case['edition']
    freeze(c,case)
    for person in accounts(c,case):
        notice(s,person,'reliance suspended',c.now,scope='affected line',examination=case['id'])
    c.set('frozen on receipt',case=case['id'],edition=case['edition'],freezeAt=c.received,
          since=case['at'],cutoff=case['cutoff'],priorActs='recorded',finding=None)


@operation('examination')
def examination(c):
    c.expect('act')
    case=get(c)
    if not c.role('examiner'):
        challenge(c,case)
    turn=schedule(c,case)
    basis=packet_basis(case,turn)
    # Only a record actually opened here may be cited later as an earlier
    # comparison. A delayed authentic submission cannot use a later turn.
    case['seen'][basis]={'edition':case['edition'],'round':len(case['windows']),'turn':turn}
    c.set('one examination',case=case['id'],asOf=c.now,edition=case['edition'],
          pair=turn,switch=case['switch'],cutoff=case['cutoff'],end=case['end'],
          windows=case['windows'],overdue=case['state']=='open' and c.passed(case['end']),weight=1,
          coverage={'actReceived':case['original']['received'],'reportReceived':case['at'],
                    'continuousObservation':False,'reliance':c.t['independentEvidence']},
          reviewNeeded=needs_review(case,turn),record=basis,conclusions=case['findings'],
          reports=case['reports'],contrary=case['contrary'],readings=case['evidence'],
          pending=case['pending'],additions=case['additions'],preserved=case['preserved'],
          classifications=case['classifications'],challenges=case['challenges'],
          hearings=case['hearings'],statusOfCase=case['state'],cannot=case['cannot'])


@operation('submit-evidence','add-to-claim','challenge-classification')
def attach(c):
    case=get(c)
    if c.op=='submit-evidence':
        c.expect('act kind record basis')
        c.require('examiner')
        need(identifier(c.d['kind']) and word(c.d['record']) and
             c.d['kind'] in sum(c.t['criteria'].values(),[]) and
             c.d['basis']==digest(case['preserved'][-1]),'evidence must name the preserved act')
        row={'kind':c.d['kind'],'record':c.d['record'],'source':c.by,'act':c.request,
             'at':c.received,'edition':case['edition'],'basis':c.d['basis']}
        if c.live(case['cutoff']) and case['state']=='open':
            case['evidence'].append(row)
            if case['edition']>1 and case['classifications'] and case['classifications'][-1]['decision']=='no addition':
                case['needsReview']=True
            c.set('evidence attached',evidence=c.request)
            return
        addition(c,case,'evidence',row)
    elif c.op=='add-to-claim':
        c.expect('act account')
        if not c.role('examiner'):
            challenge(c,case)
        need(word(c.d['account']),'addition')
        addition(c,case,'personal account',c.d['account'])
    else:
        c.expect('act classification grounds' if 'grounds' in c.d else 'act classification')
        if 'grounds' in c.d:
            need(word(c.d['grounds']),'state the objection')
        if not reader(c,case['original']):
            challenge(c,case)
        need(any(x['id']==c.d['classification'] for x in case['classifications']),'no such comparison')
        event=addition(c,case,'classification challenge',c.d['classification'])
        event['grounds']=c.d.get('grounds')
        case['challenges'].append(event)
    if case['state']=='closed':
        c.keep('parked','u-037',pending=c.request,reliance='blocked')
    else:
        c.set('addition awaits hearing',pending=c.request,reliance='blocked')


def evaluation(book,case,edition,record,operation,decision,reason,items,answers=None):
    return {'book':book,'case':case,'edition':edition,'record':record,'operation':operation,
            'decision':decision,'reason':reason,'items':items,'answers':answers or []}


def signed_pair(c,case):
    d=c.d
    c.expect('act packet second')
    m=d['packet']
    need(fields(m,'book case edition record operation decision reason items answers') and m['book']==c.book
         and m['case']==case['id'] and integer(m['edition'],1)
         and m['operation']==c.op and word(m['reason']) and type(m['answers']) is list
         and (not m['answers'] or c.op!='hear-addition')
         and unique(m['items'],maximum=max(128,len(case['reports']),len(case['pending']),len(case['evidence']))),'sign the same current comparison')
    i=next((i for i,p in enumerate(c.t['pairs']) if p[0]==c.by),None)
    need(i is not None and verifies(d['second'],c.t['pairs'][i][1],'joint-examination',m),
         'both signatures of the same enrolled pair')
    prior=case['seen'].get(m['record'])
    need(prior and prior['edition']==m['edition'],'record not opened')
    # The first signs the entire act including the second's statement.
    return i,{'id':c.request,'by':i,'when':c.now,'decision':m['decision'],'reason':m['reason'],
              'items':m['items'],'record':m['record'],'edition':m['edition'],'round':prior['round'],
              'turn':prior['turn'],'answers':m['answers'],'joint':digest(d['second'])}


def remedy(c,case):
    s=c.s
    target=case['original']
    action=case['act']
    context=target['context']
    line=target['line']
    if target['kind']=='reopen':
        s['no'][line].setdefault(context['person'],context['previous'])
    if target['kind']=='clear':
        # The earlier clearing receipt remains available under its own exact state.
        key=digest(['reinstated',context['hold'],action])
        s['failures'][key]={'line':line,'cause':'proven duress','at':c.now,'seq':c.seq,
                            'details':{'prior':context['hold']},'protects':[context['person']],'decisions':{}}
    if target['kind']=='complete-failure-choice':
        from .defect_choice import forced_choice
        forced_choice(c,action,context['person'])
    if target['kind']=='return':
        who=context['person']
        # A later, separately signed return does not depend on this signature.
        if not any(r['seq']>target['seq'] and r['kind']=='return' and r['context']['person']==who
                   for r in s['authority'].values()):
            seat=s['people'][who]
            seat.update(processing='preserve',uncertain=True,forcedReturnAt=seat['returnAt'])
    from .standing import stop_spans, set_aside_extension
    if target['kind']=='renew':
        set_aside_extension(c,target)
    if target['kind']=='participate':
        grant=s['grants'][context['grant']]
        if grant.get('participation')==action:
            grant.update(active=False,setAsideAt=c.now)
            grant.setdefault('setAside',[]).append(dict(act=action,proof=c.request,at=c.now))
    if target['kind']=='temporary handling':
        from .assistance import end
        key=context['offer']
        if s['intervals'][key]['state']=='active':
            end(c,key,'proven duress')
    if target['kind']=='appointment':
        ask=s['asks'][context['ask']]
        if (ask.get('assignment') or {}).get('act')==action:
            ask['assignment'].update(challenged=True,correction=c.request)
    if target['kind']=='reopen':
        stop_spans(c,line)
    if target['kind']=='yes-span':
        stop_spans(c,line,action)
    for name in case['lines']:
        for ask in s['asks'].values():
            if ask['line']==name and ask['state']=='reserved' and (
                    ask['commitment']==action or any(action in row.get('yeses',{}).values()
                    for row in s['manifest'].values() if row.get('ask')==ask['id'])):
                retire_one(c,ask,'proven duress')
        invalidate(s,name,'proven duress')
    earlier=[r['id'] for r in s['entries'] if r['kind']=='fulfilled' and (
             action in r.get('authority',[]) or s['manifest'][r['id']].get('commitment')==action
             or (s['asks'][r['ask']].get('assignment') or {}).get('act')==action)]
    if target['kind']=='participate':
        earlier.extend(name for name,item in s['seats'].items() if action in item.get('participations',[]))
    s['corrections'].append({'act':action,'because':'proven under the enrolled standard',
             'at':c.now,'history':'kept','state':'open','scope':case['lines'],'earlierEffects':earlier})


def outstanding(case):
    # Admission creates a duty to answer, even for a challenge without further
    # wording. Only an answer in a concluded finding discharges that duty.
    answered={(a['item'],a['hearing']) for f in case['findings'] for a in f['answers']}
    return {key:h['id'] for h in case['hearings'] if h['decision']=='admit'
            for key in h['items'] if (key,h['id']) not in answered}


def details(case,row):
    """The pair identifies the issues. The desk checks coverage, never meaning.

    A space is the display separator for all submitted passages. Original
    wording, layout and signatures stay in the record. The pair can split an
    account into as many passages as needed, independent of the input fields.
    """
    prior={r['report'] for r in case['reports'] if r['edition']<case['edition']}
    accounts={r['report']:' '.join([r['words'],*r['details']]) for r in case['reports']
              if r['edition']==case['edition']}
    reviewed={key:[] for key in accounts}
    changes=[]
    for index,part in enumerate(row['answers']):
        need(fields(part,'report earlier excerpt decision reason') and part['report'] in accounts
             and part['earlier'] in prior and word(part['excerpt'],len(accounts[part['report']]))
             and part['decision'] in ('new matter','no addition') and word(part['reason']),
             'name the earlier account and explain each passage')
        reviewed[part['report']].append(part['excerpt'])
        if part['decision']=='new matter':
            changes.append(digest([row['id'],index,part]))
    # Verbatim adjacent excerpts support punctuation, line breaks and text
    # with no spaces. A single display space can also separate the excerpts.
    hold(all(text in (''.join(reviewed[k]),' '.join(reviewed[k])) for k,text in accounts.items()),
         'signed comparison must cover the complete account')
    return changes


def material(case,row):
    # An exhibit can support the decision and still need its own answer.
    needed=outstanding(case)
    if case['edition']>1:
        comparison=case['classifications'][-1]
        for key in comparison['changes']:
            needed[key]=comparison['id']
    for reply in row['answers']:
        if (not fields(reply,'item hearing basis reason') or not identifier(reply['item'])
                or reply['item'] not in needed
                or reply['hearing']!=needed.pop(reply['item'])
                or reply['basis'] not in row['items'] or not word(reply['reason'])):
            return False
    return not needed


def insufficient(c,case,row,why):
    row['missing']=why
    case['cannot'].append(row)
    c.keep('held',why,finding=None,freeze=True)


@operation('classify-claim','hear-addition','conclude-claim')
def evaluation_received(c):
    case=get(c)
    i,row=signed_pair(c,case)
    label=row['decision']
    turn=schedule(c,case)
    current=row['record']==packet_basis(case,turn)
    closed=case['state']=='closed'
    if c.op=='conclude-claim':
        need(label in ('proven','unproven','unknown'),'finding')
        need(not any(x['joint']==row['joint'] for group in ('contrary','findings','cannot')
                     for x in case[group]),'duplicate joint finding')
        required=c.t['criteria'].get(label)
        evidence=[x for x in case['evidence'] if x['act'] in row['items']]
        classes={x['kind'] for x in evidence}
        sufficient=required and set(required)<=classes and len(evidence)==len(row['items'])
        prior=row['edition']!=case['edition'] or row['round']!=len(case['windows'])
        if i!=turn or closed or prior or row['turn']!=turn:
            case['contrary'].append(row)
            if sufficient and (not closed or label!=case['findings'][-1]['decision']):
                addition(c,case,'contrary finding',row)
                c.keep('parked' if closed else 'held','u-037' if closed else 'addition pending',
                       reliance='blocked',retained=True)
            else:
                c.keep('held','retained outside concluding turn',retained=True)
            return
    if closed:
        park('u-037')
    hold(i==turn,'outside concluding turn')
    need(current,'sign the same current comparison')
    if c.op=='hear-addition':
        need(row['items'] and set(row['items'])<=set(case['pending'])
             and label=='admit','admit pending material')
        for key in row['items']:
            item=next(x for x in case['additions'] if x['id']==key)
            if item['kind']=='evidence':
                case['evidence'].append(item['value'])
            case['pending'].remove(key)
        case['needsReview']=case['edition']>1
        case['hearings'].append(row)
        c.set('hearing recorded',pending=len(case['pending']))
        return
    hold(not case['pending'],'addition pending')
    if c.op=='classify-claim':
        need(label in ('new matter','no addition') and needs_review(case,turn)
             and set(row['items'])=={r['report'] for r in case['reports']},'compare the entire record')
        changes=details(case,row)
        other=outstanding(case) or any(x['edition']==case['edition'] for x in case['evidence'])
        if label=='no addition':
            hold(not changes and not other,'full examination required')
        else:
            hold(changes or other,'identify the new matter')
        row['changes']=changes
        case['classifications'].append(row)
        case['needsReview']=False
        c.set('comparison recorded',classification=c.request,changes=changes,finding=None)
        return
    hold(not needs_review(case,turn),'signed comparison outstanding')
    if not required:
        return insufficient(c,case,row,'cannot determine')
    fresh=case['edition']==1 or any(x['edition']==case['edition'] and x['kind'] in required
                                     for x in evidence)
    if case['edition']>1:
        comparison=case['classifications'][-1]
        row['comparison']=comparison['id']
        if comparison['decision']=='no addition':
            hold(case['findings'][-1]['decision']==label,'no addition cannot reverse an earlier finding')
            hold(not any(x['edition']==case['edition'] for x in case['evidence']),
                 'evidence changed after comparison')
            fresh=True
        elif outstanding(case):
            # A current answer to an admitted warning may cite preserved evidence.
            fresh=True
    if not sufficient or not fresh:
        return insufficient(c,case,row,'insufficient affirmative evidence')
    if not material(case,row):
        return insufficient(c,case,row,'unanswered addition or change')
    need(not case['proven'] or label=='proven','correction still required')
    row['weight']=1
    case['findings'].append(row)
    case['state']='closed'
    if label=='proven' and not case['proven']:
        case['proven']=True
        remedy(c,case)
    for line in case['lines']:
        c.s['controls'][line]['claims'].remove(case['id'])
    for who in accounts(c,case):
        notice(c.s,who,'examination concluded',c.now,verdict=label,correction=case['proven'])
    c.set('on the enrolled evidence',verdict=label,case=case['id'],edition=case['edition'],
          proven=case['proven'],priorRecord='retained',authorityCreated=False)
