
"""Private, dated account built from destination promises before effects."""
from .codec import identifier, integer, word, digest, unique, fields, verifies
from .kernel import operation, advance, need, hold
from .evidence import (dispute, warnings, linked, visible, label, report_reader,
                       report_reliance, forward_notices)
from .protection import affected, holds_for
from .terms import CLEARING
from .faces import report_copy, snapshot, narrow


SECTIONS=('rows','acts','events','duties','open','candidateAnchors','instructions','changes',
          'findings','motion','pressure','standing','notices','examinations','dependents','handling','obstruction','equations','statements','directions','routing','observations','corrections','deliveryCounts')
SNAP='This is not a live feed.'
SELECTION='The person selected the starting point, order and sections.'


@advance
def arrival(c):
    if c.op!='deliver' or not c.s['terms']:
        return
    record_attempt(c,c.packet,c.received)


def record_attempt(c,packet,received,*,aborted=False):
    d=packet['body']['data']
    a=c.s['asks'].get(d.get('ask')) if identifier(d.get('ask')) else None
    actor=packet['by']
    if a and actor in c.plan(a['line'])['carriers']:
        ref=digest(packet)
        # A rollback can discard a provisional entry, never its signed
        # presentation. A later retry has its own occurrence in this ledger.
        row={'kind':'attempt','at':received,'seq':c.seq,'by':actor,'act':ref,
             'attempt':digest([c.seq,ref]),'line':a['line'],'ask':a['id'],
             'row':d.get('row') if identifier(d.get('row')) else None,
             'occurrence':a['body']['occurrence']}
        if aborted:
            row['outcome']='rolled back before entry'
        c.s['actions'].append(row)


def date_header(s,person,lo,hi,at):
    return {'head':{'by':s['pins']['services'][0],'duty':'Account for changes, standing and outstanding obligations.',
                    'sources':['local commitments','destination entries','signed acts','statements and challenges',
                               'recorded reliance and declared dependencies','local findings and corrections'],
                    'gaps':['Outside destinations and undeclared links have not been examined.'],
                    'intervalBasis':'After the starting position through this answer. Open rows carry forward. '
                         'A time boundary overlapping an expiry can include that expiry again.',
                    'protectedRelations':'Challenges and reliance are grouped from the last personal account '
                         'or return at or before the start. They can predate the chosen interval. '
                         'No filing times are supplied here.',
                    'interval':[lo,hi],'limits':'Other destinations and unlinked activity may be missing. '+SNAP},
            'asOf':at,'through':hi,'since':lo,'scope':affected(s,person),
            'coverage':'This local collection only. Other paths and outside effects remain unexamined.',
            'dated':snapshot(at),'notice':SNAP,
            'everSince':'Choose a recorded position and ask what changed since it.',
            'selection':SELECTION,'answerable':'the local register',
            'contradictions':{'independent':False,
               'limit':'The private signal and the desk it may need to contradict share this host.',
               'reviews':{line:{'asOf':r[-1]['at'] if r else None,
                                'validThrough':r[-1]['until'] if r else None,
                                'refreshDue':not r or not s['clock'] or
                                 at+s['terms']['limits']['tolerance']>=r[-1]['until']}
                         for line in affected(s,person) for r in [s['independent'].get(line,[])]}}}


def personal_warnings(s,key,person):
    # The challenge must travel, but a link to a private decision must not.
    result=[]
    for warning in warnings(s,key):
        act=s['authority'].get(warning['object'])
        if act and not personal_act(act,person,s):
            warning={'object':'private basis','disputed':warning['disputed'],'targets':warning['targets']}
        if warning not in result:
            result.append(warning)
    return result


def personal_chronology(entries):
    return [{k:v for k,v in row.items() if k!='yeses'} for row in entries]


def protected_start(s,person,lo):
    """An arbitrary cut must not locate a private change by repeated narrowing.

    Only this person's earlier account and return boundaries count. Never
    consult what they selected, how they ordered it, or any offline directions.
    """
    starts=[0]
    starts.extend(t['seq'] for t in s.get('tellings',{}).values()
                  if t['person']==person and t['seq']<=lo)
    return max(starts)


def private_notices(s,person,lo,hi):
    boundary=protected_start(s,person,lo)
    changes=[]
    for n in s['notices'][person]:
        private=n['kind'] in ('contradiction','statement challenged')
        if not (boundary if private else lo)<n['seq']<=hi:
            continue
        ref=n.get('address') or n.get('reference')
        if identifier(ref) and ref in s['authority'] and not personal_act(s['authority'][ref],person,s):
            continue
        if private:
            # A holder of the line need not be a reader of this report.
            # This account is not a log of the time someone else objected.
            if ref in s['proofs'] and not report_reader(s,person,ref):
                continue
            changes.append({k:n[k] for k in ('kind','address','statement','targets') if k in n})
        elif n['kind']=='stop':
            yield {**n,'history':personal_chronology(n['history'])}
        elif n['kind']=='destination entry' and n['disposition']=='released':
            yield {**n,'reason':'reservation released'}
        else:
            yield n
    # Interleaving a challenge with dated notices would put its time back.
    yield from sorted(changes,key=digest)


def conflicting_records(s,line,paths,through):
    # A signed answer from a different history has no comparable journal
    # position here. Later discovery can qualify a past examination.
    return sorted({r['row'] for r in s.get('differentRecords',{}).values()
                    if r['line']==line and r['start']<=through and covered(s,line,paths,r['ask'])})


def different_record(c,ask,row,reply,here):
    from .evidence import signal_reliance
    from .kernel import invalidate
    s=c.s
    a=s['asks'][ask]
    line=a['line']
    ref=digest(reply)
    records=s.setdefault('differentRecords',{})
    if ref in records:
        return
    start=s['arrivals'][ask]['seq']
    records[ref]=dict(ask=ask,row=row,line=line,here=here,seq=c.seq,start=start,
                      signed=reply,there=reply['body']['result']['state'])
    # Do not combine the exposure of two disconnected copies, release the
    # allowance for fresh use or infer which copy is the sole survivor.
    s['controls'][line]['uncertainEntry']=True
    invalidate(s,line,'conflicting signed destination evidence')
    for key,r in sorted(s['proofs'].items()):
        if r['line']==line and any(span['through']>=start and covered(s,line,span['paths'],ask)
                                  for span in r['spans']):
            signal_reliance(c,key,['accounting','completeness'],report_change=True)


