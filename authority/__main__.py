"""Python module entry point. Local files only. No network client or shell."""
from __future__ import annotations
import argparse
import getpass
import os
from pathlib import Path
import sqlite3
import sys
import warnings

from . import client
from .codec import (Invalid, Unavailable, Key, fields, identifier, public, encode, parse,
                    private_dir, private_read, write_new, require, digest, MAX_BYTES)
from .record import Register, Entrance, STORED_BYTES
from .enrollment import exercise, Practice
from .ceremony import fingerprint
from .protection import spare, present_spare, destroy_spare
from .signals import Bell, retained
from .kernel import load_operations, OPS
from .terms import LIMITS


ROOT=Path(__file__).resolve().parents[1]/'var'


def path(value):
    private_dir(ROOT,create=not ROOT.exists())
    parts=value.split('/')
    require(1<=len(parts)<=6 and all(identifier(x) and x not in ('.','..') for x in parts),
            'use only named files inside var')
    p=ROOT.joinpath(*parts)
    private_dir(p.parent)
    require(not p.is_symlink(),'no links')
    return p


def read(value):
    raw=private_read(path(value)) if value!='-' else sys.stdin.buffer.read(MAX_BYTES+1)
    return parse(raw)


def held_reply(value):
    # A signed answer can include many qualifying records. The larger read
    # is confined to a private regular file, never to an incoming operation.
    if value=='-':
        return read(value)
    return parse(private_read(path(value),STORED_BYTES),STORED_BYTES)


def pubkey(value):
    if value.startswith('@'):
        item=read(value[1:])
        require(fields(item,'public'),'expected a public key file')
        value=item['public']
    require(public(value),'expected a public key')
    return value


def secret(what,new=False):
    # getpass must fail closed if the terminal would echo the answer.
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        pwd=getpass.getpass(what+' passphrase  ').encode()
        if new:
            require(pwd==getpass.getpass('Repeat passphrase  ').encode(),'different passphrases')
    return pwd


def options(p,desk=False):
    p.add_argument('--out',metavar='FILE',help='Write a new private file instead of stdout.')
    if desk:
        p.add_argument('--pins',metavar='FILE',help='Require a match with this saved enrollment pin file.')


def preparation(commands):
    p=commands.add_parser('prepare',help='Prepare unsigned enrollment data. No keys or submission.')
    p.add_argument('desk')
    steps=p.add_subparsers(required=True,dest='step')
    for name,argv,help_text in (
        ('proposal','terms declaration','Match the declared coverage to your exact terms.'),
        ('election','packet reply','Keep the signed proposal and its successful reply together.'),
        ('duties','election','List required signers and optional helpers.'),
        ('duty','election','Prepare one duty statement for sign accept-duty.'),
        ('bundle','election consents','Check independent signatures for present-duties.'),
        ('start','election person review','Match the entire personal review for start-setup.'),
        ('choose','election start reply selection','Use your explicit roster, clearing and readers.'),
        ('occasion','election choice reply','Prepare the exact critical-presence witness label.'),
        ('support','election choice reply witness','Prepare confirm-choice for the separate instrument.'),
        ('finish','election choice reply confirmation response','Prepare the personal confirm-setup.'),
        ('target','election','Name the proposal for activation or cancellation.'),
        ('exit','choice','Name the signed choice for private-exit. No desk reply required.'),
    ):
        step=steps.add_parser(name,help=help_text,description=help_text)
        for arg in argv.split():
            step.add_argument(arg,nargs='+' if arg=='consents' else None)
        options(step,True)


def work_commands(commands):
    p=commands.add_parser('draft',help='Prepare work offline from the saved pins. No signing or submission.')
    p.add_argument('saved')
    steps=p.add_subparsers(required=True,dest='step')
    for name,argv,help_text in (
        ('place','request caller token expiry','Prepare the issuer’s one-use attention ticket.'),
        ('ask','request caller issuer ticket','Check the signed ticket against the original request.'),
        ('target','packet reply','Name an admitted original request for review.'),
        ('reserve','packet reply','Commit only on the unchanged original version.'),
        ('entry','packet reply commit response row','Prepare the exact carrier handoff from a confirmed reservation.'),
        ('exercise','review reply at duration','Try a signing time and duration against the signed review.'),
        ('close','review reply','Prepare review-only or reject-set. No yes.'),
        ('support','review reply person until','Prepare confirmation of one work choice.'),
        ('yes','review reply person until key confirmation response','Check a separate confirmation before a yes.'),
    ):
        sub=steps.add_parser(name,help=help_text,description=help_text)
        for arg in argv.split():
            sub.add_argument(arg,type=int if arg in ('at','duration','expiry','until') else str)
        options(sub)


