import unittest

from authority.carriage import observation
from authority.codec import Invalid, digest
from authority.practice import Example
from .common import Live


CARDS = ((True, True), (True, True), (True, True), (False, True), (True, None))
BEFORE = 'Correct this private note if it still needs correction.'
AFTER = ('Check the latest private note at both entrances. If the correction is no '
         'longer needed or either reading is missing, stop. A new yes requires a fresh check.')


def scripted_choice(wording, pair):
    clear = 'both entrances' in wording and 'missing' in wording
    return 'fresh look' if clear and all(value is True for value in pair) else 'condition'


class FictionalInputs(unittest.TestCase):
    def test_five_fictional_pairs_compare_wording_without_a_desk(self):
        for wording, expected in (
            (BEFORE, ('condition',) * 5),
            (AFTER, ('fresh look',) * 3 + ('condition', 'condition')),
        ):
            choices = tuple(scripted_choice(wording, pair) for pair in CARDS)
            self.assertEqual(choices, expected)
            for choice in choices:
                practice = Example('everyday')
                answer = 'no' if choice == 'condition' else 'leave'
                result = practice.finish(answer)
                self.assertEqual(result, dict(exercise='complete', answer=answer,
                                              operatingAuthority=False, agent='completed by stopping'))
                with self.assertRaises(Invalid):
                    practice.notice()
                with self.assertRaises(Invalid):
                    practice.finish('leave')


class SyntheticConditions(Live):
    def trial(self, wording, index):
        pair = CARDS[index]
        paths = self.t['lines']['north']['paths']
        self.assertEqual(paths, ['counter', 'online'])
        references = [self.fact(wording, 'north')]
        for path, present in zip(paths, pair, strict=True):
            if present is True:
                references.append(self.fact('The private note still needs correction at ' + path + '.', 'north'))
            else:
                self.assertIsNone(present)
        body = self.body(path='counter', premises=references, delay=4500, window=100000)
        ask = self.approve(body, ('da', 'db'))
        row = body['batch'][0]
        view = self.act('courier', 'carrier-doors', ask=ask)
        self.assertEqual(view['instruction'], body)
        self.assertEqual(view['paths'], paths)
        self.assertIn('step-away', view)
        self.assertIn('stop-objection', view)
        self.assertFalse(view['authority'])
        votes = self.s()['asks'][ask]['votes']
        self.assertEqual(set(votes), {self.k('a'), self.k('b')})

        if scripted_choice(wording, pair) == 'fresh look':
            entry = self.enter(ask, body)
            self.assertEqual(entry['controller'], self.k('courier'))
            self.assertCountEqual(entry['authorizedBy'], [vote['act'] for vote in votes.values()])
            read = self.act('recipient', 'read-shelf', row=row['id'])
            self.assertEqual(read['content'], row['text'])
            self.assertEqual([item['kind'] for item in self.s()['entries']], ['fulfilled'])
            self.assertFalse(self.s()['exposure']['north']['held'])
            return 'entered'

        signed = self.packet('courier', 'carrier-no', ask=ask, shown=digest(view),
                             choice='stop-objection', condition='condition')
        stop = self.send(signed)
        self.assertEqual(stop['choice'], 'stop-objection')
        self.assertEqual(stop['charge'], 0)
        self.assertEqual(stop['demand'], 'awaiting authorizer')
        self.assertFalse(stop['disposition']['authority'])
        objection = digest(signed)
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.assertFalse(self.s()['entries'])
        self.enter(ask, body, want='held', atEntry=False)
        self.assertEqual(self.d.last['reason'], 'custody alone is insufficient')

        proofs = {}
        for path, present in zip(paths, pair, strict=True):
            if present is not True:
                continue
            text = observation('north', path, view['enrolledCondition'], objection)
            proof = self.fact(text, 'north')
            proofs[path] = proof
            result = self.act('supplier', 'recheck-condition', line='north', path=path,
                              fact=proof, objection=objection)
            self.assertEqual(result['allPaths'], set(proofs) == set(paths))

        self.act('second', 'take-custody', 'held', ask=ask, checkpoint=stop['checkpoint'])
        reason = self.d.last['reason']
        state = self.s()
        work = state['asks'][ask]
        self.assertFalse(work['votes'])
        self.assertEqual(work['state'], 'reserved')
        self.assertEqual(state['exposure']['north']['held'], 1)
        self.assertFalse(state['entries'])
        self.act('recipient', 'read-shelf', 'refused', row=row['id'])
        outstanding = state['controls']['north']['conditions']
        if outstanding:
            self.assertEqual(reason, 'unresolved conditions')
            self.assertEqual([item['objection'] for item in outstanding], [objection])
            self.assertEqual(outstanding[0]['proofs'], {'counter': proofs['counter']})
            return 'missing reading'
        self.assertEqual(reason, 'each affected signature required')
        self.assertEqual(work['conditions'][-1]['references'], proofs)
        self.assertEqual(work['conditions'][-1]['objection'], objection)
        return 'new approval required'

    def test_vague_note_instruction_stops_even_with_both_readings(self):
        self.assertEqual(self.trial(BEFORE, 0), 'new approval required')

    def test_clear_note_instruction_with_both_readings_permits_signed_entry(self):
        self.assertEqual(self.trial(AFTER, 0), 'entered')

    def test_clear_note_instruction_cannot_supply_a_missing_reading(self):
        self.assertEqual(self.trial(AFTER, 4), 'missing reading')
