"""A statement and its dependents travel with their own challenges."""
from .codec import word, integer, digest, unique
from .kernel import operation, need, hold, notice, protected, advance, current
from .work import people, lookup, OPEN

TARGETS=('act','attribution','accounting','use','premise','set','completeness')
RHYTHMS=('now','rhythm','on use')


def label(s,token):
    r=s['objections'][token]
    result={'object':r['subject'],'targets':r['targets'],'disputed':not r.get('withdrawal')}
    if r.get('interestTarget'):
        result['interestTarget']=r['interestTarget']
        result['separateWarrantRequired']=r['interestTarget']=='consequence'
    if r.get('withdrawal'):
        result['ending']='withdrawn'
    if r.get('gap'):
        result['gap']=r['gap']
    return result


def linked(s,ref):
    # Walk explicit edges once. A vote can point back to its own ask.
    seen={}
    todo=[ref]
    while todo:
        key=todo.pop()
        if key in seen:
            continue
        seen[key]=True
        if key in s['facts']:
            todo.extend(reversed(s['facts'][key]['sources']))
        elif key in s['asks']:
            a=s['asks'][key]
            todo.extend(k for k in reversed(a['body']['premises']) if k in s['facts']
                        and s['facts'][k]['line']==a['line'])
            # The live request depends on its signatures. A signature does
            # not itself depend on another holder's later vote.
            if ref==key or ref in s['manifest']:
                todo.extend(v['act'] for _,v in sorted(a['votes'].items()))
                if a['commitment']:
                    todo.append(a['commitment'])
        elif key in s['authority']:
            ctx=s['authority'][key]['context']
            if ctx.get('ask'):
                todo.append(ctx['ask'])
            if ctx.get('statement'):
                todo.append(ctx['statement'])
            if s['authority'][key]['kind']=='commit':
                todo.extend(sorted(ctx['votes'].values()))
        elif key in s['manifest']:
            record=s['manifest'][key]
            if record.get('ask'):
                todo.append(record['ask'])
                todo.extend(sorted(record.get('yeses',{}).values()))
    return list(seen)


def warnings(s,ref):
    return [label(s,token) for r in linked(s,ref) for token in s['warnings'].get(r,[])]


def qualified(s,ref):
    return any(row['disputed'] for row in warnings(s,ref)) or any(
        s['facts'][k]['retracted'] or s['facts'][k]['life'] for k in linked(s,ref) if k in s['facts'])


def needs_review(s,a,row=None):
    return qualified(s,a['id']) or (row is not None and qualified(s,row))


def reliance_warnings(s,a):
    result=warnings(s,a['id'])
    for item in a['body']['batch']:
        row=item['id']
        if s['manifest'].get(row,{}).get('ask')==a['id']:
            result.extend(label(s,k) for k in s['warnings'].get(row,[]))
    return result


def ref_line(s,ref):
    for section in ('facts','asks','authority','manifest','proofs'):
        obj=s[section].get(ref)
        if obj:
            return obj.get('line')
    return None


def authorized_reader(s,key,line):
    seat=current(s,key)
    if key in s['retired'] or (seat and s['people'][seat]['loss'] and key!=seat):
        return False
    return seat in protected(s,line) or (key in s['terms']['roles']['reader'] and
        any(key in s['terms']['people'][p]['read'] for p in protected(s,line)))


def may_read(c,line):
    return authorized_reader(c.s,c.by,line)


def report_reader(s,key,ref):
    """Report access belongs only to its owner and the enrolled auditors."""
    r=s['proofs'].get(ref)
    seat=current(s,key)
    if not r or key in s['retired'] or (seat!=r['person'] and key not in s['terms']['roles']['auditor']):
        return False
    if seat:
        person=s['people'][seat]
        returning=s['returns'].get(seat,{}).get('state')
        if (person['competing'] or (key!=seat and person['loss']) or returning=='open'
                or (key==seat and returning=='expired without change' and
                    any(person.get(k) for k in ('absent','loss','uncertain','withdrawn')))):
            return False
    return True


