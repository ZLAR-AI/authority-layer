from contextlib import closing
from copy import deepcopy
import sqlite3

from authority.codec import Unavailable, digest, encode, verifies
from authority.record import Entrance, receipt_ok
from .common import Live


class AccountIntegrity(Live):
    def read(self,who='a',since=0,*sections):
        d=dict(sections=list(sections),order='forward') if sections else {}
        return self.act(who,'account',since=since,**d)

    def rely(self,view,who='auditor'):
        return self.packet(who,'rely-report',report=view['report'],review=view['review'],
            shown=view['shown'],purpose='Review the local record',risk='Other paths remain open.')

    def test_report_use_requires_a_fresh_signed_reading_and_never_confers_closure(self):
        source=self.inspect()
        ref=source['report']
        initial=self.act('auditor','inspect-report',report=ref)
        self.send(self.rely(initial,'a'),'refused')
        packet=self.rely(initial)
        use=self.send(packet)
        self.assertFalse(use['authority'])
        self.assertEqual(use['by'],self.k('auditor'))
        self.assertEqual(use['view']['spans'],source['observations'])
        self.send(packet,'refused')
        self.send(self.rely(initial),'refused')
        old=self.act('auditor','inspect-report',report=ref)
        self.dispute(ref,targets=['use'])
        self.send(self.rely(old),'held')
        warned=self.act('auditor','inspect-report',report=ref)
        self.assertEqual(warned['priorUses'],[use['act']])
        self.assertEqual(warned['objections'][0]['targets'],['use'])
        self.assertTrue(warned['spans'][0]['justified'])
        self.assertEqual(warned['original'],source['observations'])
        self.assertEqual(self.send(self.rely(warned))['view']['objections'],warned['objections'])
        self.assertEqual(self.s()['entries'],[])

    def test_overlapping_claims_carry_the_gap_before_and_after_reliance(self):
        start=self.s()['activation']['seq']
        self.act('a','scope')
        self.act('a','scope')
        end=self.s()['seq']
        def frame(i,j):
            return dict(start=i,end=j,paths=['counter','online'])
        original=self.act('a','report',line='north',spans=[frame(start,end),frame(end+1,end+1)])
        ref=original['report']
        earlier=self.act('b','report',line='north',spans=[frame(end,end)])['report']
        prior=self.act('auditor','inspect-report',report=earlier)
        first=self.send(self.rely(prior))
        stale=self.act('auditor','inspect-report',report=earlier)
        data=dict(line='north',report=ref,span=0,perceived='an arrival',basis='I was present')
        self.act('auditor','alert-omission','refused',**{**data,'basis':''})
        alert=self.act('auditor','alert-omission',**data)
        self.assertFalse(alert['decision'])
        self.send(self.rely(stale),'held')
        present=self.act('auditor','inspect-report',report=earlier)
        self.assertFalse(present['spans'][0]['justified'])
        self.assertIn(first['act'],present['priorUses'])
        self.assertIn('debt',self.send(self.rely(present))['view']['spans'][0])
        current=self.act('a','inspect-report',report=ref)
        self.assertEqual(current['original'],original['observations'])
        self.assertEqual([v['justified'] for v in current['spans']],[False,True])
        self.assertEqual(current['rechecks'][0]['findings'][0]['paths'],['counter','online'])
        self.assertNotIn(self.k('auditor').encode(),encode(current))
        self.assertNotIn(data['basis'].encode(),encode(current))
        fresh=self.act('b','report',line='north',spans=[frame(start,end+1),frame(end,end),frame(end+1,end+1)])
        self.assertEqual([v['justified'] for v in fresh['observations']],[False,False,True])
        self.assertTrue(self.read('b',0,'examinations')['completenessDisputes'])
        self.assertTrue(self.inspect('own',low=start,high=end)['observations'][0]['justified'])
        self.act('custodian','withdraw-dispute','refused',objection=alert['objection'])
        self.act('auditor','withdraw-dispute',objection=alert['objection'])
        withdrawn=self.act('a','inspect-report',report=ref)
        self.assertFalse(withdrawn['objections'][0]['disputed'])
        self.assertEqual(withdrawn['objections'][0]['ending'],'withdrawn')
        self.assertEqual(withdrawn['original'],original['observations'])
        self.assertFalse(withdrawn['spans'][0]['justified'])
        self.assertNotIn('debt',withdrawn['spans'][0])
        after=self.act('a','report',line='north',spans=[frame(start,end)])
        self.assertTrue(after['observations'][0]['justified'])
        self.assertEqual(after['observations'][0]['warnings'][0]['ending'],'withdrawn')

    def test_unexamined_paths_and_reconstruction_never_substitute_a_clean_zero(self):
        batch=self.body('two',path='online',batch=2,delay=6000)
        a=self.approve(batch,('da','db'))
        self.enter(a,batch)
        self.act('a','no',line='north')
        s=self.s()
        start,end=s['activation']['seq'],s['seq']
        paths=[[],['counter'],['online','counter'],['online','counter','south']]
        frames=[dict(start=start,end=end,paths=p) for p in paths]
        frames.append(dict(start=start,end=end+100,paths=paths[2]))
        report=self.act('a','report',line='north',spans=frames)
        spans=report['observations']
        self.assertEqual([v['justified'] for v in spans],[False,False,True,False,False])
        self.assertEqual([v['sourceCount'] for v in spans[:3]],[0,1,1])
        self.assertEqual([v['observed'] for v in spans[:3]],[0,0,2])
        self.assertEqual([v['state'] for v in report['rows']],['fulfilled','released'])
        self.assertEqual(spans[2]['seen'],['two-0','two-1'])
        for i in (0,1,3,4):
            self.assertIn('cannot be established',spans[i]['statement'])
            self.assertTrue(spans[i]['gaps'])
        self.assertTrue(all('share a host' in v['limit'] for v in spans))
        ref=report['report']
        self.act('custodian','alert-omission',line='north',report=ref,span=1,
                 perceived='a missing event',basis='I handled the item')
        inspect=self.act('a','inspect-report',report=ref)
        self.assertEqual(inspect['rechecks'][0]['findings'][0]['omitted'],['two-0','two-1'])
        self.assertEqual(inspect['original'],spans)
        self.assertEqual(inspect['maker'],self.r.pins['services'][0])
        self.assertFalse(inspect['spans'][2]['justified'])
        self.assertEqual(inspect['spans'][2]['observed'],2)

    def test_omission_can_reach_a_private_slot_before_the_desk_reopens(self):
        ref=self.inspect()['report']
        packet=self.packet('auditor','alert-omission',line='own',report=ref,span=0,
                           perceived='an arrival',basis='I was present')
        path=self.path/'destination.sqlite'
        path.rename(self.path/'offline')
        try:
            self.assertEqual(Entrance(self.path).leave(packet)['entry'],'unconfirmed')
            self.assertEqual(self.d.bells['a'].listen(self.path,self.r.book),
                             [{'status':'contradiction lodged','address':ref}])
            self.assertEqual(self.d.bells['b'].listen(self.path,self.r.book),[])
        finally:
            (self.path/'offline').rename(path)
        self.r.reconcile()
        self.assertFalse(self.act('a','inspect-report',report=ref)['spans'][0]['justified'])
        self.assertTrue(self.r.receipt(digest(packet)))

    def test_a_declined_question_cannot_be_reused_and_uncertainty_is_a_position(self):
        ref=self.inspect()['report']
        options=['none','incomplete','premise disputed','unsure','leave']
        def ask():
            return self.act('a','ask-set',report=ref,choices=options)
        self.act('a','ask-set','refused',report=ref,choices=['pick','unsure','leave'])
        case=self.case()
        before=self.s()['cases'][case['check']]
        for count in range(3):
            q=ask()
            self.assertEqual(q['previousUnanswered'],count)
            d=dict(question=q['question'],line='own')
            self.act('b','answer-set','refused',choice='none',**d)
            self.act('a','answer-set',choice='leave',**d)
            self.act('a','answer-set','refused',choice='none',**d)
        q=ask()
        self.assertEqual(q['previousUnanswered'],3)
        self.act('a','answer-set',choice='unsure',line='own',question=q['question'])
        self.assertEqual(self.s()['cases'][case['check']],before)
        self.assertFalse(self.act('a','inspect-report',report=ref)['objections'])
        for choice,detail in [('none',{}),('incomplete',dict(respect='wrong period')),
                              ('incomplete',dict(respect='not my act')),('premise disputed',{})]:
            q=ask()
            p=self.packet('a','answer-set',choice=choice,line='own',question=q['question'],**detail)
            got=self.send(p)
            self.assertFalse(got['admission'] or got['withdrawal'])
            self.assertEqual(got['respect'],detail.get('respect'))
            self.send(p,'refused')
        self.assertEqual(len(ask()['frame']['rechecks']),4)
        self.assertFalse(self.inspect()['observations'][0]['justified'])

    def test_return_checkpoint_personal_last_and_refusal_attribution_survive_replay(self):
        self.act('a','report-loss')
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,proof=self.device_proof(epoch=epoch),device=self.k('fresh'))
        self.act('a','account','held',since=0)
        first=self.returning('a',opening['opening'])['account']
        self.assertIn('not a live feed',first['dated'])
        self.assertTrue(first['everSince'])
        self.assertEqual(first['head']['interval'],[first['since'],first['through']])
        self.assertTrue(first['head']['sources'])
        self.assertEqual(first['head']['by'],self.r.pins['services'][0])
        self.assertFalse(any(a['kind']=='no' for a in first['acts']))
        signed=self.packet('fresh','return-account',since=first['through'])
        old=self.send(signed)
        self.assertEqual(old['sections']['acts'],[])
        self.act('fresh','no',line='own')
        for key in ['unknown',None,{'moment':old['asOf']},'',self.s()['seq']+500]:
            gap=self.act('fresh','account','held',since=key)
            self.assertFalse(gap['complete'])
            self.assertIn('not a live feed',gap['notice'])
        self.act('b','account','held',since=old['reading'])
        later=self.read('fresh','last','acts')
        self.assertEqual(later['since'],old['through'])
        self.assertEqual([a['by'] for a in later['sections']['acts']],[self.k('fresh')])
        self.assertEqual(self.read('a','last','acts')['sections']['acts'],[])
        self.assertEqual(self.read('a',old['reading'],'acts')['sections']['acts'],later['sections']['acts'])
        receipt=self.r.receipt(digest(signed))
        self.assertTrue(receipt_ok(receipt,self.r.pins['services'][0],self.r.book,signed))
        self.assertEqual(receipt['body']['result'],old)
        edited=deepcopy(receipt)
        del edited['body']['result']['dated']
        self.assertFalse(receipt_ok(edited,self.r.pins['services'][0],self.r.book,signed))
        self.send(signed,'refused')
        altered=self.packet('a','account',since=0)
        altered['body']['data']['since']=first['through']
        self.send(altered,'refused')

    def test_my_clearing_names_its_key_and_custody_without_another_persons_act(self):
        h=self.act('a','raise-failure',line='north',evidence='no confirmation')['hold']
        own=self.reconsider(hold=h)
        other=self.reconsider('db','b',hold=h)
        self.act('b','no',line='north')
        packet=self.packet('a','account',since=0,sections=['acts','events'],order='forward')
        result=self.r.response(packet)['body']['result']
        acts=result['sections']['acts']
        self.assertEqual([a['id'] for a in acts],[own['state']])
        self.assertEqual(acts[0]['custody'],own['statement'])
        self.assertEqual(acts[0]['by'],self.k('da'))
        self.assertEqual(result['sections']['events'],[])
        for ref in (self.k('db'),self.k('b'),other['state']):
            self.assertNotIn(ref.encode(),encode(result))
        self.act('a','one-event','refused',event=other['state'])
        self.act('a','account','held',since=other['state'])

    def test_direction_history_is_personal_during_an_open_check_and_after_determination(self):
        case=self.case()
        fact=self.fact()
        order=['statements','acts','duties']
        p=self.packet('a','account',since=fact,sections=order,order='reverse')
        before=self.s()['routing']
        res=self.send(p)
        self.assertEqual(res['readOrder'],order)
        self.assertEqual(res['sections']['statements'][0]['id'],fact)
        self.act('a','one-event',event=fact)
        self.act('a','one-event',event=fact)
        self.act('a','account','refused',since=0,sections=['acts'],order='forward',edited=[])
        self.assertEqual(self.s()['routing'],before)
        for role in ('reader','witness','firstAid','operator','custodian'):
            self.act(role,'account','refused',since=0,sections=['directions'],order='forward')
        self.assertEqual(self.read('b',0,'directions')['sections']['directions'],[])
        directions=self.read('a',0,'directions')['sections']['directions']
        self.assertEqual([d['kind'] for d in directions],['account','one-event','one-event'])
        self.assertEqual(directions[0]['request']['sections'],order)
        self.assertEqual(directions[0]['act'],digest(p))
        self.assertEqual(directions[0]['by'],self.k('a'))
        result=self.answer(case)
        self.apply(result)
        self.assertEqual(self.r.receipt(digest(p))['body']['result'],res)
        self.assertEqual(self.s()['directions'][self.k('a')][:3],directions)

    def test_retirement_is_reversible_without_a_banner_or_change_to_evidence(self):
        def front():
            return self.r.response(self.packet('a','account-front'))['body']['result']
        quiet=front()
        finding=self.answer(self.case())['finding']
        self.act('voice','correct-finding',finding=finding)
        original=encode(self.s()['findings'][finding])
        earlier=self.act('a','one-event',event=finding)
        self.assertTrue(earlier['record']['correction'])
        for who in ('custodian','voice','operator','b'):
            self.act(who,'retire-presentation','refused',event=finding)
        self.act('a','retire-presentation',event=finding)
        for _ in range(3):
            later=front()
            self.assertEqual(set(later),set(quiet))
            self.assertEqual(later['items'],quiet['items'])
        read=self.act('a','one-event',event=finding)
        self.assertEqual(read['record'],earlier['record'])
        self.assertEqual(read['history'],earlier['history'])
        self.act('voice','restore-presentation','refused',event=finding)
        self.act('a','restore-presentation',event=finding)
        self.assertEqual(front()['items'][0]['id'],finding)
        self.assertTrue(front()['items'][0]['withdrawn'])
        self.assertEqual(encode(self.s()['findings'][finding]),original)
        dirs=self.read('a',0,'directions')['sections']['directions']
        self.assertEqual([r['kind'] for r in dirs if 'presentation' in r['kind']],
                         ['retire-presentation','restore-presentation'])

    def test_a_premise_can_be_named_before_and_after_it_acquires_dependents(self):
        root=self.fact()
        dormant=self.fact('unproposed')
        self.assertEqual(self.read('a',dormant,'candidateAnchors')['sections']['candidateAnchors'],[])
        dep=self.act('supplier','derive',line='own',text='a derivative',sources=[root],
                      changedFrom=None,until=self.s()['facts'][root]['until'])['statement']
        request=self.offer(self.body(premises=[dep],delay=10000))
        got=self.act('reader','retrieve',statement=dep,kind='reliance')
        self.act('reader','use-record',statement=dep,retrieval=got['retrieval'],shown=digest(got['view']))
        self.act('a','retire-presentation',event=root)
        self.assertNotIn(root,[r['id'] for r in self.act('a','account-front')['items']])
        self.dispute(root)
        current=self.act('a','one-event',event=root)
        self.assertTrue(current['history']['challenges'])
        self.act('reader','use-record','held',statement=dep,retrieval=got['retrieval'],shown=digest(got['view']))
        self.assertTrue(self.act('reader','retrieve',statement=dep,kind='reliance')['view']['challenges'])
        blank=self.read('a',root)['sections']
        self.assertTrue(any(r.get('ask')==request and r['statement']==root for r in blank['dependents']))
        anchors=blank['candidateAnchors']
        self.assertEqual([r['from'] for r in anchors],sorted(r['from'] for r in anchors))
        why=next(r['because'] for r in anchors if r['state']==root)
        self.assertTrue({'contradiction','dependency','reliance'}<=set(why))
        self.assertNotIn(dormant,[r['state'] for r in anchors])
        self.assertTrue(self.read('a',dormant,'statements')['sections']['statements'])

    def test_one_question_reaches_an_older_promise_settled_later_and_both_debts(self):
        old=self.body('old',batch=2,delay=6500)
        a=self.approve(old)
        self.approve(self.body('new',delay=3000))
        before=self.read('a','new-0')
        self.assertEqual(before['openCount'],3)
        self.enter(a,old)
        result=self.read('a','new-0')
        rows=result['sections']['rows']
        self.assertEqual([(r['row'],r['state']) for r in rows],[('old-0','fulfilled'),('new-0','unresolved')])
        self.assertEqual([r['row'] for r in result['sections']['open']],['old-1','new-0'])
        self.assertEqual(result['openCount'],2)
        self.assertTrue(result['sections']['standing'])
        self.assertTrue(all(r['closure'] and r['debt'] for r in result['sections']['open']))
        self.assertEqual(before['openCount'],3)
        self.assertEqual(self.read('a','last','open')['openCount'],2)


