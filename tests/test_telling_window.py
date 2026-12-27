from authority.codec import digest, encode, verifies, wall
from .common import Live, after


class TellingWindow(Live):
    def read(self, who, op, **data):
        packet = self.packet(who, op, **data)
        response = self.r.response(packet)
        self.assertTrue(verifies(response, self.r.pins['services'][0], 'caller-reply'))
        body = response['body']
        self.assertEqual(body['request'], digest(packet))
        self.assertEqual(body['status'], 'ok', body['reason'])
        return body['result']

    def begin(self, device):
        self.act('a', 'report-loss')
        epoch = self.s()['people'][self.k('a')]['epoch']
        return self.act('a', 'begin-return', device=self.k(device), epoch=epoch,
                        proof=self.device_proof(dev=device, epoch=epoch))

    def finish(self, start):
        opening = start['opening']
        after(max(0, start['step']['earliest'] + 5 - wall()))
        self.d.guard('a', 'own-return', opening, dict(opening=opening))
        return self.read('a', 'own-return', opening=opening)['account']

    def test_one_return_shows_new_dependencies_reliance_contradiction_expiry_and_named_debt(self):
        quiet = self.body('Unproposed', delay=2400)
        self.enter(self.approve(quiet), quiet)
        permit = self.body('Permit', delay=4500, window=8000)
        self.approve(permit)
        end = permit['batch'][0]['until']
        road = self.fact('Road open')
        desk = self.fact('Designation of the relief desk')
        forgotten = self.fact('The gate had been secured')
        view = self.read('reader', 'retrieve', statement=desk, kind='reliance')
        case = self.case()
        finding = self.answer(case)['finding']
        self.act('a', 'retire-presentation', event=finding)
        before = self.finish(self.begin('fresh'))
        cut = before['through']
        self.assertLess(before['asOf'], end)
        self.assertEqual([a['state'] for a in before['candidateAnchors']], ['Permit-0', desk])
        self.assertEqual(before['candidateAnchors'][1]['because'], ['retrieved for reliance'])
        self.assertEqual([r['row'] for r in before['open']], ['Permit-0'])
        self.assertFalse(before['findings'][0]['withdrawn'])
        self.assertEqual(before['dependents'], [])
        self.assertEqual({r['id'] for r in before['statements']}, {road, desk, forgotten})

        delivered = self.body('Passage', delay=3000, premises=[road])
        done = self.approve(delivered, by=('fresh',))
        pending = self.body('Restore-the-gate', delay=30000, window=90000, premises=[road])
        pending['batch'][0]['text'] = 'Restore the gate'
        waiting = self.approve(pending, by=('fresh',))
        self.enter(done, delivered)

        opening = self.begin('fresh2')
        used = self.act('reader', 'use-record', statement=desk, retrieval=view['retrieval'],
                        shown=digest(view['view']))
        self.assertEqual(used['shown'], view['view'])
        self.assertLess(view['asOf'], before['asOf'])
        self.assertGreater(used['asOf'], before['asOf'])
        self.dispute(forgotten, who='auditor')
        correction = self.packet('voice', 'correct-finding', finding=finding)
        self.send(correction)
        after(max(0, end + self.t['limits']['tolerance'] + 10 - wall()))
        account = self.finish(opening)

        self.assertEqual(account['head']['interval'], [cut, account['through']])
        self.assertEqual(account['head']['by'], self.r.pins['services'][0])
        self.assertGreater(account['asOf'], end)
        self.assertIn('local collection only', account['coverage'])
        self.assertNotIn('directions', account)
        self.assertNotIn(b'incapacity', encode(account).lower())
        self.assertEqual(account['findings'], [dict(claim=finding,
                         asOf=before['findings'][0]['asOf'], withdrawn=True)])
        self.assertEqual((account['openCount'], account['answersOwed']), (1, 1))
        debt, = account['open']
        self.assertEqual((debt['row'], debt['occurrence'], debt['state']),
                         ('Restore-the-gate-0', 'Restore-the-gate', 'unresolved'))
        self.assertTrue(debt['debt'] and debt['closure'])
        self.assertIsNone(debt['entrySeq'])
        self.assertEqual([(r['row'], r['state']) for r in account['rows']],
                         [('Permit-0', 'expired'), ('Passage-0', 'fulfilled'),
                          ('Restore-the-gate-0', 'unresolved')])
        expired, entry, blank = account['rows']
        self.assertLessEqual(expired['sequence'], cut)
        self.assertGreater(expired['entrySeq'], cut)
        self.assertEqual((expired['observed'], expired['reason']), ('released', 'expired at receiver'))
        self.assertGreater(entry['sequence'], cut)
        self.assertGreater(entry['entrySeq'], entry['sequence'])
        self.assertEqual(blank, debt)
        self.assertEqual([row['premises'][0]['id'] for row in (entry, blank)], [road, road])

        candidates = account['candidateAnchors']
        self.assertEqual([a['state'] for a in candidates],
                         ['Permit-0', road, desk, forgotten, finding, debt['row']])
        self.assertEqual([r['from'] for r in candidates], sorted(r['from'] for r in candidates))
        self.assertEqual({a['state']: set(a['because']) for a in candidates}, {
            'Permit-0': {'expired', 'older commitment changed'}, road: {'dependency', 'consequence'},
            desk: {'reliance'}, forgotten: {'contradiction'},
            finding: {'basis of authority changed'}, debt['row']: {'open row'}})
        self.assertTrue(all(a['from'] < cut for a in candidates[:-1]))
        self.assertGreaterEqual(candidates[-1]['from'], cut)
        self.assertEqual([r['address'] for r in account['notices'] if r['kind'] == 'contradiction'],
                         [forgotten])
        self.assertEqual([r['kind'] for r in self.s()['directions'][self.k('a')]],
                         ['retire-presentation'])

        answer = self.read('fresh2', 'return-account', since=road)
        self.assertEqual(answer['since'], candidates[1]['from'])
        self.assertEqual(answer['sections']['open'], [debt])
        self.assertEqual(answer['sections']['rows'], account['rows'])
        self.assertEqual(answer['sections']['dependents'], account['dependents'])
        links = [r for r in answer['sections']['dependents'] if r['statement'] == road]
        self.assertCountEqual([(r['ask'], r['state']) for r in links if 'ask' in r],
                              [(done, 'closed'), (waiting, 'reserved')])
        self.assertCountEqual([r['row'] for r in links if 'row' in r], ['Passage-0', debt['row']])
        original = self.read('fresh2', 'one-event', event=finding)
        self.assertEqual(original['record']['correction']['act'], digest(correction))
        self.assertTrue(original['record']['withdrawn'])
        self.assertTrue(original['history'])
        earlier = self.read('fresh2', 'account', since='Unproposed-0', sections=['rows'], order='forward')
        first = earlier['sections']['rows'][0]
        self.assertEqual((first['row'], first['state']), ('Unproposed-0', 'fulfilled'))
        self.assertEqual(self.r.receipt(before['edition'])['body']['result']['account']['open'],
                         before['open'])

    def test_return_separates_old_and_new_uses_but_never_drops_an_old_open_duty(self):
        prior = self.fact('Prior designation')
        later = self.fact('Later designation')
        old = self.fact('Challenged before the interval')
        idle = self.fact('A standing record without links')
        def use(id):
            copy = self.read('reader', 'retrieve', statement=id, kind='reliance')
            result = self.read('reader', 'use-record', statement=id, retrieval=copy['retrieval'],
                               shown=digest(copy['view']))
            self.assertEqual(result['shown'],copy['view'])
            return copy
        old_copy = use(prior)
        self.dispute(old, who='auditor')
        self.approve(self.body('bring-forward', delay=45000, window=95000))
        first = self.finish(self.begin('fresh'))
        def reasons(account):
            return {v['state']:v['because'] for v in account['candidateAnchors']}
        continuing = {'bring-forward-0':['open row']}
        self.assertEqual(reasons(first),{prior:['reliance'], old:['contradiction'], **continuing})
        second_opening = self.begin('fresh2')
        use(later)
        second = self.finish(second_opening)
        self.assertEqual(second['since'],first['through'])
        self.assertEqual(reasons(second),{later:['reliance'], **continuing})
        self.assertEqual(second['open'],first['open'])
        self.assertEqual(second['answersOwed'],1)
        self.assertEqual({r['id'] for r in second['statements']},{prior,later,old,idle})
        self.assertTrue(next(r for r in second['statements'] if r['id']==old)['challenges'])
        self.assertFalse([n for n in second['notices'] if n['kind']=='contradiction'])
        self.assertEqual(reasons(self.read('fresh2','account',since=second['through'])['sections']), continuing)
        self.read('reader','use-record',statement=prior,retrieval=old_copy['retrieval'],
                  shown=digest(old_copy['view']))
        current = self.read('a','return-account',since=second['through'])
        self.assertEqual(reasons(current['sections']),{prior:['reliance'], **continuing})
        original = self.read('a','account',since=prior)
        self.assertEqual(reasons(original['sections']),
                         {prior:['reliance'],later:['reliance'],old:['contradiction'],**continuing})
        self.assertEqual(self.r.receipt(first['edition'])['body']['result']['account'],first)
        self.assertEqual(self.r.receipt(second['edition'])['body']['result']['account'],second)

    def test_smaller_arbitrary_cuts_cannot_date_the_private_objection_or_reliance(self):
        earlier = self.fact('First paper')
        challenged = self.fact('Second paper')
        examined = self.fact('For examination alone')
        start = self.read('a','account',since=0)['through']
        self.read('reader','retrieve',statement=examined,kind='examination')
        self.act('operator','scope')
        copy = self.read('reader','retrieve',statement=earlier,kind='reliance')
        self.act('operator','scope')
        self.dispute(challenged,who='auditor',timing='rhythm')
        self.act('operator','scope')
        self.read('reader','use-record',statement=earlier,retrieval=copy['retrieval'],
                  shown=digest(copy['view']))
        last = self.r.audit()['seq']
        def changes(at):
            view=self.read('a','account',since=at,sections=['notices','candidateAnchors'],order='forward')
            section=view['sections']
            short={v['state']:v['because'] for v in section['candidateAnchors']}
            return (short,[n for n in section['notices'] if n['kind']=='contradiction']),view['through']
        expected=({earlier:['reliance'],challenged:['contradiction']},
                  [dict(kind='contradiction',address=challenged)])
        for at in range(start,last+1):
            reading,end=changes(at)
            self.assertEqual(reading,expected)
            for actor in ('reader','auditor'):
                self.assertNotIn(self.k(actor).encode(),encode(list(reading)))
        self.assertEqual(changes(end)[0],({},[]))
        self.dispute(earlier,who='auditor',timing='now')
        self.assertEqual(changes(end)[0],({earlier:['contradiction']},
                                        [dict(kind='contradiction',address=earlier)]))

    def test_a_missed_return_reply_loses_neither_inquiry_nor_the_original_start(self):
        from authority.record import Register, receipt_ok
        first = self.finish(self.begin('fresh'))
        absent = self.fact('The side door was not examined.')
        job = self.body('Outstanding', delay=60000, window=120000)
        self.approve(job, by=('fresh',))
        start = self.begin('fresh2')
        opening = start['opening']
        after(max(0, start['step']['earliest'] + 5 - wall()))
        self.d.guard('a', 'own-return', opening, dict(opening=opening))
        packet = self.packet('a', 'own-return', opening=opening)
        edition = digest(packet)
        self.r.submit(packet)
        self.r = self.d.r = Register(self.path, self.d.pw)
        single = self.read('fresh2', 'one-event', event=absent)
        self.assertEqual(single['history']['text'], 'The side door was not examined.')
        self.assertFalse(single['record']['warning'])
        before = self.read('fresh2', 'account', since=absent)
        self.assertIn(absent, [r['id'] for r in before['sections']['statements']])
        self.assertNotIn(absent, [r['state'] for r in before['sections']['candidateAnchors']])
        self.dispute(absent, who='fresh2')
        after_filing = self.read('fresh2', 'one-event', event=absent)
        self.assertTrue(after_filing['record']['warning'][0]['disputed'])
        cut = {'return': edition}
        for foreign in ({'return': before['reading']}, {'return': self.k('a')}, {'return': []}):
            failure = self.act('fresh2', 'return-account', 'held', since=foreign)
            self.assertFalse(failure['complete'])
        stranger = self.act('b', 'account', 'held', since=cut)
        self.assertFalse(stranger['complete'])
        recovered = self.read('fresh2', 'return-account', since=cut)
        self.assertEqual(recovered['since'], first['through'])
        self.assertEqual(recovered['head']['interval'], [first['through'], recovered['through']])
        self.assertEqual(recovered['answersOwed'], 1)
        self.assertEqual([r['row'] for r in recovered['sections']['open']], ['Outstanding-0'])
        self.assertIn(absent, [r['state'] for r in recovered['sections']['candidateAnchors']])
        self.assertTrue(next(r for r in recovered['sections']['statements'] if r['id']==absent)['challenges'])
        saved = self.r.receipt(edition)
        self.assertTrue(receipt_ok(saved, self.r.pins['services'][0], self.r.book, packet))
        missed = saved['body']['result']['account']
        self.assertEqual(missed['since'], recovered['since'])
        self.assertLess(missed['through'], recovered['through'])
        self.assertEqual(missed['open'], recovered['sections']['open'])
        self.assertNotIn(absent, [r['state'] for r in missed['candidateAnchors']])
        self.assertFalse(self.s()['entries'])
