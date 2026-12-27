from copy import deepcopy

from authority.codec import Key, digest, encode, verifies, wall
from authority.protection import holds_for, latest_stop
from .common import Live, after


class SeparateChoices(Live):
    def response(self,actor,op,**data):
        act=self.packet(actor,op,**data)
        r=self.r.response(act)
        self.assertTrue(verifies(r,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(r['body']['request'],digest(act))
        self.assertEqual(r['body']['status'],'ok')
        return r

    def start(self,dev,epoch):
        proof=dict(new=self.k(dev),epoch=epoch,proof=self.device_proof(dev=dev,epoch=epoch))
        self.act('a','report-loss')
        r=self.response('a','stage-recovery',**proof)
        return proof,r

    def confirm(self,proof,step):
        after(max(0,step['earliest']+10-wall()))
        return self.d.guard('a','recover',step['occasion'],proof)

    def test_repeated_loss_and_no_do_not_restart_recovery_or_revive_an_old_review(self):
        first=self.act('da','no',line='north')['act']
        peer=self.act('db','no',line='north')['act']
        h=self.act('b','raise-failure',line='north',evidence='separate hold')['hold']
        proof,reply=self.start('fresh',2)
        step=reply['body']['result']['step']
        self.confirm(proof,step)
        self.act('da','report-loss')
        repeated=self.act('da','stop',line='north')
        self.assertFalse(repeated['newEffect'])
        self.assertEqual(repeated['repeatCost'],1)
        self.assertEqual(repeated['retired'],[])
        self.assertEqual(self.s()['ceremonies'][step['occasion']]['state'],'confirmed')
        self.act('a','recover',**proof)
        self.assertEqual(self.s()['no']['north'],{self.k('a'):first,self.k('b'):peer})
        self.assertEqual(self.act('fresh','protective-copy',line='north')['latest'],repeated['act'])
        pending=self.reconsider('fresh','a','north',end=False)
        newest=self.act('fresh','stop',line='north')['act']
        self.act('fresh','reopen','refused',stage=pending)
        self.assertFalse(self.reconsider('fresh','a','north')['available'])
        state=self.s()
        self.assertEqual(state['no']['north'],{self.k('b'):peer})
        self.assertIsNone(latest_stop(state,'north',self.k('a')))
        reopened=[row for row in state['authority'].values() if row['kind']=='reopen']
        self.assertEqual(reopened[0]['context']['previous'],first)
        self.assertEqual(reopened[0]['context']['reviewed'],newest)
        self.assertEqual(set(holds_for(state,'north')),{(h,self.k('a')),(h,self.k('b'))})
        self.assertTrue(self.act('fresh','stop',line='north')['newEffect'])

    def test_extra_signed_step_and_longer_delay_are_charged_to_the_service_once(self):
        self.act('a','no',line='own')
        proof,reply=self.start('fresh',2)
        step=reply['body']['result']['step']
        honest=self.act('a','check-recovery',reply=reply)
        self.assertTrue(honest['matched'] and honest['current'])
        self.assertEqual(honest['step'],step)
        self.act('b','check-recovery','refused',reply=reply)
        self.act('operator','check-recovery','refused',reply=reply)
        for extra in ({'survey':'new condition'},{'steps':['repeat verification']},
                      {'earliest':step['earliest']+1000}):
            altered=deepcopy(reply)
            altered['body']['result']['step'].update(extra)
            self.act('a','check-recovery','refused',reply=altered)
            signed=self.r._keys[0].sign('caller-reply',altered['body'])
            for _ in range(2):
                result=self.act('a','check-recovery',reply=signed)
                self.assertFalse(result['matched'])
                self.assertEqual(result['step'],step)
                self.assertTrue(result['current'])
        corrections=[r for r in self.s()['corrections'] if r['kind']=='recovery discrepancy']
        self.assertEqual(len(corrections),3)
        self.assertTrue(all(r['cost']=='service' and r['against']==self.r.pins['services'][0]
                            for r in corrections))
        self.confirm(proof,step)
        self.act('a','recover',**proof)
        self.assertFalse(self.act('fresh','check-recovery',reply=reply)['current'])
        self.assertIn(self.k('a'),self.s()['no']['own'])
        self.assertNotIn(b'new condition',encode(self.s()['notices'][self.k('a')]))

    def test_the_same_recovery_after_grant_close_refusal_or_no_proposal(self):
        actor='da'
        profiles=[]
        for i,case in enumerate(('none','grant','close','refuse')):
            dev='new'+str(i)
            key=Key.new()
            self.d.keys[dev]=key
            self.d.pub[dev]=key.pub
            self.d.lookup[key.pub]=dev
            if case!='none':
                after(self.t['limits']['quiet']+self.t['limits']['tolerance']+5)
                body=self.body('ordinary'+str(i),delay=90000,window=160000)
                request=self.offer(body)
                if case=='grant':
                    self.vote(request,body,actor)
                    self.assertIn(self.k('a'),self.s()['asks'][request]['votes'])
                else:
                    read=self.act(actor,'review-ask',ask=request)
                    if case=='close':
                        self.act(actor,'review-only',ask=request,review=read['review'],shown=digest(read['view']))
                        self.assertFalse(self.s()['asks'][request]['votes'])
                    else:
                        self.act(actor,'no',line='own')
                        self.assertEqual(self.s()['asks'][request]['state'],'closed')
                self.response(actor,'account',since=0,sections=['acts'],order='forward')
            proof,reply=self.start(dev,2*i+2)
            step=reply['body']['result']['step']
            state=self.s()['ceremonies'][step['occasion']]
            confirmation=self.confirm(proof,step)
            outcome=self.response('a','recover',**proof)['body']['result']
            self.assertEqual(outcome['epoch'],2*i+3)
            self.assertEqual(outcome['retired'],self.k(actor))
            self.assertEqual(outcome['quietMs'],self.t['limits']['quiet'])
            self.assertEqual(set(step),{'occasion','kind','earliest','until','tier','confirmation'})
            self.assertEqual(set(outcome),{'retired','epoch','noRetired','limits','quietMs','standing'})
            stable={k:v for k,v in outcome.items() if k not in ('retired','epoch')}
            profiles.append(dict(tier=step['tier'],kind=step['kind'],words=step['confirmation'],
                minimum=step['earliest']-state['since'],expiry=step['until']-state['since'],
                confirmation=confirmation,fields=sorted(state),result=stable))
            self.assertNotIn(b'ordinary',encode(state))
            self.assertEqual(profiles[-1],profiles[0])
            actor=dev
        self.assertFalse(self.s()['entries'])

    def test_service_questions_cannot_attach_to_recovery_or_its_confirmation(self):
        self.act('a','report-loss','refused',survey='answer first')
        self.assertFalse(self.s()['people'][self.k('a')]['loss'])
        proof,reply=self.start('fresh',2)
        step=reply['body']['result']['step']
        for addition in ('retention','survey','enroll','permission'):
            self.act('a','stage-recovery','refused',**proof,**{addition:True})
        self.assertEqual(self.s()['replacements'][self.k('a')],step['occasion'])
        self.confirm(proof,step)
        self.act('a','recover','refused',**proof,retention='longer custody')
        self.assertEqual(self.s()['ceremonies'][step['occasion']]['state'],'confirmed')
        result=self.response('a','recover',**proof)['body']['result']
        self.assertNotIn(b'retention',encode(result))
        self.assertEqual(self.s()['people'][self.k('a')]['device'],self.k('fresh'))
        self.assertEqual(self.s()['terms']['people'][self.k('a')]['spare'],self.t['people'][self.k('a')]['spare'])
