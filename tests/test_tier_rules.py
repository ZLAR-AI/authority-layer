from copy import deepcopy
import shutil

from authority.codec import Invalid, Unavailable, digest, parse, private_read, wall
from authority.enrollment import exercise, review_material
from authority.protection import holds_for
from authority.record import Register, Entrance, ALIASES
from authority.terms import check_terms
from .common import Live, after


class SignedPattern(Live):
    def configure(self,t):
        tiers=t['lines']['north']['tiers']
        tiers['serious']['from']=20
        tiers['critical']['from']=200

    def test_hundred_distinct_personal_requests_cross_both_edges_and_retire_light_votes(self):
        first=self.body('part1','counter',delay=160000,window=220000)
        old=self.offer(first,'da')
        basis=self.vote(old,first)
        self.vote(old,first,'db')
        self.assertEqual({v['tier'] for v in self.s()['asks'][old]['votes'].values()},{'everyday'})
        self.assertEqual(self.offer({**first,'path':'online'},'db'),old)
        for i in range(2,101):
            who,path=('da','counter') if i%2 else ('db','online')
            body=self.body('part'+str(i),path,delay=4500 if i==100 else 160000,window=220000)
            last=self.offer(body,who)
            if i in (9,10,99,100):
                level='everyday' if i<10 else 'serious' if i<100 else 'critical'
                self.assertEqual(self.s()['controls']['north']['floor'],level)
                view=self.act('da','review-ask',ask=last)['view']
                self.assertEqual(view['tier'],level)
                self.assertEqual(view['secondRequired'],i==100)
                self.assertEqual(len(view['results']),1 if i<10 else 2 if i<100 else 3)
            if i==10:
                self.act('da','commit','held',ask=old,basis=basis)
                self.assertEqual(self.d.last['reason'],'new review required')
        self.act('da','commit','held',ask=old,basis=basis)
        self.assertEqual(self.d.last['reason'],'new review required')
        state=self.s()
        self.assertEqual(len(state['asks']),100)
        self.assertEqual(len(state['echoes']),1)
        self.assertEqual(state['pressure']['north']['charged'],0)
        self.assertFalse(state['manifest'])
        self.vote(last,body)
        fresh=self.vote(last,body,'db')
        after(65)
        self.act('db','commit',ask=last,basis=fresh)
        entry=self.enter(last,body)
        self.assertEqual(len(entry['authorizedBy']),2)
        self.assertEqual([r['id'] for r in self.s()['entries']],['part100-0'])
        self.assertEqual(self.s()['exposure']['north']['used'],1)

    def test_parked_replacement_cannot_erase_personal_pattern_holds_or_refusal(self):
        self.offer(self.body('high','online',units=100,delay=25000),'da')
        h=self.act('da','raise-failure',line='north',evidence='missing item')['hold']
        self.act('db','no',line='north')
        original=self.s()
        lighter=deepcopy(self.t)
        line=lighter['lines']['north']
        line['holders']=line['order']=[self.k('a')]
        line['bound'].pop(self.k('b'))
        for reserve in lighter['reserves'].values():
            reserve['protect'].pop(self.k('b'))
        line['tiers']['critical']['from']=1000
        self.act('prior','propose-setup','parked',terms=lighter,declaration=self.r.declare(lighter))
        current=self.s()
        for key in ('activation','terms','failures','no','controls'):
            self.assertEqual(current[key],original[key])
        self.assertEqual(current['controls']['north']['floor'],'critical')
        self.assertIn(self.k('b'),current['no']['north'])
        self.assertIn((h,self.k('b')),holds_for(current,'north'))
        self.act('a','affects',line='north',person=self.k('c'),evidence='new stake')
        self.assertIn(self.k('b'),self.s()['no']['north'])
        self.assertNotIn((h,self.k('c')),holds_for(self.s(),'north'))
        h2=self.act('dc','raise-failure',line='north',evidence='later gap')['hold']
        self.assertEqual(set(holds_for(self.s(),'north')),
                         {(h,self.k(n)) for n in 'ab'}|{(h2,self.k(n)) for n in 'abc'})
        closed=self.offer(self.body('after','counter',delay=8000))
        self.assertEqual(self.s()['asks'][closed]['state'],'closed')
        self.assertFalse(self.s()['manifest'])


