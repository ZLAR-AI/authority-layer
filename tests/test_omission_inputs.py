from copy import deepcopy
from authority.powers import DUTIES
from authority.terms import ROLES
from authority.enrollment import review_material
from authority.codec import digest, encode, wall
from .common import Live
from .test_grant_limits import GrantHelpers
from tools.withhold import measure


class BeforeElection(Live):
    active=False

    def test_prior_signer_and_person_see_the_same_role_limits_before_duties(self):
        prior=self.r.declare(self.t)
        direct=prior['body']['direct']
        self.assertEqual(direct['roster'],digest(self.t['roles']))
        self.assertEqual(set(direct['functions']),set(ROLES))
        self.assertEqual(direct['functions'],DUTIES)
        self.assertFalse(direct['officeGrants'])
        self.assertIn('witness',direct['loss'])
        changed=deepcopy(self.t)
        changed['roles']['scheduler']=[self.k('other')]
        self.act('prior','propose-setup','refused',terms=changed,declaration=prior)
        p=self.d.setup_offer()
        display=review_material(self.t,self.k('a'))
        summary=display['exitManifest']['direct']
        self.assertEqual(summary,direct)
        self.assertNotIn(self.k('bell').encode(),encode(summary))
        self.assertNotIn(self.k('b').encode(),encode(summary))
        del summary['loss']
        self.act('a','start-setup','refused',proposal=p,material=digest(display))
        view=review_material(self.t,self.k('a'))
        self.act('a','start-setup',proposal=p,material=digest(view))
        self.d.accept(p,skip=('scheduler',))
        self.act('prior','activate','held',proposal=p)
        self.assertIsNone(self.s()['terms'])
        self.assertNotIn(self.k('scheduler'),self.s()['plan']['offers'])


class Cuts(GrantHelpers):
    def test_each_joint_signature_and_each_legitimate_reading_has_a_cut(self):
        for grant,seat in (('one','a'),('other2','b'),('third','c')):
            self.join(grant,seat)
        ids=['one','other2','third']
        proposal=self.act('requester','review-index',ids=ids,index='together')['decision']
        self.act('requester','exercise-index',ids=ids,index='together',review=proposal['occasion'],
                 signatures={self.k(w):self.d.keys[w].sign('joint-index',proposal) for w in ('agent','other')})
        end=wall()+46000
        self.act('da','availability',basis='leave',until=end)
        self.assertEqual(self.act('scheduler','schedule',line='own')['dates'],[end])
        notice=dict(book=self.r.book,recipient=self.k('a'),kind='copied',occurrence='diverted')
        proof=self.d.keys['operator'].sign('diversion-record',notice)
        self.act('da','report-diversion',kind='copied',occurrence='diverted',service=proof)
        self.assertEqual(self.act('operator','service-pressure')['diversionsReported'],1)
        audit=measure(self.r,'joint and reading')
        p=audit['powers']
        for role in ('joint-index@1','joint-index@2','exercise-index'):
            self.assertEqual(p[role]['deliveries'],1)
            self.assertIn('work',p[role]['differences'][0]['change'])
        self.assertIn('acknowledge-diversion.report-diversion',p)
        self.assertIn('confirm-choice.participate', ' '.join(p))
        for role in ('schedule','service-pressure'):
            self.assertIn('access',p[role]['differences'][0]['change'])
        self.assertEqual(len(bytes.fromhex(audit['againstControl'])),audit['pairs'])
        self.assertEqual(audit['timing']['checkedCrossings'],0)
