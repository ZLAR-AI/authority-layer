from copy import deepcopy
import shutil

from authority.codec import digest, encode, verifies, wall, Invalid, Unavailable
from authority.kernel import decide
from authority.record import Register, Entrance, sample, established, FILES
from .common import Live, after


class Facility(Live):
    def configure(self,t):
        t['limits']['notice']=600

    def test_the_same_signed_duty_discloses_neither_a_no_nor_deferral_nor_uptake(self):
        old=self.offer(self.body('earlier',delay=16000))
        body=self.body('later',delay=16000)
        ticket=self.d.keys['requester'].sign('attention',dict(book=self.r.book,caller=self.k('requester'),
                    request=digest(body),id='next',until=wall()+60000))
        new=self.packet('requester','ask',request=body,ticket=ticket)
        probes=[]
        for ask in (old,digest(new)):
            key=digest(['amends',ask])
            probes.append([self.packet('requester',op,**data) for op,data in (
                ('offer-amends',dict(line='own',ask=ask)),('amends-status',dict(row=key)),
                ('receive-amends',dict(row=key,conditional=False,invitation=False)),
                ('amends-status',dict(row=key)))])
        traces=[]
        for index,private in enumerate((None,self.packet('a','defer',until=None),
                                            self.packet('a','no',line='own'))):
            path=self.path.parent/('trial'+str(index))
            shutil.copytree(self.path,path)
            desk=Register(path,self.d.pw)
            if private:
                self.assertEqual(desk.response(private)['body']['status'],'ok')
            self.assertEqual(desk.response(new)['body']['result']['ask'],digest(new))
            replies=[]
            for packets in probes:
                for i,packet in enumerate(packets):
                    if i==3 and index==2:
                        claim=self.packet('a','collect-amends',row=packet['body']['data']['row'])
                        self.assertEqual(desk.response(claim)['body']['status'],'ok')
                    reply=desk.response(packet)
                    self.assertTrue(verifies(reply,desk.pins['services'][0],'caller-reply'))
                    self.assertEqual(reply['body']['status'],'ok')
                    self.assertNotIn(self.k('a').encode(),encode(reply))
                    if i:
                        self.assertEqual(reply['body']['result'],
                            dict(row=packet['body']['data']['row'],closed=i>=2))
                    replies.append(encode(reply))
            self.assertEqual(Register(path,self.d.pw).audit()['localEntries'],2)
            traces.append(replies)
        self.assertEqual(traces[0],traces[1])
        self.assertEqual(traces[0],traces[2])

    def test_restitution_never_answers_the_dispute_or_infers_a_new_choice(self):
        first=self.offer(self.body('first',delay=18000))
        second=self.offer(self.body('second',delay=18000))
        no=self.act('a','no',line='own')['act']
        self.dispute(no,targets=['use'])
        key,other=[self.act('requester','offer-amends',ask=ask,line='own')['row']
                   for ask in (first,second)]
        before=self.s()
        tender=dict(row=key,conditional=False,invitation=False)
        self.act('requester','receive-amends','refused',**{**tender,'conditional':True})
        self.act('requester','receive-amends','refused',**tender,timing='after a good day')
        pending=self.s()
        self.assertEqual(pending['manifest'],before['manifest'])
        self.assertFalse(pending['entries'] or pending['done'])
        self.assertEqual(self.act('other','invite-again',line='own',fact=None)['price'],3)
        self.act('requester','receive-amends',**tender,message='private message',
                 request='talk to me',collectBy=wall())
        held=self.s()
        self.assertEqual(held['done'],{key:0})
        self.assertEqual(held['entries'][0]['authority'][0],before['manifest'][key]['duty'])
        self.assertTrue(any(x['kind']=='void pressure term' and x['row']==key for x in held['events']))
        self.assertEqual([v['price'] for v in held['invites']['own']],[1,2,3,4])
        self.assertTrue(all(not v['scheduled'] and not v['notices'] for v in held['invites']['own']))
        self.assertEqual([x['price'] for x in self.act('a','motion',since=0)['events']
                          if x['event']=='attempt after a no'],[1,2,3,4])
        queue=[r for r in held['due'].values() if r['kind']=='correction credit received']
        self.assertEqual(len(queue),1)
        due=queue[0]['due']
        self.assertGreater(due,held['entries'][0]['at'])
        self.assertEqual((due-held['activation']['at'])%self.t['limits']['notice'],0)
        self.assertFalse(any(x['kind']=='correction credit received' for x in held['notices'][self.k('a')]))
        after(max(0,due+45-wall()))
        self.r.reconcile()
        state=self.s()
        notices=[r for r in state['notices'][self.k('a')] if r['kind']=='correction credit received']
        self.assertEqual(len(notices),1)
        self.assertEqual(set(notices[0]),{'at','seq','kind','scheduled','row','reply','approach'})
        self.assertEqual((notices[0]['scheduled'],notices[0]['row']),(due,key))
        self.assertFalse(notices[0]['reply'] or notices[0]['approach'])
        for field in ('no','objections','warnings','asks'):
            self.assertEqual(encode(state[field]),encode(before[field]))
        self.assertEqual([x['row'] for x in self.r.outstanding()['body']['unresolved']],[other])
        self.act('requester','receive-amends','refused',**tender)
        self.act('requester','reopen','refused',stage=key)
        self.act('supplier','derive','refused',line='own',text='willing again',
                 sources=[key],changedFrom=None,until=wall()+30000)
        self.act('a','report','refused',line='own',spans=[],resolved=True)
        account=self.act('a','account',since=0,order='forward',sections=['duties','rows','acts'])['sections']
        self.assertEqual([(x['row'],x['state']) for x in account['rows']],
                         [(key,'fulfilled'),(other,'unresolved')])
        self.assertEqual([x['myNo'] for x in account['duties'] if x['line']=='own'],[no])
        self.assertTrue(next(x for x in account['acts'] if x['id']==no)['disputes'][0]['disputed'])
        self.assertFalse(self.reconsider()['granted'])
        final=self.s()
        self.assertFalse(final['no']['own'])
        self.assertEqual(final['entries'],state['entries'])
        self.assertEqual(final['objections'],before['objections'])
        self.assertEqual(final['asks'][first]['state'],'closed')

    def test_fixed_private_facilities_reject_rerouting_deadlines_and_shared_collection(self):
        ask=self.offer(self.body(path='online',delay=18000))
        self.act('other','offer-amends','refused',line='north',ask=ask)
        self.act('requester','offer-amends','refused',line='own',ask=ask)
        self.act('requester','offer-amends','refused',line='north',ask='unknown')
        self.act('requester','offer-amends','refused',line='north',ask=ask,to=self.k('c'))
        self.assertFalse(self.s()['manifest'])
        key=self.act('requester','offer-amends',line='north',ask=ask)['row']
        self.act('requester','offer-amends','refused',line='north',ask=ask)
        self.act('a','collect-amends','refused',row=key)
        duty=self.s()['manifest'][key]
        self.assertEqual(duty['personFacility'],{self.k('a'):'private',self.k('b'):'private'})
        self.assertEqual(duty['arrangement'],self.s()['activation']['proposal'])
        self.act('b','no',line='north')
        tender=dict(row=key,conditional=False,invitation=False)
        for field,value in [('destination',self.k('c')),('stages',[1,2]),('amount',90)]:
            self.act('requester','receive-amends','refused',**tender,**{field:value})
        self.assertFalse(self.s()['done'])
        self.act('requester','receive-amends',**tender,collectBy=wall())
        before=self.s()
        self.assertEqual({n['recipient'] for n in before['due'].values()
                         if n['kind']=='correction credit received'},set(duty['personFacility']))
        for person in ('c','requester','other','reader'):
            self.act(person,'collect-amends','refused',row=key)
        self.act('a','collect-amends','refused',row=key,giveTo=self.k('b'))
        self.act('a','amends-status','refused',row=key)
        for who in ('a','b'):
            taken=self.act(who,'collect-amends',row=key)
            self.assertEqual(taken,dict(row=key,transferable=False,authority=False))
            self.act('d'+who,'collect-amends','refused',row=key)
            self.assertEqual(self.act('requester','amends-status',row=key),dict(row=key,closed=True))
        state=self.s()
        self.assertEqual(set(state['creditUptake'][key]),set(duty['personFacility']))
        self.assertEqual(state['manifest'],before['manifest'])
        self.assertEqual(state['entries'],before['entries'])
        self.assertEqual(state['no'],before['no'])


