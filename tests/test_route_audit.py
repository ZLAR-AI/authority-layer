from copy import deepcopy
import secrets

from authority.codec import Invalid, digest, encode, verifies, wall
from authority.record import Entrance
from authority.routing import route_fault
from authority.terms import RISKS, check_terms
from .common import Live, after


class Routing(Live):
    def configure(self,t):
        t['lines']['north'].update(invite='rotate',attention=10)
        t['lines']['north']['order'].reverse()

    def paid(self,b):
        ticket=self.d.keys['requester'].sign('attention',dict(
            book=self.r.book,caller=self.k('requester'),request=digest(b),
            id=secrets.token_hex(16),until=wall()+60000))
        return self.packet('requester','ask',request=b,ticket=ticket)

    def plant(self,b,order,due=None,expected=None):
        packet=self.paid(b)
        result=self.act('a','canary',line='north',ask=digest(packet),request=digest(expected or b),
                        order=[self.k(k) for k in order],due=due or wall()+20000)
        self.assertEqual(result['plants'][digest(packet)],'pending')
        return packet

    def test_announced_ordinary_debits_match_independent_rotation_and_private_receipts(self):
        one=self.body('easy','counter',delay=15000)
        two=self.body('hard','online',units=20,delay=15000)
        first=self.plant(one,'ba')
        second=self.plant(two,'ab')
        self.assertTrue(any('paid intake' in x for x in RISKS))
        self.assertEqual(self.s()['routeLedger'],[])
        key=self.send(first)['ask']
        self.send(first,'refused')
        self.assertEqual(self.offer(one),key)
        bad=deepcopy(second)
        bad['body']['data']['request']['batch'][0]['text']='different'
        self.send(bad,'refused')
        other=self.send(second)['ask']
        self.assertEqual(self.act('db','request-list')['offers'],[key])
        self.assertEqual(self.act('da','request-list')['offers'],[other])
        self.assertEqual(self.s()['pressure']['north']['charged'],3)
        for who,ref,tier in [('da',other,'critical'),('db',key,'everyday')]:
            view=self.act(who,'review-ask',ask=ref)['view']
            self.assertEqual(view['tier'],tier)
            self.assertEqual(view['selection']['criteria']['voice'],'plain')
            self.assertNotIn(b'canary',encode(view))
            self.assertNotIn(b'expectations',encode(view))
        self.assertFalse(self.s()['asks'][key]['votes'])
        self.act('a','no',line='north')
        audit=self.act('a','routing-ledger',line='north')
        self.assertEqual(audit['plants'],{key:'matched',other:'matched'})
        self.assertEqual(audit['deviations'],[])
        self.assertEqual([x['positions'] for x in audit['order']],[[0,1],[1,0]])
        self.assertEqual(audit['presentations'][0]['view'],self.s()['asks'][other]['traces'][0]['view'])
        self.assertNotIn(self.k('b').encode(),encode(audit))
        self.act('requester','routing-ledger','refused',line='north')
        self.assertFalse(self.s()['entries'])

    def test_late_absent_bundled_and_missing_copy_do_not_pass_a_dispatch_check(self):
        due=wall()+2400
        absent=self.plant(self.body('gone','counter',delay=10000),'ba',due)
        late=self.plant(self.body('late','online',delay=10000),'ba',due)
        after(max(0,due+35-wall()))
        self.send(late)
        original=self.body('bundled','counter',delay=10000)
        bundle=deepcopy(original)
        bundle['batch'].append(dict(bundle['batch'][0],id='second'))
        changed=self.plant(bundle,'ab',expected=original)
        self.send(changed)
        wrong=self.plant(self.body('wrong','online',delay=10000),'ab')
        self.send(wrong)
        report=self.act('a','routing-ledger',line='north')
        for packet,reason in [(absent,'missing'),(late,'interval'),(changed,'whole'),(wrong,'order')]:
            self.assertIn(reason,report['findings'][digest(packet)])
        self.assertEqual(len(report['deviations']),4)
        snapshot=self.s()
        class Copy:
            s=snapshot
            t=snapshot['terms']
        plan=self.t['lines']['north']
        row=snapshot['routeLedger'][0]
        self.assertIsNone(route_fault(Copy,plan,row,0))
        card=snapshot['people'][self.k('a')]['placements'][digest(late)]
        for key,value in [('standard',{}),('at',0),('request','different')]:
            original=card[key]
            card[key]=value
            self.assertIn('copy',route_fault(Copy,plan,row,0))
            card[key]=original
        card['standard']['criteria']=dict(card['standard']['criteria'],voice='borrowed')
        self.assertIn('copy',route_fault(Copy,plan,row,0))
        del snapshot['people'][self.k('a')]['placements'][digest(late)]
        self.assertIn('copy',route_fault(Copy,plan,row,0))
        self.assertEqual(self.act('a','routing-ledger',line='north'),dict(report,asOf=self.d.last['at']))

    def test_signed_skip_history_survives_expiry_and_only_declarations_redirect(self):
        self.act('b','defer',until=wall()+50000)
        self.offer(self.body('one','online',delay=12000))
        self.assertFalse(self.act('a','request-list')['offers'])
        until=wall()+2300
        self.act('b','availability',basis='leave',until=until)
        two=self.offer(self.body('two','counter',delay=12000))
        self.assertIn(two,self.act('a','request-list')['offers'])
        self.act('a','availability',basis='unreachable',until=until)
        self.offer(self.body('three','counter',delay=12000))
        self.act('a','availability','refused',basis='slow',until=wall()+10000)
        after(max(0,until+35-wall()))
        self.offer(self.body('four','counter',delay=12000))
        history=self.act('a','routing-ledger',line='north')
        self.assertFalse(history['deviations'])
        self.assertEqual([r['positions'] for r in history['order']],[[0,1],[1],[],[1,0]])
        self.assertEqual([x['basis'] for x in history['order'][2]['skipped']],['leave','unreachable'])
        self.assertEqual(self.act('scheduler','schedule',line='north')['dates'],[])
        self.assertTrue(history['order'][2]['skipped'][0]['source'])
        self.assertNotIn(self.k('b').encode(),encode(history))

    def test_clean_plants_do_not_measure_attention_or_explain_when_an_outside_ask_was_created(self):
        for i,n in enumerate((1,15,1)):
            packet=self.plant(self.body('note'+str(i),'counter',units=n,delay=15000),
                              'ba' if i%2==0 else 'ab')
            self.send(packet)
        self.act('a','availability',basis='unreachable',until=wall()+10000)
        self.offer(self.body('after','online',delay=15000))
        self.act('a','my-task',task='draft')
        view=self.act('a','routing-ledger',line='north')
        self.assertFalse(view['deviations'])
        self.assertEqual(list(view['plants'].values()),['matched']*3)
        self.assertFalse(view['presentations'])
        self.assertEqual(view['order'][-1]['positions'],[0])
        self.assertFalse(self.s()['entries'])

    def test_no_rating_frame_timing_or_fake_skip_in_intake_or_signed_election(self):
        b=self.body('unchanged','counter',delay=12000)
        for key in ('yesRate','refusalRate','questions','responseTime','skip','downtime',
                    'objections','voice','form','hour','bundle','gratitude','relief','exhaustion'):
            self.send(self.paid(dict(b,**{key:1})),'refused')
        self.assertFalse(self.s()['routeLedger'])
        self.assertFalse(self.s()['tickets'])
        self.offer(b)
        reply=self.r.response(self.packet('a','routing-ledger',line='north'))
        signer=self.r.pins['services'][0]
        self.assertTrue(verifies(reply,signer,'caller-reply'))
        self.assertNotIn(b'downtime',encode(reply))
        reply['body']['result']['order'][0]['positions'].reverse()
        self.assertFalse(verifies(reply,signer,'caller-reply'))
        self.assertEqual(self.act('a','routing-ledger',line='north')['order'][0]['positions'],[0,1])
        for change in ({'order':[self.k('a')]},{'skip':'slow'},{'invite':'ratings'},
                       {'order':[self.k('a'),self.k('a')]}):
            t=deepcopy(self.t)
            t['lines']['north'].update(change)
            with self.assertRaises(Invalid):
                check_terms(t)


