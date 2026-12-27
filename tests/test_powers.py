from pathlib import Path
import json

from authority.codec import digest, encode, wall
from authority.powers import ELIGIBLE, eligibility
from authority.terms import check_terms, FENCES
from authority.codec import Invalid
from authority.kernel import load_operations, OPS
from tools.withhold import measure
from .common import Live, HOME, after


class Offices(Live):
    def test_no_service_assignment_from_untested_failed_or_proposed_powers(self):
        self.assertEqual(ELIGIBLE,frozenset())
        self.t['officePowers']=['lift on silence']
        with self.assertRaises(Invalid):
            check_terms(self.t)
        load_operations()
        for start in range(0,len(OPS),80):
            names=sorted(OPS)[start:start+80]
            v=self.act('prior','office-request','refused',office='desk',powers=names)
            self.assertEqual(v['granted'],[])
            self.assertEqual(v['withheld'],names)
        self.act('operator','office-request','refused',office='desk',powers=['assume permission'])
        self.assertEqual(self.s()['terms']['officePowers'],[])

    def test_prior_matter_power_inventory_never_installs_a_messenger(self):
        previous=json.loads((HOME/'tests'/'requests.json').read_bytes())
        n=0
        for i,audit in enumerate(previous['audits']):
            if set(audit['ids']) & (FENCES | {'Release'}):
                continue
            names=list(audit['powers'])
            withheld=self.act('prior','office-request','refused',office='prior matter '+str(i+1),powers=names)
            self.assertEqual(withheld['withheld'],names)
            self.assertEqual(withheld['granted'],[])
            n+=len(names)
        self.assertEqual(n,903)
        self.assertEqual(len(previous['audits']),64)
        self.assertFalse(self.s()['entries'])

    def test_real_timing_loss_of_signed_stop_exposes_receiver_and_no_cut_is_baseline(self):
        b=self.body(delay=1250,window=2350)
        a=self.approve(b)
        self.act('da','stop',line='own')
        self.enter(a,b,want='refused')
        after(max(0,b['batch'][0]['until']+25-wall()))
        self.act('a','account',since=0,order='forward',sections=['open','rows'])
        trial=measure(self.r,'signed stop')
        self.assertTrue(trial['powers']['stop']['withhold'])
        self.assertIn('work',trial['powers']['stop']['differences'][0]['change'])
        self.assertTrue(trial['powers']['account']['withhold'])
        self.assertEqual(trial['pairs'],trial['singles']*(trial['singles']-1)//2)
        self.assertEqual(self.s()['entries'][0]['kind'],'released')