def rows(s,lines,until=None,person=None):
    out=[]
    for key,m in sorted(s['manifest'].items(),key=lambda p:(p[1]['seq'],p[0])):
        if m['line'] not in lines or (until is not None and m['seq']>until):
            continue
        e=s['entries'][s['done'][key]] if key in s['done'] else None
        if e and until is not None and e['seq']>until:
            e=None
        disposition=e['kind'] if e else 'unresolved'
        if e and e['kind']=='released' and e['why']=='expired at receiver':
            disposition='expired'
        detail={'row':key,'kind':m['kind'],'committed':m['at'],'sequence':m['seq'],
                'line':m['line'],'state':disposition,'effect':e['at'] if e else None,
                'entrySeq':e['seq'] if e else None,'observed':e['kind'] if e else None,
                'debt':None if e else 'Still owed. No closing entry in the examined span.',
                'closure':None if e else 'The register owes a signed destination entry or release for this row.',
                'reason':e['why'] if e else 'No closing evidence yet.','challenge':personal_warnings(s,key,person),
                'effectCount':1 if e else 0}
        if m['kind']=='note':
            a=s['asks'][m['ask']]
            from .standing import personal_spans
            detail.update(personal_spans(s,a['body'],person))
            if disposition=='released':
                detail['reason']='reservation released'
            detail.update(attempts=len([r for r in s['actions'] if r.get('kind')=='attempt'
                             and r['row']==key and r['ask']==a['id'] and (until is None or r['seq']<=until)]),
                          recall=m['recall'],yesExpiry=m['expires'],occurrence=m['occurrence'],
                          premises=[visible(s,ref) for ref in a['body']['premises']],
                          original=[a.get('presented',{}).get(k,{}).get('statements',{})
                                    for who,k in m['yeses'].items() if who==person],
                          conditionHistory=[{'kind':r['kind']} for r in a['conditions']
                                            if r['kind']!='set rejected'],
                          objectionHistory=[{'condition':r['condition'],'statement':r['statement']}
                                            for r in a['carrier']['objections']],
                          delivery=detail['reason'] if e else None)
        conflicts=[r for r in s.get('differentRecords',{}).values()
                   if r['row']==key and r['ask']==m.get('ask') and (until is None or r['seq']<=until)]
        if conflicts:
            detail.update(localDisposition=disposition,state='unresolved',conflictAt=max(r['seq'] for r in conflicts),
                          anotherCopy=sorted({r['there'] for r in conflicts}),
                          combinedCount=None,debt='The destination signed incompatible answers for this item.',
                          closure='An account of the difference is still owed.')
            detail['reason']='The local record alone cannot establish what happened across copies.'
            detail['delivery']=detail['reason']
        personal=[r for r in s.get('acceptedGaps',{}).get(person,{}).get(key,())
                  if until is None or r['seq']<=until]
        # A new copy with the same answer does not re-open the person's
        # decision. A materially different answer creates its own question.
        if personal and personal[-1]['basis']==blank_basis(detail):
            detail.update(accepted=personal.pop(),debt=None,closure=None)
        if personal:
            detail['earlierAcceptances']=personal
        out.append(detail)
    return out


def blank_basis(row):
    return digest([row['row'],row['kind'],row.get('localDisposition'),row.get('anotherCopy')])


def blank_digest(row):
    # The attempt count inside a particular reading period is a view of
    # the row. The current total is in the full row and must still match.
    return digest({k:v for k,v in row.items() if k!='attemptsInSpan'})


def personal_blank(s,who,row):
    m=s['manifest'][row['row']]
    if not row['debt']:
        return False
    if m['kind']=='amends':
        return who in m['personFacility'] and row['row'] not in s['done']
    return (m['kind']=='note' and row['row'] in s['done'] and 'localDisposition' in row
            and m['line'] in affected(s,who))


def directions(s,who):
    return s.get('directions',{}).get(who,[])


def direct(c,who):
    c.s.setdefault('directions',{}).setdefault(who,[]).append(
        dict(act=c.request,by=c.by,at=c.now,seq=c.seq,kind=c.op,request=c.d))


def personal_act(row,who,s):
    if row['kind']=='renew':
        return s['instructions'][row['context']['instruction']]['person']==who
    if row['kind'] in ('no','stop','return','yes','yes-span','temporary handling','confirm-instruction',
                       'withdraw-instruction','withdraw-grant','participate','complete-failure-choice'):
        return row['owner']==who
    if row['kind'] in ('clear','reopen'):
        return row['context']['person']==who
    return True


def position(s,who,key):
    # A date alone can be ambiguous. Exact positions survive equal clock readings.
    if integer(key,0,s['seq']-1):
        return key
    if fields(key,'return'):
        # The person can keep a signed return even if its answer never
        # arrived. Start at what was owed then, with current warnings.
        prior=s.get('tellings',{}).get(key['return']) if identifier(key['return']) else None
        return prior['since'] if prior and prior['kind']=='own-return' and prior['person']==who else None
    if fields(key,'row'):
        row=s['manifest'].get(key['row']) if identifier(key['row']) else None
        return row['seq']-1 if row and row['line'] in affected(s,who) else None
    if identifier(key):
        for r in reversed(directions(s,who)):
            if r['kind'] in ('account','return-account') and key in ('last',r['act']):
                return r['seq']
        if key=='last':
            return None
        for section in ('authority','manifest','facts'):
            item=s[section].get(key)
            if item and item.get('line') in affected(s,who) and (section!='authority' or personal_act(item,who,s)):
                return item['seq']-1
        if key in s['findings'] and s['findings'][key]['person']==who:
            return s['cases'][s['findings'][key]['check']]['seq']-1
        if key in s['proofs'] and s['proofs'][key]['person']==who:
            return s['proofs'][key]['through']
    return None


def instruction_views(c,person):
    from .standing import limit, instruction_view
    s,now=c.s,c.now
    views=[]
    for name,row in s['instructions'].items():
        if row['person']!=person:
            continue
        t=row['terms']
        reading=instruction_view(c,row)
        active=not reading['blocks']
        lapse=('A fresh decision is still required before use. The stated limits apply.'
               if active else 'This instruction cannot start work now. See the recorded reasons.')
        views.append({'id':name,'line':row['line'],'age':now-t['from'],'remaining':max(0,row['end']-now),
                      'until':row['end'],'idleLimit':t['idle'],'description':t['description'],
                      'last':row['last'],'stale':reading['needsConfirmation'],'blocks':reading['blocks'],
                      'sharedUnits':reading['sharedUnits'],'sharedCount':reading['sharedCount'],
                      'needsConfirmation':reading['needsConfirmation'],'dormant':reading['dormant'],
                      'withdrawn':row['withdrawn'],'completed':row['used'],'outstanding':row['held'],
                      'from':t['from'],'person':person,'operator':t['operator'],'recipient':t['recipient'],
                      'remainingExposure':limit(row)-row['used']-row['held'],'renewals':row['renewals'],
                      'history':row['history'],'screen':'Stop the next action','roles':reading['roles'],
                      'repetition':reading.get('repetition'),'span':reading['span'],
                      'lapse':lapse,'stop':reading['stop'],'requirement':reading['requirement']})
    return views


def delivery_counts(attempts,entries):
    """Compare the two destination counts explicitly. A release is an entry."""
    n=len(attempts)
    received=sum(r['observed']=='fulfilled' for r in entries)
    total=sum(r['effectCount'] for r in entries)
    differences=[dict(attempts=n,comparedWith=name,count=value)
                 for name,value in [('destinationEntries',total),('receivedItems',received)]
                 if n!=value]
    return dict(attempts=n,destinationEntries=total,receivedItems=received,
                releases=sum(r['observed']=='released' for r in entries),
                differentCounts=bool(differences),differences=differences,
                attemptsDifferFromEntries=n!=total,attemptsDifferFromReceived=n!=received,
                scope='This local copy only. An attempt proves no delivery. A release counts as an entry.')


