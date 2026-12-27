"""Last projection before signing a caller reply. Never publish the operator's receipt."""
from datetime import datetime, timezone
from .codec import digest


# The service signs an act for the person, separately from any wider disposition.
# Keep the exact private receipt intact for offline verification and storage.
_COPY = ' ownCopy personalReceipt'
_FIELDS = {
    'clear': 'state statement granted basisHistory' + _COPY,
    'reopen': 'act granted basisHistory' + _COPY,
    'protective-copy': 'line latest held epoch assumption' + _COPY,
    'yes': 'act until terms delivery' + _COPY,
    'no': 'act effective received covered outside wording earlierEntries demand newEffect repeatCost confirmation' + _COPY,
    'deliver': 'row controller kind agreement committed recall effect',
    'show-work': 'state next asOf',
    'schedule': 'schedule membership dates',
    'invite-again': 'price',
    'ask': 'ask occurrence ticket cost',
    'commit': 'commitment at recall effect rows',
    'receive-amends': 'row closed',
    'group-reminders': 'reminders',
}
_FIELDS['stop'] = _FIELDS['no']

# A dated personal reading is distinct from the exact act, fixed bulletin, or
# digest-bound display used for a subsequent signature. In particular the work
# bulletin's asOf must remain the last reporting beat, never the polling time.
_READINGS = frozenset("""
    account return-account challenge-telling check-telling account-front check-account-front one-event report inspect-report rely-report
    motion handling-account carrier-account reserve-account protective-copy exposure-notice
    my-next-slot check-slot allowance check-state check-request read-finding administration-record examination
    routing-ledger canary request-list read-comparison group-record everyone audit-equations
    declared-authority instruction-status review-span combination read-statement refusal-use
    appeal-docket appeal-room help-routes support-list escalations appointment-record
    objection-note review-basis retrieve use-record challenged-statements dependent-acts
    change-notices independence pinned withdraw-instruction confirm-instruction renew
    stop-status personal-declarations interest-record show-work ask-set answer-set return-copy closed-totals
""".split())


def _only(row, names):
    return {key:row[key] for key in names.split() if key in row}


def basis_copy(history):
    """Leave the filing key and date with the person. Keep the issue and its reply linked."""
    def item(row):
        return dict(row,contrary=[_only(r,'act grounds state reply') for r in row['contrary']],
                    contraryConditions=[_only(r,'act grounds') for r in row['contraryConditions']])
    return dict(item(history),prior=[item(row) for row in history['prior']])


