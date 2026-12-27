from unittest.mock import patch

from authority import account
from authority.codec import digest, encode, wall
from authority.kernel import decide
from authority.record import sample, valid_packet
from tools.withhold import source
from .common import Live, after
from .test_standing import earlier


OPTIONS=['none','incomplete','premise disputed','unsure','leave']


class OmissionDefect(Live):
    def configure(self,t):
        now=wall()
        for name,who in (('daily','a'),('separate','b')):
            terms=dict(id=name,person=self.k(who),operator=self.k('requester'),line='north',
                       recipient=self.k('recipient'),description='Put a note in the collection.',
                       end=now+300000,idle=120000,cap=6,count=3,each=2,
                       lease=None,parent=None,**{'from':now})
            t['existing']['instructions'][name]=earlier(self.d,who,'instruction',terms)

    def detached(self,state,packet,event=None):
        self.assertTrue(valid_packet(packet,self.r.book))
        clocks=sample() if event is None else event['clocks']
        arrival=clocks[0] if event is None else event['arrival']
        state,receipt,_=decide(state,packet,arrival,clocks,None)
        self.assertEqual(receipt['status'],'ok',receipt['reason'])
        return state,receipt['result']

    def confirm(self,who,name):
        p=self.packet(who,'confirm-instruction',instruction=name,terms=self.s()['instructions'][name]['sealed'])
        self.send(p)
        return digest(p)

    def test_omitted_signed_instruction_is_the_registers_defect_on_the_exact_question(self):
        earlier_act=self.confirm('a','daily')
        hidden=self.confirm('da','daily')
        start=self.s()['authority'][hidden]['seq']
        other=self.confirm('b','separate')
        visible=self.confirm('a','daily')
        report=self.inspect('north',low=start)
        ref=report['report']
        later=self.confirm('a','daily')
        ask=self.packet('a','ask-set',report=ref,choices=OPTIONS)
        state=self.s()
        offered=account.offered_acts(state,state['proofs'][ref])
        self.assertEqual([r['act'] for r in offered],[hidden,visible])
        live=self.send(ask)
        _,events=source(self.r)
        entry=events[-1]
        self.assertEqual(entry['act'],ask)
        with patch.object(account,'offered_acts',return_value=offered[1:]):
            state,question=self.detached(state,ask,entry)
        self.assertEqual([r['act'] for r in question['frame']['personalActs']],[visible])
        self.assertNotIn(hidden.encode(),encode(question))
        answer=self.packet('a','answer-set',line='north',question=question['question'],
                           choice='incomplete',respect='An act I signed is missing.')
        self.assertNotIn(hidden.encode(),encode(answer))
        state,position=self.detached(state,answer)
        self.assertFalse(position['admission'] or position['withdrawal'])
        after(max(0,state['people'][self.k('a')]['readAfter']+2-wall()))
        state,view=self.detached(state,self.packet('a','inspect-report',report=ref))
        self.assertEqual(view['original'],report['observations'])
        check=view['personalRechecks'][0]
        self.assertEqual(check['earlier']['offered'],[visible])
        self.assertLess(check['earlier']['seq'],check['seq'])
        self.assertEqual(len(check['defects']),1)
        defect=check['defects'][0]
        self.assertEqual((defect['item'],defect['attributedTo'],defect['maker']),
                         (hidden,'system',report['maker']))
        self.assertEqual((defect['frame'],defect['trigger']),(digest(ask),digest(answer)))
        self.assertEqual([(r['kind'],r['instruction']) for r in check['recovered']],
                         [('confirm-instruction','daily')])
        self.assertFalse(check['decision'])
        self.assertIn('debt',view['spans'][0])
        self.assertEqual(view['rechecks'][0]['findings'][0]['defects'],[])
        state,reader=self.detached(state,self.packet('auditor','inspect-report',report=ref))
        self.assertTrue(reader['objections'][0]['disputed'])
        for private in (visible,hidden,other,earlier_act,later,'An act I signed is missing.'):
            self.assertNotIn(private.encode(),encode(reader))
        self.assertEqual([r['act'] for r in live['frame']['personalActs']],[hidden,visible])
        self.send(answer)
        current=self.act('a','inspect-report',report=ref)
        self.assertEqual(current['personalRechecks'][0]['defects'],[])
        self.assertTrue(current['objections'][0]['disputed'])
        self.assertEqual(self.r.receipt(digest(ask))['body']['result'],live)
        self.assertEqual(self.s()['instructions']['daily']['confirmed'],later)

    def test_broader_search_finds_the_other_path_without_charging_a_defect(self):
        batch=self.body('onlineOnly',path='online',delay=40000,window=90000)
        self.approve(batch,('da','db'))
        self.act('a','no',line='north')
        prior=self.inspect('north',paths=['counter'])
        ref=prior['report']
        question=self.act('a','ask-set',report=ref,choices=OPTIONS)
        self.assertEqual(question['frame']['personalActs'],[])
        self.act('a','answer-set',question=question['question'],line='north',choice='none')
        current=self.act('a','inspect-report',report=ref)
        check=current['rechecks'][0]['findings'][0]
        self.assertEqual(current['original'],prior['observations'])
        self.assertEqual(check['earlier']['paths'],['counter'])
        self.assertTrue(check['earlier']['gaps'])
        self.assertEqual(check['paths'],['counter','online'])
        self.assertEqual(check['gaps'],[])
        self.assertEqual(check['omitted'],['onlineOnly-0'])
        self.assertEqual(check['omittedCommitments'],['onlineOnly-0'])
        self.assertEqual({d['kind'] for d in check['additionalCoverage']},{'commitment','entry'})
        self.assertEqual((check['defects'],check['responsible']),([],'unresolved'))
        self.assertEqual(current['personalRechecks'][0]['defects'],[])
        self.assertIn('debt',current['spans'][0])

    def promise(self,name):
        ask=self.offer(self.body(name,delay=40000,window=90000))
        return self.act('requester','offer-amends',line='own',ask=ask)['row']

    def close(self,row):
        self.act('requester','receive-amends',row=row,conditional=False,invitation=False)

    def test_later_evidence_in_an_unfinished_interval_is_never_an_earlier_omission(self):
        first=self.promise('first')
        prior=self.inspect(high=self.s()['seq']+100)
        self.assertFalse(prior['observations'][0]['justified'])
        self.assertEqual(prior['observations'][0]['booked'],[first])
        self.close(first)
        later=self.promise('added')
        self.act('custodian','alert-omission',report=prior['report'],line='own',span=0,
                 perceived='A credit was absent.',basis='I was there.')
        current=self.act('a','inspect-report',report=prior['report'])
        check=current['rechecks'][0]['findings'][0]
        self.assertEqual(check['earlier']['seen'],[])
        self.assertEqual(check['seen'],[first])
        self.assertEqual({(x['kind'],x['item']) for x in check['later']},
                         {('entry',first),('commitment',later)})
        self.assertTrue(all(x['seq']>prior['through'] for x in check['later']))
        self.assertFalse(check['omitted'] or check['omittedCommitments'] or check['defects'])
        self.assertEqual(check['responsible'],'unresolved')
        self.assertEqual(current['original'],prior['observations'])
        self.assertNotIn(self.k('custodian').encode(),encode(current))
        self.assertNotIn(b'I was there.',encode(current))

    def test_partial_correction_preserves_the_struck_zero_and_the_unanswered_commitment(self):
        settled=self.promise('answered')
        self.close(settled)
        start=self.s()['entries'][0]['seq']
        open_row=self.promise('owed')
        end=self.s()['seq']
        issue=self.packet('a','report',line='own',spans=[
            dict(start=start,end=end,paths=['desk']),dict(start=end,end=end,paths=['desk'])])
        state=self.s()
        live=self.send(issue)
        self.assertEqual(live['observations'][0]['seen'],[settled])
        self.assertEqual(live['observations'][0]['booked'],[open_row])
        ref=live['report']
        concern=dict(line='own',report=ref,span=0,perceived='A credit is missing.',basis='I saw it.')
        alert=self.packet('auditor','alert-omission',**concern)
        receipt=self.send(alert)
        second=self.act('custodian','alert-omission',**concern)
        for who,notice in [('auditor',receipt),('custodian',second)]:
            self.act(who,'withdraw-dispute',objection=notice['objection'])
        events=source(self.r)[1][end:]
        self.assertEqual(events[0]['act'],issue)
        self.assertEqual(events[1]['act'],alert)
        original=account.examine
        def defective_span(s,line,lo,hi,paths):
            result=original(s,line,lo,hi,paths)
            if lo==start:
                result.update(seen=[],observed=0,booked=[],
                              statement='No effect entered these examined paths in this span.')
            return result
        with patch.object(account,'examine',defective_span):
            state,prior=self.detached(state,issue,events[0])
        zero=prior['observations'][0]
        self.assertTrue(zero['justified'])
        self.assertEqual(zero['observed'],0)
        state,receipt=self.detached(state,alert,events[1])
        self.assertFalse(receipt['decision'])
        view=account.reading(state,ref)
        correction=view['rechecks'][0]['findings'][0]
        self.assertEqual(correction['omitted'],[settled])
        self.assertEqual(correction['omittedCommitments'],[open_row])
        self.assertEqual(correction['responsible'],'register')
        self.assertEqual([(d['kind'],d['item']) for d in correction['defects']],
                         [('entry',settled),('commitment',open_row)])
        for d in correction['defects']:
            self.assertEqual((d['maker'],d['frame'],d['span'],d['attributedTo']),
                             (prior['maker'],ref,0,'system'))
            self.assertEqual(d['trigger'],digest(alert))
            self.assertLessEqual(start,d['seq'])
            self.assertLessEqual(d['seq'],end)
            self.assertLess(prior['through'],d['foundSeq'])
        self.assertIn('debt',view['spans'][0])
        self.assertNotIn(open_row,state['done'])
        self.assertNotIn(b'I saw it.',encode(view))
        self.assertNotIn(self.k('auditor').encode(),encode(view))
        for event in events[2:]:
            state,_=self.detached(state,event['act'],event)
        after=account.reading(state,ref)
        self.assertEqual(len(after['rechecks']),2)
        self.assertEqual(after['rechecks'][0],view['rechecks'][0])
        self.assertEqual(after['spans'][0]['defects'],correction['defects'])
        self.assertEqual(state['proofs'][ref]['spans'],prior['observations'])
        self.assertFalse(after['spans'][0]['justified'])
        self.assertNotIn('debt',after['spans'][0])
        self.assertNotIn('defects',after['spans'][1])
        fresh=self.act('a','inspect-report',report=ref)
        self.assertEqual(fresh['rechecks'][0]['findings'][0]['defects'],[])
        self.assertEqual(self.act('a','account',since=0)['openCount'],1)
