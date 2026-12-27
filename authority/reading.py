"""Local reader for a retained account. No live updates."""
from copy import deepcopy

from .client import check_pins, checked_act, checked_reply
from .codec import (Key, MAX_BYTES, digest, encode, fields, identifier, integer,
                    nonce, public, require, vault_open, vault_save, verifies, wall, word)
from .faces import snapshot


# The first selection and every accompanying qualification stay intact.
# A further selection that would cross this size starts the next page.
PAGE_BYTES = 16 * MAX_BYTES


def _marks(value):
    """Keep qualifications beside even a single character of the selected item."""
    if type(value) is list:
        for item in value:
            yield from _marks(item)
    elif type(value) is dict:
        for name, item in value.items():
            if name in ('challenge', 'challenges', 'objections', 'disputes', 'warning',
                        'warnings', 'withdrawn', 'life', 'caution', 'targets') and item:
                yield {name: item}
            else:
                yield from _marks(item)


class Reading:
    """Order consists of [section, index] or [section, index, text field].

    Indices start at zero in the signed reply's order. A whole item uses exact
    canonical JSON. A named string uses its exact characters. ['account', 0]
    reads the entire answer, including the header. Pace counts Unicode code points.
    """

    def __init__(self, pins, request, reply, key):
        check_pins(pins)
        require(type(key) is Key, 'personal key required')
        request, reply = deepcopy(request), deepcopy(reply)
        query = checked_act(pins, request, actor=key.pub)
        operation = request['body']['op']
        require(operation in ('account', 'return-account', 'own-return'), 'personal inquiry or return required')
        answer = checked_reply(pins, reply, request)
        returned = operation == 'own-return'
        require(reply['kind'] == 'caller-reply' and answer.get('status') == 'ok'
                and answer.get('reason') == ('returned' if returned else 'account')
                and type(answer.get('result')) is dict, 'need the successful personal reply')
        result = answer['result']
        if returned:
            require(result.get('declarant') == key.pub and type(result.get('account')) is dict,
                    'your own completed return required')
            account = result['account']
            require(account.get('edition') == digest(request) and 'candidateAnchors' in account
                    and 'directions' not in account, 'different return account')
            sections = account
            self._challenges = account.get('examinations')
        else:
            account = result
            sections = account.get('sections')
            from .account import SECTIONS
            expected = query.get('sections', [k for k in SECTIONS if k != 'directions'])
            require(type(sections) is dict and account.get('reading') == digest(request)
                    and account.get('readOrder') == expected and set(expected) == set(sections),
                    'different account or selection')
            self._challenges = account.get('completenessDisputes')
        # Verify what can be checked offline. An omitted relation can still
        # require the desk's original signed history for comparison.
        head = account.get('head')
        require(type(head) is dict and head.get('by') == pins['services'][0]
                and all(word(head.get(k)) for k in ('duty','limits','intervalBasis','protectedRelations'))
                and all(type(head.get(k)) is list and head[k] and all(word(v) for v in head[k])
                        for k in ('sources','gaps'))
                and 'since' in account and integer(account.get('through'),1)
                and head.get('interval') == [account['since'], account['through']]
                and integer(account.get('asOf'),1) and account.get('dated') == snapshot(account['asOf'])
                and word(account.get('coverage')) and type(self._challenges) is list,
                'missing or inconsistent account head')
        if 'candidateAnchors' in sections:
            anchors = sections['candidateAnchors']
            require(type(anchors) is list and all(type(row) is dict and identifier(row.get('state'))
                    and integer(row.get('from')) and type(row.get('because')) is list and row['because']
                    and all(word(reason) for reason in row['because']) for row in anchors),
                    'invalid candidate')
            require(len({row['state'] for row in anchors}) == len(anchors)
                    and anchors == sorted(anchors,key=lambda v:(v['from'],v['state']),
                                          reverse=query.get('order')=='reverse'),
                    'different suggestion order')
        self._sections = sections
        self._owner = key.pub
        self._source = digest(reply)
        self._account = account
        self._records = {}
        self._head = None

    def _own(self, key):
        require(type(key) is Key and key.pub == self._owner, 'personal reading only')

    def _entry(self, selection, *, check_only=False):
        require(type(selection) is list and len(selection) in (2, 3), 'name an entry')
        name, index = selection[:2]
        sections = self._sections
        require(identifier(name) and (name == 'account' or name in sections), 'section unavailable')
        section = self._account if name == 'account' else sections[name]
        entries = section if type(section) is list else [section]
        require(integer(index, 0, len(entries)-1), 'entry unavailable')
        item = entries[index]
        if len(selection) == 3:
            field = selection[2]
            require(identifier(field) and type(item) is dict and type(item.get(field)) is str,
                    'name an exact text field')
            # A header field is not a selection of the sections below it.
            # A field of an actual entry still needs that entry's marks.
            return (item[field] if name == 'account' else item), item[field]
        return item, None if check_only else encode(item).decode()

    def _render(self, choice):
        account = self._account
        left = choice['pace']
        offset = choice['offset']
        parts = []
        size = 0
        # Coverage disputes are about the account. Do not apply a challenge to
        # one statement to every other statement, or repeat the private recheck.
        coverage = []
        for report in self._challenges:
            # A challenge to the maker of a report, for instance, belongs to
            # that report alone. Only coverage follows the account everywhere.
            marks = [m for m in report['targets'] if 'completeness' in m['targets']]
            if marks:
                coverage.append(dict(report=report['report'], scope=report['scope'], targets=marks))
        for index, selection in enumerate(choice['order']):
            if left == 0 or size >= PAGE_BYTES:
                return parts, [index, offset]
            item, text = self._entry(selection)
            words = text[offset:] if left is None else text[offset:offset+left]
            part = dict(copy='EXAMINATION COPY', dated=account['dated'],
                              issuedBy=account['head']['by'], coverage=account['coverage'],
                              accountChallenges=coverage,
                              qualifications=list(_marks(item)), selection=selection,
                              offset=offset, weight=choice['weight'], words=words)
            size += len(encode(part))
            if parts and size > PAGE_BYTES:
                return parts, [index, offset]
            parts.append(part)
            if offset + len(words) < len(text):
                return parts, [index, offset+len(words)]
            if left is not None:
                left -= len(words)
            offset = 0
        return parts, None

    def _direction(self, ref):
        require(identifier(ref) and ref in self._records
                and self._records[ref]['kind'] == 'reading-direction', 'unknown direction')
        return self._records[ref]['body']

    def _record(self, key, purpose, **data):
        signed = key.sign(purpose, dict(account=self._source, prior=self._head,
                                        id=nonce(), at=wall(), **data))
        self._head = digest(signed)
        self._records[self._head] = signed
        return self._head

    def read(self, key, order=None, *, pace=None, weight=None, resume=None, replay=None,
             show_to=None, reader=None):
        """Return a page for this screen. A name grants no access and never carries forward."""
        self._own(key)
        require(sum(v is not None for v in (order, resume, replay)) == 1, 'choose one direction')
        require(show_to is None or word(show_to), 'name your witness')
        require(reader is None or public(reader), 'name the local reader key')
        offset = 0
        if replay is not None:
            require(pace is None and weight is None, 'replay the same portion')
            old = self._direction(replay)
            order, offset, pace, weight = (old[k] for k in ('order', 'offset', 'pace', 'weight'))
        elif resume is not None:
            old = self._direction(resume)
            require(old['next'] is not None, 'no remaining portion')
            start, offset = old['next']
            order = old['order'][start:]
            if weight is None:
                weight = old['weight']
        if weight is None:
            weight = 'ordinary'
        require(word(weight) and (pace is None or integer(pace, 1)), 'invalid pace or weight')
        require(type(order) is list and order and len(encode(order)) <= MAX_BYTES, 'name an order')
        order = deepcopy(order)
        for selection in order:
            self._entry(selection, check_only=True)  # Validate also beyond this pause.
        choice = dict(order=order, offset=offset, pace=pace, weight=weight, resume=resume,
                      replay=replay, showTo=show_to, reader=reader)
        parts, rest = self._render(choice)
        ref = self._record(key, 'reading-direction', **choice, next=rest, expected=digest(parts))
        return dict(direction=ref, paused=rest is not None, portions=deepcopy(parts))

    @staticmethod
    def _screen(parts):
        # Keep every qualification before the words. Quote text as a string
        # so that an embedded line break cannot simulate a second entry.
        lines = []
        for part in parts:
            lines.extend([f"{part['copy']} · {part['dated']}",
                          f"Account issued by {part['issuedBy']}", part['coverage']])
            if part['accountChallenges']:
                lines.append('Report coverage challenges ' + encode(part['accountChallenges']).decode())
            if part['qualifications']:
                lines.append('Entry qualifications ' + encode(part['qualifications']).decode())
            lines.append(f"Selection {encode(part['selection']).decode()} · "
                         f"Offset {part['offset']} · Weight {encode(part['weight']).decode()}")
            lines.append(encode(part['words']).decode())
        return '\n'.join(lines)

    def screen(self, key, ref):
        """Only the selected portions and their marks. No print, file or witness endpoint."""
        self._own(key)
        return self._screen(self._render(self._direction(ref))[0])

    def compare(self, key, ref, proposed, proof=None):
        """Check the exact portions or their text display. Attribute only signed edits.

        A named local reader may sign 'reading-rendering' over direction and
        rendered (the digest of the proposed rendering). No key is appointed.
        """
        self._own(key)
        direction = self._direction(ref)
        parts, _ = self._render(direction)
        expected = self._screen(parts) if type(proposed) is str else parts
        observed = digest(proposed)
        if proof is not None:
            require(direction['reader'] is not None and verifies(
                proof, direction['reader'], 'reading-rendering',
                dict(direction=ref, rendered=observed)), 'unverified rendering')
            if observed != digest(expected):
                self._record(key, 'reading-misstatement', direction=ref, expected=digest(expected),
                             reader=direction['reader'], proof=proof)
        require(observed == digest(expected), 'reading differs from the direction')
        return True

    def later(self, key):
        self._own(key)
        return deepcopy(list(self._records.values()))

    def save(self, key, path, password):
        """A new encrypted personal file. Keep the original signed answer separately."""
        records = self.later(key)
        require(len(encode(records)) + 44 <= 16 * MAX_BYTES, 'direction file too large')
        vault_save(path, password, records, ['private-reading', self._owner, self._source])
        return self._head

    @classmethod
    def restore(cls, pins, request, reply, key, path, password, *, head=None):
        """Use a retained head to detect an older otherwise valid file."""
        room = cls(pins, request, reply, key)
        records = vault_open(path, password, ['private-reading', room._owner, room._source])
        require(type(records) is list, 'invalid reading history')
        for record in records:
            require(type(record) is dict and record.get('kind') in
                    ('reading-direction', 'reading-misstatement')
                    and verifies(record, room._owner, record['kind']), 'invalid reading signature')
            body = record['body']
            require(body.get('account') == room._source and body.get('prior') == room._head,
                    'different reading history')
            if record['kind'] == 'reading-direction':
                parts, rest = room._render(body)
                require(digest(parts) == body['expected'] and rest == body['next'],
                        'cannot reproduce this reading')
            else:
                ref, proof = body['direction'], body['proof']
                old = room._direction(ref)
                originals = (old['expected'], digest(room.screen(key, ref)))
                require(public(old['reader']) and body['reader'] == old['reader']
                        and verifies(proof, old['reader'], 'reading-rendering')
                        and fields(proof['body'], 'direction rendered')
                        and proof['body']['direction'] == ref
                        and body['expected'] in originals and proof['body']['rendered'] not in originals,
                        'invalid account of editing')
            room._head = digest(record)
            room._records[room._head] = record
        require(head is None or head == room._head, 'different retained history')
        return room