class Magnitude(Live):
    def configure(self,t):
        for name in ('own','east'):
            line=t['lines'][name]
            line.update(capacity=1000000,bound={line['holders'][0]:1000000})
        pin=t['lines']['east']
        pin.update(mode='private-pin',beneficiaries=[self.k('c')])
        pin['tiers']['serious']['from']=1000001
        pin['tiers']['critical']['from']=1000002

    def test_one_million_units_is_one_local_item_under_each_chosen_schedule(self):
        for line,name,path,tier in [('own','a','desk','critical'),('east','c','annex','everyday')]:
            preview=exercise(self.t,self.k(name),line,1000000,5000,True)
            self.assertEqual((preview['allowedByTheseFigures'],preview['tier']),(True,tier))
            self.assertFalse(exercise(self.t,self.k(name),line,1000001,5000,True)['allowedByTheseFigures'])
            self.offer(self.body('too-big-'+line,path,units=1000001,delay=5000),want='refused')
            b=self.body('large-'+line,path,units=1000000,delay=1600)
            if line=='east':
                b['batch'][0]['recipient']=self.k(name)
            key=self.approve(b,by=('d'+name,))
            row=self.s()['asks'][key]
            self.assertEqual(row['votes'][self.k(name)]['tier'],tier)
            self.assertEqual(bool(row['reviewer']),tier=='critical')
            self.assertEqual(self.enter(key,b)['authorizedBy'],[row['votes'][self.k(name)]['act']])
            self.assertEqual(self.s()['exposure'][line]['used'],1000000)
        self.assertEqual([r['units'] for r in self.s()['entries']],[1000000,1000000])
        self.act('c','no',line='east')
        self.assertEqual(self.s()['notes']['large-east-0']['state'],'undone')
        self.assertEqual(self.act('recipient','read-shelf',row='large-own-0')['content'],
                         'a private page large-own 0')

    def test_personal_thresholds_bind_whole_batch_and_the_receiver_limits_row_count(self):
        self.offer(self.body(batch=33,delay=5000),want='refused')
        for n,tier,depth in [(1,'everyday',1),(9,'everyday',1),(10,'serious',2),
                             (29,'serious',2),(30,'critical',3),(32,'critical',3)]:
            b=self.body('count'+str(n),batch=n,delay=15000)
            ask=self.offer(b)
            v=self.act('a','review-ask',ask=ask)['view']
            self.assertEqual((v['tier'],v['persons'],len(v['results'])),(tier,1,depth))
            self.assertEqual({row['allUnits'] for row in v['results']},{n})
            self.assertEqual(v['tierCost'],dict(exercises=depth,second=tier=='critical',
                             localStores=3,separateInstrument=True,costToPerson=0))
        self.assertFalse(self.s()['manifest'])
        self.assertEqual(self.s()['controls']['own']['floor'],'everyday')


class TenSeats(Live):
    def configure(self,t):
        self.expand_north(t,8)

    def test_ten_affected_seats_raise_three_units_to_critical_and_every_signature_counts(self):
        one=exercise(self.t,self.k('a'),'own',3,6000,True)
        self.assertEqual(one['tier'],'everyday')
        b=self.body('ten','counter',units=3,delay=30000)
        a=self.offer(b)
        view=self.act('da','review-ask',ask=a)['view']
        self.assertEqual((view['tier'],view['persons'],view['yourValuation']),('critical',10,'everyday'))
        for key in self.t['lines']['north']['holders'][:-1]:
            basis=self.vote(a,b,'d'+self.d.lookup[key])
        self.act('requester','commit','held',ask=a,basis=basis)
        self.assertEqual(self.d.last['reason'],'each affected signature required')
        self.assertFalse(self.s()['manifest'])
        self.vote(a,b,'dseat7')
        after(65)
        self.act('requester','commit',ask=a,basis=basis)
        self.assertEqual(set(self.s()['manifest']['ten-0']['yeses']),set(self.t['lines']['north']['holders']))
        self.act('dseat7','no',line='north')
        self.assertEqual([r['kind'] for r in self.s()['entries']],['released'])


