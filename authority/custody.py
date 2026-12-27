"""Owner-side preservation outside the operating book.

The keeper has a fixed-size ciphertext and a fingerprint for prove(). The
person retains the signed ticket separately. The other functions run at the
person's desk with the person's key and a local register open for reading.
Nothing here submits an act. From the register the file takes only previously
issued personal receipts. It excludes executable packets and full desk replies.
The receipt records what the desk accepted at its signed time. Its continued
presence says nothing about whether the act still applies. Only the current
register can answer that question.

Logical removal covers this file alone. A prior copy, a retained ticket, a
host observer or an application that kept a returned value is outside it.
"""
import fcntl
import hashlib
import os
from contextlib import contextmanager
from pathlib import Path

from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .codec import (DOMAIN, Invalid, Key, Unavailable, checked, digest, encode,
                    fields, identifier, nonce, parse, private_dir, private_read,
                    require, seal, sync_dir, unique, unseal, verifies, word, write_new)
from .practice import ending
from .record import Register, receipt_ok


_SIZE = 256 * 1024
_SALT = 32
_LENGTH = _SALT + _SIZE + 12 + 16
_BOUNDARY = 'Custody only. Keep intact, prove integrity or return the whole to the owner.'
_RECEIPT = 'historical-receipt'
_PRIVATE = ('rehearsal', 'draft', 'superseded')


def _fingerprint(blob):
    return hashlib.sha256(blob).hexdigest()


def prove(path, fingerprint):
    """Check the opaque copy against the fingerprint supplied at deposit."""
    try:
        blob = private_read(path, _LENGTH)
        return type(fingerprint) is str and len(blob) == _LENGTH and _fingerprint(blob) == fingerprint
    except (OSError, Invalid, Unavailable):
        return False


def _location(path, desk, owner):
    require(isinstance(desk, Register) and isinstance(owner, Key), _BOUNDARY)
    p = Path(path).absolute()
    private_dir(p.parent)
    require(desk.folder not in p.parents, 'keep personal property outside the register')
    return p


def _scope(desk, owner):
    return dict(book=desk.book, pins=digest(desk.pins), owner=owner.pub)


def _file_key(owner, salt, scope):
    # The public signature and the register's unlock are both insufficient.
    return HKDF(algorithm=SHA256(), length=32, salt=salt,
                info=DOMAIN + encode(['private-custody-v1', scope])).derive(
                    owner._private.private_bytes_raw())


def _issued(receipt, desk, owner):
    issuer = desk.pins['services'][0]
    require(verifies(receipt, issuer, 'personal-copy'), 'an issued personal receipt is required')
    b = receipt['body']
    require(fields(b, 'book request at op key result') and b['book'] == desk.book
            and b['key'] == owner.pub and identifier(b['request']), _BOUNDARY)
    recorded = desk.receipt(b['request'])
    require(receipt_ok(recorded, issuer, desk.book) and recorded['body']['status'] == 'ok'
            and recorded['body']['result'].get('personalReceipt') == receipt,
            'personal receipt absent from this book')


def _matter(item, desk, owner):
    # The crossing must be established separately for each item. A status
    # supplied by the caller is never evidence of a recorded decision.
    if fields(item, 'by kind body signature'):
        _issued(item, desk, owner)
        return _RECEIPT, item
    require(fields(item, 'status value'), 'personal item required')
    status, value = item['status'], item['value']
    if status == 'rehearsal':
        require(type(value) is list and 0 < len(value) <= 128, 'practice endings required')
        for answer in value:
            require(fields(answer, 'exercise answer operatingAuthority agent')
                    and encode(answer) == encode(ending(answer['answer'])), 'private exercise only')
    else:
        require(status in ('draft', 'superseded') and word(value), 'unsent text only')
    return status, value


def _confirmed(desk, checkpoint):
    if not desk.compare(checkpoint):
        raise Unavailable('this copy needs its original confirmed history')


def _store(desk, owner, checkpoint, rows):
    scope = _scope(desk, owner)
    manifest = owner.sign('private-inventory', dict(**scope, checkpoint=checkpoint,
                                                   ordered=[digest(x) for x in rows]))
    raw = encode(dict(manifest=manifest, items=rows))
    require(len(raw) <= _SIZE, 'personal file capacity exceeded')
    salt = os.urandom(_SALT)
    blob = salt + seal(_file_key(owner, salt, scope), raw.ljust(_SIZE), scope)
    ticket = owner.sign('private-deposit', dict(**scope, sealed=_fingerprint(blob)))
    return blob, ticket