def relations(c,person,lo,hi,lines,allrows):
    """The original state is the starting point. Its new links supply the reason.

    Keep the full current record available independently of these suggestions.
    Only open obligations carry forward merely because they remain open.
    """
    s,now=c.s,c.now
    boundary=protected_start(s,person,lo)
    at_start=s['journalMoments'][lo-1] if lo else None
    anchors={}
    def add(k,seq,relation):
        row=anchors.setdefault(k,{'state':k,'from':max(0,seq-1),'because':[]})
        if relation not in row['because']:
            row['because'].append(relation)
    def contested(subject):
        for key in linked(s,subject):
            for token in s['warnings'].get(key,[]):
                obj=s['objections'][token]
                if boundary<obj.get('changeSeq',obj['seq'])<=hi:
                    return True
        return False
    def expired(until):
        # Do not drop a possible expiry inside the starting uncertainty.
        return until<=now and (at_start is None or at_start[0]<=until)
    def withdrawn(view):
        return any(lo<s['authority'][s['facts'][key]['retracted']]['seq']<=hi
                   for key in view['withdrawn'])
    dependents=[]
    statements=[]
    facts={key:v for key,v in s['facts'].items() if v['line'] in lines}
    def suggest(key,reason):
        add(key,facts[key]['seq'],reason)
    for key,f in sorted(facts.items(),key=lambda item:item[1]['seq']):
        view=visible(s,key)
        statements.append(view)
        if contested(key):
            suggest(key,'contradiction')
        if withdrawn(view):
            suggest(key,'withdrawn')
        if expired(f['until']):
            suggest(key,'expired')
        if lo<f['seq']<=hi:
            for source in linked(s,key)[1:]:
                if source in facts:
                    suggest(source,'derived statement')
            if f['changedFrom'] in facts:
                suggest(f['changedFrom'],'correction')
    for a in sorted(s['asks'].values(),key=lambda a:(a['startedAt'],a['id'])):
        if a['line'] not in lines:
            continue
        for key in linked(s,a['id']):
            if key not in facts:
                continue
            if lo<a['startedAt']<=hi:
                suggest(key,'dependency')
            view=visible(s,key)
            dependents.append({'statement':key,'ask':a['id'],'state':a['state'],
                               'warnings':view['challenges'],'withdrawn':view['withdrawn'],
                               'life':view['life']})
    # Distinguish undertaking to use a statement from actually relying on it.
    # No caller receives the private journal positions, reader or retrieval.
    for token in sorted(s['reliance']):
        r=s['reliance'][token]
        if r.get('report') or r['kind']=='examination' or r['subject'] not in facts:
            continue
        use=boundary<r.get('lastUseSeq',0)<=hi
        if not use and not boundary<r['readSeq']<=hi:
            continue
        why=('reliance' if use else 'retrieved for reliance' if r['kind']=='reliance'
             else 'reliance expected')
        for key in linked(s,r['subject']):
            if key in facts:
                suggest(key,why)
    for key,a in sorted(s['authority'].items(),key=lambda pair:pair[1]['seq']):
        if a['line'] not in lines or not personal_act(a,person,s):
            continue
        if contested(key):
            add(key,a['seq'],'contradiction')
        if a['kind']=='appointment' and a['context'].get('premise') in facts:
            premise=a['context']['premise']
            if lo<a['seq']<=hi:
                suggest(premise,'dependency')
                add(key,a['seq'],'appointment with a recorded premise')
            view=visible(s,premise)
            dependents.append({'statement':premise,'appointment':key,'warnings':view['challenges'],
                               'withdrawn':view['withdrawn'],'life':view['life'],
                               'disputes':warnings(s,key)})
    for row in allrows:
        key=row['row']
        entered=lo<(row['entrySeq'] or 0)<=hi
        if lo<row.get('conflictAt',0)<=hi:
            add(key,row['sequence'],'conflicting signed records')
        if row['state']=='expired' and entered:
            add(key,row['sequence'],'expired')
        if row['state']=='unresolved':
            add(key,row['sequence'],'uncertainty accepted' if row.get('accepted') else 'open row')
        if row['challenge'] and contested(key):
            add(key,row['sequence'],'contradiction')
        if row['sequence']<=lo and entered:
            add(key,row['sequence'],'older commitment changed')
        for f in row.get('premises',[]):
            dependents.append({'statement':f['id'],'row':key,'warnings':f['challenges'],
                               'withdrawn':f['withdrawn'],'life':f['life']})
            for root in linked(s,f['id']):
                if root not in facts:
                    continue
                if lo<row['sequence']<=hi:
                    suggest(root,'dependency')
                if entered and row['observed']=='fulfilled':
                    suggest(root,'consequence')
            if withdrawn(f) or contested(f['id']) or expired(f['until']):
                add(key,row['sequence'],'changed basis')
    changes={m['finding'] for m in s['motions'][person] if m['event'] in
             ('withdrawal','basis disputed','reply to contradiction') and lo<m['seq']<=hi and 'finding' in m}
    for ref,f in s['findings'].items():
        if f['person']==person and (ref in changes or expired(f['until'])):
            add(ref,s['cases'][f['check']]['seq'],'basis of authority changed')
    return anchors,dependents,statements


def assemble(c,person,lo,hi):
    s,now=c.s,c.now
    lines=affected(s,person)
    allrows=rows(s,lines,hi,person)
    # A renewed attempt can follow a closed row. Count even a presentation
    # without a matching promise, without displaying its caller-supplied label.
    attempts=[a for a in s['actions'] if a['kind']=='attempt' and a['line'] in lines and lo<a['seq']<=hi]
    by_row={}
    for a in attempts:
        key=(a['ask'],a['row'])
        by_row[key]=by_row.get(key,0)+1
    counts=delivery_counts(attempts,[r for r in allrows if (r['entrySeq'] or 0)>lo])
    counts['interval']='After the chosen position through the date of this account.'
    changed=[]
    for x in allrows:
        if x['kind']=='note':
            key=x['row']
            x['attemptsInSpan']=by_row.pop((s['manifest'][key]['ask'],key),0)
        if (x['sequence']>lo or (x['entrySeq'] or 0)>lo or x.get('attemptsInSpan')
                or x.get('accepted',{}).get('seq',0)>lo or x.get('conflictAt',0)>lo):
            changed.append(x)
    counts['attemptsWithoutMatchingRow']=sum(by_row.values())
    if any(x.get('conflictAt') for x in allrows):
        counts.update(combinedCount=None,caution='The destination signed incompatible answers across copies.')
    opened=[x for x in allrows if x['state']=='unresolved']
    acts=[]
    for k,a in s['authority'].items():
        if (a['line'] not in lines and not (a['kind'] in ('return','complete-failure-choice') and a['owner']==person)) or not lo<a['seq']<=hi:
            continue
        if not personal_act(a,person,s):
            continue
        delegated=a['kind'] in ('clear','reopen') and a['owner']!=person
        custody=s['clearings'].get(k)
        extra={}
        if a['kind']=='yes-span':
            from .standing import roles
            extra=dict(instruction=a['context']['instruction'],petition=a['context']['petition'],
                       count=a['context']['count'],roles=roles(s['instructions'][a['context']['instruction']]))
        acts.append({'id':k,'kind':a['kind'],'line':a['line'],'when':a['at'],'seq':a['seq'],**extra,
                     'by':a['by'] if a['owner']==person or delegated else None,'onMyBehalf':delegated,
                     'custody':{'wording':CLEARING,'key':custody['by'],'when':custody['at'],
                                'recorded':True} if custody else None,
                     'mine':a['owner']==person
                            or a['context'].get('holder')==person,
                     'disputes':personal_warnings(s,k,person),'accessCondition':a['context'].get('conditions')
                         if a['owner']==person else None})
    acts.sort(key=lambda r:r['seq'])
    anchors,dependents,statements=relations(c,person,lo,hi,lines,allrows)
    duty=[{'line':k,'myNo':s['no'][k].get(person),'holds':[key for key,seat in holds_for(s,k)
           if seat==person],'interrupted':bool(s['controls'][k]['claims']),
           'state':dict(s['exposure'][k]),'outstanding':sum(1 for row in opened if row['line']==k)}
           for k in lines]
    notices=list(private_notices(s,person,lo,hi))
    events=[{'act':r['act'],'line':s['authority'][r['act']]['line'],'stop':r['seen'],
             'entries':personal_chronology(r['entries'])} for r in s['chronology'] if
             s['authority'][r['act']]['owner']==person and lo<s['authority'][r['act']]['seq']<=hi]
    challenges=[]
    for key,r in s['proofs'].items():
        if r['person']==person:
            view=reading(s,key)
            concerns=view['objections']
            if concerns:
                challenges.append({'report':key,'targets':concerns,'scope':r['line'],'recheck':r.get('recheck'),
                                   'rechecks':view['rechecks']})
    transitions={v.get('act') for v in s['consequences'].values() if v['person']==person}
    from .routing import personal_routes
    from .assistance import history
    from .equations import personal_view
    from .checks import interval_account, maintenance_records
    preserved=maintenance_records(s,person)
    cases=sorted((case for case in s['cases'].values() if case['person']==person),
                 key=lambda case:(case['seq'],case['id']))
    return {'statements':statements,'directions':directions(s,person)[:],
            'routing':personal_routes(s,person,lo,hi),
            'corrections':s.get('tellingChallenges',{}).get(person,[])[:],
            'observations':observation_counts(s,lines),'deliveryCounts':counts,
            'equations':{k:personal_view(s,k) for k in lines},'handling':history(s,person),'obstruction':[item for item in s['workLog']
                if item.get('person')==person and lo<item['seq']<=hi],
            'rows':changed,'acts':acts,'events':events,'open':opened,'duties':duty,
            'candidateAnchors':sorted(anchors.values(),key=lambda a:(a['from'],a['state'])),
            'instructions':instruction_views(c,person),'changes':[r for r in s['changes'] if r['line'] in lines
                       and (r['kind']!='transition' or r['basis'] in transitions)],
            'findings':[{'claim':k,'asOf':v['at'],'until':v['until'],'basis':v['proof'],
                         'challenge':v['challenges'],'objections':warnings(s,k),'withdrawn':v['withdrawn'],'consequence':v['consequence']}
                        for k,v in s['findings'].items() if v['person']==person],
            'motion':[x for x in s['motions'][person] if lo<x['seq']<=hi],
            'pressure':{line:len(s['invites'].get(line,[])) for line in lines},
            'standing':{'processing':s['people'][person]['processing'],'myAuthority':
                        'held' if s['people'][person]['competing'] else 'under present terms',
                        'arrangement':s['activation']['proposal'],'underProtest':preserved,
                        'caseIntervals':[interval_account(case,now,preserved) for case in cases]},
            'notices':notices,'examinations':challenges,'dependents':dependents}