class Election(Live):
    active=False

    def test_each_holder_sees_silence_separate_elections_and_tier_terms_before_choice(self):
        for who in 'ab':
            for mode in ('death','incapacity'):
                for field in ('hold','proof','voices','count','clear'):
                    t=deepcopy(self.t)
                    del t['people'][self.k(who)][mode][field]
                    with self.assertRaises(Invalid):
                        self.r.declare(t)
        for change in (dict(fee=0),dict(trials=1),{'from':9}):
            t=deepcopy(self.t)
            t['lines']['north']['tiers']['critical'].update(change)
            with self.assertRaises(Invalid):
                check_terms(t)
        p=self.d.setup_offer()
        self.d.accept(p)
        for who in 'abc':
            personal=review_material(self.t,self.k(who))
            self.assertEqual(personal['terms']['authorityChange']['tier'],'critical')
            self.assertIn('No charge',personal['terms']['authorityChange']['price'])
            self.assertIn('indefinitely',personal['difficultCases'][0]['result'])
            for mode in ('death','incapacity'):
                self.assertTrue(any('proof of '+mode in x['if'] for x in personal['difficultCases']))
            for field in ('terms','difficultCases'):
                changed=deepcopy(personal)
                if field=='terms':
                    changed['terms']['authorityChange']['tier']='everyday'
                else:
                    changed['difficultCases'].pop(0)
                self.act(who,'start-setup','refused',proposal=p,material=digest(changed))
            self.assertEqual(self.s()['plan']['start'],{})
        self.act('prior','activate','held',proposal=p)
        self.act('a','cancel-setup',proposal=p)
        self.assertFalse(self.s()['terms'])


class Irreversible(Live):
    def configure(self,t):
        t['lines']['own']['impact']['disclosure']='critical'
        t['people'][self.k('b')]['valuation']['north']='critical'

    def test_one_affected_person_critical_impact_survives_decline_and_missing_store(self):
        b=self.body('tiny',delay=2700)
        a=self.offer(b)
        review=self.act('da','review-ask',ask=a)
        v=review['view']
        self.assertEqual((v['tier'],v['persons'],v['yourValuation']),('critical',1,'everyday'))
        self.assertEqual(v['tierCost']['costToPerson'],0)
        self.assertTrue(v['secondRequired'])
        self.assertFalse(self.act('da','review-only',ask=a,review=review['review'],
                                  shown=digest(v))['permission'])
        self.assertFalse(self.s()['asks'][a]['votes'])
        fresh=self.vote(a,b)
        after(65)
        self.act('requester','commit','refused',ask=a,basis=fresh,tier='everyday')
        packet=self.packet('requester','commit',ask=a,basis=fresh)
        damaged=self.path.parent/'missing'
        shutil.copytree(self.path,damaged)
        (damaged/'witness.sqlite').rename(damaged/'missing-witness')
        with self.assertRaises((OSError,Unavailable)):
            Register(damaged,self.d.pw).submit(packet)
        (damaged/'missing-witness').rename(damaged/'witness.sqlite')
        restored=Register(damaged,self.d.pw)
        self.assertIsNone(restored.receipt(digest(packet)))
        self.assertEqual(restored.audit()['promised'],0)
        self.send(packet)
        self.assertEqual(self.enter(a,b)['row'],'tiny-0')
        self.assertEqual(self.s()['entries'][0]['units'],1)

    def test_other_holders_personal_minimum_covers_both_entrances(self):
        for path in ('online','counter'):
            a=self.offer(self.body(path,path,delay=20000))
            for key,value in (('a','everyday'),('b','critical')):
                view=self.act(key,'review-ask',ask=a)['view']
                self.assertEqual((view['tier'],view['yourValuation']),('critical',value))
                self.assertEqual((view['tierCost']['exercises'],view['secondRequired']),(3,True))
        self.assertFalse(self.s()['manifest'])
        lighter=deepcopy(self.t)
        lighter['people'][self.k('b')]['valuation']['north']='everyday'
        self.act('prior','propose-setup','parked',terms=lighter,declaration=self.r.declare(lighter))
        self.assertEqual(self.d.last['reason'],'u-048')
        self.assertEqual(self.act('da','review-ask',ask=a)['view']['tier'],'critical')


