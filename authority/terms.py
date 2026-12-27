"""Enrollment parameters and local validation."""
from .codec import Invalid, fields, identifier, integer, public, unique, word, digest

STATUS = 'local-profile-v1'
APPLICATIONS = {
    'part-1': ('u-018', STATUS), 'part-2': ('u-033', STATUS), 'part-3': ('u-003', STATUS),
    'part-4': ('u-019', STATUS), 'part-5': ('u-046', STATUS), 'part-6': ('u-056', STATUS),
    'part-7': ('u-050', STATUS),
}
FENCES = frozenset(('u-001', 'u-006', 'u-008', 'u-014', 'u-017'))
CLEARING = "the register's statement that this key lifted your hold at the time shown"
LOCAL = 'One local host. Its signed copies and clocks share a failure domain. No external anchor.'
LIMITS = [
    LOCAL,
    'The coercion check can report success even when freedom of choice failed. A forced ceremony can look identical to a voluntary one.',
    '[isolated-stop] An isolated signed stop may not reach this destination before entry.',
    'No one may consent for a missing holder. An unresolved hold can last indefinitely.',
    'A personal copy can support a later challenge and can also describe you. Keeping it is optional.',
    'Even without your copy, three stores keep pieces of a clearing receipt. Two together can recover '
    'the key and time the register reported. Each inquiry is recorded. Deleting your copy leaves those pieces.',
    'This is ' + CLEARING + '. It cannot prove a hold actually lifted or that anyone was free. It cannot show whether anyone understood or paid attention.',
    'Incremental release is unavailable.',
]

from .codec import require, verifies, encode

# This list closes the only accepted forms of election. An unrecognized subject
# cannot acquire a power by spelling it another way.
TIMES = ('tolerance batch calm fresh review maximum travel invitation quiet period '
         'challenge evidence pair finding independence rhythm reminder attention notice '
         'withdrawal returnWindow').split()
ROLES = ('agent scheduler supplier carrier auditor examiner reader attester caretaker '
         'knocker operator reviewer custodian support').split()
LEVELS = ('everyday', 'serious', 'critical')
SILENT = ('No one else can reopen your no. If a holder cannot be reached, a no or hold '
          'can stand indefinitely. A request gives no power over your work.')
RISKS = LIMITS + [
    SILENT,
    'Unanimity can reveal that all members agreed if the work goes ahead. No votes are published.',
    'Only the named paths at this receiving desk are covered. No discovery of other services.',
    'Your contradiction slot has its own key. It shares this computer with the desk it may need to contradict.',
    'A statement from two local files counts here as one source. They can disappear together.',
    'The local clock readings can all be wrong together. The desk has no outside clock.',
    'The choice to lift a failure is separate from the choice to reconsider a no.',
    'A helper may position the means. Only you can sign a return.',
    'You can lodge an objection on either personal entrance before the administrator is notified.',
    'Ask for the limited return copy only if you need it. A later dispute cannot erase what someone saw.',
    'Once an item enters the collection its disclosure cannot be undone. '
    'A stop must arrive before entry. There is no guarantee it can get here in time.',
    'The earlier a person stops, the more time there is to get the stop here. '
    'A total loss is easier to hide with fewer independent copies.',
    'Routing audits may send announced test requests through the same paid intake as ordinary ones.',
    'We will challenge you on purpose. Higher stakes bring more difficult examples.',
    'Review an exact choice on a separate instrument after your chosen wait. You can still exit.',
    'A role, a shift or even the way a small group works can give away who holds authority.',
    'The arrangement begins with keys that already have standing. No new standing is issued here.',
    'Check who will act and what happens if they stay silent. Their prior roles must already be valid. '
    'This election cannot make them independent, replace them or give an office a new power.',
    'Every listed duty except the standing class credential must be accepted before activation. '
    'A missing signature can use up the entire enrollment window.',
]
CLOSED = frozenset('''u-001 u-002 u-004 u-005 u-006 u-007 u-008 u-009 u-010 u-011 u-012
u-013 u-014 u-015 u-016 u-017 u-020 u-021 u-022 u-023 u-024 u-025 u-026 u-027 u-028
u-029 u-030 u-031 u-032 u-034 u-035 u-036 u-037 u-038 u-039 u-040 u-041 u-042 u-043 u-044
u-045 u-047 u-048 u-049 u-051 u-052 u-053 u-054 u-055 u-057 u-058 Forward Completion'''.split())


