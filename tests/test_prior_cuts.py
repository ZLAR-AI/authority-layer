import json
from copy import deepcopy

from authority.codec import Invalid, digest, wall
from authority.powers import LOCAL_ONLY
from .common import HOME, Live, after


class Proposals(Live):
    def refused(self, office, names):
        packet = self.packet('prior', 'office-request', office=office, powers=names)
        result = self.send(packet, 'refused')
        self.assertEqual(self.d.last['reason'], 'no service grant')
        self.assertEqual(result, dict(considered=len(names), granted=[], withheld=names, scope=LOCAL_ONLY))
        self.assertEqual(self.r.receipt(digest(packet))['body'], self.d.last)

    def test_all_forty_eight_proposed_services_and_their_endpoints_stay_out_of_office(self):
        names = ('review device courier register direct signer journal checkpoint clock time '
                 'publish delivery notDelivered release released write pair spend reader '
                 'condition successor critical confirm stage cancel privateRead price intake '
                 'present changes manifest appeal stop issuer institution defunct fallback '
                 'caretaker interim continuing instrument harm dispatcher carrier absence '
                 'accept calendar protection').split()
        self.assertEqual(len(set(names)), 48)
        for path in ('', '-0', '-1'):
            chosen = [name + path for name in names]
            self.refused('u-032', chosen)
            proposed = deepcopy(self.t)
            proposed['officePowers'] = chosen
            with self.assertRaises(Invalid):
                self.r.declare(proposed)
        self.refused('u-032', ['archive', 'writer', 'signer', 'in0', 'in1', 'basis0',
                                'basis1', 'out0', 'out1', 'read0', 'read1'])
        self.act('prior', 'parked', 'parked', question='u-032')
        self.assertEqual(self.d.last['reason'], 'u-032')
        self.assertEqual(self.s()['terms'], self.t)
        self.assertFalse(self.s()['entries'])
        first = self.act('bell', 'knock', target=self.k('a'), mode='incapacity')
        self.assertEqual(first['charge'], 0)
        self.assertFalse(first['determination'])
        self.assertEqual(self.case()['check'], first['check'])

    def test_grouped_named_powers_never_become_assignments(self):
        groups = json.loads((HOME/'tests'/'groups.json').read_bytes())
        n, q = groups['first'], groups['second']
        for rows, prefix, width, count in [(n, 'A', 3, 161), (q, 'B', 2, 16)]:
            rows = sorted((r for r in rows if r['id'].startswith(prefix)), key=lambda r:r['id'])
            self.assertEqual([r['id'] for r in rows],
                             [prefix+str(i).zfill(width) for i in range(1, count+1)])
            for status in ('proposed', 'decided', 'parked'):
                names = [r['id']+' / '+r['office']+' / '+r['power'] for r in rows
                         if r['standing'] == status]
                for start in range(0, len(names), 48):
                    self.refused(prefix+' '+status, names[start:start+48])
            self.assertTrue(all(r['standing'] in {'proposed', 'decided', 'parked'} for r in rows))
        s = self.s()
        self.assertEqual(s['terms'], self.t)
        self.assertFalse(s['assignments'] or s['entries'] or s['contracts'] or s['manifest'])

    def test_no_replacement_for_custody_time_private_roles_closure_or_care(self):
        for question, powers in [
            ('u-027', ['checkpoint handoff', 'clock succession', 'continuity certification']),
            ('u-028', ['read one', 'verify conditions', 'exercise inherited hold', 'private confirmation']),
            ('u-029', ['certify vacancy', 'close an institution', 'resolve competing claims']),
            ('u-031', ['establish remaining obligation', 'attest imminent lapse', 'name another keeper'])
        ]:
            self.act('prior', 'parked', 'parked', question=question)
            self.assertEqual(self.d.last['reason'], question)
            self.refused(question, powers)
        h = self.act('a', 'raise-failure', line='own', evidence='missing evidence')['hold']
        self.act('reader', 'describe-clear', 'refused', hold=h, person=self.k('a'))
        self.act('firstAid', 'describe-clear', 'refused', hold=h, person=self.k('a'))
        self.act('nextCare', 'describe-clear', 'refused', hold=h, person=self.k('a'))
        row = self.reconsider(hold=h)
        args = dict(hold=h, person=self.k('a'), state=row['state'], pair=[1, 2])
        for key in ('firstAid', 'keeper', 'operator', 'witness'):
            self.act(key, 'read-statement', 'refused', **args)
        self.assertFalse(self.s()['spentQueries'])
        self.assertEqual(self.act('reader', 'read-statement', **args)['statement'], row['statement'])
        self.assertEqual(self.s()['terms'], self.t)


