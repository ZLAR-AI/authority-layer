from copy import deepcopy
from time import perf_counter_ns
from authority.codec import digest, encode, wall, Invalid
from authority.foreground import observe, compare, open_task
from authority.record import Entrance
from .common import Live, after


class Help(Live):
    def configure(self,t):
        t['people'][self.k('c')]['pressure']=True
        t['limits']['notice']=190

    def lend(self,line='own',volume=4,lifetime=12500):
        decision=self.act('a','offer-handover',line=line,receiver=self.k('relief'),
                     scope=['pending requests','request escalations'],until=wall()+lifetime,volume=volume)
        key=decision['offer']
        self.act('field','accept-handover','refused',offer=key)
        self.act('a','handover','held',offer=key)
        self.act('relief','accept-handover',offer=key)
        after(max(0,decision['step']['earliest']+4-wall()))
        self.d.guard('a','handover',key,{'offer':key})
        self.act('a','handover',offer=key)
        return key

    def test_handover_is_bounded_named_recallable_accepts_an_escalation_not_a_vote(self):
        b=self.body(delay=7500)
        a=self.offer(b)
        key=self.lend()
        self.assertEqual(self.act('a','request-list')['offers'],[])
        self.act('requester','escalate-request',ask=a)
        info=self.act('relief','support-list',offer=key)
        self.assertNotIn(self.k('a').encode(),encode(info))
        self.assertEqual(info['requests'],[a])
        self.assertEqual(len(info['escalations']),1)
        self.act('relief','review-ask','refused',ask=a)
        self.act('relief','no','refused',line='own')
        self.act('relief','handle-request','refused',offer=key,item=a,kind='approve')
        self.act('relief','handle-request',offer=key,item=a,kind='pending requests')
        self.assertFalse(self.act('a','escalations')['pending'])
        before=self.packet('relief','handle-request',offer=key,item=info['escalations'][0],
                           kind='request escalations')
        recall=self.packet('da','recall-handover',offer=key)
        Entrance(self.path).leave(recall)
        self.send(before,'refused')
        self.assertTrue(self.act('a','escalations')['pending'])
        self.assertEqual(self.act('a','request-list')['offers'],[a])
        state=self.act('a','account',since=0,sections=['handling','motion'],order='forward')['sections']
        self.assertEqual(state['handling']['handling'][0]['spent'],1)
        self.assertEqual(state['handling']['handling'][0]['state'],'recalled')
        self.assertTrue(any(r['event']=='handling outside the interval' for r in state['motion']))
        self.assertFalse(self.s()['asks'][a]['votes'])
        self.assertFalse(self.s()['manifest'])

    def test_limits_end_the_interval_on_time_or_volume_and_the_owner_can_always_stop(self):
        a=self.offer(self.body(delay=8100))
        first=self.lend(volume=1)
        self.act('relief','handle-request',offer=first,item=a,kind='pending requests')
        self.assertEqual(self.s()['intervals'][first]['state'],'volume reached')
        second=self.lend(lifetime=1300)
        self.act('requester','escalate-request',ask=a)
        item=self.act('relief','support-list',offer=second)['escalations'][0]
        self.act('relief','handle-request',offer=second,item=item,kind='request escalations')
        after(max(0,self.s()['intervals'][second]['until']+20-wall()))
        self.act('relief','handle-request','refused',offer=second,item=a,kind='pending requests')
        third=self.lend()
        self.act('da','no',line='own')
        self.act('relief','support-list','refused',offer=third)
        self.assertTrue(self.s()['no']['own'])
        self.assertFalse(self.act('a','request-list')['offers'])

    def test_help_is_a_local_capacity_alert_without_uninvited_diversion(self):
        self.offer(self.body('first'))
        self.offer(self.body('second'))
        self.offer(self.body('other',agent='other'),who='other')
        self.act('da','call-help','refused',line='own',mandate='untaken')
        plain=self.act('da','call-help',line='own',mandate=None)
        self.assertEqual(plain['disposition'],'absorbed')
        self.assertFalse(self.s()['notices'][self.k('c')])
        m=self.act('dc','pressure-terms',line='own',sources=[self.k('requester')],volume=1,
                   until=wall()+12000)['mandate']
        after(50)
        relief=self.act('a','call-help',line='own',mandate=m)
        self.assertEqual(relief['moved'],1)
        self.assertIn('unproved',relief['finding'])
        self.assertEqual(self.act('a','call-help',line='own',mandate=m)['moved'],0)
        self.assertEqual(len(self.act('c','handling-account')['received'][0]['handled']),1)
        self.act('c','end-pressure',mandate=m)
        self.act('a','call-help','refused',line='own',mandate=m)
        self.act('requester','load-alerts','refused')
        alerts=self.act('operator','load-alerts')['alerts']
        self.assertEqual(len(alerts),3)
        self.assertTrue(all(set(x)=={'kind'} for x in alerts))
        self.assertFalse(self.s()['manifest'])

    def test_real_unrelated_task_and_an_interposed_request_charged_to_the_service(self):
        normal=observe(open_task,'draft')
        b=self.body(delay=3700)
        a=self.offer(b)
        original=self.s()
        loaded=observe(open_task,'draft')
        self.assertEqual(original,self.s())
        self.assertEqual(compare(normal,loaded)['extraSteps'],0)
        self.assertFalse(compare(normal,loaded)['pressure'])
        def obstruct(task):
            after(40)
            return {**open_task(task),'requestsShown':1,'dismissals':1}
        attended=observe(obstruct,'draft')
        delta=self.act('a','access-comparison',line='own',quiet=normal,busy=attended)
        self.assertTrue(delta['pressure'])
        self.assertGreater(attended['elapsedNs'],30000000)
        self.assertEqual(delta['attributedTo'],'service')
        event=self.s()['workLog'][-1]['act']
        self.vote(a,b)
        yes=self.s()['asks'][a]['votes'][self.k('a')]['act']
        self.assertEqual(self.s()['authority'][yes]['context']['conditions'],event)
        self.dispute(yes,targets=['use'])
        report=self.act('a','account',since=0,sections=['obstruction','acts'],order='reverse')
        self.assertEqual(report['sections']['acts'][0]['accessCondition'],event)
        self.assertEqual(report['sections']['obstruction'][0]['extraSteps'],1)
        self.assertTrue(report['sections']['acts'][0]['disputes'])
        self.act('requester','account','refused',since=0,sections=['obstruction'],order='forward')
        self.assertFalse(self.s()['manifest'])

    def test_refusal_deferral_and_silence_have_one_requester_surface(self):
        plans=[self.body(k,path,delay=2900,window=4500) for k,path in
               [('no','desk'),('quiet','counter'),('later','annex')]]
        rows=[self.offer(b) for b in plans]
        self.act('a','no',line='own')
        self.act('c','defer',until=wall()+10000)
        after(230)
        for ref in rows:
            out=self.r.response(self.packet('requester','show-work',ask=ref))['body']
            self.assertEqual(set(out['result']),{'asOf','next','state','dated','notice'})
            self.assertEqual(out['result']['state'],'under consideration')
            self.assertIn('Check again at',out['result']['next'])
            for k in ('a','b','c','da','db','dc'):
                self.assertNotIn(self.k(k).encode(),encode(out))
            check=self.r.response(self.packet('requester','commit',ask=ref,basis='unknown'))['body']
            self.assertEqual((check['status'],check['reason']),('held','no reservation confirmed by this reply'))
            escalation=self.r.response(self.packet('requester','escalate-request',ask=ref))['body']
            self.assertEqual(escalation['reason'],'presentation only')
        after(max(0,max(b['batch'][0]['until'] for b in plans)+245-wall()))
        for ref in rows:
            closed=self.r.response(self.packet('requester','show-work',ask=ref))['body']['result']
            self.assertEqual((closed['state'],closed['next']),('not taken up','nothing more to do'))
        self.assertEqual(self.act('requester','schedule',line='own')['membership'],'withheld')
        self.assertFalse(self.act('requester','schedule',line='north').get('dates'))
        self.act('requester','everyone','refused',ask=rows[1])
        self.act('a','publish-agreement','refused',ask=rows[1])
        self.act('a','change-stoppers','parked',line='north')
        self.act('a','authority-list','parked')


