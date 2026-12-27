"""Synthetic local elections used in the worked example and disposable checks."""
from authority.codec import wall
from authority.terms import APPLICATIONS,LOCAL

NAMES=('prior a b c da db dc fresh fresh2 requester other agent supplier scheduler courier second machine '
       'auditor reader reviewer firstAid altAid extraAid returner witness admin keeper challenger stranger '
       'x0 x1 x2 x3 voice voice2 voice3 successor nextHouse nextCare bell operator custodian backup '
       'recipient recipient2 proposer relief field').split()
SAFETY=('a','b','c','nextHouse','nextCare')
NAMES.extend(n+suffix for n in SAFETY for suffix in ('Check','Exit'))


def selected(pub,bells):
    k=pub.__getitem__
    people={}
    for seed in 'abc':
        def condition(mode):
            return dict(proof='dated '+mode+' record',voices=[k('voice'),k('voice2'),k('voice3')],
                        count=1,successor=k('nextHouse' if mode=='death' else 'nextCare'),
                        hold='pass',reopen=True,clear=True,withdrawal='preserve')
        people[k(seed)]=dict(valuation={k:'everyday' for k in ('north','own','east')},signal=bells[seed].pub,incomingBounds=dict(own=40,north=40,east=None),device=k('d'+seed),clearing=True,read=[k('reader')],
            handling=dict(standIn=k('relief'),agent=k('field'),alert=k('operator'),untilMs=60000,volume=120,
                scope=['pending requests','request escalations'],slots=[]),
            death=condition('death'),incapacity=condition('incapacity'),order=['incapacity','death'],
            failure='preserve',help=dict(candidates={k('firstAid'):[['red']],k('altAid'):[['blue']],
                        k('extraAid'):[['gold']]},alternatives=[[k('firstAid'),k('altAid')],
                        [k('firstAid')],[k('altAid')]],self=True),spare=True,motion='group',
            batching='own',objections='always',pressure=False,carry=[k('courier'),k('second'),k('machine')],
            presentation=dict(form='text',channel='private',voice='plain',when='my request'),
            process=dict(contact=False,prompts=2,channel='private',warning='No reply is required.',
                     authority=[k('custodian')],order='arrival',
                     outside=dict(issuer=k('requester'),fee=2,allowance=64)),
            preservation=dict(id='slot-'+seed,keeper=k('keeper'),lapse=wall()+30000,
                instrument=dict(object='sealed local shelf',coverage='keep current conditions',
                                access='private',units=1)),
            invitations=dict(kind='never',keys=[],maximum=0),assist=True,repeat=3,cadence=2,stopWhenMissing=True)
    roles={r:[k(n) for n in s.split()] for r,s in dict(agent='requester other agent',
        scheduler='scheduler requester',supplier='supplier',carrier='courier second machine',
        auditor='auditor',examiner='x0 x1 x2 x3',reader='reader',attester='voice voice2 voice3',
        caretaker='keeper',knocker='bell',operator='operator',reviewer='reviewer',
        support='relief field',custodian='custodian backup').items()}
    def agreement(paths,holders):
        return dict(paths=paths,impact={'removable':'everyday','disclosure':'everyday'},holders=holders,inheritors=[],invite='ordered',order=list(holders),
            issuer=k('requester'),bound={key:40 for key in holders},capacity=100,uses=10,strip=False,
            attention=8,fee=1,tiers={'everyday':{'from':0,'second':False,'trials':1},
            'serious':{'from':10,'second':False,'trials':2},'critical':{'from':30,'second':True,'trials':3}},
            carriers=[k('courier'),k('second'),k('machine')],machine=[k('machine')],mode='disclose',
            beneficiaries=[k('recipient'),k('recipient2')],condition='fresh-basis',subject='private-notes')
    lines={'north':agreement(['counter','online'],[k('a'),k('b')]),
           'own':agreement(['desk'],[k('a')]),'east':agreement(['annex'],[k('c')])}
    limits=dict(tolerance=10,batch=60000,calm=28,fresh=120000,review=120000,maximum=300000,
                travel=40,invitation=60000,quiet=100,period=60000,challenge=60000,evidence=60000,
                pair=5000,finding=60000,independence=120000,rhythm=120000,reminder=120000,
                attention=10000,notice=10000,withdrawal=180000,returnWindow=60000)
    return dict(people=people, roles=roles, lines=lines, uncovered=['south'],limits=limits,
                reserves={r:dict(owner=k(own),size=12,costs=dict(full=3,small=1),floor=2,
                    degrade=['small'],protect={k('a'):'ask',k('b'):'ask'},lines=['north','own']) for r,own in [('ink','a'),('time','b')]},
                pairs=[[k('x0'),k('x1')],[k('x2'),k('x3')]],
                criteria={'proven':['positive','record'],'unproven':['contrary','account']},
                applications={str(n):[p,tag] for n,(p,tag) in APPLICATIONS.items()},
                safety={k(n):dict(confirm=k(n+'Check'),exit=k(n+'Exit'),witness=k('reviewer'))
                        for n in SAFETY},officePowers=[],existing=dict(instructions={},delegations={},indexThreshold=3),scope=LOCAL,automatic=False,onProof='bar future use and open correction',enrollmentEnds=wall()+600000,independentEvidence='one local source')