class Holds(Live):
    def test_even_after_both_clear_each_must_approve_the_same_work_again(self):
        b=self.body('twice','online',delay=2750)
        ask=self.offer(b)
        old=self.vote(ask,b)
        self.vote(ask,b,'db')
        earlier=self.s()['asks'][ask]['votes']
        failure=self.act('da','raise-failure',line='north',evidence='unknown time')['hold']
        self.assertTrue(self.reconsider(hold=failure)['otherHoldsRemain'])
        self.act('requester','commit','held',ask=ask,basis=old)
        self.assertEqual(self.d.last['reason'],'refusal or hold')
        self.assertFalse(self.reconsider('db','b',hold=failure)['otherHoldsRemain'])
        self.act('requester','commit','held',ask=ask,basis=old)
        self.assertFalse(self.s()['asks'][ask]['votes'])
        fresh=self.vote(ask,b,'db')
        self.assertNotEqual(old,fresh)
        self.act('requester','commit','held',ask=ask,basis=fresh)
        self.vote(ask,b)
        self.act('requester','commit','refused',ask=ask,basis=old)
        self.act('requester','commit',ask=ask,basis=fresh)
        entered=self.enter(ask,b)
        self.assertEqual(self.s()['entries'][0]['kind'],'fulfilled')
        self.assertEqual({r['tier'] for r in earlier.values()},{'everyday'})
        self.assertTrue(set(entered['authorizedBy']).isdisjoint(r['act'] for r in earlier.values()))
        self.assertEqual(len(entered['authorizedBy']),2)

    def test_return_at_the_entrance_retires_confirmed_successor_before_clearing(self):
        h=self.act('da','raise-failure',line='north',evidence='first report')['hold']
        f=self.answer(self.case(mode='death'),evidence='a disputed record')
        self.apply(f)
        self.act('nextHouse','describe-clear','refused',hold=h,person=self.k('b'))
        waiting=self.reconsider('nextHouse','a',hold=h,end=False)
        after(55)
        self.d.guard('nextHouse','clear',waiting,dict(stage=waiting))
        pending=self.packet('nextHouse','clear',stage=waiting)
        epoch=self.s()['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        self.assertEqual(self.s()['ceremonies'][waiting]['state'],'confirmed')
        returning=self.packet('a','own-return',opening=opening)
        Entrance(self.path).leave(returning)
        self.send(pending,'refused')
        result=self.r.receipt(digest(returning))['body']
        self.assertEqual(result['status'],'ok')
        self.assertLess(result['seq'],self.d.last['seq'])
        self.assertEqual(result['result']['account']['succession'][0]['attestedBy'],[self.k('voice')])
        s=self.s()
        self.assertEqual(s['staged'][waiting]['status'],'retired')
        self.assertEqual(s['findings'][f['finding']]['history'][0]['evidence'],'a disputed record')
        self.assertFalse(s['clearings'])
        self.assertEqual(set(holds_for(s,'north')),{(h,self.k(x)) for x in 'ab'})
        self.apply(f,want='refused')
        self.act('nextHouse','describe-clear','refused',hold=h,person=self.k('a'))
        self.assertTrue(self.reconsider('fresh','a',hold=h)['otherHoldsRemain'])

    def test_complete_older_copy_loses_attestation_clearing_and_read_but_a_newer_mark_stops_it(self):
        h=self.act('a','raise-failure',line='north',evidence='first report')['hold']
        copy=self.path.parent/'earlier'
        shutil.copytree(self.path,copy)
        case=self.case(mode='death')
        packet=self.packet('voice','check-answer',**self.reply_data(case))
        f=self.send(packet)
        self.apply(f)
        clear=self.reconsider('nextHouse','a',hold=h)
        self.assertEqual(holds_for(self.s(),'north'),[(h,self.k('b'))])
        query=dict(hold=h,person=self.k('a'),state=clear['state'],pair=[0,2])
        self.act('nextHouse','read-statement','refused',**query)
        read=self.packet('reader','read-statement',**query)
        self.assertEqual(self.send(read)['statement']['key'],self.k('nextHouse'))
        after_read=parse(private_read(self.path/'retained'))
        earlier=Register(copy,self.d.pw)
        self.assertFalse(earlier.compare(after_read))
        self.assertEqual(earlier.audit()['localReplay'],'matched')
        self.assertIsNone(earlier.receipt(digest(packet)))
        self.assertIsNone(earlier.receipt(digest(read)))
        with earlier._connection() as db:
            s=earlier._latest(db)[0]
            self.assertFalse(s['findings'] or s['clearings'] or s['spentQueries'])
            self.assertEqual(len(holds_for(s,'north')),2)
        shutil.copyfile(self.path/'retained',copy/'retained')
        with self.assertRaises(Unavailable):
            Register(copy,self.d.pw).audit()
        self.send(read,'refused')
        self.assertEqual(self.s()['findings'][f['finding']]['by'],[self.k('voice')])


class SeparateElections(Live):
    def configure(self,t):
        for name,mode in [('a','death'),('b','incapacity')]:
            choices=t['people'][self.k(name)]
            for event in ('incapacity','death'):
                choices[event].update(hold='end' if event==mode else 'stand',clear=False)
        t['people'][self.k('a')]['incapacity'].update(
            voices=[self.k('voice3')],proof='the individually named local finding')
        t['people'][self.k('c')]['incapacity']['count']=2

    def test_personal_end_is_reversible_on_return_but_the_other_signed_clear_stands(self):
        b=self.body('pending','counter',delay=25000)
        ask=self.offer(b)
        old=self.vote(ask,b)
        self.vote(ask,b,'db')
        h=self.act('a','raise-failure',line='north',evidence='unverified item')['hold']
        actual=self.reconsider('db','b',hold=h)
        f=self.answer(self.case(mode='death'))
        self.assertEqual(holds_for(self.s(),'north'),[(h,self.k('a'))])
        self.apply(f)
        state=self.s()
        self.assertFalse(holds_for(state,'north'))
        transition=state['consequences'][f['consequence']]['act']
        self.assertEqual(state['failures'][h]['decisions'],
                         {self.k('a'):transition,self.k('b'):actual['state']})
        self.assertEqual(list(state['clearings']),[actual['state']])
        self.act('nextHouse','describe-clear','refused',hold=h,person=self.k('a'))
        self.act('requester','commit','held',ask=ask,basis=old)
        epoch=state['people'][self.k('a')]['epoch']
        opening=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),
                         proof=self.device_proof(epoch=epoch))['opening']
        account=self.returning('a',opening)['account']
        self.assertEqual(account['restoredHolds'],[dict(hold=h,transition=transition,basis=f['consequence'])])
        self.assertEqual(holds_for(self.s(),'north'),[(h,self.k('a'))])
        self.assertEqual(self.s()['failures'][h]['decisions'],{self.k('b'):actual['state']})
        self.act('requester','commit','held',ask=ask,basis=old)
        self.assertEqual(self.d.last['reason'],'refusal or hold')
        self.assertFalse(self.reconsider('fresh','a',hold=h)['otherHoldsRemain'])
        self.assertFalse(self.s()['asks'][ask]['votes'])
        self.act('requester','commit','held',ask=ask,basis=old)
        self.assertFalse(self.s()['manifest'])

    def test_chosen_single_finding_and_independent_hold_terms_on_the_same_failure(self):
        h=self.act('a','raise-failure',line='north',evidence='unverified item')['hold']
        first=self.case()
        second=self.case('b')
        for name in ['voice','voice2']:
            self.outsider_answer(first,name)
            self.assertEqual(self.d.last['reason'],'no standing')
        self.answer(first,'voice3',proof=second['basis'],want='held')
        self.answer(first,'voice3',mode='death',want='held')
        self.answer(first,'voice3',inquiry=second['inquiry'],want='refused')
        self.assertFalse(self.s()['findings'])
        f=self.answer(first,'voice3')
        self.apply(f,'voice3')
        self.assertEqual(self.s()['findings'][f['finding']]['by'],[self.k('voice3')])
        self.assertEqual(len(holds_for(self.s(),'north')),2)
        self.act('nextCare','describe-clear','refused',hold=h,person=self.k('a'))
        self.apply(self.answer(second))
        self.assertEqual(holds_for(self.s(),'north'),[(h,self.k('a'))])
        self.assertFalse(self.s()['clearings'])
        self.assertEqual(self.s()['people'][self.k('b')]['absent'],'incapacity')

    def test_enrolled_standing_hold_survives_death_and_neither_successor_can_clear(self):
        h=self.act('da','raise-failure',line='north',evidence='gap')['hold']
        self.apply(self.answer(self.case('b','death')))
        self.assertEqual(set(holds_for(self.s(),'north')),{(h,self.k(x)) for x in 'ab'})
        for actor in ('nextCare','nextHouse'):
            self.act(actor,'describe-clear','refused',hold=h,person=self.k('b'))
        self.reconsider(hold=h)
        self.assertEqual(holds_for(self.s(),'north'),[(h,self.k('b'))])

    def test_two_nominal_voices_cannot_supply_the_missing_second_source(self):
        h=self.act('dc','raise-failure',line='east',evidence='gap')['hold']
        check=self.case('c')
        for actor in ('voice','voice','voice2'):
            result=self.answer(check,actor,want='held')
            self.assertEqual((result['weight'],result['waiting']),(1,True))
            self.assertEqual(self.d.last['reason'],'one corroboration source')
        s=self.s()
        self.assertEqual(set(s['cases'][check['check']]['good']),{self.k('voice'),self.k('voice2')})
        self.assertFalse(s['findings'])
        self.assertFalse(s['people'][self.k('c')]['absent'])
        self.assertEqual(holds_for(s,'east'),[(h,self.k('c'))])
        self.act('nextCare','describe-clear','refused',hold=h,person=self.k('c'))


