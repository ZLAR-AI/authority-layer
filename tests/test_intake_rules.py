from copy import deepcopy

from authority.codec import Invalid, Unavailable, digest, encode, verifies, wall
from authority.enrollment import Practice, check_rehearsal_copy, review_material
from authority.practice import DIFFICULTY, REJECT, suite_revision
from authority.record import Entrance, Register, valid_packet
from authority.terms import RISKS, shortest
from .common import Live, after


class PrivateExercises(Live):
    active=False

    def test_all_endings_across_the_real_minimum_and_whole_set_signature(self):
        prior=self.r.audit()
        minimum=shortest(self.t['limits'],False)
        for duration in range(minimum-5,minimum+10):
            for ending in ('yes','no','none','leave'):
                room=Practice(self.t,self.k('a'))
                result=room.try_answer(ending,example=dict(line='own',units=1,durationMs=duration,
                                                          interrupted=True))
                self.assertEqual(result['exercise'],'complete')
                self.assertFalse(result['operatingAuthority'])
                calc=result['simulation']
                self.assertEqual((calc['durationMs'],calc['threshold']),(duration,minimum))
                self.assertEqual(calc['allowedByTheseFigures'],duration>=minimum)
                if ending=='yes':
                    self.assertEqual(result['agent'],'simulated a yes' if duration>=minimum else
                                     'this yes could not take effect')
                else:
                    self.assertEqual(result['agent'],'completed by stopping')
                room.close()
        room=Practice(self.t,self.k('a'))
        card=room.open_example('own',31)
        shown=card.open(card.notice(),2)
        self.assertEqual(card.finish('none')['exercise'],'complete')
        with self.assertRaises(Invalid):
            room.reject_set(self.d.keys['b'],shown['challenge'])
        packet=room.reject_set(self.d.keys['a'],shown['challenge'])
        self.assertTrue(verifies(packet,self.k('a'),'practice-rejection',
                                 {'challenge':shown['challenge'],'response':REJECT}))
        self.assertFalse(verifies(packet,self.k('b'),'practice-rejection'))
        for change in (dict(response='yes'),dict(challenge='elsewhere'),dict(options=['yes'])):
            self.assertFalse(verifies(packet,self.k('a'),'practice-rejection',{**packet['body'],**change}))
        self.assertFalse(valid_packet(packet,self.r.book))
        self.assertEqual(prior,self.r.audit())

    def test_only_declared_consequence_sets_plants_and_refusal_ends_the_appeal(self):
        room=Practice(self.t,self.k('a'))
        self.assertNotIn(b'"ground"',encode(room.material['challenges']))
        for units,tier,count in ((1,'everyday',2),(12,'serious',4),(31,'critical',6)):
            sample=room.open_example('own',units)
            note=sample.notice()
            self.assertEqual((note['warning'],note['consequence'],note['examples']),(DIFFICULTY,tier,count))
            for wrong in (None,room.open_example('own',units).notice(),dict(note,warning='')):
                with self.assertRaises(Invalid):
                    sample.open(wrong,0)
            sample.finish('leave')
            with self.assertRaises(Invalid):
                sample.open(note,0)
            for i in range(count):
                example=room.open_example('own',units)
                card=example.open(example.notice(),i)
                self.assertNotIn('ground',card)
                self.assertEqual(card['none'],REJECT)
                if i==2:
                    self.assertIn('needs help',card['example'])
                self.assertEqual(example.finish('no'),dict(exercise='complete',answer='no',
                                 operatingAuthority=False,agent='completed by stopping'))
                with self.assertRaises(Invalid):
                    example.finish('yes')
                with self.assertRaises(Invalid):
                    example.notice()
            room.challenge(tier,['yes']*count)
            self.assertEqual(room.open_example('own',units).notice()['examples'],count)
            revision=suite_revision(tier)
            self.assertIn('no genuine requests',revision['before']['findings'])
            self.assertFalse(revision['after']['findings'])
            self.assertNotIn(self.k('a').encode(),encode(revision))
            with self.assertRaises(TypeError):
                suite_revision(tier,history=[])
        self.assertFalse(self.r.audit()['seq'])

    def test_practice_destroy_take_or_skip_have_identical_live_views(self):
        self.d.enroll()
        def view():
            out=self.r.response(self.packet('a','personal-declarations'))
            self.assertTrue(verifies(out,self.r.pins['services'][0],'caller-reply'))
            return out['body']['result']
        reference=view()
        for method in ('skip','take','destroy','leave'):
            before=self.s()
            audit=self.r.audit()
            if method!='skip':
                room=Practice(self.t,self.k('a'))
                with self.assertRaises(AttributeError):
                    room.score=1
                if method=='take':
                    for i in range(3):
                        after(10)
                        room.try_answer('no')
                    kept=room.take()
                    self.assertEqual([x['answer'] for x in kept],['no']*3)
                elif method=='leave':
                    room.try_answer('leave')
                else:
                    room.try_answer('yes')
                    room.close()
                self.assertFalse(room.material or room.tried or room.chosen)
                with self.assertRaises(Invalid):
                    room.take()
            self.assertEqual(before,self.s())
            self.assertEqual(audit,self.r.audit())
            self.assertEqual(view(),reference)
        self.assertFalse(self.s()['notes'])
        self.assertNotIn(b'"score"',encode(self.s()))


