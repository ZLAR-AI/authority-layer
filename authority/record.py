"""Durable private journal and receiving collection. No outbound transport.

The serialization point is admission at the receiving desk under the single
order lock and an immediate database transaction. The private holders' keys
are never given to this desk. This host cannot establish outside survival.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import os
import sqlite3
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .codec import (
    Key, Invalid, Unavailable, b64, un64, identifier, integer, fields, encode,
    parse, nonce, private_dir, checked, public, seal, unseal, private_read,
    write_new, verifies, vault_open, vault_save, digest, sync_dir, wall, require, MAX_BYTES,
)
from .terms import LOCAL

FILES = ('destination', 'personal', 'witness')
ALIASES = ('main', 'personal', 'witness')
PATHS = ('first', 'second')
DOMAIN = 'private-register-v1'
ZERO = '0' * 64
# No sealed journal record or state may exceed its own readback limit.
STORED_BYTES = 128 * MAX_BYTES
# Protective acts can be left at either local entrance without the operator's unlock.
# Positive decisions and ordinary requests cannot occupy this queue.
PRIORITY = frozenset({
    'no', 'stop', 'wait', 'private-exit', 'cancel-setup', 'cancel-clear', 'cancel-reopen',
    'report-loss', 'end-pressure', 'recall-handover', 'withdraw-grant', 'raise-failure', 'contest-return',
    'begin-return', 'claim', 'challenge-classification','add-to-claim',
    'retract', 'dispute', 'carrier-no', 'carrier-state', 'report-carrier-effect', 'clarify', 'conditions', 'end-caretaking', 'withdraw-instruction',
    'correct-finding', 'own-return', 'cut-help', 'case-stop', 'consequence-objection',
    'interest-dispute', 'interest-challenge', 'alert-omission', 'appeal', 'challenge-basis', 'objection', 'lodge-objection', 'challenge-group', 'challenge-preservation',
})


def sample():
    # Nanoseconds are used only to get an OS reading. Signed times are whole milliseconds.
    return [wall(), time.monotonic_ns() // 1_000_000,
            time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW) // 1_000_000]


def established(origin, previous, readings, tolerance):
    deltas = [now - was for now, was in zip(readings, origin, strict=True)]
    return (all(now >= was for now, was in zip(readings, previous, strict=True))
            and max(deltas) - min(deltas) <= tolerance)


class ArrivalInFlight(Exception):
    """The attempted determination is still provisional, with no committed result."""


class WindowLost(Unavailable):
    """A provisional crossing must roll back. Its last observation must survive."""
    staged=None
    def __init__(self,message,start,end,limit):
        super().__init__(message)
        self.start,self.end,self.limit=start,end,limit


def valid_packet(p, book):
    if not fields(p, 'by kind body signature') or not verifies(p, p['by'], 'act'):
        return False
    body = p['body']
    return (fields(body, 'book op data at id') and body['book'] == book
            and identifier(body['id']) and identifier(body['op'])
            and integer(body['at'], 1) and type(body['data']) is dict)


def split_statement(payload, token):
    """Each pair has a separately double-encrypted copy. Neither member has both keys."""
    shards = [{}, {}, {}]
    for i, j in ((0, 1), (0, 2), (1, 2)):
        a, b = os.urandom(32), os.urandom(32)
        ref = str(i) + str(j)
        ctx = ['attribution', token, ref]
        ct = seal(b, seal(a, encode(payload), [*ctx, i]), [*ctx, j])
        shards[i][ref] = [b64(a), b64(ct)]
        shards[j][ref] = [b64(b), b64(ct)]
    return shards


def join_statement(token, left, right):
    i, j = sorted((left[0], right[0]))
    if i == j or i < 0 or j > 2:
        raise Unavailable('two different stores are required')
    members = dict([left, right])
    ref = str(i) + str(j)
    a, c1 = members[i][ref]
    b, c2 = members[j][ref]
    if c1 != c2:
        raise Unavailable('the two records disagree')
    ctx = ['attribution', token, ref]
    raw = unseal(un64(b, 32), un64(c1), [*ctx, j])
    return parse(unseal(un64(a, 32), raw, [*ctx, i]))


def root_of(leaves):
    """Local fixed-width checkpoint. Padding leaves have no holder identifier."""
    seq = list(leaves)
    require(len(seq) == 4)
    return digest(['batch', digest(seq[:2]), digest(seq[2:])])


def receipt_ok(receipt, public_key, book, request=None):
    if not verifies(receipt, public_key, 'receipt'):
        return False
    b = receipt['body']
    return (fields(b, 'book seq at request status reason result entries') and b['book'] == book
            and (request is None or b['request'] == digest(request)))


@contextlib.contextmanager
def ordered(folder):
    with checked(folder/'order').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


class Entrance:
    """Public-key-only deposit. An acknowledgement of deposit is never a receipt for an effect."""

    def __init__(self, folder):
        self.folder = private_dir(folder)
        self.pins = parse(private_read(self.folder/'pins.json'))
        self.book = self.pins['book']

    def _channels(self):
        result = []
        for name in PATHS:
            try:
                result.append(private_dir(self.folder/name))
            except FileNotFoundError:
                continue
        return result

    def signal(self, packet):
        packet=parse(encode(packet))
        from .signals import signal
        return signal(self.folder,self.pins,packet)

    def leave(self, packet):
        raw = encode(packet)
        packet=parse(raw)
        require(len(raw) <= MAX_BYTES and valid_packet(packet, self.book), 'unverified')
        require(packet['body']['op'] in PRIORITY, 'reserved for protective acts')
        from .signals import launch
        path_status=launch(self.folder,self.pins,packet)
        with ordered(self.folder):
            # The sender can still protect a matter while the database cannot open.
            index = private_dir(self.folder/'waiting')
            paths = self._channels()
            if not paths:
                raise Unavailable('no hearing path. The signed act is still local to its sender')
            k = digest(packet)
            # A marker without a matching copy holds the receiver. It never proves arrival.
            if not (index/k).exists():
                write_new(index/k, encode({'at': wall(), 'id': k}))
            for p in paths:
                if not (p/k).exists():
                    write_new(p/k, raw)
            return {'signed': packet['body']['at'], 'deposit': k, 'copies': len(paths),
                    'notice':'Your signed act is here. Confirmation in all three local places is still due.',
                    'entry': 'unconfirmed', 'effect': 'unconfirmed','separateSignal':path_status}


class Register(Entrance):
    """Privileged local desk. Call submit for a presentation, audit for a full replay."""

    @classmethod
    def create(cls, folder, prior_key, password):
        from .kernel import initial
        require(public(prior_key), 'bring an existing authorized root')
        root = private_dir(folder, create=True)
        for p in (*PATHS, 'waiting','signals'):
            private_dir(root/p, create=True)
        write_new(root/'order', b'One local admission order.\n')
        from . import door
        door.provision(root)
        keys = [Key.new() for _ in FILES]
        pins = {'version': 1, 'book': nonce(), 'prior': prior_key,
                'services': [x.pub for x in keys], 'created': sample(), 'scope': LOCAL}
        values = {'pins': pins, 'data': b64(os.urandom(32)),
                  'services': [b64(k._private.private_bytes_raw()) for k in keys]}
        vault_save(root/'desk.vault', password, values, DOMAIN)
        write_new(root/'pins.json', encode(pins))
        for name in FILES:
            write_new(root/(name+'.sqlite'), b'')
        store = cls(root, password)
        with ordered(root), store._connection() as db:
            for alias in ALIASES:
                db.execute(f'CREATE TABLE {alias}.heads(seq INTEGER PRIMARY KEY, proof BLOB NOT NULL)')
                db.execute(f'CREATE TABLE {alias}.pieces(token TEXT PRIMARY KEY, part BLOB NOT NULL)')
            db.execute('CREATE TABLE journal(seq INTEGER PRIMARY KEY, fact BLOB NOT NULL)')
            db.execute('CREATE TABLE image(singleton INTEGER PRIMARY KEY CHECK(singleton=1), body BLOB NOT NULL)')
            db.execute('CREATE TABLE shelf(id TEXT PRIMARY KEY, seq INTEGER NOT NULL, content BLOB NOT NULL)')
            db.execute('CREATE TABLE witness.manifest(id TEXT PRIMARY KEY, due BLOB NOT NULL)')
            s = initial(pins)
            store._append(db, s, ZERO, {'bootstrap': pins}, [], [])
        store._retain(0,digest(store._checkpoint_read(0)))
        return store

    def __init__(self, folder, password):
        super().__init__(folder)
        material = vault_open(self.folder/'desk.vault', password, DOMAIN)
        self._keys = [Key(Ed25519PrivateKey.from_private_bytes(un64(v, 32)))
                      for v in material['services']]
        self._data = un64(material['data'], 32)
        if (encode(material['pins']) != encode(self.pins)
                or [k.pub for k in self._keys] != self.pins['services']):
            raise Unavailable('local service pins do not match the encrypted record')

    @contextlib.contextmanager
    def _connection(self):
        paths = [checked(self.folder/(n+'.sqlite')) for n in FILES]
        # DELETE journals allow SQLite's atomic commit across attached databases.
        with contextlib.closing(sqlite3.connect(paths[0].as_uri()+'?mode=rw', uri=True,
                                                timeout=10, isolation_level=None)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA temp_store=MEMORY')
            db.execute('PRAGMA fullfsync=ON')
            for dbname, path in zip(ALIASES, paths, strict=True):
                if dbname != 'main':
                    db.execute(f'ATTACH DATABASE ? AS {dbname}', (path.as_uri()+'?mode=rw',))
                if db.execute(f'PRAGMA {dbname}.journal_mode').fetchone()[0] != 'delete':
                    raise Unavailable('unrecognized journal mode')
                db.execute(f'PRAGMA {dbname}.synchronous=FULL')
            db.execute('BEGIN IMMEDIATE')
            try:
                yield db
                db.execute('COMMIT')
            except BaseException:
                if db.in_transaction:
                    db.execute('ROLLBACK')
                raise

    def _encrypt(self, purpose, body):
        data=encode(body)
        if len(data)>STORED_BYTES:
            raise Unavailable('local record exceeds readback limit')
        return seal(self._data, data, [self.book, purpose])

    def _decrypt(self, purpose, blob):
        return parse(unseal(self._data, blob, [self.book, purpose]), STORED_BYTES)

    def _latest(self, db):
        row = db.execute('SELECT body FROM image WHERE singleton=1').fetchone()
        if row is None:
            raise Unavailable('no state')
        state = self._decrypt('image', row[0])
        if state['pins'] != self.pins:
            raise Unavailable('different book')
        count = state['seq'] + 1
        head = self._checkpoint(db, count-1)
        if head['custody']!=self._pieces(db):
            raise Unavailable('custody fragments changed')
        if head['image'] != digest(state):
            raise Unavailable('unconfirmed state')
        for table in (*[a+'.heads' for a in ALIASES], 'journal'):
            if db.execute('SELECT count(*),max(seq) FROM '+table).fetchone() != (count, count-1):
                raise Unavailable('incomplete stored chain')
        self._validate_chain(db, state['seq'])
        self._floor(db,state['seq'])
        self._check_tables(db, state)
        return state, digest(head)

    def _checkpoint(self, db, seq):
        all_heads = []
        for i, name in enumerate(ALIASES):
            tup = db.execute(f'SELECT proof FROM {name}.heads WHERE seq=?', (seq,)).fetchone()
            if not tup:
                raise Unavailable('missing preserver')
            proof = parse(tup[0])
            if not verifies(proof, self.pins['services'][i], 'checkpoint'):
                raise Unavailable('broken checkpoint')
            head = proof['body']
            if head['book'] != self.book or head['seq'] != seq:
                raise Unavailable('different checkpoint')
            all_heads.append(head)
        if not all(encode(h) == encode(all_heads[0]) for h in all_heads):
            raise Unavailable('preservers disagree')
        return all_heads[0]

    def _checkpoint_read(self,seq):
        with ordered(self.folder), self._connection() as db:
            return self._checkpoint(db,seq)

    def _retain(self,seq,head):
        """A local lower bound outside the three databases. Never authority to proceed."""
        root=self.folder
        marker=root/('tip-'+nonce()+'.writing')
        obj=self._keys[2].sign('lower-bound',{'book':self.book,'seq':seq,'head':head})
        write_new(marker,encode(obj))
        os.replace(marker,root/'retained')
        sync_dir(root)

    def _floor(self,db,hi):
        try:
            proof=parse(private_read(self.folder/'retained'))
        except (OSError,Invalid) as e:
            raise Unavailable('no established lower bound') from e
        if not verifies(proof,self.pins['services'][2],'lower-bound'):
            raise Unavailable('lower bound does not verify')
        r=proof['body']
        if (r['book']!=self.book or hi<r['seq'] or
                self._validated[r['seq']][2]!=r['head']):
            raise Unavailable('newer or different checkpoint exists')

    def compare(self,proof):
        """Compare a separately retained, signed checkpoint without importing authority."""
        require(verifies(proof,self.pins['services'][2],'lower-bound') and
                proof['body']['book']==self.book,'wrong checkpoint')
        with ordered(self.folder), self._connection() as db:
            state,_=self._latest(db)
            mark=proof['body']
            return (state['seq']>=mark['seq'] and
                    self._validated[mark['seq']][2]==mark['head'])

    def _pieces(self,db):
        # Compare encrypted custody records without authorizing a threshold opening.
        return digest([[alias,token,hashlib.sha256(data).hexdigest()]
                for alias in ALIASES for token,data in db.execute(
                    f'SELECT token,part FROM {alias}.pieces ORDER BY token')])

    def _check_tables(self, db, state):
        actual = self._entries(db)
        if encode(actual) != encode(state['entries']):
            raise Unavailable('recipient rows disagree with the signed record')
        manifest = {k: self._decrypt(['due', k], raw)
                    for k, raw in db.execute('SELECT id,due FROM witness.manifest')}
        if encode(manifest) != encode(state['manifest']):
            raise Unavailable('the separate commitment list is incomplete')

    def _entries(self, db):
        return [self._decrypt(['entry', k, seq], val) for k, seq, val in
                db.execute('SELECT id,seq,content FROM shelf ORDER BY rowid')]

    def _read_split(self, db, token, pair):
        require(type(pair) is list and len(pair) == 2 and all(integer(i,0,2) for i in pair)
                and pair[0] != pair[1], 'two different custodians required')
        shares = []
        for i in pair:
            row = db.execute('SELECT part FROM '+ALIASES[i]+'.pieces WHERE token=?',
                             (token,)).fetchone()
            if not row:
                raise Invalid('unavailable statement')
            shares.append((i, parse(row[0])))
        signed = join_statement(token, *shares)
        if (not verifies(signed, self.pins['services'][0], 'custody')
                or signed['body'].get('book') != self.book
                or signed['body'].get('token') != token):
            raise Unavailable('unverified statement')
        return signed['body']['statement']

    def _append(self, db, state, previous, event, entries, statements):
        seq = state['seq']
        for k, item in state['manifest'].items():
            if item['seq']!=seq:
                continue
            db.execute('INSERT INTO witness.manifest VALUES(?,?)',
                       (k, self._encrypt(['due', k], item)))
        for row in entries:
            db.execute('INSERT INTO shelf VALUES(?,?,?)',
                       (row['id'], seq, self._encrypt(['entry', row['id'], seq], row)))
        for token, statement in statements:
            package = self._keys[0].sign('custody', {'book': self.book, 'token':token, 'statement':statement})
            for alias, share in zip(ALIASES, split_statement(package, token), strict=True):
                db.execute(f'INSERT INTO {alias}.pieces VALUES(?,?)', (token, encode(share)))
        self._check_tables(db, state)
        return self._seal(db,state,previous,event)

    def _seal(self,db,state,previous,event,finish=False):
        # The tentative and finished proofs belong to the same uncommitted
        # transaction. No version of an existing committed receipt is edited.
        seq=state['seq']
        encrypted = self._encrypt(['event', seq], event)
        if finish:
            if db.execute('UPDATE journal SET fact=? WHERE seq=?',(encrypted,seq)).rowcount!=1:
                raise Unavailable('lost provisional event')
        else:
            db.execute('INSERT INTO journal VALUES(?,?)', (seq, encrypted))
        image = digest(state)
        # Only this private root is replicated. There is no posting to an outside chain.
        leaf = hashlib.sha256(encrypted).hexdigest()
        pad = [os.urandom(32).hex() for _ in range(3)]
        head = {'book': self.book, 'seq': seq, 'previous': previous, 'image': image,
                'pad': pad, 'batch': root_of([leaf, *pad]), 'custody':self._pieces(db)}
        for k, alias in zip(self._keys, ALIASES, strict=True):
            proof=encode(k.sign('checkpoint',head))
            if finish:
                if db.execute(f'UPDATE {alias}.heads SET proof=? WHERE seq=?',(proof,seq)).rowcount!=1:
                    raise Unavailable('lost provisional checkpoint')
            else:
                db.execute(f'INSERT INTO {alias}.heads VALUES(?,?)',(seq,proof))
        db.execute('INSERT OR REPLACE INTO image VALUES(1,?)', (self._encrypt('image', state),))
        return digest(head)

    def _validate_chain(self, db, upto):
        last = ZERO
        joined = ('SELECT j.seq, j.fact, a.proof, b.proof, c.proof FROM journal j '
                  'JOIN main.heads a USING(seq) JOIN personal.heads b USING(seq) '
                  'JOIN witness.heads c USING(seq) ORDER BY seq')
        count = 0
        for seq, raw, *packets in db.execute(joined):
            if seq != count:
                raise Unavailable('history gap')
            finger = hashlib.sha256(raw + b''.join(hashlib.sha256(p).digest() for p in packets)).digest()
            cache = getattr(self, '_validated', {})
            if seq in cache and cache[seq][:2] == (finger, last):
                last = cache[seq][2]
            else:
                head = self._checkpoint(db, seq)
                leaf = hashlib.sha256(raw).hexdigest()
                if head['previous'] != last or head['batch'] != root_of([leaf, *head['pad']]):
                    raise Unavailable('changed history')
                key = digest(head)
                cache[seq] = (finger, last, key)
                self._validated = cache
                last = key
            count += 1
        if count != upto + 1:
            raise Unavailable('missing historical record')
        tip = getattr(self, '_known', None)
        if tip is not None and (tip[0] > upto or self._validated[tip[0]][2] != tip[1]):
            raise Unavailable('this open session has seen a later or different state')
        self._known = (upto, last)

    def declare(self, terms):
        """Sign coverage only for this new local receiving collection."""
        from .terms import check_terms
        from .enrollment import declaration
        t=parse(encode(terms))
        check_terms(t)
        return self._keys[0].sign('declaration',declaration(self.book,t))

    def _normalize(self, s, packet, received=None):
        # The public desk sees the knock. The register retains no key, contact, signature
        # or stable key reference. The one actor credential is a standing class key.
        from .kernel import admitted_knock
        raw = encode(packet)
        require(len(raw) <= MAX_BYTES, 'request too large')
        stable = parse(raw)
        if not valid_packet(stable, self.book):
            return {'invalid': digest(stable)}
        if stable['body']['op'] == 'knock':
            # The gate gives the register a one-occasion receipt, with no original
            # signed time, speaker, packet digest or input credential.
            ref=digest(self._keys[0].sign('class-arrival',{'book':self.book,'value':digest(stable)}))
            return self._keys[0].sign('arrival', {**admitted_knock(s,stable,ref,received or wall()),
                                                  'occasion':nonce()})
        return stable

    def _one(self, db, s, parent, packet, received=None, *, observation=None, admitted=None):
        from .kernel import decide
        accepted = admitted if admitted is not None else self._normalize(s,packet,received)
        clocks = observation if observation is not None else sample()
        if received is None:
            received = clocks[0]
        start = len(s['entries'])
        from . import window
        limits=window.prior(s,accepted)
        s, result, claims = decide(s, accepted, received, clocks,
                                   lambda k, pair: self._read_split(db, k, pair))
        self._personal_receipt(accepted,result)
        receipt = self._keys[0].sign('receipt', result)
        event = {'act': accepted, 'arrival': received, 'clocks': clocks, 'receipt': receipt}
        pointer = self._append(db, s, parent, event, s['entries'][start:], claims)
        if result['status']=='ok' and accepted['body']['op'] in ('commit','deliver'):
            reading=self._confirm_window(s,accepted['body'],clocks,limits)
            window.attach(s,result,reading)
            event['receipt']=receipt=self._keys[0].sign('receipt',result)
            pointer=self._seal(db,s,parent,event,finish=True)
            # Save the latest comparison on success as well as failure.
            # There is no subsequent clock claim for the hardware commit.
            final=window.final_check(s,reading,sample())
            window.attach(s,result,final)
            event['receipt']=receipt=self._keys[0].sign('receipt',result)
            pointer=self._seal(db,s,parent,event,finish=True)
        return s, pointer, receipt

    def _personal_receipt(self,packet,result):
        if result['result'].get('ownCopy',{}).get('chosen'):
            from .protection import personal_body
            body=personal_body(packet,result)
            if body is not None:
                result['result']['personalReceipt']=self._keys[0].sign('personal-copy',body)

    def _confirm_window(self,state,body,clocks,limits):
        from . import window
        return window.check(state,clocks,sample(),window.bounds(state,body,limits))


    def _attempt(self,db,s,parent,packet,arrival):
        # Keep the original admission transaction. A savepoint can discard
        # the proposed work without discarding the desk's final observation.
        db.execute('SAVEPOINT admission')
        try:
            state,head,receipt=self._one(db,s,parent,packet,arrival)
        except WindowLost as loss:
            db.execute('ROLLBACK TO admission')
            db.execute('RELEASE admission')
            row=db.execute('SELECT body FROM image WHERE singleton=1').fetchone()
            state=self._decrypt('image',row[0])
            if digest(state)!=self._checkpoint(db,state['seq'])['image']:
                raise Unavailable('no prior committed state')
            token=self._keys[2].act(self.book,'entry-aborted',dict(request=digest(packet),
                began=loss.start,staged=loss.staged,observed=loss.end,limit=loss.limit,step=packet['body']['op'],
                presentation=packet))
            state,head,receipt=self._one(db,state,parent,token,observation=loss.end)
            if receipt['body']['status']!='ok':
                raise Unavailable('the receiver could not record the interrupted crossing')
            return state,head,None,loss
        db.execute('RELEASE admission')
        return state,head,receipt,None


    def _check_entrance(self):
        # A cached unlock cannot keep authorizing work after a fresh sender
        # has lost the information needed to find the same public entrance.
        if encode(parse(private_read(self.folder/'pins.json'))) != encode(self.pins):
            raise Unavailable('public entrance differs from the open desk')

    def _queue(self, paths):
        index = private_dir(self.folder/'waiting')
        markers = set(os.listdir(index))
        leftover = [d/name for d in paths for name in os.listdir(d) if name not in markers]
        if leftover:
            # A crash can leave an already recorded copy behind. The exact
            # journaled act is required before it can be treated as spent.
            # Never infer a missing arrival time from a file modification.
            with self._connection() as db:
                state,_ = self._latest(db)
                for file in leftover:
                    item=parse(private_read(file))
                    if (digest(item)!=file.name or not valid_packet(item,self.book)
                          or item['body']['op'] not in PRIORITY or
                          state['spent'].get(digest([item['by'],item['body']['id']]))!=file.name):
                        raise Unavailable('protective copy without confirmed arrival')
            for file in leftover:
                file.unlink()
                sync_dir(file.parent)
        pending = []
        for name in markers:
            record = parse(private_read(index/name))
            if (not fields(record, 'at id') or record['id'] != name or len(name) != 64
                    or not integer(record['at'],1)):
                raise Unavailable('unconfirmed delivery marker')
            copies = [d/name for d in paths if (d/name).exists()]
            if not copies:
                raise Unavailable('a protective delivery is outstanding')
            values = [parse(private_read(f)) for f in copies]
            if any(digest(v) != name or not valid_packet(v, self.book)
                   or v['body']['op'] not in PRIORITY for v in values):
                raise Unavailable('unconfirmed protective act')
            pending.append((record['at'], name, values[0]))
        return sorted(pending, key=lambda a:(a[0],a[1]))

    def _received(self,db,separate=None):
        s,parent=self._latest(db)
        row=s['batchDue']
        if row:
            p=self._keys[2].act(self.book,'confirm-copies',{'act':row['act'],'seq':row['seq'],
                  'signalFiled':separate.get('localSignal') if separate else None})
            s,parent,answer=self._one(db,s,parent,p)
            if answer['body']['status']!='ok' or s['batchDue']:
                raise Unavailable('cannot confirm prior recording')
            s=parse(encode(s),STORED_BYTES)
        return s,parent

    def _publish(self,s,pointer,separate=None):
        # Only called after the first transaction has actually committed.
        self._known=(s['seq'],pointer)
        self._retain(s['seq'],pointer)
        if s['batchDue']:
            with self._connection() as db:
                s,pointer=self._received(db,separate)
            self._known=(s['seq'],pointer)
            self._retain(s['seq'],pointer)
        if s['terms']:
            from . import door
            door.enroll(self,s)
            from .signals import install
            try:
                install(self.folder,s,self._keys[2])
            except (Invalid,Unavailable,OSError):
                # The ordinary record stays live even if another local slot fails.
                # Any missing signal is reported separately on the next lodging.
                pass

    def confirmation(self,request_digest):
        """Local timing evidence for a specific act, previously reconciled."""
        with ordered(self.folder), self._connection() as db:
            s,_=self._latest(db)
            proof=s['confirmations'].get(request_digest)
            if proof:
                return self._keys[2].sign('local-confirmation',{'book':self.book,**proof})
            return None

    def _flush(self, paths):
        # Every marker remains until its receiving transaction has committed.
        # If interrupted after commit, the next pass sees the same spent nonce.
        for at, name, p in self._queue(paths):
            from .signals import launch
            separate=launch(self.folder,self.pins,p)
            with self._connection() as db:
                s, parent = self._received(db)
                key = digest([p['by'],p['body']['id']])
                if s['spent'].get(key) != name:
                    s,parent,_=self._one(db, s, parent, p, at)
            self._publish(s,parent,separate)
            (self.folder/'waiting'/name).unlink()
            sync_dir(self.folder/'waiting')
            for route in paths:
                (route/name).unlink(missing_ok=True)

    def lodge_knock(self,packet):
        """A separate signed receipt is available immediately, before processing."""
        from .door import file_at_door
        return file_at_door(self,parse(encode(packet)))[0]

    def _hear(self):
        from . import door
        pending=door.snapshot(self)
        if not pending:
            return
        with self._connection() as db:
            s,parent=self._received(db)
            if not s['activation']:
                raise Unavailable('admission belongs to a different election')
            for name in pending:
                item=door.read(self,name,s['activation']['proposal'])
                accepted=item['act']
                slot=digest([None,accepted['body']['id']])
                if s['spent'].get(slot)!=digest(accepted):
                    s,parent,_=self._one(db,s,parent,None,item['arrival'],admitted=accepted)
                    s=parse(encode(s),STORED_BYTES)
        self._publish(s,parent)
        door.retire(self,pending)

    def submit(self, packet):
        from .signals import launch
        from . import door
        packet=parse(encode(packet))
        valid=valid_packet(packet,self.book)
        separate=launch(self.folder,self.pins,packet) if valid else None
        knock=valid and packet['body']['op']=='knock'
        if knock and (self.folder/'arrivals'/'eligibility').exists():
            # The knock is safely lodged before this path takes the work lock.
            # A concurrent receiver may have heard it already.
            _,ref=door.file_at_door(self,packet)
            with ordered(self.folder):
                self._hear()
            answer=self.receipt(ref)
            if not answer:
                raise Unavailable('arrival lodged, processing unconfirmed')
            return answer
        with ordered(self.folder):
            arrival=wall() if knock else None
            if not knock:
                self._check_entrance()
            self._hear()
            if not knock:
                channels=self._channels()
                if not channels:
                    raise Unavailable('hearing paths absent. No positive action')
                self._flush(channels)
                if valid and packet['body']['op'] in ('alert-omission','challenge-group','dispute'):
                    separate=launch(self.folder,self.pins,packet)
            op=packet['body']['op'] if valid else ''
            while True:
                try:
                    # The door is free throughout the examination. If it
                    # yields a finding, the final empty-queue observation and
                    # SQLite commit occupy one place in the arrival order.
                    with contextlib.ExitStack() as gate, self._connection() as db:
                        s,parent=self._received(db)
                        if op in ('commit','deliver'):
                            s,pointer,receipt,loss=self._attempt(db,s,parent,packet,arrival)
                        else:
                            s,pointer,receipt=self._one(db,s,parent,packet,arrival)
                            loss=None
                        if (op in ('check-answer','conclude-check','apply-finding')
                                and receipt['body']['status']=='ok'):
                            folder=private_dir(self.folder/'arrivals')
                            gate.enter_context(ordered(folder))
                            if os.listdir(private_dir(folder/'pending')):
                                # Only the tentative determination rolls back.
                                raise ArrivalInFlight
                    break
                except ArrivalInFlight:
                    self._hear()
            self._publish(s,pointer,separate)
            if loss is not None:
                raise loss
            return receipt


    def reconcile(self):
        """Drain only prior protective deposits. No automatic positive effect."""
        with ordered(self.folder):
            self._hear()
            self._flush(self._channels())
            with self._connection() as db:
                s,parent=self._received(db)
                if s['terms']:
                    p=self._keys[2].act(self.book,'settle-due',{})
                    s,parent,_=self._one(db,s,parent,p)
            self._publish(s,parent)

    def attend(self,through):
        """Stay in the foreground for the due work observed in this session.

        The explicit session end limits the caller's wait. It cannot extend an
        expiry or create any authority. Each pass processes existing obligations
        only. A newly deposited protective act gets priority on the next entry
        even if there is no foreground session.
        """
        from .kernel import deadlines
        require(integer(through,1),'supply a foreground limit in UTC milliseconds')
        started=time.monotonic_ns()//1_000_000
        finish=started+max(0,through-wall())
        passes=0
        while True:
            with deadlines() as reads:
                self.reconcile()
            passes+=1
            now=time.monotonic_ns()//1_000_000
            remaining=finish-now
            next_window=[end-point+(1 if side=='before' else 0)
                         for _,side,end,point,ok,within in reads
                         if ok and point<end and (side=='after' or within)]
            if remaining<=0 or not next_window or min(next_window)>remaining:
                break
            time.sleep(min(next_window)/1000)
        return {'passes':passes,'through':wall(),'scope':'foreground settlement of recorded duties',
                'authority':False,'continuing':False}

    def receipt(self, request_digest):
        """Operator recovery of a lost reply by exact request digest. Never retries."""
        with ordered(self.folder), self._connection() as db:
            self._latest(db)
            for i, raw in db.execute('SELECT seq,fact FROM journal WHERE seq>0 ORDER BY seq'):
                answer = self._decrypt(['event', i], raw)['receipt']
                if answer['body']['request'] == request_digest:
                    return answer
        return None

    def audit(self):
        """Owner-only replay. A comparison never releases work."""
        from .kernel import initial
        from .window import replay
        with ordered(self.folder), self._connection() as db:
            now, head = self._latest(db)
            state = initial(self.pins)
            for i, raw in db.execute('SELECT seq,fact FROM journal ORDER BY seq'):
                fact = self._decrypt(['event', i], raw)
                if not i:
                    if fact != {'bootstrap': self.pins}:
                        raise Unavailable('unrecognized starting point')
                else:
                    packet = fact['act']
                    if not (valid_packet(packet, self.book) or fields(packet,'invalid') or
                            verifies(packet, self.pins['services'][0], 'arrival')):
                        raise Unavailable('invalid historical act')
                    state, result, claims = replay(state,fact,lambda k,pair:self._read_split(db,k,pair))
                    self._personal_receipt(packet,result)
                    if (not receipt_ok(fact['receipt'], self.pins['services'][0], self.book)
                            or encode(fact['receipt']['body']) != encode(result)):
                        raise Unavailable('receiving receipt differs on replay')
                    for token, value in claims:
                        for pair in ([0,1],[0,2],[1,2]):
                            if encode(self._read_split(db,token,pair)) != encode(value):
                                raise Unavailable('custody statement mismatch')
                if digest(state) != self._checkpoint(db, i)['image']:
                    raise Unavailable(f'state differs on replay at {i}')
                # A committed JSON value has no shared mutable references. Replay
                # through the same value boundary before applying the next event.
                state = parse(encode(state),STORED_BYTES)
            if encode(now) != encode(state):
                raise Unavailable('last state differs from replay')
            return {'book':self.book, 'seq':state['seq'], 'head':head,
                    'localEntries':len(self._entries(db)), 'promised':len(state['manifest']),
                    'inbox':len(set(os.listdir(private_dir(self.folder/'waiting'))).union(
                        *(os.listdir(d) for d in self._channels()))), 'localReplay':'matched',
                    'confirmationOutstanding':bool(state['batchDue']),
                    'assumption':LOCAL}


    def outstanding(self):
        """Private incident reading only. No repair, grant or current zero claim."""
        with ordered(self.folder),self._connection() as db:
            raw=db.execute('SELECT body FROM image WHERE singleton=1').fetchone()
            if not raw:
                raise Unavailable('no established interval')
            s=self._decrypt('image',raw[0])
            hi=s['seq']
            if s['pins']!=self.pins or digest(s)!=self._checkpoint(db,hi)['image']:
                raise Unavailable('no established account')
            self._validate_chain(db,hi)
            self._floor(db,hi)
            debt=[]
            for ref,claim in s['manifest'].items():
                announced=db.execute('SELECT due FROM witness.manifest WHERE id=?',(ref,)).fetchone()
                stored=db.execute('SELECT seq,content FROM shelf WHERE id=?',(ref,)).fetchone()
                reason=None
                try:
                    if not announced or self._decrypt(['due',ref],announced[0])!=claim:
                        reason='the separate commitment copy is missing or inconsistent'
                    elif not stored:
                        reason='no closing evidence available here'
                    elif (ref not in s['done'] or self._decrypt(['entry',ref,stored[0]],stored[1])
                          !=s['entries'][s['done'][ref]]):
                        reason='the evidence conflicts'
                except (Invalid,Unavailable):
                    reason='unreadable evidence'
                if not reason and any(r['row']==ref and r['ask']==claim.get('ask')
                                      for r in s.get('differentRecords',{}).values()):
                    reason='conflicting signed destination evidence'
                if reason:
                    debt.append({'row':ref,'committed':claim['at'],'status':'unresolved','why':reason})
            return self._keys[0].sign('evidence-inventory',{'book':self.book,'through':hi,'asOf':wall(),
                       'scope':'Incident inventory only. This is not a live feed or clearance.',
                       'visibleCommitments':len(s['manifest']),'unresolved':debt,'authority':False})

    def response(self,packet):
        """The narrow signed reply for a caller. Raw service receipts stay with the owner."""
        packet=parse(encode(packet))
        receipt=self.submit(packet)
        body=receipt['body']
        op=packet.get('body',{}).get('op') if type(packet) is dict and type(packet.get('body')) is dict else ''
        # A client cannot infer another action or its effect by subtracting private journal positions.
        view={'book':self.book,'request':body['request'],'status':body['status'],
              'reason':body['reason'],'result':body['result']}
        if op=='knock':
            view['request']=digest(packet)
        if op=='correct-finding':
            view.update(request=digest(packet),status='received',reason='presentation only',result={'permission':False})
        if op in ('no','stop') and body['status']=='ok':
            view.update(reason='local no recorded')
            verified=self.confirmation(body['request'])
            if verified:
                view['result']={**view['result'],'confirmation':verified['body']['wording']}
        if op in ('dispute','challenge-group','alert-omission') and body['status']=='ok':
            proof=self.confirmation(body['request'])
            view['result']={**view['result'],'separateSignal':proof['body'].get('signalFiled') if proof else None}
        if op=='commit' and body['status']!='ok':
            # No reservation is attested by this reply. A matching earlier
            # packet can already have succeeded, or the offer can still be open.
            # Only the ordinary dated bulletin reports the work's outcome.
            view.update(status='held',reason='no reservation confirmed by this reply',
                        result={'next':'Use show-work for the dated outcome.'})
        if op in ('escalate-request','offer-amends') and body['status']!='ok':
            view.update(status='held',reason='work not taken up',result={'next':'nothing more to do'})
        if op=='wait' and valid_packet(packet,self.book):
            view.update(status='received',reason='relay receipt only',result={'permission':False})
        if op=='commit' and body['status']=='ok':
            view['result']={k:v for k,v in body['result'].items() if k in
                ('commitment','at','recall','effect','rows')}
        if op in ('escalate-request','receive-pressure') and valid_packet(packet,self.book):
            view.update(status='received',reason='presentation only',result={'permission':False})
        if op=='receive-amends' and body['status']=='ok':
            view.update(reason='row closed',result={'row':body['result']['row'],'closed':True})
        if op in ('show-work','schedule','ask','invite-again'):
            view['result']={k:v for k,v in view['result'].items()
                            if k in ('ask','state','asOf','next','occurrence','schedule','price','membership',
                                     'ticket','cost','dates')}
        from .faces import narrow
        return self._keys[0].sign('caller-reply',narrow(op,view,body))