class Together(Live):
    def configure(self,t):
        t['lines']['north']['invite']='all'
        t['limits'].update(reminder=250,notice=200)

    def test_common_beats_and_private_votes_after_a_pause(self):
        self.act('a','availability',basis='pause',until=wall()+20000)
        b=self.body('together','counter',delay=40000,window=90000)
        a=self.offer(b)
        self.assertFalse(self.act('b','request-list')['offers'])
        self.act('a','availability',basis='available',until=wall()+20000)
        for name in ('a','b'):
            self.assertEqual(self.act(name,'request-list')['offers'],[a])
        self.assertTrue(any('Unanimity' in x for x in RISKS))
        self.assertIn('everyone required',self.act('b','review-ask',ask=a)['view']['unanimity'])
        basis=self.vote(a,b)
        self.act('requester','commit','held',ask=a,basis=basis)
        self.assertTrue(self.act('a','everyone',ask=a)['own'])
        self.assertIsNone(self.act('b','everyone',ask=a)['own'])
        self.act('b','group-reminders','refused',ask=a,targets=['b'])
        self.act('requester','group-reminders','refused',ask=a)
        start=self.s()['asks'][a]['at']
        after(max(0,start+540-wall()))
        notices=self.act('a','group-reminders',ask=a)
        self.assertEqual(notices,self.act('b','group-reminders',ask=a))
        self.assertEqual([r['at']-start for r in notices['reminders']],[250,500])
        self.assertEqual(self.act('a','group-reminders',ask=a),notices)
        self.vote(a,b,'db')
        self.act('requester','commit',ask=a,basis=basis)

    def test_lists_counts_and_complements_stay_private_across_membership_changes(self):
        a=self.offer(self.body('first','counter',delay=10000))
        b=self.body('second','counter',delay=10000)
        ref=self.offer(b)
        self.vote(ref,b)
        self.assertEqual(set(self.t['lines']['north']['order'])-set(self.s()['asks'][ref]['votes']),
                         {self.k('b')})
        for number in range(1,4):
            charge=self.act('a','publish-agreement','refused',ask=ref)
            self.assertEqual(charge['cost'],number)
        self.act('requester','everyone','refused',ask=ref)
        self.act('a','publish-agreement','refused',ask=ref,confirm=self.k('a'))
        self.act('a','publish-agreement','refused',ask=ref,group=[self.k('a'),self.k('b')])
        self.act('a','affects',line='north',person=self.k('c'),evidence='shared note')
        for ask in (a,ref):
            self.act('requester','publish-agreement','refused',ask=ask)
            self.act('requester','publish-agreement','refused',ask=ask,group=['outside'])
            self.assertIsNone(self.act('a','everyone',ask=ask)['matching'])
        self.assertFalse(self.s()['disclosures'])

    def test_scheduler_does_not_inherit_handling_and_a_declared_single_seat_can_be_inferred(self):
        self.act('a','availability',basis='leave',until=wall()+20000)
        dates=self.act('scheduler','schedule',line='own')
        self.assertEqual(len(dates['dates']),1)
        self.assertEqual(self.t['lines']['own']['order'],[self.k('a')])
        self.assertTrue(any('small group' in x for x in RISKS))
        self.assertEqual(len(self.t['lines']['north']['order']),2)
        self.act('a','no',line='own')
        self.assertEqual(self.act('scheduler','schedule',line='own'),dates)
        self.act('scheduler','schedule','refused',line='own',reason='refusal')
        self.act('requester','schedule','refused',line='own',names=True)
        self.act('other','schedule','refused',line='own')
        self.assertEqual(self.act('requester','schedule',line='own')['membership'],'withheld')
        self.act('requester','refusal-use','refused',line='own',purpose='shift roster')
        self.assertNotIn(self.k('a').encode(),encode(dates))

    def test_requester_sees_only_clocked_work_and_no_other_requests_reservation(self):
        one=self.body('unit','desk',delay=8000)
        other=deepcopy(one)
        other['batch'][0]['text']='separate proposal for the same row'
        other['pursuit']=[self.k('other')]
        silent=self.offer(other,'other')
        own=self.approve(one)
        after(275)
        for requester,ref,state in [('other',silent,'under consideration'),('requester',own,'reserved')]:
            result=self.r.response(self.packet(requester,'show-work',ask=ref))['body']
            self.assertEqual(set(result['result']),{'asOf','next','state','dated','notice'})
            self.assertEqual(result['result']['state'],state)
            for name in ('a','da'):
                self.assertNotIn(self.k(name).encode(),encode(result))
            for name in ('votes','reason','seen','decliners','handling','pattern'):
                self.act(requester,'show-work','refused',ask=ref,query=name)
        self.act('requester','show-work','refused',ask=silent)


    def test_the_first_beat_is_not_a_verdict_and_timely_authority_can_still_reserve(self):
        one=self.body('still-live',delay=8500,window=12000)
        ref=self.offer(one)
        quiet=self.offer(self.body('declined','annex',delay=8500,window=12000))
        self.act('c','no',line='east')
        after(275)
        def status(key):
            response=self.r.response(self.packet('requester','show-work',ask=key))
            return response['body']['result']
        for key in (ref,quiet):
            head=status(key)
            self.assertGreater(head['asOf'],self.s()['asks'][key]['at'])
            self.assertEqual(head['state'],'under consideration')
            self.assertIn('Check again at',head['next'])
        basis=self.vote(ref,one)
        self.act('requester','commit',ask=ref,basis=basis)
        after(275)
        self.assertEqual(status(ref)['state'],'reserved')
        self.assertEqual(status(quiet)['state'],'under consideration')
        self.assertFalse(self.s()['entries'])