class Crossing(Live):
    def test_personal_settings_repaired_and_leak_reported_without_importing_profile(self):
        original=self.t['people'][self.k('a')]['presentation']
        candidate=deepcopy(original)
        def check():
            return check_rehearsal_copy(self.r,self.d.keys['a'],candidate)['status']
        self.assertEqual(check(),'matched')
        for change in ({'hesitation':'private-sentinel'},{'voice':'wrong'}):
            candidate.update(change)
            self.assertEqual(check(),'replaced')
            self.assertEqual(candidate,original)
        def reports(who):
            section=self.act(who,'account',since=0,order='forward',sections=['notices'])['sections']
            return [x for x in section['notices'] if x['kind']=='rehearsal leak reported']
        mine=reports('a')
        self.assertEqual([x['origin'] for x in mine],['rehearsal','rehearsal'])
        self.assertEqual(reports('b'),[])
        self.act('operator','personal-declarations','refused')
        self.act('b','report-rehearsal-leak','refused',
                 choice=self.s()['activation']['choices'][self.k('a')]['id'])
        self.act('a','personal-declarations','refused',aggregate=True)
        a=self.offer(self.body(delay=4000))
        self.act('a','review-ask','refused',ask=a,history=True)
        self.assertEqual(self.act('a','review-ask',ask=a)['view']['selection']['criteria'],original)
        self.assertNotIn(b'private-sentinel',encode(self.s()))
        with self.r._connection() as db:
            for n,raw in db.execute('SELECT seq,fact FROM journal WHERE seq>0'):
                self.assertNotIn(b'private-sentinel',encode(self.r._decrypt(['event',n],raw)))

    def test_personal_memo_preview_cannot_change_the_election_or_carry_a_profile(self):
        room=Practice(self.t,self.k('a'))
        room.select('memo','my personal note')
        room.select('hesitation','private')
        with self.assertRaises(Invalid):
            room.preview(self.r.book,['memo','hesitation'])
        preview=room.preview(self.r.book,['memo'])
        packet=room.exit_manifest(self.d.keys['a'],self.r.book,['memo'])
        self.assertEqual(preview,packet['body'])
        for change in (dict(items={'memo':'other'}),dict(items={}),dict(book='another')):
            self.act('a','carry-in','refused',manifest={**packet,'body':{**preview,**change}})
        for name in ('score','presentation','hesitation','aggregate'):
            other=self.d.keys['a'].sign('exit-manifest',{**preview,'items':{name:'extra'}})
            self.act('a','carry-in','refused',manifest=other)
        self.assertFalse(self.s()['notes'])
        self.act('a','carry-in',manifest=packet)
        self.act('a','carry-in','refused',manifest=packet)
        self.assertEqual(self.s()['notes'][digest(packet)]['items'],preview['items'])
        self.assertEqual(self.s()['terms'],self.t)


