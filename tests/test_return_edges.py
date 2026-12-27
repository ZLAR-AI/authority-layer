from contextlib import closing
from copy import deepcopy
import secrets
import shutil
import sqlite3

from authority.codec import Invalid, Unavailable, digest, encode, verifies, wall
from authority.enrollment import Practice, review_material
from authority.record import Entrance, Register
from authority.terms import check_terms, RISKS
from .common import Live, after


class ReturnEdges(Live):
    def start(self,dev='fresh',**extra):
        epoch=self.s()['people'][self.k('a')]['epoch']
        return self.act('a','begin-return',device=self.k(dev),epoch=epoch,
                        proof=self.device_proof(dev=dev,epoch=epoch),**extra)['opening']

    def late(self,dev='fresh2',want='ok'):
        epoch=self.s()['people'][self.k('a')]['epoch']
        return self.act('a','contest-return',want,device=self.k(dev),epoch=epoch,
                        proof=self.device_proof(dev=dev,epoch=epoch))

    def caller(self,who,op,want='ok',**kw):
        pkt=self.packet(who,op,**kw)
        ans=self.r.response(pkt)
        self.assertTrue(verifies(ans,self.r.pins['services'][0],'caller-reply'))
        body=ans['body']
        self.assertEqual((body['request'],body['status']),(digest(pkt),want))
        return body

    def test_a_named_inquiry_survives_a_second_holders_clearing_without_becoming_a_search(self):
        h=self.act('a','raise-failure',line='north',evidence='first report')['hold']
        first=self.reconsider(hold=h)
        query=dict(hold=h,person=self.k('a'),state=first['state'],pair=[0,1])
        packet=self.packet('reader','read-statement',**query)
        other=self.reconsider('db','b',hold=h)
        foreign=self.act('a','raise-failure',line='own',evidence='different report')['hold']
        for change in (dict(state='*'),dict(state=[first['state']]),dict(hold=foreign),
                       dict(state=other['state']),dict(search=True),dict(state='current')):
            refused=self.caller('reader','read-statement','refused',**{**query,**change})
            self.assertEqual(refused['result'],{})
        self.assertEqual(self.caller('b','read-statement','refused',**query)['result'],{})
        changed=deepcopy(packet)
        changed['body']['data']['state']=other['state']
        self.send(changed,'refused')
        self.assertFalse(self.s()['spentQueries'])
        sent=self.send(packet)
        self.assertEqual(sent,{'statement':first['statement'],'inquiry':digest(packet)})
        self.send(packet,'refused')
        read=self.s()['spentQueries']
        self.assertEqual(len(read),1)
        self.assertEqual(read[0]['key'],self.k('reader'))
        self.assertEqual(read[0]['request'],digest(packet))
        self.assertEqual(self.act('a','account',since=0,sections=['notices'],order='forward')
                         ['sections']['notices'][-1]['kind'],'statement read')

    def test_two_stores_recover_the_use_record_but_a_changed_piece_stops_the_desk(self):
        h=self.act('a','raise-failure',line='own',evidence='observation')['hold']
        saved=self.reconsider(hold=h)
        pkt=self.packet('reader','read-statement',hold=h,person=self.k('a'),state=saved['state'],pair=[1,2])
        self.send(pkt)
        observed=self.s()['spentQueries'][0]
        token=digest(['read',digest(pkt)])
        with self.r._connection() as db:
            for pair in ([0,1],[0,2],[1,2]):
                self.assertEqual(self.r._read_split(db,token,pair),observed)
        copy=self.path.parent/'incident'
        shutil.copytree(self.path,copy)
        other=Register(copy,self.d.pw)
        self.assertEqual(other.audit()['localReplay'],'matched')
        with closing(sqlite3.connect(copy/'personal.sqlite')) as db,db:
            self.assertEqual(db.execute('DELETE FROM pieces WHERE token=?',(token,)).rowcount,1)
        with other._connection() as db:
            self.assertEqual(other._read_split(db,token,[0,2]),observed)
        with self.assertRaises(Unavailable):
            other.submit(pkt)
        with self.assertRaises(Unavailable):
            other.audit()
        self.send(pkt,'refused')
        self.assertEqual(self.s()['spentQueries'],[observed])

    def test_death_succession_completed_reading_and_pending_clearing_have_distinct_outcomes(self):
        first,second=[self.act('a','raise-failure',line='own',evidence=x)['hold'] for x in ('one','two')]
        self.apply(self.answer(self.case(mode='death')))
        done=self.reconsider('nextHouse','a',hold=first)
        read=self.act('reader','read-statement',hold=first,person=self.k('a'),state=done['state'],pair=[1,0])
        pending=self.reconsider('nextHouse','a',hold=second,end=False)
        after(50)
        self.d.guard('nextHouse','clear',pending,dict(stage=pending))
        queued=self.packet('nextHouse','clear',stage=pending)
        opening=self.start()
        receipt=self.caller('a','own-return',opening=opening)
        result=receipt['result']
        self.assertEqual(result['retired'],self.k('da'))
        self.assertEqual(result['instrument'],self.k('fresh'))
        account=result['account']
        self.assertEqual(account['succession'][0]['attestedBy'],[self.k('voice')])
        self.assertEqual(account['succession'][0]['mode'],'death')
        row=next(item for item in account['acts'] if item['id']==done['state'])
        self.assertEqual(row['by'],self.k('nextHouse'))
        self.assertEqual(row['custody'],done['statement'])
        self.assertEqual([x['stage'] for x in account['interrupted']],[pending])
        self.assertTrue(any(n.get('inquiry')==read['inquiry'] and n['reader']==self.k('reader')
                            for n in account['notices']))
        self.send(queued,'refused')
        self.act('nextHouse','describe-clear','refused',hold=second,person=self.k('a'))
        self.assertEqual(self.s()['failures'][first]['decisions'][self.k('a')],done['state'])
        self.assertFalse(self.s()['failures'][second]['decisions'])
        self.assertEqual(self.s()['staged'][pending]['status'],'retired')
        self.reconsider('fresh','a',hold=second)
        self.assertEqual(len(self.s()['clearings']),2)

    def test_a_directed_return_preserves_two_holds_and_a_no_despite_foreign_or_edited_acts(self):
        no=self.act('a','no',line='north')['act']
        before=[self.act('a','raise-failure',line='north',evidence=x)['hold'] for x in ('first','next')]
        self.apply(self.answer(self.case()))
        target=self.k('a')
        ep=self.s()['people'][target]['epoch']
        self.act('a','begin-return','refused',device=self.k('fresh2'),epoch=ep,proof=self.device_proof(epoch=ep))
        self.act('a','begin-return','refused',device=self.k('firstAid'),epoch=ep,
                 proof=self.device_proof(dev='firstAid',epoch=ep))
        op=self.start()
        self.act('firstAid','position',person=target)
        self.act('firstAid','describe-clear','refused',hold=before[0],person=target)
        packet=self.packet('a','own-return',opening=op)
        for speaker in ('stranger','firstAid','b','da'):
            self.act(speaker,'own-return','refused',opening=op)
            self.act(speaker,'return-copy','refused',opening=op)
        self.act('a','own-return','refused',opening=op,countersignature=self.k('firstAid'))
        self.act('a','own-return','refused',opening=op,device=self.k('fresh2'))
        self.assertEqual(self.s()['people'][target]['absent'],'incapacity')
        receipt=self.send(packet)
        self.send(packet,'refused')
        self.assertEqual(receipt['declarant'],target)
        self.assertEqual(receipt['helpers'][0]['by'],self.k('firstAid'))
        self.assertEqual(self.s()['no']['north'][target],no)
        self.assertTrue(all(not self.s()['failures'][h]['decisions'] for h in before))
        self.assertEqual(self.s()['devices'][self.k('fresh')],target)
        self.assertFalse(self.reconsider('fresh','a','north')['available'])
        self.assertNotIn(target,self.s()['no']['north'])

    def test_an_unanswered_contest_and_first_account_survive_another_absence(self):
        old=self.act('a','no',line='own')['act']
        self.apply(self.answer(self.case()))
        first=self.start()
        self.act('a','own-return',opening=first)
        return_id=self.d.last['request']
        contest=self.late()['contest']
        foreign=self.act('b','no',line='north')['act']
        for item in (old,foreign):
            self.act('a','answer-contest','refused',contest=contest,answer='act',act=item)
        after(30)
        self.apply(self.answer(self.case(mode='death')))
        second=self.start(dev='returner')
        returned=self.act('a','own-return',opening=second)
        self.assertEqual({x['mode'] for x in returned['account']['succession']},{'incapacity','death'})
        reread=self.act('returner','return-account',since=0,sections=['acts','motion'],order='forward')
        self.assertEqual(sum(x['kind']=='return' for x in reread['sections']['acts']),2)
        self.assertTrue(any(x.get('contest')==contest for x in reread['sections']['motion']))
        def dispute():
            return self.s()['returns'][self.k('a')]['contests'][contest]
        self.assertEqual(dispute()['return'],return_id)
        self.assertIsNone(dispute()['response'])
        own=self.act('a','no',line='north')['act']
        self.act('a','answer-contest',contest=contest,answer='act',act=own)
        self.assertEqual(dispute()['response']['linked'],own)
        self.assertEqual(self.s()['no']['north'][self.k('a')],own)

    def test_only_disclosed_roles_receive_each_dated_exposure_notice(self):
        target=self.k('a')
        self.act('firstAid','position',person=target)
        self.act('a','report-loss')
        op=self.start()
        first=self.caller('a','return-copy',opening=op)
        self.act('altAid','position',person=target)
        second=self.caller('a','return-copy',opening=op)
        self.late(want='held')
        s=self.s()
        self.assertEqual([e['view'] for e in s['disclosures']],[x['result']['copy'] for x in (first,second)])
        self.assertEqual([e['disclosure'] for e in s['corrections']],[x['request'] for x in (first,second)])
        self.assertTrue(all(e['sequestered'] for e in s['disclosures']))
        for who in ('a','fresh','fresh2','firstAid','altAid'):
            view=self.caller(who,'exposure-notice')
            events=view['result']['events']
            times=[e['when'] for e in events]
            self.assertEqual(times,[x['result']['copy']['asOf'] for x in
                                    ([second] if who=='altAid' else [first,second])])
            self.assertTrue(all(e['cost']=='service' for e in events))
            self.assertFalse(view['result']['accessGranted'])
            for name in ('a','firstAid','altAid','fresh','fresh2'):
                self.assertNotIn(self.k(name).encode(),encode(view))
            if who in ('firstAid','altAid'):
                self.assertEqual(events[0]['classes'],['positioning role'])
        self.caller('extraAid','exposure-notice','refused')
        self.caller('a','account','fenced',since=0)
        self.assertEqual(self.s()['returns'][target]['state'],'frozen')

    def test_a_freeze_before_any_copy_creates_no_disclosure_or_exposure_notice(self):
        self.apply(self.answer(self.case()))
        op=self.start()
        self.late(want='held')
        self.assertEqual(self.s()['returns'][self.k('a')]['state'],'frozen')
        self.assertEqual(self.s()['disclosures'],[])
        self.assertEqual(self.s()['corrections'],[])
        self.caller('a','return-copy','fenced',opening=op)
        for name in ('a','fresh','fresh2'):
            self.caller(name,'exposure-notice','refused')

    def test_successor_cannot_gate_the_objection_to_their_own_clearing_or_change_its_date(self):
        h=self.act('a','raise-failure',line='own',evidence='missing confirmation')['hold']
        self.apply(self.answer(self.case()))
        ref=self.reconsider('nextCare','a',hold=h)['state']
        original=self.s()['clearings'][ref]
        secret=secrets.token_urlsafe(36)
        op=self.start(lodging=digest(secret))
        data=dict(opening=op,secret=secret,target='use',subject=ref,text='This action is disputed.')
        packet=self.packet('stranger','lodge-objection',**data)
        off=self.path/'offline'
        (self.path/'first').rename(off)
        try:
            slip=Entrance(self.path).leave(packet)
            self.assertEqual(slip['copies'],1)
        finally:
            off.rename(self.path/'first')
        self.r.reconcile()
        result=self.r.receipt(digest(packet))['body']['result']
        key=result['objection']
        self.assertFalse(result['personallySigned'])
        self.assertFalse(result['decision'])
        self.assertIn(key,self.s()['warnings'][ref])
        self.act('nextCare','answer-administration','refused',objection=key,text='advance correction')
        self.act('nextCare','administration-record','refused',objection=key)
        self.act('operator','notify-administration',objection=key)
        for statement in ('I followed the instruction.','I challenge the stated use.'):
            self.act('nextCare','answer-administration',objection=key,text=statement)
        record=self.act('nextCare','administration-record',objection=key)
        self.assertEqual(record['text'],data['text'])
        self.assertEqual(len(record['answers']),2)
        self.assertTrue(all(a['at']>=result['lodged'] for a in record['answers']))
        self.assertEqual(record['at'],result['lodged'])
        self.act('a','own-return',opening=op)
        self.assertEqual(self.act('fresh','adopt-objection',objection=key)['original'],result['lodged'])
        self.act('fresh','adopt-objection','refused',objection=key)
        self.assertEqual(self.s()['warnings'][ref],[key])
        self.assertEqual(self.s()['clearings'][ref],original)

    def test_objection_targets_are_received_without_administrator_or_operator_consent(self):
        self.apply(self.answer(self.case()))
        op=self.start()
        targets=['act','attribution','accounting','use','premises']
        keys=[self.act('a','objection',opening=op,target=t)['objection'] for t in targets]
        s=self.s()
        self.assertEqual([s['objections'][k]['target'] for k in keys],targets)
        self.assertTrue(all(s['objections'][k]['notified'] is None for k in keys))
        self.assertEqual(s['people'][self.k('a')]['absent'],'incapacity')

    def test_walkaway_after_position_cannot_invalidate_a_signed_return_or_reveal_its_outcome(self):
        self.apply(self.answer(self.case()))
        op=self.start()
        target=self.k('a')
        step=self.caller('firstAid','position',person=target)
        self.assertEqual(step['result'],dict(charge=0,declaration=False,transfer=False))
        late=self.packet('firstAid','position',person=target)
        declaration=self.packet('a','own-return',opening=op)
        self.assertNotIn(self.k('firstAid').encode(),encode(declaration))
        self.assertEqual(self.act('firstAid','cut-help',person=target)['charge'],0)
        self.send(late,'refused')
        self.assertTrue(self.act('a','help-routes',person=target)['personal'])
        returned=self.send(declaration)
        self.assertEqual([(h['by'],h['task']) for h in returned['helpers']],
                         [(self.k('firstAid'),task) for task in ('position','cut-help')])
        self.assertEqual(returned['helpers'][0]['act'],step['request'])
        self.assertEqual(returned['declarant'],target)
        self.assertFalse(self.s()['help'][target]['positioned'])
        self.assertFalse(self.s()['failures'])
        self.act('altAid','position','refused',person=target)
        self.act('firstAid','return-account','refused',since=0)
        self.act('firstAid','help-routes','refused',person=target)
        before=encode(self.r.receipt(digest(declaration)))
        self.act('firstAid','acknowledge-help','refused',act=step['request'])
        self.act('b','acknowledge-help','refused',act=step['request'])
        ack=self.caller('a','acknowledge-help',act=step['request'])
        self.assertEqual(ack['result'],{'helper':self.k('firstAid'),'task':'position','published':False})
        self.act('a','acknowledge-help','refused',act=step['request'])
        self.assertEqual(encode(self.r.receipt(digest(declaration))),before)

    def test_private_rehearsal_and_withdrawal_before_absence_require_no_helper_to_return(self):
        target=self.k('a')
        before=self.s()
        practice=Practice(self.t,target)
        self.assertTrue(practice.material['terms']['terms']['help']['self'])
        self.assertIn([self.k('firstAid')],practice.material['examples'][0]['helperRosters'])
        self.assertFalse(practice.try_answer('no')['operatingAuthority'])
        self.assertFalse(practice.try_answer('leave')['operatingAuthority'])
        self.assertEqual(self.s(),before)
        self.act('firstAid','cut-help',person=target)
        self.apply(self.answer(self.case()))
        op=self.start()
        routes=self.act('a','help-routes',person=target)
        self.assertEqual(routes,{'personal':True,'usable':[self.k('altAid')]})
        returned=self.act('a','own-return',opening=op)
        self.assertEqual([item['task'] for item in returned['helpers']],['cut-help'])
        self.assertFalse(self.s()['disclosures'])
        self.assertEqual(self.s()['people'][target]['device'],self.k('fresh'))


