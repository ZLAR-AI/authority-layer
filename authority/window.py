"""Timing evidence for a positive reservation or a local item entering the shelf.

The serial order is fixed at admission. We also check the live limits after
staging the writes and before releasing the savepoint. No clock reading claims
to mark the later instant when the storage hardware finishes its work.
"""
from .codec import identifier, Unavailable, fields, integer


def prior(state,packet):
    """Read the original inactivity limits before a use could move them."""
    b=packet.get('body',{})
    if b.get('op') not in ('commit','deliver'):
        return []
    if type(b.get('data')) is not dict:
        return []
    work=b['data'].get('ask')
    if not identifier(work) or work not in state['asks']:
        return []
    name=state['asks'][work]['body']['instruction']
    if name not in state['instructions']:
        return []
    from .standing import chain
    return [end for i in chain(state,name) for end in
            (i['end'],i['last']+i['terms']['idle'])]


def bounds(state,body,limits):
    a=state['asks'][body['data']['ask']]
    w=state['terms']['limits']
    ends=limits+[x['until'] for x in a['votes'].values()]+[body['at']+w['fresh']]
    if body['op']=='commit':
        ends.extend(r['earliest']-w['travel']-w['tolerance'] for r in a['body']['batch'])
    else:
        row=body['data']['row']
        ends.extend((state['manifest'][row]['expires'],next(r['until'] for r in a['body']['batch']
                                                          if r['id']==row)))
    from .work import premise_ends
    ends.extend(premise_ends(state,a))
    plan=state['terms']['lines'][a['line']]
    if any(plan['tiers'][v['tier']]['second'] for v in a['votes'].values()):
        ends.append(a['reviewer']['at']+w['review'])
    return sorted(set(ends))


def check(state,start,observed,limits):
    from .kernel import timing, _readings
    from .record import WindowLost
    if not (type(observed) is list and len(observed)==3 and all(integer(x) for x in observed)):
        raise Unavailable('missing observation during entry')
    good,low,high=timing(state,observed)
    edge=high+state['terms']['limits']['tolerance']
    trace=_readings.get()
    if trace is not None:
        trace.extend((state['seq'],'before',end,edge,good,good and edge<end) for end in limits)
    if not good:
        raise WindowLost('time uncertain during entry',start,observed,min(limits))
    if edge>=min(limits):
        raise WindowLost('window changed during entry',start,observed,min(limits))
    return dict(admission=start,observed=observed,through=edge,expires=min(limits),
                meaning='Checked after staging the entry. Storage completion time is unknown.')


def final_check(state,reading,observed):
    """Check both changes of time, even if the last sample looks fine next to the first."""
    from .record import WindowLost
    try:
        result=check(state,reading['admission'],observed,[reading['expires']])
    except WindowLost as error:
        error.staged=reading['observed']
        raise
    result.update(staged=reading['observed'],
        meaning='Checked after staging and again after the provisional seal. Storage completion time is unknown.')
    return result


def attach(state,receipt,reading):
    # The next command cannot move the floor back between two successful readings.
    state['times']=reading['observed']
    receipt['result']['window']=reading


def replay(state,event,split,strict=True):
    from .kernel import decide
    body=event['act'].get('body',{})
    is_work=body.get('op') in ('commit','deliver')
    before=prior(state,event['act']) if is_work else []
    state,out,claims=decide(state,event['act'],event['arrival'],event['clocks'],split)
    if is_work and out['status']=='ok':
        receipt=event['receipt']['body']
        # A changed, detached history may make an earlier refusal possible.
        # It has no corresponding observation beyond the recorded admission.
        if not strict and receipt['status']!='ok':
            return state,out,claims
        original=receipt['result'].get('window')
        if not fields(original,'admission staged observed through expires meaning'):
            raise Unavailable('missing entry window')
        limits=bounds(state,body,before)
        stage=check(state,event['clocks'],original['staged'],limits)
        attach(state,out,stage)
        reading=final_check(state,stage,original['observed'])
        if strict and reading!=original:
            raise Unavailable('different deadline at replay')
        attach(state,out,reading)
    return state,out,claims