def bound_notice(c,v,expected):
    # Use the final enrolled beat that can precede the declared act, with
    # clock uncertainty allowed for. A late declaration cannot move a debt out.
    from .cadence import next_slot
    if expected:
        beat=next_slot(c.s,expected-2*c.tol-1)-c.w['notice']
        v['byUse']=min(v['byUse'] or beat,beat)


def bound_pending(c,ref,expected):
    if expected:
        for v in c.s['recalls'].values():
            if not v['sent'] and v['reader']==c.by and v['address']==ref:
                bound_notice(c,v,expected)
        forward_notices(c)


def report_reliance(c,ref,key,kind,expected=None):
    need(report_reader(c.s,c.by,ref),'report access')
    need(expected is None or (integer(expected,1) and c.live(expected)),'future reliance only')
    bound_pending(c,ref,expected)
    if kind=='reliance':
        forward_notices(c,ref)
    c.s['reliance'][key]=dict(subject=ref,report=True,kind=kind,reader=c.by,
                             at=c.now,uses=[],expected=expected)


def signal_reliance(c,ref,kind,timing='rhythm',origin=None,objection=None,report_change=False):
    from .cadence import next_slot
    s=c.s
    for key,r in sorted(s['reliance'].items()):
        if r['kind']=='examination' or r.get('closed'):
            continue
        targets=kind
        if r.get('report'):
            from .account import report_affected
            if report_change:
                if r['subject']!=ref:
                    continue
            elif not objection or not report_affected(s,ref,objection,r['subject']):
                continue
            if ref!=r['subject'] and 'completeness' in kind:
                targets=['completeness']
        elif report_change or ref not in linked(s,r['subject']):
            continue
        source=origin or c.request
        # One private envelope per reader, address and change, even after rereads.
        token=digest([r['reader'],r['subject'],source])
        v=s['recalls'].setdefault(token,dict(reader=r['reader'],address=r['subject'],subject=ref,
            kind=targets,due=next_slot(s,c.now) if timing=='rhythm' else None,policy=timing,
            sent=False,requests=[],source=source,byUse=None,seq=c.seq))
        if r.get('report'):
            v['report']=True
        v['requests'].append(key)
        bound_notice(c,v,r.get('expected'))
    forward_notices(c)


def forward_notices(c,use=None):
    # A challenge and withdrawal may be due together. The reader sees them in
    # recorded order, without the sequence number or either filing time.
    for _,v in sorted(c.s['recalls'].items(),key=lambda p:(p[1]['seq'],p[0])):
        if v['sent'] or v.get('ended'):
            continue
        if all(c.s['reliance'][key].get('closed') for key in v['requests']):
            v['ended']=c.seq
            continue
        if v.get('report'):
            allowed=report_reader(c.s,v['reader'],v['address'])
        else:
            allowed=authorized_reader(c.s,v['reader'],ref_line(c.s,v['address']))
        if not allowed:
            # No successor, redirect or new contact authority follows from a debt.
            v['held']='u-013'
            continue
        if ((v['reader']==c.by and v['address']==use) or v['policy']=='now' or
                (v['policy']=='rhythm' and c.passed(v['due'])) or
                (v['byUse'] is not None and c.passed(v['byUse']))):
            v['sent']=True
            v.pop('held',None)
            v['delivered']=c.now
            c.s['readings'].setdefault(v['reader'],[]).append({
                'status':'statement contested' if all(x in TARGETS for x in v['kind']) else 'state changed',
                'statement':v['address'],'targets':v['kind']})


@advance
def deliver_obligations(c):
    if c.s['terms']:
        for ref,f in sorted(c.s['facts'].items()):
            if not f.get('expired') and c.passed(f['until']):
                f['expired']=c.seq
                signal_reliance(c,ref,['expiry'],origin=digest(['expiry',ref]))
        forward_notices(c)


def visible(s,ref):
    f=s['facts'][ref]
    roots=linked(s,ref)
    result={'id':ref,'text':f['text'],'supplier':f['by'],'asGiven':f['at'],'until':f['until'],
            'withdrawn':[k for k in roots if s['facts'][k]['retracted']],
            'challenges':warnings(s,ref),'sources':f['sources'],'version':f['version'],
            'changedFrom':f['changedFrom'],'life':{k:list(s['facts'][k]['life']) for k in roots
                                                  if s['facts'][k]['life']}}
    if 'derivative' in f:
        result['derivative']=f['derivative']
    return result