class SeparateManifest(Live):
    def configure(self,t):
        t['lines']['own']['uses']=12

    def test_twelve_promises_survive_missing_or_conflicting_delivery_evidence(self):
        batch=self.body('dozen',batch=12,delay=4000)
        a=self.approve(batch)
        self.enter(a,batch,i=3)
        self.act('a','no',line='own')
        view=self.act('a','account',since=0,sections=['rows'],order='forward')
        self.assertEqual(len(view['sections']['rows']),12)
        self.assertEqual(view['openCount'],0)
        self.assertEqual(self.r.audit()['localReplay'],'matched')
        self.damaged=True
        with closing(sqlite3.connect(self.path/'destination.sqlite')) as db,db:
            db.execute("DELETE FROM shelf WHERE id='dozen-3'")
        inv=self.r.outstanding()
        self.assertTrue(verifies(inv,self.r.pins['services'][0],'evidence-inventory'))
        self.assertEqual(inv['body']['visibleCommitments'],12)
        self.assertEqual([r['row'] for r in inv['body']['unresolved']],['dozen-3'])
        self.assertFalse(inv['body']['authority'])
        with self.assertRaises(Unavailable):
            self.inspect()
        with closing(sqlite3.connect(self.path/'destination.sqlite')) as db,db:
            db.execute("UPDATE shelf SET content=(SELECT content FROM shelf WHERE id='dozen-0') WHERE id='dozen-1'")
        self.assertEqual({v['row'] for v in self.r.outstanding()['body']['unresolved']},{'dozen-3','dozen-1'})
        with closing(sqlite3.connect(self.path/'destination.sqlite')) as db,db:
            db.execute("DELETE FROM shelf")
        debt=self.r.outstanding()['body']['unresolved']
        self.assertEqual({v['row'] for v in debt},{x['id'] for x in batch['batch']})
        self.assertTrue(all(v['why'] for v in debt))
        with self.assertRaises(Unavailable):
            self.r.audit()

    def test_no_unregistered_row_or_missing_commitment_copy_can_take_effect(self):
        b=self.body('visible',delay=4000)
        a=self.approve(b)
        self.act('courier','deliver','refused',ask=a,row='unregistered',content=digest(b['batch'][0]))
        self.assertEqual(self.s()['entries'],[])
        self.assertEqual(self.r.audit()['localReplay'],'matched')
        self.damaged=True
        with self.r._connection() as db:
            db.execute("DELETE FROM witness.manifest WHERE id='visible-0'")
        with self.assertRaises(Unavailable):
            self.enter(a,b)
        debt=self.r.outstanding()['body']['unresolved']
        self.assertIn('commitment copy',debt[0]['why'])
        self.assertEqual(debt[0]['row'],'visible-0')
        with self.r._connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM shelf').fetchone()[0],0)
