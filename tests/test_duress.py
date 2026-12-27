from authority.codec import digest, wall
from authority.duress import evaluation
from .common import Live, after


class PairTools(Live):
    def configure(self,t):
        t['limits']['pair']=12000
        t['limits']['evidence']=35000

    def mark(self):
        f=self.act('a','raise-failure',line='own',evidence='one missing local confirmation')
        done=self.reconsider(hold=f['hold'])
        self.target=done['state']
        return self.act('a','claim',act=self.target,words='I signed that under pressure.')

    def view(self):
        return self.act('x0','examination',act=self.target)

    def evidence(self,verdict,pair=0,want='ok'):
        v=self.view()
        result=[]
        for k,kind in enumerate(self.t['criteria'][verdict]):
            item=self.act('x'+str(2*pair+k),'submit-evidence',want,act=self.target,kind=kind,
                    record='signed local observation '+kind,basis=digest(v['preserved'][-1]))
            result.append(item.get('evidence') or item['pending'])
        return result

    def comparison(self,v,judgment='no addition'):
        return [dict(report=r['report'],earlier=v['reports'][0]['report'],
                     excerpt=' '.join([r['words'],*r['details']]),decision=judgment,
                     reason=('This describes the same signature and pressure.' if judgment=='no addition'
                             else 'The report identifies a previously unexamined circumstance.'))
                for r in v['reports'] if r['edition']==v['edition']]

    def paired(self,decision,items,op='conclude-claim',want='ok',pair=None,wrong=False,prior=None,answers=None):
        v=prior or self.view()
        if pair is None:
            pair=v['pair']
        if op=='classify-claim' and answers is None:
            answers=self.comparison(v)
        pkt=evaluation(self.r.book,v['case'],v['edition'],v['record'],op,decision,
                       'compared all signed exhibits and changes',items,answers)
        peer=self.d.keys['x'+str((pair*2+1+int(wrong))%4)].sign('joint-examination',pkt)
        return self.act('x'+str(2*pair),op,want,act=self.target,packet=pkt,second=peer)