class Custody(Live):
    def test_four_clearings_and_four_named_reads_leave_distinct_pieces_in_each_store(self):
        tokens={}
        for i in range(4):
            h=self.act('a','raise-failure',line='own',evidence='separate gap '+str(i))['hold']
            item=self.reconsider(hold=h)
            tokens[digest(['clear',h,self.k('a'),item['state']])]=item['statement']
            query=self.packet('reader','read-statement',hold=h,person=self.k('a'),state=item['state'],
                              pair=[i%3,(i+1)%3])
            self.assertEqual(self.send(query)['statement'],item['statement'])
            tokens[digest(['read',digest(query)])]=self.s()['spentQueries'][-1]
        self.assertEqual(len(tokens),8)
        fragments=set()
        with self.r._connection() as db:
            for alias in ALIASES:
                rows=dict(db.execute('SELECT token,part FROM '+alias+'.pieces'))
                self.assertEqual(set(rows),set(tokens))
                fragments.update(rows.values())
            for token,expected in tokens.items():
                self.assertEqual(self.r._read_split(db,token,[2,0]),expected)
        self.assertEqual(len(fragments),24)
        self.assertFalse(self.s()['entries'])


class Silence(Live):
    def configure(self,t):
        t['limits'].update(batch=820,review=1650)

    def test_unanswered_hold_outlives_review_and_two_confirmation_intervals(self):
        h=self.act('a','raise-failure',line='north',evidence='first report')['hold']
        self.assertTrue(self.reconsider(hold=h)['otherHoldsRemain'])
        review=self.act('db','describe-clear',person=self.k('b'),hold=h)
        now=self.d.last['at']
        after(max(0,now+max(2*self.t['limits']['batch'],self.t['limits']['review'])+60-wall()))
        self.act('db','stage-clear','held',review=review['review'],shown=digest(review['shown']))
        self.assertEqual(self.d.last['reason'],'review lapsed')
        self.assertEqual(holds_for(self.s(),'north'),[(h,self.k('b'))])
        for path in ('online','counter'):
            b=self.body('still-'+path,path,delay=9000)
            ask=self.offer(b)
            self.vote(ask,b,want='held')
            self.assertEqual(self.d.last['reason'],'held')
        self.assertFalse(self.s()['manifest'])

    def test_older_witness_prevents_new_stake_and_cannot_displace_earlier_holds(self):
        copy=self.path.parent/'prior'
        shutil.copytree(self.path,copy)
        h=self.act('da','raise-failure',line='north',evidence='gap')['hold']
        pkt=self.packet('a','affects',line='north',person=self.k('c'),evidence='new contact')
        damage=self.path.parent/'one-stale-copy'
        shutil.copytree(self.path,damage)
        shutil.copyfile(copy/'witness.sqlite',damage/'witness.sqlite')
        with self.assertRaises(Unavailable):
            Register(damage,self.d.pw).submit(pkt)
        shutil.copyfile(self.path/'witness.sqlite',damage/'witness.sqlite')
        other=Register(damage,self.d.pw)
        self.assertIsNone(other.receipt(digest(pkt)))
        self.assertEqual(other.audit()['localReplay'],'matched')
        with other._connection() as db:
            state=other._latest(db)[0]
            self.assertFalse(state['controls']['north']['extra'])
            self.assertEqual(set(holds_for(state,'north')),{(h,self.k(x)) for x in 'ab'})
        self.send(pkt)
        self.assertEqual(self.s()['controls']['north']['extra'],[self.k('c')])
        self.assertEqual(set(holds_for(self.s(),'north')),{(h,self.k(x)) for x in 'ab'})


