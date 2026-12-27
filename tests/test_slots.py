import secrets
from authority.codec import digest, encode, private_read, parse, Invalid, Unavailable, wall
from authority.record import Register, Entrance
from .common import Live, after


class PersonalRoads(Live):
    def configure(self,t):
        t['limits']['independence']=520

    def test_rotation_scope_repetition_and_lapse_on_the_face_of_the_account(self):
        ref=self.fact()
        door=Entrance(self.path)
        def challenge(who,line='own',subject=ref,targets=None):
            return self.packet(who,'dispute',line=line,subject=subject,targets=targets or ['act'],timing='now')
        for p in (challenge('dc'),challenge('da','north'),challenge('da',subject='never'),
                  challenge('requester'),challenge('da',targets=['make them answer'])):
            with self.assertRaises(Invalid):
                door.signal(p)
        def inbox(n):
            return self.d.bells[n].listen(self.path,self.r.book)
        self.assertFalse(inbox('a'))
        self.act('a','report-loss')
        self.replacement()
        self.act('a','affects',line='own',person=self.k('c'),evidence='also receives the effect')
        with self.assertRaises(Invalid):
            door.signal(challenge('da'))
        p=challenge('fresh')
        self.assertTrue(door.signal(p)['localSignal'])
        self.assertTrue(door.signal(p)['localSignal'])
        self.assertEqual(inbox('c'),inbox('a'))
        self.assertEqual(inbox('b'),[])
        self.assertEqual(inbox('a'),[{'address':ref,'status':'contradiction lodged'}])
        self.assertFalse(self.s()['facts'][ref]['objections'])
        self.send(p)
        self.assertEqual(len(inbox('a')),1)
        self.assertTrue(self.r.confirmation(digest(p))['body']['signalFiled'])
        self.act('auditor','test-separation',line='own',action=True,input=True,loss=True,
                 egress=True,tests=['first','second'])
        self.assertFalse(self.act('a','independence',line='own')['independent'])
        after(600)
        record=self.act('a','account',since=0,order='forward',sections=['open'])
        self.assertTrue(record['contradictions']['reviews']['own']['refreshDue'])
        self.assertFalse(record['contradictions']['independent'])
        self.assertNotIn(self.k('fresh').encode(),private_read(self.path/'signals'/'card'))

    def test_obstruction_of_one_holder_slot_leaves_the_other_and_the_original_objection(self):
        ref=self.fact(line='north')
        root=self.path/'signals'
        slot=root/digest(self.d.bells['a'].pub)
        slot.rename(root/'offline')
        p=self.packet('auditor','dispute',line='north',subject=ref,targets=['use'],timing='on use')
        note=self.r.response(p)['body']
        self.assertEqual(note['status'],'ok')
        self.assertFalse(note['result']['separateSignal'])
        self.assertTrue(self.s()['warnings'][ref])
        self.assertTrue(self.d.bells['b'].listen(self.path,self.r.book))
        self.assertTrue(any(x['kind']=='separate signal unconfirmed' for x in
                            self.s()['notices'][self.k('a')]))
        self.assertFalse(self.s()['routeLedger'])
        (root/'offline').rename(slot)
        self.assertTrue(Entrance(self.path).signal(p)['localSignal'])
        self.assertEqual(len(self.d.bells['b'].listen(self.path,self.r.book)),1)
        self.assertEqual(len(self.d.bells['a'].listen(self.path,self.r.book)),1)
        self.assertEqual(len(self.s()['objections']),1)

    def test_knock_admission_without_paid_or_protective_spool_no_signer_inside(self):
        for n in ('first','second'):
            (self.path/n).rename(self.path/(n+'off'))
        with self.assertRaises(Unavailable):
            self.offer(self.body())
        p=self.packet('bell','knock',target=self.k('a'),mode='incapacity')
        start=wall()
        arrival=self.send(p)
        self.assertLessEqual(start,arrival['arrival'])
        self.assertFalse(arrival['determination'])
        self.assertEqual(arrival['charge'],0)
        end=self.d.last['at']
        self.send(p,'refused')
        self.act('stranger','knock','refused',target=self.k('a'),mode='incapacity')
        with self.r._connection() as db:
            for n,row in db.execute('SELECT seq,fact FROM journal WHERE seq>?',(self.since(db),)):
                obj=self.r._decrypt(['event',n],row)
                if obj['act']['kind']=='arrival':
                    raw=encode(obj)
                    self.assertNotIn(p['signature'].encode(),raw)
                    self.assertNotIn(self.k('bell').encode(),raw)
                    self.assertNotIn(self.k('stranger').encode(),raw)
        self.assertLessEqual(arrival['arrival'],end)
        for n in ('first','second'):
            (self.path/(n+'off')).rename(self.path/n)
        view=self.act('a','check-state',check=arrival['check'])
        self.assertEqual(view['waitingFrom'],arrival['arrival'])
        self.assertEqual(view['toProcess'],1)
        self.assertTrue(any(m['event']=='without standing' for m in self.act('a','motion',since=0)['events']))

    def since(self,db):
        return self.r._latest(db)[0]['activation']['seq']

    def test_an_unsigned_administration_objection_precedes_every_notice(self):
        f=self.answer(self.case())
        self.apply(f)
        epoch=self.s()['people'][self.k('a')]['epoch']
        secret=secrets.token_urlsafe(40)
        r=self.act('a','begin-return',epoch=epoch,device=self.k('fresh'),proof=self.device_proof(epoch=epoch),
                   lodging=digest(secret))
        data=dict(opening=r['opening'],target='accounting',secret=secret,subject=f['finding'],
                  text='My earlier objection is absent from this account.')
        self.act('nextCare','lodge-objection','refused',**{**data,'secret':secrets.token_urlsafe(40)})
        self.act('stranger','lodge-objection','refused',**{**data,'subject':'other'})
        packet=self.packet('stranger','lodge-objection',**data)
        slip=Entrance(self.path).leave(packet)
        self.r.reconcile()
        lodged=self.r.receipt(digest(packet))['body']['result']
        self.assertFalse(lodged['personallySigned'])
        self.assertFalse(lodged['decision'])
        self.assertLessEqual(slip['signed'],lodged['lodged'])
        key=lodged['objection']
        self.act('nextCare','administration-record','refused',objection=key)
        self.act('stranger','lodge-objection','refused',**data)
        self.assertEqual(self.s()['people'][self.k('a')]['processing'],'active')
        self.assertEqual(self.s()['warnings'][f['finding']],[key])
        self.act('operator','notify-administration',objection=key)
        self.act('nextCare','answer-administration',objection=key,text='I am attaching an earlier entry.')
        self.act('a','own-return',opening=r['opening'])
        adoption=self.act('fresh','adopt-objection',objection=key)
        self.assertEqual(adoption['original'],lodged['lodged'])
        self.assertGreater(adoption['adopted'],adoption['original'])
        row=self.act('fresh','administration-record',objection=key)
        self.assertTrue(row['unsignedAtLodging'])
        self.assertEqual(row['answers'][0]['by'],self.k('nextCare'))
        self.assertFalse(row['decision'])
        self.act('a','adopt-objection','refused',objection=key)
        self.assertTrue(self.act('a','account',since=0,sections=['findings'],
                                 order='forward')['sections']['findings'][0]['objections'])

    def test_disclosure_is_exact_and_frozen_account_stays_unavailable(self):
        self.act('firstAid','position',person=self.k('a'))
        self.act('a','report-loss')
        base=self.act('a','begin-return',epoch=2,device=self.k('fresh'),proof=self.device_proof())
        self.act('a','account','held',since=0,sections=['acts'],order='forward')
        view=self.act('a','return-copy',opening=base['opening'])['copy']
        self.act('a','contest-return','held',epoch=2,device=self.k('fresh2'),proof=self.device_proof(dev='fresh2'))
        for name in ('fresh','fresh2','firstAid'):
            received=self.act(name,'exposure-notice')
            self.assertFalse(received['accessGranted'])
            self.assertNotIn(self.k('a').encode(),encode(received))
        for op,data in [('review-ask',dict(ask='absent')),('return-copy',dict(opening=base['opening'])),
                        ('motion',dict(since=0)),('account-front',{}),('protective-copy',dict(line='own'))]:
            self.act('a',op,'fenced',**data)
        self.assertNotIn('earlierEntries',self.act('a','no',line='own'))
        self.assertEqual(self.s()['disclosures'][0]['view'],view)
        self.assertEqual(self.s()['corrections'][0]['cost'],'service')
        self.assertEqual(self.s()['returns'][self.k('a')]['state'],'frozen')