class Silence(Live):
    def configure(self, t):
        t['lines']['north']['invite'] = 'all'
        a = t['people'][self.k('a')]
        a['incapacity'].update(voices=[self.k('voice'), self.k('voice2')],
                               institutional={self.k('voice'):self.k('voice3')})
        a['death'].update(voices=[self.k('voice3')], custody=[self.k('custodian')])

    def test_personal_demand_without_a_raiser_and_stops_without_a_panel(self):
        self.assertFalse(self.s()['cases'])
        first = self.case()
        self.assertTrue(first['waiting'] and first['examinationAvailable'])
        self.assertFalse(first['knocks'])
        self.assertEqual(self.s()['cases'][first['check']]['raised'], 'personal examination request')
        prior = self.act('bell', 'knock', target=self.k('b'), mode='incapacity')
        second = self.case('b')
        self.assertEqual(second['check'], prior['check'])
        self.assertEqual(second['toProcess'], 1)
        for person, line, op in [('a', 'own', 'no'), ('b', 'north', 'stop')]:
            receipt = self.act(person, op, line=line)
            self.assertEqual(self.s()['no'][line][self.k(person)], receipt['act'])
        for who, case in [('a', first), ('b', second)]:
            reply = self.act(who, 'check-state', check=case['check'])
            self.assertTrue(reply['waiting'])
            self.assertEqual(reply['observations'], 0)
            self.assertIsNone(self.s()['people'][self.k(who)]['absent'])
        self.assertFalse(self.s()['findings'])

    def test_unreceived_death_evidence_then_missing_custody_cannot_displace_earlier_record(self):
        earlier = self.answer(self.case())
        self.apply(earlier)
        person = self.k('a')
        self.assertEqual(self.s()['people'][person]['finding'], earlier['finding'])
        request = self.case(mode='death')
        answer = self.packet('voice3', 'check-answer', **self.reply_data(request))
        self.assertTrue(self.act('a', 'check-state', check=request['check'])['waiting'])
        self.assertEqual(self.s()['people'][person]['absent'], 'incapacity')
        self.act('nextCare', 'describe-reopen', 'held', person=person, line='own')
        newer = self.send(answer)
        self.apply(newer, 'voice3', 'held')
        self.assertEqual(self.d.last['reason'], 'incomplete or exhausted custody')
        self.act('backup', 'transmit', 'refused', consequence=newer['consequence'], text='other route')
        state = self.s()
        self.assertEqual(state['people'][person]['finding'], earlier['finding'])
        self.assertFalse(state['consequences'][newer['consequence']]['handling'])
        self.assertEqual(state['consequences'][newer['consequence']]['state'], 'pending')
        epoch = state['people'][person]['epoch']
        opening = self.act('a', 'begin-return', epoch=epoch, device=self.k('fresh'),
                           proof=self.device_proof(epoch=epoch))['opening']
        self.returning('a', opening)
        self.assertIsNone(self.s()['people'][person]['absent'])

    def test_issuer_silence_confers_no_fallback_and_missing_keepers_do_no_work(self):
        f = self.answer(self.case())
        self.apply(f)
        person = self.k('a')
        for by in ('voice2', 'operator', 'backup'):
            refusal = self.send(self.paid_motion(by,'correct-finding',finding=f['finding']),'refused')
            self.assertTrue(refusal['findingStands'])
            self.assertFalse(refusal['standing'])
        self.assertEqual(self.s()['people'][person]['processing'], 'active')
        self.act('prior', 'parked', 'parked', question='u-029')
        view = self.act('a', 'read-finding', finding=f['finding'])
        self.assertTrue(view['usable'])
        self.assertEqual(view['institutional'], {self.k('voice'):self.k('voice3')})
        self.act('voice3', 'correct-finding', finding=f['finding'])
        self.assertEqual(self.s()['people'][person]['processing'], 'preserve')
        plan = self.t['people'][person]['preservation']
        args = dict(person=person, id=plan['id'], protest=False, instrument=plan['instrument'])
        for by in ('operator', 'backup', 'custodian', 'voice3'):
            self.act(by, 'preserve', 'refused', **args)
        self.assertFalse(self.s()['contracts'] or self.s()['maintenance'])
        wait = self.case()
        self.act('nextCare', 'preserve', 'refused', **args)
        self.assertTrue(self.act('a', 'check-state', check=wait['check'])['waiting'])
        self.assertFalse(self.s()['contracts'] or self.s()['maintenance'])
        self.assertTrue(self.act('keeper', 'preserve', **args)['kept'])
        self.assertEqual(len(self.s()['contracts']), 1)

    def test_missing_confirmation_costs_the_original_window_without_a_substitute(self):
        body = self.body(delay=1550, window=2300)
        ask = self.offer(body)
        review = self.act('da', 'review-ask', ask=ask)
        exact = dict(ask=ask, review=review['review'], shown=digest(review['view']),
                     until=body['batch'][0]['until'])
        after(max(0, review['step']['earliest'] + 10 - wall()))
        self.act('da', 'yes', 'held', **exact)
        self.assertEqual(self.d.last['reason'], 'separate, exact, live confirmation required')
        self.act('requester', 'commit', 'held', ask=ask, basis=review['view']['authority'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
        after(max(0, exact['until'] + 40 - wall()))
        self.act('da', 'yes', 'held', **exact)
        self.assertEqual(self.d.last['reason'], 'presentation changed')
        self.assertEqual(self.s()['asks'][ask]['cause'], 'lapsed')
        self.assertEqual(self.s()['asks'][ask]['state'], 'closed')
        self.assertFalse(self.s()['entries'] or self.s()['manifest'])

    def test_missing_carriage_custody_or_resume_loses_the_window_without_an_entry(self):
        body = self.body(batch=3, delay=3200, window=4250)
        ask = self.approve(body)
        first = self.s()['asks'][ask]['carrier']
        self.assertFalse(self.s()['entries'])
        self.act('second', 'take-custody', 'refused', ask=ask, checkpoint='missing')
        self.assertEqual(self.s()['asks'][ask]['carrier'], first)
        shown = self.act('courier', 'carrier-doors', ask=ask)
        away = self.act('courier', 'carrier-no', ask=ask, choice='step-away',
                        condition='self', shown=digest(shown))
        self.enter(ask, body, 0, 'courier', 'held', atEntry=False)
        self.assertEqual(self.d.last['reason'], 'custody alone is insufficient')
        self.assertFalse(self.s()['entries'])
        self.act('second', 'take-custody', ask=ask, checkpoint=away['checkpoint'])
        self.enter(ask, body, 1, 'second', 'held')
        self.assertFalse(self.s()['entries'])
        after(max(0, body['batch'][0]['until'] + 50 - wall()))
        self.enter(ask, body, 2, 'second', 'refused')
        self.assertEqual([x['kind'] for x in self.s()['entries']], ['released']*3)
        self.assertEqual(self.s()['exposure']['own']['used'], 0)

    def test_appeal_goes_directly_to_the_proceeding_while_the_stand_in_is_silent(self):
        body = self.body(path='online', delay=8000)
        request = self.offer(body)
        self.vote(request, body)
        old = self.s()['asks'][request]['votes'][self.k('a')]['act']
        decision = self.act('a', 'offer-handover', line='north', receiver=self.k('relief'),
                            scope=['pending requests', 'request escalations'], until=wall()+20000, volume=4)
        token = decision['offer']
        self.act('relief', 'accept-handover', offer=token)
        after(max(0, decision['step']['earliest']+8-wall()))
        self.d.guard('a', 'handover', token, {'offer':token})
        self.act('a', 'handover', offer=token)
        appeal = self.act('b', 'appeal', line='north', subject=old, targets=['use'],
                          grounds={'kind':'scope', 'basis':'online'}, sought='check the covered path')
        self.assertFalse(appeal['referralToHolder'])
        self.assertEqual(self.s()['intervals'][token]['state'], 'active')
        self.assertEqual(self.act('b', 'appeal-docket')['items'][0]['appeal'], appeal['appeal'])
        self.act('a', 'recall-handover', offer=token)
        self.assertIn(appeal['appeal'], self.s()['appeals'])
        self.assertEqual(self.act('a', 'appeal-docket')['items'][0]['appeal'], appeal['appeal'])
        self.act('a', 'stop', line='north')
        self.assertFalse(self.s()['asks'][request]['votes'])
        self.assertFalse(self.s()['entries'])

    def test_silent_single_and_joint_reviewers_never_supply_the_missing_choice(self):
        first = self.offer(self.body('single', delay=6000))
        joint = self.offer(self.body('joint', path='online', delay=6000))
        for key in (first, joint):
            self.act('requester', 'commit', 'held', ask=key, basis='unanswered')
            self.assertEqual(self.d.last['reason'], 'each affected signature required')
            self.assertFalse(self.s()['asks'][key]['votes'])
        self.assertCountEqual(self.act('a', 'request-list')['offers'], [first, joint])
        self.assertEqual(self.act('b', 'request-list')['offers'], [joint])
        self.act('b', 'stop', line='north')
        self.assertEqual(self.s()['asks'][joint]['state'], 'closed')
        self.assertEqual(self.s()['asks'][first]['state'], 'asked')
        self.assertFalse(self.s()['entries'] or self.s()['manifest'])