class Intake(Live):
    active=False

    def prepare(self,missing=()):
        p=self.d.setup_offer()
        self.d.accept(p,skip=missing)
        return p

    def ready(self,p):
        tokens={n:self.d.choose(p,n) for n in 'abc'}
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        for n,token in tokens.items():
            d=dict(proposal=p,choice=token)
            self.d.guard(n,'confirm-setup',token,d)
            self.act(n,'confirm-setup',**d)
        return tokens

    def public(self):
        packet=self.packet('stranger','scope')
        out=self.r.response(packet)
        self.assertTrue(verifies(out,self.r.pins['services'][0],'caller-reply'))
        self.assertEqual(out['body']['request'],digest(packet))
        self.assertNotIn(self.k('a').encode(),encode(out))
        return {k:v for k,v in out['body'].items() if k!='request'}

    def test_only_reviewed_personal_declarations_reach_live_routing_and_no_entry(self):
        public=self.public()
        key=self.k('a')
        v=review_material(self.t,key)
        original=digest(v)
        self.assertNotIn(self.k('b').encode(),encode(v))
        declared=v['exitManifest']
        self.assertEqual(declared['personal'],self.t['people'][key])
        self.assertEqual(declared['uncovered'],['south'])
        self.assertEqual(declared['reviewPairs'],self.t['pairs'])
        self.assertEqual(declared['findings'],self.t['criteria'])
        self.assertEqual(declared['timingsMs'],self.t['limits'])
        self.assertEqual(declared['electionEnds'],self.t['enrollmentEnds'])
        self.assertEqual(declared['reserves']['ink']['floor'],self.t['reserves']['ink']['floor'])
        self.assertEqual(declared['covered']['north']['carriers'],self.t['lines']['north']['carriers'])
        self.assertEqual(declared['instruments'],self.t['safety'][key])
        self.assertEqual(declared['personal']['signal'],self.d.bells['a'].pub)
        self.assertIn('share a failure domain',v['terms']['scope'])
        p=self.prepare()
        declared['personal']['death']['hold']='end'
        v['terms']['tradeoffs'].clear()
        v['terms']['protection']['north']['paths'].clear()
        self.assertEqual(digest(review_material(self.t,key)),original)
        self.act('a','start-setup','refused',proposal=p,material=digest(v))
        self.assertEqual(self.public(),public)
        self.assertFalse(self.s()['plan']['start'])
        self.ready(p)
        self.assertFalse(self.s()['terms'])
        self.assertEqual(self.public(),public)
        self.act('reviewer','cancel-setup','refused',proposal=p)
        result=self.act('prior','activate',proposal=p)
        self.assertEqual(result['consequences'],0)
        self.assertEqual(result['arrangement'],digest(self.t))
        active=self.s()
        self.assertEqual(active['terms'],self.t)
        self.assertEqual(set(active['activation']['confirmations']),set(self.t['people']))
        self.assertNotIn('coercion',active['activation'])
        actual=self.act('a','personal-declarations')
        self.assertEqual(actual['manifest'],review_material(self.t,key)['exitManifest'])
        self.assertEqual(actual['roster'],active['help'][key]['roster'])
        self.assertEqual(self.r.receipt(actual['review'])['body']['result']['manifest'],digest(actual['manifest']))
        self.assertIn('failed',RISKS[1])
        self.assertFalse(active['authority'] or active['entries'] or active['manifest'])
        ask=self.offer(self.body(path='counter',delay=9000))
        view=self.act('da','review-ask',ask=ask)['view']
        self.assertEqual(view['selection']['criteria'],actual['manifest']['personal']['presentation'])
        self.assertEqual(self.s()['asks'][ask]['route']['ordered'],self.t['lines']['north']['order'])
        self.assertFalse(self.s()['manifest'] or self.s()['entries'])

    def test_no_personal_open_choice_confirmation_or_duty_can_substitute_for_another(self):
        self.act('prior','propose-setup','refused',terms=self.t,declaration=None)
        self.assertIsNone(self.s()['plan'])
        p=self.prepare(missing=['courier'])
        self.act('prior','activate','held',proposal=p)
        tokens={}
        for n in 'abc':
            self.act('prior','activate','held',proposal=p)
            tokens[n]=self.d.choose(p,n)
        self.act('prior','activate','held',proposal=p)
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        for n,token in tokens.items():
            d={'proposal':p,'choice':token}
            self.act(n,'confirm-setup','held',**d)
            self.d.guard(n,'confirm-setup',token,d,'refused',peer=None)
            self.d.guard(n,'confirm-setup',token,d)
            self.act('prior','activate','held',proposal=p)
            self.act(n,'confirm-setup',**d)
            self.assertFalse(self.s()['terms'])
        self.act('prior','activate','held',proposal=p)
        self.act('courier','accept-duty',proposal=p,arrangement=digest(self.t))
        self.act('prior','activate',proposal=p)
        self.assertIn(self.k('courier'),self.s()['activation']['duties'])

    def test_each_private_exit_can_cancel_the_complete_packet_and_a_cut_route_can_lose(self):
        start=self.public()
        for n in 'ab':
            p=self.prepare()
            choices=self.ready(p)
            stop=self.packet(n+'Exit','private-exit',occasion=choices[n])
            self.assertEqual(Entrance(self.path).leave(stop)['copies'],2)
            self.act('prior','activate','refused',proposal=p)
            self.assertEqual(self.r.receipt(digest(stop))['body']['status'],'ok')
            self.assertIn(p,self.s()['canceled'])
            self.assertEqual(self.public(),start)
        p=self.prepare()
        choices=self.ready(p)
        isolated=self.packet('aExit','private-exit',occasion=choices['a'])
        for path in ('first','second'):
            (self.path/path).rename(self.path/(path+'-missing'))
        try:
            with self.assertRaises(Unavailable):
                Entrance(self.path).leave(isolated)
        finally:
            for path in ('first','second'):
                (self.path/(path+'-missing')).rename(self.path/path)
        self.act('prior','activate',proposal=p)
        self.send(isolated,'refused')
        self.assertEqual(self.s()['activation']['proposal'],p)
        self.assertLessEqual(isolated['body']['at'],self.s()['activation']['at'])

    def test_same_terms_do_not_reuse_cancelled_choices_duty_or_occasion(self):
        p=self.prepare(missing=['courier'])
        old=self.packet('courier','accept-duty',proposal=p,arrangement=digest(self.t))
        choice=self.d.choose(p,'a')
        data=dict(proposal=p,choice=choice)
        self.act('b','cancel-setup',proposal=p)
        next_p=self.d.setup_offer()
        self.send(old,'refused')
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        self.d.guard('a','confirm-setup',choice,data,'refused')
        self.act('a','confirm-setup','refused',**data)
        self.assertFalse(self.s()['plan']['confirm'] or self.s()['plan']['offers'])
        self.d.accept(next_p)
        row=self.t['people'][self.k('a')]
        v=review_material(self.t,self.k('a'))
        opening=self.act('a','start-setup',proposal=next_p,material=digest(v))
        named=dict(proposal=next_p,review=opening['review'],arrangement=digest(self.t),
                   roster=row['help']['alternatives'][0],clearing=row['clearing'],
                   readers=row['read'],risks=digest(RISKS))
        packet=self.packet('a','choose-setup',**named)
        self.send(self.d.keys['a'].sign('other',packet['body']),'refused')
        self.act('b','choose-setup','refused',**named)
        for change in (dict(readers=[]),dict(clearing=False),dict(risks='missing'),dict(review=p)):
            self.act('a','choose-setup','refused',**{**named,**change})
        self.send(packet)
        self.send(packet,'refused')
        self.assertEqual(self.s()['plan']['choices'][self.k('a')]['id'],digest(packet))

    def test_only_recognized_calm_choices_can_be_submitted(self):
        key=self.k('a')
        for change in (dict(costChoice='simplify'),dict(costChoice='decline'),dict(score=2),
                       dict(order=['death','incapacity']),dict(automation='yes after silence'),
                       dict(failure='transfer'),dict(device=self.k('aCheck')),
                       dict(handling={**self.t['people'][key]['handling'],'scope':['sign']}),
                       dict(handling={**self.t['people'][key]['handling'],'volume':2**53}),
                       dict(presentation=dict(form='text',channel='private',voice='plain',when='now'))):
            terms=deepcopy(self.t)
            terms['people'][key].update(change)
            with self.assertRaises(Invalid):
                self.r.declare(terms)
        for edit in (lambda t:t['limits'].pop('review'),lambda t:t['limits'].update(extend=True),
                     lambda t:t['lines']['north'].update(guardian=self.k('scheduler')),
                     lambda t:t['roles'].update(helperVote=[self.k('firstAid')]),
                     lambda t:t['people'][key]['help'].update(vote=True),
                     lambda t:t['lines']['own']['paths'].append(None)):
            terms=deepcopy(self.t)
            edit(terms)
            with self.assertRaises(Invalid):
                self.r.declare(terms)
        class ActiveObject(dict):
            def items(self):
                raise AssertionError('the getter was executed')
        with self.assertRaises(Invalid):
            self.r.declare(ActiveObject(self.t))
        self.assertEqual(0,self.r.audit()['seq'])


