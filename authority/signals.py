
"""A separate, encrypted holder mail slot for local contradictions.

It needs the signed public enrollment card, a signed act and write access to
the private slots. It never opens the destination's database or its vault.
One local owner controls both the witness files and slot storage. A signal
asks for inquiry. It cannot prove the writer or substitute for the signed act.
"""
import os
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from .codec import (b64,un64,encode,parse,digest,private_dir,private_read,write_new,require,fields,
                    verifies,vault_save,vault_open,seal,unseal,identifier,word,Invalid,Unavailable,unique,integer,nonce,sync_dir,MAX_BYTES)


def derive(sender,receiver,book):
    shared=sender.exchange(X25519PublicKey.from_public_bytes(un64(receiver,32)))
    return HKDF(algorithm=SHA256(),length=32,salt=None,info=encode(['signals-v1',book])).derive(shared)


def envelope(path,book,recipient):
    # A duplicate name is insufficient even for a local filing acknowledgment.
    # Check for torn, displaced or unreadable bytes. Only the holder can open them.
    item=parse(private_read(path))
    require(fields(item,'ephemeral payload check'),'bad signal')
    source=item['ephemeral']
    un64(source,32)
    payload=un64(item['payload'])
    require(len(payload)>28 and item['check']==digest([book,path.name,recipient,source,item['payload']]),
            'inconsistent signal')
    return source,payload


class Bell:
    def __init__(self,key):
        self.key=key

    @classmethod
    def new(cls):
        return cls(X25519PrivateKey.generate())

    @property
    def pub(self):
        return b64(self.key.public_key().public_bytes_raw())

    def save(self,path,password):
        vault_save(path,password,b64(self.key.private_bytes_raw()),'private-contradictions')

    @classmethod
    def load(cls,path,password):
        return cls(X25519PrivateKey.from_private_bytes(
            un64(vault_open(path,password,'private-contradictions'),32)))

    def listen(self,folder,book):
        root=private_dir(private_dir(folder)/'signals')
        slot=private_dir(root/digest(self.pub))
        items=[]
        for path in sorted(slot.iterdir()):
            try:
                source,payload=envelope(path,book,self.pub)
                key=derive(self.key,source,book)
                m=parse(unseal(key,payload,[book,path.name,self.pub]))
                require(fields(m,'status address') and m['status']=='contradiction lodged'
                        and identifier(m['address']),'bad signal')
                items.append(m)
            except (OSError,ValueError,Unavailable):
                # One damaged envelope cannot silently suppress the rest of the inbox.
                items.append({'status':'unreadable local signal'})
        return items



CARRIED=frozenset(('dispute','alert-omission','challenge-group'))


def arrange(state):
    """Publish only the eligible signers, holder slots and opaque local addresses."""
    from .equations import writers as relation_writers, equations
    from .kernel import current, protected
    from .evidence import ref_line
    t=state['terms']
    channels={}

    def eligible(key):
        # Match the global admission rules even where a former device signed
        # one of the original presentations or appeared as a recipient.
        if key in state['retired']:
            return False
        person=current(state,key)
        if not person:
            return True
        seat=state['people'][person]
        return not seat['competing'] and (key==person or not seat['loss'])

    for line in t['lines']:
        def addresses(keys):
            return sorted(digest([line,key]) for key in set(keys) if eligible(key))
        people=protected(state,line)
        writers=people+[state['people'][p]['device'] for p in people]
        authorities=writers+t['roles']['custodian']+t['roles']['auditor']
        relationships={digest([line,r['id']]):addresses(relation_writers(state,r))
                       for r in equations(state,line)}
        # Respect the same first matching section as the desk for named subjects.
        references={digest([line,k]):(len(item['spans']) if section=='proofs' else 0)
              for section in ('facts','asks','authority','manifest','proofs')
              for k,item in state[section].items() if item.get('line')==line and ref_line(state,k)==line}
        channels[line]={'signal':[t['people'][who]['signal'] for who in people],
                        'writers':addresses(authorities),'personal':addresses(writers),
                        'references':references,'groups':relationships}
    return {'book':state['pins']['book'],'lines':channels,'version':state['activation']['proposal']}