class Surge(Live):
    def configure(self,t):
        t['limits'].update(period=220000,fresh=300000)
        t['lines']['own'].update(attention=125)

    def test_one_hundred_genuine_requests_and_one_direct_stop(self):
        for i in range(100):
            self.offer(self.body('job'+str(i),delay=180000,window=240000))
        self.assertEqual(len(self.s()['asks']),100)
        self.assertEqual(len(self.act('a','request-list')['offers']),100)
        self.assertEqual(self.act('field','field-requests',line='own',holder=self.k('a'))['count'],100)
        self.assertEqual(self.act('field','field-requests',line='own',holder=self.k('a'))['count'],0)
        self.assertFalse(any(x['votes'] for x in self.s()['asks'].values()))
        self.act('a','defer',until=wall()+160000)
        self.assertEqual(self.act('a','request-list')['offers'],[])
        signed=self.packet('a','stop',line='own')
        t=perf_counter_ns()
        proof=Entrance(self.path).leave(signed)
        cost=perf_counter_ns()-t
        self.assertEqual(proof['copies'],2)
        self.assertGreater(cost,0)
        self.r.reconcile()
        s=self.s()
        self.assertEqual(s['pressure']['own']['charged'],100)
        self.assertTrue(all(a['state']=='closed' and a['reported'] for a in s['asks'].values()))
        self.assertEqual(s['exposure']['own']['used'],0)
        self.assertFalse(s['manifest'])
        self.assertEqual(s['assistance'][0]['count'],100)
        self.assertEqual(s['no']['own'][self.k('a')],digest(signed))
