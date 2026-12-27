from copy import deepcopy

from authority.codec import digest, verifies, wall
from authority.record import Register
from .common import Live, after


class PriorFindings(Live):
    def configure(self,t):
        t['people'][self.k('b')]['incapacity'].update(
            voices=[self.k('voice')],institutional={self.k('voice'):self.k('voice3')})

    def caller(self,who,op,want='ok',**data):
        packet=self.packet(who,op,**data)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['status'],body['request']),(want,digest(packet)))
        return body['result']

    def stage(self,who,op,view,want='ok'):
        return self.caller(who,'stage-'+op,want,review=view['review'],shown=digest(view['shown']))

    def confirm(self,who,op,stage):
        after(max(0,stage['after']+5-wall()))
        self.d.guard(who,op,stage['stage'],dict(stage=stage['stage']))

    def restore(self,device):
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k(device),
                         proof=self.device_proof(dev=device,epoch=epoch))['opening']
        return self.returning('a',opening)['account']

    def test_replacement_history_is_signed_at_review_stage_and_use_and_rechecked_after_a_reply(self):
        person=self.k('a')
        h=self.act('a','raise-failure',line='own',evidence='missing record')['hold']
        first=self.answer(self.case())
        self.apply(first)
        fid=first['finding']
        self.caller('nextCare','describe-clear',person=person,hold=h)
        ground='Conditions changed before the examination.'
        challenge=self.act('custodian','challenge-basis',finding=fid,grounds=ground)['challenge']
        attention=dict(act=challenge,grounds=ground,state='open')
        owner=self.caller('a','read-finding',finding=fid)
        self.assertEqual(owner['contrary'],[dict(attention,by=self.k('custodian'),at=self.d.last['at'])])
        held=self.caller('nextCare','describe-clear','held',person=person,hold=h)
        self.assertEqual(held['basisHistory']['contrary'],[attention])
        self.assertFalse(self.caller('nextCare','read-finding',finding=fid)['usable'])
        renewal=self.answer(self.case(),'voice2')
        transition=self.apply(renewal,'voice2')
        self.caller('backup','read-finding',finding=renewal['finding'])
        view=self.caller('nextCare','describe-clear',person=person,hold=h)
        history=view['shown']['basisHistory']
        self.assertEqual(transition['basisHistory'],history)
        self.assertEqual((history['finding'],history['previous']),(renewal['finding'],fid))
        self.assertEqual(history['contrary'],[])
        prior,=history['prior']
        for field in ('finding','issuers','basis','recorded','expires','examination','interest'):
            self.assertEqual(prior[field],owner[field])
        self.assertEqual(prior['contrary'],[attention])
        for crop in ('contradiction','entire finding'):
            short=deepcopy(view)
            chain=short['shown']['basisHistory']['prior']
            if crop=='contradiction':
                chain[0]['contrary'].clear()
            else:
                chain.clear()
            self.stage('nextCare','clear',short,'refused')
        stale=self.caller('nextCare','describe-clear',person=person,hold=h)
        pending=self.stage('nextCare','clear',view)
        self.assertEqual(pending['basisHistory'],history)
        self.confirm('nextCare','clear',pending)
        signed=self.packet('nextCare','clear',stage=pending['stage'])
        self.act('voice3','answer-contradiction',finding=fid,challenge=challenge,text='Another account arrived.')
        self.stage('nextCare','clear',stale,'held')
        self.send(signed,'held')
        self.assertEqual(self.d.last['reason'],'basis changed')
        self.assertFalse(self.s()['failures'][h]['decisions'])
        for who in ('nextCare','backup'):
            self.assertIn(('reply to contradiction',fid),
                          [(r['kind'],r.get('finding')) for r in self.s()['notices'][self.k(who)]])
        fresh=self.caller('nextCare','describe-clear',person=person,hold=h)
        basis=fresh['shown']['basisHistory']
        changed=basis['prior'][0]['contrary'][0]
        self.assertEqual((changed['act'],changed['reply']['by']),(challenge,self.k('voice3')))
        self.assertNotIn('at',changed)
        self.assertNotIn('by',changed)
        self.assertEqual(basis['prior'][0]['expires'],owner['expires'])
        self.assertFalse(self.caller('a','read-finding',finding=fid)['usable'])
        row=self.stage('nextCare','clear',fresh)
        self.confirm('nextCare','clear',row)
        issued=self.caller('nextCare','clear',stage=row['stage'])
        self.assertEqual(row['basisHistory'],basis)
        self.assertEqual(issued['basisHistory'],basis)
        self.assertEqual(self.s()['failures'][h]['decisions'][person],issued['state'])
        self.act('custodian','challenge-basis',finding=fid,grounds='Another defect appeared.')
        reopened=Register(self.path,self.d.pw)
        self.assertEqual(reopened.receipt(issued['state'])['body']['result']['basisHistory'],basis)
        self.assertEqual(self.s()['authority'][issued['state']]['context']['basisHistory'],basis)
        personal=self.caller('a','read-finding',finding=renewal['finding'])
        self.assertEqual(len(personal['prior'][0]['contrary']),2)
        self.assertEqual(personal['prior'][0]['contrary'][0]['by'],self.k('custodian'))

    def test_missing_examiner_and_private_conditions_follow_two_replacements_without_new_authority(self):
        person=self.k('b')
        self.act('b','no',line='north')
        first=self.caller('voice','check-answer',**self.reply_data(self.case('b')))
        self.assertEqual(first['examinationGap'],'No other examiner was named.')
        self.assertFalse(first['survivalEstablished'])
        fid=first['finding']
        check=self.s()['findings'][fid]['check']
        grounds='The invitation was altered.'
        self.act('custodian','conditions',check=check,grounds=grounds)
        recorded=self.d.last
        contrary=dict(act=recorded['request'],grounds=grounds)
        owner=self.caller('b','read-finding',finding=fid)
        self.assertEqual(owner['contraryConditions'],[
            dict(contrary,by=self.k('custodian'),at=self.s()['cases'][check]['contrary'][0]['at'])])
        self.assertEqual(owner['institutional'],{self.k('voice'):self.k('voice3')})
        self.assertFalse(owner['usable'])
        for reader in ('nextCare','voice'):
            view=self.caller(reader,'read-finding',finding=fid)
            self.assertEqual(view['contraryConditions'],[contrary])
            self.assertEqual(view['examinationGap'],first['examinationGap'])
        challenge=self.act('b','challenge-basis',finding=fid,grounds='Different evidence.')['challenge']
        self.act('voice3','answer-contradiction','refused',finding=fid,challenge=challenge,text='No change.')
        self.apply(first,want='held')
        second=self.answer(self.case('b'))
        self.apply(second)
        self.assertEqual(self.s()['consequences'][first['consequence']]['state'],'superseded')
        warning=self.act('custodian','challenge-basis',finding=second['finding'],grounds='Check the date.')
        self.caller('nextCare','describe-reopen','held',person=person,line='north')
        third=self.answer(self.case('b'))
        self.apply(third)
        view=self.caller('nextCare','describe-reopen',person=person,line='north')
        basis=view['shown']['basisHistory']
        self.assertEqual([r['finding'] for r in basis['prior']],[fid,second['finding']])
        self.assertEqual([(r['consequenceState'],r['appliedAt']) for r in basis['prior']],
                         [('superseded',None),('applied',self.s()['consequences'][second['consequence']]['atUse'])])
        self.assertEqual(basis['prior'][0]['contraryConditions'],[contrary])
        self.assertEqual([r['contrary'][0]['act'] for r in basis['prior']],[challenge,warning['challenge']])
        self.assertTrue(all('by' not in r['contrary'][0] and 'at' not in r['contrary'][0]
                            for r in basis['prior']))
        row=self.stage('nextCare','reopen',view)
        self.confirm('nextCare','reopen',row)
        issued=self.caller('nextCare','reopen',stage=row['stage'])
        self.assertEqual(issued['basisHistory'],row['basisHistory'])
        self.assertEqual(issued['basisHistory'],basis)
        self.assertEqual(self.s()['authority'][issued['act']]['context']['basisHistory'],basis)
        self.assertFalse(issued['granted'])
        self.assertNotIn(person,self.s()['no']['north'])

    def test_unused_death_finding_before_return_cannot_block_fresh_care_or_replace_the_next_death_check(self):
        person=self.k('a')
        no=self.act('a','no',line='own')['act']
        initial=self.answer(self.case())
        self.apply(initial)
        old=self.answer(self.case(mode='death'),'voice2')
        self.caller('nextCare','describe-reopen','held',person=person,line='own')
        earlier=self.restore('fresh')
        self.assertEqual([v['basis'] for v in earlier['succession']],[initial['consequence']])
        self.assertIn(old['finding'],[v['claim'] for v in earlier['findings']])
        self.apply(old,'voice2','held')
        self.assertEqual(self.d.last['reason'],'earlier than return')
        after(self.t['limits']['tolerance']+5)
        fresh=self.answer(self.case(),'voice3')
        transfer=self.apply(fresh,'voice3')
        self.assertEqual((transfer['earlier'],transfer['now']),(None,'incapacity'))
        self.assertEqual(transfer['basisHistory']['prior'],[])
        earlier=self.caller('a','read-finding',finding=old['finding'])
        self.assertEqual(earlier['status'],'pending')
        self.assertFalse(earlier['usable'])
        self.apply(old,'voice2','held')
        self.assertEqual(self.d.last['reason'],'earlier than return')
        stage=self.reconsider('nextCare',end=False)
        death=self.case(mode='death')
        self.assertEqual(self.s()['staged'][stage]['status'],'retired')
        self.caller('nextCare','describe-reopen','held',person=person,line='own')
        self.caller('nextHouse','describe-reopen','refused',person=person,line='own')
        new=self.answer(death,'voice2')
        self.assertTrue(self.s()['people'][person]['uncertain'])
        intervening=self.answer(self.case())
        self.apply(intervening,want='held')
        self.assertEqual(self.d.last['reason'],'death path must finish separately')
        self.assertEqual(self.s()['no']['own'][person],no)
        self.assertFalse(self.s()['consequences'][old['consequence']].get('atUse'))
        self.caller('nextCare','reopen','refused',stage=stage)
        changed=self.apply(new,'voice2')
        self.assertEqual((changed['earlier'],changed['now']),('incapacity','death'))
        self.assertEqual(changed['basisHistory']['previous'],fresh['finding'])
        self.apply(intervening,want='held')
        self.caller('nextCare','describe-reopen','refused',person=person,line='own')
        receipt=self.reconsider('nextHouse')
        self.assertEqual(receipt['basisHistory']['finding'],new['finding'])
        self.assertNotIn(person,self.s()['no']['own'])
        returned=self.restore('fresh2')
        self.assertEqual([r['basis'] for r in returned['succession']],
                         [initial['consequence'],fresh['consequence'],new['consequence']])
        self.assertEqual(returned['succession'][-1]['signedBy'],self.k('voice2'))
        self.assertIn(receipt['act'],[r['id'] for r in returned['acts'] if r['by']==self.k('nextHouse')])
        self.assertIsNone(self.s()['people'][person]['absent'])