def telling(c,person,lo):
    s,when=c.s,c.now
    section=assemble(c,person,lo,s['seq'])
    # Personal direction is available on request only. A routine telling names
    # the corrected state without resurfacing a retired finding as a headline.
    del section['directions']
    del section['corrections']
    hidden=s['privacy'].get(person,{})
    section['findings']=[{'claim':r['claim'],'asOf':r['asOf'],'withdrawn':r['withdrawn']}
                         if r['claim'] in hidden else r for r in section['findings']]
    section['motion']=[r for r in section['motion'] if r.get('finding') not in hidden]
    retired={v.get('act') for v in s['consequences'].values() if v['finding'] in hidden}
    section['changes']=[r for r in section['changes'] if r['basis'] not in retired]
    section['statements']=[r for r in section['statements'] if r['id'] not in hidden]
    section['acts']=[r for r in section['acts'] if r['id'] not in hidden]
    section['events']=[r for r in section['events'] if r['act'] not in hidden]
    section['notices']=[r for r in section['notices']
                        if not any(identifier(r.get(field)) and r[field] in hidden for field in ('address','reference','statement','finding','stop','act'))]
    edition=s['returns'][person]['act']
    return {**date_header(s,person,lo,s['seq'],when),**section,'openCount':len(section['open']),
            'answersOwed':sum(bool(r['debt']) for r in section['open']),'edition':edition,
            'selection':'Return account. Choose any starting point, order and sections for another reading.'}


def remembered(c,person,moment):
    """Can all possible cuts at this processing time give the same account?

    The chosen limits and clock order make both endpoints monotone after
    activation. Compare the entire personal history at the two extreme cuts,
    even if the reader asks for only one section. A stranger's reading in
    the uncertain span cannot turn an answer into a timing signal.
    """
    s=c.s
    start=s['activation']['seq']
    bounds=s['journalMoments']
    if (not integer(moment,1) or not c.clock or s['failureAt'] or
            moment>=bounds[-1][0] or moment<=bounds[start-1][1]):
        return None
    early=late=start
    for seq,(low,high) in enumerate(bounds[start:-1],start+1):
        if high<moment:
            early=seq
        if low<=moment:
            late=seq
        else:
            break
    if any(early<r['seq']<=late for r in directions(s,person)):
        return None
    first=assemble(c,person,early,c.seq)
    if early!=late and first!=assemble(c,person,late,c.seq):
        return None
    return first


@operation('account','return-account')
def account(c):
    whole=fields(c.d,'since')
    if not whole:
        c.expect('since sections order')
    person=c.personal(active=False)
    s=c.s
    if s['people'][person]['competing']:
        c.keep('fenced','competing claims remain frozen',receiptOnly=True)
        return
    selected=[k for k in SECTIONS if k!='directions'] if whole else c.d['sections']
    order=c.d.get('order','forward')
    need(unique(selected,1,test=lambda k:k in SECTIONS) and order in ('forward','reverse'),
         'direct the order and sections')
    key=c.d['since']
    if fields(key,'moment'):
        # The private journal index of a remembered time never leaves here.
        lo=key
        allrows=remembered(c,person,key['moment'])
    else:
        lo=position(s,person,key)
        allrows=assemble(c,person,lo,c.seq) if lo is not None else None
    if allrows is None:
        c.keep('held','what changed cannot be established',asOf=c.now,notice=SNAP,complete=False)
        return
    if c.op=='return-account':
        need(s['people'][person]['returnAt'],'no completed return')
    # A person can ask for these proofs. Neither a return nor a general
    # reading should surface a count or prompt about the opening view.
    if not whole and 'corrections' in selected:
        corrections=allrows['corrections']
        corrections.extend(r for r in s['corrections'] if r.get('kind')=='opening discrepancy'
                           and s['frontReadings'][r['reading']]['person']==person)
        corrections.sort(key=lambda r:r['at'])
    out={k:(list(reversed(allrows[k])) if order=='reverse' and type(allrows[k]) is list
            else allrows[k]) for k in selected}
    direct(c,person)
    if 'open' in selected:
        # Only a reading that showed this exact blank can support acceptance.
        eligible={r['row']:dict(shown=digest(r),current=blank_digest(r))
                  for r in allrows['open'] if personal_blank(s,person,r)}
        if eligible:
            s.setdefault('gapReviews',{})[c.request]=dict(by=c.by,at=c.now,rows=eligible)
    header=date_header(s,person,lo,c.seq,c.now)
    if fields(lo,'moment'):
        header['head']['timeBasis']='Local processing time in milliseconds. All possible starting positions give this same personal account.'
    c.set('account',reading=c.request,answersOwed=sum(bool(r['debt']) for r in allrows['open']),**header,sections=out,readOrder=selected,
          openCount=len(allrows['open']),completenessDisputes=allrows['examinations'])
    bind_telling(c,person)


