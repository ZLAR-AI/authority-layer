import hashlib
import shutil
from copy import deepcopy

from authority import custody
from authority.codec import (Invalid, Key, Unavailable, digest, encode, parse, private_read,
                             verifies, wall, write_new)
from authority.custody import preserve, prove, inspect, destroy_residue
from authority.enrollment import Practice
from authority.protection import spare, present_spare
from authority.record import FILES, Register, valid_packet
from .common import Live, after


class PrivateCustody(Live):
    def setUp(self):
        super().setUp()
        self.owner = self.d.keys['a']
        self.file = self.path.parent / 'personal'
        self.practice = Practice(self.t, self.k('a'))

    def refusal(self, line):
        act = self.packet('a', 'no', line=line)
        reply = self.r.response(act)
        self.assertEqual(reply['body']['status'], 'ok')
        receipt = reply['body']['result']['personalReceipt']
        self.assertTrue(verifies(receipt, self.r.pins['services'][0], 'personal-copy'))
        self.assertEqual(receipt['body']['request'], digest(act))
        return receipt

    def mixed(self):
        self.practice.try_answer('yes')
        exercise = self.practice.take()
        self.assertFalse(self.practice.tried or self.practice.material)
        return [dict(status='rehearsal', value=exercise), self.refusal('own'),
                dict(status='draft', value='Use the illustrated alternate'),
                dict(status='superseded', value='Use the old title'),
                self.refusal('north')]

    def test_mixed_file_returns_two_receipts_while_replay_keeps_both_refusals(self):
        items = self.mixed()
        initial = self.s()
        before = self.r.audit()
        ticket = preserve(self.file, self.r, self.owner, items)
        self.assertTrue(prove(self.file, ticket['body']['sealed']))
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        blob = private_read(self.file)
        for secret in (self.r.book, self.k('a'), items[2]['value'], items[3]['value'],
                       'rehearsal', 'personal-copy', items[1]['signature']):
            self.assertNotIn(secret.encode(), blob)
        self.owner.save(self.path.parent / 'owner', self.d.pw)
        key = Key.load(self.path.parent / 'owner', self.d.pw)
        write_new(self.path.parent / 'ticket', encode(ticket))
        carried = self.path.parent / 'returned'
        write_new(carried, blob)
        disk = Register(self.path, self.d.pw)
        recovered = parse(private_read(self.path.parent / 'ticket'))
        rows, cleanup = inspect(carried, disk, key, recovered)
        self.assertEqual([x['body']['status'] for x in rows],
                         ['rehearsal', 'historical-receipt', 'draft', 'superseded', 'historical-receipt'])
        for x, item in zip(rows, items, strict=True):
            self.assertTrue(verifies(x, self.k('a'), 'private-item'))
            self.assertFalse(valid_packet(x, disk.book))
            self.assertEqual(x['body']['value'], item.get('value', item))
            self.assertEqual(x['body']['book'], disk.book)
            self.assertEqual(x['body']['pins'], digest(disk.pins))
        self.assertTrue(verifies(cleanup, self.k('a'), 'private-return'))
        self.assertTrue(cleanup['body']['scratchCleared'])
        self.assertFalse(cleanup['body']['operatingAuthority'])
        self.assertEqual(cleanup['body']['deposit'], digest(recovered))
        record = self.file.parent / 'return-receipt'
        write_new(record, encode(cleanup))
        self.assertTrue(verifies(parse(private_read(record)), key.pub, 'private-return', cleanup['body']))
        again, second = inspect(carried, disk, key, recovered)
        self.assertEqual(again, rows)
        self.assertNotEqual(second['body']['occasion'], cleanup['body']['occasion'])
        self.assertEqual(before, disk.audit())
        self.assertEqual(initial, self.s())
        self.assertNotIn(items[2]['value'].encode(), encode(initial))
        self.d.r = self.r = disk
        for line, path, index in (('own', 'desk', 1), ('north', 'counter', 4)):
            proof = self.act('a', 'protective-copy', line=line)
            self.assertEqual(proof['latest'], items[index]['body']['request'])
            ask = self.offer(self.body('blocked-' + line, path=path))
            self.assertEqual(self.s()['asks'][ask]['state'], 'closed')
            self.act('requester', 'commit', 'refused', ask=ask, basis='no prior authority')
        self.assertEqual(initial['no'], self.s()['no'])
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_device_loss_and_replacement_preserve_both_refusals_on_a_restored_desk(self):
        items = self.mixed()
        ticket = preserve(self.file, self.r, self.owner, items)
        prior = self.s()['no']
        self.act('a', 'report-loss')
        self.assertTrue(self.s()['people'][self.k('a')]['loss'])
        snapshot = self.r.audit()
        restored = self.path.parent / 'restored'
        shutil.copytree(self.path, restored)
        self.path = self.d.path = restored
        self.r = self.d.r = Register(restored, self.d.pw)
        self.assertEqual(self.r.audit(), snapshot)
        self.assertEqual(self.s()['no'], prior)
        outcome = self.replacement()
        self.assertEqual(outcome['retired'], self.k('da'))
        self.assertFalse(outcome['noRetired'])
        current = self.s()
        self.assertFalse(current['people'][self.k('a')]['loss'])
        self.assertEqual(current['no'], prior)
        self.assertEqual(current['devices'][self.k('fresh')], self.k('a'))
        for device in ('da', 'fresh'):
            with self.assertRaisesRegex(Invalid, 'Custody only'):
                inspect(self.file, self.r, self.d.keys[device], ticket)
        rows, returned = inspect(self.file, self.r, self.owner, ticket)
        self.assertFalse(returned['body']['operatingAuthority'])
        self.assertEqual(self.s(), current)
        after(max(0, current['people'][self.k('a')]['returnAt'] + self.t['limits']['quiet']
                  + self.t['limits']['tolerance'] + 5 - wall()))
        for line, path, index in (('own', 'desk', 1), ('north', 'counter', 4)):
            receipt = rows[index]['body']['value']
            self.assertEqual(receipt, items[index])
            self.assertEqual(rows[index]['body']['status'], 'historical-receipt')
            proof = self.act('fresh', 'protective-copy', line=line)
            self.assertEqual(proof['latest'], receipt['body']['request'])
            self.assertFalse(proof['held'])
            ask = self.offer(self.body('after-loss-' + line, path=path))
            self.assertEqual(self.s()['asks'][ask]['state'], 'closed')
            self.act('requester', 'commit', 'refused', ask=ask, basis='no prior authority')
        self.assertEqual(self.s()['no'], prior)
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_return_after_withdrawal_preserves_history_without_reinstating_a_refusal(self):
        items = self.mixed()
        ticket = preserve(self.file, self.r, self.owner, items)
        withdrawn = self.reconsider(line='own')
        self.assertTrue(withdrawn['available'])
        self.assertFalse(withdrawn['granted'])
        self.r = self.d.r = Register(self.path, self.d.pw)
        current = self.s()
        rows, _ = inspect(self.file, self.r, self.owner, ticket)
        history = [row['body'] for row in rows if row['body']['status'] == 'historical-receipt']
        self.assertEqual([r['value'] for r in history], [items[1], items[4]])
        self.assertEqual(self.s(), current)
        for r in history:
            self.assertTrue(verifies(r['value'], self.r.pins['services'][0], 'personal-copy'))
            with self.assertRaisesRegex(Invalid, 'permanent'):
                destroy_residue(self.file, self.r, self.owner, ticket, [r['id']])
        self.assertIsNone(self.act('a', 'protective-copy', line='own')['latest'])
        self.assertEqual(self.act('a', 'protective-copy', line='north')['latest'],
                         items[4]['body']['request'])
        ask = self.offer(self.body('available-for-review', delay=20000))
        review = self.act('da', 'review-ask', ask=ask)
        self.assertEqual(review['view']['offer']['occurrence'], 'available-for-review')
        blocked = self.offer(self.body('still-refused', path='counter'))
        self.assertEqual(self.s()['asks'][blocked]['state'], 'closed')
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])
        self.assertEqual(self.s()['no'], current['no'])

    def test_earlier_live_label_returns_as_history_with_the_original_signed_receipt(self):
        receipt = self.refusal('own')
        body = dict(book=self.r.book, pins=digest(self.r.pins), owner=self.owner.pub,
                    id=digest(receipt), status='live', value=receipt)
        old = self.owner.sign('private-item', body)
        checkpoint = parse(private_read(self.path / 'retained'))
        blob, ticket = custody._store(self.r, self.owner, checkpoint, [old])
        write_new(self.file, blob)
        self.reconsider(line='own')
        rows, _ = inspect(self.file, self.r, self.owner, ticket)
        self.assertEqual(len(rows), 1)
        self.assertTrue(verifies(rows[0], self.owner.pub, 'private-item',
                                 {**body, 'status': 'historical-receipt'}))
        self.assertEqual(encode(rows[0]['body']['value']), encode(receipt))
        self.assertEqual(private_read(self.file), blob)
        with self.assertRaisesRegex(Invalid, 'permanent'):
            destroy_residue(self.file, self.r, self.owner, ticket, [body['id']])
        self.assertIsNone(self.act('a', 'protective-copy', line='own')['latest'])

    def test_opaque_integrity_survives_wrong_readers_and_an_unrelated_book(self):
        ticket = preserve(self.file, self.r, self.owner, self.mixed())
        expected = ticket['body']['sealed']
        before = self.r.audit()
        for wrong in [self.r._keys[0], *(self.d.keys[k] for k in ('operator', 'db', 'x0', 'keeper'))]:
            self.assertIs(prove(self.file, expected), True)
            with self.assertRaisesRegex(Invalid, 'Custody only'):
                inspect(self.file, self.r, wrong, ticket)
            with self.assertRaisesRegex(Invalid, 'Custody only'):
                destroy_residue(self.file, self.r, wrong, ticket, ['any'])
            other = wrong.sign('private-deposit', {**ticket['body'], 'owner': wrong.pub})
            with self.assertRaises(Unavailable):
                inspect(self.file, self.r, wrong, other)
            self.assertIs(prove(self.file, expected), True)
        other = Register.create(self.path.parent / 'other', self.k('prior'), self.d.pw)
        with self.assertRaisesRegex(Invalid, 'Custody only'):
            inspect(self.file, other, self.owner, ticket)
        self.assertTrue(prove(self.file, expected))
        self.assertEqual(other.audit()['localReplay'], 'matched')
        self.assertEqual(before, self.r.audit())

    def test_returned_practice_refusal_waits_for_a_fresh_personal_no(self):
        packet = self.packet('a', 'no', line='north')
        answer = self.r.response(packet)
        single = self.path.parent / 'spare'
        spare(single, self.d.pw, packet, answer, self.r.pins, self.owner)
        kept = present_spare(single, self.d.pw, self.owner, self.r.pins)
        self.practice.try_answer('no')
        text = 'Refuse all pending and future requests on the own line.'
        ticket = preserve(self.file, self.r, self.owner, [kept['receipt'],
                          dict(status='draft', value=text),
                          dict(status='rehearsal', value=self.practice.take())])
        declared = self.act('a', 'personal-declarations')['manifest']
        ask = self.offer(self.body('still-open', delay=20000))
        before = self.s()
        rows, _ = inspect(self.file, self.r, self.owner, ticket)
        self.assertEqual(before, self.s())
        self.assertFalse(before['no']['own'])
        self.assertEqual(rows[1]['body']['value'], text)
        self.assertFalse(rows[2]['body']['value'][0]['operatingAuthority'])
        self.assertFalse(any(valid_packet(row, self.r.book) for row in rows))
        self.assertEqual(self.act('a', 'personal-declarations')['manifest'], declared)
        review = self.act('da', 'review-ask', ask=ask)['view']
        self.assertEqual(review['offer']['occurrence'], 'still-open')
        self.assertFalse(self.s()['no']['own'])
        self.assertEqual(rows[2]['body']['value'][0]['answer'], 'no')
        new = self.packet('a', 'no', line='own')
        self.assertTrue(valid_packet(new, self.r.book))
        self.assertEqual(new['by'], self.owner.pub)
        self.assertEqual(new['body']['op'], 'no')
        self.assertEqual(new['body']['data'], {'line': 'own'})
        adopted = self.send(new)
        self.assertTrue(adopted['newEffect'])
        self.assertEqual(adopted['covered'], self.t['lines']['own']['paths'])
        state = self.s()
        self.assertEqual(state['no']['own'][self.k('a')], digest(new))
        self.assertEqual(state['no']['north'][self.k('a')], digest(packet))
        self.assertEqual(state['asks'][ask]['state'], 'closed')
        self.assertEqual(inspect(self.file, self.r, self.owner, ticket)[0], rows)
        prior = self.r.audit()
        ids = [r['body']['id'] for r in rows[1:]]
        updated = destroy_residue(self.file, self.r, self.owner, ticket, ids)
        remaining, returned = inspect(self.file, self.r, self.owner, updated)
        self.assertEqual(remaining, [rows[0]])
        self.assertEqual(self.r.audit(), prior)
        self.assertEqual(self.s(), state)
        for value in (declared, review, new, adopted, state, updated, returned):
            for private in (text, *ids, digest(ticket), digest(rows[1]), digest(rows[2])):
                self.assertNotIn(private.encode(), encode(value))
        self.r = self.d.r = Register(self.path, self.d.pw)
        self.assertEqual(self.act('a', 'protective-copy', line='own')['latest'], digest(new))
        blocked = self.offer(self.body('after-private-deletion'))
        self.assertEqual(self.s()['asks'][blocked]['state'], 'closed')
        self.assertEqual(self.s()['no'], state['no'])
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_owner_drops_only_unsent_items_without_a_difference_report_or_a_desk_write(self):
        original = preserve(self.file, self.r, self.owner, self.mixed())
        state = self.s()
        first = self.r.audit()
        rows, _ = inspect(self.file, self.r, self.owner, original)
        history = [r for r in rows if r['body']['status'] == 'historical-receipt']
        private = [r['body']['id'] for r in rows if r['body']['status'] != 'historical-receipt']
        before = private_read(self.file)
        for item in history:
            with self.assertRaisesRegex(Invalid, 'permanent'):
                destroy_residue(self.file, self.r, self.owner, original, [private[0], item['body']['id']])
        self.assertEqual(before, private_read(self.file))
        with self.assertRaises(Invalid):
            destroy_residue(self.file, self.r, self.d.keys['b'], original, private)
        after_one = destroy_residue(self.file, self.r, self.owner, original, [private[0]])
        self.assertFalse(prove(self.file, original['body']['sealed']))
        self.assertTrue(prove(self.file, after_one['body']['sealed']))
        with self.assertRaises(Invalid):
            inspect(self.file, self.r, self.owner, original)
        self.assertEqual(inspect(self.file, self.r, self.owner, after_one)[0], rows[1:])
        current = destroy_residue(self.file, self.r, self.owner, after_one, private[1:])
        remaining, receipt = inspect(self.file, self.r, self.owner, current)
        self.assertEqual(remaining, history)
        self.assertEqual(len(before), self.file.stat().st_size)
        self.assertEqual(set(current['body']), {'book', 'pins', 'owner', 'sealed'})
        self.assertEqual(set(receipt['body']), {'book', 'occasion', 'deposit', 'scratchCleared',
                                               'operatingAuthority'})
        self.assertFalse(list(self.file.parent.glob('.private-*')))
        self.assertEqual(self.s(), state)
        self.assertEqual(self.r.audit(), first)
        for name in ('operator', 'db', 'x0'):
            for op in ('restore-differential', 'read-rehearsal'):
                self.assertEqual(self.act(name, op, 'refused'), {})

    def test_mislabeled_receipts_cannot_cross_and_changed_bytes_cannot_return(self):
        receipt = self.refusal('own')
        other = self.packet('b', 'no', line='north')
        alien = self.r.response(other)['body']['result']['personalReceipt']
        modified = deepcopy(receipt)
        modified['body']['op'] = 'yes'
        for item in (modified, alien, other, dict(status='live', value=receipt),
                     dict(status='historical-receipt', value=receipt),
                     dict(status='draft', value=receipt), dict(status='rehearsal', value=[other]),
                     dict(status='rehearsal', value=[dict(answer='yes', operatingAuthority=True)])):
            with self.assertRaises(Invalid):
                preserve(self.file, self.r, self.owner, [receipt, item])
            self.assertFalse(self.file.exists())
        with self.assertRaises(Invalid):
            preserve(self.path / 'bad', self.r, self.owner, [receipt])
        ticket = preserve(self.file, self.r, self.owner, [receipt, dict(status='draft', value='Never sent')])
        blob = bytearray(private_read(self.file))
        blob[len(blob)//2] ^= 1
        self.file.write_bytes(blob)
        self.assertFalse(prove(self.file, ticket['body']['sealed']))
        with self.assertRaises(Invalid):
            inspect(self.file, self.r, self.owner, ticket)
        forged = self.owner.sign('private-deposit', {**ticket['body'], 'sealed': hashlib.sha256(blob).hexdigest()})
        with self.assertRaises(Unavailable):
            inspect(self.file, self.r, self.owner, forged)

    def test_stale_register_or_one_rewound_store_blocks_the_whole_return(self):
        old = self.path.parent / 'early'
        shutil.copytree(self.path, old)
        ticket = preserve(self.file, self.r, self.owner, self.mixed())
        expected = ticket['body']['sealed']
        early = Register(old, self.d.pw)
        self.assertEqual(early.audit()['localReplay'], 'matched')
        with self.assertRaises(Unavailable):
            inspect(self.file, early, self.owner, ticket)
        for store in FILES:
            path = self.path.parent / ('branch-' + store)
            shutil.copytree(self.path, path)
            name = store + '.sqlite'
            shutil.copyfile(old / name, path / name)
            broken = Register(path, self.d.pw)
            with self.assertRaises(Unavailable):
                inspect(self.file, broken, self.owner, ticket)
            self.assertTrue(prove(self.file, expected))
        self.assertEqual(len(inspect(self.file, self.r, self.owner, ticket)[0]), 5)