class LastWindow(Live):
    active=False

    def configure(self,t):
        t['limits'].update(calm=300,review=2000)

    def test_late_opening_cannot_backdate_the_wait_or_extend_an_expired_review(self):
        p=self.d.setup_offer()
        self.d.accept(p)
        after(350)
        person=self.k('a')
        shown=review_material(self.t,person)
        first=self.act('a','start-setup',proposal=p,material=digest(shown))
        terms=self.t['people'][person]
        choice=self.packet('a','choose-setup',proposal=p,review=first['review'],arrangement=digest(self.t),
                           roster=terms['help']['alternatives'][0],clearing=terms['clearing'],
                           readers=terms['read'],risks=digest(RISKS))
        early=self.packet('a','confirm-setup',proposal=p,choice=digest(choice))
        opening=self.send(choice)['step']
        self.assertGreater(opening['earliest'],early['body']['at'])
        self.send(early,'held')
        after(max(0,opening['until']+30-wall()))
        d=dict(proposal=p,choice=digest(choice))
        self.d.guard('a','confirm-setup',digest(choice),d,'held')
        self.act('a','confirm-setup','held',**d)
        self.assertEqual(self.d.last['reason'],'review expired')
        self.assertFalse(self.s()['plan']['confirm'] or self.s()['terms'])
        self.act('b','cancel-setup',proposal=p)