@operation('retire-presentation','restore-presentation','account-front','one-event')
def selective(c):
    who=c.personal(active=False)
    s=c.s
    hold(not s['people'][who]['competing'],'return contested')
    hold(s['returns'].get(who,{}).get('state')!='open','use the limited return copy')
    hidden=s['privacy'].setdefault(who,{})
    options=[{'id':k,'line':v['line'],'at':v['at'],'kind':v['kind'],'warning':personal_warnings(s,k,who)}
             for k,v in s['authority'].items() if v['line'] in affected(s,who) and personal_act(v,who,s)]
    options+=[{'id':k,'at':v['at'],'kind':'finding','warning':v['challenges'],
               'withdrawn':v['withdrawn']} for k,v in s['findings'].items() if v['person']==who]
    options+=[{'id':k,'line':v['line'],'at':v['at'],'kind':'statement','warning':warnings(s,k)}
             for k,v in s['facts'].items() if v['line'] in affected(s,who)]
    if c.op=='account-front':
        c.expect('')
        c.set('your chosen presentation',asOf=c.now,notice=SNAP,items=[r for r in options if r['id'] not in hidden])
        # Bind the exact dated caller copy here, before any change in the
        # person's directions, the underlying record or the current device.
        view=dict(book=c.book,request=c.request,status=c.status,reason=c.reason,result=c.out)
        shown=narrow(c.op,view,{'at':c.now})
        s.setdefault('frontReadings',{})[c.request]=dict(person=who,at=c.now,baseline=digest(shown),
                                                       retirement=digest(hidden) if hidden else None)
        return
    c.expect('event')
    record=next((r for r in options if r['id']==c.d['event']),None)
    need(record,'your own record only')
    token=record['id']
    direct(c,who)
    if c.op=='one-event':
        f=s['findings'].get(token)
        if f:
            history=f['history']
            record.update(basis=f['proof'],correction=f.get('withdrawal'),decision=f['decision'])
        elif token in s['facts']:
            history=visible(s,token)
        else:
            a=s['authority'][token]
            history={k:v for k,v in a['context'].items()
                     if k!='votes' and (a['owner']==who or k not in ('conditions','holder'))}
        c.set('full context for examination',asOf=c.now,record=record,history=history,notice=SNAP)
    elif c.op=='restore-presentation':
        need(token in hidden,'already present')
        del hidden[token]
        c.set('restored to your opening view',preserved=True)
    else:
        hidden[token]=c.request
        c.set('removed from your opening view',preserved=True)


@operation('check-account-front')
def check_account_front(c):
    """Compare a signed opening with its own edition. No response is required."""
    c.expect('reply')
    person=c.personal(active=False)
    s=c.s
    hold(s['returns'].get(person,{}).get('state')!='open','use the limited return copy')
    reply=c.d['reply']
    issuer=s['pins']['services'][0]
    need(verifies(reply,issuer,'caller-reply'),'signed local reply required')
    body=reply['body']
    ref=body.get('request')
    issued=s.get('frontReadings',{}).get(ref) if identifier(ref) else None
    need(body.get('book')==c.book and body.get('status')=='ok' and issued
         and issued['person']==person,'your own opening view required')
    matched=digest(body)==issued['baseline']
    correction=None
    if not matched:
        proof=digest(reply)
        correction=next((r for r in s['corrections'] if r.get('kind')=='opening discrepancy'
                         and r['proof']==proof),None)
        if correction is None:
            # Only name fields present in the signed variation. Arbitrary
            # words, counts and items remain in the sealed evidence alone.
            result=body.get('result')
            additions=[k for k in ('anniversary','prompt','review','badge','setAside','front')
                       if type(result) is dict and k in result]
            correction=dict(kind='opening discrepancy',act=c.request,at=c.now,reading=ref,
                            proof=proof,against=issuer,cost='service',addedFields=additions,
                            retirementInForce=issued['retirement'] is not None)
            s['corrections'].append(correction)
    c.set('opening comparison',matched=matched,correction=correction,authority=False)


def covered(s,line,paths,ask):
    # An act on the whole line has no narrower path to examine.
    if ask is None:
        return set(s['terms']['lines'][line]['paths']).issubset(paths)
    return ask in s['asks'] and s['asks'][ask]['body']['path'] in paths


def examine(s,line,start,end,paths):
    declared=s['terms']['lines'][line]['paths']
    missing=sorted(set(declared)-set(paths))
    outside=sorted(set(paths)-set(declared))
    gaps=[]
    if missing:
        gaps.append('Unexamined paths: '+', '.join(missing))
    if outside:
        gaps.append('Outside this declaration: '+', '.join(outside))
    if not s['activation']['seq']<=start<=end<=s['seq']:
        gaps.append('Interval outside established local history.')
    def included(m):
        return m['line']==line and covered(s,line,paths,m.get('ask'))
    actual=[r for r in s['entries'] if start<=r['seq']<=end and included(s['manifest'][r['id']])]
    booked=[k for k,v in s['manifest'].items() if start<=v['seq']<=end and included(v)]
    count=len(actual)
    return {'from':start,'through':end,'paths':paths,'observed':count,'gaps':gaps,
            'standard':'Named local entries, releases and closures checked against commitments.',
            'source':'one local failure domain','ability':'Only this receiver and its declared paths.',
            'sourceCount':int(bool(set(declared)&set(paths)) and
                              max(start,s['activation']['seq'])<=min(end,s['seq'])),
            'limit':'The examiner, manifest and outcome stores share a host.',
            'statement':('What changed cannot be established.' if gaps else
                         ('No effect entered these examined paths in this span.' if not count else
                          'Local entries were observed in this span.')),
            'justified':not gaps,'booked':booked,'seen':[r['id'] for r in actual]}


def overlaps(left,right):
    return max(left['from'],right['from'])<=min(left['through'],right['through'])


def span_affected(proof,obj,same,span):
    if not same and 'completeness' not in obj['targets']:
        return False
    scopes=proof['spans']
    if 'span' in obj:
        scopes=[scopes[obj['span']]]
    return any(overlaps(span,old) for old in scopes) or (same and span in scopes)


def report_affected(s,source,token,address):
    # A notice follows exactly the intervals that acquire a warning on rereading.
    proof=s['proofs'].get(source)
    target=s['proofs'][address]
    return bool(proof and proof['line']==target['line'] and
                any(span_affected(proof,s['objections'][token],source==address,span)
                    for span in target['spans']))


def qualifications(s,line,ref,span):
    # Scope follows the challenged claim, not the new report identifier. Spans
    # are inclusive journal positions. A partial re-read cannot wash a gap away.
    out=[]
    for source,proof in s['proofs'].items():
        if proof['line']!=line:
            continue
        for token in s['warnings'].get(source,[]):
            obj=s['objections'][token]
            if span_affected(proof,obj,ref==source,span):
                warning=label(s,token)
                if ref!=source:
                    warning['targets']=['completeness']
                out.append({**warning,'objection':token})
    return out


def qualified(s,line,ref,span,index=None):
    warnings_now=qualifications(s,line,ref,span)
    view={**span,'warnings':warnings_now}
    gaps=[w for w in warnings_now if 'completeness' in w['targets']]
    defects=[d for d in s['proofs'].get(ref,{}).get('defects',[]) if d['span']==index]
    if defects:
        view['defects']=defects
    if any(w['disputed'] for w in gaps):
        view.update(statement='Open row. Completeness is disputed.',justified=False,
                    debt='The register owes an answer for this interval.')
    elif defects:
        # Withdrawing an objection cannot repair a demonstrably incomplete list.
        view.pop('debt',None)
        view.update(statement='The register omitted a recorded item. See the dated correction.',justified=False)
    elif gaps and ('debt' in span or (ref in s['proofs'] and not span['observed']
           and span['justified'] and any(s['objections'][w['objection']]['seq']>s['proofs'][ref]['seq']
                                        for w in gaps))):
        # Withdrawal ends that objection. It does not reinstate the earlier
        # negative. A new examination must make its own dated finding.
        view.pop('debt',None)
        view.update(statement='The objection was withdrawn. Ask for a fresh examination.',justified=False)
    conflicts=conflicting_records(s,line,span['paths'],span['through'])
    if conflicts:
        view.update(justified=False,statement='What changed cannot be established across copies.',
                    conflictingItems=conflicts,debt='The destination signed incompatible answers.')
    return view


def reading(s,ref,person=None):
    r=s['proofs'][ref]
    spans=[qualified(s,r['line'],ref,span,i) for i,span in enumerate(r['spans'])]
    concerns={w['objection']:w for span in spans for w in span['warnings']}
    view=dict(report=ref,line=r['line'],issued=r['at'],maker=r['maker'],spans=spans,
              objections=list(concerns.values()),rechecks=r.get('rechecks',[]))
    if person==r['person']:
        # An auditor can see the dispute without obtaining the person's signed acts.
        corrections=[]
        for q in s['questions'].values():
            if q.get('report')!=ref or q['person']!=person or 'personalRecheck' not in q:
                continue
            check=q['personalRecheck']
            recovered=[personal_candidate(s,d['item'],person) for d in check['defects']]
            corrections.append(dict(check,recovered=recovered))
        if corrections:
            view['personalRechecks']=sorted(corrections,key=lambda x:x['seq'])
    return view


