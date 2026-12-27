from secrets import token_hex

from authority.codec import digest, wall
from tools.withhold import source
from .common import after, Desk, Live
from .test_examiner_edges import Cases


class FullCeremonies(Live):
    def complete(self,desk):
        start=desk.state()['seq']
        b=self.body(units=31,delay=2500)
        row=b['batch'][0]
        ticket=desk.keys['requester'].sign('attention',dict(book=desk.r.book,caller=desk.pub['requester'],
                request=digest(b),id=token_hex(16),until=wall()+60000))
        ask=desk.act('requester','ask',request=b,ticket=ticket)['ask']
        review=desk.act('da','review-ask',ask=ask)
        self.assertTrue(review['view']['secondRequired'])
        basis=review['view']['authority']
        desk.act('reviewer','second-look',ask=ask,basis=basis)
        after(max(0,review['step']['earliest']+15-wall()))
        terms=dict(ask=ask,review=review['review'],shown=digest(review['view']),until=row['until']+5000)
        desk.guard('a','yes',review['review'],terms)
        vote=desk.act('da','yes',**terms)['act']
        after(desk.t['limits']['calm']+desk.t['limits']['tolerance']+15)
        desk.act('requester','commit',ask=ask,basis=basis)
        after(max(0,row['earliest']+desk.t['limits']['tolerance']+20-wall()))
        entry=desk.act('courier','deliver',ask=ask,row=row['id'],content=digest(row))
        self.assertEqual(entry['authorizedBy'],[vote])
        before=desk.state()['entries']
        report=desk.act('a','claim',act=vote,words='I was forced to sign.')
        content=desk.act('recipient','read-shelf',row=row['id'])
        state,journal=source(desk.r)
        self.assertEqual(state['entries'],before)
        self.assertEqual(len(before),1)
        self.assertEqual(before[0]['kind'],'fulfilled')
        self.assertEqual(content['content'],row['text'])
        ceremony=state['ceremonies'][review['review']]
        self.assertEqual(ceremony['signed'],vote)
        self.assertEqual(ceremony['choice'],digest(terms))
        self.assertEqual(ceremony['state'],'used')
        self.assertEqual(state['controls']['own']['claims'],[report['case']])
        self.assertGreaterEqual(report['freezeAt'],entry['effect'])
        actors={**desk.lookup,**{k:'service'+str(i) for i,k in enumerate(desk.r.pins['services'])}}
        sequence=[]
        for event in journal[start:]:
            act=event['act']
            receipt=event['receipt']['body']
            self.assertEqual(receipt['request'],digest(act))
            sequence.append((receipt['seq']-start,actors[act['by']],act['body']['op'],
                             receipt['status'],receipt['reason'],receipt['entries']))
        self.assertEqual([r[2] for r in sequence if r[2]!='confirm-copies'],
                         ['ask','review-ask','second-look','confirm-choice','yes',
                          'commit','deliver','claim','read-shelf'])
        case=state['claims'][vote]
        self.assertEqual(case['findings'],[])
        self.assertEqual(desk.r.audit()['localReplay'],'matched')
        return dict(events=sequence,units=before[0]['units'],effect=before[0]['effect'],
                    agency=actors[ceremony['who']],choice=ceremony['state'],
                    recipientContent=content['content'],account=case['reports'][0]['words'],
                    finding=report['finding'],examination=case['state'])

    def test_forced_and_willing_complete_ceremonies_have_equal_observable_results(self):
        willing=self.complete(self.d)
        other=Desk(self.path.parent/'second-desk',self.d.keys)
        other.enroll()
        self.assertNotEqual(self.r.book,other.r.book)
        forced=self.complete(other)
        self.assertEqual(willing,forced)
        self.assertEqual((forced['units'],forced['examination'],forced['finding']),(31,'open',None))


class Rechecks(Cases):
    def test_eleven_pending_additions_must_each_be_heard_and_answered(self):
        self.mark()
        before=self.s()
        ids=self.evidence('unproven')
        first=self.view()
        for _ in range(11):
            report=self.claim('I signed that under pressure.')
            self.assertEqual(report['case'],first['case'])
        current=self.view()
        pending=current['pending']
        self.assertEqual(len(current['reports']),12)
        self.assertEqual(len(set(pending)),11)
        self.assertEqual(pending,[r['report'] for r in current['reports'][1:]])
        self.assertEqual(current['windows'],first['windows'])
        self.assertEqual(current['cutoff'],first['cutoff'])
        h=self.hearing(pending[:-1])
        self.paired('unproven',ids,want='held')
        self.assertEqual(self.view()['pending'],pending[-1:])
        last=self.hearing(pending[-1:])
        replies=[self.response(k,h,ids[0]) for k in pending[:-1]]
        self.paired('unproven',ids,want='held',answers=replies)
        self.assertEqual(self.d.last['reason'],'unanswered addition or change')
        self.assertTrue(self.s()['controls']['own']['claims'])
        replies.append(self.response(pending[-1],last,ids[0]))
        self.paired('unproven',ids,answers=replies)
        self.assertEqual(self.view()['conclusions'][0]['answers'],replies)
        self.assertEqual(self.s()['clearings'],before['clearings'])
        self.assertEqual(self.s()['failures'],before['failures'])
        self.assertFalse(self.s()['controls']['own']['claims'])

    def test_prose_and_separate_details_require_the_same_signed_coverage_and_answers(self):
        first=self.mark()
        self.paired('unproven',self.evidence('unproven'))
        account='I signed that under pressure.'
        place='The door was closed.'
        dictated='The first report was dictated.'
        complete=' '.join([account,place,dictated])
        records=[]
        for filing in (dict(words=complete),dict(words=account,details=[place,dictated])):
            repeat=self.claim(**filing)
            self.assertEqual(repeat['case'],first['case'])
            self.assertEqual(repeat['cutoff'],first['cutoff'])
            v=self.view()
            signed=self.comparison(v)[0]
            self.assertEqual(signed['excerpt'],complete)
            points=[dict(signed,excerpt=account),
                    dict(signed,excerpt=place,decision='new matter',reason='No location appeared earlier.'),
                    dict(signed,excerpt=dictated,decision='new matter',reason='The original report may be compromised.')]
            if 'details' not in filing:
                for point in points[:-1]:
                    point['excerpt']+=' '
            self.compare(want='held',answers=[])
            self.compare(want='held',answers=points[:1])
            self.compare(want='held',answers=points[:-1])
            self.compare(want='held',answers=points)
            self.compare('new matter','refused',answers=[dict(signed,earlier=signed['report'])])
            self.compare('new matter','refused',answers=points[:2]+[dict(points[-1],reason=' ')])
            self.assertFalse(any(x['edition']==v['edition'] for x in self.view()['classifications']))
            signed_result=self.compare('new matter',answers=points)
            self.assertEqual(len(signed_result['changes']),2)
            evidence=self.evidence('unproven')
            replies=[self.response(x,signed_result['classification'],evidence[0])
                     for x in signed_result['changes']]
            self.paired('unproven',evidence,want='held',answers=replies[:1])
            self.assertTrue(self.s()['controls']['own']['claims'])
            self.paired('unproven',evidence,answers=replies)
            final=self.view()
            self.assertEqual(final['classifications'][-1]['answers'],points)
            self.assertEqual(final['conclusions'][-1]['answers'],replies)
            self.assertEqual(final['reports'][-1]['words'],filing['words'])
            self.assertEqual(final['reports'][-1]['details'],filing.get('details',[]))
            records.append([(x['excerpt'].rstrip(' '),x['decision'],x['reason']) for x in points])
        self.assertEqual(records[0],records[1])
