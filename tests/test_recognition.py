from copy import deepcopy

from authority.client import checked_reply
from authority.codec import digest
from authority.record import Register, receipt_ok
from .common import after
from .test_admission import Concurrent


EXITS=['none','incomplete','premise disputed','unsure','leave']


class Recognition(Concurrent):
    def personal(self,op,**data):
        packet=self.packet('a',op,**data)
        result=checked_reply(self.r.pins,self.r.response(packet),packet)
        self.assertEqual(result['status'],'ok')
        self.assertIn('not a live feed',result['result']['dated'])
        self.assertEqual(result['result']['asOf'],self.r.receipt(digest(packet))['body']['at'])
        return result['result']

    def ask(self,report):
        return self.personal('ask-set',report=report,choices=EXITS)

    def test_only_a_personal_act_in_the_exact_frame_can_be_recognized(self):
        empty=self.ask(self.inspect()['report'])
        self.assertEqual(empty['choices'],EXITS)
        before=self.act('a','no',line='own')['act']
        other=self.act('b','no',line='north')['act']
        shown=self.act('a','stop',line='own')['act']
        report=self.inspect(low=self.s()['authority'][shown]['seq'])['report']
        later=self.act('a','no',line='own')['act']
        self.act('a','ask-set','refused',report=report,choices=EXITS+['recognize'])
        frame=self.ask(report)
        self.assertEqual(frame['choices'],EXITS+['recognize'])
        self.assertEqual([x['act'] for x in frame['frame']['personalActs']],[shown])
        def answer(who='a',want='refused',**fields):
            details=dict(question=frame['question'],line='own',choice='recognize')
            details.update(fields)
            return self.act(who,'answer-set',want,**details)
        answer()
        for key in (before,other,later,frame['question']):
            answer(act=key)
        answer('b',act=shown)
        answer(question=empty['question'],act=shown)
        answer(line='north',act=shown)
        answer(choice='none',act=shown)
        self.assertIsNone(self.s()['questions'][frame['question']]['answer'])
        self.dispute(shown,who='auditor')
        saved=self.s()
        result=self.personal('answer-set',question=frame['question'],line='own',
                             choice='recognize',act=shown)
        self.assertEqual(result['recognized'],shown)
        self.assertEqual(result['recorded']['act'],shown)
        self.assertEqual(result['recorded']['kind'],'stop')
        self.assertTrue(result['recorded']['disputes'][0]['disputed'])
        self.assertEqual(result['completeness'],'not decided')
        for flag in ('authority','admission','withdrawal'):
            self.assertIs(result[flag],False)
        answer(choice='none')
        after=self.s()
        for section in ('no','latestNo','authority','proofs','objections','entries'):
            self.assertEqual(after[section],saved[section])
        self.assertEqual(after['no']['own'][self.k('a')],before)
        self.assertEqual(after['latestNo']['own'][self.k('a')],later)
        self.assertEqual(after['questions'][frame['question']]['recognized'],shown)

    def test_two_copies_of_one_recognition_yield_a_single_durable_answer(self):
        first=self.act('a','no',line='own')['act']
        second=self.act('a','stop',line='own')['act']
        query=self.packet('a','ask-set',report=self.inspect()['report'],choices=EXITS)
        premature=self.packet('a','answer-set',question=digest(query),line='own',
                              choice='recognize',act=second)
        after(10)
        frame=self.send(query)
        self.assertEqual([x['act'] for x in frame['frame']['personalActs']],[first,second])
        self.send(premature,'held')
        self.assertEqual(self.d.last['reason'],'fresh signature required')
        packet=self.packet('a','answer-set',question=frame['question'],line='own',
                           choice='recognize',act=second)
        changed=deepcopy(packet)
        changed['body']['data']['act']=first
        self.send(changed,'refused')
        self.assertIsNone(self.s()['questions'][frame['question']]['answer'])
        accepted,repeat=self.compete([packet,packet])
        self.assertEqual((accepted['status'],repeat['status'],repeat['reason']),
                         ('ok','refused','already presented'))
        self.assertEqual(accepted['result']['recognized'],second)
        desk=Register(self.path,self.d.pw)
        record=desk.receipt(digest(packet))
        self.assertTrue(receipt_ok(record,desk.pins['services'][0],desk.book,packet))
        self.assertEqual(record['body'],accepted)
        self.assertEqual(self.s()['questions'][frame['question']]['act'],digest(packet))
        self.assertEqual(self.s()['no']['own'][self.k('a')],first)

    def held_copy(self,packet):
        reply=checked_reply(self.r.pins,self.r.response(packet),packet)
        self.assertEqual((reply['status'],reply['result']),('held',{}))
        saved=self.r.receipt(digest(packet))['body']
        self.assertEqual(saved['reason'],'sign again to read the current record')

    def test_a_recognition_signed_before_a_new_dispute_cannot_read_that_dispute(self):
        act=self.act('a','no',line='own')['act']
        report=self.inspect()['report']
        page=self.ask(report)
        request=dict(question=page['question'],line='own',act=act,choice='recognize')
        earlier=self.packet('da','answer-set',**request)
        other=self.ask(report)
        leave=self.packet('da','answer-set',question=other['question'],line='own',choice='leave')
        self.dispute(act,who='auditor')
        self.held_copy(earlier)
        self.assertIsNone(self.s()['questions'][page['question']]['answer'])
        self.assertIs(self.send(leave)['authority'],False)
        fresh=self.personal('answer-set',**request)
        self.assertEqual(fresh['recognized'],act)
        self.assertTrue(fresh['recorded']['disputes'][0]['disputed'])

    def test_a_challenge_through_an_answer_closes_earlier_read_signatures(self):
        report=self.inspect()['report']
        for i,choice in enumerate(('none','incomplete','premise disputed'),1):
            page=self.ask(report)
            query=self.packet('da','ask-set',report=report,choices=EXITS)
            read=self.packet('a','inspect-report',report=report)
            self.personal('answer-set',question=page['question'],line='own',choice=choice)
            self.held_copy(query)
            self.held_copy(read)
            fresh=self.personal('inspect-report',report=report)
            self.assertEqual(len(fresh['personalRechecks']),i)
            self.assertEqual(len(fresh['objections']),i)
            self.assertEqual(fresh['personalRechecks'][-1]['question'],page['question'])
            self.assertFalse(fresh['personalRechecks'][-1]['decision'])
            self.assertNotIn('personalRechecks',self.act('auditor','inspect-report',report=report))
