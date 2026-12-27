from copy import deepcopy

from authority.codec import digest, encode, verifies, Invalid, wall
from authority.reading import Reading
from authority.record import Register
from .common import Live, after


class TellingComparison(Live):
    def ask_person(self, actor, op, want='ok', **data):
        packet=self.packet(actor,op,**data)
        reply=self.r.response(packet)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        body=reply['body']
        self.assertEqual((body['request'],body['status']),(digest(packet),want),body['reason'])
        if want!='ok':
            self.assertEqual(body['result'],{})
        return packet,reply

    def compare(self, answer, who='a', want='ok'):
        packet,reply=self.ask_person(who,'check-telling',want,reply=answer)
        return reply['body']['result']

    def service_variant(self, original, change):
        body=deepcopy(original['body'])
        change(body['result'])
        return self.r._keys[0].sign('caller-reply',body)

    def corrections(self, actor):
        packet,reply=self.ask_person(actor,'account',sections=['corrections'],since=0,order='forward')
        return reply['body']['result']['sections']['corrections']

    def test_service_answers_for_a_missing_head_a_missing_premise_and_an_undirected_order(self):
        one=self.fact('Existing access')
        two=self.fact('Second requirement')
        original_ask=self.offer(self.body('pending',premises=[one,two],delay=65000,window=145000))
        packet,reply=self.ask_person('a','account',since=0)
        initial=reply['body']['result']
        shown=initial['sections']['candidateAnchors']
        self.assertEqual([v['state'] for v in shown],[one,two])
        original=self.r.receipt(digest(packet))
        key=self.d.keys['a']
        self.assertTrue(self.compare(reply)['matched'])
        room=Reading(self.r.pins,packet,reply,key)
        local=room.read(key,[['candidateAnchors',1],['candidateAnchors',0]])
        self.assertEqual([v['words'].encode() for v in local['portions']],[encode(shown[1]),encode(shown[0])])
        bad_head=self.service_variant(reply,lambda r:r.pop('head'))
        steered=self.service_variant(reply,lambda r:r['sections']['candidateAnchors'].reverse())
        absent=self.service_variant(reply,lambda r:r['sections']['candidateAnchors'].pop(0))
        Reading(self.r.pins,packet,absent,key)
        for presentation in (bad_head,steered):
            with self.assertRaises(Invalid):
                Reading(self.r.pins,packet,presentation,key)
        private='Unrelated explanation inserted by the signer'
        surplus=self.service_variant(reply,lambda r:r.update(prompt=private))
        dirty=deepcopy(reply)
        dirty['body']['result']['head']['limits']='Edited outside the service'
        self.compare(dirty,want='refused')
        self.compare(steered,'b','refused')
        self.compare(steered,'operator','refused')
        self.assertEqual(self.corrections('a'),[])
        results=[]
        for variant,order,head,missing in (
            (bad_head,False,True,[]),(absent,False,False,[one]),
            (steered,True,False,[]),(surplus,False,False,[])):
            view=self.compare(variant)
            self.assertFalse(view['matched'] or view['authority'])
            self.assertEqual(view['originalCandidates'],shown)
            self.assertEqual(view['originalHead'],initial['head'])
            result=view['correction']
            self.assertEqual((result['orderChanged'],result['headChanged'],result['missingOrChanged']),
                             (order,head,missing))
            self.assertEqual(result['corrects'],digest(packet))
            self.assertEqual(result['answerable'],self.r.pins['services'][0])
            self.assertEqual(result['proof'],digest(variant))
            self.assertEqual(result['cost'],'service')
            self.assertEqual(result['motive'],'not established')
            self.assertNotIn(private.encode(),encode(view))
            results.append(result)
        self.r=Register(self.path,self.d.pw)
        self.assertEqual(self.compare(absent)['correction'],results[1])
        self.assertEqual(self.corrections('a'),results)
        self.assertEqual(self.corrections('b'),[])
        self.assertEqual(self.r.receipt(digest(packet)),original)
        self.assertTrue(self.compare(reply)['matched'])
        self.assertEqual(self.s()['asks'][original_ask]['votes'],{})
        self.assertFalse(self.s()['entries'])
        current=self.act('a','account',since=one)
        self.assertIn(original_ask,[r['ask'] for r in current['sections']['dependents']])
        self.assertEqual(current['answersOwed'],0)

    def test_the_person_can_direct_reverse_order_and_challenge_a_missing_suggestion_on_demand(self):
        x=self.fact('First')
        y=self.fact('Second')
        z=self.fact('Not proposed')
        self.offer(self.body(premises=[x,y],delay=42000,window=120000))
        query,answer=self.ask_person('da','account',since=0,sections=['candidateAnchors'],order='reverse')
        key=self.d.keys['da']
        room=Reading(self.r.pins,query,answer,key)
        self.assertTrue(self.compare(answer,'da')['matched'])
        head=room.read(key,[['candidateAnchors',0,'state']])
        self.assertEqual(head['portions'][0]['words'],y)
        altered=self.service_variant(answer,lambda r:r['sections']['candidateAnchors'].reverse())
        self.assertTrue(self.compare(altered)['correction']['orderChanged'])
        with self.assertRaises(Invalid):
            Reading(self.r.pins,query,altered,key)
        other=self.act('a','account',sections=['rows'],since=0,order='forward')['reading']
        detail=dict(anchor=z,basis='The route also needs the earlier access note.')
        self.act('a','challenge-telling','refused',edition=other,**detail)
        self.act('a','challenge-telling','refused',edition=digest(query),anchor=x,basis='Already here')
        added=self.act('a','challenge-telling',edition=digest(query),**detail)
        self.assertEqual([a['state'] for a in added['originalCandidates']],[y,x])
        self.assertEqual([a['state'] for a in added['sections']['candidateAnchors']],[x,y,z])
        self.assertEqual([a['because'] for a in added['sections']['candidateAnchors']],
                         [['dependency'],['dependency'],['identified by the person']])
        self.assertEqual(added['challenge']['answerable'],self.r.pins['services'][0])
        self.assertEqual(added['challenge']['earlierSignificance'],'not determined')
        self.assertFalse(added['authority'])
        self.assertTrue(self.compare(answer)['matched'])

    def test_person_can_read_the_automatic_return_offline_and_compare_it_after_the_record_changes(self):
        fact=self.fact('Paper copy')
        self.dispute(fact,who='auditor')
        self.act('a','report-loss')
        epoch=self.s()['people'][self.k('a')]['epoch']
        start=self.act('a','begin-return',device=self.k('fresh'),epoch=epoch,
                       proof=self.device_proof(dev='fresh',epoch=epoch))
        opening=start['opening']
        after(max(0,start['step']['earliest']+10-wall()))
        self.d.guard('a','own-return',opening,dict(opening=opening))
        packet,reply=self.ask_person('a','own-return',opening=opening)
        copy=reply['body']['result']['account']
        self.assertEqual([x['state'] for x in copy['candidateAnchors']],[fact])
        key=self.d.keys['a']
        before=self.r.audit()
        room=Reading(self.r.pins,packet,reply,key)
        start=room.read(key,[['statements',0,'text']],pace=3)
        self.assertTrue(start['paused'])
        self.assertEqual(start['portions'][0]['words'],'Pap')
        self.assertTrue(start['portions'][0]['qualifications'])
        self.assertEqual(room.read(key,[['account',0]])['portions'][0]['words'].encode(),encode(copy))
        self.assertEqual(self.r.audit(),before)
        with self.assertRaises(Invalid):
            Reading(self.r.pins,packet,reply,self.d.keys['fresh'])
        self.fact('Subsequent note')
        self.assertTrue(self.compare(reply,'fresh')['matched'])
        self.compare(reply,'da','refused')
        missing=self.service_variant(reply,lambda r:r['account'].pop('head'))
        with self.assertRaises(Invalid):
            Reading(self.r.pins,packet,missing,key)
        result=self.compare(missing)['correction']
        self.assertTrue(result['headChanged'])
        self.assertEqual(result['answerable'],copy['head']['by'])
        self.assertEqual(self.corrections('fresh'),[result])
        self.assertEqual(self.corrections('b'),[])
