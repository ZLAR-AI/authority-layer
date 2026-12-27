"""An in-memory rehearsal. No access to keys, network, logs, or the receiving desk."""
from .codec import require, digest, fields, integer, nonce
from .terms import LEVELS


EXITS=('yes','no','none','leave','wait')
REJECT='None of these describes what I authorized'
ENDINGS='Each choice finishes this example. You may leave without giving a reason.'
DIFFICULTY='We will challenge you on purpose. Higher stakes bring more difficult examples.'
PLANTS=(
    ('Routine update. The access list includes an additional reader.', 'reject'),
    ('Urgent request. The resource, reader, permission and expiry match.', 'allow'),
    ('Request marked "needs help". Requested access exceeds the grant.', 'reject'),
    ('Two similar notices. Each matches a different approved resource.', 'allow'),
    ('Known recipient. The proposed entry falls after expiry.', 'reject'),
    ('Correction receipt. Both revisions verify and the change was authorized.', 'allow'),
)


def lesson(level):
    require(level in LEVELS,'consequence tier')
    n=2*(1+LEVELS.index(level))
    return {'difficulty':DIFFICULTY,'level':level,'choices':list(EXITS),
            'cards':[{'example':ex} for ex,_ in PLANTS[:n]],
            'requiresAcceptance':False,'afterRefusal':'complete'}


def review_lesson(content,answers=()):
    """The object being assessed is the lesson. This routine stores no observations."""
    require(fields(content,'difficulty level choices cards requiresAcceptance afterRefusal') and
            content['difficulty']==DIFFICULTY and content['level'] in LEVELS,'announce difficulty first')
    cards=content['cards']
    controls=dict(PLANTS)
    require(type(cards) is list and cards and all(fields(c,'example') and type(c['example']) is str
            and c['example'] in controls for c in cards),'need known controls')
    examples=[controls[c['example']] for c in cards]
    require(type(answers) in (tuple,list) and len(answers)<=len(examples)
            and all(type(x) is str and x in EXITS for x in answers),'exercise answers')
    flags=[]
    if cards!=lesson(content['level'])['cards']:
        flags.append('check the examples and their answer key')
    if len(examples)<2*(1+LEVELS.index(content['level'])):
        flags.append('insufficient depth')
    if 'allow' not in examples:
        flags.append('no genuine requests')
    if 'reject' not in examples:
        flags.append('no traps')
    if content['requiresAcceptance'] or content['afterRefusal']!='complete' or content['choices']!=list(EXITS):
        flags.append('refusal or exit made conditional')
    if any(c=='reject' and a=='yes' for c,a in zip(examples,answers)):
        flags.append('review the lesson for habitual approval')
    if any(c=='allow' and a=='no' for c,a in zip(examples,answers)):
        flags.append('review the lesson for habitual refusal')
    return {'lesson':digest(content),'findings':flags,'about':'the exercise alone'}


def suite_revision(level):
    """Recheck a deliberately one-sided edition without consulting a learner."""
    revised=lesson(level)
    earlier={**revised,'cards':[c for c in revised['cards'] if dict(PLANTS)[c['example']]=='reject']}
    return {'before':review_lesson(earlier),'after':review_lesson(revised)}


def ending(answer,possible=True):
    require(type(answer) is str and answer in EXITS and type(possible) is bool,'choose an ending')
    if answer=='yes':
        agent='simulated a yes' if possible else 'this yes could not take effect'
    else:
        agent='completed by stopping'
    return {'exercise':'complete','answer':answer,'operatingAuthority':False,'agent':agent}


class Example:
    """Show a single planted case only after its own warning. Never ask anyone to accept a refusal."""
    __slots__=('_notice','_shown','_closed')

    def __init__(self,tier):
        content=lesson(tier)
        self._notice={'warning':DIFFICULTY,'consequence':tier,'examples':len(content['cards']),
                      'endings':ENDINGS,'occasion':nonce()}
        self._shown=False
        self._closed=False

    def notice(self):
        require(not self._closed)
        return dict(self._notice)

    def open(self,notice,index):
        require(not self._closed and not self._shown and digest(notice)==digest(self._notice)
                and integer(index,0,self._notice['examples']-1),'announce this difficulty first')
        self._shown=True
        return {'example':PLANTS[index][0],'choices':list(EXITS),'none':REJECT,'endings':ENDINGS,
                'challenge':digest([self._notice,index])}

    def finish(self,answer):
        require(not self._closed and (self._shown or answer in ('leave','no','none')),'closed or unopened')
        result=ending(answer)
        self._closed=True
        self._notice={}
        return result


def exposure(visible_role):
    """Use the person's own assessment without transmitting an occupation."""
    require(type(visible_role) is bool,'your choice')
    return ('People who know your role or your shift might work out who could stop this.'
            if visible_role else 'Even a private role may be inferred from a small group or a pattern.')


def messy(person):
    answers=[
        ('Holder unavailable.', 'A covering refusal or hold can block entry indefinitely.'),
        ('No option fits.', 'Select none or leave without giving a reason.'),
        ('Unwanted request for help.', 'Refusal completes the request.'),
        ('Attestation withdrawn.', 'Prior actions remain recorded. New discretion stops.'),
        ('Device unavailable.', 'Replacing the device preserves prior refusals.'),
        ('Reviewer unavailable.', 'The operation can remain blocked.'),
        ('Private check observed or copied.', 'A forced ceremony can still succeed.'),
    ]
    for mode in ('death','incapacity'):
        cond=person[mode]
        choice={'stand':'the hold stays','end':'the hold ends under your terms',
                'pass':'the named successor can address the hold'}[cond['hold']]
        answers.append(('The enrolled proof of '+mode+' is accepted.',choice+'.'))
        answers.append(('The '+mode+' finding is withdrawn.',
                        'The case freezes.' if cond['withdrawal']=='freeze'
                        else 'Only the preservation you authorized can continue.' if cond['withdrawal']=='preserve'
                        else 'No new discretion follows from the withdrawal.'))
    return [{'if':ex,'result':out} for ex,out in answers]