@operation('report','inspect-report','rely-report')
def report(c):
    s=c.s
    if c.op!='report':
        if c.op=='inspect-report':
            c.expect('report' if 'kind' not in c.d else
                     ('report kind expected' if 'expected' in c.d else 'report kind'))
        else:
            c.expect('report review shown purpose risk')
        ref=c.d['report']
        r=s['proofs'].get(ref)
        hold(s['returns'].get(c.seat,{}).get('state')!='open','use the limited return copy')
        need(report_reader(s,c.by,ref),'report access')
        view=reading(s,ref,c.seat)
        # Bind the choice to the disclosed reading. The operator can verify
        # the full record without exposing a filing time through the digest.
        shown=digest(report_copy(view))
        reviews=s.setdefault('reportReviews',{})
        if c.op=='inspect-report':
            # A plain review acquires a notice duty only at a named use.
            # Declaring reliance at retrieval starts it immediately.
            kind=c.d.get('kind','review')
            need(('kind' not in c.d or kind in ('reliance','examination')) and
                 ('expected' not in c.d or kind=='reliance'),'declare reading purpose')
            if kind=='reliance':
                report_reliance(c,ref,c.request,kind,c.d.get('expected'))
            reviews[c.request]=dict(ref=ref,by=c.by,at=c.now,shown=shown,used=False,kind=kind)
            prior=[k for k,v in r.get('uses',{}).items() if v['by']==c.by]
            c.set('current qualifications',asOf=c.now,**view,review=c.request,shown=shown,
                  original=r['spans'],priorUses=prior,notice=SNAP,kind=kind,
                  check=dict(operation='inspect-report',report=ref),
                  limit='Unrecorded readers cannot be notified. Check again at use.')
            if kind=='reliance':
                c.out['retrieval']=c.request
            return
        earlier=reviews.get(c.d['review'])
        duty=s['reliance'].get(c.d['review'])
        need(earlier and earlier['kind']!='examination' and not earlier['used']
             and not (duty and duty.get('closed')) and earlier['by']==c.by and earlier['ref']==ref
             and earlier['shown']==c.d['shown'] and word(c.d['purpose']) and word(c.d['risk']),
             'name your reading, purpose and residual risk')
        c.fresh_after(earlier['at'])
        forward_notices(c,ref)
        if not c.live(earlier['at']+c.w['fresh']) or shown!=earlier['shown']:
            # Preserve delivery at this attempted use even when the reading is stale.
            c.keep('held','read current qualifications before relying',asOf=c.now,used=False,
                   statement=ref,current=[dict(disputed=v['disputed'],targets=v['targets'])
                                          for v in view['objections']])
            return
        if not duty:
            report_reliance(c,ref,c.d['review'],'reliance')
        s['reliance'][c.d['review']]['uses'].append(dict(act=c.request,at=c.now))
        earlier['used']=True
        r.setdefault('uses',{})[c.request]=dict(by=c.by,at=c.now,review=c.d['review'],
           purpose=c.d['purpose'],risk=c.d['risk'],shown=earlier['shown'])
        c.set('reliance recorded',by=c.by,act=c.request,asOf=c.now,view=view,notice=SNAP,retrieval=c.d['review'],
              purpose=c.d['purpose'],risk=c.d['risk'],authority=False)
        return
    c.expect('line spans')
    who=c.holder(active=False)
    line=c.d['line']
    frames=c.d['spans']
    need(type(frames) is list and 0<len(frames)<=32,'name span and paths')
    observations=[]
    for row in frames:
        need(fields(row,'start end paths') and integer(row['start']) and integer(row['end'])
             and unique(row['paths']),'coverage')
        span=examine(s,line,row['start'],row['end'],row['paths'])
        observations.append(qualified(s,line,c.request,span))
    s['proofs'][c.request]={'person':who,'line':line,'at':c.now,'through':c.seq,
                             'maker':s['pins']['services'][0],'spans':observations,'seq':c.seq}
    attempts=[a for a in s['actions'] if a.get('line')==line and a['kind']=='attempt']
    entries=rows(s,[line],person=who)
    counts=delivery_counts(attempts,entries)
    births=sorted((v for v in s['arrivals'].values() if v['line']==line),key=lambda v:v['seq'])
    c.set('examination',report=c.request,asOf=c.now,notice=SNAP,observations=observations,
          maker=s['pins']['services'][0],line=line,through=c.seq,interval='Inclusive journal positions.',
          wholeLocalAccount={'proposalGroups':int(bool(s['groups'].get(line))),
             'occurrences':len(s['groups'].get(line,[])),'attempts':counts['attempts'],
             'destinationEntries':counts['destinationEntries'],
             'unresolved':sum(r['state']=='unresolved' for r in entries)},
          reconciliation={'births':[{'act':v['act'],'ref':v['occurrence'],'outcome':v['outcome']} for v in births],
              'distinctAsks':len({v['ask'] for v in births if v['ask']}),
              'deliveryAttempts':attempts,**counts,
              'observations':observation_counts(s,[line]),
              'releaseRows':[r['row'] for r in entries if r['observed']=='released'],
              'caution':'Each entry, including a release, has its own row. An attempt proves no delivery.'},
          rows=entries,conclusion='An open commitment can still be answered later.')
    conflicts=conflicting_records(s,line,c.plan(line)['paths'],c.seq)
    if conflicts:
        c.out['reconciliation'].update(conflictingItems=conflicts,combinedCount=None,
            caution='These counts describe this copy alone. The destination signed incompatible answers.')
        c.out['wholeLocalAccount']['conflictingItems']=conflicts


def reporting_interval(c):
    from .cadence import next_slot
    before=next_slot(c.s,c.now)
    return {'from':before-c.w['notice'],'before':before}


def recheck(c,ref,token):
    s=c.s
    report=s['proofs'][ref]
    obj=s['objections'][token]
    paths=c.plan(report['line'])['paths']
    selected=[obj['span']] if 'span' in obj else range(len(report['spans']))
    findings=[]
    for index in selected:
        span=report['spans'][index]
        check=examine(s,report['line'],span['from'],span['through'],paths)
        # Search every local path. Compare only what the register could have
        # shown when it issued this particular span, on the paths it examined.
        earlier={k:span[k] for k in ('paths','gaps','seen','booked','observed')}
        earlier.update(asOf=report['at'],seq=report['seq'],maker=report['maker'])
        finding={k:check[k] for k in ('from','through','paths','gaps','booked','seen','observed',
                                      'source','sourceCount','standard','ability','limit')}
        finding.update(span=index,earlier=earlier,defects=[],later=[],additionalCoverage=[])
        for field,kind,missing in (('seen','entry','omitted'),('booked','commitment','omittedCommitments')):
            finding[missing]=[]
            for key in sorted(set(check[field])-set(span[field])):
                row=s['manifest'][key]
                record=s['entries'][s['done'][key]] if field=='seen' else row
                detail=dict(kind=kind,item=key,seq=record['seq'],recorded=record['at'],recordKind=record['kind'])
                if record['seq']>report['seq']:
                    finding['later'].append(detail)
                    continue
                finding[missing].append(key)
                if not covered(s,report['line'],span['paths'],row.get('ask')):
                    finding['additionalCoverage'].append(detail)
                    continue
                # Repeated searches can confirm the same defect. Preserve its
                # first attribution, separately for a promise and its outcome.
                defects=report.setdefault('defects',[])
                defect=next((d for d in defects if d['span']==index and d['kind']==kind and d['item']==key),None)
                if defect is None:
                    defect=dict(detail,attributedTo='system',maker=report['maker'],frame=ref,
                                span=index,trigger=token,foundAt=c.now,foundSeq=c.seq)
                    defects.append(defect)
                finding['defects'].append(defect)
        finding['responsible']='register' if finding['defects'] else 'unresolved'
        findings.append(finding)
    item={'objection':token,'asOf':c.now,'seq':c.seq,'report':ref,'findings':findings,
          'observedDuring':reporting_interval(c),
          'statement':'The register searched its local records. This search decides no dispute.'}
    report['recheck']=item
    report.setdefault('rechecks',[]).append(item)


