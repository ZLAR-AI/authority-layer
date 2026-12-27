"""A private stop and a separate, explicit inquiry at this destination."""
from sqlite3 import Error as StorageError

from .codec import digest, identifier, require, verifies, wall, Invalid, Unavailable, encode, parse
from .kernel import operation, need, add_motion, notice
from .record import valid_packet
from .faces import utc, snapshot

ACCESS = ('stop-status', 'motion', 'stop', 'raise-failure', 'dispute', 'report')
SNAP = 'This is not a live feed. Ask for changes since a position in your account.'
WORDS = {
    'unconfirmed': 'The destination has not confirmed. The effect could still land.',
    'entered': 'The item entered the local collection.',
    'expired': 'The entry window passed. The local collection released the item without entry.',
    'released': 'The local collection released the reservation without entry.',
    'closed': 'This request closed without a commitment. It cannot enter the collection.',
    'prevented': 'The destination received your stop and confirms this item will not enter.',
}


def reply_for(reply, issuer, book, reference):
    return (verifies(reply, issuer, 'caller-reply') and
            reply['body'].get('request') == reference and
            reply['body'].get('book') == book and
            reply['body'].get('status') == 'ok')


class StopScreen:
    """Opening, signing and reading the signature use no service or register.

    A loose deadline supplied by a caller cannot establish the approved window.
    For that, use a locally held review and the receiver key pinned at enrollment.
    """
    def __init__(self, book, line, cutoff=None):
        self.book, self.line = book, line
        self.cutoff = self.review = self.row = self.signer = self.issuer = self.scope = None

    @classmethod
    def from_line(cls,pins,line,activation=None):
        """A known line needs no new ask or online lookup. Scope requires evidence."""
        from .client import check_pins
        from .terms import LOCAL
        from .protection import refusal_scope
        check_pins(pins)
        require(identifier(line),'name a line')
        screen=cls(pins['book'],line)
        if activation is None:
            return screen
        require(verifies(activation,pins['services'][0],'caller-reply'),'signed activation required')
        b=activation['body']
        require(b.get('book')==screen.book and b.get('status')=='ok'
                and b.get('reason')=='local arrangement recorded' and b['result'].get('scope')==LOCAL,
                'need a successful activation here')
        claims=b['result']['coverage']
        require(line in claims['obligations'],'line outside this arrangement')
        paths={k:{'paths':v} for k,v in claims['obligations'].items()}
        scope=refusal_scope({'lines':paths,'uncovered':claims['excluded']},line)
        scope.update(when='At activation. Current standing and delivery are unknown.',
                     arrangement=b['result']['arrangement'])
        screen.scope=encode(scope)
        return screen

    @classmethod
    def from_review(cls, pins, request, reply, row):
        book, issuer = pins['book'], pins['services'][0]
        require(valid_packet(request, book) and request['body']['op'] == 'review-ask'
                and reply_for(reply, issuer, book, digest(request)), 'own signed review required')
        result = reply['body']['result']
        view = result['view']
        window = next((x for x in view['windows'] if x['row'] == row), None)
        require(window and result['review'] == digest(request), 'row outside the signed review')
        screen = cls(book, view['line'])
        scope=view['refusalScope']
        require(scope['line']==screen.line and view['offer']['path'] in scope['covered']
                and view['offer']['path'] not in scope['outside'],'inconsistent scope')
        screen.scope=encode(scope)
        screen.row, screen.cutoff = row, window['lastPossibleEntry']
        screen.review, screen.signer, screen.issuer = result['review'], request['by'], issuer
        return screen

    def limits(self):
        return {'scope':parse(self.scope) if self.scope else {
                    'line':self.line,'wording':'No verified list of covered paths is present.'},
                'deliveryWindowEnds':utc(self.cutoff) if self.cutoff else None}

    def open(self):
        return {**self.limits(),'button':'Stop the next action', 'question':'How does this work?',
                'entry':'A stop received before local entry applies. Travel is not guaranteed.',
                'row':self.row, 'effectUntil':self.cutoff, 'access':list(ACCESS)}

    def sign(self, key):
        require(self.signer is None or key.pub==self.signer,'use your own reviewed instrument')
        return key.act(self.book, 'stop', {'line':self.line})

    def signed_view(self, act):
        require(valid_packet(act, self.book) and act['body']['op'] == 'stop' and
                act['body']['data'] == {'line':self.line} and
                (self.signer is None or self.signer == act['by']), 'wrong act')
        when = wall()
        return {**self.limits(),'signed':('Your no took effect when you signed. The review identifies this key. '
                          'The desk still has to check its standing.' if self.signer else
                          'Signature verified. This copy cannot establish your standing.'),
                'when':act['body']['at'], 'asOf':when, 'dated':'Private copy as of '+utc(when)+'. '+SNAP, 'stop':digest(act), 'row':self.row,
                'delivery':WORDS['unconfirmed'], 'state':'unconfirmed', 'access':list(ACCESS),
                'effectUntil':self.cutoff, 'warning':SNAP, 'evidence':None}

    def inquiry(self,key,act,claimed=None):
        self.signed_view(act)
        require(self.review and key.pub==self.signer,'use your signed review')
        return key.act(self.book,'stop-status',dict(line=self.line,row=self.row,review=self.review,
                                                   stop=digest(act),claimed=claimed))

    def answer(self,act,query,reply):
        """Read the exact dated answer offline. This is never a fresh poll."""
        local=self.signed_view(act)
        require(self.review and valid_packet(query,self.book) and query['by']==self.signer
                and query['body']['op']=='stop-status','expected the signed personal inquiry')
        data=query['body']['data']
        require(data==dict(line=self.line,row=self.row,review=self.review,stop=digest(act),
                           claimed=data.get('claimed')),'different inquiry')
        if not reply_for(reply,self.issuer,self.book,digest(query)):
            return local
        result=reply['body']['result']
        if not (reply['body'].get('reason')=='local entry evidence' and type(result) is dict
                and result.get('row')==self.row and result.get('stop')==digest(act)
                and result.get('effectUntil')==self.cutoff and type(result.get('state')) is str
                and result['state'] in WORDS and type(result.get('recordedStop')) is bool
                and type(result.get('asOf')) is int and 0<=result['asOf']<253402300800000
                and result.get('dated')==snapshot(result['asOf']) and result.get('warning')==SNAP):
            return local
        if result['recordedStop']:
            local['signed']='Your no took effect when you signed.'
        return {**local,**result,'evidence':reply}

    def check(self, key, act, respond, claimed=None):
        """One deliberate read. Only a reply to this signed inquiry can change the display.

        Send the stop through its own entrance. This read discloses only a reference
        to it and never submits the act or silently resends it.
        """
        local = self.signed_view(act)
        query=self.inquiry(key,act,claimed)
        try:
            # A transport can retain or change its input. Compare the signed
            # answer to the exact question still held by the person.
            reply = respond(parse(encode(query)))
        except (Invalid, Unavailable, OSError, StorageError):
            return local
        return self.answer(act,query,reply)


