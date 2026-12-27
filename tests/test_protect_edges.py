from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import shutil

from authority.codec import (Invalid,Unavailable,encode,digest,verifies,wall,
                             vault_save,private_read,parse)
from authority.enrollment import Practice
from authority.protection import holds_for,spare,present_spare,destroy_spare
from authority.record import Register, Entrance, FILES, split_statement,join_statement
from authority.terms import CLEARING
from .common import Live, after


class ProtectiveEdges(Live):
    def configure(self,t):
        t['limits']['notice']=180000

    def caller(self,who,op,want='ok',**args):
        packet=self.packet(who,op,**args)
        result=self.r.response(packet)
        self.assertTrue(verifies(result,self.r.pins['services'][0],'caller-reply'))
        body=result['body']
        self.assertEqual(set(body),{'book','request','status','reason','result'})
        self.assertEqual(body['request'],digest(packet))
        self.assertEqual(body['status'],want)
        return body['result']

    def copy(self,name):
        target=self.path.parent/name
        shutil.copytree(self.path,target)
        return Register(target,self.d.pw)

    def test_two_stops_cancel_reopen_then_new_device_and_fresh_votes(self):
        work=self.body('pending',path='online',delay=20000)
        pending=self.offer(work)
        basis=self.vote(pending,work,'db')
        self.vote(pending,work)
        queued=self.packet('requester','commit',ask=pending,basis=basis)
        a=self.packet('da','no',line='north')
        Entrance(self.path).leave(a)
        self.send(queued,'refused')
        self.act('db','stop',line='north')
        self.assertEqual(self.s()['asks'][pending]['votes'],{})
        self.assertFalse(self.s()['manifest'])
        old=self.s()['no']['north']
        self.assertEqual(old[self.k('a')],digest(a))
        self.assertEqual(len(old),2)
        other=self.body('independent',path='annex',delay=8500)
        self.enter(self.approve(other,('dc',)),other)
        st=self.reconsider(line='north',end=False)
        self.act('db','cancel-reopen','refused',stage=st)
        self.act('a','cancel-reopen',stage=st)
        self.assertEqual(self.s()['ceremonies'][st]['state'],'canceled')
        self.d.guard('a','reopen',st,{'stage':st},'refused')
        self.act('da','reopen','refused',stage=st)
        pre=self.reconsider(line='north',end=False)
        self.act('a','report-loss')
        self.replacement()
        self.act('fresh','reopen','refused',stage=pre)
        self.assertEqual(self.s()['no']['north'],old)
        self.assertFalse(self.reconsider('fresh','a','north')['available'])
        self.assertEqual(self.s()['no']['north'],{self.k('b'):old[self.k('b')]})
        blocked=self.offer(self.body('blocked',path='counter',delay=15000))
        self.assertEqual(self.s()['asks'][blocked]['state'],'closed')
        self.assertTrue(self.reconsider('db','b','north')['available'])
        self.act('requester','commit','refused',ask=pending,basis=basis)
        fresh=self.body('new',path='counter',delay=13000)
        new=self.offer(fresh)
        exact=self.vote(new,fresh,'fresh')
        self.act('requester','commit','held',ask=new,basis=exact)
        self.vote(new,fresh,'db')
        self.act('requester','commit',ask=new,basis=exact)
        self.enter(new,fresh)
        self.assertEqual([r['id'] for r in self.s()['entries']],['independent-0','new-0'])

    def test_recovery_reserves_new_instrument_and_rejects_retired_or_borrowed_keys(self):
        stop=self.act('da','stop',line='own')['act']
        self.act('a','report-loss')
        self.act('b','report-loss')
        def proof(name,dev,epoch=2):
            return dict(new=self.k(dev),epoch=epoch,proof=self.device_proof(name,dev,epoch))
        for dev in ('da','db','b','aCheck','bExit','recipient','firstAid','operator','prior'):
            self.act('a','stage-recovery','refused',**proof('a',dev))
        choice=proof('a','fresh')
        self.act('fresh','stage-recovery','refused',**choice)
        self.act('b','stage-recovery','refused',**choice)
        self.act('a','stage-recovery','refused',**choice,line='north')
        token=self.act('a','stage-recovery',**choice)['step']['occasion']
        self.act('b','stage-recovery','refused',**proof('b','fresh'))
        self.act('b','begin-return','refused',epoch=2,device=self.k('fresh'),
                 proof=self.device_proof(name='b'))
        after(60)
        self.d.guard('a','recover',token,choice)
        self.act('a','recover','held',**proof('a','fresh2'))
        self.act('a','recover',**choice)
        self.act('a','recover','refused',**choice)
        self.act('a','report-loss')
        self.act('a','stage-recovery','refused',**proof('a','da',4))
        self.replacement(dev='fresh2',epoch=4)
        self.assertEqual(self.s()['no']['own'][self.k('a')],stop)
        self.assertTrue({self.k('da'),self.k('fresh')} <= set(self.s()['retired']))
        for dev in ('da','fresh'):
            self.act(dev,'describe-reopen','refused',person=self.k('a'),line='own')

    def test_stop_replaces_exact_review_and_consumes_one_reopening(self):
        self.act('da','stop',line='north')
        view=self.act('da','describe-reopen',person=self.k('a'),line='north')
        stage=dict(review=view['review'],shown=digest(view['shown']))
        self.act('db','stage-reopen','refused',**stage)
        self.act('da','stage-reopen','refused',review=view['review'],shown=digest('altered'))
        next_act=self.act('a','no',line='north')['act']
        self.act('da','stage-reopen','refused',**stage)
        review=self.act('da','describe-reopen',line='north',person=self.k('a'))
        self.assertEqual(review['shown']['stop'],next_act)
        twice=self.packet('da','stage-reopen',review=review['review'],shown=digest(review['shown']))
        token=self.send(twice)['stage']
        self.send(twice,'refused')
        self.act('da','stage-reopen','refused',**twice['body']['data'])
        self.act('a','no',line='north')
        self.assertEqual(self.s()['staged'][token]['status'],'retired')
        self.act('da','reopen','refused',stage=token)
        again=self.reconsider(line='north',end=False)
        self.assertFalse(self.reconsider(line='north')['granted'])
        self.assertEqual(self.s()['staged'][again]['status'],'retired')
        self.act('da','reopen','refused',stage=again)
        self.assertFalse(self.s()['entries'])

    def test_separate_holds_both_orders_and_no_roster_on_the_caller_surface(self):
        req=self.offer(self.body('pending',path='counter',delay=25000))
        before=self.caller('requester','show-work',ask=req)
        members=[('da','a'),('db','b')]
        for first,second in (members,members[::-1]):
            h=self.act(first[0],'raise-failure',line='north',evidence='inconsistent')['hold']
            self.act(first[0],'describe-clear','refused',hold=h,person=self.k(second[1]))
            part=self.reconsider(*first,hold=h)
            self.assertTrue(part['otherHoldsRemain'])
            self.assertEqual(holds_for(self.s(),'north'),[(h,self.k(second[1]))])
            self.assertFalse(self.caller(first[0],'protective-copy',line='north')['held'])
            self.assertTrue(self.caller(second[0],'protective-copy',line='north')['held'])
            self.caller(first[0],'protective-copy','refused',line='north',person=self.k(second[1]))
            self.assertEqual(self.caller('requester','show-work',ask=req),before)
            self.assertEqual(self.caller('requester','schedule',line='north')['membership'],'withheld')
            self.act('requester','commit','held',ask=req,basis='not authority')
            self.assertFalse(self.reconsider(*second,hold=h)['otherHoldsRemain'])
            self.assertFalse(self.s()['asks'][req]['votes'])
            self.assertFalse(self.s()['manifest'])
        self.assertEqual(len(self.s()['failures']),2)
        self.assertEqual(len(self.s()['clearings']),4)
        for actor,seat in members:
            view=self.caller(actor,'account',since=0,sections=['acts'],order='forward')
            rows=[x for x in view['sections']['acts'] if x['kind']=='clear']
            self.assertEqual(len(rows),2)
            self.assertEqual({r['by'] for r in rows},{self.k(actor)})
            self.assertEqual({r['custody']['wording'] for r in rows},{CLEARING})
            self.assertNotIn(h.encode(),encode(rows))
        self.vote(req,self.s()['asks'][req]['body'])
        self.act('requester','commit','held',ask=req,basis='insufficient')
        self.assertEqual(len(self.s()['asks'][req]['votes']),1)

    def test_successor_shows_issuer_history_and_only_the_subject_sees_attribution(self):
        h=self.act('a','raise-failure',line='north',evidence='personal report')['hold']
        f=self.answer(self.case())
        self.apply(f)
        v=self.caller('nextCare','describe-clear',hold=h,person=self.k('a'))
        history=v['shown']['basisHistory']
        self.assertEqual(history['issuers'],[self.k('voice')])
        self.assertEqual(history['recorded'],self.s()['findings'][f['finding']]['at'])
        self.assertEqual(history['basis'],self.t['people'][self.k('a')]['incapacity']['proof'])
        self.assertEqual(history['contrary'],[])
        omitted=dict(v['shown'])
        del omitted['basisHistory']
        self.act('nextCare','stage-clear','refused',review=v['review'],shown=digest(omitted))
        clear=self.reconsider('nextCare','a',hold=h)
        self.assertTrue(clear['otherHoldsRemain'])
        self.assertNotIn('personalReceipt',clear)
        query=dict(hold=h,person=self.k('a'),state=clear['state'],pair=[1,2])
        self.act('nextCare','read-statement','refused',**query)
        self.assertEqual(self.caller('reader','read-statement',**query)['statement'],clear['statement'])
        for who in ('a','b'):
            acts=self.caller(who,'account',since=0,sections=['acts'],order='forward')['sections']['acts']
            own=[x for x in acts if x['kind']=='clear']
            if who=='a':
                self.assertEqual([x['by'] for x in own],[self.k('nextCare')])
                self.assertTrue(own[0]['onMyBehalf'])
                self.assertFalse(own[0]['mine'])
            else:
                self.assertEqual(own,[])
        self.act('a','no',line='north')
        tok=self.reconsider('nextCare','a',line='north',end=False)
        self.act('a','challenge-basis',finding=f['finding'],grounds='disputed')
        self.act('nextCare','reopen','refused',stage=tok)
        later=self.caller('nextCare','describe-reopen','held',person=self.k('a'),line='north')
        self.assertEqual(later['basisHistory']['contrary'][0]['grounds'],'disputed')
        self.assertTrue(any(n.get('finding')==f['finding'] for n in self.s()['notices'][self.k('nextCare')]))
        self.assertIn(self.k('a'),self.s()['no']['north'])

    def test_own_copy_excludes_shared_evidence_and_survives_operative_loss(self):
        h=self.act('a','raise-failure',line='north',evidence='shared event')['hold']
        self.reconsider('db','b',hold=h)
        before=self.copy('earlier')
        stage=self.reconsider(hold=h,end=False)
        after(55)
        self.d.guard('a','clear',stage,dict(stage=stage))
        packet=self.packet('da','clear',stage=stage)
        wrapper=self.r.response(packet)
        pins=self.r.pins
        path=self.path.parent/'mine'
        owner=self.d.keys['da']
        other=self.d.keys['db']
        saved=wrapper['body']['result']['personalReceipt']
        self.assertTrue(verifies(saved,pins['services'][0],'personal-copy'))
        self.assertEqual(set(saved['body']),{'book','request','op','at','result','key'})
        self.assertEqual(set(saved['body']['result']),{'state','statement','granted'})
        self.assertEqual(saved['body']['result']['statement']['wording'],CLEARING)
        self.assertEqual(saved['body']['result']['statement']['key'],owner.pub)
        self.assertNotIn(h.encode(),encode(saved))
        self.assertNotIn(other.pub.encode(),encode(saved))
        altered=deepcopy(wrapper)
        altered['body']['result']['personalReceipt']['body']['result']['extra']='unrelated'
        for act,receipt,key in ((packet,altered,owner),(packet,wrapper,other),
                                (self.packet('da','clear',stage=stage),wrapper,owner)):
            with self.assertRaises(Invalid):
                spare(path,self.d.pw,act,receipt,pins,key)
        self.assertFalse(path.exists())
        spare(path,self.d.pw,packet,wrapper,pins,owner)
        v=present_spare(path,self.d.pw,owner,before.pins)
        self.assertEqual(v,{'act':packet,'receipt':saved})
        self.assertIsNone(before.receipt(digest(packet)))
        q=self.packet('reader','read-statement',hold=h,person=self.k('a'),
                      state=saved['body']['result']['state'],pair=[0,2])
        self.assertEqual(before.submit(q)['body']['status'],'refused')
        self.assertTrue(before.submit(self.packet('da','protective-copy',line='north'))['body']['result']['held'])
        self.assertEqual(before.audit()['localReplay'],'matched')
        injected=self.path.parent/'augmented'
        vault_save(injected,self.d.pw,{**v,'internal':wrapper},['personal',owner.pub,pins['book']])
        with self.assertRaises(Invalid):
            present_spare(injected,self.d.pw,owner,pins)
        with self.assertRaises(Unavailable):
            destroy_spare(path,self.d.pw,other,pins)
        destroy_spare(path,self.d.pw,owner,pins)
        self.assertFalse(path.exists())
        self.assertEqual(self.send(q)['statement'],saved['body']['result']['statement'])
        self.assertFalse(holds_for(self.s(),'north'))

    def test_yes_and_no_copies_never_collect_private_entry_history(self):
        work=self.body('unrelated-entry',delay=13000)
        ask=self.offer(work)
        office=self.d.keys['da']
        pins=self.r.pins
        v=self.act('da','review-ask',ask=ask)
        after(max(0,v['step']['earliest']+5-wall()))
        subject=dict(ask=ask,review=v['review'],shown=digest(v['view']),until=work['batch'][0]['until']+5000)
        self.d.guard('a','yes',v['review'],subject)
        yes=self.packet('da','yes',**subject)
        receipt=self.r.submit(yes)
        self.assertEqual(receipt['body']['status'],'ok')
        self.act('requester','commit',ask=ask,basis=v['view']['authority'])
        no=self.packet('da','no',line='own')
        stopped=self.r.submit(no)
        self.assertEqual(stopped['body']['entries'],['unrelated-entry-0'])
        for name,act,rec in (('permission',yes,receipt),('refusal',no,stopped)):
            p=self.path.parent/name
            spare(p,self.d.pw,act,rec,pins,office)
            self.assertNotIn(office.pub.encode(),private_read(p))
            for denied in ('operator','db','x0'):
                with self.assertRaises(Unavailable):
                    present_spare(p,self.d.pw,self.d.keys[denied],pins)
            restored=present_spare(p,self.d.pw,office,pins)
            self.assertEqual(restored['act'],act)
            own=restored['receipt']
            self.assertTrue(verifies(own,pins['services'][0],'personal-copy'))
            self.assertEqual(own['body']['result']['act'],digest(act))
            self.assertNotIn(b'unrelated-entry',encode(restored))
            self.assertNotIn(b'earlierEntries',encode(restored))
            self.assertNotIn(b'entries',encode(restored))
            self.assertNotIn(b'seq',encode(restored))
        self.assertEqual(self.s()['entries'][0]['kind'],'released')

    def test_only_one_simultaneous_inquiry_and_no_answer_on_failed_audit(self):
        h=self.act('a','raise-failure',line='own',evidence='not confirmed')['hold']
        out=self.reconsider(hold=h)
        query=dict(hold=h,person=self.k('a'),state=out['state'],pair=[1,0])
        for name in ('operator','da','db','nextCare'):
            self.assertEqual(self.caller(name,'read-statement','refused',**query),{})
        for extra in ({'reply':self.k('db')},{'person':self.k('b')},{'pair':[0,0]}):
            self.assertEqual(self.caller('reader','read-statement','refused',**{**query,**extra}),{})
        class Interrupted(Register):
            def _append(self,db,state,previous,event,entries,statements):
                super()._append(db,state,previous,event,entries,statements)
                if event['act']['body']['op']=='read-statement':
                    raise OSError('interrupted audit')
        interrupted=Interrupted(self.path,self.d.pw)
        failed=self.packet('reader','read-statement',**query)
        with self.assertRaisesRegex(OSError,'interrupted audit'):
            interrupted.response(failed)
        self.assertIsNone(self.r.receipt(digest(failed)))
        self.assertFalse(self.s()['spentQueries'])
        old=self.copy('before-inquiry')
        packet=self.packet('reader','read-statement',**query)
        other=Register(self.path,self.d.pw)
        with ThreadPoolExecutor(max_workers=2) as pool:
            tries=[pool.submit(register.response,packet) for register in (self.r,other)]
            outcomes=[t.result()['body'] for t in tries]
        self.assertEqual(sorted(r['status'] for r in outcomes),['ok','refused'])
        self.assertEqual([r['result']['statement'] for r in outcomes if 'statement' in r['result']],
                         [out['statement']])
        self.assertEqual(len(self.s()['spentQueries']),1)
        newer=parse(private_read(self.path/'retained'))
        self.assertFalse(old.compare(newer))
        rewind=self.path.parent/'retained-evidence'
        shutil.copytree(old.folder,rewind)
        shutil.copyfile(self.path/'retained',rewind/'retained')
        with self.assertRaises(Unavailable):
            Register(rewind,self.d.pw).response(packet)
        self.assertEqual(old.response(packet)['body']['status'],'ok')
        self.assertEqual(old.audit()['localReplay'],'matched')
        self.send(packet,'refused')
        self.assertEqual(self.caller('reader','read-statement',**query)['statement'],out['statement'])
        self.assertEqual(len(self.s()['spentQueries']),2)

    def test_report_only_never_lifts_a_hold_or_replaces_a_real_clearing(self):
        h=self.act('a','raise-failure',line='north',evidence='unconfirmed')['hold']
        named=self.k('da')
        statement={'key':named,'when':wall(),'wording':CLEARING,'recorded':True}
        token=digest(['unmatched report',h])
        sign=self.r._keys[0].sign('custody',dict(book=self.r.book,token=token,statement=statement))
        pieces=split_statement(sign,token)
        for i in range(3):
            self.assertNotIn(named.encode(),encode(pieces[i]))
            with self.assertRaises(Unavailable):
                join_statement(token,(i,pieces[i]),(i,pieces[i]))
            j=(i+1)%3
            restored=join_statement(token,(i,pieces[i]),(j,pieces[j]))
            self.assertTrue(verifies(restored,self.r.pins['services'][0],'custody'))
            self.assertEqual(restored['body']['statement'],statement)
        self.send(sign,'refused')
        self.assertEqual(len(holds_for(self.s(),'north')),2)
        self.assertFalse(self.s()['clearings'])
        self.assertEqual(self.caller('reader','read-statement','refused',hold=h,
                                    person=self.k('a'),state=token,pair=[0,1]),{})

    def test_earlier_request_cannot_read_a_different_successor_state(self):
        h=self.act('a','raise-failure',line='north',evidence='missing witness')['hold']
        original=self.copy('pre-clear')
        out=self.reconsider(hold=h)
        earlier=self.packet('reader','read-statement',hold=h,person=self.k('a'),state=out['state'],pair=[1,2])
        self.assertEqual(self.r.audit()['localReplay'],'matched')
        self.d.r=self.r=original
        self.path=original.folder
        finding=self.answer(self.case(mode='death'))
        self.apply(finding)
        current=self.reconsider('nextHouse','a',hold=h)
        self.assertNotEqual(current['state'],out['state'])
        self.send(earlier,'refused')
        self.assertFalse(self.s()['spentQueries'])
        row=self.caller('reader','read-statement',hold=h,person=self.k('a'),state=current['state'],pair=[1,2])
        self.assertEqual(row['statement']['key'],self.k('nextHouse'))
        self.assertEqual(row['statement']['wording'],CLEARING)

    def test_restored_earlier_key_or_live_refusal_requires_comparison_at_use(self):
        self.act('da','no',line='own')
        previous=self.copy('pre-recovery')
        self.act('a','report-loss')
        self.replacement()
        current=parse(private_read(self.path/'retained'))
        self.assertFalse(previous.compare(current))
        data=dict(person=self.k('a'),line='own')
        fresh=self.packet('da','describe-reopen',**data)
        self.send(fresh,'refused')
        self.assertEqual(previous.submit(fresh)['body']['status'],'ok')
        self.assertEqual(previous.audit()['localReplay'],'matched')
        shutil.copyfile(self.path/'retained',previous.folder/'retained')
        with self.assertRaises(Unavailable):
            Register(previous.folder,self.d.pw).submit(self.packet('da','describe-reopen',**data))
        self.assertTrue(self.s()['no']['own'])

    def test_local_rehearsal_never_enters_restored_refusals_or_defaults(self):
        practice=Practice(self.t,self.k('a'))
        practice.select('draft','private rehearsal text')
        self.act('da','no',line='north')
        practice.try_answer('yes')
        self.act('a','no',line='own')
        earlier=self.copy('preserved')
        exercise=practice.take()
        self.assertFalse(exercise[0]['operatingAuthority'])
        self.assertFalse(practice.tried or practice.chosen or practice.material)
        for line in ('own','north'):
            copy=earlier.response(self.packet('da','protective-copy',line=line))['body']
            self.assertEqual(copy['result']['latest'],self.s()['no'][line][self.k('a')])
        for who in ('operator','x0','db'):
            for op in ('restore-differential','read-rehearsal'):
                self.assertEqual(earlier.response(self.packet(who,op))['body']['status'],'refused')
        with earlier._connection() as db:
            s,_=earlier._latest(db)
            self.assertFalse(s['notes'])
            self.assertNotIn(b'private rehearsal text',encode(s))
        self.assertEqual(earlier.audit()['localReplay'],'matched')
        self.assertEqual(self.s()['no'],s['no'])

    def test_each_stale_or_missing_store_blocks_entry_and_inspection(self):
        old=self.copy('before-stop')
        b=self.body('one',path='counter',delay=36000)
        a=self.offer(b)
        self.vote(a,b)
        basis=self.vote(a,b,'db')
        commit=self.packet('requester','commit',ask=a,basis=basis)
        self.act('da','no',line='north')
        for table in FILES:
            branch=self.copy('missing-'+table)
            target=branch.folder/(table+'.sqlite')
            target.rename(branch.folder/'later')
            with self.assertRaises((OSError,Unavailable)):
                branch.submit(commit)
            shutil.copyfile(old.folder/target.name,target)
            for op in (commit,self.packet('a','protective-copy',line='north')):
                with self.assertRaises(Unavailable):
                    branch.submit(op)
            with self.assertRaises(Unavailable):
                branch.audit()
        self.assertEqual(old.audit()['localReplay'],'matched')
        self.assertFalse(self.s()['entries'])
        self.assertFalse(self.s()['manifest'])

    def test_prior_stop_stays_in_spool_when_a_write_fails(self):
        b=self.body('blocked-reservation',path='online',delay=28000)
        a=self.offer(b)
        self.vote(a,b)
        basis=self.vote(a,b,'db')
        packet=self.packet('a','no',line='north')
        self.assertEqual(Entrance(self.path).leave(packet)['effect'],'unconfirmed')
        class FailedWrite(Register):
            def _append(self,*args):
                super()._append(*args)
                raise OSError('interrupted before commit')
        with self.assertRaisesRegex(OSError,'interrupted before commit'):
            FailedWrite(self.path,self.d.pw).submit(self.packet('requester','commit',ask=a,basis=basis))
        self.assertEqual(self.r.audit()['inbox'],1)
        self.assertFalse(self.s()['manifest'])
        self.assertFalse(self.s()['no']['north'])
        self.act('requester','commit','refused',ask=a,basis=basis)
        self.assertEqual(self.r.audit()['inbox'],0)
        self.assertEqual(self.s()['no']['north'][self.k('a')],digest(packet))
        self.assertTrue(self.r.confirmation(digest(packet))['body']['onTime'])
        self.assertFalse(self.s()['entries'])

    def test_racing_signed_requests_across_entrances_reserve_once(self):
        left=self.body('one',path='online',delay=40000,window=90000)
        right={**left,'occurrence':'other-source','path':'counter','pursuit':[self.k('other'),self.k('agent')]}
        right['batch']=[{**left['batch'][0],'text':'a second version'}]
        first=self.offer(left)
        second=self.offer(right,'other')
        self.assertNotEqual(first,second)
        packets=[]
        for owner,ask,body in (('requester',first,left),('other',second,right)):
            self.vote(ask,body)
            v=self.vote(ask,body,'db')
            packets.append(self.packet(owner,'commit',ask=ask,basis=v))
        other=Register(self.path,self.d.pw)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[pool.submit(register.submit,p) for register,p in zip((self.r,other),packets)]
            outcomes=[f.result()['body'] for f in results]
        self.assertEqual(sorted(b['status'] for b in outcomes),['ok','refused'])
        self.assertEqual(list(self.s()['manifest']),['one-0'])
        self.assertEqual(self.s()['exposure']['north']['held'],1)
        self.assertFalse(self.s()['entries'])
        self.act('da','no',line='north')
        self.assertEqual([x['kind'] for x in self.s()['entries']],['released'])


    def test_challenge_and_paid_demand_do_not_identify_the_challenger(self):
        a=self.offer(self.body('new',path='counter',delay=40000))
        first=self.caller('requester','show-work',ask=a)
        before=self.s()['notices'][self.k('b')]
        case=self.case()
        self.act('a','conditions',check=case['check'],grounds='private grounds')
        self.assertEqual(self.caller('requester','show-work',ask=a),first)
        self.assertEqual(self.s()['notices'][self.k('b')],before)
        h=self.act('a','raise-failure',line='north',evidence='personal discrepancy')['hold']
        self.assertTrue(self.caller('db','protective-copy',line='north')['held'])
        before=self.s()['notices'][self.k('b')]
        self.offer(self.body('second',path='online',delay=25000,batch=2))
        self.assertEqual(self.s()['pressure']['north']['charged'],2)
        self.assertEqual(self.s()['notices'][self.k('b')],before)
        self.assertEqual(self.caller('requester','show-work',ask=a),first)
        self.assertNotIn(h.encode(),encode(first))
        self.assertNotIn(self.k('a').encode(),encode(first))
        self.assertEqual(self.caller('requester','clear','refused',stage='missing',thanks=self.k('a')),{})

    def test_missing_store_cannot_accept_a_clearing_or_hide_the_new_share(self):
        h=self.act('a','raise-failure',line='north',evidence='not yet established')['hold']
        stage=self.reconsider(hold=h,end=False)
        after(55)
        self.d.guard('a','clear',stage,{'stage':stage})
        packet=self.packet('da','clear',stage=stage)
        branch=self.copy('damaged')
        witness=branch.folder/'witness.sqlite'
        off=branch.folder/'detached'
        witness.rename(off)
        try:
            with self.assertRaises((OSError,Unavailable)):
                branch.response(packet)
        finally:
            off.rename(witness)
        self.assertIsNone(branch.receipt(digest(packet)))
        self.assertTrue(branch.response(self.packet('da','protective-copy',line='north'))['body']['result']['held'])
        self.assertEqual(branch.audit()['localReplay'],'matched')
        seq=self.s()['seq']
        result=self.send(packet)
        with self.r._connection() as db:
            prior=self.r._checkpoint(db,seq)
            now=self.r._checkpoint(db,seq+1)
        self.assertNotEqual(prior['custody'],now['custody'])
        self.assertEqual(len(prior['batch']),len(now['batch']))
        self.assertNotIn(self.k('da').encode(),encode(now))
        self.assertTrue(result['otherHoldsRemain'])