class ReturnRenewal(Live):
    def configure(self,t):
        t['limits']['returnWindow']=4000

    def test_expiry_closes_only_the_named_opening_and_cannot_be_spent_as_a_return(self):
        target=self.k('a')
        self.apply(self.answer(self.case()))
        epoch=self.s()['people'][target]['epoch']
        op=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                    proof=self.device_proof(epoch=epoch))['opening']
        self.act('a','restart-return','held',opening=op)
        self.act('firstAid','position',person=target)
        expiry=self.s()['returns'][target]['at']+self.t['limits']['returnWindow']
        after(max(0,expiry+25-wall()))
        self.act('a','return-copy','held',opening=op)
        self.act('a','own-return','held',opening=op)
        self.act('b','restart-return','refused',opening=op)
        self.assertFalse(self.act('a','restart-return',opening=op)['authority'])
        self.act('a','restart-return','refused',opening=op)
        self.act('altAid','position','refused',person=target)
        self.act('a','account','held',since=0)
        self.assertEqual(self.s()['people'][target]['absent'],'incapacity')
        second=self.act('a','begin-return',epoch=epoch,device=self.k('fresh2'),
                        proof=self.device_proof(epoch=epoch,dev='fresh2'))['opening']
        self.act('a','own-return','refused',opening=op)
        self.assertEqual(self.act('a','own-return',opening=second)['helpers'],[])
        self.assertFalse(self.s()['disclosures'])
        self.assertEqual(self.s()['people'][target]['device'],self.k('fresh2'))


