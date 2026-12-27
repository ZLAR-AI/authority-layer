import shutil
from copy import deepcopy

from authority.codec import digest, verifies, wall
from authority.record import Register
from authority.screen import StopScreen
from .common import Live, after


class StopDuty(Live):
    def configure(self, terms):
        if self._testMethodName == 'test_overlapping_signature_and_entry_times_leave_the_order_open':
            terms['limits'].update(tolerance=350, quiet=450, calm=450, travel=450)

    def prepare(self, delay=2400):
        self.body_data = self.body(delay=delay)
        self.row = self.body_data['batch'][0]
        self.ask = self.offer(self.body_data)
        self.key = self.d.keys['da']
        self.issuer = self.r.pins['services'][0]
        query = self.packet('da', 'review-ask', ask=self.ask)
        reply = self.r.response(query)
        self.screen = StopScreen.from_review(self.r.pins, query, reply, self.row['id'])
        review = reply['body']['result']
        after(max(0, review['step']['earliest'] + 10 - wall()))
        choice = dict(ask=self.ask, review=digest(query), shown=digest(review['view']),
                      until=self.row['until'])
        self.d.guard('a', 'yes', digest(query), choice)
        self.act('da', 'yes', **choice)
        self.act('requester', 'commit', ask=self.ask, basis=review['view']['authority'])

    def read(self, act, claimed=None, register=None):
        result = self.screen.check(self.key, act, (register or self.r).response, claimed)
        self.assertTrue(verifies(result['evidence'], self.issuer, 'caller-reply'))
        self.assertEqual(result['evidence']['body']['result']['stop'], digest(act))
        self.assertEqual(result['evidence']['body']['result']['row'], self.row['id'])
        return result

    def fork(self):
        copy = self.path.parent / 'restored'
        shutil.copytree(self.path, copy)
        return Register(copy, self.d.pw)

    def assurance(self, other, act):
        self.assertEqual(other.response(act)['body']['status'], 'ok')
        result = self.read(act, register=other)
        self.assertEqual(result['state'], 'prevented')
        self.assertTrue(result['recordedStop'])
        self.assertIsNone(result['breach'])
        self.assertEqual(other.audit()['localReplay'], 'matched')
        return result['evidence']

    def test_an_earlier_signature_attributes_entry_without_claiming_transmission_or_breach(self):
        self.prepare()
        act = self.screen.sign(self.key)
        first = self.read(act)
        self.assertEqual(first['state'], 'unconfirmed')
        self.assertLess(first['when'], first['recall']['budgetedSignBy'])
        entry = self.enter(self.ask, self.body_data)
        missing = self.read(act)
        self.assertEqual(missing['state'], 'entered')
        self.assertFalse(missing['recordedStop'])
        self.assertIsNone(missing['signedAt'])
        self.assertIsNone(missing['stopComparedToEntry'])
        self.assertIsNone(missing['breach'])
        self.assertNotIn('inFlight', missing)
        reply = self.r.response(act)
        self.assertTrue(verifies(reply, self.issuer, 'caller-reply'))
        arrival = reply['body']['result']
        history, = arrival['earlierEntries']
        self.assertFalse(history['transmissionEstablished'])
        self.assertIn('unobserved', history['timingBasis'])
        account = self.act('da', 'account', since=0)['sections']
        self.assertEqual(account['events'][0]['entries'], [history])
        late = self.read(act, 'prevented')
        self.assertEqual(late['destination'], self.issuer)
        self.assertEqual(late['stopComparedToEntry'], 'earlier')
        self.assertEqual(late['signedAt'], act['body']['at'])
        self.assertEqual(late['dispositionAt'], entry['effect'])
        self.assertEqual(late['receivedAt'], arrival['received'])
        self.assertLess(late['dispositionAt'], late['receivedAt'])
        self.assertFalse(late['transmissionEstablished'])
        self.assertIn('cannot show when', late['delivery'])
        self.assertIn('before entry', late['delivery'])
        self.assertIsNone(late['breach'])
        self.assertIsNone(late['corrections'][0]['priorReply'])
        self.assertEqual(late['firstUnconfirmed'], first['firstUnconfirmed'])
        original = self.r.receipt(late['firstUnconfirmed']['request'])
        self.assertEqual(original['body']['result']['delivery'], first['delivery'])
        self.assertEqual(original['body']['at'], first['asOf'])
        self.dispute(digest(act), targets=['attribution'])
        again = self.read(act, register=Register(self.path, self.d.pw))
        self.assertEqual(again['challenges'], [dict(object=digest(act), targets=['attribution'],
                                                    disputed=True)])
        self.assertEqual(again['corrections'], late['corrections'])
        self.assertEqual(again['firstUnconfirmed'], first['firstUnconfirmed'])
        self.assertIsNone(again['breach'])
        self.assertEqual(self.inspect()['wholeLocalAccount']['destinationEntries'], 1)

    def test_a_signed_promise_before_entry_names_the_destination_and_survives_dispute(self):
        self.prepare(delay=3400)
        act = self.screen.sign(self.key)
        first = self.read(act)
        promise = self.assurance(self.fork(), act)
        entry = self.enter(self.ask, self.body_data)
        self.assertLess(promise['body']['result']['asOf'] + self.t['limits']['tolerance'], entry['effect'])
        altered = deepcopy(promise)
        altered['body']['result']['asOf'] += 1
        self.assertIsNone(self.screen.check(self.key, act, self.r.response, altered)['evidence'])
        self.assertIsNone(self.read(act)['breach'])
        conflicting = self.read(act, promise)
        self.assertFalse(conflicting['recordedStop'])
        self.assertIsNone(conflicting['breach'])
        self.assertEqual(conflicting['corrections'][0]['priorReply'], digest(promise))
        receipt = self.send(act)
        result = self.read(act)
        self.assertIn('breached', result['delivery'])
        self.assertEqual(result['state'], 'entered')
        self.assertEqual(result['firstUnconfirmed'], first['firstUnconfirmed'])
        self.assertFalse(result['transmissionEstablished'])
        finding = result['breach']
        self.assertEqual(finding['against'], self.issuer)
        self.assertEqual(finding['confirmation'], promise)
        self.assertEqual(finding['enteredAt'], entry['effect'])
        self.assertEqual(finding['receivedHereAt'], receipt['received'])
        self.assertEqual(finding['signedAt'], act['body']['at'])
        self.assertEqual(result['corrections'][0]['priorReply'], digest(promise))
        self.assertEqual(result['access'], first['access'])
        self.assertIn('dispute', result['access'])
        self.assertIn('report', result['access'])
        self.dispute(self.row['id'], targets=['accounting', 'attribution'])
        reopened = Register(self.path, self.d.pw)
        for claimed in (None, promise):
            after_dispute = self.read(act, claimed, reopened)
            self.assertEqual(after_dispute['corrections'], result['corrections'])
            self.assertEqual(after_dispute['breach'], finding)
            self.assertTrue(verifies(after_dispute['breach']['confirmation'], self.issuer, 'caller-reply'))
            self.assertTrue(after_dispute['challenges'][0]['disputed'])
            self.assertEqual(after_dispute['challenges'][0]['object'], self.row['id'])
        notices = self.act('a', 'account', since=0)['sections']['notices']
        self.assertEqual([n['confirmation'] for n in notices if n['kind'] == 'destination breach'],
                         [digest(promise)])
        motion = self.act('da', 'motion', since=0)['events']
        self.assertEqual([m['row'] for m in motion if m['event'] == 'destination breach'], [self.row['id']])
        self.assertEqual(self.inspect()['wholeLocalAccount']['destinationEntries'], 1)
        different = self.screen.sign(self.key)
        self.assertIsNone(self.screen.check(self.key, different, self.r.response, promise)['evidence'])
        self.assertIsNone(self.read(different)['breach'])

    def test_a_confirmation_after_entry_cannot_backdate_a_breach(self):
        self.prepare()
        act = self.screen.sign(self.key)
        other = self.fork()
        entry = self.enter(self.ask, self.body_data)
        after(self.t['limits']['tolerance'] + 10)
        promise = self.assurance(other, act)
        self.send(act)
        result = self.read(act, promise)
        self.assertEqual(result['stopComparedToEntry'], 'earlier')
        self.assertEqual(result['corrections'][0]['priorReply'], digest(promise))
        self.assertGreater(result['corrections'][0]['reportedAt'], entry['effect'])
        self.assertIsNone(result['breach'])
        self.assertIsNone(self.read(act)['breach'])
        later = self.screen.sign(self.key)
        self.send(later)
        account = self.read(later)
        self.assertEqual(account['stopComparedToEntry'], 'later')
        self.assertIn('before you signed', account['delivery'])
        self.assertNotIn('inFlight', account)
        self.assertIsNone(account['breach'])
        self.assertFalse(account['corrections'])

    def test_overlapping_signature_and_entry_times_leave_the_order_open(self):
        self.prepare(delay=4300)
        tolerance = self.t['limits']['tolerance']
        after(max(0, self.row['earliest'] + tolerance + 15 - wall()))
        act = self.screen.sign(self.key)
        entry = self.enter(self.ask, self.body_data, atEntry=False)
        self.assertLessEqual(abs(entry['effect'] - act['body']['at']), tolerance)
        self.send(act)
        answer = self.read(act)
        self.assertEqual(answer['state'], 'entered')
        self.assertEqual(answer['stopComparedToEntry'], 'same interval')
        self.assertIn('too close', answer['delivery'])
        self.assertNotIn('inFlight', answer)
        self.assertFalse(answer['transmissionEstablished'])
        self.assertIsNone(answer['breach'])

    def test_another_signed_entry_turns_a_local_release_into_visible_uncertainty_on_each_read(self):
        self.prepare(delay=4200)
        act = self.screen.sign(self.key)
        other = self.fork()
        self.send(act)
        answer = self.read(act)
        self.assertEqual(answer['state'], 'prevented')
        baseline = self.inspect()
        self.assertEqual(baseline['rows'][0]['state'], 'released')
        ref = baseline['report']
        old = self.act('auditor','inspect-report',report=ref,kind='reliance')
        self.assertTrue(old['spans'][0]['justified'])
        after(max(0,self.row['earliest']+30-wall()))
        delivery = self.packet('courier','deliver',ask=self.ask,row=self.row['id'],content=digest(self.row))
        self.assertEqual(other.submit(delivery)['body']['status'],'ok')
        self.assertEqual(other.submit(act)['body']['status'],'ok')
        entered = self.read(act, register=other)
        self.assertEqual(entered['state'],'entered')
        self.assertEqual(other.audit()['localReplay'],'matched')
        tampered = deepcopy(entered['evidence'])
        tampered['body']['result']['dispositionAt'] += 1
        self.assertIsNone(self.screen.check(self.key,act,self.r.response,tampered)['evidence'])
        self.assertEqual(self.inspect()['wholeLocalAccount']['unresolved'],0)
        for old_answer in (entered['evidence'],None,entered['evidence']):
            local = self.read(act,old_answer)
            self.assertEqual(local['localDisposition'],'prevented')
            self.assertEqual(local['state'],'unconfirmed')
            self.assertEqual(local['otherSignedAnswers'],['entered'])
            self.assertIsNone(local['combinedCount'])
            self.assertIn('incompatible',local['delivery'])
        self.assertEqual(len(self.s()['differentRecords']),1)
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
        recovered = Register(self.path,self.d.pw)
        debt, = recovered.outstanding()['body']['unresolved']
        self.assertIn('conflicting',debt['why'])
        account = self.r.response(self.packet('da','account',since=0))['body']['result']
        self.assertEqual((account['answersOwed'],account['openCount']),(1,1))
        item, = account['sections']['open']
        self.assertEqual(item['state'],'unresolved')
        self.assertEqual(item['localDisposition'],'released')
        self.assertIsNone(item['combinedCount'])
        claim=dict(line='own',row=item['row'],reading=account['reading'],shown=digest(item))
        self.act('b','accept-uncertainty','refused',**claim)
        self.act('a','accept-uncertainty','refused',**claim)
        self.act('da','accept-uncertainty','refused',**dict(claim,shown=digest({})))
        before=self.s()
        consent=self.act('da','accept-uncertainty',**claim)
        self.assertFalse(consent['authority'] or consent['entry'])
        self.act('da','accept-uncertainty','refused',**claim)
        another=self.read(act,register=other)
        self.assertEqual(self.read(act,another['evidence'])['state'],'unconfirmed')
        same=self.act('a','account',since=account['through'])
        self.assertEqual((same['openCount'],same['answersOwed']),(1,0))
        still,=same['sections']['open']
        self.assertEqual(still['accepted']['act'],consent['acceptance'])
        self.assertEqual(still['state'],'unresolved')
        self.assertIsNone(still['combinedCount'])
        self.assertEqual(still['anotherCopy'],['entered'])
        self.assertEqual(still['localDisposition'],'released')
        self.assertEqual(len(recovered.outstanding()['body']['unresolved']),1)
        final=self.s()
        for field in ('authority','manifest','entries','no','exposure','done'):
            self.assertEqual(before[field],final[field])
        self.assertTrue(final['controls']['own']['uncertainEntry'])
        report = self.inspect()
        self.assertEqual(report['wholeLocalAccount']['unresolved'],1)
        self.assertEqual(report['wholeLocalAccount']['destinationEntries'],1)
        self.assertIsNone(report['reconciliation']['combinedCount'])
        self.assertFalse(report['observations'][0]['justified'])
        use = self.act('auditor','rely-report','held',report=ref,review=old['review'],shown=old['shown'],
                       purpose='standing examination',risk='local only')
        self.assertFalse(use['used'])
        new = self.act('auditor','inspect-report',report=ref)
        self.assertFalse(new['spans'][0]['justified'])
        self.assertTrue(new['original'][0]['justified'])
        self.assertIn(self.row['id'],new['spans'][0]['conflictingItems'])
        self.assertEqual(self.act('auditor','change-notices')['notices'][-1]['statement'],ref)
        self.reconsider()
        another = self.body('another',delay=3200)
        self.approve(another,want='held')
        self.assertEqual(self.d.last['reason'],'conflicting signed destination evidence')
        self.assertEqual(recovered.audit()['localReplay'],'matched')
