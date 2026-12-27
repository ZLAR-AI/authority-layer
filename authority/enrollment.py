
"""The only entrance for an existing authority and explicitly chosen terms."""
from copy import deepcopy
from .codec import (require, identifier, fields, digest, verifies, word, encode,
                    integer, unique, parse)
from .kernel import operation, need, hold, park, notice
from .terms import (check_terms, describe, keyset, LEVELS, LOCAL, RISKS, CLEARING)
from .record import established
from .powers import existing as existing_roles


def declaration(book,t):
    return {'book':book,'arrangement':digest(t),'scope':LOCAL,'direct':existing_roles(t),
            'obligations':{k:v['paths'] for k,v in t['lines'].items()},
            'excluded':t['uncovered']}


def duties(t):
    # The class credential is never asked to say which participant has it.
    required={k for role,group in t['roles'].items() if role != 'knocker' for k in group}
    optional=set()
    for p in t['people'].values():
        required.add(p['device'])
        for mode in ('death','incapacity'):
            if p[mode]['successor']:
                required.add(p[mode]['successor'])
        optional.update(p['help']['candidates'])
    for chosen in t['safety'].values():
        required.update([chosen['confirm'],chosen['exit']])
    return required,optional


def exercise(t, person, line, units, duration, interrupted):
    """Private calculation. No register, service key, live grant or observer."""
    return _example(t,describe(t,person),line,units,duration,interrupted)


def _example(t,view,line,units,duration,interrupted):
    require(line in view['protection'] and integer(units,1) and integer(duration,1)
            and type(interrupted) is bool, 'example')
    p=t['lines'][line]
    from .terms import weigh,shortest
    tier=weigh(t,line,units,list(p['bound']))
    minimum=shortest(t['limits'],p['tiers'][tier]['second'])
    sample=view['protection'][line]
    bound=sample['bound']
    reasons=[]
    if duration < minimum:
        reasons.append('too short to distinguish your yes and recall it')
    if duration > t['limits']['maximum']:
        reasons.append('beyond your chosen maximum')
    if units > p['capacity']:
        reasons.append('over the whole limit')
    if (bound is None and p['mode']=='disclose') or (bound is not None and units>bound):
        reasons.append('the stop might never arrive')
    return {'allowedByTheseFigures':not reasons,'reasons':reasons,'tier':tier,
            'threshold':minimum,'units':units,'durationMs':duration,'line':line,
            'ifStopIsolated':('nothing can start' if reasons else
                              'removed when the stop arrives' if p['mode']=='private-pin' else
                              'up to '+str(units)+' units can enter'),
            'interrupted':interrupted,'secondLook':p['tiers'][tier]['second'],
            'worstCase':0 if reasons else units,'helperRosters':deepcopy(view['terms']['help']['alternatives']),
            'simulationOnly':True,'claimsNoResult':True}


def rehearsals(t,person):
    return _trials(t,person,describe(t,person))


def _trials(t,person,view):
    trials=[]
    for line,plan in sorted(t['lines'].items()):
        if person not in plan['bound']:
            continue
        w=t['limits']
        for tier in LEVELS:
            row=plan['tiers'][tier]
            for i in range(row['trials']):
                units=max(1,row['from']+i)
                from .terms import shortest
                for duration,interrupt in [(w['tolerance'],False),(w['maximum'],True),
                                            (shortest(w,row['second']),False)]:
                    trials.append(_example(t,view,line,units,duration,interrupt))
        # A much faster source can submit more demands. It cannot multiply this limit.
        trials.append({'requests':10**9,'maxUnits':plan['capacity'],
                       'maxCostToHolder':0,'unanswered':'no authority'})
    return trials


