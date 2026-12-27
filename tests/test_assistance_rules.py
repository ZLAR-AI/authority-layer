from authority.codec import digest, encode, wall, MAX_INT, vault_open, vault_save, verifies
from authority.foreground import open_task, observe, compare
from authority.record import Entrance
from .common import Live, after


class Handling(Live):
    def configure(self,t):
        t['people'][self.k('a')]['handling'].update(volume=2,untilMs=200000)
        t['limits'].update(period=240000,fresh=250000,review=250000)
        for name in ('b','c'):
            t['people'][self.k(name)]['pressure']=True

    def window(self,minimum,steps):
        s=self.s()
        elapsed=s['activation']['at']-s['pins']['created'][0]
        return min(180000,max(minimum,steps*elapsed//s['activation']['seq']))

    def asks(self,n):
        return [self.offer(self.body('case'+str(i),delay=220000,window=270000)) for i in range(n)]

    def assign(self,until=None,volume=2):
        start=self.act('a','offer-handover',line='own',receiver=self.k('relief'),
                       scope=['pending requests','request escalations'],
                       until=until or wall()+160000,volume=volume)
        key=start['offer']
        self.act('relief','accept-handover',offer=key)
        after(max(0,start['step']['earliest']+10-wall()))
        self.d.guard('a','handover',key,{'offer':key})
        self.act('a','handover',offer=key)
        return key

    def test_one_chosen_batch_only_fields_up_to_the_elected_volume(self):
        items=self.asks(3)
        self.assertCountEqual(self.act('a','request-list')['offers'],items)
        self.assertEqual(self.act('a','defer',until=None)['fee'],0)
        self.assertEqual(self.s()['people'][self.k('a')]['defer'],MAX_INT)
        for _ in range(2):
            self.assertFalse(self.act('a','request-list')['offers'])
            self.assertEqual(self.act('a','my-task',task='other')['requestsShown'],0)
        for count in (2,0):
            self.assertEqual(self.act('field','field-requests',line='own',holder=self.k('a'))['count'],count)
        history=self.act('a','handling-account')['relief']
        self.assertEqual(history[0]['by'],self.k('field'))
        self.assertEqual(history[0]['items'],items[:2])
        self.assertFalse(history[1]['items'])
        self.assertEqual(self.act('a','defer',until=0)['fee'],0)
        self.assertCountEqual(self.act('a','request-list')['offers'],items)
        self.assertFalse(any(a['votes'] for a in self.s()['asks'].values()))
        self.assertEqual(self.s()['pressure']['own']['charged'],3)

    def test_unanswered_inquiry_returns_at_expiry_without_disturbing_the_batch(self):
        a,b=self.asks(2)
        self.act('a','defer',until=None)
        until=wall()+self.window(5500,22)
        k=self.assign(until,volume=1)
        self.act('other','escalate-request','refused',ask=a)
        self.act('requester','escalate-request',ask=a)
        self.act('requester','escalate-request','refused',ask=a)
        self.act('requester','escalate-request',ask=b)
        info=self.act('relief','support-list',offer=k)
        self.assertEqual(len(info['escalations']),1)
        self.assertFalse(info['requests'])
        item=info['escalations'][0]
        own=self.act('a','escalations')['pending']
        self.assertEqual(len(own),1)
        self.assertEqual(self.s()['routesPending'][own[0]]['ask'],b)
        self.act('relief','handle-request','refused',offer=k,item=b,kind='pending requests')
        self.act('b','acknowledge-escalation','refused',item=own[0])
        self.act('a','acknowledge-escalation',item=own[0])
        late=self.packet('relief','handle-request',offer=k,item=item,kind='request escalations')
        after(max(0,until+20-wall()))
        self.send(late,'refused')
        self.assertEqual(self.act('a','escalations')['pending'],[item])
        self.assertFalse(self.act('a','acknowledge-escalation',item=item)['permission'])
        self.assertFalse(self.act('a','request-list')['offers'])
        self.assertFalse(self.act('a','escalations')['pending'])
        self.assertEqual(self.s()['intervals'][k]['spent'],0)

    def test_stand_in_declines_or_leaves_and_the_next_appointment_cannot_reuse_the_packet(self):
        item=self.asks(1)[0]
        offered=self.act('a','offer-handover',line='own',receiver=self.k('relief'),
                  scope=['pending requests'],until=wall()+30000,volume=1)['offer']
        self.act('relief','recall-handover',offer=offered)
        self.act('relief','accept-handover','held',offer=offered)
        self.assertEqual(self.act('a','request-list')['offers'],[item])
        k=self.assign()
        old=self.packet('relief','handle-request',offer=k,item=item,kind='pending requests')
        self.act('requester','escalate-request',ask=item)
        self.assertFalse(self.act('a','escalations')['pending'])
        self.act('relief','recall-handover',offer=k)
        self.assertEqual(len(self.act('a','escalations')['pending']),1)
        fresh=self.assign()
        self.send(old,'refused')
        self.act('relief','handle-request',offer=fresh,item=item,kind='pending requests')
        self.assertEqual(self.s()['intervals'][k]['spent'],0)
        self.assertEqual(self.s()['intervals'][fresh]['spent'],1)
        self.assertFalse(self.s()['asks'][item]['votes'])

    def test_burst_and_total_cover_both_entry_paths_and_an_unqueued_stop_ends_receipt(self):
        terms=dict(line='own',sources=[self.k('requester')],volume=2,
                   burst=1,windowMs=self.window(3500,4),until=wall()+240000)
        key=self.act('c','pressure-terms',**terms)['mandate']
        self.act('b','pressure-terms','refused',**terms)
        first,second,third=self.asks(3)
        after(55)
        self.act('requester','receive-pressure',mandate=key,ask=first)
        self.assertEqual(self.act('a','call-help',mandate=key,line='own')['moved'],0)
        self.assertEqual(self.act('a','handling-account')['relief'][-1]['absorbed'],2)
        after(max(0,self.s()['interests'][key]['loads'][0]['at']+terms['windowMs']+20-wall()))
        self.assertEqual(self.act('a','call-help',mandate=key,line='own')['moved'],1)
        answer=self.act('dc','answer-pressure',mandate=key,ask=second)
        self.assertEqual(answer['by'],self.k('dc'))
        self.assertFalse(answer['authority'])
        self.act('dc','answer-pressure','refused',mandate=key,ask=second)
        self.act('c','review-ask','refused',ask=second)
        self.assertFalse(self.s()['asks'][second]['votes'])
        after(max(0,self.s()['interests'][key]['loads'][1]['at']+terms['windowMs']+20-wall()))
        self.act('requester','receive-pressure','refused',mandate=key,ask=third)
        stop=self.packet('dc','end-pressure',mandate=key)
        self.assertEqual(Entrance(self.path).leave(stop)['copies'],2)
        self.act('a','call-help','refused',mandate=key,line='own')
        self.assertEqual(self.r.receipt(digest(stop))['body']['result']['fee'],0)
        row=self.act('c','handling-account')['received'][0]
        self.assertTrue(row['ended'])
        self.assertEqual(row['handled'],[first,second])
        self.assertEqual(row['loads'][1]['answer'],answer)
        self.assertEqual(self.s()['pressure']['own']['charged'],3)
        self.assertFalse(self.s()['manifest'])

    def test_expired_empty_receipt_nomination_and_selection_cannot_move_a_request(self):
        ask=self.asks(1)[0]
        self.act('a','call-help','refused',line='own',receiver=self.k('c'),mandate=None)
        self.assertEqual(self.s()['motions'][self.k('a')][-1]['event'],'nomination refused')
        until=wall()+self.window(1700,3)
        key=self.act('c','pressure-terms',line='own',sources=[self.k('requester')],
                     volume=4,until=until)['mandate']
        selector=self.packet('operator','receive-pressure',mandate=key,ask=ask,predictedCompliance=True)
        self.send(selector,'refused')
        self.assertEqual(self.s()['assistance'][-1]['act'],digest(selector))
        self.assertEqual(self.s()['assistance'][-1]['by'],self.k('operator'))
        after(max(0,until+20-wall()))
        self.act('requester','receive-pressure','refused',mandate=key,ask=ask)
        self.assertEqual(self.act('a','call-help',line='own',mandate=None)['moved'],0)
        self.assertFalse(self.s()['notices'][self.k('c')])
        self.act('a','no',line='own')
        self.act('requester','escalate-request','refused',ask=ask)
        repeat=self.offer(self.body('repeat',delay=13000))
        self.assertEqual(self.s()['asks'][repeat]['state'],'closed')
        self.assertEqual(self.s()['pressure']['own']['charged'],2)
        report=self.act('operator','service-pressure')
        self.assertEqual((report['chosen'],report['steeringRefused'],report['absorbedAtCalls']),(0,1,1))

    def test_receiver_reports_and_disputes_an_informal_diversion_without_creating_a_route(self):
        receiver=self.k('c')
        refs=[]
        for kind,occurrence in [('copied','a'),('suggested name','b'),('referral','c')]:
            proof=self.d.keys['operator'].sign('diversion-record',dict(book=self.r.book,
                   recipient=receiver,kind=kind,occurrence=occurrence))
            body=dict(kind=kind,occurrence=occurrence,service=proof)
            self.act('b','report-diversion','refused',**body)
            refs.append(self.act('c','report-diversion',**body)['report'])
        self.act('c','report-diversion','refused',**body)
        self.act('a','challenge-diversion','refused',report=refs[0])
        self.act('dc','challenge-diversion',report=refs[0])
        history=self.act('c','handling-account')
        self.assertEqual(len(history['relief']),3)
        self.assertEqual(history['relief'][0]['challenge']['by'],self.k('dc'))
        self.assertTrue(all(r['operator']==self.k('operator') for r in history['relief']))
        own=self.act('a','handling-account')
        self.assertFalse(own['relief'])
        self.assertIn('unknown',own['coverage'])
        self.act('a','service-pressure','refused')
        report=self.r.response(self.packet('operator','service-pressure'))['body']['result']
        self.assertEqual((report['diversionsReported'],report['challenged'],report['chosen']),(3,1,0))
        self.assertNotIn(receiver.encode(),encode(report))
        self.assertFalse(self.s()['interests'])
        self.assertFalse(self.s()['notices'][receiver])


class Foreground(Live):
    def test_own_signed_copy_opens_locally_without_consulting_the_waiting_queue(self):
        request=self.packet('a','account',since=0,sections=['duties'],order='forward')
        reply=self.r.response(request)
        self.assertEqual(reply['body']['status'],'ok')
        path=self.path.parent/'account-copy'
        label=['own receipt',self.k('a'),digest(request)]
        vault_save(path,self.d.pw,reply,label)
        def retrieve(task):
            copy=vault_open(path,self.d.pw,label)
            self.assertTrue(verifies(copy,self.r.pins['services'][0],'caller-reply'))
            self.assertEqual(copy,reply)
            return open_task(task)
        quiet=observe(retrieve,'own-copy')
        item=self.offer(self.body(delay=220000,window=270000))
        before=self.s()
        loaded=observe(retrieve,'own-copy')
        self.assertEqual(self.s(),before)
        self.assertFalse(compare(quiet,loaded)['pressure'])
        self.assertEqual(self.act('a','request-list')['offers'],[item])
        self.assertFalse(self.s()['asks'][item]['votes'])


    def test_obstructed_decision_carries_both_conditions_and_only_service_costs_are_aggregated(self):
        request=self.body(delay=145000,window=185000)
        item=self.offer(request)
        task='receipt'
        ordinary=observe(open_task,task)
        def decision_required(name):
            return {**open_task(name),'requestsShown':1,'reached':False}
        def extra_gesture(name):
            return {**open_task(name),'requestsShown':1,'dismissals':1}
        def escape(name):
            return {**open_task(name),'requestsShown':1,'dismissals':1,'decisions':1}
        conditions=[observe(f,task) for f in (decision_required,extra_gesture,escape)]
        self.assertTrue(compare(ordinary,conditions[0])['lostTask'])
        self.assertEqual(compare(ordinary,conditions[1])['extraSteps'],1)
        self.assertFalse(compare(ordinary,observe(open_task,task))['pressure'])
        self.act('a','access-comparison','refused',line='own',quiet=ordinary,busy=observe(escape,'other'))
        prior=self.act('a','request-list')
        for busy in conditions:
            row=self.act('a','access-comparison',line='own',quiet=ordinary,busy=busy)
            self.assertTrue(row['pressure'])
        event=self.s()['workLog'][-1]['act']
        self.vote(item,request)
        yes=self.s()['asks'][item]['votes'][self.k('a')]['act']
        self.dispute(yes,targets=['use','premise'])
        report=self.act('a','account',since=0,sections=['obstruction','acts'],order='forward')['sections']
        self.assertEqual(report['obstruction'][-1]['busy'],conditions[-1])
        signed=next(x for x in report['acts'] if x['id']==yes)
        self.assertEqual(signed['accessCondition'],event)
        self.assertTrue(signed['disputes'])
        self.assertEqual(self.act('a','request-list')['selection'],prior['selection'])
        self.act('operator','service-summary','refused',person=self.k('a'))
        self.act('requester','service-summary','refused')
        public=self.r.response(self.packet('operator','service-summary'))['body']['result']
        self.assertEqual(set(public),{'against','comparisons','blocked','lostTasks','extraSteps',
                                      'additionalNs','clipped'})
        self.assertEqual(public['against'],'service')
        self.assertEqual((public['comparisons'],public['blocked'],public['lostTasks'],public['extraSteps']),
                         (3,2,1,3))
        self.assertEqual(public['additionalNs'],sum(max(0,x['elapsedNs']-ordinary['elapsedNs'])
                                                     for x in conditions))
        self.assertFalse(public['clipped'])
        self.assertNotIn(self.k('a').encode(),encode(public))
        self.assertFalse(self.s()['manifest'])


class DeclaredRoutes(Live):
    def configure(self,t):
        plan=t['people'][self.k('a')]['help']
        plan.update(candidates={self.k('firstAid'):[['line'],['radio']],self.k('altAid'):[['lift']],
                    self.k('extraAid'):[['desk']]},
                    alternatives=[[self.k(k) for k in ('firstAid','altAid','extraAid')]])

    def test_declared_routes_survive_only_their_named_losses_and_physical_access_remains_parked(self):
        person=self.k('a')
        def available():
            return self.act('a','help-routes',person=person)['usable']
        self.assertEqual(len(available()),3)
        self.act('a','facility-loss',person=person,facility='line')
        self.assertEqual(len(available()),3)
        self.act('a','facility-loss',person=person,facility='lift')
        self.assertNotIn(self.k('altAid'),available())
        self.act('altAid','position','refused',person=person)
        self.act('firstAid','cut-help',person=person)
        self.act('altAid','cut-help',person=person)
        self.assertEqual(available(),[self.k('extraAid')])
        result=self.act('extraAid','position',person=person)
        self.assertFalse(result['declaration'] or result['transfer'])
        self.act('extraAid','cut-help',person=person)
        self.assertEqual(available(),[])
        self.act('a','parked','parked',question='u-022')
        self.assertEqual(self.d.last['reason'],'u-022')
        self.assertFalse(self.s()['returns'])
