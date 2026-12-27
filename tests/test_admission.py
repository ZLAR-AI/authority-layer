from copy import deepcopy
import subprocess
import sys
import time

from authority.codec import Invalid, Key, digest, encode, parse, verifies, wall, write_new
from authority.protection import holds_for
from authority.record import Entrance, receipt_ok
from authority.terms import describe
from .common import HOME, Live, after


class Concurrent(Live):
    def compete(self,packets):
        gate=self.path.parent/'admit'
        workers=[]
        for i,packet in enumerate(packets):
            path=gate.with_name('input'+str(i))
            write_new(path,encode(packet))
            marker=gate.with_name('ready'+str(i))
            child=subprocess.Popen([sys.executable,'-B','-m','tests.child',str(self.path),
                'race',str(path),str(gate),marker.name],cwd=HOME,stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.addCleanup(self.finish_child,child)
            child.stdin.write(self.d.pw+b'\n')
            child.stdin.flush()
            workers.append((child,marker))
        limit=time.monotonic()+30
        while not all(marker.exists() for _,marker in workers):
            self.assertLess(time.monotonic(),limit)
            after(10)
        write_new(gate,b'go')
        results=[]
        for (child,_),packet in zip(workers,packets,strict=True):
            raw,err=child.communicate(timeout=60)
            self.assertEqual(child.returncode,0,err.decode()[:400])
            r=parse(raw)
            self.assertTrue(receipt_ok(r,self.r.pins['services'][0],self.r.book,packet))
            results.append(r['body'])
        return sorted(results,key=lambda x:x['seq'])

    @staticmethod
    def finish_child(child):
        if child.poll() is None:
            child.kill()
            child.communicate()


class Preservation(Concurrent):
    def configure(self,t):
        for p in t['people'].values():
            p['preservation']['lapse']=wall()+120000

    def instruments(self,person,permitted):
        f=self.answer(self.case(person))
        self.apply(f)
        self.act('voice','correct-finding',finding=f['finding'])
        self.assertEqual(self.s()['people'][self.k(person)]['processing'],'preserve')
        right=self.t['people'][self.k(person)]['preservation']
        packets={i:self.packet('nextCare' if i in permitted else 'operator','preserve',
                 id=right['id'],person=self.k(person),instrument=right['instrument'],
                 protest=False) for i in 'XY'}
        self.assertNotEqual(packets['X']['body']['id'],packets['Y']['body']['id'])
        self.assertEqual(packets['X']['body']['data'],packets['Y']['body']['data'])
        return right,packets

    def check_record(self,right,winner):
        s=self.s()
        rows=[e for e in s['maintenance'] if e['id']==right['id']]
        self.assertEqual([x['act'] for x in rows],[winner] if winner else [])
        if winner:
            contract=s['contracts'][right['id']]
            self.assertTrue(contract['priorOnly'])
            self.assertEqual(contract['instrument'],right['instrument'])
            self.assertEqual(contract['receipt'],winner)
        else:
            self.assertNotIn(right['id'],s['contracts'])
        self.assertFalse(s['entries'])

    def orders(self,permitted):
        for person,order in [('a','XY'),('b','YX')]:
            right,packets=self.instruments(person,permitted)
            winner=None
            for i in order:
                want='refused' if i not in permitted else 'held' if winner else 'ok'
                out=self.send(packets[i],want)
                if want=='ok':
                    self.assertTrue(out['kept'])
                    self.assertFalse(out['acceptance'])
                    winner=digest(packets[i])
                self.check_record(right,winner)

    def test_only_first_instrument_eligible_in_either_preservation_order(self):
        self.orders('X')

    def test_only_second_instrument_eligible_in_either_preservation_order(self):
        self.orders('Y')

    def test_both_instruments_eligible_in_either_preservation_order(self):
        self.orders('XY')

    def test_neither_instrument_eligible_in_either_preservation_order(self):
        self.orders('')

    def test_preservation_in_two_interpreters_has_one_retained_instrument(self):
        right,packets=self.instruments('a','XY')
        first,last=self.compete(list(packets.values()))
        self.assertEqual((first['status'],last['status']),('ok','held'))
        self.check_record(right,first['request'])


class Precedence(Concurrent):
    def configure(self,t):
        t['lines']['own'].update(attention=1,fee=1)

    def claim(self,who='a',dev='fresh'):
        epoch=self.s()['people'][self.k(who)]['epoch']
        return dict(epoch=epoch,device=self.k(dev),proof=self.device_proof(who,dev,epoch))

    def test_death_arrival_retires_pending_clear_and_return_keeps_both_earlier_acts(self):
        first=self.answer(self.case())
        self.apply(first)
        h=self.act('a','raise-failure',line='north',evidence='prior gap')['hold']
        before=self.reconsider('nextCare',hold=h)
        self.reconsider('db','b',hold=h)
        fault=self.act('a','raise-failure',line='north',evidence='later gap')['hold']
        stage=self.reconsider('nextCare',hold=fault,end=False)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        self.d.guard('nextCare','clear',stage,dict(stage=stage))
        pending=self.packet('nextCare','clear',stage=stage)
        arrived=self.act('bell','knock',target=self.k('a'),mode='death')
        self.send(pending,'refused')
        self.assertEqual(len(holds_for(self.s(),'north')),2)
        self.act('nextCare','describe-clear','held',person=self.k('a'),hold=fault)
        self.act('nextHouse','describe-clear','refused',person=self.k('a'),hold=fault)
        v=self.act('a','check-state',check=arrived['check'])
        self.answer(v,who='voice2',want='held')
        self.act('operator','process-knock',check=v['check'])
        f=self.act('voice2','conclude-check',check=v['check'],inquiry=v['inquiry'])
        self.assertFalse(f['transfer'])
        self.assertTrue(self.s()['people'][self.k('a')]['uncertain'])
        transition=self.apply(f,'voice2')
        self.assertEqual((transition['earlier'],transition['now']),('incapacity','death'))
        self.act('nextCare','clear','refused',stage=stage)
        self.act('nextCare','describe-clear','refused',person=self.k('a'),hold=fault)
        later=self.reconsider('nextHouse',hold=fault)
        self.assertEqual(holds_for(self.s(),'north'),[(fault,self.k('b'))])
        opening=self.act('a','begin-return',**self.claim())['opening']
        result=self.returning('a',opening)
        view=result['account']
        transitions=view['succession']
        self.assertEqual([(x['mode'],x['signedBy'],x['basis']) for x in transitions],
                         [('incapacity',self.k('voice'),first['consequence']),
                          ('death',self.k('voice2'),f['consequence'])])
        clears=[a for a in view['acts'] if a['kind']=='clear']
        self.assertFalse(view['restoredHolds'])
        self.assertLess(transitions[0]['seq'],clears[0]['seq'])
        self.assertLess(clears[0]['seq'],transitions[1]['seq'])
        self.assertLess(transitions[1]['seq'],clears[1]['seq'])
        self.assertEqual([(x['id'],x['by']) for x in clears],
                         [(before['state'],self.k('nextCare')),(later['state'],self.k('nextHouse'))])
        self.assertTrue(all(x['onMyBehalf'] for x in clears))
        self.assertFalse(self.s()['people'][self.k('a')]['absent'])
        self.assertEqual(holds_for(self.s(),'north'),[(fault,self.k('b'))])

    def test_bad_death_evidence_keeps_question_open_and_only_examined_denial_ends_uncertainty(self):
        self.act('a','no',line='own')
        prior=self.answer(self.case())
        self.apply(prior)
        case=self.case(mode='death')
        old=self.packet('voice','check-answer',**self.reply_data(case))
        self.outsider_answer(case,'other')
        for changes in [dict(mode='incapacity'),dict(proof='unselected document')]:
            self.answer(case,want='held',**changes)
        current=self.act('a','check-state',check=case['check'])
        self.assertEqual(len(current['bad']),2)
        self.assertTrue(all(x['by']==self.k('voice') and x['struck'] for x in current['accounts']))
        self.assertEqual(self.s()['people'][self.k('a')]['finding'],prior['finding'])
        self.act('nextCare','describe-reopen','held',person=self.k('a'),line='own')
        self.answer(current,'voice2','deny')
        self.assertFalse(self.s()['people'][self.k('a')]['uncertain'])
        self.assertTrue(self.reconsider('nextCare')['available'])
        next_case=self.case(mode='death')
        self.send(old,'refused')
        self.answer(self.case('b',mode='death'),inquiry=case['inquiry'],want='refused')
        pending=self.act('a','check-state',check=next_case['check'])
        self.assertFalse(pending['observations'])
        self.assertTrue(pending['waiting'])
        self.apply(self.answer(pending))
        self.assertEqual(self.s()['people'][self.k('a')]['absent'],'death')

    def test_wrong_signed_and_unverified_death_answers_cannot_preempt_the_prepared_answer(self):
        self.apply(self.answer(self.case()))
        case=self.case(mode='death')
        ready=self.packet('voice','check-answer',**self.reply_data(case))
        other=self.paid_motion('stranger','check-answer',**self.reply_data(case))
        self.send({**ready,'signature':other['signature']},'refused')
        out=self.send(other,'refused')
        self.assertTrue(out['checkUnchanged'])
        self.assertFalse(self.s()['cases'][case['check']]['answers'])
        f=self.send(ready)
        self.assertEqual(self.s()['findings'][f['finding']]['by'],[self.k('voice')])
        self.assertEqual(self.apply(f)['now'],'death')

    def test_return_deposited_ahead_of_a_prepared_transfer_keeps_the_queue_and_no_inert(self):
        self.offer(self.body('first',delay=20000))
        self.offer(self.body('outside',delay=20000),want='held')
        no=self.act('a','no',line='own')
        self.apply(self.answer(self.case()))
        next_claim=self.answer(self.case(mode='death'))
        pending=self.packet('voice','apply-finding',finding=next_claim['finding'],
                            consequence=next_claim['consequence'])
        opening=self.act('a','begin-return',**self.claim())['opening']
        p=self.packet('a','own-return',opening=opening)
        Entrance(self.path).leave(p)
        self.send(pending,'held')
        result=self.r.receipt(digest(p))['body']
        self.assertEqual(result['status'],'ok')
        self.assertEqual(result['result']['stopped'],['own'])
        s=self.s()
        self.assertEqual(s['no']['own'][self.k('a')],no['act'])
        self.assertIsNone(s['people'][self.k('a')]['absent'])
        self.assertEqual(s['pressure']['own']['waiting'][0]['state'],'concluded by refusal')
        self.assertNotIn('atUse',s['consequences'][next_claim['consequence']])
        self.assertFalse(s['manifest'])

    def test_two_independent_presentations_apply_the_death_transition_once(self):
        self.apply(self.answer(self.case()))
        f=self.answer(self.case(mode='death'))
        jobs=[self.packet('voice','apply-finding',consequence=f['consequence'],
                          finding=f['finding']) for _ in range(2)]
        first,last=self.compete(jobs)
        self.assertEqual((first['status'],last['status']),('ok','refused'))
        s=self.s()
        self.assertEqual(s['consequences'][f['consequence']]['act'],first['request'])
        self.assertEqual(sum(x['event']=='succession' and x['condition']=='death'
                             for x in s['motions'][self.k('a')]),1)

    def test_rejected_or_repeated_device_cannot_turn_one_opening_into_a_second_claim(self):
        self.act('a','report-loss')
        claim=self.claim()
        wrong=self.device_proof('b','fresh',claim['epoch'])
        for _ in range(3):
            self.act('a','begin-return','refused',**{**claim,'proof':wrong})
            self.act('a','begin-return','refused',**claim,ticket='outside')
        self.assertFalse(self.s()['returns'])
        first=self.packet('a','begin-return',**claim)
        opening=self.send(first)['opening']
        self.send(first,'refused')
        self.act('a','begin-return','refused',**claim)
        s=self.s()
        self.assertEqual(s['returns'][self.k('a')]['id'],opening)
        self.assertFalse(s['people'][self.k('a')]['competing'])
        self.assertFalse(s['tickets'])
        self.returning('a',opening)
        self.assertEqual(self.s()['returns'][self.k('a')]['state'],'complete')


class SpecialTerms(Live):
    def configure(self,t):
        t['people'][self.k('a')]['death'].update(successor=self.k('nextCare'),hold='stand',clear=False)
        for key,mode in [('b','stand'),('c','end')]:
            t['people'][self.k(key)]['death'].update(hold=mode,successor=None,clear=False,reopen=False)
        del t['safety'][self.k('nextHouse')]

    def test_shared_successor_key_loses_the_earlier_clearing_power(self):
        h=self.act('a','raise-failure',line='own',evidence='a missing copy')['hold']
        self.act('a','no',line='own')
        self.apply(self.answer(self.case()))
        step=self.reconsider('nextCare',hold=h,end=False)
        self.apply(self.answer(self.case(mode='death')))
        self.act('nextCare','clear','refused',stage=step)
        self.act('nextCare','describe-clear','refused',person=self.k('a'),hold=h)
        self.assertFalse(self.reconsider('nextCare')['available'])
        self.assertEqual(holds_for(self.s(),'own'),[(h,self.k('a'))])

    def test_stand_and_end_are_separate_hold_choices_and_neither_grants_a_clearer(self):
        for name,line,retained in [('b','north',True),('c','east',False)]:
            who=self.k(name)
            h=self.act(name,'raise-failure',line=line,evidence='one missing record')['hold']
            self.apply(self.answer(self.case(name)))
            f=self.answer(self.case(name,'death'))
            self.apply(f)
            for actor in ('nextCare','nextHouse'):
                self.act(actor,'describe-clear','refused',person=who,hold=h)
            s=self.s()
            self.assertEqual((h,who) in holds_for(s,line),retained)
            self.assertNotIn(who,[v['person'] for v in s['clearings'].values()])
            self.assertIsNone(self.t['people'][who]['death']['successor'])
            device='fresh' if retained else 'fresh2'
            epoch=s['people'][who]['epoch']
            opening=self.act(name,'begin-return',epoch=epoch,device=self.k(device),
                             proof=self.device_proof(name,device,epoch))['opening']
            account=self.returning(name,opening)['account']
            expected=[] if retained else [dict(hold=h,basis=f['consequence'],
                          transition=s['consequences'][f['consequence']]['act'])]
            self.assertEqual(account['restoredHolds'],expected)
            self.assertIn((h,who),holds_for(self.s(),line))
            self.assertIn(h,next(r for r in account['duties'] if r['line']==line)['holds'])


class Terms(Live):
    active=False

    def configure(self,t):
        t['lines']['own'].update(fee=2,attention=4)

    def test_enrolled_purse_and_order_are_visible_and_the_prior_source_rate_is_rejected(self):
        shown=describe(self.t,self.k('a'))['protection']['own']
        self.assertEqual(shown['allowance'],dict(name='own',issuer=self.k('requester'),
                         fee=2,limit=4,periodMs=self.t['limits']['period']))
        for edit in [lambda p:p.update(threshold=1),lambda p:p.pop('fee'),
                     lambda p:p.update(attention=0),lambda p:p.update(fee=0),
                     lambda p:p.update(paths=['desk','desk']),lambda p:p.update(fee=5)]:
            t=deepcopy(self.t)
            edit(t['lines']['own'])
            with self.assertRaises(Invalid):
                self.r.declare(t)
        declared=self.r.declare(self.t)
        for edit in [lambda t:t['lines']['own'].update(fee=1),
                     lambda t:t['people'][self.k('a')].pop('order'),
                     lambda t:t['lines']['own'].update(issuer=self.k('agent'))]:
            t=deepcopy(self.t)
            edit(t)
            self.act('prior','propose-setup','refused',terms=t,declaration=declared)
        self.assertIsNone(self.s()['plan'])
        self.d.enroll()
        self.offer(self.body(delay=20000))
        self.assertEqual(self.act('a','allowance',line='own')['spent'],2)


class Requests(Concurrent):
    def configure(self,t):
        self.visitors=['visitor'+str(i) for i in range(12)]
        for name in self.visitors:
            key=Key.new()
            self.d.keys[name]=key
            self.d.pub[name]=key.pub
            self.d.lookup[key.pub]=name
            t['roles']['agent'].append(key.pub)
        t['lines']['north'].update(attention=72,fee=2)
        t['lines']['own'].update(attention=2,fee=1)
        t['limits']['period']=180000

    def signed_place(self,b,who,label):
        return self.d.keys['requester'].sign('attention',dict(book=self.r.book,caller=self.k(who),
            request=digest(b),id=label,until=wall()+150000))

    def test_one_four_and_twelve_presenters_draw_equally_and_get_one_route_per_effect(self):
        for index,width in enumerate((1,4,12),1):
            b=self.body('one-effect-'+str(width),'online',delay=120000,window=160000)
            b['pursuit']=[self.k(who) for who in self.visitors]
            proposals=set()
            for i in range(12):
                who=self.visitors[i%width]
                proposals.add(self.offer(b,who))
            self.assertEqual(len(proposals),1)
            s=self.s()
            self.assertEqual(len(s['routeLedger']),index)
            self.assertEqual(len(s['asks']),index)
            self.assertEqual(len(s['tickets']),12*index)
            self.assertEqual(s['pressure']['north']['charged'],24*index)
            self.assertFalse(s['pressure']['north']['waiting'])
            self.assertEqual(s['controls']['north']['floor'],'everyday')
            self.assertEqual(len({s['arrivals'][x['act']]['by'] for x in s['groups']['north'][-12:]}),width)
            self.assertFalse(s['asks'][next(iter(proposals))]['votes'])
        self.offer(self.body('late','counter',agent='other',delay=15000),'other','held')
        self.assertEqual(self.act('b','allowance',line='north')['spent'],72)
        self.assertFalse(self.s()['manifest'])

    def test_one_ticket_raced_across_two_interpreters_pays_for_exactly_one_presentation(self):
        b=self.body('named',delay=50000,window=80000)
        ticket=self.signed_place(b,'requester','one')
        jobs=[self.packet('requester','ask',request=b,ticket=ticket) for _ in range(2)]
        first,other=self.compete(jobs)
        self.assertEqual((first['status'],other['status']),('ok','refused'))
        self.assertEqual(other['reason'],'spent place')
        self.assertEqual(list(self.s()['arrivals']),[first['request']])
        self.assertEqual(self.act('da','allowance',line='own')['spent'],1)

    def test_unfunded_variations_and_paid_repeats_cannot_change_either_hold(self):
        h=self.act('a','raise-failure',line='north',evidence='receipt missing')['hold']
        b=self.body('noise','counter',delay=95000,window=140000)
        for i,who in enumerate(self.visitors):
            value={**b,'occurrence':'variant-'+str(i),'pursuit':[self.k(who)]}
            if i%2:
                value['path']='online'
            self.act(who,'ask','refused',request=value,ticket=None)
            if i==5:
                valid=self.body('valid','counter',delay=95000,window=140000,agent='other')
                legit=self.offer(valid,'other')
        self.assertEqual(len(self.s()['asks']),1)
        self.assertEqual(self.s()['pressure']['north']['charged'],2)
        noise=self.offer(b)
        self.assertEqual(self.offer({**b,'occurrence':'please','path':'online'}),noise)
        self.vote(legit,valid,want='held')
        self.assertEqual(set(holds_for(self.s(),'north')),{(h,self.k('a')),(h,self.k('b'))})
        self.assertEqual(self.s()['controls']['north']['floor'],'everyday')
        self.assertFalse(self.s()['manifest'])

    def test_private_exit_and_prior_no_survive_invalid_free_and_paid_demand(self):
        b=self.body('private',delay=95000,window=140000)
        a=self.offer(b,'da')
        review=self.act('da','review-ask',ask=a)
        vote=dict(ask=a,review=review['review'],shown=digest(review['view']),until=b['batch'][0]['until'])
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        self.d.guard('a','yes',review['review'],vote)
        packet=self.packet('da','yes',**vote)
        extra=self.body('ordinary',delay=95000,window=140000)
        for i in range(6):
            who=self.visitors[i]
            value={**extra,'pursuit':[self.k(who)]}
            invalid=self.packet(who,'ask',request=value,ticket=None)
            invalid['body']['data']['request']['occurrence']='edited'
            self.send(invalid,'refused')
            self.offer(value,who,want='ok' if i<2 else 'held')
            if i==2:
                Entrance(self.path).leave(self.packet('aExit','private-exit',occasion=review['review']))
        self.send(packet,'held')
        self.assertEqual(self.s()['ceremonies'][review['review']]['state'],'canceled')
        old=self.vote(a,b)
        stop=self.act('a','no',line='own')
        self.act('da','commit','refused',ask=a,basis=old)
        self.offer(extra,want='held')
        s=self.s()
        self.assertEqual(s['no']['own'][self.k('a')],stop['act'])
        self.assertEqual(s['pressure']['own']['charged'],2)
        self.assertEqual(len(s['pressure']['own']['waiting']),5)
        self.assertTrue(all(r['state']=='concluded by refusal' for r in s['pressure']['own']['waiting']))
        self.assertFalse(s['manifest'])

    def test_earlier_signed_place_can_wait_while_personal_work_proceeds_at_the_reviewed_cost(self):
        b=self.body('personal',delay=95000,window=140000)
        a=self.offer(b,'da')
        review=self.act('da','review-ask',ask=a)
        earlier=self.body('early',delay=95000,window=140000,agent='other')
        ticket=self.signed_place(earlier,'other','saved')
        for i in range(4):
            self.offer(self.body('paid'+str(i),delay=95000,window=140000),want='ok' if i<2 else 'held')
        self.act('other','ask','held',request=earlier,ticket=ticket)
        self.assertEqual(self.act('da','review-ask',ask=a)['view'],review['view'])
        data=dict(ask=a,review=review['review'],shown=digest(review['view']),until=b['batch'][0]['until'])
        after(max(0,review['step']['earliest']+5-wall()))
        self.d.guard('a','yes',review['review'],data)
        self.act('da','yes',**data)
        self.act('da','commit',ask=a,basis=review['view']['authority'])
        self.offer(self.body('another',delay=95000,window=140000),want='held')
        s=self.s()
        self.assertEqual(len(s['pressure']['own']['waiting']),4)
        self.assertEqual(s['pressure']['own']['waiting'][2]['request'],earlier)
        self.assertEqual(list(s['manifest']),['personal-0'])
        self.assertEqual(s['manifest']['personal-0']['ask'],a)
        self.assertEqual(s['controls']['own']['floor'],'everyday')

    def test_personal_copies_and_retries_do_not_inflate_signed_commitment_history(self):
        b=self.body('one','counter',units=4,delay=95000,window=140000)
        a=self.offer(b,'da')
        for person in ('db','da','db','da'):
            self.assertEqual(self.offer({**b,'path':'online'},person),a)
        self.assertEqual(self.s()['controls']['north']['floor'],'everyday')
        basis=self.vote(a,b)
        self.act('da','commit','held',ask=a,basis=basis)
        self.vote(a,b,'db')
        self.act('db','commit','refused',ask=a,basis=basis)
        self.act('da','commit','refused',ask=a,basis=digest('different'))
        self.act('da','commit',ask=a,basis=basis)
        self.act('da','commit','refused',ask=a,basis=basis)
        another=self.body('another','online',units=1,delay=95000,window=140000)
        later=self.offer(another,'db')
        view=self.act('db','review-ask',ask=later)['view']
        self.assertEqual((view['tier'],view['priorExposure']),('serious',4))
        s=self.s()
        self.assertEqual(len(s['manifest']),1)
        self.assertEqual(len(s['manifest']['one-0']['yeses']),2)
        self.assertFalse(s['tickets'])
        self.assertEqual(s['exposure']['north']['held'],4)


class Arrivals(Live):
    def configure(self,t):
        t['lines']['own'].update(attention=1,fee=1)
        t['people'][self.k('c')]['failure']=None

    def caller(self,who,op,want='ok',**data):
        packet=self.packet(who,op,**data)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['status'],body['request']),(want,digest(packet)))
        return body['result']

    def test_standing_arrivals_survive_a_full_purse_and_a_later_knock_extends_provisional_work(self):
        self.offer(self.body(delay=95000,window=140000))
        self.offer(self.body('delayed',delay=95000,window=140000),want='held')
        target=dict(target=self.k('a'),mode='incapacity')
        denied=self.caller('stranger','knock','refused',**target)
        self.assertFalse(denied['determination'])
        self.assertFalse(self.s()['cases'])
        opening=self.caller('bell','knock',**target)
        key=opening['check']
        first=self.caller('a','check-state',check=key)
        self.assertTrue(self.answer(first,want='held')['provisional'])
        arrivals=[opening]
        for i in range(5):
            arrivals.append(self.caller('bell','knock',**target))
            self.assertEqual(arrivals[-1]['check'],key)
            self.assertEqual(arrivals[-1]['charge'],0)
        view=self.caller('a','check-state',check=key)
        self.assertEqual(view['waitingFrom'],opening['arrival'])
        self.assertEqual(view['costs']['repeatWork'],5)
        repetition=view['costs']['items'][-1]
        self.assertEqual((repetition['payer'],repetition['admissionCharge']),('repeat presenter',0))
        self.assertEqual(repetition['receipts'],[k['token'] for k in view['knocks'][1:]])
        self.assertEqual(len(set(repetition['receipts'])),5)
        self.assertEqual(view['costs']['person'],0)
        self.assertEqual([r['at'] for r in view['knocks']],[r['arrival'] for r in arrivals])
        self.assertTrue(all(r['credit']=='a key with standing' for r in view['knocks']))
        self.assertNotIn(self.k('bell').encode(),encode(view))
        self.assertNotIn(self.k('stranger').encode(),encode(view))
        events=self.caller('a','motion',since=0)['events']
        self.assertTrue(any(e['event']=='without standing' for e in events))
        for left in reversed(range(6)):
            result=self.caller('operator','process-knock',check=key)
            self.assertEqual((result['remain'],result['waitingFrom']),(left,opening['arrival']))
            if left:
                self.act('voice','conclude-check','held',check=key,inquiry=first['inquiry'])
                self.assertFalse(self.s()['findings'])
        applied=self.s()['cases'][key]
        self.assertEqual([e['token'] for e in applied['examined']],[e['token'] for e in view['knocks']])
        self.assertEqual(self.s()['pressure']['own']['charged'],1)
        answer=self.act('voice','conclude-check',check=key,inquiry=first['inquiry'])
        self.assertFalse(answer['transfer'])
        self.assertIsNone(self.s()['people'][self.k('a')]['absent'])

    def test_a_missing_setup_consequence_stops_examination_and_costs_the_service(self):
        self.act('c','no',line='east')
        opened=self.caller('bell','knock',target=self.k('c'),mode='incapacity')
        key=opened['check']
        self.assertEqual(opened['charge'],0)
        before=self.s()['people'][self.k('c')]
        first=self.caller('c','check-state',check=key)
        self.assertTrue(first['setupDefect'])
        self.assertFalse(first['examinationAvailable'])
        self.act('voice','intervene','held',check=key,channel='private',wording='No reply is required.')
        self.answer(first,decision='cannot-determine',want='held')
        after_failure=self.caller('c','check-state',check=key)
        self.assertGreater(after_failure['costs']['serviceWork'],first['costs']['serviceWork'])
        self.assertEqual(after_failure['costs']['person'],0)
        self.assertFalse(after_failure['accounts'])
        self.assertFalse(after_failure['interventions'])
        s=self.s()
        self.assertEqual(s['people'][self.k('c')],before)
        self.assertIn(self.k('c'),s['no']['east'])
        self.assertFalse(s['findings'])
        self.assertFalse(s['consequences'])
