from copy import deepcopy
from secrets import token_urlsafe
from unittest.mock import patch

from authority import work
from authority.codec import Invalid, digest, encode
from authority.kernel import decide
from authority.record import sample, valid_packet
from authority.routing import compare_wait_pace, wait_counts
from authority.screen import StopScreen
from tests.common import Live
from tools.withhold import source


class WaitDifferential(Live):
    def relay(self,ask):
        secret=token_urlsafe(32)
        self.act('a','wait-channel',ask=ask,secretHash=digest(secret))
        return self.packet('stranger','wait',ask=ask,secret=secret)

    def delivery(self,ask,row):
        return self.packet('courier','deliver',ask=ask,row=row['id'],content=digest(row))

    def detached(self,state,packet,clocks):
        self.assertTrue(valid_packet(packet,self.r.book))
        branch,result,_=decide(deepcopy(state),packet,clocks[0],clocks,None)
        return branch,result

    def test_private_wait_count_excludes_attempts_and_the_original_yes_cannot_waive_a_hold(self):
        body=self.body('signal','counter',delay=12000)
        ask=self.approve(body,by=('da','db'))
        relay=self.relay(ask)
        before=self.s()
        row=body['batch'][0]
        def attempt():
            answer=self.r.response(self.delivery(ask,row))['body']
            return (answer['status'],answer['reason'],answer['result'])
        quiet=attempt()
        self.assertEqual(quiet,('held','held',{}))
        self.act('stranger','wait','refused',ask=ask,secret=token_urlsafe(32))
        self.assertEqual(wait_counts(self.s()),{'waits':0})
        first=self.send(relay)
        self.send(relay,'refused')
        self.assertEqual(wait_counts(self.s()),{'waits':1})
        second=self.send(self.relay(ask))
        self.assertEqual(first['until'],second['until'])
        self.assertEqual(attempt(),quiet)
        self.act('a','proceed','refused',ask=ask,wait=first['wait'])
        yes=before['asks'][ask]['votes'][self.k('a')]['act']
        self.act('a','proceed','refused',ask=ask,wait=second['wait'],waiver=yes)
        self.act('b','proceed','refused',ask=ask,wait=second['wait'])
        for purpose in ('pricing','reluctance','presentation','waiver'):
            self.act('a','refusal-use','refused',line='north',purpose=purpose)
        self.act('operator','service-summary','refused',person=self.k('a'))
        self.act('operator','service-summary','refused',waits=True)
        peer=self.r.response(self.packet('b','account',since=0,sections=['notices'],order='forward'))
        self.assertEqual(peer['body']['status'],'ok')
        for token in ('wait received',first['wait'],second['wait'],self.k('a')):
            self.assertNotIn(token.encode(),encode(peer['body']['result']))
        paused=self.s()
        self.assertEqual(wait_counts(paused),{'waits':2})
        self.assertEqual(paused['asks'][ask]['pauses'][self.k('a')]['id'],second['wait'])
        self.assertEqual(paused['asks'][ask]['votes'],before['asks'][ask]['votes'])
        for key in ('manifest','pressure','routing'):
            self.assertEqual(paused[key],before[key])
        self.assertFalse(self.act('da','proceed',ask=ask,wait=second['wait'])['extended'])
        self.assertEqual(attempt(),quiet)
        self.act('a','release',ask=ask,row=row['id'])
        self.assertEqual(wait_counts(self.s()),{'waits':2})
        self.assertEqual([e['kind'] for e in self.s()['entries']],['released'])

    def test_detached_early_completion_after_wait_is_the_services_breach_against_silent_entry(self):
        body=self.body('matched','counter',delay=3800)
        ask=self.approve(body,by=('da','db'))
        relay=self.relay(ask)
        row=body['batch'][0]
        key=row['id']
        before=self.s()
        screen=StopScreen(self.r.book,'north')
        for _ in range(10):
            screen.open()
        self.assertEqual(before,self.s())

        paused,waiting=self.detached(before,relay,sample())
        self.assertEqual(waiting['status'],'ok')
        self.assertEqual(wait_counts(paused),{'waits':1})
        early=self.delivery(ask,row)
        self.send(early,'held')
        self.assertEqual(self.d.last['reason'],'outside the approved entry window')
        _,journal=source(self.r)
        trial=next(x for x in journal if x['act']==early)
        held,refusal=self.detached(paused,early,trial['clocks'])
        self.assertEqual(refusal['status'],'held')
        self.assertEqual(refusal['reason'],'waiting inside the original recall window')
        self.assertFalse(held['entries'])

        missing=[]
        guard=work.hold
        def damaged(ok,reason='held',**detail):
            if not ok and reason in ('waiting inside the original recall window',
                                     'outside the approved entry window'):
                missing.append(reason)
                return
            guard(ok,reason,**detail)
        with patch.object(work,'hold',damaged):
            raced,result=self.detached(paused,early,trial['clocks'])
        self.assertEqual(missing,[refusal['reason'],self.d.last['reason']])
        self.assertEqual(result['status'],'ok')
        self.assertFalse(self.s()['entries'])
        self.assertLess(result['result']['effect'],waiting['result']['until'])
        evidence,=[t for t in raced['asks'][ask]['traces'] if t['kind']=='service breach']
        self.assertEqual(evidence['against'],self.r.pins['services'][0])
        self.assertEqual(evidence['breach'],'raced')
        self.assertEqual(evidence['premise']['completedEarly'],1)
        self.assertLess(evidence['premise']['latestEstimate'],row['earliest'])
        private='service entered early after your wait'
        for name in ('a','b'):
            notices=[n for n in raced['notices'][self.k(name)] if n['kind']==private]
            if name=='a':
                self.assertEqual(len(notices),1)
                self.assertFalse(notices[0]['waived'])
            else:
                self.assertFalse(notices)

        stop=screen.sign(self.d.keys['da'])
        clocks=sample()
        self.assertLess(stop['body']['at'],waiting['result']['until'])
        lost,late=self.detached(raced,stop,clocks)
        stopped,on_time=self.detached(held,stop,clocks)
        self.assertEqual((late['status'],on_time['status']),('ok','ok'))
        self.assertEqual(lost['entries'][0]['kind'],'fulfilled')
        self.assertEqual(late['result']['earlierEntries'][0]['completed'],evidence['at'])
        self.assertEqual(stopped['entries'][0]['kind'],'released')
        self.assertFalse(on_time['result']['earlierEntries'])

        entered=self.enter(ask,body)
        silent,journal=source(self.r)
        self.assertEqual(wait_counts(silent),{'waits':0})
        event=next(x for x in journal if x['receipt']['body']['request']==self.d.last['request'])
        self.assertGreaterEqual(entered['effect'],row['earliest'])
        normal,resumed=self.detached(held,event['act'],event['clocks'])
        self.assertEqual(resumed['result']['authorizedBy'],entered['authorizedBy'])
        self.assertEqual(resumed['result']['effect'],entered['effect'])
        self.assertFalse(normal['asks'][ask]['pauses'])
        ordinary=compare_wait_pace(normal,silent,key)
        self.assertEqual((ordinary['gain'],ordinary['breach'],ordinary['against']),(0,None,None))
        finding=compare_wait_pace(raced,silent,key)
        self.assertEqual(finding['metric'],evidence['premise']['metric'])
        self.assertEqual(finding['observed'],evidence['at'])
        self.assertEqual(finding['silent'],entered['effect'])
        self.assertEqual(finding['entryNoEarlierThan'],row['earliest'])
        self.assertEqual((finding['gain'],finding['breach'],finding['against']),
                         (1,'raced',self.r.pins['services'][0]))
        for signed,control in ((normal,normal),(silent,silent),(stopped,silent),(held,silent)):
            with self.assertRaises(Invalid):
                compare_wait_pace(signed,control,key)

    def test_earlier_clock_reading_releases_the_row_without_claiming_a_wait_race(self):
        body=self.body('uncertain',delay=9000)
        ask=self.approve(body)
        self.send(self.relay(ask))
        paused,journal=source(self.r)
        earlier=next(x['clocks'] for x in journal if x['act']['body']['op']=='commit')
        branch,_=self.detached(paused,self.delivery(ask,body['batch'][0]),earlier)
        self.assertFalse(branch['clock'])
        self.assertEqual([(e['kind'],e['why']) for e in branch['entries']],[('released','time failed')])
        self.assertFalse(any(t['kind']=='service breach' for t in branch['asks'][ask]['traces']))
        self.assertEqual(self.s(),paused)
        self.act('a','release',ask=ask,row=body['batch'][0]['id'])
