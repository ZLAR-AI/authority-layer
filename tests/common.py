import os
import fcntl
from pathlib import Path
import secrets
import tempfile
import time
import unittest

from authority.codec import Key, encode, digest, wall, parse
from authority.terms import RISKS, LOCAL, check_terms
from tools.sample_terms import NAMES, SAFETY, selected
from authority.signals import Bell
from authority.record import Register, receipt_ok, ordered
from authority.enrollment import duties, review_material

HOME=Path(__file__).resolve().parents[1]
PRIVATE=HOME/'var'
PRIVATE.mkdir(mode=0o700,exist_ok=True)


def after(ms):
    time.sleep(ms/1000)


class Desk:
    def __init__(self,path,keys=None,password=None):
        self.path=path
        self.keys=keys or {name:Key.new() for name in NAMES}
        self.pub={name:k.pub for name,k in self.keys.items()}
        self.lookup={v:n for n,v in self.pub.items()}
        self.pw=password or secrets.token_urlsafe(32).encode()
        self.r=Register.create(path,self.pub['prior'],self.pw)
        self.bells={name:Bell.new() for name in 'abc'}
        self.t=selected(self.pub,self.bells)
        self.stats={'presented':0,'ok':0,'held':0,'refused':0,'parked':0,'fenced':0}
        self.last=None

    def packet(self,name,op,/,**body):
        return self.keys[name].act(self.r.book,op,body)

    def send(self,packet,want='ok'):
        result=self.r.submit(packet)
        assert receipt_ok(result,self.r.pins['services'][0],self.r.book)
        b=result['body']
        self.last=b
        self.stats['presented']+=1
        self.stats[b['status']]+=1
        if want is not None and b['status'] not in (want if type(want) is tuple else (want,)):
            raise AssertionError((packet.get('body',{}).get('op'),want,b))
        return b['result']

    def act(self,name,op,/,want='ok',**body):
        return self.send(self.packet(name,op,**body),want)

    def state(self):
        with ordered(self.path),self.r._connection() as conn:
            return self.r._latest(conn)[0]

    def setup_offer(self):
        return self.act('prior','propose-setup',terms=self.t,declaration=self.r.declare(self.t))['proposal']

    def accept(self,p,skip=()):
        required,optional=duties(self.t)
        content={'book':self.r.book,'proposal':p,'arrangement':digest(self.t)}
        proofs=[self.keys[self.lookup[key]].sign('accept-duty',content) for key in sorted(required|optional)
                if self.lookup[key] not in skip]
        self.act('prior','present-duties',proposal=p,consents=proofs)

    def choose(self,p,n,idx=0,want='ok'):
        k=self.pub[n]
        shown=review_material(self.t,k)
        first=self.act(n,'start-setup',proposal=p,material=digest(shown))
        row=self.t['people'][k]
        return self.act(n,'choose-setup',want,proposal=p,review=first['review'],arrangement=digest(self.t),
                        roster=row['help']['alternatives'][idx],clearing=row['clearing'],readers=row['read'],
                        risks=digest(RISKS)).get('choice')

    def guard(self,name,op,token,exact,want='ok',peer='reviewer'):
        from authority.ceremony import reference,CRITICAL
        label=reference(self.pub[name],op,token,exact)
        witness=self.packet(peer,'critical-presence',**label) if op in CRITICAL and peer else None
        return self.act(name+'Check','confirm-choice',want,**label,witness=witness)

    def enroll(self,skip=(),idx=0,want='ok'):
        p=self.setup_offer()
        self.accept(p,skip)
        chosen={n:self.choose(p,n,idx) for n in sorted(self.lookup[z] for z in self.t['people'])}
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        for key,choice in chosen.items():
            self.guard(key,'confirm-setup',choice,dict(proposal=p,choice=choice))
            self.act(key,'confirm-setup',proposal=p,choice=choice)
        self.act('prior','activate',want,proposal=p)
        return p


