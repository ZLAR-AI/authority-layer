from copy import deepcopy

from authority.codec import digest, encode, verifies
from authority.faces import snapshot
from authority.record import Register
from .common import Live, after


class OpeningRetirement(Live):
    def reply(self, who, op, want='ok', **data):
        packet=self.packet(who,op,**data)
        answer=self.r.response(packet)
        self.assertTrue(verifies(answer,self.r.pins['services'][0],'caller-reply'))
        body=answer['body']
        self.assertEqual(body['request'],digest(packet))
        self.assertEqual(body['status'],want)
        if want!='ok':
            self.assertEqual(body['result'],{})
        return answer

    def compare(self, answer, who='a', want='ok'):
        return self.reply(who,'check-account-front',want,reply=answer)['body']['result']

    def variant(self, answer, **changes):
        body=deepcopy(answer['body'])
        body['result'].update(changes)
        return self.r._keys[0].sign('caller-reply',body)

    def corrections(self, who):
        body=self.reply(who,'account',since=0,sections=['corrections'],order='forward')['body']
        return body['result']['sections']['corrections']

    def test_signed_anniversary_prompt_and_badge_are_private_service_acts_once(self):
        quiet=self.reply('a','account-front')['body']['result']
        finding=self.answer(self.case())['finding']
        self.act('voice','correct-finding',finding=finding)
        original=encode(self.s()['findings'][finding])
        lead=self.reply('a','account-front')['body']['result']['items'][0]
        self.assertEqual((lead['id'],lead['withdrawn']),(finding,True))
        self.act('a','retire-presentation',event=finding)
        before=self.s()
        for _ in range(10):
            reply=self.reply('da','account-front')
            opening=reply['body']['result']
            self.assertEqual(set(opening),set(quiet))
            self.assertEqual(opening['dated'],snapshot(opening['asOf']))
            for field in set(quiet)-{'dated','asOf'}:
                self.assertEqual(opening[field],quiet[field])
            receipt=reply['body']['request']
            saved=self.s()['frontReadings'][receipt]
            self.assertEqual(saved,dict(person=self.k('a'),at=opening['asOf'],baseline=digest(reply['body']),
                                        retirement=digest(before['privacy'][self.k('a')])))
        self.assertTrue(self.compare(reply)['matched'])
        self.assertFalse(self.corrections('a'))
        proofs=[]
        secret='Review this private material again.'
        for field,value in [('anniversary',lead),('review',secret),('setAside',1)]:
            variant=self.variant(reply,**{field:value})
            first=self.compare(variant)
            self.assertFalse(first['matched'] or first['authority'])
            correction=first['correction']
            self.assertEqual((correction['addedFields'],correction['against'],correction['cost']),
                             ([field],self.r.pins['services'][0],'service'))
            self.assertEqual((correction['reading'],correction['proof']),(receipt,digest(variant)))
            self.assertTrue(correction['retirementInForce'])
            self.assertEqual(self.compare(variant,'da')['correction'],correction)
            self.assertNotIn(secret.encode(),encode(first))
            self.assertNotIn(finding.encode(),encode(first))
            proofs.append(correction)
        self.assertEqual(len({r['act'] for r in proofs}),3)
        self.assertEqual(self.corrections('a'),proofs)
        self.assertEqual(self.corrections('b'),[])
        self.assertNotIn(secret.encode(),encode(self.corrections('a')))
        whole=self.reply('a','account',since=0)['body']['result']
        self.assertEqual(whole['sections']['corrections'],[])
        self.assertNotIn(secret.encode(),encode(whole))
        self.assertEqual(self.reply('a','account-front')['body']['result']['items'],quiet['items'])
        after=self.s()
        self.assertEqual(encode(after['findings'][finding]),original)
        for name in ('privacy','notices','routing','authority','entries','manifest'):
            self.assertEqual(before[name],after[name])

    def test_opening_check_rejects_other_readers_unsigned_or_unrelated_proofs(self):
        event=self.fact()
        self.act('a','retire-presentation',event=event)
        honest=self.reply('a','account-front')
        bad=self.variant(honest,badge=1)
        for role in ('b','operator','reader','voice'):
            self.compare(bad,role,'refused')
            self.compare(honest,role,'refused')
        self.compare(self.reply('b','account-front'),want='refused')
        self.compare(self.reply('a','scope'),want='refused')
        self.compare(self.r.receipt(honest['body']['request']),want='refused')
        self.compare(dict(bad,signature=honest['signature']),want='refused')
        self.compare(bad['body'],want='refused')
        self.compare(self.d.keys['operator'].sign('caller-reply',bad['body']),want='refused')
        for diff in (dict(book='other'),dict(request='unknown'),dict(status='refused')):
            other=self.r._keys[0].sign('caller-reply',dict(bad['body'],**diff))
            self.compare(other,want='refused')
        self.assertEqual(self.corrections('a'),[])
        self.assertEqual(self.corrections('b'),[])
        self.assertTrue(self.compare(honest)['matched'])
        self.assertEqual(self.compare(bad)['correction']['proof'],digest(bad))
        self.compare(bad,'b','refused')
        self.assertEqual(self.corrections('b'),[])

    def test_opening_comparison_keeps_the_original_date_and_directions_after_restoration(self):
        ref=self.fact()
        visible=self.reply('a','account-front')
        self.act('a','retire-presentation',event=ref)
        quiet=self.reply('a','account-front')
        self.act('a','restore-presentation',event=ref)
        restored=self.reply('a','account-front')
        self.assertEqual(visible['body']['result']['items'],restored['body']['result']['items'])
        self.assertFalse(quiet['body']['result']['items'])
        self.r=Register(self.path,self.d.pw)
        for issued in (visible,quiet,restored):
            comparison=self.compare(issued)
            self.assertTrue(comparison['matched'])
            self.assertIsNone(comparison['correction'])
        changed=self.variant(quiet,items=restored['body']['result']['items'])
        earlier=self.compare(changed)['correction']
        self.assertTrue(earlier['retirementInForce'])
        self.assertNotIn(ref.encode(),encode(earlier))
        self.assertEqual(self.compare(changed)['correction'],earlier)
        wrong=self.variant(restored,asOf=visible['body']['result']['asOf'])
        later=self.compare(wrong)['correction']
        self.assertFalse(later['retirementInForce'])
        self.assertEqual(later['addedFields'],[])
        changed_reason=dict(quiet['body'],reason='Open the record again to continue.')
        signed=self.r._keys[0].sign('caller-reply',changed_reason)
        cover=self.compare(signed)['correction']
        self.assertEqual(cover['proof'],digest(signed))
        self.assertNotIn(changed_reason['reason'].encode(),encode(cover))
        self.assertEqual(self.corrections('a'),[earlier,later,cover])
        self.assertEqual(self.reply('a','one-event',event=ref)['body']['result']['record']['id'],ref)
        self.assertEqual(self.reply('a','account-front')['body']['result']['items'],
                         restored['body']['result']['items'])

    def test_limited_return_protects_opening_evidence_and_preserves_anchors_and_debts(self):
        text='Private basis of the later request'
        fact=self.fact(text)
        self.offer(self.body('dependent',premises=[fact],delay=45000,window=95000))
        request=self.offer(self.body('remedy',path='online',delay=45000,window=95000))
        owed=self.act('requester','offer-amends',ask=request,line='north')['row']
        self.dispute(fact)
        self.act('a','retire-presentation',event=fact)
        page=self.reply('reader','retrieve',statement=fact,kind='reliance')['body']['result']
        self.assertEqual(page['view']['text'],text)
        self.assertTrue(page['view']['challenges'])
        used=self.reply('reader','use-record',statement=fact,retrieval=page['retrieval'],
                        shown=digest(page['view']))['body']['result']
        self.assertEqual(used['shown'],page['view'])
        plain=self.reply('da','account-front')
        prior=self.compare(self.variant(plain,badge=1))['correction']
        variant=self.variant(plain,prompt='A private review request')
        self.act('a','report-loss')
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',device=self.k('fresh'),epoch=epoch,
                         proof=self.device_proof(epoch=epoch))['opening']
        self.compare(variant,'a','held')
        self.compare(variant,'da','held')
        blocked=self.reply('a','account-front','held')
        self.assertNotIn(blocked['body']['request'],self.s()['frontReadings'])
        limited=self.reply('a','return-copy',opening=opening)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+5)
        self.d.guard('a','own-return',opening,dict(opening=opening))
        account=self.reply('a','own-return',opening=opening)['body']['result']['account']
        for surface in (limited,account):
            self.assertNotIn(prior['proof'].encode(),encode(surface))
            self.assertNotIn(digest(variant).encode(),encode(surface))
            self.assertNotIn(text.encode(),encode(surface))
        reasons={v['state']:v['because'] for v in account['candidateAnchors']}
        self.assertTrue({'reliance','dependency','contradiction'}<=set(reasons[fact]))
        self.assertIn('open row',reasons[owed])
        self.assertTrue(any(r['row']==owed and r['debt'] and r['closure'] for r in account['open']))
        self.assertGreaterEqual(account['answersOwed'],1)
        self.assertEqual(self.corrections('fresh'),[prior])
        self.compare(variant,'da','refused')
        self.assertTrue(self.compare(plain,'fresh')['matched'])
        correction=self.compare(variant,'fresh')['correction']
        self.assertEqual(self.corrections('fresh'),[prior,correction])
        self.assertTrue(correction['retirementInForce'])
        history=self.reply('fresh','one-event',event=fact)['body']['result']['history']
        self.assertEqual(history,page['view'])
        self.assertNotIn(fact.encode(),encode(self.reply('fresh','account-front')))
        self.assertEqual(self.corrections('b'),[])
