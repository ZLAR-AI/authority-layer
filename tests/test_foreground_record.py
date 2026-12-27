from authority.codec import digest, encode, wall
from authority.foreground import observe, open_task
from .common import Live, after


class AccessRecord(Live):
    def configure(self,t):
        t['limits'].update(maximum=900000,review=600000,fresh=600000)

    def pair(self,task,blocked=False):
        def obstruct(name):
            return {**open_task(name),'reached':False,'requestsShown':1}
        return dict(line='own',quiet=observe(open_task,task),
                    busy=observe(obstruct if blocked else open_task,task))

    def test_signed_yes_binds_the_reviewed_access_state_and_an_exact_resolution(self):
        request=self.body(delay=520000,window=610000)
        item=self.offer(request)
        old=self.act('da','review-ask',ask=item)
        self.assertEqual(old['view']['accessStatus']['state'],'unreported')
        after(max(0,old['step']['earliest']+10-wall()))
        choice=dict(ask=item,review=old['review'],shown=digest(old['view']),
                    until=request['batch'][0]['until']+5000)
        self.d.guard('a','yes',old['review'],choice)
        early=self.packet('da','yes',**choice)
        report=self.act('a','access-comparison',**self.pair('statement',True))
        ref=report['record']
        self.send(early,'held')
        self.assertEqual(self.d.last['reason'],'presentation changed')
        self.assertFalse(self.s()['asks'][item]['votes'])
        self.vote(item,request)
        before=self.s()['asks'][item]['votes'][self.k('a')]['act']
        first=self.s()['authority'][before]['context']
        self.assertEqual(first['accessStatus'],report['accessStatus'])
        self.assertEqual(first['conditions'],ref)
        resolved=self.act('da','resolve-obstruction',condition=ref,**self.pair('statement'))
        self.vote(item,request)
        after_vote=self.s()['asks'][item]['votes'][self.k('a')]['act']
        second=self.s()['authority'][after_vote]['context']
        self.assertEqual(second['accessStatus']['lastResolution'],resolved['record'])
        self.assertEqual(second['accessStatus']['state'],'resolution reported')
        self.assertIsNone(second['conditions'])
        self.assertEqual(self.s()['authority'][before]['context'],first)
        data=self.act('a','account',since=0,sections=['obstruction','acts'],order='forward')['sections']
        self.assertEqual([r['act'] for r in data['obstruction']],[ref,resolved['record']])
        self.assertEqual(data['obstruction'][1]['resolves'],ref)
        links={x['id']:x['accessCondition'] for x in data['acts']}
        self.assertEqual(links[before],ref)
        self.assertIsNone(links[after_vote])
        self.assertFalse(self.s()['manifest'])

    def test_clean_samples_and_other_tasks_cannot_erase_open_pressure(self):
        report=lambda task:self.act('a','access-comparison',**self.pair(task,True))['record']
        old=report('copy')
        other=report('folder')
        current=report('copy')
        quiet=self.act('da','access-comparison',**self.pair('copy'))
        self.assertEqual(quiet['accessStatus']['open'],[other,current])
        for signer,ref,task,blocked in [('b',current,'copy',False),('a',old,'copy',False),
                                       ('a',current,'copy',True),('a',current,'folder',False)]:
            self.act(signer,'resolve-obstruction','refused',condition=ref,**self.pair(task,blocked))
        one=self.act('a','resolve-obstruction',condition=current,**self.pair('copy'))
        self.assertEqual(one['accessStatus']['open'],[other])
        self.assertEqual(one['accessStatus']['condition'],other)
        self.act('a','resolve-obstruction','refused',condition=current,**self.pair('copy'))
        two=self.act('a','resolve-obstruction',condition=other,**self.pair('folder'))
        self.assertFalse(two['accessStatus']['open'])
        history=self.act('a','account',since=0,sections=['obstruction'],order='forward')['sections']
        self.assertEqual(history['obstruction'][2]['updates'],old)
        self.assertEqual([x['resolves'] for x in history['obstruction'] if 'resolves' in x],[current,other])
        raw=self.r.response(self.packet('operator','service-summary'))['body']['result']
        self.assertEqual((raw['comparisons'],raw['blocked']),(6,3))
        for key in (self.k('a'),current,old,other,'copy','folder'):
            self.assertNotIn(key.encode(),encode(raw))
