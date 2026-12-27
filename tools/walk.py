"""Check two signed local requests with temporary test keys."""
from __future__ import annotations
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import secrets
import tempfile
import time

from authority import client, preparation
from authority.codec import (Key, digest, encode, identifier, parse, pass_bytes, private_dir,
                             private_read, require, verifies, wall, write_new)
from authority.kernel import initial
from authority.faces import narrow, utc
from authority.protection import personal_body
from authority.record import (ALIASES, ZERO, Entrance, Register, ordered, receipt_ok, root_of,
                              valid_packet)
from authority.screen import SNAP, StopScreen
from authority.signals import Bell
from .sample_terms import NAMES, selected
from .withhold import source, traced

HOME = Path(__file__).resolve().parents[1]
ONE, TWO = 'readable', 'stopped'


def pause(until):
    time.sleep(max(0, until+20-wall())/1000)


def encode_record(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()


def reopen(path,password,act):
    # No action is resubmitted, even if the previous display was lost.
    desk=Register(path,password)
    receipt=desk.receipt(act)
    return {'audit':desk.audit(),'recovered':receipt,
            'retained':parse(private_read(path/'retained'))}


def chain(desk):
    # Preserve public signatures and ciphertext commitments. No decryption
    # key, signing key, share, clear password or passphrase hash is exported.
    with ordered(desk.folder),desk._connection() as db:
        desk._latest(db)
        rows=[]
        for pos,raw in db.execute('SELECT seq,fact FROM journal ORDER BY seq'):
            heads=[parse(db.execute(f'SELECT proof FROM {alias}.heads WHERE seq=?',
                                    (pos,)).fetchone()[0]) for alias in ALIASES]
            rows.append(dict(leaf=hashlib.sha256(raw).hexdigest(),proofs=heads))
        return rows


class Exercise:
    def __init__(self,root,pwd):
        self.keys={}
        for name in NAMES:
            path=root/(name+'.key')
            original=Key.new()
            original.save(path,pwd)
            key=Key.load(path,pwd)
            require(key.pub==original.pub,'key readback failed')
            self.keys[name]=key
        self.pub={k:v.pub for k,v in self.keys.items()}
        self.bells={}
        for name in 'abc':
            path=root/(name+'.bell')
            bell=Bell.new()
            bell.save(path,pwd)
            self.bells[name]=Bell.load(path,pwd)
            require(self.bells[name].pub==bell.pub,'private signal readback failed')
        self.desk=Register.create(root/'desk',self.pub['prior'],pwd)
        self.book=self.desk.book
        self.pins=self.desk.pins
        self.replies={}
        self.terms=selected(self.pub,self.bells)

    def sign(self,role,op,data):
        return self.keys[role].act(self.book,op,data)

    def handle(self,packet,expect='ok'):
        reply=self.desk.response(packet)
        body=client.checked_reply(self.pins,reply,packet)
        require(body['status']==expect, packet['body']['op']+' returned '+body['status']+' '+body['reason'])
        self.replies[digest(packet)]=reply
        return reply

    def apply(self,role,op,data,expect='ok'):
        packet=self.sign(role,op,data)
        return packet,self.handle(packet,expect)

    def answer(self,role,op,data,expect='ok'):
        _,reply=self.apply(role,op,data,expect)
        return reply['body']['result']

    def enroll(self):
        proposal=client.proposal(self.pins,self.terms,self.desk.declare(self.terms))
        election=client.Election(self.pins,*self.apply('prior','propose-setup',proposal))
        by_key={k.pub:k for k in self.keys.values()}
        consents=[by_key[k].sign('accept-duty',election.duty())
                  for k in sorted(election.required|election.helpers)]
        self.apply('prior','present-duties',election.bundle(consents))
        for person in 'abc':
            k=self.pub[person]
            material=client.review(self.terms,k)
            p=self.terms['people'][k]
            first=self.apply(person,'start-setup',election.start(k,material))
            choice=dict(roster=p['help']['alternatives'][0],clearing=p['clearing'],readers=p['read'])
            act,reply=self.apply(person,'choose-setup',election.choose(*first,choice))
            pause(reply['body']['result']['step']['earliest'])
            label,_=election.occasion(act,reply)
            witness=self.sign('reviewer','critical-presence',label)
            confirm=self.apply(person+'Check','confirm-choice',election.support(act,reply,witness))
            self.apply(person,'confirm-setup',election.finish(act,reply,*confirm))
        self.apply('prior','activate',dict(proposal=election.id))
        return self.desk.audit()['seq']

    def reserve(self,row):
        now=wall()
        item=dict(id=row,recipient=self.pub['recipient'],text='Practice note '+row,
                  units=1,earliest=now+3200,until=now+70000)
        request=dict(path='desk',occurrence='request-'+row,batch=[item],draws={},premises=[],
                     pursuit=[self.pub['requester'],self.pub['agent']],instruction=None)
        caller=self.pub['requester']
        label=preparation.place(self.pins,request,caller,secrets.token_hex(16),now+60000)
        ticket=self.keys['requester'].sign('attention',label)
        request_data=preparation.paid(self.pins,request,caller,caller,ticket)
        original=preparation.Original(self.pins,*self.apply('requester','ask',request_data))
        reserved=original.reservation()
        act,reply=self.apply('da','review-ask',original.target())
        review=client.accepted(self.pins,act,reply)
        view=review['view']
        require(not view['secondRequired'],'this exercise uses a one-unit request')
        pause(review['step']['earliest'])
        reading=preparation.Reading(self.pins,act,reply)
        who,until=self.pub['a'],item['until']+5000
        support=self.apply('aCheck','confirm-choice',reading.support(who,until))
        self.apply('da','yes',reading.choice(who,until,*support,self.pub['aCheck']))
        committed=self.apply('requester','commit',reserved)
        # A commitment by itself must never expose even this local synthetic item.
        self.apply('recipient','read-shelf',dict(row=row),'refused')
        return item,original.entry(*committed,row),(act,reply)

    def exercise(self,pwd):
        start=self.enroll()
        item,handoff,_=self.reserve(ONE)
        pause(item['earliest'])
        self.apply('courier','deliver',handoff)
        result=self.answer('recipient','read-shelf',dict(row=ONE))
        require(result['content']==item['text'],'first note not readable')
        item,handoff,review=self.reserve(TWO)
        screen=StopScreen.from_review(self.pins,*review,TWO)
        stop=screen.sign(self.keys['da'])
        local=screen.signed_view(stop)
        require(local['state']=='unconfirmed' and local['evidence'] is None,'unsupported assurance')
        arrival=Entrance(self.desk.folder).leave(stop)
        require(arrival['entry']=='unconfirmed' and arrival['copies']==2,'local deposit')
        self.desk.reconcile()
        confirmation=self.desk.confirmation(digest(stop))
        client.checked_reply(self.pins,confirmation,stop)
        answered=screen.check(self.keys['da'],stop,self.handle)
        require(answered['state']=='prevented','missing destination evidence')
        pause(item['earliest'])
        self.apply('courier','deliver',handoff,'refused')
        self.apply('recipient','read-shelf',dict(row=TWO),'refused')
        end=self.desk.audit()['seq']
        report=self.answer('da','report',dict(line='own',spans=[dict(start=start,end=end,paths=['desk'])]))
        require(report['wholeLocalAccount']['unresolved']==0,'unfinished rows')
        audit=self.desk.audit()
        with ProcessPoolExecutor(1,mp_context=multiprocessing.get_context('spawn')) as other:
            recovered=other.submit(reopen,self.desk.folder,pwd,digest(stop)).result()
        require(audit==recovered['audit'],'process readback mismatch')
        state,events=source(self.desk)
        return dict(pins=self.pins,events=events,images=chain(self.desk),replies=self.replies,
                    confirmation=confirmation,signedView=local,deposit=arrival,reopened=recovered,
                    audit=audit,finalImage=digest(state),
                    scope='Synthetic roles in one private practice desk on this machine. No outside delivery.')


def verify(proof):
    pins,rows,images=proof['pins'],proof['events'],proof['images']
    client.check_pins(pins)
    keys=pins['services']
    book=pins['book']
    require(len(images)==len(rows)+1 and len(rows)>0,'wrong length')
    state=initial(pins)
    saved={}
    last=ZERO
    seen=set()
    replies=proof['replies']
    by_op={}
    for i,image in enumerate(images):
        if i:
            event=rows[i-1]
            packet,receipt=event['act'],event['receipt']
            ref=digest(packet)
            require(valid_packet(packet,book) and receipt_ok(receipt,keys[0],book,packet)
                    and ref not in seen,'unverified act or receipt')
            seen.add(ref)
            op=packet['body']['op']
            body=receipt['body']
            if 'personalReceipt' in body['result']:
                require(verifies(body['result']['personalReceipt'],keys[0],'personal-copy',
                                 personal_body(packet,body)),'bad personal copy')
            _,state,saved,_=traced(state,[event],0,saved,check=True)
            if ref in replies:
                view=client.checked_reply(pins,replies[ref],packet)
                raw={f:body[f] for f in ('book','request','status','reason','result')}
                projection=narrow(op,raw,body)
                require(replies[ref]['kind']=='caller-reply' and encode(view)==encode(projection),
                        'different caller reading for '+op)
            else:
                require(op=='stop' or packet['by'] in keys,'missing reply')
            by_op.setdefault(op,[]).append(event)
        proofs=image['proofs']
        head=proofs[0]['body']
        require(len(proofs)==3 and all(verifies(p,k,'checkpoint',head)
                                       for k,p in zip(keys,proofs,strict=True))
                and head['book']==book and head['seq']==i and head['previous']==last
                and head['batch']==root_of([image['leaf'],*head['pad']])
                and head['image']==digest(state),'checkpoint mismatch at '+str(i))
        last=digest(head)
    require(set(replies)<=seen and proof['finalImage']==digest(state),'history differs')
    restored=proof['reopened']
    audit=proof['audit']
    require(restored['audit']==audit and audit['book']==book and audit['seq']==len(rows)
            and audit['localReplay']=='matched' and audit['head']==last and audit['inbox']==0
            and audit['localEntries']==audit['promised']==2 and not audit['confirmationOutstanding'],
            'audit differs')
    require(verifies(restored['retained'],keys[2],'lower-bound',dict(book=book,seq=len(rows),head=last)),
            'different signed tip')
    stop,=by_op['stop']
    act=stop['act']
    ref=digest(act)
    view=proof['signedView']
    deposit=proof['deposit']
    second=by_op['review-ask'][1]['act']
    held=StopScreen.from_review(pins,second,replies[digest(second)],TWO)
    expected=held.signed_view(act)
    # The screen time is a local observation between signing and filing.
    # Check its range and displayed warning, never use it as receiver evidence.
    shown=view['asOf']
    require(type(shown) is int and act['body']['at']<=shown<=stop['receipt']['body']['at'],
            'display time outside the exercised order')
    expected.update(asOf=shown,dated='Private copy as of '+utc(shown)+'. '+SNAP)
    require(encode(expected)==encode(view),'the held scope or dated view differs')
    require(view['scope']['covered']==['desk'] and 'south' in view['scope']['outside']
            and view['scope']['wording']==stop['receipt']['body']['result']['wording'],'different scope')
    require(restored['recovered']==stop['receipt'] and view['stop']==ref and view['row']==TWO
            and view['when']==act['body']['at'] and view['state']=='unconfirmed' and view['evidence'] is None
            and deposit['deposit']==ref and deposit['entry']=='unconfirmed'
            and deposit['effect']=='unconfirmed' and deposit['copies']==2,'unsupported deposit or promise')
    confirm=client.checked_reply(pins,proof['confirmation'],act)
    require(proof['confirmation']['kind']=='local-confirmation'
            and confirm==dict(book=book,**state['confirmations'][ref]),'confirmation differs')
    status,=by_op['stop-status']
    answer=replies[digest(status['act'])]['body']['result']
    require(answer['state']=='prevented' and answer['recordedStop'] and answer['stop']==ref
            and answer['row']==TWO and answer['committed'],'missing prevention proof')
    require(len(by_op['commit'])==len(by_op['yes'])==2 and
            [r['receipt']['body']['status'] for r in by_op['deliver']]==['ok','refused'],
            'expected two approvals and different outcomes')
    for offer,commit,entry,row in zip(by_op['ask'],by_op['commit'],by_op['deliver'],(ONE,TWO),strict=True):
        packet=offer['act']
        original=preparation.Original(pins,packet,replies[digest(packet)])
        act=commit['act']
        require(packet['by']==act['by'] and act['body']['data']==original.reservation(),
                'commitment did not name the unchanged original')
        require(original.entry(act,replies[digest(act)],row)==entry['act']['body']['data'],
                'carrier presentation differs from the named original')
    require([(r['id'],r['kind']) for r in state['entries']]==[(ONE,'fulfilled'),(TWO,'released')]
            and state['entries'][1]['effect'] is None
            and state['entries'][1]['seq']==stop['receipt']['body']['seq'],'wrong recipient outcome')
    require([(r['act']['body']['data']['row'],r['receipt']['body']['status'])
             for r in by_op['read-shelf']]==[(ONE,'refused'),(ONE,'ok'),(TWO,'refused'),(TWO,'refused')],
            'unexpected access')
    report,=by_op['report']
    counts=report['receipt']['body']['result']['reconciliation']
    require(counts['receivedItems']==counts['releases']==1 and counts['distinctAsks']==2,
            'unreconciled account')
    return {'signedSteps':len(rows),'book':book,'head':last,'promised':2,'readable':1,
            'releasedWithoutEntry':1,'lateAttempt':'refused','processReplay':'matched'}


def retain_inputs(root,proof):
    """Small, separate files for a second reading with the regular client."""
    issued={}
    for event in proof['events']:
        packet=event['act']
        issued[packet['body']['op']]=packet
    request=issued['review-ask']
    query=issued['stop-status']
    files={'pins':proof['pins'],'activation.reply':proof['replies'][digest(issued['activate'])],
           'review':request,'review.reply':proof['replies'][digest(request)],
           'stop':issued['stop'],'inquiry':query,'answer':proof['replies'][digest(query)],
           'terms':issued['propose-setup']['body']['data']['terms']}
    for name,item in files.items():
        write_new(root/name,encode(item))
        require(parse(private_read(root/name))==item,'readback differs at '+name)
    load=lambda key:parse(private_read(root/key))
    activated=StopScreen.from_line(load('pins'),'own',load('activation.reply'))
    require(activated.open()['scope']['arrangement']==digest(load('terms')),'different activation')
    screen=StopScreen.from_review(load('pins'),load('review'),load('review.reply'),TWO)
    answer=screen.answer(load('stop'),load('inquiry'),load('answer'))
    require(answer['state']=='prevented' and answer['evidence']==load('answer'),
            'wrong retained practice response')


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--keep',metavar='NAME',help='Keep a synthetic practice desk and its keys under var/NAME.')
    args=p.parse_args()
    var=private_dir(HOME/'var',create=not (HOME/'var').exists())
    if args.keep:
        from authority.__main__ import secret
        require(identifier(args.keep),'one new private name')
        print('Practice only. This passphrase unlocks every synthetic role at this desk.')
        password=pass_bytes(secret('Practice',True))
        root=private_dir(var/args.keep,create=True)
        proof=Exercise(root,password).exercise(password)
        result=verify(proof)
        retain_inputs(root,proof)
        write_new(root/'practice.json',encode_record(proof))
        print('Kept under',root)
    else:
        with tempfile.TemporaryDirectory(dir=var) as name:
            password=secrets.token_bytes(40)
            proof=Exercise(Path(name),password).exercise(password)
            result=verify(proof)
            retain_inputs(Path(name),proof)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
