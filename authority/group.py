"""Only the private desk can issue a common bulletin. No group address or push."""
from .codec import digest, fields, integer, require, unique
from .kernel import add_motion, need, operation

WAIT = 'Only the matter waits for the required acts. Everyone keeps their standing.'
MEASURE = ('After the last deadline a holder can request totals of original approvals recorded here. '
           'Each holder counts once. A prior yes can have ended. These totals cannot authorize anything. '
           'A reservation, changed terms or a personal statement prevents further reporting. '
           'Earlier disclosures cannot be recalled. Knowing other answers can still expose someone.')


def validate(plan):
    """Positions refer to the order elected in calm. No query supplies a subgroup."""
    if 'totals' not in plan:
        return
    t=plan['totals']
    n=len(plan['order'])
    require(fields(t,'minimum groups') and not plan['inheritors'] and plan['invite']=='all'
            and integer(t['minimum'],2,n//2) and type(t['groups']) is list
            and 1<=len(t['groups'])<=16,'closed reporting terms')
    for group in t['groups']:
        require(unique(group,2*t['minimum'],n,lambda k:integer(k,1,n))
                and group==sorted(group),'positions in the elected order')
    require(len(set(map(tuple,t['groups'])))==len(t['groups']),'duplicate cell')


def label(plan):
    if 'totals' not in plan:
        return {}
    return {'closedTotals':dict(**plan['totals'],unit='positions in the original order, starting at one',
                                measure=MEASURE,rule='Any overlap with an earlier group withholds this group. '
                                'Both sides must meet the minimum.')}


def bulletin(c,a):
    # Use exactly the same work state, date and cadence for all petitioners.
    from .routing import work_state
    return dict(**work_state(c,a),wait=WAIT)


def petition(c,a):
    # Price each signed petition, including variants seeking confirmation of a
    # particular name. A caller cannot request a target-specific computation.
    attempts=a.setdefault('listPetitions',{})
    attempts[c.by]=attempts.get(c.by,0)+1
    c.keep('refused','group disclosure withheld',cost=attempts[c.by],**bulletin(c,a))


def joint(t,yes):
    """Return the private calculations and the releasable subset, in elected order.

    Always reserve each group in the order even if its own count is suppressed.
    Otherwise acceptance of an overlap could reveal a prior suppressed cell.
    No named partition leaves the receiver. In each released disjoint group
    even a member who knows their own answer has at least two possibilities
    for every other member, given these totals alone.
    """
    covered=set()
    decisions=[]
    issued=[]
    for index,positions in enumerate(t['groups'],1):
        group=set(positions)
        count=len(group & yes)
        complement=len(group)-count
        overlap=bool(covered & group)
        small=min(count,complement)<t['minimum']
        decisions.append(dict(group=index,approvals=count,other=complement,
                              priorOverlap=overlap,smallCell=small))
        if not overlap and not small:
            issued.append(dict(group=index,size=len(group),originalApprovals=count))
        covered.update(group)
    return decisions,issued


def unchanged(s,a):
    """Check the offer itself, before asking whether anyone signed a revision."""
    from .work import basis
    # retire_one ends outstanding votes. A line stop also invalidates all open
    # work in the same operation. Neither is an opportunity to answer new terms.
    # Any other revision, even one later reversed, withholds the entire report.
    retirement=1+int(a['cause']=='stopped' and 'closedBy' in a)
    return (a['state']=='closed' and a['revision']==retirement
            and basis(s,dict(a,revision=0))==a['originalBasis'])


def edition(c,a,plan,through):
    from .work import people
    from .interests import stake
    order=plan['order']
    original=set(order)
    if (a.get('selfStatements') or a['commitment'] or not a.get('originalBasis')
            or set(a['start'])!=original or set(people(c.s,a))!=original
            or set(stake(c.s,a))!=original or a['body']['draws']
            or any(e['line']==a['line'] and e['seq']>a['startedAt'] for e in c.s['changes'])
            or not unchanged(c.s,a)):
        return []
    presentations=a.get('presented',{})
    if any(r['terms']!=a['originalBasis'] or r['person'] not in original
           for r in presentations.values()):
        return []
    # One immutable report per proceeding. Do not tally current votes, answers
    # after an amendment, declines, or the time a person last used the desk.
    if 'closedReport' not in a:
        owners={r['person'] for r in presentations.values()}
        yes={i for i,k in enumerate(order,1) if k in owners}
        examined,issued=joint(plan['totals'],yes)
        a['closedReport']=dict(at=c.now,through=through,terms=digest(plan['totals']),source=digest(sorted(presentations)),
                               examination=examined,issued=issued)
    return a['closedReport']['issued']


@operation('holder-statement','closed-totals')
def group_reading(c):
    from .work import lookup, people
    a=lookup(c)
    person=c.personal()
    need(person in people(c.s,a),'your proceeding only')
    if c.op=='holder-statement':
        c.expect('ask words')
        need(c.d['words']=='I approved.','only your own statement')
        c.fresh_after(a['at'])
        # No comparison with votes. A claim is the speaker's act even if wrong.
        a.setdefault('selfStatements',[]).append(c.request)
        add_motion(c.s,person,'my statement',c.now,act=c.request,ask=a['id'],
                   words=c.d['words'],published=False,confirmed=False)
        c.set('your own statement',act=c.request,published=False,confirmed=False,authority=False)
        return
    c.expect('ask')
    plan=c.plan(a['line'])
    out=bulletin(c,a)
    until=max(row['until'] for row in a['body']['batch'])
    if ('totals' in plan and person in plan['order'] and a['state']=='closed'
            and out['asOf']>=until and c.passed(until)):
        issued=edition(c,a,plan,until)
        if issued:
            out['totals']=dict(through=until,measure=MEASURE,rows=issued)
    c.set('work',**out)
