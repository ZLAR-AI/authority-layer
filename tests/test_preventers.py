from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import shutil
from threading import Event

from authority.codec import Invalid, Unavailable, digest, encode, parse, private_read, verifies, wall
from authority.record import Entrance, FILES, PATHS, Register, ordered, receipt_ok
from .common import Live, after


class Preventers(Live):
    def ready(self):
        work = self.body(delay=1600)
        ask = self.approve(work)
        row, = work['batch']
        stop = self.packet('a', 'stop', line='own')
        after(max(0, row['earliest'] + self.t['limits']['tolerance'] + 20 - wall()))
        delivery = self.packet('courier', 'deliver', ask=ask, row=row['id'], content=digest(row))
        return stop, delivery

    @contextmanager
    def withheld(self, desk, name):
        target = desk.folder / name
        away = self.path.parent / 'withheld'
        target.rename(away)
        try:
            yield
        finally:
            away.rename(target)

    def deposited(self, desk, stop):
        ref = digest(stop)
        slip = Entrance(desk.folder).leave(stop)
        self.assertEqual((slip['deposit'], slip['signed']), (ref, stop['body']['at']))
        self.assertEqual((slip['entry'], slip['effect'], slip['copies']), ('unconfirmed', 'unconfirmed', 2))
        for route in PATHS:
            self.assertEqual(private_read(desk.folder / route / ref), encode(stop))
        marker = parse(private_read(desk.folder / 'waiting' / ref))
        self.assertEqual(marker['id'], ref)
        return marker['at']

    def protected(self, desk, stop, delivery, deposited_at):
        ref = digest(stop)
        row = delivery['body']['data']['row']
        self.assertIsNone(desk.receipt(ref))
        self.assertIsNone(desk.receipt(digest(delivery)))
        self.assertIsNone(desk.confirmation(ref))
        refused = desk.submit(delivery)
        heard = desk.receipt(ref)
        for packet, proof in ((stop, heard), (delivery, refused)):
            self.assertTrue(receipt_ok(proof, self.r.pins['services'][0], self.r.book, packet))
        self.assertEqual((heard['body']['status'], heard['body']['entries']), ('ok', [row]))
        self.assertEqual((refused['body']['status'], refused['body']['entries']), ('refused', []))
        self.assertLess(heard['body']['seq'], refused['body']['seq'])
        proof = desk.confirmation(ref)
        self.assertTrue(verifies(proof, self.r.pins['services'][2], 'local-confirmation'))
        self.assertEqual((proof['body']['act'], proof['body']['signed'], proof['body']['received']),
                         (ref, stop['body']['at'], deposited_at))
        with ordered(desk.folder), desk._connection() as db:
            entry, = desk._entries(db)
        self.assertEqual((entry['id'], entry['kind'], entry['effect']), (row, 'released', None))
        audit = desk.audit()
        self.assertEqual((audit['localReplay'], audit['inbox'], audit['confirmationOutstanding']),
                         ('matched', 0, False))

    def test_missing_pins_block_delivery_at_an_already_open_desk(self):
        stop, delivery = self.ready()
        with self.withheld(self.r, 'pins.json'):
            with self.assertRaises(FileNotFoundError):
                Entrance(self.path).leave(stop)
            with self.assertRaises(FileNotFoundError):
                Register(self.path, self.d.pw)
            with self.assertRaises((FileNotFoundError, Unavailable)):
                self.r.submit(delivery)
            self.assertFalse(any((self.path / 'waiting').iterdir()))
        at = self.deposited(self.r, stop)
        self.protected(self.r, stop, delivery, at)

    def test_an_open_entrance_can_still_lodge_a_stop_without_the_public_pin_file(self):
        stop, delivery = self.ready()
        entrance = Entrance(self.path)
        with self.withheld(self.r, 'pins.json'):
            slip = entrance.leave(stop)
            self.assertEqual((slip['copies'], slip['effect']), (2, 'unconfirmed'))
            self.r.reconcile()
            heard = self.r.receipt(digest(stop))
            self.assertTrue(receipt_ok(heard, self.r.pins['services'][0], self.r.book, stop))
            self.assertEqual((heard['body']['status'], heard['body']['entries']),
                             ('ok', [delivery['body']['data']['row']]))
        self.send(delivery, 'refused')
        self.assertEqual([e['kind'] for e in self.s()['entries']], ['released'])

    def test_lost_marker_cannot_hide_two_deposited_copies(self):
        stop, delivery = self.ready()
        control = Register(shutil.copytree(self.path, self.path.parent / 'control'), self.d.pw)
        proof = control.submit(delivery)
        self.assertTrue(receipt_ok(proof, self.r.pins['services'][0], self.r.book, delivery))
        self.assertEqual((proof['body']['status'], proof['body']['entries']),
                         ('ok', [delivery['body']['data']['row']]))
        self.assertEqual(control.audit()['localReplay'], 'matched')
        at = self.deposited(self.r, stop)
        with self.withheld(self.r, 'waiting/' + digest(stop)):
            with self.assertRaises((FileNotFoundError, Unavailable)):
                self.r.submit(delivery)
            for route in PATHS:
                self.assertEqual(private_read(self.path / route / digest(stop)), encode(stop))
        self.protected(Register(self.path, self.d.pw), stop, delivery, at)

    def test_copy_returning_after_its_stop_was_recorded_is_not_a_second_stop(self):
        stop, delivery = self.ready()
        at = self.deposited(self.r, stop)
        ref = digest(stop)
        with self.withheld(self.r, 'first/' + ref):
            self.protected(self.r, stop, delivery, at)
        self.assertTrue((self.path / 'first' / ref).is_file())
        self.assertFalse((self.path / 'waiting' / ref).exists())
        recorded = self.r.receipt(ref), self.r.confirmation(ref)
        disk = Register(self.path, self.d.pw)
        disk.reconcile()
        self.assertFalse((self.path / 'first' / ref).exists())
        self.assertEqual((disk.receipt(ref), disk.confirmation(ref)), recorded)
        state = self.s()
        self.assertEqual([item['act'] for item in state['chronology']], [ref])
        self.assertEqual([item['kind'] for item in state['entries']], ['released'])

    def repeated_deposit(self, first, second):
        stop, delivery = self.ready()
        book, ref = self.path, digest(stop)
        entrance = Entrance(book)
        with self.withheld(self.r, second):
            initial = entrance.leave(stop)
            self.assertEqual(initial['copies'], 1)
            mark = private_read(book / 'waiting' / ref)
            self.assertEqual(private_read(book / first / ref), encode(stop))
        after(20)
        with self.withheld(self.r, first):
            self.assertFalse((book / second / ref).exists())
            again = entrance.leave(stop)
            self.assertEqual(again, initial)
            self.assertGreater(wall(), parse(mark)['at'])
            self.assertEqual(private_read(book / 'waiting' / ref), mark)
            self.assertEqual(private_read(book / second / ref), encode(stop))
            self.protected(self.r, stop, delivery, parse(mark)['at'])
            receipt = self.r.receipt(ref)
            confirmation = self.r.confirmation(ref)
        self.assertTrue((book / first / ref).exists())
        reopened = Register(book, self.d.pw)
        reopened.reconcile()
        self.assertEqual(reopened.receipt(ref), receipt)
        self.assertEqual(reopened.confirmation(ref), confirmation)
        self.assertFalse(any((book / p / ref).exists() for p in (*PATHS, 'waiting')))
        state = self.s()
        self.assertEqual([r['act'] for r in state['chronology']], [ref])
        self.assertEqual([r['kind'] for r in state['entries']], ['released'])

    def test_same_pending_stop_from_first_then_second_keeps_first_arrival_and_one_release(self):
        self.repeated_deposit('first', 'second')

    def test_same_pending_stop_from_second_then_first_keeps_first_arrival_and_one_release(self):
        self.repeated_deposit('second', 'first')

    def test_each_missing_store_or_arrival_gate_preserves_the_waiting_stop(self):
        stop, delivery = self.ready()
        missing = [name + '.sqlite' for name in FILES]
        missing.extend(['retained', 'arrivals', 'arrivals/order', 'arrivals/pending'])
        for number, name in enumerate(missing):
            with self.subTest(missing=name):
                desk = self.r
                if name != missing[-1]:
                    folder = shutil.copytree(self.path, self.path.parent / ('trial-' + str(number)))
                    desk = Register(folder, self.d.pw)
                error = Unavailable if name == 'retained' else FileNotFoundError
                with self.withheld(desk, name):
                    at = self.deposited(desk, stop)
                    with self.assertRaises(error):
                        desk.reconcile()
                    with self.assertRaises(error):
                        desk.submit(delivery)
                    self.assertTrue((desk.folder / 'waiting' / digest(stop)).is_file())
                self.protected(Register(desk.folder, self.d.pw), stop, delivery, at)

    def test_operator_unlock_and_signal_folder_are_not_needed_for_deposit(self):
        stop, delivery = self.ready()
        with self.assertRaises(Invalid):
            Register(self.path, None)
        with self.assertRaises(Unavailable):
            Register(self.path, self.d.pw + b'-wrong')
        for name in ('desk.vault', 'signals'):
            with self.subTest(missing=name):
                desk = self.r
                if name == 'desk.vault':
                    folder = shutil.copytree(self.path, self.path.parent / 'unlocked')
                    desk = Register(folder, self.d.pw)
                with self.withheld(desk, name):
                    if name == 'desk.vault':
                        with self.assertRaises(FileNotFoundError):
                            Register(desk.folder, self.d.pw)
                    at = self.deposited(desk, stop)
                    self.protected(desk, stop, delivery, at)

    def test_busy_order_lock_delays_deposit_until_release(self):
        stop, delivery = self.ready()
        started = Event()

        def leave():
            entrance = Entrance(self.path)
            started.set()
            return entrance.leave(stop)

        with ThreadPoolExecutor(max_workers=1) as pool:
            with ordered(self.path):
                pending = pool.submit(leave)
                self.assertTrue(started.wait(timeout=5))
                with self.assertRaises(TimeoutError):
                    pending.result(timeout=0.1)
                for name in ('waiting', *PATHS):
                    self.assertFalse(any((self.path / name).iterdir()))
                still_locked = wall()
            slip = pending.result(timeout=5)
        self.assertEqual((slip['signed'], slip['effect']), (stop['body']['at'], 'unconfirmed'))
        at = parse(private_read(self.path / 'waiting' / digest(stop)))['at']
        self.assertGreaterEqual(at, still_locked)
        self.protected(self.r, stop, delivery, at)