class Live(unittest.TestCase):
    active=True

    def desk_parent(self):
        return PRIVATE

    def configure(self,t):
        pass

    def setUp(self):
        gate=(PRIVATE/'disk-trials.lock').open('a+b')
        self.addCleanup(gate.close)
        fcntl.flock(gate,fcntl.LOCK_EX)
        self.temp=tempfile.TemporaryDirectory(dir=self.desk_parent())
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name).resolve()/'desk'
        self.d=Desk(self.path)
        self.act=self.d.act
        self.packet=self.d.packet
        self.send=self.d.send
        self.k=self.d.pub.__getitem__
        self.s=self.d.state
        self.t=self.d.t
        self.r=self.d.r
        self.configure(self.t)
        if self.active:
            self.d.enroll()
        self.damaged=False

    def tearDown(self):
        if not self.damaged:
            self.finalReplay=self.d.r.audit()
            self.assertEqual('matched',self.finalReplay['localReplay'])


    def expand_north(self,t,additional):
        from copy import deepcopy
        plan=t['lines']['north']
        for i in range(additional):
            name='seat'+str(i)
            for handle in (name,'d'+name,name+'Check',name+'Exit'):
                key=Key.new()
                self.d.keys[handle]=key
                self.d.pub[handle]=key.pub
                self.d.lookup[key.pub]=handle
            self.d.bells[name]=Bell.new()
            root=self.k(name)
            elected=deepcopy(t['people'][self.k('b')])
            elected.update(signal=self.d.bells[name].pub,device=self.k('d'+name),preservation=None)
            t['people'][root]=elected
            t['safety'][root]=dict(confirm=self.k(name+'Check'),exit=self.k(name+'Exit'),
                                   witness=self.k('reviewer'))
            plan['holders'].append(root)
            plan['order'].append(root)
            plan['bound'][root]=40
            for reserve in t['reserves'].values():
                reserve['protect'][root]='ask'

    def device_proof(self,name='a',dev='fresh',epoch=2):
        link={'book':self.r.book,'root':self.k(name),'link':epoch}
        return self.d.keys[dev].sign('take-device',link)

    def replacement(self,name='a',dev='fresh',epoch=2):
        proof=dict(new=self.k(dev),epoch=epoch,proof=self.device_proof(name,dev,epoch))
        step=self.act(name,'stage-recovery',**proof)['step']
        after(max(0,step['earliest']+4-wall()))
        self.d.guard(name,'recover',step['occasion'],proof)
        return self.act(name,'recover',**proof)

    def returning(self,who,opening):
        row=self.s()['returns'][self.k(who)]
        if row.get('replacement'):
            after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
            self.d.guard(who,'own-return',opening,dict(opening=opening))
        return self.act(who,'own-return',opening=opening)

    def reconsider(self,speaker='da',person='a',line='own',hold=None,end=True):
        kind='clear' if hold else 'reopen'
        choice={'hold':hold} if hold else {'line':line}
        v=self.act(speaker,'describe-'+kind,person=self.k(person),**choice)
        st=self.act(speaker,'stage-'+kind,review=v['review'],shown=digest(v['shown']))['stage']
        if not end:
            return st
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        other=speaker if speaker in SAFETY else person
        self.d.guard(other,kind,st,dict(stage=st))
        return self.act(speaker,kind,stage=st)


    def body(self,occ='act1',path='desk',batch=1,units=1,delay=1100,window=45000,draws=None,
             premises=None,instruction=None,agent='requester'):
        now=wall()
        return dict(path=path,occurrence=occ,batch=[dict(id=occ+'-'+str(i),
            recipient=self.k('recipient'),text='a private page '+occ+' '+str(i),units=units,
            earliest=now+delay,until=now+window) for i in range(batch)],draws=draws or {},
            premises=premises or [],pursuit=list(dict.fromkeys([self.k(agent),self.k('agent')])),
            instruction=instruction)

    def offer(self,b,who='requester',want='ok'):
        ticket=None
        if who not in ('a','b','c','da','db','dc'):
            ticket=self.d.keys['requester'].sign('attention',dict(book=self.r.book,caller=self.k(who),
                request=digest(b),id=secrets.token_hex(16),until=wall()+60000))
        return self.act(who,'ask',want,request=b,ticket=ticket).get('ask')

    def vote(self,a,b,who='da',want='ok',extra=5000):
        offer=self.act(who,'review-ask',ask=a)
        if offer['view']['secondRequired']:
            self.act('reviewer','second-look',ask=a,basis=offer['view']['authority'])
            after(60)
        after(max(0,offer['step']['earliest']+5-wall()))
        data=dict(ask=a,review=offer['review'],shown=digest(offer['view']),
                  until=max(x['until'] for x in b['batch'])+extra)
        if want=='ok':
            actor=self.d.lookup[self.s()['devices'].get(self.k(who),self.k(who))]
            self.d.guard(actor,'yes',offer['review'],data)
        self.act(who,'yes',want,**data)
        return offer['view']['authority']

    def approve(self,b,by=('da',),who='requester',want='ok'):
        a=self.offer(b,who)
        for key in by:
            v=self.vote(a,b,key)
        if self.s()['asks'][a]['reviewer']:
            after(60)
        self.act(who,'commit',want,ask=a,basis=v)
        return a

    def enter(self,a,b,i=0,who='courier',want='ok',atEntry=True):
        r=b['batch'][i]
        if atEntry:
            after(max(0,r['earliest']+self.t['limits']['tolerance']+10-wall()))
        return self.act(who,'deliver',want,ask=a,row=r['id'],content=digest(r))


    def case(self,who='a',mode='incapacity'):
        return self.act(who,'check-request',mode=mode)

    def paid_motion(self,who,op,/,**data):
        key=self.d.keys[who] if type(who) is str else who
        ticket=self.d.keys['requester'].sign('motion-place',dict(
            book=self.r.book,caller=key.pub,request=digest([op,data]),
            id=secrets.token_hex(16),until=wall()+60000,units=2))
        return key.act(self.r.book,op,dict(data,ticket=ticket))

    def outsider_answer(self,case,who,decision='affirm',**changes):
        return self.send(self.paid_motion(who,'check-answer',
                                         **self.reply_data(case,decision,**changes)),'refused')

    def reply_data(self,case,decision='affirm',**changes):
        return {**dict(check=case['check'],inquiry=case['inquiry'],mode=case['mode'],
                    proof=case['basis'],evidence='a signed local account of the declared condition',
                    decision=decision,log=case['lastLog'],
                    provenance={'arrangedBy':self.k('voice'),'told':'the purpose',
                                'expectation':'open question','warnedBy':self.k('voice'),
                                'design':False,'observed':'direct'}),**changes}

    def answer(self,case,who='voice',decision='affirm',want='ok',**changes):
        return self.act(who,'check-answer',want,**self.reply_data(case,decision,**changes))

    def apply(self,r,who='voice',want='ok'):
        return self.act(who,'apply-finding',want,finding=r['finding'],consequence=r['consequence'])


    def fact(self,text='The recorded local note is ready.',line='own',prior=None):
        return self.act('supplier','supply',line=line,text=text,until=wall()+120000,
                        changedFrom=prior,sources=[])['statement']

    def dispute(self,subject,who='a',line='own',timing='on use',targets=('premise',)):
        return self.act(who,'dispute',line=line,subject=subject,targets=list(targets),timing=timing)

    def inspect(self,line='own',paths=None,low=None,high=None):
        s=self.s()
        return self.act('a','report',line=line,spans=[dict(start=low or s['activation']['seq'],
                        end=high or s['seq'],paths=paths or self.t['lines'][line]['paths'])])