class ChosenRoutes(Live):
    active=False

    def configure(self,t):
        self.target=self.k('a')
        self.full=[self.k(x) for x in ('firstAid','altAid','extraAid')]
        self.pair=self.full[:2]
        self.plan=t['people'][self.target]['help']
        self.plan.update(alternatives=[self.full,self.pair],self=False)

    def test_full_election_uses_every_accepted_route_and_preserves_the_named_relief(self):
        self.d.enroll()
        self.assertEqual(self.act('da','help-routes',person=self.target),dict(personal=False,usable=self.full))
        self.apply(self.answer(self.case()))
        ep=self.s()['people'][self.target]['epoch']
        op=self.act('a','begin-return',epoch=ep,device=self.k('fresh'),proof=self.device_proof(epoch=ep))['opening']
        self.act('b','facility-loss','refused',person=self.target,facility='red')
        self.act('a','facility-loss',person=self.target,facility='red')
        self.act('firstAid','position','refused',person=self.target)
        self.act('extraAid','cut-help',person=self.target)
        self.assertEqual(self.act('a','help-routes',person=self.target),dict(personal=False,usable=[self.k('altAid')]))
        self.act('altAid','position',person=self.target)
        result=self.act('a','own-return',opening=op)
        self.assertEqual([x['by'] for x in result['helpers']],[self.k('extraAid'),self.k('altAid')])
        self.assertEqual(result['declarant'],self.target)

    def test_silent_third_helper_leaves_only_the_exact_preselected_pair(self):
        self.d.enroll(skip=['extraAid'],idx=1)
        self.assertNotIn(self.k('extraAid'),self.s()['activation']['duties'])
        self.assertEqual(self.act('a','help-routes',person=self.target),dict(personal=False,usable=self.pair))
        self.act('extraAid','position','refused',person=self.target)
        self.assertEqual(self.s()['activation']['choices'][self.target]['roster'],self.pair)

    def test_no_substitution_or_amended_mandate_can_override_a_full_only_election(self):
        self.plan['alternatives']=[self.full]
        p=self.d.setup_offer()
        changed=deepcopy(self.t)
        changed['people'][self.target]['help']['alternatives'].append(self.pair)
        self.act('extraAid','accept-duty','refused',proposal=p,arrangement=digest(changed))
        self.d.accept(p,skip=['extraAid'])
        view=digest(review_material(self.t,self.target))
        seen=self.act('a','start-setup',proposal=p,material=view)['review']
        terms=self.t['people'][self.target]
        for subset in (self.full,self.pair,self.full[1:]):
            self.act('a','choose-setup','refused',proposal=p,review=seen,arrangement=digest(self.t),
                     roster=subset,clearing=terms['clearing'],readers=terms['read'],risks=digest(RISKS))
        self.assertNotIn(self.target,self.s()['plan']['choices'])
        self.act('prior','activate','held',proposal=p)
        self.assertIsNone(self.s()['terms'])

    def test_sole_help_and_declared_common_dependencies_cannot_certify_a_pair(self):
        for change in (dict(alternatives=[self.pair[:1]]),dict(requiresCountersignature=True),
                       dict(helperHeldComponent=True),
                       dict(candidates={**self.plan['candidates'],self.k('altAid'):[['red','blue']]})):
            t=deepcopy(self.t)
            t['people'][self.target]['help'].update(change)
            with self.assertRaises(Invalid):
                check_terms(t)
        self.assertIsNone(self.s()['terms'])


