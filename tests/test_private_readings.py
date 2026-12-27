from datetime import datetime, timezone

from authority.client import checked_reply
from authority.codec import digest, encode, wall
from .common import Live, after


class PrivateReadings(Live):
    def configure(self,t):
        t['limits']['notice']=700 if 'rechecks' in self._testMethodName else 30000

    def answer(self,packet,want='ok'):
        signed=self.r.response(packet)
        self.assertEqual(signed['kind'],'caller-reply')
        body=checked_reply(self.r.pins,signed,packet)
        self.assertEqual(body['status'],want,body['reason'])
        return body['result']

    def read(self,who,op,want='ok',**data):
        return self.answer(self.packet(who,op,**data),want)

    def dated(self,result):
        at=result['asOf']
        stamp=datetime.fromtimestamp(at//1000,timezone.utc)
        self.assertIn(f'{stamp:%Y-%m-%d %H:%M:%S}.{at%1000:03d} UTC',result['dated'])
        self.assertEqual(result['notice'],'This is not a live feed.')
        self.assertIn(result['notice'],result['dated'])

    def report(self,who='a'):
        start=self.s()['activation']['seq']
        return self.read(who,'report',line='north',
                         spans=[dict(start=start,end=start,paths=['counter','online'])])

    def use(self,view,want='ok'):
        return self.read('auditor','rely-report',want,report=view['report'],review=view['review'],
                         shown=view['shown'],purpose='Read the local examination.',
                         risk='Other paths remain uncertain.')

    def test_two_rechecks_show_the_reporting_intervals_without_the_private_filing(self):
        issued=self.report()
        self.dated(issued)
        ref=issued['report']
        prior=self.read('auditor','inspect-report',report=ref,kind='reliance')
        hidden=[]
        windows=[]
        for who in ('custodian','backup'):
            observation=dict(perceived='A missing entry witnessed by '+who,basis='Private evidence from '+who)
            packet=self.packet(who,'alert-omission',line='north',report=ref,span=0,**observation)
            token=self.answer(packet)['objection']
            self.assertEqual(token,digest(packet))
            hidden.extend([token,self.k(who),*observation.values()])
            state=self.s()
            self.assertEqual(state['omissionEvidence'][token],observation)
            raw=state['proofs'][ref]['recheck']
            self.assertEqual((raw['objection'],raw['asOf']),(token,self.r.receipt(token)['body']['at']))
            view=self.read('auditor','inspect-report',report=ref)
            self.dated(view)
            check=view['rechecks'][-1]
            self.assertFalse({'objection','asOf','seq'} & check.keys())
            self.assertIn('UTC',check['dated'])
            self.assertIn(check['notice'],check['dated'])
            period=check['observedDuring']
            windows.append(period)
            self.assertLessEqual(period['from'],raw['asOf'])
            self.assertLess(raw['asOf'],period['before'])
            self.assertEqual(period['before']-period['from'],self.t['limits']['notice'])
            self.assertEqual((period['from']-state['activation']['at'])%self.t['limits']['notice'],0)
            earlier=check['findings'][0]['earlier']
            self.assertEqual(earlier['asOf'],issued['asOf'])
            self.assertEqual(earlier['dated'],issued['dated'])
            if who=='custodian':
                first=check
                after(max(0,period['before']+35-wall()))
        self.assertNotEqual(windows[0],windows[1])
        self.assertEqual(view['rechecks'][0],first)
        held=self.use(prior,'held')
        self.dated(held)
        self.assertFalse(held['used'])
        self.assertEqual(held['current'],[dict(disputed=True,targets=['completeness'])]*2)
        relied=self.use(view)
        self.assertEqual(digest(relied['view']),view['shown'])
        self.assertEqual(relied['view']['rechecks'],view['rechecks'])
        self.assertFalse(relied['view']['spans'][0]['justified'])
        owner=self.read('a','account',since=0)
        self.dated(owner)
        records=owner['sections']['examinations']
        self.assertEqual(records,owner['completenessDisputes'])
        self.assertEqual(records[0]['recheck'],view['rechecks'][-1])
        notes=[n for n in owner['sections']['notices'] if n['kind']=='contradiction']
        self.assertEqual(notes,[dict(kind='contradiction',address=ref)]*2)
        other=self.read('b','account',since=0)
        self.assertNotIn(ref.encode(),encode(other))
        self.assertEqual(self.read('b','inspect-report','refused',report=ref),{})
        overlap=self.report('b')
        overlapCopy=self.read('b','inspect-report',report=overlap['report'])
        self.assertFalse(overlapCopy['spans'][0]['justified'])
        self.assertNotIn(ref.encode(),encode([overlap,overlapCopy]))
        for private in hidden:
            self.assertNotIn(private.encode(),encode([owner,other,view,relied,held,overlap,overlapCopy]))

    def test_witness_withdrawal_reports_only_their_own_ending_and_requires_a_new_read(self):
        ref=self.report()['report']
        self.read('a','inspect-report',report=ref,kind='reliance')
        self.read('a','dispute',line='north',subject=ref,targets=['use'],timing='now')
        self.assertFalse(self.read('custodian','inspect-report','refused',report=ref))
        token=self.read('custodian','dispute',line='north',subject=ref,
                        targets=['attribution'],timing='now')['objection']
        old=self.packet('a','change-notices')
        ending=self.read('custodian','withdraw-dispute',objection=token)
        self.assertEqual(ending['history'],[dict(object=ref,targets=['attribution'],
                                                 disputed=False,ending='withdrawn')])
        self.assertFalse(self.answer(old,'held'))
        notices=self.read('a','change-notices')
        self.dated(notices)
        self.assertEqual([row['targets'] for row in notices['notices']],
                         [['use'],['attribution'],['withdrawal']])
        view=self.read('auditor','inspect-report',report=ref)
        self.assertEqual([w['disputed'] for w in view['objections']],[True,False])
        self.assertEqual(view['objections'][1],ending['history'][0])
        self.assertFalse(self.read('custodian','inspect-report','refused',report=ref))

    def test_closing_a_delayed_statement_use_does_not_reveal_linked_challenges(self):
        root=self.fact()
        child=self.read('supplier','derive',line='own',text='A related statement.',
                        until=wall()+50000,changedFrom=None,sources=[root])['statement']
        copy=self.read('reader','retrieve',statement=child,kind='reliance')
        self.read('a','dispute',line='own',subject=root,targets=['accounting'],timing='on use')
        self.read('reader','end-reliance',retrieval=copy['retrieval'])
        token=self.read('custodian','dispute',line='own',subject=child,
                        targets=['premise'],timing='on use')['objection']
        ending=self.read('custodian','withdraw-dispute',objection=token)
        self.assertNotIn(root.encode(),encode(ending))
        self.assertEqual(len(ending['history']),1)
        page=self.read('reader','retrieve',statement=child,kind='reliance')
        self.assertEqual([w['disputed'] for w in page['view']['challenges']],[False,True])
        self.assertEqual(self.read('reader','change-notices')['notices'],[])
        self.assertTrue(next(iter(self.s()['recalls'].values()))['ended'])

    def test_personal_recheck_remains_dated_on_the_question_and_the_return(self):
        ref=self.report()['report']
        options=['none','incomplete','premise disputed','unsure','leave']
        question=self.read('a','ask-set',report=ref,choices=options)
        answer=self.packet('a','answer-set',line='north',question=question['question'],
                           choice='incomplete',respect='A private gap.')
        self.answer(answer)
        visible=self.read('a','ask-set',report=ref,choices=options)
        self.dated(visible)
        personal=visible['frame']['personalRechecks'][0]
        self.assertEqual(personal['earlier']['asOf'],question['asOf'])
        self.assertIn('UTC',personal['dated'])
        self.assertNotIn('personalRechecks',self.read('auditor','inspect-report',report=ref))
        self.read('a','report-loss')
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.read('a','begin-return',epoch=epoch,device=self.k('fresh'),
                          proof=self.device_proof(epoch=epoch))['opening']
        limited=self.read('a','return-copy',opening=opening)
        self.dated(limited)
        self.assertEqual(limited['copy']['asOf'],limited['asOf'])
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        self.d.guard('a','own-return',opening,dict(opening=opening))
        returned=self.read('a','own-return',opening=opening)['account']
        self.dated(returned)
        self.assertEqual(returned['examinations'][0]['recheck'],visible['frame']['rechecks'][0])
        for secret in (digest(answer),'A private gap.'):
            self.assertNotIn(secret.encode(),encode([visible,returned]))

    def test_work_bulletin_date_stays_on_the_same_beat_across_private_actions(self):
        ask=self.offer(self.body(delay=50000,window=110000))
        first=self.read('requester','show-work',ask=ask)
        self.dated(first)
        self.assertEqual(first['asOf'],self.s()['asks'][ask]['at'])
        self.read('a','no',line='own')
        self.assertEqual(self.read('requester','show-work',ask=ask),first)
        self.assertEqual(set(first),{'asOf','dated','notice','state','next'})