def keyset(values, minimum=0):
    return unique(values, minimum, 64, public)


def positive(n):
    return integer(n, 1, 2**40)


def sole(mapping, want):
    return type(mapping) is dict and set(mapping) == set(want)


def optional(data,names,extensions):
    return (type(data) is dict and set(names.split())<=set(data)
            and set(data)<=set(names.split()+extensions.split()))


def check_support(plan):
    """Every selected helper needs an actual alternate. Check declared dependencies only."""
    require(optional(plan, 'candidates alternatives self','personalPath checkedAt') and type(plan['self']) is bool
            and type(plan['candidates']) is dict and keyset(list(plan['candidates'])), 'helpers')
    if 'personalPath' in plan:
        require(plan['self'] and unique(plan['personalPath'],1),'personal positioning route')
    if 'checkedAt' in plan:
        require(integer(plan['checkedAt'],1),'dated facility declaration')
    routes = plan['candidates']
    for paths in routes.values():
        require(type(paths) is list and 0 < len(paths) <= 12 and all(unique(p,1) for p in paths),
                'positioning routes')
    rosters = plan['alternatives']
    require(type(rosters) is list and 0 < len(rosters) <= 32, 'no chosen roster')
    require(len({digest(sorted(r)) for r in rosters if keyset(r)}) == len(rosters),
            'invalid or repeated roster')
    for roster in rosters:
        require(set(roster) <= set(routes) and (len(roster) >= 2 or plan['self']), 'indispensable helper')
        # The intersection of a helper's alternatives is what can silence that helper.
        essential = [set.intersection(*(set(p) for p in routes[h])) for h in roster]
        if 'personalPath' in plan and roster:
            require(not set(plan['personalPath']).intersection(*essential),
                    'one essential facility reaches all selected means')
        require(not any(a & b for i,a in enumerate(essential) for b in essential[i+1:]),
                'shared indispensable facility')
        if not plan['self']:
            require(any(set(a).isdisjoint(b) for h in roster for j in roster if h != j
                        for a in routes[h] for b in routes[j]), 'no independent declared paths')


def check_condition(cond, roles, seeds):
    required='proof voices count successor hold reopen clear withdrawal'
    require(optional(cond,required,'institutional custody'), 'separate condition election')
    if 'custody' in cond:
        require(keyset(cond['custody'],1) and set(cond['custody'])<=set(roles['custodian']),
                'ordered accepted custody of the consequence only')
    successors=cond.get('institutional',{})
    require(type(successors) is dict and set(successors)<=set(cond['voices'])
            and set(successors.values())<=set(roles['attester'])-set(cond['voices']),
            'pre-existing continuing correction authority only')
    require(keyset(cond['voices'],1)
            and word(cond['proof'],512)
            and set(cond['voices']) <= set(roles['attester'])
            and integer(cond['count'],1,len(cond['voices']))
            and cond['hold'] in ('stand','end','pass')
            and cond['withdrawal'] in ('freeze','preserve',None)
            and type(cond['reopen']) is bool and type(cond['clear']) is bool,
            'choose separate evidence, powers, withdrawal and hold terms')
    require(cond['clear'] == (cond['hold']=='pass'), 'clearing must be a separate matching election')
    successor = cond['successor']
    require((public(successor) and successor not in seeds)
            or (successor is None and not cond['reopen'] and not cond['clear']), 'successor')