def presentation(s,a):
    return {k:visible(s,k) for k in a['body']['premises']}


def state_digest(s,a):
    return digest([a['id'],sorted(v['act'] for v in a['votes'].values()),
                   presentation(s,a),reliance_warnings(s,a)])


def discovered(s,ref,line):
    rows={'delivered':[],'pending':[],'stopped':[]}
    for key,a in sorted(s['asks'].items()):
        if a['line']!=line or ref not in linked(s,key):
            continue
        deliveries=[k for k in a['spent'] if s['entries'][s['done'][k]]['kind']=='fulfilled']
        signed=[dict(act=act,at=v['at'],statements=v['statements'])
                for act,v in sorted(a.get('presented',{}).items())]
        decisions=[dict(act=t['act'],vote=t['vote'],warning=t['warning'],at=t['at'])
                   for t in a['traces'] if t['kind']=='named reliance']
        record={'ask':key,'presentation':a.get('premiseViews',{}).get(ref),
                'atSigning':signed,'decisions':decisions,'entries':deliveries,'warning':warnings(s,key)}
        if deliveries:
            rows['delivered'].append(record)
        if a['state'] in OPEN:
            rows['pending'].append(record)
        elif not deliveries:
            rows['stopped'].append(record)
    return rows


def dispute(c,ref,targets,timing,*,span=None):
    s=c.s
    line=ref_line(s,ref)
    need(line and c.d['line']==line and (c.seat in protected(s,line)
         or c.role('custodian') or c.role('auditor')),'named statement and standing')
    need(unique(targets,1,test=lambda x:x in TARGETS) and timing in RHYTHMS,'name the challenged part')
    token=c.request
    s['objections'][token]={'subject':ref,'targets':targets,'signed':c.signed,'at':c.received,
                            'by':c.by,'owner':c.seat,'line':line,'timing':timing,'seq':c.seq}
    if span is not None:
        s['objections'][token]['span']=span
    s['warnings'].setdefault(ref,[]).append(token)
    if ref in s['facts']:
        f=s['facts'][ref]
        f['objections'].append(token)
        notice(s,f['by'],'statement challenged',c.now,statement=ref,targets=targets)
    if ref in s['authority'] and s['authority'][ref]['kind']=='appointment':
        a=s['asks'][s['authority'][ref]['context']['ask']]
        if a.get('assignment',{}).get('act')==ref:
            a['assignment']['challenged']=True
    signal_reliance(c,ref,targets,timing,objection=token)
    for holder in protected(s,line):
        notice(s,holder,'contradiction',c.now,address=ref)
    return token


def amendment(c,ref,kind,**details):
    f=c.s['facts'][ref]
    f['life'].append(dict(kind=kind,act=c.request,at=c.now,by=c.by,**details))
    f['version']+=1
    signal_reliance(c,ref,[kind],'now' if kind=='retraction' else 'rhythm')


@operation('supply','derive')
def supply(c):
    c.expect('line text until changedFrom sources')
    line=c.d['line']
    c.plan()
    text,end,prior,sources=c.d['text'],c.d['until'],c.d['changedFrom'],c.d['sources']
    s=c.s
    need(word(text) and integer(end,1) and c.live(end) and unique(sources,maximum=8),'dated statement')
    need((c.op=='derive')==bool(sources),'source declaration')
    need(c.role('supplier') or (sources and c.role('examiner') and may_read(c,line)),
         'supplier or examiner with reading authority')
    for k in sources:
        need(k in s['facts'] and s['facts'][k]['line']==line and end<=s['facts'][k]['until'],
             'source scope or life')
    if prior is not None:
        former=s['facts'].get(prior)
        need(former and former['line']==line and former['by']==c.by and former['text']!=text,
             'show the change')
    record_fact(c,line,text,end,prior,sources)