def prior_claim(c, subject):
    claim = c.d['claimed']
    if claim is None:
        return None, None
    if type(claim) is str:
        need(claim in WORDS and claim != 'unconfirmed', 'name the reported final claim')
        return claim, None
    need(verifies(claim, c.s['pins']['services'][0], 'caller-reply'), 'unverified account')
    body = claim['body']
    prior = body.get('result')
    need(body.get('book') == c.book and body.get('status') == 'ok' and
         body.get('reason') == 'local entry evidence' and type(prior) is dict
         and prior.get('subject') == subject and prior.get('state') in WORDS
         and prior.get('row') == c.d['row'] and prior.get('stop') == c.d['stop'],
         'a signed answer about this exact stop and item is required')
    return prior['state'], digest(claim)


def first_unconfirmed(c, subject, state, end):
    """Retain the first dated answer, even after the destination records an entry."""
    for event in c.s['events']:
        if event['kind'] == 'delivery unconfirmed' and event['subject'] == subject:
            return event['reading']
    if state == 'unconfirmed':
        reading = dict(request=c.request, asOf=c.now, state=state, delivery=WORDS[state],
                       effectUntil=end, clockEstablishedLocally=c.clock)
        c.note('delivery unconfirmed', subject=subject, reading=reading)
        return reading


