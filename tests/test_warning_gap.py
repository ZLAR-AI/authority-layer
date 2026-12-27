from authority.codec import digest, wall
from authority.encounters import GAP
from .common import after
from .test_duress import PairTools


class WarningGap(PairTools):
    def configure(self,t):
        super().configure(t)
        t['people'][self.k('a')]['failure']=None

    def supply(self,failure='stand'):
        setup=self.act('a','personal-declarations')['choice']
        epoch=self.act('a','protective-copy',line='own')['epoch']
        start=self.act('a','stage-failure-choice',setup=setup,epoch=epoch,failure=failure)
        choice=start['choice']
        after(max(0,start['step']['earliest']+8-wall()))
        self.d.guard('a','complete-failure-choice',choice['stage'],choice)
        return self.act('a','complete-failure-choice',**choice)['act']

    def scope(self,ref):
        return dict(check=ref['check'],inquiry=ref['inquiry'])

    def warning(self,ref,actor='agent',person='a'):
        return self.packet(actor,'encounter-warning',**self.scope(ref),person=self.k(person),
                           words='The visitors intend to take control.')

    def file(self,ref,proof,actor='a',want='ok'):
        return self.act(actor,'record-warning',want,**self.scope(ref),presentation=proof)

    def read(self,ref,actor='a'):
        return self.act(actor,'check-state',check=ref['check'])

    def fresh(self,ref):
        return dict(self.reply_data(ref)['provenance'],fresh=dict(unprimed=True,
                    warningBasis=ref['encounters']['warningBasis'],
                    discount='A later visit with no warning or arranger present.'))

    def test_warning_before_choice_survives_without_authorizing_examination(self):
        ref=self.case()
        proof=self.warning(ref)
        before=self.s()
        saved=self.file(ref,proof)
        self.assertEqual(saved,dict(warning=digest(proof),deliveryEstablished=False))
        gap=self.read(ref,'voice')
        self.assertFalse(gap['examinationAvailable'])
        self.assertEqual(gap['encounters']['presentations'],[proof])
        self.assertEqual(self.answer(gap,want='held')['caretaker'],'unchanged')
        self.act('voice','intervene','held',check=ref['check'],channel='private',
                 wording='No reply is required.')
        state=self.s()
        for field in ('terms','activation','authority','findings','consequences'):
            self.assertEqual(state[field],before[field])
        check=state['cases'][ref['check']]
        self.assertFalse(check['answers'] or check['interventions'])
        notice=state['motions'][self.k('a')][-1]
        self.assertEqual((notice['presentedBy'],notice['warning'],notice['check']),
                         (self.k('agent'),digest(proof),ref['check']))
        self.supply()
        current=self.read(ref)
        self.assertNotEqual(current['inquiry'],gap['inquiry'])
        self.assertEqual(current['encounters']['presentations'],[proof])
        self.assertEqual(current['costs']['person'],0)
        self.file(current,proof,'voice','refused')
        self.answer(gap,want='refused')
        self.assertEqual(self.answer(current,want='held')['propertyWeight'],0)
        stale=self.answer(current,want='held',provenance=self.fresh(gap))
        self.assertEqual(stale['propertyWeight'],0)
        self.assertFalse(self.s()['findings'])
        finding=self.answer(current,provenance=self.fresh(current))
        included=self.d.last['request']
        row=self.s()['findings'][finding['finding']]
        self.assertEqual(row['included'],[included])
        self.assertEqual(row['history'][-1]['consideredWarnings'],[digest(proof)])

    def test_disputed_choice_accepts_warning_but_no_review_or_reliance_until_lifted(self):
        self.target=self.supply()
        ref=self.case()
        proof=self.warning(ref)
        self.answer(ref,provenance=None,want='held')
        gap=self.d.last['request']
        self.act('bell','knock',target=self.k('a'),mode='incapacity')
        self.assertTrue(self.answer(ref,want='held')['provisional'])
        report=self.d.last['request']
        self.act('a','claim',act=self.target,words='I was forced to choose.')
        self.file(ref,proof,'voice2')
        view=self.read(ref)
        self.assertFalse(view['examinationAvailable'] or view['corroboration'])
        self.assertEqual(view['encounters']['presentations'],[proof])
        self.assertIn(report,[r['act'] for r in view['excluded']])
        review=dict(**self.scope(ref),warning=digest(proof),reports=[report],designed=True,
                    reason='The warning was intended to shape the encounter.')
        self.act('voice2','review-arrangement','refused',**review)
        self.act('voice2','rely-on-encounter','refused',**self.scope(ref),report=gap,name='Rae',risk=GAP)
        self.answer(ref,want='held')
        held=self.read(ref)
        self.assertFalse(held['encounters']['derivations'] or held['encounters']['reliances'])
        self.paired('unproven',self.evidence('unproven'))
        active=self.read(ref)
        self.assertTrue(active['examinationAvailable'])
        self.assertEqual(active['inquiry'],ref['inquiry'])
        self.act('operator','process-knock',check=ref['check'])
        self.act('voice','conclude-check','refused',check=ref['check'],inquiry=ref['inquiry'])
        derivation=self.act('voice2','review-arrangement',**review)['derivation']
        self.assertEqual(derivation['attributedTo'],self.k('agent'))
        self.assertFalse(derivation['included'] or self.s()['findings'])
        self.assertEqual(self.answer(ref,want='held')['propertyWeight'],0)

    def test_delayed_warning_requires_an_issued_inquiry_on_the_same_check_and_person(self):
        initial=self.case()
        other=self.case(mode='death')
        first=self.warning(initial)
        delayed=self.packet('voice','record-warning',**self.scope(initial),
                            presentation=self.warning(initial,'other'))
        bad=[self.warning(other),self.warning(initial,person='b'),self.warning(initial,actor='stranger')]
        for inquiry in (None,other['inquiry'],digest('not issued')):
            bad.append(self.warning(dict(initial,inquiry=inquiry)))
        choice=self.supply()
        interim=self.read(initial)
        middle=self.warning(interim,'requester')
        self.act('a','claim',act=choice,words='My choice was forced.')
        self.target=choice
        self.paired('proven',self.evidence('proven'))
        self.supply('preserve')
        current=self.read(initial)
        self.assertEqual(len({initial['inquiry'],interim['inquiry'],current['inquiry']}),3)
        for packet in bad:
            self.file(current,packet,want='refused')
        for actor in ('agent','b','operator','custodian'):
            self.file(current,first,actor,'refused')
        self.file(dict(current,inquiry=other['inquiry']),first,want='refused')
        self.assertFalse(self.read(current)['encounters']['presentations'])
        self.file(current,first)
        self.send(delayed)
        self.file(current,middle,'voice')
        self.file(current,first,'voice','refused')
        proofs=[first,delayed['body']['data']['presentation'],middle]
        self.assertEqual(self.read(current,'voice2')['encounters']['presentations'],proofs)
        self.assertFalse(self.read(other)['encounters']['presentations'])
        self.assertEqual(self.answer(current,want='held')['propertyWeight'],0)
        self.assertFalse(self.s()['findings'] or self.s()['consequences'])