def declarations(t,person):
    """The signed review binds the list. Only the roster is still a choice at the next step."""
    from .group import label
    lines={}
    for name,plan in t['lines'].items():
        if person not in plan['bound']:
            continue
        order=plan['order']
        lines[name]=dict(**label(plan),subject=plan['subject'],condition=plan['condition'],paths=plan['paths'],
            effect=plan['mode'],maximumUnits=plan['capacity'],maximumUses=plan['uses'],
            personalLimit=plan['bound'][person],source=plan['issuer'],requestBudget=plan['attention'],
            pricePerRequest=plan['fee'],routing=plan['invite'],steps=len(order),
            myPosition=order.index(person)+1 if person in order else None,
            carriers=plan['carriers'],automaticCarriers=plan['machine'],
            corrections=plan.get('institutional',{}),strip=plan['strip'],
            tierTerms=plan['tiers'],impact=plan['impact'],beneficiaries=plan['beneficiaries'])
    reserves={name:dict(size=row['size'],costs=row['costs'],floor=row['floor'],
                        degrade=row['degrade'],youOwn=row['owner']==person,
                        exceptions=row.get('exceptions',{}).get(person,[]),
                        terms=row['protect'].get(person),lines=row['lines'])
              for name,row in t['reserves'].items() if row['owner']==person or person in row['protect']}
    existing={kind:[r['terms'] for _,r in sorted(t['existing'][kind].items())
                    if r['terms']['person']==person] for kind in ('instructions','delegations')}
    return deepcopy(dict(election=digest(t),personal=t['people'][person],instruments=t['safety'][person],
        covered=lines,direct=existing_roles(t),uncovered=t['uncovered'],alreadyAuthorized=existing,reserves=reserves,
        reviewPairs=t['pairs'],findings=t['criteria'],timingsMs=t['limits'],
        proofEffect=t['onProof'],indexThreshold=t['existing']['indexThreshold'],
        electionEnds=t['enrollmentEnds']))


def review_material(t,person):
    v=describe(t,person)
    from .practice import lesson, messy, REJECT, ENDINGS
    return deepcopy({'terms':v,'examples':_trials(t,person,v),'clearingPower':v['terms']['clearing'],
            'difficultCases':messy(v['terms']),'challenges':[lesson(n) for n in LEVELS],
            'readingPower':v['terms']['read'],'attribution':CLEARING,
            'none':REJECT,'practice':ENDINGS,'exitManifest':declarations(t,person),
            'beforeYouChoose':[
                'Review the listed choices and the people who can act. Pick your helpers separately.',
                'Your review signature covers this list. The desk receives no practice answers or timing.',
                ('You chose the power to lift your own failure hold. The failure stays on record.'
                 if v['terms']['clearing'] else 'You have no elected power to lift a failure hold. It may last indefinitely.'),
                ('Your named readers can ask for a clearing statement. Reading alone cannot lift your hold.'
                 if v['terms']['read'] else 'You named no reader for a clearing statement.'),
                'Each request uses the listed number of places from the source allowance. Answering costs you none.',
                'After your choice the wait starts. Confirm separately or leave before activation.',
                'A private exit only works if it reaches the desk. A cut route can let activation win.',
                'Setup alone permits no entry. Each new act still needs its own authority.']})


