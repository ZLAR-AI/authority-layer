from contextlib import contextmanager
import shutil

from authority.codec import Invalid, Unavailable, digest, verifies, wall
from authority.record import Entrance, PATHS, Register, ordered, receipt_ok
from .common import Live, after


class LossSets(Live):
    def copy(self, name):
        folder = self.path.parent / name
        shutil.copytree(self.path, folder)
        return Register(folder, self.d.pw)

    @contextmanager
    def absent(self, desk, *names):
        self.assertNotEqual(desk.folder, self.path)
        moved = []
        try:
            for name in names:
                path = desk.folder / name
                away = desk.folder.parent / (desk.folder.name + '-' + name)
                path.rename(away)
                moved.append((path, away))
            yield
        finally:
            for path, away in reversed(moved):
                away.rename(path)

    def state(self, desk):
        with ordered(desk.folder), desk._connection() as db:
            return desk._latest(db)[0]

    def delivery(self, ask, row):
        return self.packet('courier', 'deliver', ask=ask, row=row['id'], content=digest(row))

    def check_receipt(self, desk, packet, status):
        proof = desk.receipt(digest(packet))
        self.assertTrue(receipt_ok(proof, self.r.pins['services'][0], desk.book, packet))
        self.assertEqual(proof['body']['status'], status)
        return proof['body']

    def test_missing_personal_store_and_both_spools_block_a_named_private_inquiry(self):
        hold = self.act('a', 'raise-failure', line='own', evidence='incomplete observation')['hold']
        cleared = self.reconsider(hold=hold)
        query = self.packet('reader', 'read-statement', hold=hold, person=self.k('a'),
                            state=cleared['state'], pair=[0, 2])
        branch = self.copy('inquiry')
        before = branch.audit()
        with self.assertRaises(Invalid):
            Entrance(branch.folder).leave(query)
        with self.absent(branch, 'personal.sqlite'):
            with self.absent(branch, *PATHS):
                with self.assertRaises(Unavailable):
                    branch.response(query)
            with self.assertRaises(FileNotFoundError):
                branch.response(query)
        with self.absent(branch, *PATHS):
            with self.assertRaises(Unavailable):
                branch.response(query)
            self.assertIsNone(branch.receipt(digest(query)))
        self.assertEqual(branch.audit(), before)
        self.assertFalse(self.state(branch)['spentQueries'])
        reply = branch.response(query)
        self.assertTrue(verifies(reply, self.r.pins['services'][0], 'caller-reply'))
        proof = self.check_receipt(branch, query, 'ok')
        self.assertEqual(proof['result'], dict(statement=cleared['statement'], inquiry=digest(query)))
        shown = reply['body']['result']
        self.assertEqual(set(shown), {'statement', 'inquiry', 'dated', 'asOf', 'notice'})
        self.assertEqual({key: shown[key] for key in proof['result']}, proof['result'])
        self.assertEqual(shown['asOf'], proof['at'])
        self.assertIn('not a live feed', shown['notice'])
        self.assertEqual(branch.response(query)['body']['status'], 'refused')
        self.assertEqual([q['request'] for q in self.state(branch)['spentQueries']], [digest(query)])
        self.assertEqual(branch.audit()['localReplay'], 'matched')
        self.assertFalse(self.s()['spentQueries'])

    def test_two_missing_spools_or_one_missing_shared_index_block_stop_and_work_together(self):
        work = self.body(delay=2100)
        ask = self.approve(work)
        commitment = self.d.last
        row, = work['batch']
        delivery = self.delivery(ask, row)
        stop = self.packet('a', 'stop', line='own')
        after(max(0, row['earliest'] + 30 - wall()))
        for name, missing, error in (('both', PATHS, Unavailable),
                                     ('index', ('waiting',), FileNotFoundError),
                                     ('lock', ('order',), FileNotFoundError)):
            with self.subTest(missing=missing):
                branch = self.copy(name)
                before = branch.audit()
                with self.absent(branch, *missing):
                    with self.assertRaises(error):
                        Entrance(branch.folder).leave(stop)
                    for packet in (stop, delivery):
                        with self.assertRaises(error):
                            branch.submit(packet)
                    if name == 'lock':
                        with self.assertRaises(error):
                            branch.receipt(commitment['request'])
                    else:
                        self.assertEqual(branch.receipt(commitment['request'])['body'], commitment)
                self.assertEqual(branch.audit(), before)
                self.assertIsNone(branch.receipt(digest(stop)))
                self.assertIsNone(branch.receipt(digest(delivery)))
                branch.submit(delivery)
                self.assertEqual(self.check_receipt(branch, delivery, 'ok')['entries'], [row['id']])
                branch.submit(stop)
                late = self.check_receipt(branch, stop, 'ok')['result']['earlierEntries']
                self.assertEqual([(p['row'],p['stopComparedToEntry'],p['inFlightAtEntry']) for p in late],
                                 [(row['id'],'earlier',None)])
                self.assertEqual([e['kind'] for e in self.state(branch)['entries']], ['fulfilled'])
                self.assertEqual(branch.audit()['localReplay'], 'matched')
        self.assertEqual(Entrance(self.path).leave(stop)['copies'], 2)
        self.send(delivery, 'refused')
        self.assertEqual(self.check_receipt(self.r, stop, 'ok')['entries'], [row['id']])
        self.assertEqual([e['kind'] for e in self.s()['entries']], ['released'])

    def test_missing_work_and_missing_reply_leave_different_records_at_the_same_deadline(self):
        work = self.body(delay=1900, window=4400)
        ask = self.approve(work)
        row, = work['batch']
        delivery = self.delivery(ask, row)
        received = self.copy('unanswered')
        after(max(0, row['earliest'] + 30 - wall()))
        received.submit(delivery)
        with self.absent(received, 'order'):
            with self.assertRaises(FileNotFoundError):
                received.receipt(digest(delivery))
            self.assertIsNone(self.r.receipt(digest(delivery)))
            self.assertEqual([d['row'] for d in self.r.outstanding()['body']['unresolved']], [row['id']])
            self.assertEqual(self.s()['exposure']['own']['held'], 1)
            after(max(0, row['until'] + 45 - wall()))
        self.r.reconcile()
        received = Register(received.folder, self.d.pw)
        received.reconcile()
        self.assertIsNone(self.r.receipt(digest(delivery)))
        late, = self.s()['entries']
        self.assertEqual((late['kind'], late['why'], late['effect']), ('released', 'expired at receiver', None))
        self.assertEqual(self.s()['exposure']['own']['used'], 0)
        self.send(delivery, 'refused')
        self.assertEqual(self.s()['entries'], [late])
        proof = self.check_receipt(received, delivery, 'ok')
        self.assertEqual(proof['entries'], [row['id']])
        self.assertLess(proof['at'], row['until'])
        actual = self.state(received)
        entry, = actual['entries']
        self.assertEqual((entry['id'], entry['kind'], entry['effect']),
                         (row['id'], 'fulfilled', dict(recipient=row['recipient'], content=row['text'])))
        self.assertEqual(actual['exposure']['own']['used'], 1)
        self.assertEqual(received.submit(delivery)['body']['status'], 'refused')
        self.assertEqual(self.state(received)['entries'], [entry])
        for desk in (self.r, received):
            self.assertFalse(desk.outstanding()['body']['unresolved'])
            self.assertEqual(desk.audit()['localReplay'], 'matched')