class Examiners(PairTools):
    def test_freeze_without_reversal_missing_basis_and_contrary_retained(self):
        info=self.mark()
        self.assertEqual(info['priorActs'],'recorded')
        self.assertEqual(len(self.s()['clearings']),1)
        self.assertTrue(self.s()['controls']['own']['claims'])
        b=self.body()
        a=self.offer(b)
        self.vote(a,b,want='held')
        self.paired('unknown',[],want='held')
        self.paired('unproven',[],want='held')
        self.assertEqual(len(self.view()['cannot']),2)
        items=self.evidence('unproven')
        self.paired('unproven',items,want='refused',wrong=True,pair=0)
        self.paired('proven',items,want='held',pair=1)
        self.assertTrue(self.view()['contrary'])
        self.paired('unproven',items)
        self.assertEqual(len(self.s()['clearings']),1)
        self.assertFalse(self.s()['controls']['own']['claims'])
        self.assertFalse(self.s()['corrections'])
        self.assertEqual(len(self.view()['conclusions']),1)

    def test_silent_first_route_switch_and_new_evidence_after_repeat(self):
        original=self.mark()
        positive=self.evidence('proven',pair=1)
        self.paired('proven',positive,pair=1,want='held')
        v=self.view()
        after(max(0,v['switch']+30-wall()))
        self.assertEqual(self.view()['pair'],1)
        pending=self.view()['pending']
        self.assertEqual(len(pending),1)
        self.paired('admit',pending,'hear-addition',pair=1)
        response=dict(item=pending[0],hearing=self.view()['hearings'][-1]['id'],
                      basis=positive[0],reason='The preserved exhibit supports the earlier warning.')
        self.paired('proven',positive,pair=1,answers=[response])
        self.assertEqual(len(self.s()['corrections']),1)
        self.assertTrue(any(v['cause']=='proven duress' for v in self.s()['failures'].values()))
        again=self.act('a','claim',act=self.target,words='Another document matters.')
        self.assertEqual(original['case'],again['case'])
        self.assertEqual(original['cutoff'],again['cutoff'])
        v=self.view()
        self.assertTrue(v['reviewNeeded'])
        self.paired('proven',positive,want='held')
        reports=[r['report'] for r in v['reports']]
        self.paired('new matter',reports[1:],'classify-claim','refused')
        comparison=self.paired('new matter',reports,'classify-claim',
                               answers=self.comparison(v,'new matter'))
        self.paired('proven',positive,want='held')
        evidence=self.evidence('proven')
        answer=dict(item=comparison['changes'][0],hearing=comparison['classification'],
                    basis=evidence[0],reason='The additional document supports the original account.')
        self.paired('proven',evidence,answers=[answer])
        self.assertEqual(len(self.s()['corrections']),1)
        self.assertEqual(len(self.view()['conclusions']),2)

    def test_repeat_continues_cutoff_challenge_and_no_postclosure_hearing(self):
        old=self.mark()
        evidence=self.evidence('unproven')
        self.paired('unproven',evidence)
        repeat=self.act('a','claim',act=self.target,words='They made me do it.')
        self.assertEqual(repeat['since'],old['since'])
        self.assertEqual(repeat['edition'],2)
        v=self.view()
        self.assertTrue(self.s()['controls']['own']['claims'])
        ids=[r['report'] for r in v['reports']]
        decision=self.paired('no addition',ids,'classify-claim')
        stale=self.view()
        add=self.act('a','challenge-classification',act=self.target,classification=decision['classification'])
        self.paired('unproven',evidence,want='refused',prior=stale)
        self.paired('unproven',evidence,want='held')
        self.paired('admit',[add['pending']],'hear-addition')
        hearing=self.view()['hearings'][-1]['id']
        self.paired('no addition',ids,'classify-claim',want='held')
        self.paired('new matter',ids,'classify-claim')
        self.paired('unproven',evidence,answers=[dict(item=add['pending'],hearing=hearing,
            basis=evidence[0],reason='The signed account supports the earlier comparison.')])
        new=self.act('a','add-to-claim','parked',act=self.target,account='new basis after closure')
        self.assertEqual(new['reliance'],'blocked')
        self.assertIsNone(self.view()['pair'])
        self.paired('admit',[new['pending']],'hear-addition',want='parked',pair=0)
        self.assertEqual(self.d.last['reason'],'u-037')
        self.assertTrue(self.s()['controls']['own']['claims'])

    def test_full_forced_sequence_is_still_indistinguishable_and_false_claim_does_not_erase(self):
        b=self.body(units=31,delay=1550)
        a=self.approve(b)
        self.target=self.s()['asks'][a]['votes'][self.k('a')]['act']
        self.enter(a,b)
        delivered=self.s()['entries']
        self.act('a','claim',act=self.target,words='I was forced.')
        self.assertEqual(self.s()['entries'],delivered)
        self.assertTrue(self.s()['controls']['own']['claims'])
        self.paired('unproven',self.evidence('unproven'))
        self.assertFalse(self.s()['controls']['own']['claims'])
        self.assertEqual(self.s()['entries'],delivered)
        self.assertEqual(delivered[0]['kind'],'fulfilled')
        self.assertEqual(self.act('recipient','read-shelf',row='act1-0')['content'],b['batch'][0]['text'])

    def test_proof_during_reservation_releases_only_before_disclosure(self):
        b=self.body(batch=2,delay=1300)
        a=self.approve(b)
        self.enter(a,b)
        self.target=self.s()['asks'][a]['votes'][self.k('a')]['act']
        self.act('a','claim',act=self.target,words='I was forced.')
        self.enter(a,b,1,want='held')
        self.paired('proven',self.evidence('proven'))
        self.enter(a,b,1,want='refused')
        self.assertEqual([x['kind'] for x in self.s()['entries']],['fulfilled','released'])
        self.assertEqual(self.s()['corrections'][0]['earlierEffects'],['act1-0'])


class Late(PairTools):
    def configure(self,t):
        super().configure(t)
        t['limits'].update(pair=6000,evidence=6200)

    def test_new_evidence_after_fixed_cutoff_must_be_heard(self):
        self.mark()
        after(max(0,self.view()['cutoff']+40-wall()))
        evidence=self.evidence('unproven',pair=1)
        self.paired('unproven',evidence,want='held')
        self.assertEqual(self.d.last['reason'],'addition pending')
        self.paired('admit',evidence,'hear-addition')
        self.assertFalse(self.view()['pending'])
        self.paired('unproven',evidence,want='held')
        hearing=self.view()['hearings'][-1]['id']
        self.paired('unproven',evidence,answers=[dict(item=k,hearing=hearing,basis=k,
                    reason='This admitted account supports the finding.') for k in evidence])