def check_person(p, roles, seeds):
    require(fields(p, 'device clearing read death incapacity order failure help spare motion '
                      'batching objections pressure carry assist repeat cadence stopWhenMissing presentation invitations process preservation signal incomingBounds valuation handling')
            and public(p['signal']) and public(p['device']) and p['device'] not in seeds
            and type(p['clearing']) is bool and keyset(p['read'])
            and set(p['read']) <= set(roles['reader'])
            and p['order'] == ['incapacity','death']
            and p['failure'] in ('stand','preserve',None)
            and p['motion'] in ('each','group','quiet')
            and p['batching'] in ('own','scheduled')
            and p['objections'] in ('always','at-review')
            and all(type(p[n]) is bool for n in ('spare','pressure','assist','stopWhenMissing'))
            and positive(p['repeat']) and positive(p['cadence'])
            and keyset(p['carry']) and set(p['carry']) <= set(roles['carrier']), 'personal terms')
    for mode in ('death','incapacity'):
        check_condition(p[mode],roles,seeds)
    require(p['death']['proof'] != p['incapacity']['proof'], 'different predicates')
    a=p['presentation']
    require(fields(a,'form channel voice when') and a['form']=='text' and a['channel']=='private'
            and a['voice']=='plain' and a['when'] in ('my request','chosen slot'), 'presentation terms')
    invitations=p['invitations']
    require(fields(invitations,'kind keys maximum') and invitations['kind'] in ('never','material')
            and keyset(invitations['keys']) and set(invitations['keys']) <= set(roles['agent'])
            and integer(invitations['maximum']), 'invitation terms')
    process=p['process']
    require(fields(process,'contact prompts channel warning authority order outside') and
            type(process['contact']) is bool and positive(process['prompts']) and
            process['channel']=='private' and word(process['warning'],200) and
            keyset(process['authority']) and process['order']=='arrival','exam conditions')
    outside=process['outside']
    require(fields(outside,'issuer fee allowance') and outside['issuer'] in roles['agent']
            and positive(outside['fee']) and positive(outside['allowance'])
            and outside['fee']<=outside['allowance'],'outside motion terms')
    right=p['preservation']
    require(right is None or (fields(right,'id keeper instrument lapse')
            and identifier(right['id']) and right['keeper'] in roles['caretaker']
            and type(right['instrument']) is dict and right['instrument']
            and integer(right['lapse'],1)),'existing preservation mandate')
    check_support(p['help'])


def check_plan(plan, people, roles):
    continuing=plan.get('institutional',{})
    require(type(continuing) is dict and set(continuing)<=set(roles['supplier'])
            and set(continuing.values())<=set(roles['supplier'])-set(continuing),
            'existing named supplier continuity only')
    require(optional(plan, 'paths holders inheritors invite order issuer bound capacity uses strip '
                         'attention fee tiers beneficiaries condition subject carriers machine mode impact','institutional totals')
            and unique(plan['paths'],1) and keyset(plan['holders'],1)
            and set(plan['holders']) <= set(people) and keyset(plan['inheritors'])
            and not set(plan['inheritors']) & set(plan['holders'])
            and set(plan['inheritors']) <= set(people)
            and plan['invite'] in ('all','ordered','rotate')
            and keyset(plan['order'],1) and set(plan['order']) == set(plan['holders'])
            and plan['issuer'] in roles['agent'] and positive(plan['capacity'])
            and positive(plan['uses']) and positive(plan['attention']) and positive(plan['fee'])
            and plan['fee']<=plan['attention'] and type(plan['strip']) is bool
            and keyset(plan['beneficiaries'],1)
            and keyset(plan['carriers'],1) and set(plan['carriers']) <= set(roles['carrier'])
            and keyset(plan['machine']) and set(plan['machine']) <= set(plan['carriers'])
            and fields(plan['impact'],'disclosure removable') and
            all(plan['impact'][k] in LEVELS for k in plan['impact']) and
            LEVELS.index(plan['impact']['disclosure'])>=LEVELS.index(plan['impact']['removable'])
            and plan['mode'] in ('disclose','private-pin')
            and identifier(plan['condition']) and identifier(plan['subject']), 'destination terms')
    from .group import validate
    validate(plan)
    if plan['mode']=='private-pin':
        require(len(plan['holders'])==1 and plan['holders']==plan['beneficiaries']
                and not plan['inheritors'],'a private reversible pin can only serve its holder')
    require(sole(plan['bound'], plan['holders']+plan['inheritors'])
            and all(x is None or integer(x,0,plan['capacity']) for x in plan['bound'].values()),
            'state an interruption exposure choice per person')
    tiers = plan['tiers']
    require(sole(tiers, LEVELS), 'three tiers')
    for v in tiers.values():
        require(fields(v, 'from second trials') and integer(v['from'])
                and type(v['second']) is bool and integer(v['trials'],1,24), 'tier choice')
    a,b,c = [tiers[n] for n in LEVELS]
    require(a['from'] == 0 < b['from'] < c['from'] and a['trials'] <= b['trials'] <= c['trials']
            and a['second'] <= b['second'] <= c['second'], 'tier cannot weaken protection')
    require(not c['second'] or roles['reviewer'], 'second participant absent')