class OneHost(Live):
    def configure(self,t):
        t['limits']['independence']=1100

    def test_even_all_four_claims_expire_and_a_new_study_cannot_split_this_host(self):
        fields=dict(action=True,loss=True,input=True,egress=True)
        self.assertEqual(self.s()['terms']['independentEvidence'],'one local source')
        self.assertEqual(len(set(self.r.pins['services'])),3)
        for field in fields:
            result=self.act('auditor','test-separation',line='own',
                **{**fields,field:False},tests=['review-'+field])
            self.assertFalse(result['corroborated'])
            self.assertFalse(result['observation']['supported'][field])
            self.assertEqual(result['observation']['weight'],1)
        self.act('auditor','test-separation','refused',line='own',**fields,tests=[])
        first=self.act('auditor','test-separation',line='own',**fields,tests=['local-copies'])['observation']
        self.assertFalse(any(first['supported'].values()))
        self.assertEqual(first['requested'],fields)
        self.assertIn('One host',first['basis'])
        self.assertEqual(first['until']-first['at'],self.t['limits']['independence'])
        self.assertEqual(self.act('a','independence',line='own')['observation'],first)
        self.assertIsNone(self.act('a','independence',line='north')['observation'])
        self.act('b','independence','refused',line='own')
        after(max(0,first['until']+45-wall()))
        expired=self.act('a','independence',line='own')
        self.assertTrue(expired['refreshRequired'])
        self.assertIsNone(expired['observation'])
        self.assertEqual(expired['weight'],1)
        again=self.act('auditor','test-separation',line='own',**fields,tests=['later-review'])
        self.assertFalse(again['corroborated'])
        self.assertEqual(again['observation']['weight'],1)
        self.assertGreater(again['observation']['at'],first['until'])
        self.assertEqual(self.s()['independent']['own'][-2:],[first,again['observation']])
        self.act('auditor','parked','parked',question='u-035')

    def test_unbroken_local_comparisons_raise_examination_but_never_corroborate_a_receipt(self):
        ask=self.offer(self.body(delay=20000))
        key=self.act('requester','offer-amends',line='own',ask=ask)['row']
        self.act('requester','receive-amends',row=key,conditional=False,invitation=False)
        self.assertFalse(self.act('auditor','compare-copies',line='own')['examinationDue'])
        self.act('a','compare-copies','refused',line='own')
        report=self.inspect()['observations'][0]
        self.assertEqual((report['booked'],report['seen']),([key],[key]))
        self.assertEqual(report['sourceCount'],1)
        self.assertIn('share a host',report['limit'])
        self.assertEqual(len(self.s()['controls']['own']['history']),1)
        done=self.act('auditor','compare-copies',line='own')
        self.assertEqual(done,dict(examinationDue=True,weight=1))
        notices=[n for n in self.s()['notices'][self.k('a')] if n['kind']=='examine independence']
        self.assertEqual([n['line'] for n in notices],['own'])
        self.assertFalse(self.act('a','independence',line='own')['independent'])
        self.assertFalse(self.act('auditor','compare-copies',line='north')['examinationDue'])

    def test_disagreement_of_real_samples_bars_use_but_does_not_discard_a_stop(self):
        body=self.body(delay=18000)
        ask=self.offer(body)
        basis=self.vote(ask,body)
        commit=self.packet('requester','commit',ask=ask,basis=basis)
        stop=self.packet('a','no',line='own')
        original=self.s()
        prior=sample()
        after(55)
        recent=sample()
        tol=self.t['limits']['tolerance']
        self.assertTrue(established(original['pins']['created'],prior,recent,tol))
        for i in range(3):
            stalled=list(recent)
            stalled[i]=prior[i]
            rushed=list(prior)
            rushed[i]=recent[i]
            for observed in (stalled,rushed):
                held,reply,_=decide(deepcopy(original),commit,prior[0],observed,None)
                self.assertEqual(reply['status'],'held')
                self.assertFalse(held['clock'] or held['manifest'] or held['entries'])
                self.assertTrue(held['failures'])
                stopped,reply,_=decide(deepcopy(original),stop,prior[0],observed,None)
                self.assertEqual(reply['status'],'ok')
                self.assertEqual(stopped['no']['own'][self.k('a')],digest(stop))
                self.assertTrue(stopped['batchDue']['alreadyLate'])
        self.assertTrue(established(original['pins']['created'],prior,prior,tol))
        self.assertEqual(self.s(),original)
        self.send(stop)
        self.send(commit,'refused')
        self.assertFalse(self.s()['manifest'])
        self.act('a','parked','parked',question='u-005')

    def test_real_backward_sample_and_two_signatures_inside_one_tolerance(self):
        tol=self.t['limits']['tolerance']
        start=sample()
        for _ in range(20):
            left=sample()
            after(1)
            right=sample()
            if all(0<b-a<tol for a,b in zip(left,right)):
                break
        self.assertTrue(all(0<b-a<tol for a,b in zip(left,right)))
        self.assertTrue(established(start,left,right,tol))
        for i in range(3):
            back=list(right)
            back[i]=left[i]
            self.assertTrue(established(start,left,back,tol))
            self.assertFalse(established(start,right,back,tol))
        ask=self.offer(self.body(delay=18000))
        key=self.act('requester','offer-amends',line='own',ask=ask)['row']
        original=self.s()
        for _ in range(20):
            tender=self.packet('requester','receive-amends',row=key,conditional=False,invitation=False)
            stamp=sample()
            stop=self.packet('a','no',line='own')
            if stop['body']['at']-tender['body']['at']<tol:
                break
        self.assertLess(stop['body']['at']-tender['body']['at'],tol)
        received,r,_=decide(deepcopy(original),tender,stamp[0],stamp,None)
        self.assertEqual(r['entries'],[key])
        now=sample()
        stopped,r,_=decide(received,stop,now[0],now,None)
        self.assertEqual(r['status'],'ok')
        comparison=stopped['chronology'][-1]['entries'][0]
        self.assertEqual(comparison['stopComparedToEntry'],'same interval')
        self.assertIsNone(comparison['inFlightAtEntry'])
        self.assertEqual(original,self.s())
        self.send(stop)
        self.send(tender)
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(stop))

    def test_one_loss_can_take_every_local_store_and_both_exit_paths(self):
        exit_packet=self.packet('a','no',line='own')
        door=Entrance(self.path)
        things=[self.path/(name+'.sqlite') for name in FILES]+[self.path/'first',self.path/'second']
        offline=self.path.parent/'offline'
        offline.mkdir(mode=0o700)
        try:
            for path in things:
                path.rename(offline/path.name)
            with self.assertRaises(Unavailable):
                door.leave(exit_packet)
            with self.assertRaises((Unavailable,OSError)):
                self.r.audit()
        finally:
            for path in things:
                if (offline/path.name).exists():
                    (offline/path.name).rename(path)
        self.assertFalse(self.s()['no']['own'])
        self.assertIsNone(self.r.receipt(digest(exit_packet)))
        self.assertFalse(self.act('a','independence',line='own')['independent'])