def install(folder,state,key):
    """Replace only a local, derived witness card after the durable transition."""
    t=state['terms']
    root=private_dir(private_dir(folder)/'signals')
    path=root/'card'
    if not path.exists():
        for p in t['people'].values():
            slot=root/digest(p['signal'])
            private_dir(slot,create=not slot.exists())
    mark=retained(folder,state['pins'])
    require(mark['body']['seq']==state['seq'],'witness card not current')
    card=key.sign('signal-card',{**arrange(state),'checkpoint':digest(mark)})
    raw=encode(card)
    if path.exists() and private_read(path,16*1024*1024)==raw:
        return
    temp=root/('card-'+nonce())
    write_new(temp,raw)
    os.replace(temp,path)
    sync_dir(root)


def retained(folder,pins):
    mark=parse(private_read(folder/'retained'))
    require(verifies(mark,pins['services'][2],'lower-bound') and mark['body']['book']==pins['book'],
            'unverified local witness')
    return mark


def destinations(folder,pins,packet):
    from .record import valid_packet
    from .evidence import TARGETS,RHYTHMS
    require(valid_packet(packet,pins['book']) and len(encode(packet))<=MAX_BYTES,'unverified')
    op=packet['body']['op']
    require(op in CARRIED,'contradiction only')
    d=packet['body']['data']
    line=d.get('line')
    require(identifier(line),'subject address')
    root=private_dir(private_dir(folder)/'signals')
    card=parse(private_read(root/'card',16*1024*1024),16*1024*1024)
    require(verifies(card,pins['services'][2],'signal-card') and card['body']['book']==pins['book']
            and card['body'].get('checkpoint')==digest(retained(root.parent,pins)),
            'unavailable witness card')
    data=card['body']['lines'].get(line)
    writer=digest([line,packet['by']])
    require(data,'unknown channel')
    if op=='challenge-group':
        require(fields(d,'line relation') and identifier(d['relation']),'unknown relationship')
        relation=digest([line,d['relation']])
        require(relation in data['groups'] and
                (writer in data['personal'] or writer in data['groups'][relation]),'unknown relationship')
        return root,data['signal'],d['relation']
    require(writer in data['writers'],'no standing on this channel')
    ref=d.get('subject') if op=='dispute' else d.get('report')
    require(identifier(ref) and digest([line,ref]) in data['references'],'unknown subject')
    if op=='dispute':
        require(fields(d,'line subject targets timing') and d['timing'] in RHYTHMS
                and unique(d['targets'],1,test=lambda x:x in TARGETS),'state the disputed part')
    else:
        require(fields(d,'line report span perceived basis') and word(d['perceived']) and word(d['basis'])
                and integer(d['span'],0,data['references'][digest([line,ref])]-1),'name an actual span')
    return root,data['signal'],ref


def signal(folder,pins,packet):
    """A notice to inquire only. The private desk can neither read nor assert the merits here."""
    root,slots,ref=destinations(folder,pins,packet)
    complete=True
    for recipient in slots:
        try:
            slot=private_dir(root/digest(recipient))
            name=digest([recipient,digest(packet)])
            if not (slot/name).exists():
                source=Bell.new()
                key=derive(source.key,recipient,pins['book'])
                data=encode({'status':'contradiction lodged','address':ref})
                payload=b64(seal(key,data,[pins['book'],name,recipient]))
                check=digest([pins['book'],name,recipient,source.pub,payload])
                # Publish only the complete envelope. Concurrent deposits of the
                # same signed act have the same address and the same cleartext.
                temp=root/('pending-'+nonce())
                write_new(temp,encode({'ephemeral':source.pub,'payload':payload,'check':check}))
                os.replace(temp,slot/name)
                sync_dir(slot)
            envelope(slot/name,pins['book'],recipient)
        except (OSError,ValueError,Invalid,Unavailable):
            complete=False
    # A missing slot never vetoes the deposit to the other addresses. The writer
    # cannot use this response to infer how many recipients there were.
    return {'localSignal':complete,'deskReceipt':False,'independence':False}


def launch(folder,pins,packet):
    if packet.get('body',{}).get('op') not in CARRIED:
        return None
    try:
        return signal(folder,pins,packet)
    except (Invalid,Unavailable,OSError,ValueError):
        return {'localSignal':False,'deskReceipt':False,'independence':False}