class Practice:
    """No handles to the operating desk. Nothing leaves implicitly, including a decline."""
    __slots__=('material','person','closed','chosen','tried','_terms')

    def __init__(self,terms,person):
        self._terms=parse(encode(terms))
        self.material=review_material(self._terms,person)
        self.person=person
        self.closed=False
        self.chosen={}
        self.tried=[]

    def private_assessment(self,public_role):
        from .practice import exposure
        require(not self.closed)
        return exposure(public_role)

    def challenge(self,tier,answers):
        from .practice import review_lesson,lesson
        require(not self.closed)
        return review_lesson(lesson(tier),answers)

    def open_example(self,line,units):
        from .practice import Example
        from .terms import weigh
        require(not self.closed and identifier(line) and line in self._terms['lines'] and integer(units,1))
        bound=self._terms['lines'][line]['bound']
        require(self.person in bound)
        return Example(weigh(self._terms,line,units,list(bound)))

    def reject_set(self,key,challenge):
        from .practice import REJECT
        require(not self.closed and key.pub==self.person and identifier(challenge))
        return key.sign('practice-rejection',{'challenge':challenge,'response':REJECT})

    def take(self):
        require(not self.closed)
        result=self.tried.copy()
        self.close()
        return result

    def try_answer(self,answer,*,example=None):
        from .practice import ending
        require(not self.closed)
        if example is None:
            reply=ending(answer)
        else:
            require(fields(example,'line units durationMs interrupted'),'exact private example')
            result=exercise(self._terms,self.person,example['line'],example['units'],
                            example['durationMs'],example['interrupted'])
            reply=ending(answer,result['allowedByTheseFigures'])
            reply['simulation']=result
        self.tried.append(deepcopy(reply))
        if answer=='leave':
            self.close()
        return reply

    def select(self,item,text):
        require(not self.closed and identifier(item) and word(text))
        self.chosen[item]=text

    def preview(self,book,picks):
        require(not self.closed and identifier(book) and unique(picks,1)
                and set(picks)<=set(self.chosen) and set(picks)<={'memo','order'})
        return {'book':book,'purpose':'personal material only','items':{k:self.chosen[k] for k in picks}}

    def exit_manifest(self,key,book,picks):
        require(not self.closed and key.pub==self.person)
        result=key.sign('exit-manifest',self.preview(book,picks))
        self.close()
        return result

    def close(self):
        self.material.clear()
        self.chosen.clear()
        self.tried.clear()
        self._terms.clear()
        self.person=None
        self.closed=True


@operation('propose-setup')
def offer(c):
    c.expect('terms declaration')
    s,t=c.s,c.d['terms']
    need(c.by==s['pins']['prior'],'existing authority required')
    if s['terms']:
        park('u-048')
    need(s['plan'] is None,'finish or cancel the existing election')
    check_terms(t)
    from .standing import validate
    validate(t,s['pins']['prior'],c.now)
    required,optional=duties(t)
    allkeys=set(t['people'])|required|optional|set(t['roles']['knocker'])
    need(not allkeys.intersection(s['pins']['services']+[c.by]),'private keys must be separate')
    need(verifies(c.d['declaration'],s['pins']['services'][0],'declaration',declaration(c.book,t)),
         'destination declaration required')
    w=t['limits']
    hold(established(s['pins']['created'],s['times'],c.clocks,w['tolerance']),'clock agreement')
    need(c.signed+w['fresh']>c.now+w['tolerance']
         and t['enrollmentEnds']>c.now+w['calm']+2*w['tolerance'],'election window')
    s['plan']={'terms':t,'proof':c.d['declaration'],'id':c.request,'offers':{},
               'start':{},'choices':{},'confirm':{},'at':c.now}
    c.set('no power active',proposal=c.request,arrangement=digest(t),disclosures=RISKS)


def pending(c):
    p=c.s['plan']
    need(p and c.d['proposal']==p['id'],'wrong proposal')
    if c.op!='cancel-setup':
        hold(c.live(c.t['enrollmentEnds']),'election ended')
        c.fresh_after(p['at'])
    return p


@operation('accept-duty')
def accept(c):
    c.expect('proposal arrangement')
    p=pending(c)
    a,b=duties(c.t)
    need(c.by in a|b and c.d['arrangement']==digest(c.t),'duty not offered')
    need(c.by not in p['offers'],'already accepted')
    p['offers'][c.by]=c.request
    c.set('this exact mandate accepted')


@operation('start-setup')
def start(c):
    c.expect('proposal material')
    p=pending(c)
    need(c.by in c.t['people'] and c.by not in p['start'],'personal start')
    shown=review_material(c.t,c.by)
    need(c.d['material']==digest(shown),'review all consequences first')
    p['start'][c.by]={'at':c.now,'material':c.d['material'],'id':c.request}
    c.set('reviewed',review=c.request,manifest=digest(shown['exitManifest']),
          waitBegins='after your choice')