def preserve(path, desk, owner, items):
    """Include at least one personal receipt. Take plain Practice endings or unsent text."""
    p = _location(path, desk, owner)
    require(type(items) is list and 0 < len(items) <= 128, 'choose personal items')
    scope = _scope(desk, owner)
    rows = []
    receipts = set()
    for item in parse(encode(items), _SIZE):
        status, value = _matter(item, desk, owner)
        if status == _RECEIPT:
            request = value['body']['request']
            require(request not in receipts, 'repeated receipt')
            receipts.add(request)
        rows.append(owner.sign('private-item', dict(**scope, id=nonce(), status=status, value=value)))
    require(receipts, 'include your own receipt from this book')
    replay = desk.audit()
    checkpoint = parse(private_read(desk.folder / 'retained'))
    _confirmed(desk, checkpoint)
    require(checkpoint['body']['seq'] == replay['seq'] and checkpoint['body']['head'] == replay['head'],
            'the book changed during preservation')
    blob, ticket = _store(desk, owner, checkpoint, rows)
    write_new(p, blob)
    require(prove(p, ticket['body']['sealed']), 'deposit incomplete')
    return ticket


def _read(blob, desk, owner):
    scope = _scope(desk, owner)
    salt = blob[:_SALT]
    scratch = bytearray(unseal(_file_key(owner, salt, scope), blob[_SALT:], scope))
    try:
        contents = parse(scratch.decode('utf-8'), _SIZE)
        require(fields(contents, 'manifest items'), 'incomplete personal file')
        manifest, rows = contents['manifest'], contents['items']
        require(type(rows) is list and 0 < len(rows) <= 128
                and verifies(manifest, owner.pub, 'private-inventory'), 'unverified inventory')
        checkpoint = manifest['body'].get('checkpoint')
        # Compare the entire ordered list for integrity. There is no delta view.
        require(manifest['body'] == dict(**scope, checkpoint=checkpoint,
                                         ordered=[digest(x) for x in rows]), 'inconsistent inventory')
        desk.audit()
        _confirmed(desk, checkpoint)
        ids = set()
        for row in rows:
            require(verifies(row, owner.pub, 'private-item'), 'unverified personal item')
            b = row['body']
            require(fields(b, 'book pins owner id status value')
                    and all(b[k] == v for k, v in scope.items())
                    and identifier(b['id']) and b['id'] not in ids, 'unverified personal item')
            ids.add(b['id'])
            # An older signed inventory called a recorded receipt "live".
            # Check the original inventory before interpreting that label.
            status = _RECEIPT if b['status'] == 'live' else b['status']
            matter = b['value'] if status == _RECEIPT else dict(status=status, value=b['value'])
            require(_matter(matter, desk, owner)[0] == status, 'inconsistent crossing')
        return checkpoint, rows
    finally:
        # This check covers only this mutable staging buffer. Python, the
        # crypto library and the caller can each retain other representations.
        scratch[:] = bytes(len(scratch))
        require(not any(scratch), 'working buffer remains')


@contextmanager
def _opened(path, desk, owner, ticket):
    p = _location(path, desk, owner)
    ticket = parse(encode(ticket))
    require(verifies(ticket, owner.pub, 'private-deposit'), _BOUNDARY)
    expected = ticket['body'].get('sealed')
    require(ticket['body'] == dict(**_scope(desk, owner), sealed=expected), _BOUNDARY)
    with os.fdopen(os.open(checked(p), os.O_RDONLY | os.O_NOFOLLOW), 'rb') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        blob = f.read(_LENGTH + 1)
        require(len(blob) == _LENGTH and _fingerprint(blob) == expected, 'unconfirmed personal copy')
        checkpoint, rows = _read(blob, desk, owner)
        require(os.path.samestat(os.fstat(f.fileno()), checked(p).lstat()) and prove(p, expected),
                'personal copy changed during return')
        yield p, checkpoint, rows, ticket


def inspect(path, desk, owner, ticket):
    """Return personal items, historical receipts and an owner-held cleanup receipt.

    The desk's original signed receipt, including its date, is never changed.
    For older deposits only the owner's presentation of the label is renewed.
    """
    with _opened(path, desk, owner, ticket) as (_, _, rows, confirmed):
        rows = [owner.sign('private-item', {**row['body'], 'status': _RECEIPT})
                if row['body']['status'] == 'live' else row for row in rows]
        receipt = owner.sign('private-return', dict(book=desk.book, occasion=nonce(),
                             deposit=digest(confirmed), scratchCleared=True, operatingAuthority=False))
        return rows, receipt


def destroy_residue(path, desk, owner, ticket, ids):
    """Replace this deposit atomically. Every recorded receipt must survive."""
    ids = parse(encode(ids))
    require(unique(ids, 1), 'choose distinct personal items')
    selected = frozenset(ids)
    with _opened(path, desk, owner, ticket) as (p, checkpoint, rows, confirmed):
        removable = {r['body']['id'] for r in rows if r['body']['status'] in _PRIVATE}
        require(selected <= removable, 'recorded receipts are permanent or the item is unavailable')
        kept = [r for r in rows if r['body']['id'] not in selected]
        blob, next_ticket = _store(desk, owner, checkpoint, kept)
        staged = p.parent / ('.private-' + nonce())
        write_new(staged, blob)
        try:
            require(prove(staged, next_ticket['body']['sealed']) and prove(p, confirmed['body']['sealed']),
                    'personal copy changed before replacement')
            os.replace(staged, p)
            sync_dir(p.parent)
        finally:
            staged.unlink(missing_ok=True)
        require(prove(p, next_ticket['body']['sealed']), 'replacement incomplete')
        return next_ticket