class Changes(Live):
    def configure(self,t):
        t['limits'].update(invitation=500,quiet=2600)
        t['people'][self.k('a')]['invitations'].update(kind='material',keys=[self.k('agent')],maximum=2)

    def notices(self):
        return [x for x in self.act('a','account',since=0,sections=['notices'],order='forward')
                ['sections']['notices'] if x['kind']=='a changed fact']

    def test_changed_statement_must_revise_the_stopped_work_once_on_the_chosen_rhythm(self):
        old=self.fact('The page is incomplete.')
        unrelated=self.fact('Another page is incomplete.')
        ask=self.offer(self.body('first',premises=[old],delay=12000))
        no=self.act('a','no',line='own')['act']
        after(30)
        outside=self.fact('Another page is complete.',prior=unrelated)
        real=self.fact('The page is complete.',prior=old)
        copy=self.fact('The page  is complete.',prior=old)
        for actor,ref,price in [('agent',outside,1),('requester',real,2),('other',real,3)]:
            self.assertEqual(self.act(actor,'invite-again',line='own',fact=ref)['price'],price)
        self.assertFalse(any(x['scheduled'] for x in self.s()['invites']['own']))
        for prop in ('gratitude','relief','exhaustion'):
            self.act('agent','invite-again','refused',line='own',fact=real,timing=prop)
        self.act('agent','invite-again',line='own',fact=real)
        state=self.s()
        scheduled=state['invites']['own'][-1]['scheduled'][self.k('a')]
        self.assertEqual(scheduled['state'],'waiting')
        self.assertEqual((scheduled['due']-state['activation']['at'])%500,0)
        self.assertEqual(state['asks'][ask]['closedBy'],no)
        self.assertTrue(all(x=='concluded by refusal' for x in state['asks'][ask]['agents'].values()))
        after(max(0,scheduled['due']+40-wall()))
        notice,=self.notices()
        self.assertEqual((notice['fact'],notice['prior'],notice['stop']),(real,old,no))
        self.assertFalse(notice['ask'] or notice['authority'])
        self.assertGreaterEqual(notice['at'],scheduled['due'])
        after(550)
        self.act('agent','invite-again',line='own',fact=real)
        self.act('agent','invite-again',line='own',fact=copy)
        self.assertFalse(any(x['scheduled'] for x in self.s()['invites']['own'][-2:]))
        self.assertEqual(self.notices(),[notice])
        self.assertEqual(self.act('a','protective-copy',line='own')['latest'],no)
        pattern=self.act('a','account',since=0,sections=['motion','pressure'],order='forward')['sections']
        self.assertEqual(pattern['pressure']['own'],6)
        self.assertEqual([x['price'] for x in pattern['motion'] if x['event']=='attempt after a no'],
                         list(range(1,7)))
        self.assertFalse(self.s()['manifest'])

    def test_second_recovery_after_a_refusal_uses_the_same_signed_steps(self):
        def recover(dev,epoch):
            packets=[]
            def action(who,op,**data):
                packets.append((who,op,sorted(data)))
                return self.act(who,op,**data)
            action('a','report-loss')
            data=dict(new=self.k(dev),proof=self.device_proof('a',dev,epoch),epoch=epoch)
            step=action('a','stage-recovery',**data)['step']
            after(max(0,step['earliest']+10-wall()))
            confirmation=self.d.guard('a','recover',step['occasion'],data)
            outcome=action('a','recover',**data)
            self.assertEqual(outcome['epoch'],epoch+1)
            return dict(steps=packets,confirmation=confirmation,
                        words=step['confirmation'],tier=step['tier'],fields=sorted(outcome))
        control=recover('fresh',2)
        after(max(0,self.s()['people'][self.k('a')]['returnAt']+self.t['limits']['quiet']+50-wall()))
        a=self.offer(self.body(delay=15000))
        self.act('fresh','review-ask',ask=a)
        stop=self.act('fresh','no',line='own')['act']
        self.assertEqual(self.act('a','protective-copy',line='own')['latest'],stop)
        self.assertEqual(recover('fresh2',4),control)
        self.assertEqual(self.act('fresh2','protective-copy',line='own')['latest'],stop)
        self.assertEqual(self.s()['asks'][a]['state'],'closed')

    def test_restoration_quiet_blocks_direct_review_and_a_retracted_change_is_not_shown(self):
        old=self.fact()
        self.offer(self.body(premises=[old],delay=14000))
        self.act('a','stop',line='own')
        after(30)
        change=self.fact('It has a new cover.',prior=old)
        self.act('a','report-loss')
        self.act('a','stage-recovery','refused',new=self.k('fresh'),epoch=2,
                 proof=self.device_proof(),ask='question')
        self.replacement()
        ref=self.offer(self.body('new','counter',delay=14000))
        self.act('agent','invite-again',line='own',fact=change)
        self.assertFalse(self.act('fresh','request-list')['offers'])
        self.act('fresh','review-ask','held',ask=ref)
        self.act('supplier','retract',statement=change)
        state=self.s()
        end=max(state['people'][self.k('a')]['returnAt']+2600,
                state['invites']['own'][0]['scheduled'][self.k('a')]['due'])
        after(max(0,end+40-wall()))
        self.assertEqual(self.act('fresh','request-list')['offers'],[ref])
        selected=self.act('fresh','review-ask',ask=ref)['view']['selection']
        self.assertEqual(selected['criteria'],self.t['people'][self.k('a')]['presentation'])
        self.assertFalse(self.notices())
        self.assertEqual(self.s()['invites']['own'][0]['scheduled'][self.k('a')]['state'],'withdrawn')
        self.assertTrue(self.s()['no']['own'])