class ReceiptBoundaries(Live):
    def test_committed_inquiry_survives_loss_of_its_reply_and_cannot_be_reused(self):
        h=self.act('a','raise-failure',line='own',evidence='missing proof')['hold']
        item=self.reconsider(hold=h)
        packet=self.packet('reader','read-statement',hold=h,person=self.k('a'),
                           state=item['state'],pair=[1,0])

        class LostReply(Register):
            def _retain(self,seq,head):
                raise OSError('lost before reply')

        with self.assertRaisesRegex(OSError,'lost before reply'):
            LostReply(self.path,self.d.pw).response(packet)
        reopened=Register(self.path,self.d.pw)
        saved=reopened.receipt(digest(packet))
        self.assertTrue(verifies(saved,reopened.pins['services'][0],'receipt'))
        self.assertEqual(saved['body']['result']['statement'],item['statement'])
        self.assertEqual(reopened.response(packet)['body']['status'],'refused')
        self.assertEqual([u['request'] for u in self.s()['spentQueries']],[digest(packet)])
        self.assertEqual(reopened.audit()['localReplay'],'matched')

    def test_local_delivery_and_both_authorizations_stand_after_death_and_return(self):
        body=self.body(path='counter',delay=6000,window=100000)
        ask=self.approve(body,('da','db'))
        self.enter(ask,body)
        prior=self.s()
        row=body['batch'][0]['id']
        self.assertEqual(prior['entries'][prior['done'][row]]['kind'],'fulfilled')
        self.apply(self.answer(self.case(mode='death')))
        epoch=self.s()['people'][self.k('a')]['epoch']
        op=self.act('a','begin-return',device=self.k('fresh'),epoch=epoch,
                    proof=self.device_proof(epoch=epoch))['opening']
        result=self.act('a','own-return',opening=op)
        seen=next(item for item in result['account']['rows'] if item['row']==row)
        self.assertEqual(seen['state'],'fulfilled')
        self.assertEqual(seen['effectCount'],1)
        self.assertEqual(prior['entries'],self.s()['entries'])
        votes=prior['asks'][ask]['votes']
        self.assertEqual(set(votes),{self.k('a'),self.k('b')})
        for key,v in votes.items():
            record=self.s()['authority'][v['act']]
            self.assertEqual(record,prior['authority'][v['act']])
            self.assertEqual(record['owner'],key)

    def configure(self,t):
        t['people'][self.k('a')]['help']['personalPath']=['kit']

    def test_loss_of_personal_materials_does_not_end_help_but_personal_cancellation_does(self):
        who=self.k('a')
        self.apply(self.answer(self.case()))
        epoch=self.s()['people'][who]['epoch']
        op=self.act('a','begin-return',device=self.k('fresh'),epoch=epoch,
                    proof=self.device_proof(epoch=epoch))['opening']
        self.act('a','facility-loss',person=who,facility='kit')
        routes=self.act('a','help-routes',person=who)
        self.assertFalse(routes['personal'])
        self.assertIn(self.k('firstAid'),routes['usable'])
        self.act('firstAid','position',person=who)
        self.act('firstAid','cancel-return','refused',opening=op)
        self.assertFalse(self.act('a','cancel-return',opening=op)['authority'])
        self.act('altAid','position','refused',person=who)
        self.act('a','own-return','refused',opening=op)
        self.act('a','account','held',since=0)
        state=self.s()
        self.assertFalse(state['help'][who]['positioned'])
        self.assertEqual(state['people'][who]['absent'],'incapacity')
        self.assertEqual(state['people'][who]['device'],self.k('da'))
        self.assertEqual(state['returns'][who]['helpers'][0]['by'],self.k('firstAid'))
