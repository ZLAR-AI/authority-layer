"""Hear grounds against a particular exercise. No appeal can spend another person's no."""
from .codec import fields, word, identifier, unique, digest
from .kernel import operation, advance, need, add_motion
from .checks import PENDING
from .record import valid_packet
from .work import OPEN, cutoffs
from .evidence import TARGETS, linked, warnings


def stake(s,ref):
    act=s['authority'].get(ref)
    if act:
        return act.get('line'),s['asks'].get(act['context'].get('ask'))
    ask=s['asks'].get(ref)
    if ask:
        return ask['line'],ask
    return None,None


def at_risk(c,case):
    a=c.s['asks'].get(case['ask'])
    if (not a or a['state']!='reserved' or c.plan(case['line'])['mode']!='disclose'
            or case['state']!='lodged'):
        return False
    return any(cut['row'] not in c.s['done'] and not c.live(cut['budgetedSignBy'])
               for cut in cutoffs(c.s,a))


@advance
def stay(c):
    if c.s['terms']:
        for case in c.s['appeals'].values():
            if not case['held'] and at_risk(c,case):
                case.update(held=True,fromSeq=c.seq)


def shown(s,line,ref,ask,grounds,person):
    if not fields(grounds,'kind basis') or not identifier(grounds['basis']):
        return None
    k,key=grounds['kind'],grounds['basis']
    if k=='premise' and ask and key in linked(s,ask['id']) and key in s['facts']:
        f=s['facts'][key]
        return digest([key,f['version'],warnings(s,key)])
    if k=='scope' and ref in s['authority']:
        if ask and key!=ask['body']['path']:
            return None
        if key in s['terms']['lines'][line]['paths']+s['terms']['uncovered']:
            return digest([s['activation']['proposal'],ref,key])
    if k=='accounting' and key in s['proofs']:
        proof=s['proofs'][key]
        act=s['authority'].get(ref) or s['arrivals'].get(ref)
        if (proof['line']==line and proof['person']==person and act and
                any(span['from']<=act['seq']<=span['through'] and
                    (not ask or ask['body']['path'] in span['paths']) for span in proof['spans'])):
            return digest([key,proof.get('recheck'),warnings(s,key)])
    if k=='conditions' and ask:
        for row in ask['conditions']:
            # Neither an appeal nor the revision it causes supplies fresh evidence.
            if row.get('act')==key and 'appeal' not in row:
                return digest([key,row])
    return None


@operation('appeal')
def lodge(c):
    c.expect('line subject targets grounds sought')
    s,d=c.s,c.d
    person=c.holder(active=False)
    ref=d['subject']
    line,a=stake(s,ref)
    need(line and line==d['line'],'own affected undertaking')
    grounds=d['grounds']
    standard=shown(s,line,ref,a,grounds,person)
    same=next((k for k,v in s['appeals'].items() if v['subject']==ref
        and v['person']==person and v['standard']==standard),None)
    if (not standard or same or not unique(d['targets'],1,test=lambda k:k in TARGETS)
            or not word(d['sought'])):
        attempts=sum(x.get('appealBy')==c.by for x in s['echoes'])+1
        s['echoes'].append({'act':c.request,'at':c.now,'line':line,'why':'no new grounds',
                            'appealBy':c.by,'price':attempts})
        c.keep('refused','retired without approach',repeated=bool(same),price=attempts,held=False)
        return
    row={'line':line,'subject':ref,'person':person,'at':c.received,'targets':d['targets'],
         'sought':d['sought'],'grounds':grounds,'state':'lodged','sentToRefuser':False,
         'standard':standard,'answer':None,'seq':c.seq,'ask':a['id'] if a else None,'heard':None}
    # A later change to voting power cannot erase a party's access to this proceeding.
    act=s['authority'].get(ref)
    if act:
        ctx=act['context']
        parties=[ctx.get('holder') or ctx.get('person') or act.get('owner')]
    else:
        parties=list(a['votes'])
    row['respondents']=sorted(p for p in parties if p in s['people'] and p!=person)
    row['held']=at_risk(c,row)
    if row['held']:
        row['fromSeq']=c.seq
    s['appeals'][c.request]=row
    c.set('appeal at the register',appeal=c.request,referralToHolder=False,price=0,
          priorNo='stands',held=row['held'],decided=False)


@operation('appeal-docket')
def docket(c):
    c.expect('')
    person=c.personal(active=False)
    # Parties learn of a filing here, after registration. Nothing goes to personal channels.
    rows=[dict(appeal=k,state=r['state'],at=r['at']) for k,r in c.s['appeals'].items()
          if c.seq>r['seq'] and (person==r['person'] or person in r['respondents'])]
    c.set('your proceedings',items=sorted(rows,key=lambda r:(r['at'],r['appeal'])))


