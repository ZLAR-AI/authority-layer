from .common import Live
from authority.codec import encode
from authority.equations import DUPLICATE,canaries


class Repetitions(Live):
    def totals(self,who,expect):
        view=self.act(who,'allowance',line='own')
        self.assertEqual((view['spent'],view['repeatCharges'],view['repeatChargesHeld']),expect)
        self.assertEqual(view['groupingSurcharge'],0)
        return view

    def test_two_signers_repeating_one_request_rederive_only_their_own_prices(self):
        a=self.body('alpha',delay=20000)
        first=self.offer(a)
        second=self.offer({**a,'occurrence':'second','pursuit':[self.k('other')]},who='other')
        third=self.offer({**a,'occurrence':'third','pursuit':[self.k('other')]},who='other')
        self.assertEqual(first,second)
        self.assertEqual(second,third)
        self.totals('requester',(1,0,0))
        self.totals('other',(2,1,0))
        self.totals('da',(3,1,0))
        self.offer(self.body('another',agent='other',delay=21000),who='other')
        self.totals('other',(3,1,0))
        records=self.act('a','group-record',line='own')
        earlier,later=[r for r in records['relations'] if r['purpose']==DUPLICATE]
        self.assertNotEqual(earlier['births'][1],later['births'][1])
        case=dict(line='own',relation=earlier['id'])
        self.act('recipient','challenge-group',**case)
        self.totals('requester',(1,0,0))
        self.totals('other',(3,0,1))
        self.act('requester','commit','held',ask=first,basis='unsettled')
        self.assertFalse(self.s()['entries'])
        stop=self.act('a','no',line='own')['act']
        final=self.act('da','examine-equation',**case)['trace']
        self.assertEqual(final['releasedEquationHolds'],1)
        self.assertEqual(final['before'],final['after'])
        self.assertEqual(final['underChallenge']['disputedUnits'],1)
        self.assertEqual(final['pricing']['disputedUnits'],0)
        self.assertEqual(final['pricing']['repetitionUnits'],1)
        self.assertEqual(final['pricing']['recomputedUnits'],4)
        self.assertEqual(final['pricing']['originalUnits'],4)
        self.assertIn(stop,final['uses'])
        self.assertIn(later['id'],final['neighbors'])
        self.assertEqual(self.s()['no']['own'][self.k('a')],stop)
        self.assertEqual(self.totals('a',(4,1,0))['spent'],4)
        self.assertFalse(self.s()['entries'])

    def test_failed_equation_adds_a_correction_and_finds_later_attempts_without_reopening(self):
        one=self.body('first',delay=2500)
        a=self.approve(one)
        self.enter(a,one)
        before=self.s()['entries']
        two=self.body('other',delay=12000)
        two['batch'][0]['text']=one['batch'][0]['text']
        b=self.offer(two)
        claim=self.act('da','assert-equation',line='own',first=a,second=b,proposal='together')
        case=dict(line='own',relation=claim['relation'])
        self.act('recipient','challenge-group',**case)
        self.enter(a,one,want='refused')
        attempt=self.d.last['request']
        third=self.offer(self.body('further',delay=14000))
        separate=self.act('a','raise-failure',line='own',evidence='another uncertainty')['hold']
        trace=self.act('a','examine-equation',**case)['trace']
        self.assertEqual([trace['before'],trace['after']],['together','separate'])
        self.assertIn(attempt,trace['uses'])
        self.assertIn(third,trace['uses'])
        self.assertEqual(trace['releasedEquationHolds'],1)
        self.assertFalse(trace['priorDecisionReplayed'])
        self.assertIn(separate,self.s()['failures'])
        self.assertEqual(self.s()['entries'],before)
        self.assertEqual(self.totals('requester',(3,0,0))['spent'],3)
        self.assertEqual(trace['pricing']['disputedUnits'],0)
        stored=self.s()['equations'][claim['relation']]
        self.assertFalse(stored['operative'])
        self.assertEqual(len(stored['history']),2)
        self.assertNotIn(attempt,stored['history'][0]['uses'])
        self.assertIn(attempt,stored['history'][1]['uses'])
        reading=self.r.response(self.packet('a','group-record',line='own'))['body']['result']
        self.assertNotIn(self.k('da').encode(),encode(reading))
        self.assertNotIn(separate.encode(),encode(reading))

    def test_canaries_charge_a_missed_copy_and_false_matches_to_the_service_separately(self):
        audit=self.act('a','audit-equations',line='own')
        self.assertEqual(audit['scores'],canaries('own'))
        self.assertEqual(audit['scores']['missed']['rate'],[0,1])
        self.assertEqual(audit['scores']['falseMatches']['rate'],[0,2])
        by_reference=lambda a,b,_:'together' if a['occurrence']==b['occurrence'] else 'separate'
        only_line=lambda a,b,_:'together' if a['line']==b['line'] else 'separate'
        by_reference_scores=canaries('own',by_reference)
        self.assertEqual(by_reference_scores['missed']['rate'],[1,1])
        self.assertEqual(by_reference_scores['falseMatches']['rate'],[2,2])
        self.assertEqual(canaries('own',only_line)['falseMatches']['rate'],[1,2])
        self.assertFalse(self.s()['entries'] or self.s()['manifest'] or self.s()['tickets'])
        saved=[e for e in self.s()['events'] if e['kind']=='service comparison']
        self.assertEqual([r['scores'] for r in saved],[audit['scores']])
