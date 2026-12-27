from authority.codec import wall
from .common import after
from .test_examiner_edges import Cases


class LateExhibits(Cases):
    def configure(self,t):
        t['limits'].update(pair=6000,evidence=6200)

    def test_citing_late_exhibits_cannot_dispose_of_their_hearings(self):
        opened=self.mark()
        after(max(0,opened['cutoff']+self.t['limits']['tolerance']+40-wall()))
        exhibits=self.evidence('unproven',pair=1)
        self.assertEqual(self.view()['pending'],exhibits)
        first,second=exhibits
        left=self.hearing([first])
        self.paired('unproven',exhibits,want='held')
        self.assertEqual(self.d.last['reason'],'addition pending')
        right=self.hearing([second])
        a=self.response(first,left,first)
        b=self.response(second,right,second)
        for answers in ([],[a],[a,a],[a,dict(b,hearing=left)],[a,dict(b,basis=right)],
                        [a,dict(b,reason=' ')],[a,b,b]):
            held=self.paired('unproven',exhibits,want='held',answers=answers)
            self.assertTrue(held['freeze'])
            self.assertEqual(self.d.last['reason'],'unanswered addition or change')
        state=self.view()
        self.assertFalse(state['conclusions'])
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.assertEqual(state['cutoff'],opened['cutoff'])
        self.paired('unproven',exhibits,answers=[b,a])
        final=self.view()
        self.assertEqual(final['conclusions'][0]['answers'],[b,a])
        self.assertEqual(final['conclusions'][0]['by'],1)
        self.assertFalse(self.s()['controls']['own']['claims'])


class ClassificationHearings(Cases):
    def test_challenge_without_extra_words_still_requires_a_signed_answer(self):
        opened=self.mark()
        evidence=self.evidence('unproven')
        self.paired('unproven',evidence)
        self.claim('I signed that under pressure.')
        prior=self.compare()['classification']
        challenge=self.act('a','challenge-classification',act=self.target,classification=prior)['pending']
        self.paired('unproven',evidence,want='held')
        hearing=self.hearing([challenge])
        self.compare(want='held')
        self.assertEqual(self.d.last['reason'],'full examination required')
        reviewed=self.compare('new matter')
        self.assertFalse(reviewed['changes'])
        reply=self.response(challenge,hearing,evidence[0])
        for answers in ([],[dict(reply,hearing=prior)],[dict(reply,item=prior)]):
            self.paired('unproven',evidence,want='held',answers=answers)
            self.assertEqual(self.d.last['reason'],'unanswered addition or change')
        self.assertEqual(len(self.view()['conclusions']),1)
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.paired('unproven',evidence,answers=[reply])
        self.claim('I signed that under pressure.')
        self.compare()
        self.paired('unproven',evidence)
        completed=self.view()
        self.assertEqual(completed['cutoff'],opened['cutoff'])
        self.assertEqual([r['answers'] for r in completed['conclusions']],[[],[reply],[]])
        self.assertFalse(self.s()['controls']['own']['claims'])
