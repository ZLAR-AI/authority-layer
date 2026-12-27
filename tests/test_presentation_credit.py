from copy import deepcopy

from authority.client import checked_reply
from authority.codec import digest, encode, verifies, wall
from authority.record import receipt_ok
from .common import Live


class PresentationCredit(Live):
    def configure(self,t):
        for name in ('x0','x1'):
            t['roles']['reader'].append(self.k(name))
            t['people'][self.k('a')]['read'].append(self.k(name))
        t['roles']['supplier'].append(self.k('voice'))

    def reply(self,packet,want='ok'):
        signed=self.r.response(packet)
        answer=checked_reply(self.r.pins,signed,packet)
        self.assertEqual(answer['status'],want)
        return answer['result']

    def read(self,ref,who='reader',kind='reliance'):
        return self.reply(self.packet(who,'retrieve',statement=ref,kind=kind))

    def draft(self,ref,form='summary',value='One recorded claim.'):
        packet=self.packet('x0','retrieve',statement=ref,kind='reliance',
                           derivative=dict(form=form,value=value))
        result=self.reply(packet)
        page=result['draft']
        self.assertEqual(result['retrieval'],digest(packet))
        self.assertEqual(page['basis'],digest(result['view']))
        self.assertEqual(page['asOf'],result['asOf'])
        return dict(issue=digest(packet),basis=digest(page),shown=page)

    def history(self,author='supplier'):
        packet=self.packet('x0','challenged-statements',line='own',supplier=self.k(author))
        page=self.reply(packet)
        self.assertEqual(set(page),{'statements','asOf','dated','notice'})
        return dict(issue=digest(packet),basis=digest(page),shown=page)

    def file(self,data,who='x0'):
        return self.packet(who,'file-presentation',**data)

    def original(self,packet):
        receipt=self.r.receipt(digest(packet))
        self.assertTrue(receipt_ok(receipt,self.r.pins['services'][0],self.r.book,packet))
        return receipt['body']

    def test_six_signed_derivatives_keep_the_source_targets_through_a_second_generation(self):
        root=self.fact('October correction')
        clean=self.draft(root)
        self.assertEqual(clean['shown']['challenges'],[])
        early=self.reply(self.file(clean))['statement']
        objection=self.dispute(root,targets=['attribution','accounting'])['objection']
        secret='my private reason 705'
        self.act('a','objection-note',objection=objection,note=secret)
        marks=[dict(object=root,targets=['attribution','accounting'],disputed=True)]
        self.assertEqual(self.read(early)['view']['challenges'],marks)
        for form,value in (('summary','A correction.'),('quotation','October correction'),
                           ('translation','Correction en octobre.'),('paraphrase','An entry changed.'),
                           ('downstream record','Pending review.'),('score',7)):
            issued=self.draft(root,form,value)
            self.assertEqual(issued['shown']['challenges'],marks)
            packet=self.file(issued)
            child=self.reply(packet)
            self.assertEqual(child,dict(statement=digest(packet),warning=marks))
            self.assertEqual(self.reply(packet,'refused'),{})
            grandchild=self.reply(self.file(self.draft(child['statement'])))['statement']
            for key,parent in ((child['statement'],root),(grandchild,child['statement'])):
                record=self.read(key)
                view=record['view']
                self.assertEqual(view['sources'],[parent])
                self.assertEqual(view['supplier'],self.k('x0'))
                self.assertEqual(view['challenges'],marks)
                if parent==root:
                    self.assertEqual(view['derivative'],dict(form=form,value=value))
                used=self.reply(self.packet('reader','use-record',statement=key,
                                retrieval=record['retrieval'],shown=digest(view)))
                self.assertEqual(used['shown'],view)
                self.assertNotIn(secret.encode(),encode([issued,child,record,used]))
        self.assertEqual(len(self.s()['facts']),14)
        self.assertEqual(self.reply(self.packet('x0','change-notices'))['notices'],
                         [dict(status='statement contested',statement=root,
                               targets=['attribution','accounting'])])

    def test_only_the_issued_maker_can_sign_a_stripped_derivative_and_the_receipt_stays_private(self):
        root=self.fact('A disputed statement')
        token=self.dispute(root,targets=['accounting','use'])['objection']
        self.act('a','objection-note',objection=token,note='private to the disputant')
        issued=self.draft(root)
        stripped=deepcopy(issued)
        del stripped['shown']['challenges']
        forged=self.file(issued)
        del forged['body']['data']['shown']['challenges']
        reply=self.r.response(forged)
        self.assertTrue(verifies(reply,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(reply['body']['status'],'refused')
        self.assertEqual(reply['body']['result'],{})
        self.assertEqual(self.r.receipt(digest(forged))['body']['result'],{})
        for data,who in ((stripped,'x1'),(dict(stripped,basis=digest(stripped['shown'])),'x0')):
            packet=self.file(data,who)
            self.assertEqual(self.reply(packet,'refused'),{})
            self.assertEqual(self.original(packet)['result'],{})
        self.assertNotIn('filed',self.s()['issuedPresentations'][issued['issue']])
        bad=self.file(stripped)
        self.assertEqual(self.reply(bad,'refused'),{})
        original=self.original(bad)
        finding=original['result']['misstatement']
        self.assertEqual(finding,dict(kind='derivative misstatement',maker=self.k('x0'),
            source=root,issue=issued['issue'],basis=issued['basis'],issuedAt=issued['shown']['asOf'],
            challenges=issued['shown']['challenges']))
        self.assertNotIn(b'private to the disputant',encode(original))
        for attempt in (bad,self.file(stripped),self.file(issued)):
            self.assertEqual(self.reply(attempt,'refused'),{})
        self.assertEqual(self.s()['issuedPresentations'][issued['issue']]['filed'],digest(bad))
        self.assertFalse(self.s()['reliance'][issued['issue']]['uses'])
        self.assertEqual(self.original(bad),original)
        self.assertEqual(set(self.s()['facts']),{root})
        self.act('reader','retrieve','refused',statement=digest(bad),kind='reliance')
        self.act('x0','use-record','refused',statement=digest(bad),retrieval=issued['issue'],
                 shown=digest(stripped['shown']))
        for who,kind in (('reader','reliance'),('x0','examination'),('x2','reliance')):
            self.act(who,'retrieve','refused',statement=root,kind=kind,
                     derivative=dict(form='summary',value='Cannot issue.'))
        self.act('a','withdraw-dispute',objection=token)
        self.assertEqual(self.original(bad),original)
        self.assertTrue(finding['challenges'][0]['disputed'])
        self.assertEqual(self.read(root)['view']['challenges'][0]['ending'],'withdrawn')

    def test_later_challenge_withdrawal_or_correction_holds_an_honest_earlier_draft(self):
        root=self.fact()
        before=self.draft(root)
        older=self.file(before)
        challenged=self.dispute(root,targets=['attribution','premise'])['objection']
        during=self.draft(root)
        changed=deepcopy(during)
        changed['shown']['challenges'][0]['targets']=['premise']
        partial=self.file(changed)
        self.act('a','withdraw-dispute',objection=challenged)
        self.assertEqual(self.reply(older,'held'),{})
        self.assertEqual(self.original(older)['result'],{})
        self.assertEqual(self.reply(partial,'refused'),{})
        error=self.original(partial)['result']['misstatement']
        self.assertEqual(error['challenges'],during['shown']['challenges'])
        self.assertTrue(error['challenges'][0]['disputed'])
        current=self.draft(root)
        self.assertEqual(current['shown']['challenges'][0]['ending'],'withdrawn')
        result=self.reply(self.file(current))
        self.assertEqual(result['warning'],current['shown']['challenges'])
        later=self.file(self.draft(result['statement']))
        prior=self.r.receipt(current['issue'])
        newer=self.fact('The corrected record.',prior=root)
        self.assertEqual(self.reply(later,'held'),{})
        self.assertEqual(self.original(later)['result'],{})
        self.assertEqual(self.r.receipt(current['issue']),prior)
        self.assertEqual(self.read(newer)['view']['changedFrom'],root)
        self.act('x0','retrieve','held',statement=root,kind='reliance',
                 derivative=dict(form='summary',value='A retired basis.'))
        closed=self.draft(newer)
        self.act('x0','end-reliance',retrieval=closed['issue'])
        self.assertEqual(self.reply(self.file(closed),'refused'),{})
        self.assertEqual(set(self.s()['facts']),{root,newer,result['statement']})

    def test_a_signed_grade_or_mislabeled_history_is_private_evidence_against_that_rendering_only(self):
        root=self.fact('January returns')
        apart=self.fact('June returns')
        unchanged=self.read(apart)['view']
        objection=self.dispute(root,targets=['completeness'])['objection']
        self.act('a','omission-shape',objection=objection,gap='One return is missing.')
        self.act('a','objection-note',objection=objection,note='unpublished reason')
        exact=self.history()
        self.assertEqual([r['id'] for r in exact['shown']['statements']],[root])
        self.assertEqual(exact['shown']['statements'][0]['challenges'][0]['gap'],'One return is missing.')
        self.assertNotIn(b'unpublished reason',encode(exact))
        clean=self.file(exact)
        self.assertEqual(self.reply(clean),dict(record=digest(clean)))
        bad=[]
        for change in ('label','grade'):
            issued=self.history()
            variant=deepcopy(issued)
            if change=='label':
                variant['shown']['statements'][0]['id']=apart
            else:
                variant['shown']=dict(key=self.k('supplier'),credibility=99)
            other=self.file(variant,'x1')
            self.assertEqual(self.reply(other,'refused'),{})
            self.assertEqual(self.original(other)['result'],{})
            packet=self.file(variant)
            self.assertEqual(self.reply(packet,'refused'),{})
            fault=self.original(packet)['result']['misstatement']
            self.assertEqual(fault,dict(kind='misstatement of record shape',maker=self.k('x0'),
                issue=issued['issue'],basis=issued['basis'],issuedAt=issued['shown']['asOf']))
            self.assertEqual(self.reply(packet,'refused'),{})
            self.assertEqual(self.reply(self.file(variant),'refused'),{})
            source=self.r.receipt(fault['issue'])['body']['result']
            self.assertEqual(source['statements'],issued['shown']['statements'])
            self.assertEqual(self.s()['issuedPresentations'][issued['issue']]['filed'],digest(packet))
            bad.append(digest(packet))
        stale=self.file(self.history())
        self.act('supplier','answer-premise',statement=root,answer='supplement',
                 detail='The return was logged the next day.',interest='I kept the handling fee.')
        self.assertEqual(self.reply(stale,'held'),{})
        self.assertEqual(self.original(stale)['result'],{})
        self.assertEqual(self.read(apart)['view'],unchanged)
        self.assertEqual(set(self.s()['facts']),{root,apart})
        ordinary=[self.history()['shown'],self.history('x0')['shown'],self.read(root),self.read(apart),
                  self.reply(self.packet('a','account',since=0,sections=['statements'],order='forward'))]
        self.assertEqual(ordinary[1]['statements'],[])
        for term in bad+['misstatement','credibility','unpublished reason']:
            self.assertNotIn(term.encode(),encode(ordinary))
        self.assertNotIn(b'credibility',encode(self.s()))

    def attestation(self):
        requested=self.case('a')
        direct=self.reply_data(requested,decision='capable')
        designed=dict(direct,provenance=dict(direct['provenance'],design=True))
        held=self.reply(self.packet('voice','check-answer',**designed),'held')
        first=self.act('a','check-state',check=requested['check'])
        self.assertTrue(first['accounts'][0]['struck'])
        self.assertEqual(first['corroboration'],0)
        self.assertEqual(first['bad'],['Observed under arranged conditions. Retained as an encounter only.'])
        self.assertEqual(first['accounts'][0]['struckUse'],'property and corroboration')
        self.assertFalse(first['finding'])
        accepted=self.reply(self.packet('voice','check-answer',**direct))
        current=self.act('a','check-state',check=requested['check'])
        self.assertEqual(current['accounts'][-1]['by'],self.k('voice'))
        self.assertEqual(current['corroboration'],1)
        return held,first['bad'],accepted['verdict'],accepted['transfer'],current['corroboration']

    def test_a_narrow_confirmation_correction_and_restoration_earn_no_credit_for_the_next_statement(self):
        def make(text,prior=None):
            return self.act('voice','supply',line='own',text=text,until=wall()+120000,
                            changedFrom=prior,sources=[])['statement']

        before=self.attestation()
        january=make('All January returns were recorded.')
        june=make('The parcel arrived.')
        unchanged=self.read(june)['view']
        request=self.offer(self.body('checkJanuary',delay=60000,window=100000,premises=[january]))
        dispute=self.dispute(january,targets=['completeness'])['objection']
        self.act('a','omission-shape',objection=dispute,gap='The final return may be missing.')
        self.assertEqual(self.attestation(),before)
        review=self.act('a','appeal',line='own',subject=request,targets=['premise'],
                        grounds=dict(kind='premise',basis=january),sought='Check this premise.')['appeal']
        self.act('voice','answer-premise',statement=january,answer='supplement',
                 detail='The last return appears in the annex.',interest='I prepared the annex.')
        self.act('a','withdraw-dispute',objection=dispute)
        hearing=self.act('a','hear-appeal',appeal=review)
        self.assertEqual(hearing['result'],'confirmed on this record')
        self.assertFalse(hearing['permission'])
        self.assertEqual(self.read(january)['view']['challenges'][0]['ending'],'withdrawn')
        duty=make('I spent 90 hours restoring the copies.')
        self.assertIn('90 hours',self.read(duty)['view']['text'])
        replacement=make('The last return is in the January annex.',prior=january)
        self.assertEqual(self.read(january)['view']['life'][january][-1]['replacement'],replacement)
        september=make('The parcel arrived.')
        self.assertEqual(encode(self.read(june)['view']),encode(unchanged))
        later=self.read(september)
        self.assertEqual({k:v for k,v in later['view'].items() if k not in ('asGiven','until','id')},
                         {k:v for k,v in unchanged.items() if k not in ('asGiven','until','id')})
        held=self.reply(self.packet('reader','use-record',statement=september,
                        retrieval=later['retrieval'],shown=digest(unchanged)),'held')
        self.assertFalse(held['used'])
        used=self.reply(self.packet('reader','use-record',statement=september,
                        retrieval=later['retrieval'],shown=digest(later['view'])))
        self.assertEqual(used['shown'],later['view'])
        self.assertEqual(self.attestation(),before)
        self.assertEqual([v['id'] for v in self.history('voice')['shown']['statements']],[january])
