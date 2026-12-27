from authority.codec import digest, wall
from .common import after
from .test_duress import PairTools
from . import test_help, test_standing


class DependentPower(PairTools):
    def configure(self,t):
        super().configure(t)
        test_standing.Continuing.configure(self,t)
        test_standing.Combinations.configure(self,t)

    lend=test_help.Help.lend
    renew=test_standing.Continuing.renew
    join=test_standing.Combinations.join

    def report(self,who,ref):
        self.target=ref
        self.act(who,'claim',act=ref,words='This particular signature was compelled.')

    def prove(self):
        self.paired('proven',self.evidence('proven'))
        self.assertTrue(self.s()['claims'][self.target]['proven'])

    def test_frozen_handler_cannot_read_or_file_and_proof_returns_unfinished_work_to_the_holder(self):
        ref=self.offer(self.body('loan',delay=12000))
        k=self.lend(lifetime=18000)
        self.act('requester','escalate-request',ask=ref)
        todo=self.act('relief','support-list',offer=k)
        self.assertEqual(todo['requests'],[ref])
        self.assertEqual(len(todo['escalations']),1)
        before=self.s()['intervals'][k]
        self.report('a',before['act'])
        self.act('relief','support-list','held',offer=k)
        self.act('relief','handle-request','held',offer=k,item=ref,kind='pending requests')
        self.assertEqual(self.s()['intervals'][k],before)
        self.prove()
        self.act('relief','support-list','refused',offer=k)
        self.assertEqual(self.s()['intervals'][k]['state'],'proven duress')
        self.assertEqual(len(self.act('a','escalations')['pending']),1)
        self.assertIn(ref,self.act('a','request-list')['offers'])

    def test_proven_forced_participation_cannot_tip_the_next_combination_or_erase_the_first(self):
        self.join('first','a')
        saved=self.act('b','grant-view',grant='second')
        self.join('second','b')
        target=self.s()['grants']['second']['participation']
        data=dict(ids=['first','second'],signatures={})
        self.act('requester','exercise-index',index='before',**data)
        earlier=self.s()['seats']['before']
        self.report('b',target)
        self.act('requester','exercise-index','held',index='frozen',**data)
        self.assertTrue(self.s()['grants']['second']['active'])
        self.prove()
        self.assertEqual(self.s()['corrections'][-1]['earlierEffects'],['before'])
        self.act('requester','exercise-index','held',index='after',**data)
        self.assertEqual(self.s()['seats'],{'before':earlier})
        self.assertEqual(self.act('requester','combination')['totals']['weight'],2)
        self.act('b','participate','held',grant='second',review=saved['review'],shown=digest(saved['view']))
        self.assertFalse(self.s()['grants']['second']['active'])
        self.join('second','b')
        self.assertNotEqual(self.s()['grants']['second']['participation'],target)
        self.act('requester','exercise-index',index='fresh',**data)
        self.assertEqual(set(self.s()['seats']),{'before','fresh'})

    def test_a_forced_extension_and_one_built_on_it_end_without_refunding_either_use_of_the_lease(self):
        initial=self.s()['instructions']['daily']
        self.renew()
        first=self.d.last['request']
        self.renew()
        self.assertEqual(self.s()['instructions']['daily']['end'],initial['end']+480000)
        self.report('a',first)
        self.assertEqual(self.s()['instructions']['daily']['end'],initial['end']+480000)
        self.prove()
        revised=self.s()['instructions']['daily']
        self.assertEqual(revised['end'],initial['end'])
        self.assertEqual((revised['renewals'],revised['used']),(2,0))
        self.assertEqual([r['event'] for r in revised['history']],['renew','renew','extension set aside'])
        self.assertTrue(revised['stale'])
        self.act('da','confirm-instruction',instruction='daily',terms=initial['sealed'])
        self.renew(want='held')
        self.assertEqual(self.s()['instructions']['daily']['end'],initial['end'])

    def test_a_forced_decision_bearing_appointment_cannot_be_the_basis_of_the_next_vote(self):
        b=self.body('carrier',delay=12000)
        a=self.offer(b)
        ref=self.fact('The first carrier is available.')
        selected=self.act('operator','appoint',ask=a,carrier=self.k('courier'),
                          ground='enrolled order',premise=ref)
        self.assertTrue(selected['decisionBearing'])
        self.report('a',selected['act'])
        self.assertFalse(self.s()['asks'][a]['assignment']['challenged'])
        self.prove()
        self.assertTrue(self.s()['asks'][a]['assignment']['challenged'])
        self.vote(a,b,want='held')
        self.assertFalse(self.s()['asks'][a]['votes'])
        separately=self.act('operator','appoint',ask=a,carrier=self.k('courier'),
                            ground='availability',premise=self.fact('Fresh confirmation.'))
        self.assertNotEqual(separately['act'],selected['act'])
        self.vote(a,b)
        self.assertEqual(len(self.s()['assignments'][a]),2)