def utc(when):
    instant = datetime.fromtimestamp(when // 1000, timezone.utc)
    return f"{instant:%Y-%m-%d %H:%M:%S}.{when % 1000:03d} UTC"


def snapshot(when):
    return f"Local record as of {utc(when)}. This is not a live feed."


def _dated(result, at):
    when = result.setdefault('asOf', at)
    result.setdefault('dated', snapshot(when))
    result.setdefault('notice', 'This is not a live feed.')


def _recheck(row):
    # The search runs in the filing transaction. Its precise time, journal
    # position and link to the signed objection belong to the operator.
    item = _only(row, 'report statement observedDuring question decision recovered')
    window = item['observedDuring']
    item.update(dated=f"Search recorded from {utc(window['from'])} to before {utc(window['before'])}. "
                      "This is not a live feed.", notice='This is not a live feed.')
    if 'findings' in row:
        item['findings'] = [_finding(f) for f in row['findings']]
    else:
        item.update(_finding(row, personal=True))
    return item


def _finding(row, personal=False):
    # Keep the original examination and any recovered record dates. When a
    # defect came to light can identify the witness just as the filing can.
    result = {} if personal else dict(row)
    result['earlier'] = dict(row['earlier'], dated=snapshot(row['earlier']['asOf']))
    result['defects'] = [_defect(d) for d in row['defects']]
    return result


def _defect(row):
    return _only(row, 'kind item seq recorded recordKind attributedTo maker frame span')


def _marks(rows, ref):
    # Different reports may share an interval without sharing their readers.
    return [dict(_only(w, 'targets disputed ending'),
                 object=ref if w['object']==ref else 'overlapping coverage') for w in rows]


def report_copy(row):
    """The same report the reader sees and can subsequently choose to use."""
    ref = row['report']
    result = dict(row)
    for field in ('spans', 'original', 'observations'):
        if field in row:
            shown = []
            for span in row[field]:
                item = dict(span, warnings=_marks(span['warnings'], ref))
                if 'defects' in span:
                    item['defects'] = [_defect(d) for d in span['defects']]
                shown.append(item)
            result[field] = shown
    for field in ('objections', 'targets'):
        if field in row:
            result[field] = _marks(row[field], ref)
    for field in ('rechecks', 'personalRechecks'):
        if field in row:
            result[field] = [_recheck(check) for check in row[field]]
    if row.get('recheck'):
        result['recheck'] = _recheck(row['recheck'])
    if 'issued' in row:
        result['issuedOn'] = snapshot(row['issued'])
    return result


def _trace(row):
    # Internal uses mix stops and other people's decisions with ordinary
    # entries. Even a count would disclose information about those acts.
    result={k:v for k,v in row.items() if k not in ('uses','standingStops','objection','releasedEquationHolds')}
    for name in ('pricing','underChallenge'):
        if name in result:
            result[name]={k:v for k,v in result[name].items() if k!='disputedUses'}
    return result


def _equations(group):
    result = dict(group)
    if 'disputed' in result:
        result['disputed'] = [_trace(item) for item in group['disputed']]
    if 'relations' in result:
        links = []
        for link in group['relations']:
            item = dict(link)
            # Keep the disagreement and its substance, without the challenger's
            # signature or the record of when the challenger acted.
            item.pop('objections', None)
            if 'maker' in item and not item.get('operative'):
                item['maker']='attributed claim, held privately'
            if 'history' in link:
                item['history'] = [_trace(r) for r in link['history'] if 'review' in r]
            links.append(item)
        result['relations'] = links
    return result


def _account(section):
    projected = dict(section)
    if 'examinations' in section:
        projected['examinations'] = [report_copy(item) for item in section['examinations']]
    if 'equations' in section:
        projected['equations'] = {k:_equations(g) for k,g in section['equations'].items()}
    return projected


def _dependents(groups):
    # A disputed premise stays attached to each affected request. A separate
    # list of signatures or reading times would let a group count its voters.
    return {state:[_only(row, 'ask presentation entries warning') for row in rows]
            for state,rows in groups.items()}


def _examination(result):
    # Keep the basis an examiner must cite without attaching other people's
    # stop registers, earlier signatures, or the subject's private context.
    result['basis'] = digest(result['preserved'][-1])
    result['preserved'] = [
        dict(_only(r, 'arrangement commitments effects'),
             action=_only(r['action'], 'id kind line at received'), basis=digest(r))
        for r in result['preserved']]
    result['windows'] = [_only(w, 'start switch end request') for w in result['windows']]
    report_fields = 'report words details signed received edition'
    result['reports'] = [_only(r, report_fields) for r in result['reports']]
    for field in ('additions','challenges'):
        items = []
        for addition in result[field]:
            row = _only(addition, 'kind id value at grounds')
            if row['kind']=='further report':
                row['value'] = _only(row['value'], report_fields)
            items.append(row)
        result[field] = items


def narrow(op, view, body):
    """Project already authorized fields. The operation name alone grants nothing."""
    if type(op) is not str:
        op = ''
    status = view['status']
    result = dict(view['result'])
    if status in ('parked','fenced','received'):
        return view
    if op == 'petition-span':
        # A signed attempt never reports the person's refusal, hold or later choice.
        return dict(view,status='received',reason='presentation only',result={'permission':False})
    if op == 'next-in-line':
        # A queue emptied by a personal refusal must look like an ordinary
        # servicing attempt. Only show-work answers what happened to the work.
        return dict(view, status='received', reason='presentation only', result={'permission':False})
    if status != 'ok':
        if op in ('commit','offer-amends','escalate-request'):
            return view
        if op == 'knock' and status == 'refused':
            # A caller without standing cannot discover whether a target
            # exists by comparing an invalid address with an enrolled one.
            return dict(view, reason='no standing', result={'determination':False})
        if op == 'check-answer' and status == 'refused' and view['reason']=='no standing':
            # A signed, priced submission naming the exact inquiry gets the
            # two separate statements. It gets no roster or case evidence.
            result=_only(result,'waiting checkUnchanged determination')
            result.update(standing=False)
            _dated(result,body['at'])
            return dict(view,result=result)
        if op == 'read-shelf':
            return dict(view, reason='no local item here', result={})
        if op == 'deliver' and view['reason'] == 'only the current carrier':
            return dict(view, result={})
        if op == 'ask' and view['reason'] == 'allowance delay':
            return dict(view, result=_only(result, 'cost ticket'))
        if op == 'appeal' and 'price' in result:
            return dict(view, result=_only(result, 'price held repeated'))
        if op == 'publish-agreement' and 'cost' in result:
            reply=_only(result,'cost state wait next asOf')
            _dated(reply,body['at'])
            return dict(view, reason='group disclosure withheld', result=reply)
        if op == 'help-routes' and 'usable' in result:
            _dated(result, body['at'])
            return dict(view, result=result)
        if op in ('describe-clear','describe-reopen','stage-clear','stage-reopen','clear','reopen') and 'basisHistory' in result:
            result['basisHistory']=basis_copy(result['basisHistory'])
            _dated(result, body['at'])
            return dict(view, result=result)
        if op in ('account','return-account') and result.get('complete') is False:
            _dated(result, body['at'])
            return dict(view, result=result)
        if op == 'examine-equation' and 'trace' in result:
            result['trace'] = _trace(result['trace'])
            _dated(result, body['at'])
            return dict(view, result=result)
        if op in ('use-record','rely-report') and 'current' in result:
            _dated(result, body['at'])
            return dict(view, result=result)
        if status == 'refused' or not result:
            return dict(view, reason='unavailable' if status=='refused' else 'held', result={})
        return view

    if op in _FIELDS:
        result = _only(result, _FIELDS[op])
    if op in ('stop','no') and 'earlierEntries' in result:
        result['earlierEntries'] = [{k:v for k,v in row.items() if k!='yeses'}
                                    for row in result['earlierEntries']]
    if op == 'examination':
        _examination(result)
    elif op == 'group-record':
        result = _equations(result)
    elif op in ('challenge-group','examine-equation'):
        result['trace'] = _trace(result['trace'])
    elif op in ('account','return-account','challenge-telling'):
        result['sections'] = _account(result['sections'])
        if 'completenessDisputes' in result:
            result['completenessDisputes'] = [report_copy(item) for item in result['completenessDisputes']]
    elif op == 'own-return':
        result['account'] = _account(result['account'])
        _dated(result['account'], body['at'])
    elif op in ('report', 'inspect-report'):
        result = report_copy(result)
    elif op == 'rely-report':
        result['view'] = report_copy(result['view'])
    elif op == 'ask-set':
        result['frame'] = report_copy(result['frame'])
    elif op == 'dependent-acts':
        result['statements'] = {k:_dependents(v) for k,v in result['statements'].items()}
        result['uses'] = [_only(r, 'statement uses warning') for r in result['uses']]
    elif op == 'dispute' and 'relying' in result:
        result['relying'] = _dependents(result['relying'])
    if op in _READINGS or 'relying' in result or 'trace' in result:
        _dated(result, body['at'])
    return dict(view, result=result)