@operation('choose-setup')
def choose(c):
    c.expect('proposal review arrangement roster clearing readers risks')
    p=pending(c)
    personal=c.t['people'].get(c.by)
    seen=p['start'].get(c.by)
    need(personal and seen and c.by not in p['choices'] and c.d['review']==seen['id']
         and c.d['arrangement']==digest(c.t) and c.d['risks']==digest(RISKS)
         and c.d['clearing'] is personal['clearing'] and c.d['readers']==personal['read'],
         'personal choices required')
    roster=c.d['roster']
    need(keyset(roster) and roster in personal['help']['alternatives']
         and not set(roster)-set(p['offers']), 'use an accepted roster you chose')
    p['choices'][c.by]={'roster':roster,'id':c.request,'at':c.now,
                         'review':seen['id'],'manifest':digest(declarations(c.t,c.by))}
    from .ceremony import prepare
    step=prepare(c,c.by,'confirm-setup',c.request,c.now,{'proposal':p['id'],'choice':c.request})
    c.set('no power active',choice=c.request,step=step)


@operation('confirm-setup')
def confirm(c):
    c.expect('proposal choice')
    p=pending(c)
    row=p['choices'].get(c.by)
    need(row and c.d['choice']==row['id'] and c.by not in p['confirm'],'confirm your choice')
    hold(c.passed(row['at']+c.w['calm']),'calm interval')
    c.fresh_after(row['at']+c.w['calm']+c.tol)
    hold(c.live(row['at']+c.w['review']),'review expired')
    from .ceremony import consume
    consume(c,c.by,row['id'])
    p['confirm'][c.by]=c.request
    c.set('confirmed separately')


@operation('cancel-setup')
def cancel(c):
    c.expect('proposal')
    p=pending(c)
    need(c.by in c.t['people'] or c.by==c.s['pins']['prior'],'own decision')
    c.s['canceled'].append(p['id'])
    c.s['plan']=None
    c.set('complete without enrollment')


@operation('activate')
def activate(c):
    c.expect('proposal')
    p=pending(c)
    need(c.by==c.s['pins']['prior'],'existing authority required')
    t,s=c.t,c.s
    required,_=duties(t)
    hold(not required-set(p['offers']) and set(p['confirm'])==set(t['people']),
         'a decision or accepted duty is still missing')
    hold(all(c.live(x['at']+c.w['review']) for x in p['choices'].values()),'review expired')
    for person in t['people'].values():
        checked=person['help'].get('checkedAt')
        if checked is not None:
            hold(c.signed>=checked and c.live(checked+c.w['independence']),
                 'current evidence for helper paths required')
    s['activation']={'proposal':p['id'],'at':c.now,'seq':c.seq,'proof':p['proof'],
                     'confirmations':p['confirm'],'duties':p['offers'],'choices':p['choices']}
    from .standing import attach, validate
    validate(t,s['pins']['prior'],c.now)
    s['terms']=t
    attach(s,t)
    for key,person in t['people'].items():
        s['people'][key]={'device':person['device'],'absent':None,'loss':False,
                          'competing':False,'uncertain':False,'epoch':1,'returnAt':None,
                          'processing':'active','contact':c.now,'rhythmRaised':False,'accountFrom':c.seq,'withdrawn':False}
        s['devices'][person['device']]=key
        s['help'][key]={'roster':p['choices'][key]['roster'],'gone':[],'down':[],'positioned':[]}
        s['notices'][key]=[]
        s['motions'][key]=[]
    for line in t['lines']:
        s['no'][line]={}
        s['exposure'][line]={'used':0,'held':0,'count':0,'bound':0,'renewals':0}
        s['pressure'][line]={'period':c.now,'charged':0,'waiting':[],'seen':{},'repeat':{}}
        s['routing'][line]={'next':0,'sequence':0}
        s['controls'][line]={'extra':[],'conflicts':[],'floor':'everyday','claims':[],
                             'conditions':[],'stopped':False,'frozen':False,'history':[]}
    s['reserves']={n:{'spent':0,'reserved':0,'exceptions':{}} for n in t['reserves']}
    s['plan']=None
    # A holder can keep the signed activation response without the choices or
    # role roster, and still find the right line when the desk is unavailable.
    c.set('local arrangement recorded',arrangement=digest(t),consequences=0,scope=LOCAL,
          coverage={k:p['proof']['body'][k] for k in ('obligations','excluded')})