def draft(a):
    from .preparation import Original, Reading, place, paid
    pins=read(a.saved)
    if a.step=='place':
        return place(pins,read(a.request),pubkey(a.caller),a.token,a.expiry)
    if a.step=='ask':
        return paid(pins,read(a.request),pubkey(a.caller),pubkey(a.issuer),read(a.ticket))
    if a.step in ('target','reserve','entry'):
        request=Original(pins,read(a.packet),read(a.reply))
        if a.step=='target':
            return request.target()
        if a.step=='reserve':
            return request.reservation()
        return request.entry(read(a.commit),read(a.response),a.row)
    reading=Reading(pins,read(a.review),read(a.reply))
    if a.step=='exercise':
        return reading.exercise(a.at,a.duration)
    if a.step=='close':
        return reading.close()
    if a.step=='support':
        return reading.support(pubkey(a.person),a.until)
    require(a.step=='yes','unrecognized operation')
    return reading.choice(pubkey(a.person),a.until,read(a.confirmation),read(a.response),pubkey(a.key))


def command_line():
    cli=argparse.ArgumentParser(prog='python3 -B -m authority',
        description='Private receiving desk. Paths are names below var/. Inputs are JSON files or - for stdin.')
    commands=cli.add_subparsers(required=True,dest='action')
    preparation(commands)
    work_commands(commands)
    for name,argv,help_text in (
        ('task','name','Open an unrelated task directly. No desk, keys, requests or approval needed.'),
        ('scope','','Read the limits and registered commands.'),
        ('folder','name','Create a private subfolder.'),
        ('new-key','key','Make an encrypted, local signing key. No standing.'),
        ('public','key','Read the public signing key.'),
        ('new-bell','key','Make a separate encrypted contradiction key.'),
        ('listen','desk key','Open the local private signals without the register unlock.'),
        ('init','desk prior','Pin a prior public key or @public-file and open an empty register.'),
        ('pins','desk','Read pinned service keys.'),
        ('declare','desk terms','Get the local receiver declaration for the exact proposed terms.'),
        ('review','terms person','Review the terms for a public key or @public-file.'),
        ('practice','terms person input','Try a private example or leave it unfinished.'),
        ('stop-line','saved line','Read or sign for a known line offline, even without an ask. No transmission.'),
        ('stop-read','saved request reply row','Read a held review or a dated answer entirely offline.'),
        ('stop-sign','saved request reply row key','Sign a refusal from the held review. No transmission.'),
        ('stop-query','saved request reply row key signed','Make a separate signed status inquiry. No transmission.'),
        ('read-account','saved request reply key input',
         'Read selected text from your signed account offline. This creates no desk event.'),
        ('check-custody','copy fingerprint','Compare a sealed personal deposit with its expected fingerprint.'),
        ('hash','input','Digest canonical JSON.'),
        ('show','input','Read the exact canonical JSON and digest before signing.'),
        ('sign','key purpose input','Sign a separate named duty or evidence statement.'),
        ('act','desk key operation input','Make a new signed command. Does not submit it.'),
        ('inspect','desk input','Verify and read a local act before submission.'),
        ('leave','desk input','Deposit an urgent signed act on the protective road.'),
        ('signal','desk input','Post a minimal encrypted contradiction independently.'),
        ('submit','desk input','Receive a packet and return the limited caller response.'),
        ('lodge-knock','desk input','Record a signed knock at the standing gate without waiting for processing.'),
        ('attend','desk through','Settle known deadlines in this foreground session before an explicit UTC millisecond limit.'),
        ('reconcile','desk','Process waiting protective deposits and show local state.'),
        ('confirmation','desk request','Witness evidence of when the three local copies agreed.'),
        ('receipt','desk request','Owner retrieval by original packet digest, no retry.'),
        ('verify','desk input','Check a desk reply against the pinned public key.'),
        ('audit','desk','Verify every transition, copy, recipient row and commitment.'),
        ('checkpoint','desk','Read the signed lower bound for separate local retention.'),
        ('compare','desk input','Compare a previous signed lower bound to the current journal.'),
        ('outstanding','desk','Read incident evidence. Never grants or repairs anything.'),
        ('keep','desk key input receipt copy','Keep an encrypted copy of your own act and receipt.'),
        ('read-copy','desk key copy','Open your own copy.'),
        ('destroy-copy','desk key copy','Remove only the specified personal copy from this host.'),
    ):
        p=commands.add_parser(name,help=help_text)
        for arg in argv.split():
            p.add_argument(arg)
        options(p,'desk' in argv.split() and name!='init')
        if name in ('sign','act','inspect'):
            p.add_argument('--by',metavar='PUBLIC',help='Require this public key or @public-file.')
        if name in ('sign','act','submit','leave','signal','lodge-knock'):
            p.add_argument('--expect',metavar='DIGEST',help='Require this reviewed input digest.')
        if name=='stop-line':
            p.add_argument('--activation',help='A saved signed activation reply to identify covered paths.')
            group=p.add_mutually_exclusive_group()
            group.add_argument('--key',help='Sign with the named personal instrument.')
            group.add_argument('--signed',help='Read a signed stop.')
        if name=='stop-read':
            p.add_argument('--signed',help='Your signed stop.')
            p.add_argument('--inquiry',help='Exact signed status inquiry.')
            p.add_argument('--answer',help='Dated response to that inquiry.')
        if name=='stop-query':
            p.add_argument('--claimed',help='A prior signed answer for the receiver to compare.')
        if name=='read-account':
            p.add_argument('--history',metavar='FILE',help='Open private directions for this answer.')
            p.add_argument('--head',metavar='DIGEST',help='Require this same final direction digest.')
            p.add_argument('--save',metavar='FILE',help='Keep the directions in a new encrypted file.')
        if name=='verify':
            p.add_argument('--for',dest='packet',metavar='ACT',help='Require this signed request.')
    return cli


