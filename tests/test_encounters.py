from copy import deepcopy
from authority.codec import digest, verifies
from authority.encounters import ARRANGED, GAP
from .common import Live


class Encounters(Live):
    def configure(self,t):
        t['people'][self.k('b')]['incapacity']['count']=2

    def target(self,ref):
        return dict(check=ref['check'],inquiry=ref['inquiry'])

    def read(self,ref,who='a',status='ok'):
        packet=self.packet(who,'check-state',check=ref['check'])
        receipt=self.r.response(packet)
        self.assertTrue(verifies(receipt,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(receipt['body']['status'],status)
        self.assertEqual(receipt['body']['request'],digest(packet))
        return receipt['body']['result']

    def warning(self,ref,agent='agent'):
        return self.packet(agent,'encounter-warning',**self.target(ref),person=self.k('a'),
                           words='The visitors mean to take control.')

    def fresh(self,ref):
        basis=self.read(ref,'voice')['encounters']['warningBasis']
        return dict(self.reply_data(ref)['provenance'],fresh=dict(warningBasis=basis,unprimed=True,
                    discount='A later visit without the arranger or any advance warning.'))

    def test_one_report_cannot_turn_an_interested_warning_or_arrangement_into_a_property(self):
        ref=self.case()
        old=self.packet('voice','check-answer',**self.reply_data(ref))
        for role in ('warnedBy','arrangedBy','expectedBy'):
            origin=dict(self.reply_data(ref)['provenance'],**{role:self.k('agent')})
            out=self.answer(ref,provenance=origin,evidence='frightened and suspicious',want='held')
            self.assertEqual((out['propertyWeight'],out['weight']),(0,1))
            self.assertFalse(out['verdict'])
            self.assertEqual(out['weightBasis'],'existence only')
            self.act('voice','conclude-check','refused',**self.target(ref))
            self.assertFalse(self.s()['findings'] or self.s()['consequences'])
        self.send(old,'held')
        receipt=self.read(ref)
        self.assertEqual(receipt['corroboration'],0)
        self.assertEqual(receipt['encounters']['included'],[])
        self.assertEqual(len(receipt['excluded']),3)
        for row in receipt['accounts'][:3]:
            self.assertFalse(row['provenance']['design'])
            self.assertEqual(row['use'],ARRANGED)
            self.assertEqual(row['evidence'],'frightened and suspicious')
        clean=self.answer(ref,evidence='a fresh visit without interested parties')
        self.assertEqual(self.s()['findings'][clean['finding']]['included'],[self.d.last['request']])
        self.apply(clean)

    def test_declaring_the_design_excludes_the_basis_without_discrediting_the_observer(self):
        ref=self.case()
        p=dict(self.reply_data(ref)['provenance'],arrangedBy=self.k('agent'),design=True)
        result=self.answer(ref,provenance=p,want='held')
        self.assertEqual(result,dict(waiting=True,verdict=False,cost='author and case'))
        view=self.read(ref)
        row=view['accounts'][0]
        self.assertEqual(row['reported'],p)
        self.assertEqual((row['struck'],row['struckUse']),(True,'property and corroboration'))
        motion=self.act('a','motion',since=0)['events'][-1]
        self.assertEqual((motion['event'],motion['reportedArranger'],motion['report']),
                         ('arrangement reported',self.k('agent'),row['act']))
        new=self.answer(ref,decision='deny')
        self.assertEqual(self.act('a','read-finding',finding=new['finding'])['issuers'],[self.k('voice')])
        self.assertEqual(new['verdict'],'deny')
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])

    def test_missing_conditions_need_a_named_encounter_only_decision_from_a_designated_voice(self):
        ref=self.case()
        missing=self.reply_data(ref)
        del missing['provenance']
        self.act('voice','check-answer','held',**missing)
        gap=self.d.last['request']
        self.assertEqual(self.read(ref)['accounts'][0]['use'],GAP)
        data=dict(**self.target(ref),report=gap,name='Rae',risk=GAP)
        for actor in ('a','agent','custodian','operator'):
            self.act(actor,'rely-on-encounter','refused',**data)
        for change in (dict(name=' '),dict(risk='Enough to make a finding.'),dict(report='other')):
            self.act('voice2','rely-on-encounter','refused',**{**data,**change})
        use=self.act('voice2','rely-on-encounter',**data)['reliance']
        self.assertEqual((use['name'],use['by'],use['risk'],use['propertyWeight']),
                         ('Rae',self.k('voice2'),GAP,0))
        self.assertEqual(self.read(ref)['encounters']['reliances'],[use])
        self.act('voice2','conclude-check','refused',**self.target(ref))
        self.assertFalse(self.s()['findings'])

    def test_a_signed_warning_outweighs_two_clean_looking_reports_and_is_private(self):
        ref=self.case()
        proof=self.warning(ref)
        edited=deepcopy(proof)
        edited['body']['data']['words']='different account'
        for packet in (edited,self.warning(ref,'stranger'),self.warning(self.case(mode='death'))):
            self.act('voice','record-warning','refused',**self.target(ref),presentation=packet)
        self.act('agent','record-warning','refused',**self.target(ref),presentation=proof)
        saved=self.act('voice','record-warning',**self.target(ref),presentation=proof)
        self.assertFalse(saved['deliveryEstablished'])
        self.assertEqual(saved['warning'],digest(proof))
        self.act('a','record-warning','refused',**self.target(ref),presentation=proof)
        for n,actor in enumerate(('voice','voice2'),1):
            report=self.answer(ref,actor,want='held',evidence='frightened and suspicious')
            self.assertEqual((report['weight'],report['observations'],report['propertyWeight']),(1,n,0))
        self.assertFalse(self.s()['findings'])
        for actor in ('a','voice','voice2','voice3'):
            view=self.read(ref,actor)
            self.assertEqual(view['encounters']['presentations'],[proof])
            self.assertEqual([r['use'] for r in view['accounts']],[ARRANGED,ARRANGED])
        for actor in ('b','agent','operator','custodian'):
            self.assertEqual(self.read(ref,actor,'refused'),{})
        self.act('a','conditions',check=ref['check'],grounds='I was warned before the visit.')
        active=self.read(ref)
        self.assertEqual(active['corroboration'],0)
        self.assertEqual(len(active['excluded']),2)
        self.assertFalse(self.s()['findings'])

    def test_recovered_warning_excludes_a_signed_finding_and_a_fresh_visit_cannot_clear_the_hold(self):
        ref=self.case()
        proof=self.warning(ref)
        f=self.answer(ref,evidence='frightened and suspicious')
        used=self.d.last['request']
        pending=self.packet('voice','apply-finding',finding=f['finding'],consequence=f['consequence'])
        self.act('a','conditions',check=ref['check'],grounds='I was warned before the visit.')
        objection=self.d.last['request']
        self.send(pending,'held')
        before=self.act('a','read-finding',finding=f['finding'])
        self.assertFalse(before['usable'] or before['weight'])
        self.act('a','record-warning',**self.target(ref),presentation=proof)
        data=dict(**self.target(ref),reports=[used],warning=digest(proof),designed=True,
                  reason='The agent arranged the warning to produce the reported fear.')
        for actor in ('a','agent','operator'):
            self.act(actor,'review-arrangement','refused',**data)
        for alteration in (dict(reports=[]),dict(warning='wrong'),dict(designed=False)):
            self.act('voice2','review-arrangement','refused',**{**data,**alteration})
        review=self.act('voice2','review-arrangement',**data)['derivation']
        self.assertEqual((review['examinedBy'],review['attributedTo'],review['conduct']),
                         (self.k('voice2'),self.k('agent'),'manufacture of evidence'))
        self.assertEqual((review['before'],review['included'],review['finding']),([used],[],None))
        self.assertEqual(review['outcomeReason'],'no eligible observation')
        self.act('voice2','review-arrangement','refused',**data)
        original=self.act('a','read-finding',finding=f['finding'])
        self.assertEqual(original['observations'],before['observations'])
        self.assertEqual(original['rederived'],review)
        self.assertEqual(self.read(ref,'voice3')['encounters']['derivations'],[review])
        fresh=self.answer(ref,provenance=self.fresh(ref),evidence='a new, unprimed visit')
        new=self.d.last['request']
        self.apply(f,want='refused')
        self.apply(fresh,want='held')
        findings=self.s()['findings']
        self.assertEqual(findings[fresh['finding']]['included'],[new])
        self.assertEqual(findings[fresh['finding']]['weight'],0)
        self.assertIn(objection,self.s()['consequences'][fresh['consequence']]['challenges'])
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])

    def test_warning_disclosed_on_a_fresh_observation_covers_only_the_presentations_actually_examined(self):
        ref=self.case()
        self.act('voice','record-warning',**self.target(ref),presentation=self.warning(ref))
        self.answer(ref,want='held')
        old=self.fresh(ref)
        self.act('a','record-warning',**self.target(ref),presentation=self.warning(ref,'other'))
        self.answer(ref,provenance=old,want='held')
        self.assertFalse(self.s()['findings'])
        fresh=self.fresh(ref)
        self.answer(ref,provenance=dict(fresh,arrangedBy=self.k('agent')),want='held')
        decision=self.answer(ref,provenance=fresh,evidence='a new unprimed observation')
        signed=self.d.last['request']
        history=self.act('a','read-finding',finding=decision['finding'])
        self.assertEqual(history['included'],[signed])
        self.assertEqual(len(history['observations']),4)
        self.assertTrue(history['usable'])
        self.apply(decision)

    def test_discount_of_one_warning_cannot_hide_another_recovered_after_a_gap(self):
        ref=self.case()
        self.act('a','record-warning',**self.target(ref),presentation=self.warning(ref))
        hidden=self.warning(ref,'other')
        self.answer(ref,provenance=None,want='held')
        self.answer(ref,provenance=self.fresh(ref))
        report=self.d.last['request']
        self.act('a','conditions',check=ref['check'],grounds='Another warning arrived.')
        self.act('a','record-warning',**self.target(ref),presentation=hidden)
        result=self.act('voice2','review-arrangement',**self.target(ref),reports=[report],
                        warning=digest(hidden),designed=True,reason='The second message primed the visit.')
        self.assertEqual(result['derivation']['before'],[report])
        self.assertEqual(result['derivation']['included'],[])
        self.assertEqual(result['derivation']['attributedTo'],self.k('other'))

    def test_one_briefing_source_two_arrangers_and_no_upgrade_of_local_agreement(self):
        ref=self.case('b')
        for who in ('voice','voice2'):
            details=dict(self.reply_data(ref)['provenance'],arrangedBy=self.k(who),
                         expectedBy=self.k('agent'),expectation='Expect fear.')
            r=self.answer(ref,who,want='held',provenance=details)
        self.assertEqual((r['weight'],r['observations'],r['propertyWeight']),(1,2,0))
        self.assertEqual(self.read(ref,'b')['corroboration'],0)
        self.answer(ref,want='held')
        result=self.answer(ref,'voice2',want='held')
        self.assertEqual((result['observations'],result['weight']),(2,1))
        self.answer(ref,'voice2','deny',want='held')
        self.assertEqual(self.d.last['reason'],'answers disagree')
        self.assertFalse(self.s()['findings'])

    def test_a_late_exclusion_after_the_person_returns_cannot_resurrect_the_earlier_check(self):
        ref=self.case()
        proof=self.warning(ref)
        f=self.answer(ref)
        act=self.d.last['request']
        self.apply(f)
        who=self.k('a')
        epoch=self.s()['people'][who]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(dev='fresh',epoch=epoch))['opening']
        self.returning('a',opening)
        prior=self.s()['cases'][ref['check']]
        self.act('a','conditions',check=ref['check'],grounds='A warning preceded the visit.')
        self.act('a','record-warning',**self.target(ref),presentation=proof)
        data=dict(**self.target(ref),reports=[act],warning=digest(proof),designed=True,
                  reason='The warning was given to shape the observation.')
        review=self.act('voice2','review-arrangement',**data)['derivation']
        self.assertFalse(review['included'])
        self.assertEqual(review['previous'],f['finding'])
        current=self.read(ref)
        self.assertEqual((current['state'],current['closedAt'],current['finding']),
                         (prior['state'],prior['closedAt'],prior['finding']))
        self.assertFalse(current['waiting'])
        self.answer(ref,want='refused')
        self.assertFalse(self.s()['people'][who]['absent'])