@operation('appeal-room','appeal-answer','hear-appeal')
def hearing(c):
    s,d=c.s,c.d
    c.expect('appeal answer' if c.op=='appeal-answer' else 'appeal')
    row=s['appeals'].get(d['appeal'])
    need(row and c.seq>row['seq'],'named proceeding only')
    other=c.personal(active=False) in row['respondents']
    need(c.seat==row['person'] or other,'parties only')
    if c.op=='appeal-room':
        c.set('on the proceeding only',**{k:row[k] for k in ('state','held','grounds','targets',
              'sought','answer','heard')},authority=False)
        return
    need(row['state']=='lodged','completed proceeding')
    if c.op=='appeal-answer':
        need(other and row['answer'] is None and word(d['answer']),'one answer in this proceeding')
        row['answer']={'act':c.request,'text':d['answer'],'when':c.now}
        c.set('answer on this record only',approach=False)
        return
    need(c.seat==row['person'],'the subject of the appeal cannot decide it')
    # The caller opens the hearing. The outcome depends solely on the existing
    # record. No free-text response, persuasion, timer or human ranking sets it.
    a=s['asks'].get(row['ask'])
    k,key=row['grounds']['kind'],row['grounds']['basis']
    result='confirmed on this record'
    if k=='premise':
        f=s['facts'][key]
        if f['retracted'] or not c.live(f['until']):
            result='premise retired'
        elif any(w['disputed'] for w in warnings(s,key)):
            result='disputed premise requires fresh examination'
    elif k=='scope' and key not in c.plan(row['line'])['paths']:
        result='outside the declared coverage'
    elif k=='accounting':
        proof=s['proofs'][key]
        if proof.get('recheck') or warnings(s,key):
            result='completeness re-opened'
    elif k=='conditions':
        result='terms must be examined afresh'
    if result!='confirmed on this record' and a and a['state'] in OPEN:
        a['votes']={}
        a['revision']+=1
        a['conditions'].append({'kind':result,'act':c.request,'appeal':d['appeal']})
    row.update(state='heard',held=False,heard={'at':c.now,'result':result,
               'earlier':row['standard'],'asOf':shown(s,row['line'],row['subject'],a,row['grounds'],row['person'])})
    c.set('limited to the grounds',result=result,noReversed=False,askedAgain=False,permission=False)

MISMATCH='The signer is outside the designated voices. This submission cannot decide the check.'


@operation('designation-gap')
def gap(c):
    """Record the chooser's report. Neither the key roster nor anyone's power changes."""
    c.expect('check voice')
    case=c.s['cases'].get(c.d['check'])
    person=c.personal(seed=True)
    need(case and case['person']==person and case['state'] in PENDING and
         c.d['voice'] in c.t['people'][person][case['mode']]['voices'],'own pending designation')
    c.s.setdefault('designationGaps',{})[c.request]=dict(check=case['id'],voice=c.d['voice'],at=c.now,seq=c.seq)
    c.set('designated voice reported unavailable',report=c.request,verified=False,substitute=False)


@operation('compare-submission')
def compare(c):
    """A signed comparison of a particular packet already recorded without standing."""
    c.expect('check submission required comparison gap')
    c.require('reviewer')
    s,d=c.s,c.d
    case=s['cases'].get(d['check'])
    packet=d['submission']
    need(case and case['state'] in PENDING and valid_packet(packet,c.book)
         and packet['body']['op']=='check-answer','exact pending check and signed answer required')
    data=packet['body']['data']
    who=case['person']
    actual=packet['by']
    required=c.t['people'][who][case['mode']]['voices']
    ref=digest(packet)
    need(data.get('check')==case['id'] and data.get('inquiry')==case['inquiry']
         and actual not in required and actual!=c.by and d['required']==required
         and d['comparison']==MISMATCH and any(
            e['kind']=='attributed outsider submission' and e['person']==who
            and e['act']==ref and e['verifiedKey']==actual for e in s['events']),
         'only the recorded mismatch can be signed')
    reviews=s.setdefault('comparisons',{})
    need(ref not in reviews,'comparison already complete')
    gaps=s.get('designationGaps',{})
    reports=sorted((k for k,r in gaps.items() if r['check']==case['id']),key=lambda k:gaps[k]['seq'])
    need(d['gap']==(reports[-1] if reports else None),'current report required')
    entry=dict(act=c.request,at=c.now,comparison=MISMATCH,required=required,actual=actual,
               submission=ref,gap=d['gap'])
    # The journal holds both signed packets. Public motion never includes the wrong key.
    reviews[ref]=dict(check=case['id'],reviewer=c.by,history=[entry],challenges=[],state='complete')
    if reports:
        add_motion(s,who,'designation needs attention',c.now,check=case['id'],
                   reports=sorted(reports),comparison=c.request,determination=False)
    c.set('review complete',submission=ref,review=c.request,determination=False,
          machinery='reported gap routed to chooser' if reports else None)


@operation('read-comparison','challenge-comparison')
def comparison(c):
    c.expect('submission grounds' if c.op=='challenge-comparison' else 'submission')
    s=c.s
    row=s.get('comparisons',{}).get(c.d['submission'])
    need(row,'named comparison required')
    original=row['history'][0]
    case=s['cases'][row['check']]
    party=c.seat==case['person'] or c.by==original['actual']
    if c.op=='read-comparison':
        need(party or c.by==row['reviewer'],'parties to the comparison only')
        history=[{k:r[k] for k in ('act','at','comparison')} for r in row['history']]
        c.set('completed review',latest=history[-1],history=history,check=row['check'],
              state=row['state'],waiting=case['state'] in PENDING,determination=False,
              challenges=len(row['challenges']),gap=original['gap'])
        return
    need(party and word(c.d['grounds']),'challenge the designation on this record')
    row['challenges'].append(dict(by=c.by,grounds=c.d['grounds'],at=c.now,act=c.request))
    terms=c.t['people'][case['person']][case['mode']]
    # Only a relationship already in the signed terms can be confirmed here.
    # A later external succession claim remains disputed, with no new attester.
    if len(row['history'])==1 and original['actual'] in terms.get('institutional',{}).values():
        row['history'].append(dict(act=c.request,at=c.now,prior=original['act'],
            terms=s['activation']['proposal'],
            comparison='The signer was a designated successor for corrections only. The check still requires its own attester.'))
    c.set('challenge attached',corrected=len(row['history'])>1,determination=False)