def prepare(a,pins):
    step=a.step
    if step=='proposal':
        return client.proposal(pins,read(a.terms),read(a.declaration))
    if step=='exit':
        choice=read(a.choice)
        client.checked_act(pins,choice,'choose-setup')
        return {'occasion':digest(choice)}
    if step=='election':
        pair={'packet':read(a.packet),'reply':read(a.reply)}
    else:
        pair=read(a.election)
    require(fields(pair,'packet reply'),'signed election pair required')
    election=client.Election(pins,pair['packet'],pair['reply'])
    if step=='election':
        return pair
    if step=='duties':
        return {'required':sorted(election.required),'helpers':sorted(election.helpers)}
    if step=='duty':
        return election.duty()
    if step=='bundle':
        return election.bundle([read(x) for x in a.consents])
    if step=='target':
        return {'proposal':election.id}
    if step=='start':
        return election.start(pubkey(a.person),read(a.review))
    if step=='choose':
        return election.choose(read(a.start),read(a.reply),read(a.selection))
    choice,reply=read(a.choice),read(a.reply)
    if step=='occasion':
        return election.occasion(choice,reply)[0]
    if step=='support':
        return election.support(choice,reply,read(a.witness))
    require(step=='finish','unsupported step')
    return election.finish(choice,reply,read(a.confirmation),read(a.response))


def sign(a,book=None):
    payload=read(a.input)
    require(type(payload) is dict,'sign a JSON object')
    if book is None:
        label=a.purpose
        require(identifier(label) and label!='act','use act for register commands')
    else:
        load_operations()
        label=a.operation
        require(label in OPS or label=='critical-presence','operation not offered')
    value=digest(payload)
    require(a.expect is None or a.expect==value,'different input digest')
    expected=pubkey(a.by) if a.by is not None else None
    key=Key.load(path(a.key),secret('Sign '+label+' '+value+'\nSigning key'))
    require(expected is None or expected==key.pub,'different signing key')
    packet=key.sign(label,payload) if book is None else key.act(book,label,payload)
    require(len(encode(packet))<=MAX_BYTES,'signed packet too large')
    return packet