def record_fact(c,line,text,end,prior,sources,derivative=None):
    s=c.s
    token=c.request
    s['facts'][token]={'line':line,'text':text,'at':c.now,'by':c.by,'until':end,'version':1,
                       'retracted':None,'objections':[],'sources':sources,'changedFrom':prior,
                       'seq':c.seq,'life':[]}
    if derivative is not None:
        s['facts'][token]['derivative']=derivative
    if prior is not None:
        amendment(c,prior,'correction',replacement=token,text=text)
    c.set('recorded beside the supplied claim',statement=token,warning=warnings(s,token))


@operation('dispute')
def lodge(c):
    c.expect('line subject targets timing')
    ref=c.d['subject']
    token=dispute(c,ref,c.d['targets'],c.d['timing'])
    if ref in c.s['proofs'] and 'completeness' in c.d['targets']:
        from .account import recheck
        recheck(c,ref,token)
    info={'objection':token,'admission':False,'determination':False}
    if ref in c.s['facts'] and c.seat:
        info['relying']=discovered(c.s,ref,c.d['line'])
        info['limitation']='Search of this local record only. An unlinked act may remain.'
        info['unlinked']='open'
        info['coverage']={'fromSequence':c.s['activation']['seq'],'through':c.seq,
            'standard':'Named local premises and recorded source links. Words alone do not establish reliance.'}
    c.set('objection lodged',**info)


@operation('withdraw-dispute','objection-note','omission-shape')
def own_objection(c):
    token=c.d['objection']
    r=c.s['objections'].get(token)
    need(r and 'subject' in r and (c.personal()==r['owner'] if r['owner'] else c.by==r['by']),
         'own dispute only')
    ref=r['subject']
    if c.op=='objection-note':
        if 'note' in c.d:
            c.expect('objection note')
            need(word(c.d['note']),'private statement')
            r.setdefault('notes',[]).append(c.d['note'])
        else:
            c.expect('objection')
        c.set('your private notes',notes=r.get('notes',[]))
        return
    need(not r.get('withdrawal'),'already withdrawn')
    if c.op=='omission-shape':
        c.expect('objection gap')
        need('completeness' in r['targets'] and ref in c.s['facts'] and not r.get('gap')
             and word(c.d['gap']),'describe the missing part')
        r['gap']=c.d['gap']
        r['changeSeq']=c.seq
        signal_reliance(c,ref,r['targets'],r['timing'])
        c.set('gap described',position=label(c.s,token),determination=False)
        return
    c.expect('objection')
    r['withdrawal']=c.request
    r['changeSeq']=c.seq
    # A withdrawal updates the same readers as the original challenge,
    # including when the signer is a witness with no personal seat.
    if r.get('line') in c.s['terms']['lines']:
        for who in protected(c.s,r['line']):
            p=c.s['people'][who]
            p['readAfter']=max(p.get('readAfter',0),c.now)
    signal_reliance(c,ref,['withdrawal'],r['timing'],objection=token)
    # The signer can end this objection without obtaining reading authority
    # for other people's challenges or for linked source statements.
    c.set('objection withdrawn',original=ref,history=[label(c.s,token)])


@operation('answer-premise')
def answer(c):
    c.expect('statement answer detail interest')
    ref=c.d['statement']
    f=c.s['facts'].get(ref)
    need(f and c.by==f['by'],'supplier only')
    kind=c.d['answer']
    need(kind in ('stand by','supplement','confirmed','error known','knowing silence',
                  'manufacture','false retraction') and word(c.d['detail']) and word(c.d['interest']),
         'state the response and any interest')
    if kind=='false retraction':
        need(f['retracted'],'identify an actual retraction')
    if kind=='knowing silence':
        need(any(x['kind']=='error known' for x in f['life']),'knowledge not established')
    amendment(c,ref,kind,detail=c.d['detail'],interest=c.d['interest'])
    c.set('supplier statement only',original=ref,determination=False,act=c.request)


