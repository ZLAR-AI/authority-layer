"""Closed value grammar, Ed25519 statements and encrypted local files."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

DOMAIN = b'ZLAR/authority/local/v1\x00'
MAX_BYTES = 1024 * 1024
MAX_INT = (1 << 53) - 1


class Invalid(ValueError):
    """Malformed untrusted input. No positive standing."""


class Unavailable(RuntimeError):
    """No current local disposition can be established."""


def require(ok, reason='invalid'):
    if not ok:
        raise Invalid(reason)


def integer(x, low=0, high=MAX_INT):
    return type(x) is int and low <= x <= high


def identifier(x):
    return type(x) is str and bool(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_:.@-]{0,119}', x))


def word(x, limit=4096):
    return type(x) is str and len(x) <= limit and bool(x.strip()) and all(
        (ch.isprintable() or ch in '\n\t') for ch in x)


def fields(obj, names):
    return type(obj) is dict and set(obj) == set(names.split())


def unique(values, minimum=0, maximum=128, test=identifier):
    return (type(values) is list and minimum <= len(values) <= maximum
            and all(test(x) for x in values) and len(set(values)) == len(values))


def check_json(x, depth=0):
    require(depth < 42, 'excessive nesting')
    if type(x) is dict:
        for k, v in x.items():
            require(type(k) is str and k and len(k) < 400, 'bad object key')
            check_json(v, depth + 1)
    elif type(x) is list:
        for v in x:
            check_json(v, depth + 1)
    else:
        require(x is None or type(x) in (str, bool) or integer(x, -MAX_INT), 'bad scalar')


def encode(obj):
    check_json(obj)
    try:
        return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True,
                          allow_nan=False).encode('utf-8')
    except (UnicodeError, RecursionError, ValueError) as e:
        raise Invalid('invalid text') from e


def _object(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), 'ambiguous object')
    return d


def parse(data, limit=MAX_BYTES):
    require(type(data) in (bytes, str) and len(data) <= limit, 'input size')
    try:
        result = json.loads(data, object_pairs_hook=_object)
        require(len(encode(result)) <= limit, 'encoded size')
        return result
    except (RecursionError, UnicodeError, ValueError) as e:
        raise Invalid('invalid JSON input') from e


def digest(x):
    return hashlib.sha256(encode(x)).hexdigest()


def nonce():
    return uuid.uuid4().hex


def wall():
    return time.time_ns() // 1_000_000


def b64(x):
    return base64.urlsafe_b64encode(x).decode('ascii').rstrip('=')


def un64(x, size=None):
    require(type(x) is str, 'bad encoding')
    try:
        v = base64.b64decode(x + '=' * (-len(x) % 4), altchars=b'-_', validate=True)
    except (UnicodeError, ValueError) as e:
        raise Invalid('bad encoding') from e
    require(b64(v) == x and (size is None or len(v) == size), 'bad encoded length')
    return v


def public(x):
    try:
        return len(un64(x, 32)) == 32
    except Invalid:
        return False


def private_dir(path, create=False):
    p = Path(path).absolute()
    if create:
        p.mkdir(mode=0o700)
    if p.resolve() != p:
        raise Unavailable('symlink in private path')
    st = p.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise Unavailable('a private, owner-only folder is required')
    return p


def checked(path):
    p = Path(path)
    private_dir(p.parent)
    st = p.lstat()
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077
            or st.st_uid != os.getuid()):
        raise Unavailable('expected a private regular file')
    return p


def private_read(path, limit=MAX_BYTES):
    p = checked(path)
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as f:
        b = f.read(limit + 1)
    require(len(b) <= limit, 'file size')
    return b


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, content):
    p = Path(path)
    private_dir(p.parent)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    sync_dir(p.parent)


def pass_bytes(password):
    require(type(password) is bytes and 12 <= len(password) <= 1023, 'passphrase length')
    return password


def _message(purpose, body):
    require(identifier(purpose), 'signature purpose')
    return DOMAIN + encode([purpose, body])


@dataclass(frozen=True, repr=False)
class Key:
    _private: Ed25519PrivateKey

    def __post_init__(self):
        require(isinstance(self._private, Ed25519PrivateKey), 'Ed25519 required')

    @classmethod
    def new(cls):
        return cls(Ed25519PrivateKey.generate())

    @property
    def pub(self):
        return b64(self._private.public_key().public_bytes_raw())

    def sign(self, purpose, body):
        raw = _message(purpose, body)
        return {'by': self.pub, 'kind': purpose, 'body': json.loads(encode(body)),
                'signature': b64(self._private.sign(raw))}

    def act(self, book, op, data):
        return self.sign('act', {'book': book, 'op': op, 'id': nonce(), 'at': wall(), 'data': data})

    def save(self, path, password):
        pem = self._private.private_bytes(serialization.Encoding.PEM,
                                        serialization.PrivateFormat.PKCS8,
                                        serialization.BestAvailableEncryption(pass_bytes(password)))
        write_new(path, pem)

    @classmethod
    def load(cls, path, password):
        return cls(serialization.load_pem_private_key(private_read(path), password=pass_bytes(password)))


def verifies(packet, key, purpose, body=None):
    try:
        if not (fields(packet, 'by kind body signature') and packet['kind'] == purpose
                and packet['by'] == key and type(packet['body']) is dict):
            return False
        if body is not None and encode(body) != encode(packet['body']):
            return False
        Ed25519PublicKey.from_public_bytes(un64(key, 32)).verify(
            un64(packet['signature'], 64), _message(purpose, packet['body']))
        return True
    except (InvalidSignature, ValueError, TypeError, RecursionError):
        return False


def seal(key, data, context):
    iv = os.urandom(12)
    return iv + AESGCM(key).encrypt(iv, data, DOMAIN + encode(context))


def unseal(key, data, context):
    try:
        return AESGCM(key).decrypt(data[:12], data[12:], DOMAIN + encode(context))
    except (InvalidTag, ValueError) as e:
        raise Unavailable('unreadable sealed record') from e


def _kdf(password, salt):
    return Scrypt(salt=salt, length=32, n=32768, r=8, p=1).derive(pass_bytes(password))


def vault_save(path, password, data, purpose):
    salt = os.urandom(16)
    write_new(path, salt + seal(_kdf(password, salt), encode(data), purpose))


def vault_open(path, password, purpose):
    v = private_read(path, 16 * MAX_BYTES)
    return parse(unseal(_kdf(password, v[:16]), v[16:], purpose), 16 * MAX_BYTES)