class MissingHelpers(Live):
    active = False

    def configure(self, t):
        self.names = ('firstAid', 'altAid', 'extraAid')
        self.roster = [self.k(n) for n in self.names]
        self.owner = self.k('a')
        t['people'][self.owner]['help']['alternatives'] = [self.roster]

    def test_three_silent_helpers_cannot_accept_duties_or_veto_a_later_personal_return(self):
        offer = self.d.setup_offer()
        self.d.accept(offer, skip=self.names)
        self.d.choose(offer, 'a', want='refused')
        self.assertEqual(self.d.last['reason'], 'use an accepted roster you chose')
        self.assertFalse(set(self.roster) & set(self.s()['plan']['offers']))
        self.act('prior', 'activate', 'held', proposal=offer)
        self.assertFalse(self.s()['terms'] or self.s()['help'])
        self.act('prior', 'cancel-setup', proposal=offer)
        self.d.enroll()
        self.assertEqual(self.s()['help'][self.owner]['roster'], self.roster)
        self.apply(self.answer(self.case()))
        epoch = self.s()['people'][self.owner]['epoch']
        opening = self.act('a', 'begin-return', epoch=epoch, device=self.k('fresh'),
                           proof=self.device_proof(epoch=epoch))['opening']
        self.assertEqual(self.act('a', 'help-routes', person=self.owner),
                         dict(personal=True, usable=self.roster))
        self.assertFalse(self.s()['help'][self.owner]['positioned'])
        self.assertEqual(self.s()['people'][self.owner]['absent'], 'incapacity')
        self.assertEqual(self.s()['returns'][self.owner]['state'], 'open')
        result = self.returning('a', opening)
        self.assertEqual((result['declarant'], result['helpers']), (self.owner, []))
        self.assertEqual(self.s()['people'][self.owner]['device'], self.k('fresh'))
        self.assertFalse(self.s()['help'][self.owner]['gone'])
        changes = [item for item in result['account']['changes'] if item['kind'] == 'personal return']
        self.assertCountEqual([item['line'] for item in changes], ['own', 'north'])
        self.assertEqual({item['basis'] for item in changes}, {digest(['membership change', self.d.last['request']])})
        self.assertEqual({item['at'] for item in changes}, {self.d.last['at']})

    def test_three_recorded_helper_withdrawals_remove_every_helper_but_make_no_declaration(self):
        self.d.enroll()
        self.apply(self.answer(self.case()))
        epoch = self.s()['people'][self.owner]['epoch']
        opening = self.act('a', 'begin-return', epoch=epoch, device=self.k('fresh'),
                           proof=self.device_proof(epoch=epoch))['opening']
        withdrawals = []
        for i, name in enumerate(self.names, 1):
            reply = self.act(name, 'cut-help', person=self.owner)
            withdrawals.append(self.d.last['request'])
            self.assertFalse(reply['declaration'] or reply['transfer'])
            self.assertEqual(self.act('a', 'help-routes', person=self.owner),
                             dict(personal=True, usable=self.roster[i:]))
            self.act(name, 'position', 'refused', person=self.owner)
        state = self.s()
        self.assertEqual(state['help'][self.owner]['gone'], self.roster)
        self.assertFalse(state['help'][self.owner]['positioned'])
        self.assertEqual(state['returns'][self.owner]['state'], 'open')
        self.assertEqual(state['people'][self.owner]['absent'], 'incapacity')
        result = self.returning('a', opening)
        self.assertEqual(result['declarant'], self.owner)
        self.assertEqual([(h['task'], h['act']) for h in result['helpers']],
                         [('cut-help', request) for request in withdrawals])
        self.assertEqual(self.s()['people'][self.owner]['device'], self.k('fresh'))
