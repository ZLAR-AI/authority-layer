"""Bound proof of recording separately from a signed act and from an external effect.

An acknowledgment is written only after a second transaction has read the three
committed heads. If interrupted, the pending item is still present at next use.
"""
from .codec import digest
from .kernel import operation, need, notice, fault

# A change of authority crosses the same storage boundary as a personal stop.
CHANGES = frozenset((
    'activate no stop raise-failure report-loss recover clear reopen own-return complete-failure-choice '
    'apply-finding correct-finding challenge-basis conditions end-caretaking case-stop withdraw-instruction '
    'confirm-instruction renew yes-span participate exercise-index withdraw-grant affects clarify appoint carrier-no carrier-state report-carrier-effect unsigned-transfer '
    'claim conclude-claim challenge-classification add-to-claim '
    'affected-interest interest-dispute interest-challenge end-interest '
    'reserve-choice retract dispute withdraw-dispute proceed-on-record consequence-objection objection '
    'cancel-clear cancel-reopen examine-equation challenge-group alert-omission lodge-objection handover recall-handover private-exit'
).split())


def lines(c,s):
    if c.d.get('line') in s['terms']['lines']:
        return [c.d['line']]
    ask=s['asks'].get(c.d.get('ask'))
    if ask:
        return [ask['line']]
    act=s['authority'].get(c.request,{})
    if act.get('line'):
        return [act['line']]
    if act.get('context',{}).get('lines'):
        return act['context']['lines']
    if c.op=='private-exit':
        token=c.d.get('occasion')
        who=s['ceremonies'].get(token,{}).get('who') or next(
            (k for k,v in s['terms']['safety'].items() if v['exit']==c.by),None)
        offer=s['review'].get(token,{})
        if offer.get('id') in s['asks']:
            return [s['asks'][offer['id']]['line']]
        if token in s['staged']:
            return [s['staged'][token]['line']]
        from .protection import affected
        if who in s['people']:
            return affected(s,who)
        if who:
            return sorted({line for k,v in s['terms']['people'].items() for line in affected(s,k)
                if any(v[name]['successor']==who for name in ('death','incapacity'))})
    if c.seat:
        from .protection import affected
        return affected(s,c.seat)
    return list(s['terms']['lines'])


def open_batch(c,s):
    if not s['terms'] or c.op not in CHANGES:
        return
    if c.status!='ok' and not (c.status=='held' and c.op in ('claim','case-stop','challenge-classification')):
        return
    if s['batchDue']:
        # A reconstruction that omitted the service cannot attest to a later
        # completion in its place. Normal reception always reconciles first.
        return
    chosen=s['terms']['limits']['batch']
    ends=min(c.received,c.signed)+chosen
    pending={'act':c.request,'op':c.op,'signed':c.signed,'received':c.received,'seq':c.seq,
             'at':c.now,'deadline':ends,'lines':lines(c,s),'seat':c.seat,
             'alreadyLate':False}
    # A future timestamp cannot postpone confirmation. A timing gap is a hold,
    # including an uncertain boundary, even if the packet was later delivered.
    if not c.clock or c.signed>c.received+s['terms']['limits']['tolerance'] or c.high+c.tol>=ends:
        pending['alreadyLate']=True
        for line in pending['lines']:
            fault(s,line,'elapsed confirmation not established inside the chosen limit',c.now,
                  {'act':c.request,'due':ends})
    s['batchDue']=pending
    if c.op in ('no','stop'):
        c.out['confirmation']=('Local receipt with a recorded timing failure.' if pending['alreadyLate']
                               else 'Your no is recorded. Confirmation from all three places is still due.')


@operation('confirm-copies')
def closed(c):
    c.expect('act seq signalFiled')
    s=c.s
    need(c.by==s['pins']['services'][2],'only the local witness')
    row=s['batchDue']
    need(row and c.d['act']==row['act'] and c.d['seq']==row['seq'],'no matching open batch')
    good=not row['alreadyLate'] and c.live(row['deadline'])
    if not good and not row['alreadyLate']:
        for line in row['lines']:
            fault(s,line,'post-commit confirmation missed the chosen time',c.now,
                  {'act':row['act'],'due':row['deadline']})
    what='Your no' if row['op'] in ('stop','no') else 'The act'
    statement=what+' is recorded in all three local places.'
    if not good:
        statement+=' The service could not confirm it within the chosen time. A hold stands.'
    proof={'act':row['act'],'signed':row['signed'],'received':row['received'],
           'recorded':row['at'],'confirmed':c.now,'by':c.by,'due':row['deadline'],
           'onTime':good,'wording':statement}
    if row['op'] in ('dispute','challenge-group','alert-omission'):
        proof['signalFiled']=c.d['signalFiled']
        if proof['signalFiled'] is not True:
            from .kernel import protected
            for line in row['lines']:
                for person in protected(s,line):
                    notice(s,person,'separate signal unconfirmed',c.now,line=line,
                           statement='The desk cannot establish deposit through all separate local slots.')
    s['confirmations'][row['act']]=proof
    if row['seat']:
        notice(s,row['seat'],'confirmed local copies',c.now,**proof)
    s['batchDue']=None
    c.set('copies checked',**proof)


@operation('settle-due')
def due(c):
    c.expect('')
    need(c.by==c.s['pins']['services'][2],'only the local witness')
    # The ordinary advance pass has already processed all due reservations.
    c.set('destination maintenance only',at=c.now,authority=False)

@operation('entry-aborted')
def abandoned(c):
    from .record import valid_packet
    c.expect('request began staged observed limit step presentation')
    need(c.by==c.s['pins']['services'][2] and c.clocks==c.d['observed']
         and c.d['step'] in ('commit','deliver') and not c.live(c.d['limit']),
         'only a failed final observation')
    packet=c.d['presentation']
    need(valid_packet(packet,c.book) and digest(packet)==c.d['request']
         and packet['body']['op']==c.d['step'],'missing interrupted presentation')
    if c.d['step']=='deliver':
        from .account import record_attempt
        record_attempt(c,packet,c.d['began'][0],aborted=True)
    # All elapsed reservations, or all outstanding reservations on a clock
    # failure, have already been released by the ordinary receiver transition.
    c.note('crossing rolled back',request=c.d['request'],step=c.d['step'],began=c.d['began'],
           staged=c.d['staged'],observed=c.clocks,limit=c.d['limit'],timeEstablished=c.clock)
    c.set('aborted before entry',authority=False,clock=c.clock)