def offline_reading(a):
    """Read the held reply alone. Keep page choices off the operating register."""
    from .reading import Reading
    require((a.history is None)==(a.head is None) and (a.head is None or fingerprint(a.head)),
            'bring both the directions and their saved head')
    target=path(a.save) if a.save is not None else None
    if target:
        require(not target.exists() and (a.out is None or path(a.out)!=target),
                'choose an unused, separate name for the encrypted directions')
    pins,packet,reply=read(a.saved),read(a.request),held_reply(a.reply)
    data=read(a.input)
    names={'order','pace','weight','resume','replay','showTo','reader'}
    require(type(data) is dict and set(data)<=names and
            len(set(data) & {'order','resume','replay'})==1 and all(v is not None for v in data.values()),
            'choose a single private reading direction')
    key=Key.load(path(a.key),secret('Offline reading only. Personal key'))
    if a.history is not None:
        room=Reading.restore(pins,packet,reply,key,path(a.history),secret('Private directions'),head=a.head)
    else:
        room=Reading(pins,packet,reply,key)
    if 'showTo' in data:
        data['show_to']=data.pop('showTo')
    page=room.read(key,**data)
    # The recorded choice is never permission, a present account, or an entry.
    result=dict(page,saved=bool(target),historyChecked=a.history is not None,authority=False)
    if target:
        result['head']=room.save(key,target,secret('New private directions',True))
    return result