@operation('retract')
def retract(c):
    c.expect('statement')
    s=c.s
    ref=c.d['statement']
    f=s['facts'].get(ref)
    need(f and not f['retracted'],'live statement')
    successors=c.plan(f['line']).get('institutional',{})
    need(c.by==f['by'] or successors.get(f['by'])==c.by,'supplier or enrolled successor only')
    f['retracted']=c.request
    token=c.action(f['line'],'retract',statement=ref)
    for _,a in sorted(s['asks'].items()):
        if a['line']==f['line'] and ref in linked(s,a['id']):
            for person in people(s,a):
                notice(s,person,'premise retracted',c.now,act=a['id'],statement=ref,
                       choice='review and proceed expressly or leave it held')
            a['traces'].append({'at':c.now,'kind':'retraction','subject':ref})
    amendment(c,ref,'retraction')
    c.set('future reliance held',statement=ref,act=token,past='stands')


@operation('review-basis','proceed-on-record')
def rely(c):
    c.expect('ask' if c.op=='review-basis' else 'ask view')
    a=lookup(c)
    p=c.personal()
    s=c.s
    need(p in people(s,a) and a['state'] in OPEN,'pending own work')
    v=state_digest(s,a)
    if c.op=='review-basis':
        c.set('basis now',asOf=c.now,statements=presentation(s,a),disputes=reliance_warnings(s,a),view=v)
        return
    need(c.d['view']==v and p in a['votes'] and c.live(a['votes'][p]['until']),'current informed authority')
    data={'person':p,'by':c.by,'act':c.request,'snapshot':v,'at':c.now,'ask':a['id'],
          'vote':a['votes'][p]['act'],'warning':reliance_warnings(s,a)}
    a['accepted'][p]=data
    a['traces'].append({'kind':'named reliance',**data})
    c.set('this reliance only',act=c.request,expiry=a['votes'][p]['until'])


def usable_statement(c,view):
    return (c.live(view['until']) and not view['withdrawn'] and
            not any(x['kind']=='correction' for events in view['life'].values() for x in events))


@operation('retrieve','use-record','change-notices','end-reliance','expect-reliance')
def retrieve(c):
    s=c.s
    if c.op=='change-notices':
        c.expect('')
        need(c.by not in s['retired'],'retired channel')
        notices=[v for v in s['readings'].get(c.by,[])
                 if (report_reader(s,c.by,v['statement']) if v['statement'] in s['proofs']
                     else may_read(c,ref_line(s,v['statement'])))]
        if c.seat and notices:
            hold(c.signed>s['people'][c.seat].get('readAfter',s['activation']['at']),
                 'sign again to read the current record')
        c.set('standard delivery',notices=notices,asOf=c.now)
        return
    if c.op=='end-reliance':
        c.expect('retrieval')
        r=s['reliance'].get(c.d['retrieval'])
        need(r and r['reader']==c.by and r['kind']!='examination' and not r.get('closed')
             and (report_reader(s,c.by,r['subject']) if r.get('report') else
                  may_read(c,ref_line(s,r['subject']))),'own open reliance')
        r['closed']=c.request
        c.set('this reliance ended',previousUses=len(r['uses']))
        return
    ref=c.d['statement']
    if c.op=='expect-reliance' and ref in s['proofs']:
        c.expect('statement expected' if 'expected' in c.d else 'statement')
        report_reliance(c,ref,c.request,'known',c.d.get('expected'))
        c.set('reliance expected',record=c.request)
        return
    f=s['facts'].get(ref)
    need(f and may_read(c,f['line']),'no reading power')
    if c.op=='use-record':
        c.expect('statement retrieval shown')
        r=s['reliance'].get(c.d['retrieval'])
        need(r and not r.get('report') and r['reader']==c.by and r['kind']=='reliance'
             and r['subject']==ref and not r.get('closed'),
             'no retrieval for this use')
        forward_notices(c,ref)
        v=visible(s,ref)
        if digest(v)!=c.d['shown'] or r['view']!=v or not usable_statement(c,v):
            c.keep('held','reread the current basis',asOf=c.now,current=v,used=False)
            return
        r['uses'].append({'act':c.request,'at':c.now,'view':v})
        r['lastUseSeq']=c.seq
        c.set('named reliance',shown=v,asOf=c.now,act=c.request)
        return
    extra=' expected' if 'expected' in c.d else ''
    if c.op=='retrieve' and 'derivative' in c.d:
        extra+=' derivative'
    c.expect(('statement kind' if c.op=='retrieve' else 'statement')+extra)
    kind=c.d['kind'] if c.op=='retrieve' else 'known'
    expected=c.d.get('expected')
    need(kind in ('examination','reliance','known') and (kind=='known')==(c.op=='expect-reliance'),
         'declare purpose')
    need(expected is None or (kind!='examination' and integer(expected,1) and c.live(expected)),
         'future reliance only')
    bound_pending(c,ref,expected)
    if kind=='reliance':
        forward_notices(c,ref)
    v=None if kind=='known' else visible(s,ref)
    s['reliance'][c.request]={'subject':ref,'kind':kind,'reader':c.by,'at':c.now,'readSeq':c.seq,
                              'view':v,'uses':[],'expected':expected}
    if kind=='known':
        c.set('reliance expected',record=c.request)
    else:
        c.set('examination copy' if kind=='examination' else 'retrieval for reliance',
              kind=kind,asOf=c.now,view=v,retrieval=c.request,check={'operation':'retrieve','statement':ref},
              limit='Unrecorded readers cannot be notified. Check again at use.')
        if 'derivative' in c.d:
            from .presentation import draft
            draft(c,f['line'],v)