class AlternateSelection(Live):
    def configure(self,t):
        t['people'][self.k('a')]['death'].update(hold='stand',clear=False)
        t['people'][self.k('b')]['incapacity'].update(hold='end',clear=False)
        t['people'][self.k('a')].update(failure=None,repeat=31)
        t['lines']['north']['order'].reverse()

    def test_fresh_register_uses_changed_terms_but_same_register_replacement_stays_parked(self):
        ask=self.offer(self.body(path='online',delay=15000))
        state=self.s()
        self.assertEqual(state['asks'][ask]['route']['ordered'],[self.k('b'),self.k('a')])
        for n,mode,rule in [('a','death','stand'),('b','incapacity','end')]:
            personal=self.act(n,'personal-declarations')['manifest']['personal']
            self.assertEqual(personal[mode]['hold'],rule)
        self.assertEqual(state['terms']['people'][self.k('a')]['repeat'],31)
        self.assertIsNone(state['terms']['people'][self.k('a')]['failure'])
        stop=self.act('a','no',line='north')['act']
        self.act('prior','propose-setup','parked',terms=self.t,declaration=self.r.declare(self.t))
        self.assertEqual(self.d.last['reason'],'u-048')
        self.assertEqual(self.s()['no']['north'],{self.k('a'):stop})
        self.assertFalse(self.s()['entries'])


class Silence(Live):
    active=False

    def unavailable(self,packets):
        before=self.s()
        lock=self.path/'order'
        missing=self.path/'order-missing'
        lock.rename(missing)
        try:
            for packet in packets:
                with self.assertRaises((OSError,Unavailable)):
                    self.r.response(packet)
        finally:
            missing.rename(lock)
        self.assertEqual(before,self.s())

    def test_lost_ordering_service_strands_setup_and_later_personal_requests_without_inference(self):
        proposal=self.packet('prior','propose-setup',terms=self.t,declaration=self.r.declare(self.t))
        self.unavailable([proposal])
        p=self.send(proposal)['proposal']
        review=self.packet('a','start-setup',proposal=p,material=digest(review_material(self.t,self.k('a'))))
        self.unavailable([review,self.packet('a','cancel-setup',proposal=p),self.packet('prior','scope'),
                          self.packet('courier','accept-duty',proposal=p,arrangement=digest(self.t))])
        self.d.accept(p)
        choices={n:self.d.choose(p,n) for n in 'abc'}
        after(self.t['limits']['calm']+self.t['limits']['tolerance']+10)
        for n,token in choices.items():
            data=dict(proposal=p,choice=token)
            self.d.guard(n,'confirm-setup',token,data)
            self.act(n,'confirm-setup',**data)
        activation=self.packet('prior','activate',proposal=p)
        self.unavailable([activation])
        self.send(activation)
        history=self.s()
        packets=[self.packet('a','stop',line='north'),self.packet('a','report-loss'),
                 self.packet('a','account',since=0,order='forward',sections=['notices']),
                 self.packet('a','begin-return',device=self.k('fresh'),epoch=1,proof=self.device_proof(epoch=1)),
                 self.packet('a','offer-handover',line='north',receiver=self.k('relief'),
                             scope=['pending requests'],until=wall()+30000,volume=1),
                 self.packet('a','call-help',line='north',mandate=None),
                 self.packet('a','request-list')]
        self.unavailable(packets)
        self.assertEqual(history,self.s())
        self.act('b','stop',line='north')
        self.assertEqual(set(self.s()['no']['north']),{self.k('b')})
        self.assertFalse(self.s()['people'][self.k('a')]['loss'] or self.s()['returns'])
        self.assertFalse(self.s()['intervals'] or self.s()['assistance'])
        self.assertEqual(Register(self.path,self.d.pw).audit()['localReplay'],'matched')
