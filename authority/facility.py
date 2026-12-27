"""Private local correction credits and evidence from a single host."""
from .codec import digest, integer, unique, word
from .kernel import operation, need, notice, add_motion
from .work import lookup


def retire_approach(c,m,why):
    # Share the ordinary invitation count across agent keys. No change of
    # fact, notice, or right to address the person follows from this entry.
    line=m['line']
    rows=c.s['invites'].setdefault(line,[])
    price=len(rows)+1
    rows.append(dict(by=c.by,at=c.now,fact=None,price=price,notices={},scheduled={},
                     act=c.request,why=why))
    c.s['echoes'].append(dict(by=c.by,act=c.request,at=c.now,line=line,why=why,price=price))
    for person in c.s['no'][line]:
        add_motion(c.s,person,'attempt after a no',c.now,line=line,count=price,price=price)


@operation('offer-amends')
def offer(c):
    # The signed duty is tied to the agent's own paid submission. Conditioning
    # it on the outcome of that submission would disclose a private decision.
    c.expect('line ask')
    c.require('agent')
    a=lookup(c)
    line=c.d['line']
    need(a['line']==line and c.by==a['by'],'own work only')
    ticket=c.s['arrivals'][a['id']]['ticket']
    need(ticket and c.s['tickets'][ticket]['drawn'] is not None,'admitted work only')
    key=digest(['amends',a['id']])
    # The enrolled line fixes the beneficiaries. The debtor cannot select a
    # subset or substitute an address, even if the active roster has changed.
    facilities={person:c.t['people'][person]['presentation']['channel']
                for person in c.plan()['holders']}
    c.due(key,'amends',line=line,personFacility=facilities,owing=c.by,source=a['id'],
          duty=c.request,arrangement=c.s['activation']['proposal'])
    c.set('obligation recorded',row=key,contents='one standard correction credit')


@operation('receive-amends','amends-status')
def amends(c):
    from .cadence import later
    s,d=c.s,c.d
    key=d['row']
    m=s['manifest'].get(key)
    need(m and m['kind']=='amends' and c.by==m['owing'],'own duty only')
    if c.op=='amends-status':
        c.expect('row')
        c.set('row status',row=key,closed=key in s['done'])
        return
    need({'row','conditional','invitation'}<=set(d)
         and set(d)<=set('row conditional invitation message request timing collectBy'.split())
         and type(d['conditional']) is bool and type(d['invitation']) is bool
         and all(word(d[k]) for k in ('message','request','timing') if k in d)
         and ('collectBy' not in d or integer(d['collectBy'])),'standard form only')
    need(key not in s['done'],'already closed')
    if d['conditional'] or 'timing' in d:
        retire_approach(c,m,'conditioned tender')
        c.keep('refused','conditional approach retired',outstanding=True)
        return
    extra=d['invitation'] or 'message' in d or 'request' in d
    if extra:
        retire_approach(c,m,'approach stripped')
    if 'collectBy' in d:
        c.note('void pressure term',row=key,act=c.request)
    # The entry itself is the credit. Its presentation waits for the regular
    # private slot. Neither step depends on an act by a recipient.
    c.entry(key,'fulfilled',line=m['line'],controller=c.by,why='at the named private facility',
            effect={'class':'correction credit'},authority=[m['duty'],c.request])
    for person in m['personFacility']:
        later(c,person,'correction credit received',row=key,reply=False,approach=False)
    c.set('amends row received',row=key,invitationRemoved=extra,resumed=False,
          anyOtherMatterChanged=False)


@operation('collect-amends')
def collect(c):
    c.expect('row')
    person=c.personal()
    key=c.d['row']
    m=c.s['manifest'].get(key)
    need(m and m['kind']=='amends' and person in m['personFacility'] and key in c.s['done'],
         'own credit only')
    # Keep personal uptake out of the manifest, destination row and shared
    # accounts. This local credit has no transfer or payment operation.
    uptake=c.s.setdefault('creditUptake',{}).setdefault(key,{})
    need(person not in uptake,'already collected')
    uptake[person]=c.request
    c.set('personal correction credit',row=key,transferable=False,authority=False)


@operation('test-separation')
def separation(c):
    c.expect('line action loss input egress tests')
    c.require('auditor')
    line=c.d['line']
    c.plan()
    claims={k:c.d[k] for k in ('action','loss','input','egress')}
    need(all(type(v) is bool for v in claims.values()) and unique(c.d['tests'],1),'all four observations')
    # This receiver cannot survive loss of its host and cannot count its three
    # files as independent. Even unanimous reports cannot override this fact.
    actual={k:False for k in claims}
    row={'at':c.now,'until':c.now+c.w['independence'],'by':c.by,'requested':claims,
         'supported':actual,'record':c.d['tests'],'weight':1,'scope':'local','act':c.request,
         'basis':'One host and one restore domain. No separate operator or egress established.'}
    c.s['independent'].setdefault(line,[]).append(row)
    c.set('one substrate',observation=row,corroborated=False)


@operation('independence')
def read(c):
    c.expect('line')
    c.holder(active=False)
    records=c.s['independent'].get(c.d['line'],[])
    live=[r for r in records if c.live(r['until'])]
    c.set('one local failure domain',asOf=c.now,observation=live[-1] if live else None,
          refreshRequired=not live,independent=False,weight=1)


@operation('compare-copies')
def compare(c):
    c.expect('line')
    c.require('auditor')
    plan=c.plan()
    line=c.d['line']
    # The desk already verified all three current heads on the way to this command.
    log=c.s['controls'][line]['history']
    log.append({'act':c.request,'at':c.now,'agreed':True,'basis':'verified local checkpoints'})
    threshold=min(c.t['people'][p]['cadence'] for p in plan['bound'])
    if len(log)%threshold==0:
        for p in plan['bound']:
            notice(c.s,p,'examine independence',c.now,line=line,reason='unbroken agreement')
    c.set('local comparison only',examinationDue=len(log)%threshold==0,weight=1)