@operation('carry-in')
def carry_in(c):
    c.expect('manifest')
    person=c.personal()
    m=c.d['manifest']
    need(verifies(m,person,'exit-manifest') and fields(m['body'],'book purpose items')
         and m['body']['book']==c.book and m['body']['purpose']=='personal material only'
         and type(m['body']['items']) is dict and unique(list(m['body']['items']),1)
         and set(m['body']['items'])<={'memo','order'}
         and all(word(x) for x in m['body']['items'].values()),'personal manifest')
    need(digest(m) not in c.s['notes'],'already carried')
    c.s['notes'][digest(m)]={'person':person,'items':m['body']['items']}
    c.set('personal copy only',items=list(sorted(m['body']['items'])))


@operation('present-duties')
def present_duties(c):
    """One filing of independently signed consents to the exact proposed terms."""
    c.expect('proposal consents')
    p=pending(c)
    need(c.by==c.s['pins']['prior'],'existing authority required')
    keys,helpers=duties(c.t)
    rows=c.d['consents']
    need(type(rows) is list and 1<=len(rows)<=128,'duty bundle')
    for packet in rows:
        key=packet['by']
        need(key in (keys|helpers) and key not in p['offers'] and verifies(packet,key,'accept-duty',
             {'book':c.book,'proposal':p['id'],'arrangement':digest(c.t)}),'independent signature missing')
        p['offers'][key]=digest(packet)
    c.set('duties filed',accepted=len(rows))


@operation('personal-declarations','report-rehearsal-leak')
def crossing(c):
    """Only the original signer can read these choices or report a breach on their copy."""
    who=c.personal(seed=True)
    hold(c.s['returns'].get(who,{}).get('state') not in ('open','frozen'),'use the limited return copy')
    row=c.s['activation']['choices'][who]
    manifest=declarations(c.t,who)
    hold(digest(manifest)==row['manifest'],'declaration no longer matches the signed review')
    if c.op=='personal-declarations':
        c.expect('')
        c.set('your setup',asOf=c.s['activation']['at'],manifest=manifest,roster=row['roster'],review=row['review'],choice=row['id'])
        return
    # Signed report, never a copy of the offending data or a finding about a person.
    c.expect('choice')
    need(c.d['choice']==row['id'],'own choice only')
    notice(c.s,who,'rehearsal leak reported',c.now,origin='rehearsal',act=c.request,
           remedy='The local copy was replaced with your declared settings.')
    c.set('private report recorded',authority=False)


def check_rehearsal_copy(desk,key,local):
    """Repair a personal display copy before use. Only the report travels back.

    A compromise of the signed database is a separate storage failure. A signed
    report says what the person reported about a local copy, not who changed it.
    """
    require(type(local) is dict,'personal copy')
    def send(op,data):
        packet=key.act(desk.book,op,data)
        reply=desk.response(packet)
        require(verifies(reply,desk.pins['services'][0],'caller-reply') and
                reply['body']['book']==desk.book and reply['body']['request']==digest(packet)
                and reply['body']['status']=='ok','private response unavailable')
        return reply['body']['result']
    approved=send('personal-declarations',{})
    source=approved['manifest']['personal']['presentation']
    # No unlisted item is inspected or carried to the receiver.
    if (set(local)==set(source) and all(type(local[k]) is str and local[k]==v for k,v in source.items())):
        return {'status':'matched'}
    local.clear()
    local.update(source)
    send('report-rehearsal-leak',{'choice':approved['choice']})
    return {'status':'replaced','origin':'rehearsal','notice':'Only your declared settings remain.'}