def check_agreement(row, people, plans):
    require(optional(row,'owner size costs floor degrade lines protect','exceptions') and row['owner'] in people
            and positive(row['size']) and integer(row['floor'],0,row['size'])
            and unique(row['lines'],1) and set(row['lines']) <= set(plans)
            and type(row['costs']) is dict and row['costs']
            and all(identifier(k) and positive(v) for k,v in row['costs'].items())
            and sole(row['protect'],{key for line in row['lines'] for key in plans[line]['bound']})
            and all(v in ('preserve','ask','warn') for v in row['protect'].values())
            and unique(row['degrade']) and set(row['degrade']) <= set(row['costs']),
            'reserve agreement')
    if 'exceptions' in row:
        from .reserve import validate_agreement
        validate_agreement(row,people,plans)


def check_terms(t):
    require(fields(t,'people roles lines uncovered limits reserves pairs criteria applications '
                     'scope automatic enrollmentEnds independentEvidence onProof existing officePowers safety') and t['scope'] == LOCAL
            and t['applications']=={str(n):[p,tag] for n,(p,tag) in APPLICATIONS.items()}
            and t['onProof']=='bar future use and open correction'
            and t['officePowers']==[] and t['automatic'] is False and integer(t['enrollmentEnds'],1)
            and t['independentEvidence']=='one local source', 'incomplete or unsupported setup')
    people,roles,lines,w = (t[k] for k in ('people','roles','lines','limits'))
    require(type(people) is dict and keyset(list(people),1) and sole(roles, ROLES)
            and all(keyset(ks) for ks in roles.values()) and roles['agent'] and roles['knocker'],
            'closed role list')
    require(sole(w,TIMES) and all(positive(v) for v in w.values())
            and all(w[k] > w['tolerance'] for k in TIMES if k!='tolerance')
            and w['maximum'] >= shortest(w,True)
            and w['evidence'] > w['pair'] and w['review'] > w['calm'], 'choose usable times')
    for p in people.values():
        check_person(p,roles,people)
    preserved=[p['preservation']['id'] for p in people.values() if p['preservation'] is not None]
    require(len(set(preserved))==len(preserved),'distinct existing instruments')
    signals={p['signal'] for p in people.values()}
    require(len(signals)==len(people),'one private contradiction channel each')
    devices = {p['device'] for p in people.values()}
    ordinary = set(people)|devices
    require(len(devices)==len(people), 'one device per seat')
    offices = set().union(*(set(keys) for keys in roles.values()))
    require(not ordinary & offices, 'role overlaps personal keys')
    others = {v for role,ks in roles.items() if role!='knocker' for v in ks}
    helpers = {k for p in people.values() for k in p['help']['candidates']}
    successors = {p[n]['successor'] for p in people.values() for n in ('death','incapacity')}
    require(not (ordinary|others|helpers|successors) & set(roles['knocker'])
            and not (helpers|successors) & ordinary, 'separate standing credential')
    for p in people.values():
        require(sole(p['valuation'],lines) and all(value in LEVELS for value in p['valuation'].values()),
                'personal valuation by obligation')
        require(sole(p['incomingBounds'],lines) and all(x is None or integer(x) for x in p['incomingBounds'].values()),
                'future involvement limits')
    require(type(lines) is dict and unique(list(lines),1) and unique(t['uncovered']), 'paths')
    used = set(t['uncovered'])
    for plan in lines.values():
        check_plan(plan, people, roles)
        require(not used.intersection(plan['paths']), 'ambiguous path')
        used.update(plan['paths'])
    require(type(t['reserves']) is dict and unique(list(t['reserves'])), 'reserve election')
    for agreement in t['reserves'].values():
        check_agreement(agreement, people, lines)
    require(type(t['pairs']) is list and len(t['pairs'])==2
            and all(keyset(pair,2) and len(pair)==2 for pair in t['pairs'])
            and len(set(sum(t['pairs'],[]))) == 4
            and set(sum(t['pairs'],[])) == set(roles['examiner']), 'two ordered proof routes')
    require(fields(t['criteria'],'proven unproven')
            and all(unique(v,1) for v in t['criteria'].values())
            and not set(t['criteria']['proven']) & set(t['criteria']['unproven']), 'affirmative bases')
    from .ceremony import verify_election
    verify_election(t)
    from .assistance import check
    check(t)
    require(len(encode(t)) <= 85000, 'setup size')


def shortest(w,second):
    # The final yes must cover both edges of the entry interval and its entire
    # travel budget. Include the post-vote period if a second look is required.
    return w['travel']+4*w['tolerance']+2+(w['calm']+w['tolerance'] if second else 0)