@operation('alert-omission')
def omission(c):
    c.expect('line report span perceived basis')
    s=c.s
    ref=c.d['report']
    report=s['proofs'].get(ref)
    need(report and report['line']==c.d['line'] and integer(c.d['span'],0,len(report['spans'])-1)
         and word(c.d['perceived']) and word(c.d['basis']),'name the frame and basis of knowledge')
    token=dispute(c,ref,['completeness'],'rhythm',span=c.d['span'])
    # Private evidence remains bound to the exact signed packet. A reading
    # or a notice never acquires permission to quote the witness.
    s.setdefault('omissionEvidence',{})[token]=dict(perceived=c.d['perceived'],basis=c.d['basis'])
    recheck(c,ref,token)
    # Standing to lodge does not confer standing to read the underlying report.
    c.set('completeness disputed',objection=token,decision=False,zero='withdrawn',
          scope='Any claim of no effect in the disputed span.',
          statusOfCoverage='unresolved',reexamined=True)


def personal_candidates(s,report):
    """Accepted acts this person signed in the report's journal spans."""
    line=report['line']
    owner=report['person']
    out=[]
    for key,act in sorted(s['authority'].items(),key=lambda p:(p[1]['seq'],p[0])):
        if (act['line']!=line or act['owner']!=owner or act['seq']>report['seq']
                or not personal_act(act,owner,s)):
            continue
        if any(span['from']<=act['seq']<=span['through'] and
               covered(s,line,span['paths'],act['context'].get('ask')) for span in report['spans']):
            out.append(key)
    return out


def personal_candidate(s,key,owner):
    act=s['authority'][key]
    return dict(act=key,kind=act['kind'],seq=act['seq'],signed=act['at'],
                instruction=act['context'].get('instruction'),disputes=personal_warnings(s,key,owner))


def offered_acts(s,report):
    return [personal_candidate(s,key,report['person']) for key in personal_candidates(s,report)]


def recheck_question(c,question,row,token):
    # The offered list is fixed at the question. Its source is the accepted
    # journal, not the person's memory or any text supplied with the challenge.
    s=c.s
    report=s['proofs'][row['report']]
    shown=set(row['offered'])
    found=[k for k in personal_candidates(s,report) if k not in shown]
    row['personalRecheck']=dict(question=question,report=row['report'],objection=token,
        observedDuring=reporting_interval(c),
        asOf=c.now,seq=c.seq,earlier=dict(asOf=row['at'],seq=row['seq'],offered=row['offered']),
        defects=[dict(kind='signed act',item=k,attributedTo='system',maker=report['maker'],
                      frame=question,trigger=token,foundAt=c.now,foundSeq=c.seq) for k in found],
        decision=False)


@operation('ask-set','answer-set')
def frames(c):
    who=c.personal(active=False)
    hold(c.s['returns'].get(who,{}).get('state')!='open','use the limited return copy')
    if c.op=='ask-set':
        c.expect('report choices')
        ref=c.d['report']
        report=c.s['proofs'].get(ref)
        need(report and who==report['person'],'own account')
        options=['none','incomplete','premise disputed','unsure','leave']
        need(c.d['choices']==options,'truthful exits missing')
        prior=sum(1 for q in c.s['questions'].values() if q.get('report')==ref and not q['answer'])
        presented=offered_acts(c.s,report)
        # The desk, never the party supplying the question, determines which
        # personal acts can be named. The five truthful exits always remain.
        if presented:
            options=options+['recognize']
        c.s['questions'][c.request]={'report':ref,'person':who,'options':options,'answer':None,
                                     'at':c.now,'seq':c.seq,'offered':[r['act'] for r in presented]}
        frame=reading(c.s,ref,who)
        frame.update(personalActs=presented,
                     actScope='Your signed acts on the examined paths and intervals through the report date. '
                              'Acts covering the whole line appear only with all paths included.')
        c.set('your choices',question=c.request,choices=options,previousUnanswered=prior,
              frame=frame,asOf=c.now,notice=SNAP)
        return
    if c.d.get('choice')=='recognize':
        c.expect('question choice line act')
    elif 'respect' in c.d:
        c.expect('question choice line respect')
        need(c.d['choice']=='incomplete' and word(c.d['respect']),'describe the gap')
    else:
        c.expect('question choice line')
    row=c.s['questions'].get(c.d['question'])
    answer=c.d['choice']
    need(row and row['person']==who and not row.get('closed') and answer in row['options']
         and c.s['proofs'][row['report']]['line']==c.d['line'],'own choice')
    c.fresh_after(row['at'])
    if answer=='recognize':
        key=c.d['act']
        need(identifier(key) and key in row['offered']
             and key in personal_candidates(c.s,c.s['proofs'][row['report']]),
             'name your own act shown in this question')
        row.update(closed=True,act=c.request,answer=answer,recognized=key)
        c.set('complete',choice=answer,recognized=key,authority=False,
              admission=False,withdrawal=False,completeness='not decided',
              recorded=personal_candidate(c.s,key,who))
        return
    row.update(closed=True,act=c.request)
    if answer=='leave':
        c.set('no answer',authority=False)
        return
    row.update(answer=answer,respect=c.d.get('respect'))
    if answer!='unsure':
        ref=row['report']
        targets={'none':['set','completeness'],'incomplete':['completeness'],'premise disputed':['premise']}
        token=dispute(c,ref,targets[answer],'rhythm')
        row['objection']=token
        recheck(c,ref,token)
        recheck_question(c,c.d['question'],row,token)
    c.set('complete',choice=answer,respect=row['respect'],admission=False,withdrawal=False)


def observation_counts(s,lines):
    """Count only what the signed delivery observations can establish."""
    groups={}
    for report in s.get('deliveryReports',[]):
        if report['line'] not in lines:
            continue
        key=(report['ask'],report['content'],report['by'])
        groups.setdefault(key,[]).append(report)
    out=[]
    for (ask,content,by),reports in groups.items():
        known={}
        missing=[]
        copies=[]
        for report in reports:
            mark=report['row']
            if mark is None:
                missing.append(report['act'])
            elif mark in known:
                copies.append(dict(act=report['act'],copyOf=known[mark],row=mark))
            else:
                known[mark]=report['act']
        low=max(1,len(known))
        high=min(len(known)+len(missing),reports[0]['matches'])
        # Subsequent marked reports may cover all entries without identifying
        # any earlier unmarked report. Its uncertainty must remain visible.
        unmarked=[1,min(len(missing),reports[0]['matches'])] if missing else None
        ambiguous=bool(missing) and reports[0]['matches']>1
        out.append(dict(ask=ask,content=content,line=reports[0]['line'],reportedBy=by,
            marks=known,unmarked=missing,copies=copies,range=[low,high],total=low if low==high else None,
            unmarkedRange=unmarked,burden=by if ambiguous else None,
            scope='Only the distinct local entries these reports describe. The destination counts its own entries.',
            reliance='The deliverer bears the uncertainty. No additional liability for the protected person.'
                      if ambiguous else None))
    return out


