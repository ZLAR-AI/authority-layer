from copy import deepcopy

from authority.codec import Invalid, Unavailable, digest, encode, verifies, wall
from authority.reading import Reading
from .common import Live


class Conduct(Live):
    def acquire(self, who='a', **options):
        self.key = self.d.keys[who]
        self.query = self.packet(who, 'account', **(options or {'since': 0}))
        self.reply = self.r.response(self.query)
        return Reading(self.r.pins, self.query, self.reply, self.key)

    def test_pause_inside_an_entry_skip_return_and_replay_the_exact_portion(self):
        for text in ('Promise', 'Older debt', 'Missed deadline', 'Next debt'):
            self.fact(text)
        room = self.acquire()
        first = room.read(self.key, [['statements', 0, 'text']], pace=4)
        self.assertTrue(first['paused'])
        self.assertEqual(first['portions'][0]['words'], 'Prom')
        skip = [['statements', i, 'text'] for i in (3, 0, 0)]
        chosen = room.read(self.key, skip, weight='especially this')
        self.assertEqual([p['words'] for p in chosen['portions']], ['Next debt', 'Promise', 'Promise'])
        self.assertEqual({p['weight'] for p in chosen['portions']}, {'especially this'})
        rest = room.read(self.key, resume=first['direction'])
        self.assertEqual(rest['portions'][0]['words'], 'ise')
        self.assertFalse(rest['paused'])
        replay = room.read(self.key, replay=first['direction'])
        self.assertEqual(replay['portions'], first['portions'])
        self.assertNotEqual(replay['direction'], first['direction'])
        across = room.read(self.key, skip, pace=11)
        self.assertEqual([p['words'] for p in across['portions']], ['Next debt', 'Pr'])
        finish = room.read(self.key, resume=across['direction'])
        self.assertEqual([p['words'] for p in finish['portions']], ['omise', 'Promise'])
        full = room.read(self.key, [['account', 0]])
        self.assertEqual(full['portions'][0]['words'].encode(), encode(self.reply['body']['result']))
        prior = None
        for entry in room.later(self.key):
            self.assertTrue(verifies(entry, self.key.pub, 'reading-direction'))
            self.assertEqual(entry['body']['prior'], prior)
            self.assertEqual(entry['body']['account'], digest(self.reply))
            prior = digest(entry)
        self.assertEqual(prior, full['direction'])

    def test_one_signed_anchor_reads_the_later_closure_both_blanks_and_standing_offline(self):
        def obligation(label):
            ask = self.offer(self.body(label, delay=45000, window=95000))
            return self.act('requester', 'offer-amends', ask=ask, line='own')['row']
        older = obligation('earlier')
        owed = obligation('stillOpen')
        anchor = obligation('fromHere')
        self.act('requester', 'receive-amends', row=older, conditional=False, invitation=False)
        self.assertFalse(self.s().get('directions', {}).get(self.k('a')))
        room = self.acquire(since={'row': anchor})
        signed = self.reply['body']['result']
        self.assertEqual(signed['answersOwed'], 2)
        self.assertEqual([r['row'] for r in signed['sections']['rows']], [older, anchor])
        self.assertEqual([r['row'] for r in signed['sections']['open']], [owed, anchor])
        chosen = [['rows', 0, 'state'], ['rows', 1, 'state'], ['open', 0, 'closure'],
                  ['open', 1, 'closure'], ['standing', 0]]
        page = room.read(self.key, chosen)
        words = [part['words'] for part in page['portions']]
        self.assertEqual(words[:2], ['fulfilled', 'unresolved'])
        self.assertTrue(all('owes' in line for line in words[2:4]))
        self.assertEqual(words[4].encode(), encode(signed['sections']['standing']))
        acts = self.s()['directions'][self.k('a')]
        self.assertEqual([r['act'] for r in acts], [digest(self.query)])
        self.assertEqual(len(room.later(self.key)), 1)

    def test_signed_reader_omission_and_emphasis_are_attributed_but_forgery_is_not(self):
        self.fact('Promise')
        self.fact('Missed deadline')
        room = self.acquire()
        reader = self.d.keys['reader']
        chosen = room.read(self.key, [['statements', i, 'text'] for i in (0, 1)], reader=reader.pub)
        ref = chosen['direction']
        original = chosen['portions']
        def sign(parts, signer=reader):
            return signer.sign('reading-rendering', dict(direction=ref, rendered=digest(parts)))
        self.assertTrue(room.compare(self.key, ref, original, sign(original)))
        omitted = original[:1]
        emphasized = deepcopy(original)
        emphasized[1]['weight'] = 'urgent'
        for proof in (None, sign(omitted, self.d.keys['firstAid']), sign(original)):
            with self.assertRaises(Invalid):
                room.compare(self.key, ref, omitted, proof)
        self.assertEqual(len(room.later(self.key)), 1)
        for edit in (omitted, emphasized):
            with self.assertRaisesRegex(Invalid, 'differs'):
                room.compare(self.key, ref, edit, sign(edit))
        history = room.later(self.key)
        self.assertEqual(len(history), 3)
        for item, edit in zip(history[1:], (omitted, emphasized), strict=True):
            self.assertTrue(verifies(item, self.key.pub, 'reading-misstatement'))
            self.assertEqual(item['body']['reader'], reader.pub)
            self.assertEqual(item['body']['expected'], digest(original))
            self.assertTrue(verifies(item['body']['proof'], reader.pub, 'reading-rendering',
                                     dict(direction=ref, rendered=digest(edit))))
        self.assertEqual(room.read(self.key, replay=ref)['portions'], original)
        path = self.path.parent/'private-history'
        head = room.save(self.key, path, self.d.pw)
        later = Reading.restore(self.r.pins, self.query, self.reply, self.key, path, self.d.pw, head=head)
        self.assertEqual(later.later(self.key), room.later(self.key))

    def test_each_fragment_keeps_dated_challenges_and_distinguishes_unrelated_words(self):
        root = self.fact('The first statement.')
        self.act('supplier', 'derive', line='own', text='Related statement.', sources=[root],
                 until=wall()+60000, changedFrom=None)
        self.fact('Unrelated statement.')
        token = self.dispute(root, targets=['attribution', 'accounting'])['objection']
        ref = self.inspect()['report']
        self.dispute(ref, targets=['completeness'])
        room = self.acquire(since=0, sections=['statements'], order='forward')
        first = room.read(self.key, [['statements', 1, 'text']], pace=3)
        rest = room.read(self.key, resume=first['direction'])
        for page in (first, rest, room.read(self.key, replay=first['direction'])):
            face = page['portions'][0]
            self.assertEqual(face['dated'], self.reply['body']['result']['dated'])
            self.assertIn('not a live feed', face['dated'])
            self.assertEqual(face['qualifications'], [{'challenges': [
                dict(object=root, targets=['attribution', 'accounting'], disputed=True)]}])
            self.assertEqual(face['accountChallenges'][0]['report'], ref)
            screen = room.screen(self.key, page['direction'])
            self.assertLess(screen.index('accounting'), screen.index(face['words']))
            self.assertTrue(room.compare(self.key, page['direction'], screen))
            with self.assertRaises(Invalid):
                room.compare(self.key, page['direction'], screen.replace('accounting', ''))
        other = room.read(self.key, [['statements', 2, 'text']])
        self.assertFalse(other['portions'][0]['qualifications'])
        self.act('a', 'withdraw-dispute', objection=token)
        fresh = self.acquire()
        updated = fresh.read(self.key, [['statements', 1, 'text']], pace=1)
        mark = updated['portions'][0]['qualifications'][0]['challenges'][0]
        self.assertFalse(mark['disputed'])
        self.assertEqual(mark['ending'], 'withdrawn')
        self.assertEqual(room.read(self.key, replay=first['direction'])['portions'], first['portions'])

    def test_dated_header_keeps_issuer_and_report_scope_without_unselected_marks(self):
        statement = self.fact('Private statement.')
        self.dispute(statement, targets=['accounting'])
        ref = self.inspect()['report']
        self.dispute(ref, targets=['attribution'])
        self.dispute(ref, targets=['completeness'])
        room = self.acquire()
        signed = self.reply['body']['result']
        selection = [['account', 0, 'dated']]
        page = room.read(self.key, selection, show_to=self.k('witness'))
        part = page['portions'][0]
        self.assertEqual(part['words'], signed['dated'])
        self.assertEqual(part['issuedBy'], self.r.pins['services'][0])
        self.assertEqual(part['qualifications'], [])
        self.assertEqual(part['accountChallenges'], [dict(report=ref, scope='own', targets=[
            dict(object=ref, targets=['completeness'], disputed=True)])])
        screen = room.screen(self.key, page['direction'])
        self.assertIn(part['issuedBy'], screen)
        self.assertIn(encode(part['accountChallenges']).decode(), screen)
        for private in (statement, 'Private statement.', 'accounting', 'attribution', 'recheck',
                        self.k('witness'), self.k('a'), signed['reading'], page['direction']):
            self.assertNotIn(private, screen)
        for edit in (screen.replace(part['issuedBy'], ''), screen.replace('"scope":"own"', '')):
            with self.assertRaises(Invalid):
                room.compare(self.key, page['direction'], edit)
        selected = room.read(self.key, [['examinations', 0, 'report']], pace=1)
        self.assertEqual(selected['portions'][0]['qualifications'], [
            {'targets': signed['sections']['examinations'][0]['targets']}])
        self.assertIn('attribution', room.screen(self.key, selected['direction']))

    def test_reverse_dependents_only_keeps_each_request_and_appointment_link(self):
        root = self.fact('Original premise.')
        derived = self.act('supplier', 'derive', line='own', text='Derived premise.', sources=[root],
                           until=wall()+90000, changedFrom=None)['statement']
        clean = self.fact('Unrelated premise.')
        basis = self.fact('Appointment premise.')
        first = self.offer(self.body('first', premises=[derived], delay=30000))
        second = self.offer(self.body('second', premises=[clean], delay=30000))
        appointment = self.act('operator', 'appoint', ask=second, carrier=self.k('courier'),
                               ground='enrolled order', premise=basis)['act']
        token = self.dispute(root, targets=['use'])['objection']
        self.dispute(basis, targets=['accounting'])
        self.dispute(appointment, targets=['attribution'])
        options = dict(since=0, sections=['dependents'], order='reverse')
        room = self.acquire(**options)
        signed = self.reply['body']['result']
        self.assertEqual(set(signed['sections']), {'dependents'})
        links = signed['sections']['dependents']
        self.assertEqual(links[0]['appointment'], appointment)
        expected = {root: ('ask', first, 'use'), derived: ('ask', first, 'use'),
                    clean: ('ask', second, None), basis: ('appointment', appointment, 'accounting')}
        self.assertCountEqual([r['statement'] for r in links], expected.keys())
        for index, link in enumerate(links):
            key = link['statement']
            field, subject, target = expected[key]
            self.assertEqual(link[field], subject)
            marks = [dict(object=basis if key == basis else root, targets=[target],
                          disputed=True)] if target else []
            self.assertEqual(link['warnings'], marks)
            expected_marks = [{'warnings': marks}] if marks else []
            if key == basis:
                expected_marks.append({'disputes': [
                    dict(object=appointment, targets=['attribution'], disputed=True)]})
            page = room.read(self.key, [['dependents', index, field]], pace=1)
            self.assertEqual(page['portions'][0]['words'], subject[:1])
            self.assertCountEqual(page['portions'][0]['qualifications'], expected_marks)
            if key == derived:
                earlier = page
        self.act('a', 'withdraw-dispute', objection=token)
        fresh = self.acquire(**options)
        update = fresh.read(self.key, [earlier['portions'][0]['selection']], pace=1)
        self.assertEqual(update['portions'][0]['qualifications'], [{'warnings': [
            dict(object=root, targets=['use'], disputed=False, ending='withdrawn')]}])
        self.assertEqual(room.read(self.key, replay=earlier['direction'])['portions'], earlier['portions'])

    def test_private_directions_during_a_check_survive_determination_without_a_desk_signal(self):
        case = self.case()
        self.fact('My exact words.')
        room = self.acquire()
        before = encode(self.s())
        saved = self.path.parent/'private-directions'
        away = self.path.parent/'disconnected'
        self.path.rename(away)
        try:
            choice = room.read(self.key, [['statements', 0, 'text']]*2,
                               pace=2, weight='my private reminder')
            head = room.save(self.key, saved, self.d.pw)
            self.assertEqual(head, choice['direction'])
            self.assertNotIn(b'my private reminder', saved.read_bytes())
            self.assertEqual(saved.stat().st_mode & 0o077, 0)
            self.assertNotIn('My exact words.', str(room.later(self.key)))
        finally:
            away.rename(self.path)
        self.assertEqual(encode(self.s()), before)
        finding = self.answer(case)
        self.apply(finding)
        after = encode(self.s())
        restored = Reading.restore(self.r.pins, self.query, self.reply, self.key,
                                   saved, self.d.pw, head=head)
        self.assertEqual(restored.later(self.key), room.later(self.key))
        prior = restored.later(self.key)[0]
        self.assertTrue(verifies(prior, self.key.pub, 'reading-direction'))
        self.assertLessEqual(prior['body']['at'], self.s()['findings'][finding['finding']]['at'])
        self.assertEqual(restored.screen(self.key, head), room.screen(self.key, head))
        self.assertEqual(encode(self.s()), after)
        self.assertNotIn(b'my private reminder', after)
        with self.assertRaises(Invalid):
            Reading.restore(self.r.pins, self.query, self.reply, self.key, saved, self.d.pw,
                            head=digest('a different retained history'))
        changed = bytearray(saved.read_bytes())
        changed[-1] ^= 1
        saved.write_bytes(changed)
        with self.assertRaises(Unavailable):
            Reading.restore(self.r.pins, self.query, self.reply, self.key, saved, self.d.pw)

    def test_named_local_view_shows_only_the_selection_and_issues_no_witness_access(self):
        self.fact('Keep this private.')
        self.fact('Show this entry.')
        room = self.acquire()
        before = encode(self.s())
        files = set(self.path.parent.rglob('*'))
        choice = room.read(self.key, [['statements', 1, 'text']], show_to=self.k('witness'))
        screen = room.screen(self.key, choice['direction'])
        self.assertIn('Show this entry.', screen)
        for private in ('Keep this private.', self.k('witness'), self.k('a'), choice['direction']):
            self.assertNotIn(private, screen)
        self.assertEqual(room.later(self.key)[0]['body']['showTo'], self.k('witness'))
        room.read(self.key, replay=choice['direction'])
        self.assertIsNone(room.later(self.key)[-1]['body']['showTo'])
        for who in ('witness', 'reader', 'firstAid', 'operator', 'custodian', 'b'):
            other = self.d.keys[who]
            with self.assertRaises(Invalid):
                room.later(other)
            with self.assertRaises(Invalid):
                room.screen(other, choice['direction'])
            with self.assertRaises(Invalid):
                room.read(other, [['statements', 1]])
            with self.assertRaises(Invalid):
                Reading(self.r.pins, self.query, self.reply, other)
        self.assertEqual(set(self.path.parent.rglob('*')), files)
        self.assertEqual(encode(self.s()), before)
        self.act('witness', 'account', 'refused', since=0)

    def test_reading_requires_the_exact_personal_reply_and_a_valid_directed_selection(self):
        self.fact('A retained answer.')
        room = self.acquire('da', since=0, sections=['statements'], order='reverse')
        changed = deepcopy(self.reply)
        changed['body']['result']['sections']['statements'][0]['text'] = 'Edited.'
        raw = self.r.receipt(digest(self.query))
        other = self.packet('da', 'account', since=0)
        held = self.packet('da', 'account', since='missing')
        front = self.packet('da', 'account-front')
        for packet, answer in ((self.query, raw), (self.query, changed), (other, self.reply),
                               (held, self.r.response(held)), (front, self.r.response(front))):
            with self.assertRaises(Invalid):
                Reading(self.r.pins, packet, answer, self.key)
        for selection in (['directions', 0], ['statements', True], ['statements', 1],
                          ['statements', 0, 'unknown'], ['routing', 0], ['presentation', 0],
                          ['judgment', 0]):
            with self.assertRaises(Invalid):
                room.read(self.key, [['statements', 0], selection], pace=1)
        self.assertEqual(room.later(self.key), [])
        self.reply['body']['result'].clear()
        chosen = room.read(self.key, [['statements', 0, 'text']])
        chosen['portions'][0]['words'] = 'Edited.'
        history = room.later(self.key)
        history[0]['body']['order'] = []
        self.assertIn('A retained answer.', room.screen(self.key, chosen['direction']))
        self.assertTrue(room.later(self.key)[0]['body']['order'])