def destination_breach(c, who, evidence, observed):
    """A restored copy can contradict a signed assurance. Keep both records."""
    subject, row = evidence['subject'], evidence['row']
    events = [event for event in c.s['events'] if event.get('subject') == subject]
    for event in events:
        if event['kind'] == 'destination breach':
            return event['finding']
    for event in events:
        if event['kind'] != 'signed prevention':
            continue
        proof = event['answer']
        answer = proof['body']['result']
        # Compare the promise itself with entry. Its later presentation on this
        # branch does not move the promise, or prove when a stop was sent.
        if not (c.clock and answer['clockEstablishedLocally'] and answer['recordedStop']
                and answer['signedAt'] == observed['at'] and answer['recall'] == evidence['recall']
                and max(answer['asOf'], answer['receivedAt'], answer['dispositionAt'])
                    + c.tol < evidence['dispositionAt']):
            continue
        finding = dict(against=evidence['destination'], row=row, stop=evidence['stop'],
                       signedAt=observed['at'], confirmation=proof, enteredAt=evidence['dispositionAt'],
                       receivedHereAt=observed['received'],
                       wording='The destination breached its signed promise to prevent this entry. '
                               'The two records disagree about when it received your stop.')
        c.note('destination breach', subject=subject, finding=finding)
        notice(c.s, who, 'destination breach', c.now, row=row, stop=evidence['stop'],
               confirmation=digest(proof), wording=finding['wording'])
        add_motion(c.s, who, 'destination breach', c.now, row=row, reference=c.request)
        return finding


def entry_account(c, who, evidence, observed, sequence):
    """Attribute the entry. A signed time alone proves neither dispatch nor a broken promise."""
    from .protection import SIGNING_ORDER, entry_use
    evidence.update(destination=c.s['pins']['services'][0], transmissionEstablished=False,
                    **entry_use(c.s,c.s['manifest'][evidence['row']]))
    if not observed:
        evidence['delivery'] += ' This desk has no record of receiving this stop.'
        return
    relation = evidence['stopComparedToEntry']
    if relation is None:
        return
    evidence['timingBasis'] = SIGNING_ORDER[relation]
    if sequence < observed['seq']:
        evidence['timingBasis'] += ' This desk recorded the entry before your stop.'
    evidence['timingBasis'] += ' This record cannot show when the stop was sent.'
    evidence['delivery'] += ' ' + evidence['timingBasis']
    if relation != 'earlier' or sequence >= observed['seq']:
        return
    evidence['breach'] = destination_breach(c, who, evidence, observed)
    if evidence['breach']:
        evidence['delivery'] += ' ' + evidence['breach']['wording']