def perform(a):
    name=a.action
    if name=='draft':
        return draft(a)
    if name=='read-account':
        return offline_reading(a)
    if name=='check-custody':
        from .custody import prove
        require(fingerprint(a.fingerprint),'name the expected fingerprint')
        return dict(matches=prove(path(a.copy),a.fingerprint),authority=False)
    def signer():
        return Key.load(path(a.key),secret('Signing key'))
    if name=='stop-line':
        from .screen import StopScreen
        pins=read(a.saved)
        screen=StopScreen.from_line(pins,a.line,read(a.activation) if a.activation else None)
        if a.signed:
            return screen.signed_view(read(a.signed))
        view=screen.open()
        if not a.key:
            return view
        scope=view['scope']
        key=Key.load(path(a.key),secret('Stop '+a.line+' at '+screen.book+'. '+scope['wording']+
            ' '+scope.get('effect','')+'\nStanding and delivery unconfirmed. Local signing key'))
        return screen.sign(key)
    if name in ('stop-read','stop-sign','stop-query'):
        from .screen import StopScreen
        pins=read(a.saved)
        client.check_pins(pins)
        screen=StopScreen.from_review(pins,read(a.request),read(a.reply),a.row)
        if name=='stop-sign':
            data=screen.open()
            key=Key.load(path(a.key),secret(data['scope']['wording']+' '+data['scope']['effect']+
                '\nNo delivery is confirmed. Local signing key'))
            return screen.sign(key)
        if name=='stop-query':
            return screen.inquiry(signer(),read(a.signed),read(a.claimed) if a.claimed else None)
        require(bool(a.inquiry)==bool(a.answer) and (not a.answer or a.signed),
                'provide the exact stop, inquiry and answer together')
        if a.answer:
            return screen.answer(read(a.signed),read(a.inquiry),read(a.answer))
        return screen.signed_view(read(a.signed)) if a.signed else screen.open()
    if name=='task':
        from .foreground import open_task
        return open_task(a.name)
    if name=='scope':
        load_operations()
        return {'limits':LIMITS,'operations':sorted(OPS)}
    if name=='folder':
        private_dir(path(a.name),create=True)
        return {'created':a.name}
    if name in ('new-key','new-bell'):
        obj=Key.new() if name=='new-key' else Bell.new()
        obj.save(path(a.key),secret('New key',True))
        return {'public':obj.pub}
    if name=='public':
        return {'public':signer().pub}
    if name in ('review','practice'):
        t,person=read(a.terms),pubkey(a.person)
        if name=='review':
            return client.review(t,person)
        p=read(a.input)
        if fields(p,'answer') or fields(p,'answer example'):
            return Practice(t,person).try_answer(p['answer'],example=p.get('example'))
        if fields(p,'tier answers'):
            return Practice(t,person).challenge(p['tier'],p['answers'])
        require(fields(p,'line units durationMs interrupted'),'example shape')
        return exercise(t,person,p['line'],p['units'],p['durationMs'],p['interrupted'])
    if name in ('hash','show'):
        value=read(a.input)
        return {'digest':digest(value),**({'input':value} if name=='show' else {})}
    if name=='sign':
        return sign(a)
    folder=path(a.desk)
    if name=='init':
        prior=pubkey(a.prior)
        return Register.create(folder,prior,secret('New desk',True)).pins
    entrance=Entrance(folder)
    client.check_pins(entrance.pins)
    if a.pins is not None:
        require(encode(entrance.pins)==encode(read(a.pins)),'different saved pins')
    if name=='pins':
        return entrance.pins
    if name=='listen':
        b=Bell.load(path(a.key),secret('Contradiction key'))
        return {'signals':b.listen(folder,entrance.book)}
    if name=='prepare':
        return prepare(a,entrance.pins)
    if name=='act':
        return sign(a,entrance.book)
    if name=='inspect':
        packet=read(a.input)
        data=client.checked_act(entrance.pins,packet,actor=pubkey(a.by) if a.by is not None else None)
        return {'by':packet['by'],'body':packet['body'],'request':digest(packet),'dataDigest':digest(data)}
    if name in ('leave','signal','submit','lodge-knock'):
        packet=read(a.input)
        if a.expect is not None:
            require(digest(packet)==a.expect,'different signed packet')
            client.checked_act(entrance.pins,packet)
        if name in ('leave','signal'):
            return getattr(entrance,name)(packet)
    if name=='verify':
        answer=held_reply(a.input)
        packet=read(a.packet) if a.packet is not None else None
        require(a.packet is None or packet is not None,'signed request required')
        body=client.checked_reply(entrance.pins,answer,packet)
        return {'signedByPinnedDesk':True,'body':body,'bodyDigest':digest(body)}
    if name=='checkpoint':
        return retained(folder,entrance.pins)
    if name in ('keep','read-copy','destroy-copy'):
        owner=signer()
        copy=path(a.copy)
        password=secret('Personal copy',name=='keep')
        if name=='keep':
            spare(copy,password,read(a.input),read(a.receipt),entrance.pins,owner)
            return {'kept':a.copy}
        if name=='read-copy':
            return present_spare(copy,password,owner,entrance.pins)
        destroy_spare(copy,password,owner,entrance.pins)
        return {'removedLocally':a.copy,'externalCopies':'unknown'}
    r=Register(folder,secret('Desk'))
    require(encode(r.pins)==encode(entrance.pins),'desk changed during unlock')
    if name=='attend':
        return r.attend(int(a.through))
    if name=='lodge-knock':
        return r.lodge_knock(packet)
    if name=='declare':
        return r.declare(read(a.terms))
    if name=='submit':
        return r.response(packet)
    if name in ('receipt','confirmation'):
        require(fingerprint(a.request),'name the original digest')
        return getattr(r,name)(a.request) or {'verifiedReceipt':False,'effect':'unknown'}
    if name=='outstanding':
        return r.outstanding()
    if name=='compare':
        require(r.compare(read(a.input)),'different or older history')
        return {'lowerBoundMatched':True}
    if name=='reconcile':
        r.reconcile()
    return r.audit()


def main():
    os.umask(0o077)
    a=command_line().parse_args()
    try:
        dest=path(a.out) if a.out is not None else None
        if dest:
            require(not dest.exists(),'choose an unused output name')
            other={'new-key':'key','new-bell':'key','folder':'name','init':'desk','keep':'copy'}.get(a.action)
            if other:
                require(path(getattr(a,other))!=dest,'choose a separate output file')
        value=encode(perform(a))+b'\n'
        if dest:
            write_new(dest,value)
        else:
            sys.stdout.buffer.write(value)
    except (Unavailable,Invalid,ValueError,sqlite3.Error,OSError,EOFError,getpass.GetPassWarning,
            LookupError,TypeError,AttributeError,KeyboardInterrupt) as err:
        reason=str(err) if isinstance(err,(Invalid,Unavailable)) else 'unlock, input or storage failed'
        print('No confirmed response. '+reason+'. Check the original receipt before another attempt.',
              file=sys.stderr)
        raise SystemExit(2)


if __name__=='__main__':
    main()
