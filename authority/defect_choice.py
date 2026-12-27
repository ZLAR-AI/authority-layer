"""Complete a missing setup field."""
from .ceremony import prepare, consume
from .codec import digest, integer
from .kernel import add_motion, hold, need, operation
from .protection import affected, suspended
from .routing import presentation_open


def elected_failure(s,case):
    who=case['person']
    original=s['terms']['people'][who]['failure']
    if original is not None:
        return original
    completion=s.get('failureChoices',{}).get(who)
    if completion and case.get('completedBy')==completion['act']:
        claim=s['claims'].get(completion['act'])
        if not claim or claim['state']=='closed' and not claim['proven']:
            return completion['failure']
    return None


def fresh_examination(c,case):
    # Even an intervention signed during the gap cannot wait in transit
    # and turn into a prompt once the person has made the missing choice.
    if 'completedBy' in case:
        c.fresh_after(c.s['failureChoices'][case['person']]['at']+1)


def available(c,who,epoch):
    s=c.s
    p=s['people'][who]
    need(c.t['people'][who]['failure'] is None and who not in s.get('failureChoices',{}),
         'only a missing personal term can be supplied')
    need(integer(epoch,1) and epoch==p['epoch'],'current personal epoch required')
    correcting=bool(p.get('failureReopenedAt')) and p['processing'] in ('stand','preserve')
    hold(not suspended(s,who) and (p['processing']=='active' or correcting) and presentation_open(c,who),
         'personal review unavailable')
    hold(not any(s['controls'][line]['claims'] for line in affected(s,who)),
         'duress claim outstanding')
    # A signature made in quiet cannot be filed later as a new choice.
    since=p['returnAt']+c.w['quiet']+c.tol if p['returnAt'] else s['activation']['at']
    c.fresh_after(max(since,p.get('failureReopenedAt',0)+1))


def forced_choice(c,action,person):
    from .checks import PENDING, exclude, withdraw_authority
    s=c.s
    seat=s['people'][person]
    entry=s.get('failureChoices',{}).get(person)
    if not entry or entry['act']!=action:
        return
    # The original blank survives. Preserve the later signature and all
    # answers. An unexamined report alone never reaches this transition.
    s.setdefault('forcedChoices',{})[action]=s['failureChoices'].pop(person)
    seat['failureReopenedAt']=c.now
    for check in s['cases'].values():
        if check.get('completedBy')!=action:
            continue
        if check['state'] in PENDING:
            exclude(c,check,'forced consequence choice')
        check.setdefault('retractedChoices',[]).append(dict(act=action,at=c.now,inquiry=check['inquiry']))
        if check['finding']:
            finding=s['findings'][check['finding']]
            consequence=s['consequences'][finding['consequence']]
            consequence['challenges'].append(c.request)
            if seat['absent'] and seat.get('finding')==finding['id']:
                withdraw_authority(s,person,'forced consequence choice')
    add_motion(s,person,'forced choice set aside',c.now,act=action,proof=c.request,cost='case')


@operation('stage-failure-choice','complete-failure-choice')
def complete(c):
    from .checks import PENDING
    stage=c.op=='stage-failure-choice'
    c.expect('setup epoch failure' if stage else 'setup epoch failure stage')
    who=c.personal(seed=True)
    s,d=c.s,c.d
    need(d['setup']==s['activation']['choices'][who]['id'] and d['failure'] in ('stand','preserve'),
         'use your original setup and one failure term')
    available(c,who,d['epoch'])
    if stage:
        exact=dict(d,stage=c.request)
        step=prepare(c,who,'complete-failure-choice',c.request,c.now,exact)
        s['ceremonies'][c.request]['epoch']=d['epoch']
        c.set('no change',step=step,choice=exact)
        return

    consume(c,who,d['stage'])
    # Leave the original signed proposal, choices and setup defect intact.
    # No earlier submission is evidence for the new inquiry, even if in transit.
    c.action(None,c.op,person=who,lines=affected(s,who),failure=d['failure'],setup=d['setup'])
    s.setdefault('failureChoices',{})[who]=dict(d,act=c.request,at=c.now,seq=c.seq)
    changed={}
    for case in s['cases'].values():
        if case['person']!=who or case['state'] not in PENDING:
            continue
        need(case['defect'] and not case['good'] and not case['finding'],'unexpected examination')
        prior=case['inquiry']
        fresh=digest([case['id'],prior,c.request,c.seq,c.now,'inquiry'])
        case.setdefault('olderInquiries',[]).append(prior)
        case.update(priorInquiry=prior,inquiry=fresh,completedBy=c.request)
        changed[case['id']]=fresh
    for row in s['ceremonies'].values():
        if row['who']==who and row['purpose']==c.op and row['state'] in ('waiting','confirmed'):
            row['state']='retired'
    add_motion(s,who,'missing consequence supplied',c.now,act=c.request,setup=d['setup'],
               failure=d['failure'],inquiries=changed,determination=False)
    c.set('missing consequence recorded',act=c.request,failure=d['failure'],inquiries=changed,
          determination=False,granted=False)