@operation('stop-status')
def status(c):
    """Establish the act, confirmation of copies and local entry independently."""
    from .account import personal_warnings
    c.expect('line row review stop claimed')
    who = c.holder(active=False)
    s = c.s
    line, row, review, stop = (c.d[k] for k in ('line','row','review','stop'))
    need(all(identifier(x) for x in (row, review, stop)), 'own references required')
    inquiry = s['review'].get(review)
    need(inquiry and inquiry['kind'] == 'offer' and inquiry['person'] == who
         and inquiry['view']['line'] == line, 'your review required')
    window = next((x for x in inquiry['view']['windows'] if x['row'] == row), None)
    need(window, 'outside the reviewed item')
    subject = digest([c.book, who, line, review, row, stop])
    previous, prior = prior_claim(c, subject)
    observed = s['authority'].get(stop)
    if not (observed and observed['kind'] in ('no','stop') and
            observed['owner'] == who and observed['line'] == line):
        observed = None
    promise = s['manifest'].get(row)
    end = window['lastPossibleEntry']
    state, completed, sequence, relation = 'unconfirmed', None, None, None
    if promise and promise.get('ask') == inquiry['id'] and promise['line'] == line:
        if row in s['done']:
            entry = s['entries'][s['done'][row]]
            completed, sequence = entry['at'], entry['seq']
            if entry['kind'] == 'fulfilled':
                state = 'entered'
                if observed:
                    relation = next((e['stopComparedToEntry'] for event in s['chronology']
                                     if event['act'] == stop for e in event['entries']
                                     if e['row'] == row), None)
            elif entry['kind'] == 'released':
                if observed and observed['seq'] == sequence and entry['why'] == 'stopped':
                    state = 'prevented'
                elif entry['why'] == 'expired at receiver' and c.passed(end):
                    state = 'expired'
                else:
                    state = 'released'
    else:
        reviewed = s['asks'][inquiry['id']]
        if reviewed['state'] == 'closed' and reviewed['commitment'] is None:
            completed = reviewed['closedAt']
            state = 'prevented' if observed and reviewed.get('closedBy') == stop else 'closed'
    compatible = previous == 'released' and state in ('prevented', 'expired')
    corrections = [x for x in s['corrections'] if x.get('kind') == 'stop display correction'
                   and x['subject'] == subject]
    known = prior and any(x['priorReply'] == prior and x['established'] == state for x in corrections)
    if previous and previous != 'unconfirmed' and previous != state and not compatible and not known:
        reason = ('The earlier signed answer conflicts with this record. Investigate both copies.'
                  if prior else 'The reported display is unsupported by this record.')
        event = dict(kind='stop display correction', at=c.now, subject=subject, act=c.request,
                     reported=previous, priorReply=prior, established=state, wording=reason)
        if prior:
            event['reportedAt'] = c.d['claimed']['body']['result']['asOf']
            if ('entered' in (state,previous) or state=='unconfirmed' and previous=='prevented'):
                from .account import different_record
                different_record(c,inquiry['id'],row,c.d['claimed'],state)
            if previous == 'prevented' and not any(x['priorReply'] == prior for x in corrections):
                c.note('signed prevention', subject=subject, answer=c.d['claimed'])
        s['corrections'].append(event)
        corrections.append(event)
        notice(s, who, 'stop display corrected', c.now, row=row, correction=event)
        add_motion(s, who, 'stop display corrected', c.now, row=row, reference=c.request)
    reference = row if promise and promise.get('ask') == inquiry['id'] else inquiry['id']
    challenges = personal_warnings(s, reference, who)
    if observed:
        challenges.extend(personal_warnings(s, stop, who))
    evidence = {'state':state, 'delivery':WORDS[state], 'subject':subject,
                'asOf':c.now, 'warning':SNAP, 'access':list(ACCESS), 'row':row, 'stop':stop,
                'effectUntil':end, 'recall':window, 'dispositionAt':completed,
                'committed':s['asks'][inquiry['id']]['commitment'] is not None,
                'clockEstablishedLocally':c.clock, 'latestCertainTime':c.low-c.tol if c.clock else None,
                'recordedStop':bool(observed), 'signedAt':observed['at'] if observed else None,
                'receivedAt':observed['received'] if observed else None,
                'copies':s['confirmations'].get(stop) if observed else None,
                'stopComparedToEntry':relation, 'corrections':corrections,
                'firstUnconfirmed':first_unconfirmed(c, subject, state, end),
                'challenges':challenges, 'breach':None}
    if state == 'entered':
        entry_account(c, who, evidence, observed, sequence)
    other=sorted({r['there'] for r in s.get('differentRecords',{}).values()
                  if r['ask']==inquiry['id'] and r['row']==row})
    if other:
        evidence.update(localDisposition=state,otherSignedAnswers=other,combinedCount=None)
        if state!='entered':
            evidence['state']='unconfirmed'
            evidence['delivery']='This copy cannot establish non-delivery.'
        evidence['delivery']+=' The destination signed incompatible answers. The difference is unresolved.'
    c.set('local entry evidence', **evidence)
