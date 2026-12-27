from contextlib import redirect_stderr
import io
import secrets
import subprocess
import sys
from unittest.mock import patch

from authority.__main__ import main
from authority.codec import digest, encode, parse, private_read, write_new, wall
from .common import Live, HOME, after


class LocalClient(Live):
    active=False

    def configure(self,t):
        t['limits'].update(fresh=180000,review=180000)
        self.folder=self.path.parent
        self.base=self.folder.name+'/'
        self.desk=self.base+'desk'
        self.passwords={}
        self.put('pins',self.r.pins)
        self.put('terms',t)

    def put(self,name,data):
        write_new(self.folder/name,encode(data))
        return self.base+name

    def fetch(self,name):
        return parse(private_read(self.folder/name))

    def invoke(self,*args,out,passwords=(),reject=False):
        args=[sys.executable,'-B','-m','authority',*args,'--out',self.base+out]
        error=io.StringIO()
        with patch.object(sys,'argv',args[3:]), patch('getpass.getpass',side_effect=passwords), redirect_stderr(error):
            if reject:
                with self.assertRaises(SystemExit) as e:
                    main()
                self.assertEqual(e.exception.code,2)
                self.assertIn('No confirmed response',error.getvalue())
                self.assertFalse((self.folder/out).exists())
                return
            main()
        self.assertEqual(error.getvalue(),'')
        return self.fetch(out)

    def separate(self,*args):
        result=subprocess.run([sys.executable,'-B','-m','authority',*args],cwd=HOME,
            capture_output=True,stdin=subprocess.DEVNULL,start_new_session=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        return parse(result.stdout)

    def unlock(self,who):
        if who not in self.passwords:
            password=secrets.token_urlsafe(24)
            self.d.keys[who].save(self.folder/(who+'.key'),password.encode())
            self.passwords[who]=password
        return self.passwords[who]

    def operator(self,op,*args,out):
        return self.invoke(op,self.desk,*args,'--pins',self.base+'pins',
                           passwords=[self.d.pw.decode()],out=out)

    def act_file(self,who,op,data,out):
        return self.invoke('act',self.desk,self.base+who+'.key',op,self.base+data,
            '--pins',self.base+'pins','--by='+self.k(who),'--expect',digest(self.fetch(data)),
            passwords=[self.unlock(who)],out=out)

    def deliver(self,who,op,data,name,status='ok'):
        self.act_file(who,op,data,name)
        reply=self.operator('submit',self.base+name,'--expect',digest(self.fetch(name)),out=name+'.reply')
        checked=self.invoke('verify',self.desk,self.base+name+'.reply','--for',
                            self.base+name,out=name+'.checked')
        self.assertEqual(reply['body']['status'],status)
        self.assertEqual(checked['body'],reply['body'])
        self.assertNotIn('seq',reply['body'])
        return reply['body']['result']

    def draft(self,step,*inputs,out,reject=False):
        return self.invoke('prepare',self.desk,step,*inputs,'--pins',self.base+'pins',
                           out=out,reject=reject)

    def setup_pair(self):
        b=self.base
        self.operator('declare',b+'terms',out='declared')
        self.draft('proposal',b+'terms',b+'declared',out='data')
        self.deliver('prior','propose-setup','data','proposal')
        self.draft('election',b+'proposal',b+'proposal.reply',out='election')
        self.draft('target',b+'election',out='target')
        self.draft('duty',b+'election',out='duty')
        seats=self.draft('duties',b+'election',out='seats')
        signed=[]
        for key in seats['required']+seats['helpers']:
            who=self.d.lookup[key]
            self.invoke('sign',b+who+'.key','accept-duty',b+'duty','--by='+key,
                        '--expect',digest(self.fetch('duty')),out=who+'.duty',passwords=[self.unlock(who)])
            signed.append(b+who+'.duty')
        self.draft('bundle',b+'election',signed[0],signed[0],out='duplicate',reject=True)
        self.draft('bundle',b+'election',*signed,out='duties')
        result=self.deliver('prior','present-duties','duties','present')
        self.assertEqual(len(signed),result['accepted'])

    def choose(self,who):
        b=self.base
        prefix=b+who
        p=self.t['people'][self.k(who)]
        self.put(who+'.pub',{'public':self.k(who)})
        person='@'+prefix+'.pub'
        self.invoke('review',b+'terms',person,out=who+'.review')
        self.draft('start',b+'election',person,prefix+'.review',out=who+'.startData')
        self.deliver(who,'start-setup',who+'.startData',who+'.start')
        choice=self.put(who+'.selection',dict(roster=p['help']['alternatives'][1],
                                              clearing=p['clearing'],readers=p['read']))
        self.draft('choose',b+'election',prefix+'.start',prefix+'.start.reply',choice,out=who+'.data')
        return self.deliver(who,'choose-setup',who+'.data',who+'.choice')['step']

    def test_local_cli_election_binds_declared_terms_duties_and_each_separate_decision(self):
        b=self.base
        self.setup_pair()
        self.deliver('prior','activate','target','premature','held')
        self.assertIsNone(self.s()['activation'])
        for who in 'abc':
            step=self.choose(who)
            args=(b+'election',b+who+'.choice',b+who+'.choice.reply')
            self.draft('occasion',*args,out=who+'.label')
            after(max(0,step['earliest']+5-wall()))
            self.act_file('reviewer','critical-presence',who+'.label',who+'.witness')
            if who=='b':
                self.draft('support',*args,b+'a.witness',out='wrongWitness',reject=True)
            self.draft('support',*args,b+who+'.witness',out=who+'.confirm')
            result=self.deliver(who+'Check','confirm-choice',who+'.confirm',who+'.support')
            self.assertFalse(result['permission'])
            self.draft('finish',*args,b+who+'.support',b+who+'.support.reply',out=who+'.final')
            self.deliver(who,'confirm-setup',who+'.final',who+'.confirmed')
        result=self.deliver('prior','activate','target','activation')
        self.assertEqual(result['consequences'],0)
        self.assertEqual(result['arrangement'],digest(self.t))
        self.assertEqual(self.s()['entries'],[])
        self.assertEqual(self.s()['activation']['proposal'],digest(self.fetch('proposal')))
        signed=self.fetch('activation.reply')
        self.assertNotIn('direct',signed['body']['result']['coverage'])
        line=('stop-line',b+'pins','north')
        inputs=(*line,'--activation',b+'activation.reply')
        applied=self.separate(*inputs)
        self.assertEqual(applied['scope']['arrangement'],digest(self.t))
        self.assertEqual(applied['scope']['covered'],['counter','online'])
        self.assertCountEqual(applied['scope']['outside'],['annex','desk','south'])
        self.assertIn('unknown',applied['scope']['when'])
        self.assertIsNone(applied['effectUntil'])
        self.invoke(*line,'--activation',b+'premature.reply',out='unconfirmed',reject=True)
        self.invoke(*line,'--activation',b+'proposal.reply',out='wrongProof',reject=True)
        signed['body']['result']['coverage']['obligations']['north'].append('outside')
        self.invoke(*line,'--activation',self.put('changed',signed),out='altered',reject=True)
        self.assertEqual(self.operator('audit',out='replay')['localReplay'],'matched')

    def test_cli_exit_without_witness_and_no_live_record_of_practice(self):
        b=self.base
        self.setup_pair()
        before=self.r.audit()
        demo=self.put('exercise',dict(answer='none',example=dict(
            line='own',units=1,durationMs=900,interrupted=True)))
        result=self.separate('practice',b+'terms','@'+self.put('person',{'public':self.k('a')}),demo)
        self.assertFalse(result['operatingAuthority'])
        self.assertTrue(result['simulation']['interrupted'])
        self.assertEqual(self.r.audit(),before)
        self.choose('a')
        self.draft('exit',b+'a.choice',out='exit')
        self.act_file('aExit','private-exit','exit','quit')
        self.assertEqual(self.separate('leave',self.desk,b+'quit')['effect'],'unconfirmed')
        self.assertIsNotNone(self.s()['plan'])
        self.operator('reconcile',out='after')
        self.assertIsNone(self.s()['plan'])
        self.assertIsNone(self.s()['activation'])
        self.assertEqual(self.r.receipt(digest(self.fetch('quit')))['body']['status'],'ok')

    def test_cli_protective_deposit_is_distinct_from_confirmed_effect_and_own_copy(self):
        self.d.enroll()
        b=self.base
        self.put('line',{'line':'own'})
        stop=self.act_file('a','stop','line','signed')
        mark=self.separate('checkpoint',self.desk)
        view=self.separate('inspect',self.desk,b+'signed','--by='+self.k('a'),'--pins',b+'pins')
        self.assertEqual(view['request'],digest(stop))
        self.invoke('submit',self.desk,b+'signed','--expect',digest({}),out='swapped',reject=True)
        pending=self.separate('leave',self.desk,b+'signed','--expect',view['request'])
        self.assertEqual(pending['entry'],'unconfirmed')
        self.assertFalse(self.s()['no']['own'])
        self.assertIsNone(self.r.receipt(digest(stop)))
        self.assertEqual(self.operator('reconcile',out='checked')['inbox'],0)
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(stop))
        self.assertTrue(self.operator('compare',self.put('priorMark',mark),out='compared')['lowerBoundMatched'])
        self.operator('confirmation',digest(stop),out='timing')
        result=self.separate('verify',self.desk,b+'timing','--for',b+'signed')
        self.assertTrue(result['body']['onTime'])
        receipt=self.operator('receipt',digest(stop),out='raw')
        self.assertIn('seq',receipt['body'])
        queried=self.deliver('a','protective-copy','line','query')
        self.assertEqual(queried['latest'],digest(stop))
        self.invoke('verify',self.desk,b+'query.reply','--for',b+'signed',out='mismatch',reject=True)
        own=secrets.token_urlsafe(28)
        self.invoke('keep',self.desk,b+'a.key',b+'query',b+'query.reply',b+'myCopy',
                    out='kept',passwords=[self.unlock('a'),own,own])
        reopened=self.invoke('read-copy',self.desk,b+'a.key',b+'myCopy',
                             out='opened',passwords=[self.unlock('a'),own])
        self.assertEqual(reopened['receipt']['kind'],'personal-copy')
        self.assertNotIn('seq',reopened['receipt']['body'])

    def test_cli_distinguishes_a_door_receipt_from_a_completed_check(self):
        self.d.enroll()
        base=self.base
        self.put('target',dict(target=self.k('a'),mode='incapacity'))
        first=self.act_file('bell','knock','target','first')
        self.act_file('bell','knock','target','different')
        proof=self.operator('lodge-knock',base+'first','--expect',digest(first),out='admission')
        self.assertEqual(proof['kind'],'door-receipt')
        self.assertFalse(proof['body']['determination'])
        self.assertTrue(proof['body']['standing'])
        self.assertFalse(self.s()['cases'])
        received=self.separate('verify',self.desk,base+'admission','--for',base+'first','--pins',base+'pins')
        self.assertEqual(received['body'],proof['body'])
        self.invoke('verify',self.desk,base+'admission','--for',base+'different',out='swap',reject=True)
        pulse=self.operator('attend',str(wall()),out='settled')
        self.assertFalse(pulse['continuing'] or pulse['authority'])
        self.assertTrue(self.s()['cases'])
        self.assertFalse(self.s()['findings'])

    def test_cli_wrong_pins_swapped_review_unavailable_terminal_and_unexpected_signer_stop(self):
        b=self.base
        secret=secrets.token_urlsafe(26)
        key=self.invoke('new-key',b+'local.key',passwords=[secret,secret],out='local.pub')
        self.assertIn(b'ENCRYPTED PRIVATE KEY',private_read(self.folder/'local.key'))
        self.assertNotEqual(key['public'],self.k('prior'))
        self.assertEqual(self.invoke('public',b+'local.key',passwords=[secret],out='public'),key)
        result=subprocess.run([sys.executable,'-B','-m','authority','public',b+'local.key'],
            cwd=HOME,capture_output=True,input=b'',start_new_session=True,timeout=30)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b'')
        self.assertNotIn(b'Traceback',result.stderr)
        empty=self.put('empty',{})
        signed=('act',self.desk,b+'local.key','scope',empty)
        self.assertEqual(self.separate('show',empty),{'digest':digest({}),'input':{}})
        self.invoke('new-key',b+'collision',out='collision',reject=True)
        self.invoke(*signed,'--by='+self.k('prior'),out='other',passwords=[secret],reject=True)
        self.invoke(*signed,'--expect',digest({'wrong':1}),out='changed',reject=True)
        altered=self.put('different',{**self.r.pins,'prior':key['public']})
        self.invoke(*signed,'--pins',altered,out='changedPins',reject=True)
        self.operator('declare',b+'terms',out='full')
        self.draft('proposal',b+'terms',b+'full',out='before')
        self.deliver('prior','propose-setup','before','beforePacket')
        self.draft('election',b+'beforePacket',b+'beforePacket.reply',out='election')
        person='@'+self.put('p',{'public':self.k('a')})
        review=self.invoke('review',b+'terms',person,out='seen')
        review['review']['beforeYouChoose']=[]
        self.draft('start',b+'election',person,self.put('edited',review),out='changedReview',reject=True)
        self.assertFalse(self.s()['plan']['start'])
        self.assertIsNone(self.s()['activation'])

    def test_offline_stop_names_every_covered_path_and_the_inquiry_has_its_own_signature(self):
        self.d.enroll()
        b=self.base
        body=self.body('privacy',path='counter',delay=13000,window=120000)
        a=self.approve(body,('da','db'))
        req=self.packet('da','review-ask',ask=a)
        received=self.r.response(req)
        row=body['batch'][0]
        inputs=(b+'pins',self.put('held',req),self.put('view',received),row['id'])
        pw=self.unlock('da')
        before=self.r.audit()
        missing=self.folder/'disconnected'
        self.path.rename(missing)
        try:
            opened=self.separate('stop-read',*inputs)
            self.assertEqual(opened['row'],row['id'])
            self.assertEqual(opened['effectUntil'],row['until'])
            self.assertIn('UTC',opened['deliveryWindowEnds'])
            scope=opened['scope']
            self.assertEqual(scope['line'],'north')
            self.assertEqual(scope['covered'],['counter','online'])
            self.assertEqual(set(scope['outside']),{'annex','desk','south'})
            self.assertIn('all pending work',scope['effect'])
            self.invoke('stop-sign',*inputs,b+'db.key',out='wrong',passwords=[self.unlock('db')],reject=True)
            act=self.invoke('stop-sign',*inputs,b+'da.key',out='isolated',passwords=[pw])
            self.assertEqual(act['body']['data'],dict(line='north'))
            show=(*inputs,'--signed',b+'isolated')
            pending=self.separate('stop-read',*show)
            self.assertEqual(pending['scope'],scope)
            self.assertEqual(pending['state'],'unconfirmed')
            self.assertIsNone(pending['evidence'])
            query=self.invoke('stop-query',*inputs,b+'da.key',b+'isolated',
                              out='question',passwords=[pw])
            self.assertEqual(query['body']['data']['stop'],digest(act))
            self.assertNotEqual(query['signature'],act['signature'])
        finally:
            missing.rename(self.path)
        self.assertEqual(before,self.r.audit())
        self.invoke('leave',self.desk,b+'isolated',out='deposit')
        held=self.operator('submit',b+'question',out='old-answer')
        self.assertEqual(held['body']['status'],'held')
        pending=self.separate('stop-read',*show,'--inquiry',b+'question','--answer',b+'old-answer')
        self.assertEqual(pending['state'],'unconfirmed')
        self.invoke('stop-query',*inputs,b+'da.key',b+'isolated',out='current',passwords=[pw])
        reply=self.operator('submit',b+'current',out='reading')
        self.assertEqual(reply['body']['result']['state'],'prevented')
        yes=self.separate('stop-read',*show,'--inquiry',b+'current','--answer',b+'reading')
        self.assertEqual(yes['evidence'],reply)
        self.assertEqual(yes['state'],'prevented')
        self.assertEqual(yes['asOf'],reply['body']['result']['asOf'])
        self.assertEqual(self.r.receipt(digest(act))['body']['result']['wording'],scope['wording'])
        self.invoke('stop-query',*inputs,b+'da.key',b+'isolated',out='new',passwords=[pw])
        mismatch=self.separate('stop-read',*show,'--inquiry',b+'new','--answer',b+'reading')
        self.assertEqual(mismatch['state'],'unconfirmed')
        self.assertIsNone(mismatch['evidence'])
        self.assertEqual([x['kind'] for x in self.s()['entries']],['released'])

    def test_line_stop_without_a_review_uses_the_known_line_alone(self):
        self.d.enroll()
        b=self.base
        held=self.s()['activation']
        from tools.withhold import source
        packet=source(self.r)[1][held['seq']-1]['act']
        receipt=self.r.receipt(digest(packet))
        self.assertEqual(receipt['body']['status'],'ok')
        self.assertEqual(packet['body']['op'],'activate')
        self.assertEqual(receipt['body']['result']['coverage']['excluded'],self.t['uncovered'])
        read=('stop-line',b+'pins','own')
        pw=self.unlock('a')
        before=self.r.audit()
        missing=self.folder/'elsewhere'
        self.path.rename(missing)
        try:
            view=self.separate(*read)
            self.assertEqual(view['scope']['line'],'own')
            self.assertIn('No verified',view['scope']['wording'])
            self.assertIsNone(view['deliveryWindowEnds'])
            record=self.put('operator',receipt)
            self.invoke(*read,'--activation',record,out='tooMuch',reject=True)
            act=self.invoke(*read,'--key',b+'a.key',out='asked',passwords=[pw])
            self.assertEqual(act['body']['data'],{'line':'own'})
            signed=self.separate(*read,'--signed',b+'asked')
            self.assertIsNone(signed['row'])
            self.assertEqual(signed['state'],'unconfirmed')
            self.assertIn('cannot establish',signed['signed'])
            self.invoke('stop-line',b+'pins','north','--signed',b+'asked',out='mismatch',reject=True)
        finally:
            missing.rename(self.path)
        self.assertEqual(before,self.r.audit())
        self.assertEqual(self.separate('leave',self.desk,b+'asked')['copies'],2)
        self.operator('reconcile',out='heard')
        self.assertEqual(self.s()['no']['own'][self.k('a')],digest(act))

    def test_ask_to_collection_from_separate_cli_files_without_a_private_vote_in_the_request(self):
        self.d.enroll()
        b=self.base
        caller=self.k('requester')
        request=self.body('actual',delay=8600,window=160000)
        row,=request['batch']
        self.put('order',request)
        def draft(*fields,out,reject=False):
            return self.invoke('draft',b+'pins',*fields,out=out,reject=reject)
        mandate=draft('place',b+'order',caller,'unused',str(wall()+130000),out='place')
        self.invoke('sign',b+'requester.key','attention',b+'place','--by',caller,
                    '--expect',digest(mandate),out='ticket',passwords=[self.unlock('requester')])
        draft('ask',b+'order',self.k('other'),caller,b+'ticket',out='swap',reject=True)
        draft('ask',b+'order',caller,caller,b+'ticket',out='request')
        answer=self.deliver('requester','ask','request','packet')
        pair=(b+'packet',b+'packet.reply')
        request_id=digest(self.fetch('packet'))
        self.assertEqual(answer['ask'],request_id)
        data=draft('reserve',*pair,out='reservation')
        self.assertEqual(data,dict(ask=request_id,basis=dict(original=digest(request))))
        self.assertFalse(self.s()['review'])
        self.assertFalse(self.s()['manifest'])
        draft('target',*pair,out='ref')
        result=self.deliver('da','review-ask','ref','seen')
        view=(b+'seen',b+'seen.reply')
        ends=row['until']+1000
        at=result['step']['timing']['firstSignAt']
        saved=self.r.audit()
        missing=self.folder/'unconnected'
        self.path.rename(missing)
        try:
            sample=draft('exercise',*view,str(at),str(ends-at),out='figure')
            self.assertTrue(sample['fitsTiming'])
            self.assertFalse(draft('exercise',*view,str(at),'1000',out='short')['fitsTiming'])
            closure=draft('close',*view,out='exitInput')
            self.assertEqual(set(closure),{'ask','review','shown'})
            draft('support',*view,self.k('a'),str(ends),out='confirm')
            draft('reserve',b+'packet',b+'seen.reply',out='substitute',reject=True)
        finally:
            missing.rename(self.path)
        self.assertEqual(self.r.audit(),saved)
        after(max(0,at+25-wall()))
        self.deliver('aCheck','confirm-choice','confirm','evidence')
        evidence=(self.k('aCheck'),b+'evidence',b+'evidence.reply')
        draft('yes',*view,self.k('a'),str(ends-1),*evidence,out='differentTime',reject=True)
        draft('yes',*view,self.k('a'),str(ends),self.k('bCheck'),*evidence[1:],out='otherKey',reject=True)
        draft('yes',*view,self.k('a'),str(ends),*evidence,out='decision')
        yes=self.deliver('da','yes','decision','vote')
        self.assertEqual(yes['delivery'],'unconfirmed')
        self.assertEqual(self.s()['entries'],[])
        confirmed=self.deliver('requester','commit','reservation','reserved')
        self.assertEqual(confirmed['effect'],'none yet')
        self.assertEqual(confirmed['rows'],[row['id']])
        self.put('read',dict(row=row['id']))
        self.deliver('recipient','read-shelf','read','before','refused')
        setup=('entry',*pair,b+'reserved',b+'reserved.reply')
        draft(*setup,'outside',out='wrongItem',reject=True)
        presentation=draft(*setup,row['id'],out='handoff')
        self.assertEqual(presentation,dict(row=row['id'],content=digest(row),ask=request_id))
        after(max(0,row['earliest']+25-wall()))
        self.deliver('courier','deliver','handoff','entered')
        content=self.deliver('recipient','read-shelf','read','after')
        self.assertEqual(content['content'],row['text'])
        self.assertEqual(self.operator('audit',out='checkedDisk')['localEntries'],1)

    def test_cli_reads_a_signed_personal_copy_pauses_and_resumes_while_the_desk_is_away(self):
        self.d.enroll()
        subject=self.fact('Local correction and its context.')
        self.dispute(subject)
        self.fact('unrelated wording')
        self.put('question',dict(since=0,sections=['statements'],order='forward'))
        self.deliver('a','account','question','reading')
        self.put('select',dict(order=[['statements',0,'text']],pace=5))
        b=self.base
        args=('read-account',b+'pins',b+'reading',b+'reading.reply')
        pw=self.unlock('a')
        other=self.unlock('b')
        phrase=secrets.token_urlsafe(20)
        before=self.r.audit()
        missing=self.folder/'offline'
        self.path.rename(missing)
        try:
            chosen=(b+'a.key',b+'select')
            page=self.invoke(*args,*chosen,'--save',b+'directions',out='start',
                             passwords=(pw,phrase,phrase))
            self.assertTrue(page['paused'] and page['saved'])
            self.assertFalse(page['historyChecked'] or page['authority'])
            one,=page['portions']
            self.assertEqual(one['words'],'Local')
            self.assertIn('not a live feed',one['dated'])
            self.assertTrue(one['qualifications'])
            self.assertNotIn(b'unrelated wording',encode(page))
            self.assertEqual(page['head'],page['direction'])
            self.assertNotIn(page['head'].encode(),private_read(self.folder/'directions'))
            self.put('next',dict(resume=page['direction']))
            next_args=(*args,b+'a.key',b+'next','--history',b+'directions')
            self.invoke(*next_args,out='nohead',reject=True)
            self.invoke(*next_args,'--head',digest('other'),out='wronghead',
                        passwords=(pw,phrase),reject=True)
            self.invoke(*args,b+'b.key',b+'select',out='other',passwords=(other,),reject=True)
            self.invoke(*args,*chosen,'--save',b+'bad',out='bad',reject=True)
            self.invoke(*args,*chosen,'--save',b+'directions',out='repeat',reject=True)
            rest=self.invoke(*next_args,'--head',page['head'],out='end',passwords=(pw,phrase))
            last,=rest['portions']
            self.assertTrue(rest['historyChecked'])
            self.assertFalse(rest['paused'] or rest['saved'] or rest['authority'])
            self.assertEqual(last['words'],' correction and its context.')
            self.assertEqual(last['qualifications'],one['qualifications'])
            self.assertFalse(self.path.exists())
        finally:
            missing.rename(self.path)
        self.assertEqual(self.r.audit(),before)

    def test_keeper_can_compare_only_the_sealed_file_at_the_command_line(self):
        from authority.custody import preserve
        self.d.enroll()
        act=self.packet('a','no',line='own')
        receipt=self.r.response(act)['body']['result']['personalReceipt']
        ticket=preserve(self.folder/'deposit',self.r,self.d.keys['a'],
                        [receipt,dict(status='draft',value='A private direction.')])
        expected=ticket['body']['sealed']
        before=self.r.audit()
        for fingerprint,ok in [(expected,True),(digest(ticket),False)]:
            view=self.separate('check-custody',self.base+'deposit',fingerprint)
            self.assertEqual(view,dict(matches=ok,authority=False))
        self.assertEqual(self.r.audit(),before)

    def test_a_large_real_reply_can_be_read_offline_and_compared_without_refiling_it(self):
        from authority.codec import MAX_BYTES, Invalid
        from authority.record import STORED_BYTES, Register
        from authority.reading import Reading
        self.d.enroll()
        premises=[self.fact(str(i)+'🌱'*4060) for i in range(6)]
        request=self.body('papers',batch=9,premises=premises,delay=60000,window=200000)
        self.approve(request)
        packet=self.packet('a','account',since=0,sections=['rows'],order='forward')
        reply=self.r.response(packet)
        self.assertEqual(reply['body']['status'],'ok')
        self.assertGreater(len(encode(reply)),MAX_BYTES)
        self.assertEqual(len(reply['body']['result']['sections']['rows']),9)
        query=self.put('question',packet)
        large=self.put('answer',reply)
        self.invoke('show',large,out='too_large',reject=True)
        checked=subprocess.run([sys.executable,'-B','-m','authority','verify',self.desk,large,
                    '--for',query,'--pins',self.base+'pins'],cwd=HOME,capture_output=True,
                    stdin=subprocess.DEVNULL,start_new_session=True,timeout=30)
        self.assertEqual(checked.returncode,0,checked.stderr)
        evidence=parse(checked.stdout,STORED_BYTES)
        self.assertEqual(evidence['body'],reply['body'])
        self.assertEqual(evidence['bodyDigest'],digest(reply['body']))
        before=self.r.audit()
        where=self.put('one',dict(order=[['rows',7,'row']]))
        pw=self.unlock('a')
        page=self.invoke('read-account',self.base+'pins',query,large,self.base+'a.key',where,
                         out='portion',passwords=(pw,))
        self.assertEqual(page['portions'][0]['words'],'papers-7')
        self.assertFalse(page['authority'] or page['paused'])
        self.assertEqual(self.r.audit(),before)
        edition=digest(packet)
        for what,match in [(evidence['bodyDigest'],True),(digest(reply),False)]:
            result=self.act('a','check-telling',edition=edition,bodyDigest=what)
            self.assertEqual(result,dict(edition=edition,matched=match,attribution=False,authority=False))
        self.act('b','check-telling','refused',edition=edition,bodyDigest=evidence['bodyDigest'])
        self.assertFalse(self.s().get('tellingChallenges'))
        key=self.d.keys['a']
        personal=Reading(self.r.pins,packet,reply,key)
        order=[['rows',7],['rows',4],['rows',7]]
        with patch('authority.reading.PAGE_BYTES',2000):
            with self.assertRaises(Invalid):
                personal.read(key,[*order,['rows',10]])
            current=personal.read(key,order)
            parts=current['portions'][:]
            while current['paused']:
                self.assertLess(len(parts),len(order))
                current=personal.read(key,resume=current['direction'])
                self.assertEqual(len(current['portions']),1)
                parts.extend(current['portions'])
            self.assertEqual([r['selection'] for r in parts],order)
            self.assertEqual([parse(r['words'])['row'] for r in parts],['papers-7','papers-4','papers-7'])
        self.assertEqual(Register(self.path,self.d.pw).audit(),self.r.audit())