def challenged_rows(s,line,supplier):
    return [visible(s,k) for k,v in sorted(s['facts'].items()) if v['line']==line and
            v['by']==supplier and v['objections']]


@operation('challenged-statements')
def challenged(c):
    c.expect('line supplier')
    line=c.d['line']
    c.plan()
    need(may_read(c,line),'no reading power')
    rows=challenged_rows(c.s,line,c.d['supplier'])
    c.set('statement history',asOf=c.now,statements=rows)
    from .presentation import issue_history
    issue_history(c,line,c.d['supplier'])


def search(s,line,ref):
    keys=[k for k,f in sorted(s['facts'].items()) if f['line']==line and
          (k==ref or ref.casefold() in f['text'].casefold())]
    matches={k:discovered(s,k,line) for k in keys}
    uses=[{'statement':r['subject'],'uses':r['uses'],'reader':r['reader'],
           'warning':warnings(s,r['subject'])} for _,r in sorted(s['reliance'].items())
          if not r.get('report') and r['uses'] and any(k in linked(s,r['subject']) for k in keys)]
    framed=[a['id'] for _,a in sorted(s['asks'].items()) if a['line']==line and
            any(ref.casefold() in row['text'].casefold() for row in a['body']['batch'])]
    return dict(statements=matches,wordMatches=framed,uses=uses)


@operation('dependent-acts','coverage-accepted')
def discover(c):
    c.expect('line reference' if c.op=='dependent-acts' else 'line reference search')
    who=c.holder(active=False)
    ref=c.d['reference']
    s=c.s
    line=c.d['line']
    need(word(ref,240),'reference or remembered words')
    result=search(s,line,ref)
    snapshot=digest(result)
    prior=[k for k,q in sorted(s['questions'].items()) if q.get('person')==who and
           q.get('line')==line and q.get('reference')==ref and q.get('acceptance')]
    if c.op=='coverage-accepted':
        q=s['questions'].get(c.d['search'])
        need(q and q['person']==who and q['line']==line and q['reference']==ref and q['unlinked']=='open',
             'own open search')
        hold(q['snapshot']==snapshot,'coverage changed')
        q.update(unlinked='accepted by the reader',acceptance=c.request)
        c.set('this coverage accepted',newActs='still covered')
        return
    status='accepted by the reader' if any(s['questions'][k]['snapshot']==snapshot for k in prior) else 'open'
    s['questions'][c.request]={'person':who,'line':line,'reference':ref,'unlinked':status,
                               'when':c.now,'matches':list(result['statements']),'snapshot':snapshot}
    c.set('search of recorded presentations',asOf=c.now,fromSequence=s['activation']['seq'],
          through=c.seq,scope='This collection and its registered paths only.',
          standard='Premise links and literal words in local requests. A word match cannot prove motive.',
          **result,unlinked=status,accepted=prior,search=c.request,certainty='Unlinked activity may remain.')