class SeparateTerms(Live):
    def configure(self,t):
        t['people'][self.k('a')]['read']=[]
        t['people'][self.k('a')]['death'].update(hold='stand',clear=False,reopen=False)
        if self._testMethodName=='test_expired_reconsideration_cannot_displace_a_live_stop':
            t['limits']['review']=20000

    def test_no_reader_or_successor_authority_by_default(self):
        h=self.act('a','raise-failure',line='own',evidence='open')['hold']
        clear=self.reconsider(hold=h)
        next_hold=self.act('a','raise-failure',line='own',evidence='still open')['hold']
        self.act('a','no',line='own')
        self.apply(self.answer(self.case(mode='death')))
        for who in ('reader','nextHouse','operator','voice','da'):
            self.act(who,'read-statement','refused',hold=h,person=self.k('a'),
                     state=clear['state'],pair=[0,2])
        self.act('nextHouse','describe-clear','refused',hold=next_hold,person=self.k('a'))
        self.act('nextHouse','describe-reopen','refused',line='own',person=self.k('a'))
        self.assertEqual(holds_for(self.s(),'own'),[(next_hold,self.k('a'))])
        self.assertIn(self.k('a'),self.s()['no']['own'])
        self.assertFalse(self.s()['spentQueries'])

    def test_expired_reconsideration_cannot_displace_a_live_stop(self):
        stop=self.act('a','stop',line='own')['act']
        v=self.act('da','describe-reopen',person=self.k('a'),line='own')
        proposal=self.act('da','stage-reopen',review=v['review'],shown=digest(v['shown']))
        after(max(0,proposal['step']['earliest']+5-wall()))
        stage=proposal['stage']
        self.d.guard('a','reopen',stage,dict(stage=stage))
        earlier=self.packet('da','reopen',stage=stage)
        after(max(0,proposal['expires']+50-wall()))
        self.send(earlier,'held')
        self.assertEqual(self.s()['no']['own'],{self.k('a'):stop})
        self.assertFalse(self.s()['manifest'])