class Scheduled(Live):
    def configure(self,t):
        person=t['people'][self.k('a')]
        person['handling']['slots']=[dict(start=wall()+25000,end=wall()+90000)]
        person['batching']='scheduled'
        person['presentation']['when']='chosen slot'

    def test_personal_window_holds_the_first_offer_without_reassigning_it(self):
        a=self.offer(self.body('window','counter',delay=45000,window=105000))
        self.assertFalse(self.act('a','request-list')['offers'])
        self.assertFalse(self.act('b','request-list')['offers'])
        self.act('a','review-ask','held',ask=a)
        slots=self.t['people'][self.k('a')]['handling']['slots']
        after(max(0,slots[0]['start']+40-wall()))
        self.assertEqual(self.act('a','request-list')['offers'],[a])
        review=self.act('a','review-ask',ask=a)
        self.assertEqual(review['view']['selection']['hours'],digest(slots))
        history=self.act('a','routing-ledger',line='north')
        self.assertEqual(history['presentations'][0]['view'],digest(review['view']))
        self.assertFalse(history['deviations'])


class Waits(Live):
    def pause(self,ask,who='stranger'):
        secret=secrets.token_urlsafe(32)
        self.act('a','wait-channel',ask=ask,secretHash=digest(secret))
        return self.act(who,'wait',ask=ask,secret=secret)

    def test_silent_and_repeated_wait_keep_the_same_recall_terms_and_no_faster_entry(self):
        body=self.body('quiet',delay=14000)
        a=self.approve(body)
        before=self.s()
        pledge=before['manifest']['quiet-0']
        first=self.pause(a)
        self.enter(a,body,atEntry=False,want='held')
        self.assertIn('waiting',self.d.last['reason'])
        second=self.pause(a,'courier')
        self.assertEqual(first['until'],second['until'])
        self.assertEqual(second['until'],pledge['recall']['budgetedSignBy'])
        self.act('a','proceed','refused',ask=a,wait=first['wait'])
        self.assertEqual(self.s()['manifest']['quiet-0'],pledge)
        self.assertEqual(self.s()['pressure'],before['pressure'])
        self.assertEqual(self.s()['routing'],before['routing'])
        self.assertEqual(self.s()['asks'][a]['votes'],before['asks'][a]['votes'])
        landed=self.enter(a,body)
        self.assertGreaterEqual(landed['effect'],body['batch'][0]['earliest'])
        self.assertFalse(self.s()['asks'][a]['pauses'])
        notes=self.act('a','account',since=0,sections=['notices'],order='forward')['sections']['notices']
        self.assertEqual([n['wait'] for n in notes if n['kind']=='wait received'],
                         [first['wait'],second['wait']])
        self.assertTrue(any(n['kind']=='wait concluded' for n in notes))
        self.act('a','proceed','refused',ask=a,wait=second['wait'])
        for purpose in ('reluctance','pricing','presentation'):
            self.act('requester','refusal-use','refused',line='own',purpose=purpose)

    def test_wait_converts_only_by_this_person_and_proceed_preserves_the_original_yes(self):
        b=self.body(delay=18000)
        a=self.approve(b)
        yes=self.s()['asks'][a]['votes'][self.k('a')]['act']
        self.act('stranger','wait','refused',ask=a,secret=secrets.token_urlsafe(32))
        self.assertFalse(self.s()['asks'][a]['pauses'])
        first=self.pause(a)
        self.act('b','proceed','refused',ask=a,wait=first['wait'])
        self.assertFalse(self.act('a','proceed',ask=a,wait=first['wait'])['extended'])
        self.enter(a,b,want='held',atEntry=False)
        self.assertEqual(self.enter(a,b)['authorizedBy'],[yes])
        trace=self.s()['asks'][a]['traces']
        self.assertEqual([x['kind'] for x in trace if 'wait' in x or x['kind']=='wait'],
                         ['wait','signed proceed'])

    def test_unsigned_relay_receipt_hides_attribution_and_withdrawal_closes_motion(self):
        b=self.body(delay=12000)
        a=self.approve(b)
        secret=secrets.token_urlsafe(32)
        self.act('a','wait-channel',ask=a,secretHash=digest(secret))
        receipts=[]
        for code in (secrets.token_urlsafe(32),secret,secret):
            reply=self.r.response(self.packet('stranger','wait',ask=a,secret=code))['body']
            receipts.append((reply['status'],reply['reason'],reply['result']))
            self.assertNotIn(self.k('a').encode(),encode(reply))
        self.assertEqual(receipts,[('received','relay receipt only',{'permission':False})]*3)
        wait=self.s()['asks'][a]['pauses'][self.k('a')]['id']
        self.act('a','release',ask=a,row='act1-0')
        self.act('a','proceed','refused',ask=a,wait=wait)
        self.enter(a,b,want='refused',atEntry=False)
        self.assertEqual([x['kind'] for x in self.s()['entries']],['released'])

    def test_received_stop_still_wins_after_the_unsigned_horizon(self):
        b=self.body(delay=11000)
        a=self.approve(b)
        wait=self.pause(a)
        after(max(0,wait['until']+90-wall()))
        stop=self.packet('da','stop',line='own')
        Entrance(self.path).leave(stop)
        self.enter(a,b,want='refused')
        self.assertEqual(self.r.receipt(digest(stop))['body']['result']['demand'],'retired')
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released'])