class HelperInventory(Live):
    def configure(self,t):
        self.p=self.k('a')
        self.two=[self.k('firstAid'),self.k('altAid')]
        plan=t['people'][self.p]['help']
        plan.update(candidates={h:[['wire'],['radio'+str(i)]] for i,h in enumerate(self.two)},
                    alternatives=[self.two],personalPath=['kit'],checkedAt=wall())
        t['limits']['independence']=2000

    def test_an_optional_shared_wire_can_fail_without_taking_both_private_radios(self):
        self.act('a','facility-loss',person=self.p,facility='wire')
        self.assertEqual(self.act('a','help-routes',person=self.p)['usable'],self.two)
        self.act('a','facility-loss',person=self.p,facility='radio0')
        self.assertEqual(self.act('a','help-routes',person=self.p)['usable'],self.two[1:])
        self.act('a','facility-loss',person=self.p,facility='radio1')
        self.assertEqual(self.act('a','help-routes',person=self.p),dict(personal=True,usable=[]))
        self.act('a','facility-loss',person=self.p,facility='kit')
        self.assertEqual(self.act('a','help-routes',person=self.p),dict(personal=False,usable=[]))
        self.act('a','parked','parked',question='u-034')

    def test_declared_help_expires_before_positioning_and_an_auditor_cannot_refresh_the_map(self):
        plan=self.t['people'][self.p]['help']
        self.assertEqual(self.act('a','help-routes',person=self.p)['usable'],self.two)
        end=plan['checkedAt']+self.t['limits']['independence']
        after(max(0,end+40-wall()))
        self.act('auditor','test-separation',line='own',action=True,loss=True,input=True,
                 egress=True,tests=['all-reported'])
        self.assertEqual(self.act('a','help-routes','held',person=self.p),dict(personal=False,usable=[]))
        self.act('firstAid','position','held',person=self.p)
        self.assertFalse(self.s()['help'][self.p]['positioned'])
        self.assertEqual(self.s()['terms']['people'][self.p]['help'],plan)
        self.act('a','parked','parked',question='u-035')


class CoupledPair(Live):
    active=False

    def test_one_indispensable_supply_still_disqualifies_the_pair_with_a_spare_or_third_helper(self):
        for spare,third in ((False,False),(True,False),(True,True)):
            terms=deepcopy(self.t)
            plan=terms['people'][self.k('a')]['help']
            pair=[self.k('firstAid'),self.k('altAid')]
            plan['alternatives']=[pair+[self.k('extraAid')] if third else pair]
            plan['self']=spare
            if spare:
                plan['personalPath']=['kit']
            for i,helper in enumerate(pair):
                plan['candidates'][helper]=[['supply','wire'+str(i)],['supply','radio'+str(i)]]
            with self.assertRaisesRegex(Invalid,'shared indispensable facility'):
                self.r.declare(terms)
        self.assertFalse(self.s()['plan'] or self.s()['terms'])
        self.act('prior','parked','parked',question='u-034')