def burden(t,line,people,carriers=None,draws=(),coverage=None):
    """Count each human place only once, including the path after a refusal.

    Only the enrolled handoff actually transfers this work. Authorizations
    over caretaking and the separate instruments never pass a pending row.
    """
    p=t['lines'][line]
    route=p['carriers'] if carriers is None else carriers
    enabled=[key for key in route if key not in p['machine']]
    present=set(people)
    inherited=set(enabled)
    reserves=[]
    for name in sorted(draws):
        r=t['reserves'][name]
        # A quiet neighboring line can depend on the same remaining units.
        # Its newly covered people have not elected any lesser protection.
        covered=set(r['protect'])|{r['owner']}
        if coverage is not None:
            covered.update(coverage[name])
        inherited.update(covered)
        reserves.append({'name':name,'coveredPlaces':len(covered),'order':r['lines']})
    return {'underConsideration':len(present),'inheritingByInstrument':len(inherited-present),
            'distinctPlaces':len(inherited|present),'personalCarriage':len(enabled),
            'reserveObligations':reserves,'declaredSuccessors':len(p['inheritors']),
            'invitationOrder':p['invite'],'likelyClaimsCounted':False,
            'succession':'Separate prior instruments only. This demand cannot pass to a caretaker.',
            'disposition':'A personal stop retires this pursuit. Declining carriage uses the named order.',
            'stopCharge':0}


def weigh(t,line,units,people,floor='everyday',carriers=None,draws=(),coverage=None):
    p=t['lines'][line]
    count=burden(t,line,people,carriers,draws,coverage)['distinctPlaces']
    tiers=[n for n in LEVELS if max(units*len(people),count)>=p['tiers'][n]['from']]
    tiers.append(p['impact']['removable' if p['mode']=='private-pin' else 'disclosure'])
    tiers.extend(t['people'][k]['valuation'][line] for k in people)
    return max(tiers+[floor],key=LEVELS.index)


def describe(t, seed):
    check_terms(t)
    require(seed in t['people'], 'personal view only')
    w = t['limits']
    from .group import label
    protection = {}
    for line,plan in t['lines'].items():
        if seed not in plan['bound']:
            continue
        protection[line] = {
            **label(plan),
            'paths':plan['paths'], 'tier':plan['tiers'],
            'allowance':dict(name=line,issuer=plan['issuer'],fee=plan['fee'],limit=plan['attention'],
                             periodMs=w['period']),
            'correctionKeys':plan.get('institutional',{}),
            'objections':'A stop or objection costs no place. Each request uses the same price.',
            'bound':plan['bound'][seed], 'order':plan['invite'],
            'worstTravelBudgetMs':w['travel'], 'entry':'before admission only',
            'shortestUsefulMs':shortest(w,False),
            'includingSecondLookMs':shortest(w,True),
            'timingCaveat':'A lower bound. Reading, writing and any delay also consume time.',
            'personalFloor':t['people'][seed]['valuation'][line],'effect':plan['mode'],
            'impact':plan['impact'],'affected':len(plan['bound']),
            'burden':burden(t,line,list(plan['bound'])),
            'weighing':'Use the greater of exposure times affected seats and all distinct affected or inheriting places. A higher chosen floor still wins.',
            'reserves':{n:{'starting':x['size'],'floor':x['floor'],'yourTerms':x['protect'][seed],
                        'costs':x['costs'],'degradation':x['degrade'],'priority':x['lines'],
                        'yourExceptions':x.get('exceptions',{}).get(seed,[])} for n,x in t['reserves'].items()
                        if seed in x['protect'] and line in x['lines']},
            'examples': [
                'Duplicate requests do not extend a grant.',
                'Disconnected operation stays within the selected limit.',
                'Leaving the session preserves a refusal.',
                'Select none to exit without a reason.',
            ],
        }
    return {'scope':LOCAL, 'election':digest(t), 'terms':t['people'][seed],
            'protection':protection, 'uncovered':t['uncovered'],
            'timingsMs':w,'tradeoffs':RISKS,'labels':t['applications'],
            'outsideMotions':dict(**t['people'][seed]['process']['outside'],periodMs=w['period'],
                terms='An outside attestation or attempted correction spends one signed place. Your own acts, a standing knock and a designated answer stay free.'),
            'authorityChange':{'tier':'critical','yourInstruments':t['safety'][seed],
              'steps':'Read the terms. Choose for yourself. After the wait confirm separately. You may leave.',
              'price':'No charge here. Missing confirmation can stop the change. All three copies are on this computer.'}}