@operation('delivery-observation')
def observe_delivery(c):
    """The deliverer signs an account of one entry, optionally identifying it."""
    c.expect('ask content row')
    c.require('carrier')
    s=c.s
    a=s['asks'].get(c.d['ask'])
    need(a and a['state']=='closed' and c.by in c.plan(a['line'])['carriers'],
         'your own completed deliveries only')
    # The complete set of possible entries is fixed before the first report.
    # Content can bound a search. It cannot prove that two reports are echoes.
    matches=[e for e in s['entries'] if e.get('ask')==a['id'] and e['kind']=='fulfilled'
             and e['controller']==c.by and digest(e['effect'])==c.d['content']]
    mark=c.d['row']
    need(matches and (mark is None or any(e['id']==mark for e in matches)),
         'the local entries do not support this observation')
    c.fresh_after(a['closedAt'])
    s.setdefault('deliveryReports',[]).append(dict(**c.d,by=c.by,act=c.request,line=a['line'],
                                                   matches=len(matches),at=c.now))
    c.set('observation recorded',observation=c.request,authority=False)


@operation('accept-uncertainty')
def accept_uncertainty(c):
    """Accept a specific uncertainty without settling the duty or choosing a history."""
    c.expect('line row reading shown')
    s=c.s
    who=c.holder()
    key=c.d['row']
    m=s['manifest'].get(key)
    need(m and m['line']==c.d['line'],'your own account only')
    review=s.get('gapReviews',{}).get(c.d['reading'])
    need(review and review['by']==c.by and key in review['rows'] and
         review['rows'][key]['shown']==c.d['shown'],'name the exact blank you read')
    c.fresh_after(review['at'])
    current=next(r for r in rows(s,[m['line']],person=who) if r['row']==key)
    need(personal_blank(s,who,current),'no current uncertainty to accept')
    hold(blank_digest(current)==review['rows'][key]['current']
         and c.live(review['at']+c.w['review']),'read the current row')
    accepted=s.setdefault('acceptedGaps',{}).setdefault(who,{}).setdefault(key,[])
    accepted.append(dict(act=c.request,by=c.by,at=c.now,seq=c.seq,reading=c.d['reading'],
                         basis=blank_basis(current)))
    c.set('uncertainty accepted as final for this personal account',state='unresolved',
          acceptance=c.request,entry=False,obligation='unchanged',authority=False)


def bind_telling(c,person):
    """Keep the promise made in this precise edition, before any later change."""
    view=dict(book=c.book,request=c.request,status=c.status,reason=c.reason,result=c.out)
    issued=narrow(c.op,view,{'at':c.now})
    result=issued['result']
    report=result['account'] if c.op=='own-return' else result
    sections=report if c.op=='own-return' else report['sections']
    head=report['head']
    c.s.setdefault('tellings',{})[c.request]=dict(
        person=person,at=c.now,seq=c.seq,since=report['since'],kind=c.op,head=head,
        anchors=sections.get('candidateAnchors'),maker=head['by'],baseline=digest(issued))


@operation('check-telling')
def check_telling(c):
    """Only the person can compare an edition, even if a service signed it."""
    person=c.personal(active=False)
    s=c.s
    if fields(c.d,'edition bodyDigest'):
        # A large reply may not fit inside a fresh act. A fingerprint lets
        # its holder compare without sending it. Alone it accuses nobody.
        from .ceremony import fingerprint
        token=c.d['edition']
        stored=s.get('tellings',{}).get(token) if identifier(token) else None
        need(stored and stored['person']==person and fingerprint(c.d['bodyDigest']),
             'your own edition and comparison digest required')
        c.fresh_after(stored['at'])
        c.set('account digest compared',matched=stored['baseline']==c.d['bodyDigest'],
              edition=token,attribution=False,authority=False)
        return
    c.expect('reply')
    reply=c.d['reply']
    issuer=s['pins']['services'][0]
    need(verifies(reply,issuer,'caller-reply'),'signed account required')
    body=reply['body']
    ref=body.get('request')
    issued=s.get('tellings',{}).get(ref) if identifier(ref) else None
    need(body.get('book')==c.book and body.get('status')=='ok' and issued
         and issued['person']==person,'your own edition required')
    c.fresh_after(issued['at'])
    if digest(body)==issued['baseline']:
        c.set('account matched',matched=True,edition=ref,authority=False)
        return

    # Treat every word in the presented version as untrusted. Do not repeat
    # its additions, new identities, timings or other private material.
    def obj(value):
        return value if type(value) is dict else {}
    result=obj(body.get('result'))
    automatic=issued['kind']=='own-return'
    shown=obj(result.get('account')) if automatic else result
    sections=shown if automatic else obj(shown.get('sections'))
    anchors=sections.get('candidateAnchors')
    offered=[digest(a) for a in anchors] if type(anchors) is list else []
    names=set(offered)
    original=issued['anchors']
    expected=[digest(a) for a in (original or [])]
    missing=[a['state'] for a in (original or []) if digest(a) not in names]
    common=set(expected)&names
    reordered=[k for k in expected if k in common]!=[k for k in offered if k in common]
    proof=digest(reply)
    history=s.setdefault('tellingChallenges',{}).setdefault(person,[])
    correction=next((r for r in history if r.get('proof')==proof),None)
    if correction is None:
        correction=dict(act=c.request,at=c.now,corrects=ref,proof=proof,answerable=issuer,
            kind='signed telling differs',headChanged=digest(shown.get('head'))!=digest(issued['head']),
            missingOrChanged=missing,orderChanged=reordered,selectionChanged=digest(anchors)!=digest(original),
            cost='service',motive='not established')
        history.append(correction)
    c.set('signed difference recorded',matched=False,edition=ref,correction=correction,
          originalHead=issued['head'],originalCandidates=original,authority=False,
          limit='This is the earlier head and selection. Request a new reading for later changes.')


@operation('challenge-telling')
def challenge_telling(c):
    """A personal addendum never rewrites the signed return or backdates new evidence."""
    c.expect('edition anchor basis')
    person=c.personal()
    s=c.s
    edition=c.d['edition']
    prior=s.get('tellings',{}).get(edition)
    need(prior and prior['person']==person and prior['anchors'] is not None and word(c.d['basis']),
         'your own edition with suggestions and the missing relation')
    c.fresh_after(prior['at'])
    anchor=c.d['anchor']
    need(identifier(anchor) and any(anchor in s[k] for k in ('facts','findings','manifest','authority')),
         'name an earlier state')
    start=position(s,person,anchor)
    need(start is not None and start<prior['seq'] and
         all(v['state']!=anchor for v in prior['anchors']),'name a missing state from this interval')
    # A personal challenge may identify significance the recorded links omit.
    # It does not prove a historical dependency, or alter any outside record.
    section=assemble(c,person,start,c.seq)
    section.pop('directions')
    section.pop('corrections')
    candidates=section['candidateAnchors']
    if not any(v['state']==anchor for v in candidates):
        candidates.append(dict(state=anchor,because=['identified by the person'],**{'from':start}))
        candidates.sort(key=lambda r:(r['from'],r['state']))
    challenge=dict(act=c.request,at=c.now,corrects=edition,anchor=anchor,basis=c.d['basis'],
                   answerable=prior['maker'],earlierInterval=[prior['since'],prior['seq']],
                   omittedFromSuggestions=True,earlierSignificance='not determined')
    s.setdefault('tellingChallenges',{}).setdefault(person,[]).append(challenge)
    c.set('addendum to the named return' if prior['kind']=='own-return' else 'addendum to the named account',**date_header(s,person,start,c.seq,c.now),challenge=challenge,
          originalCandidates=prior['anchors'],sections=section,openCount=len(section['open']),
          answersOwed=sum(bool(r['debt']) for r in section['open']),authority=False)