class AtEntry(Live):
    def test_serious_entry_names_the_vote_and_committed_history_rejects_stale_light_work(self):
        tiny=self.body('pending',delay=20000)
        old=self.offer(tiny)
        low=self.vote(old,tiny)
        serious=self.body('ten',units=10,delay=1800)
        ask=self.offer(serious)
        review=self.act('a','review-ask',ask=ask)['view']
        self.assertEqual((review['tier'],len(review['results'])),('serious',2))
        self.assertEqual(review['tierCost'],dict(exercises=2,second=False,localStores=3,
                         separateInstrument=True,costToPerson=0))
        self.assertEqual(self.s()['asks'][old]['votes'][self.k('a')]['tier'],'everyday')
        basis=self.vote(ask,serious)
        self.act('requester','commit',ask=ask,basis=basis)
        self.act('requester','commit','held',ask=old,basis=low)
        self.assertEqual(self.d.last['reason'],'new review required')
        self.assertEqual(self.s()['exposure']['own']['held'],10)
        entered=self.enter(ask,serious)
        vote=self.s()['asks'][ask]['votes'][self.k('a')]
        self.assertEqual(entered['authorizedBy'],[vote['act']])
        self.assertEqual(vote['tier'],'serious')
        self.assertFalse(self.s()['asks'][ask]['reviewer'])
        self.assertEqual(self.s()['exposure']['own']['used'],10)
        self.assertEqual(self.act('da','review-ask',ask=old)['view']['tier'],'serious')
        self.act('requester','commit','held',ask=old,basis=low)
        self.assertEqual(self.d.last['reason'],'new review required')
        self.assertEqual([row['id'] for row in self.s()['entries']],['ten-0'])
