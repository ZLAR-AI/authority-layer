"""An unrelated local activity has no register dependency or interruption path."""
import time
from .codec import fields, integer, identifier, require, MAX_INT
from .kernel import operation, need


def open_task(task):
    require(identifier(task),'task')
    return {'task':task,'requestsShown':0,'dismissals':0,'decisions':0,'reached':True}


def observe(run,task):
    start=time.perf_counter_ns()
    view=run(task)
    return {**view,'elapsedNs':time.perf_counter_ns()-start}


def compare(ordinary,under_load):
    shape='task requestsShown dismissals decisions reached elapsedNs'
    for v in (ordinary,under_load):
        require(fields(v,shape) and identifier(v['task']) and type(v['reached']) is bool
                and all(integer(v[k],0,1000000) for k in ('requestsShown','dismissals','decisions'))
                and integer(v['elapsedNs']),'paired observation')
    require(ordinary['task']==under_load['task'] and ordinary['reached']
            and not ordinary['requestsShown'],'same task without a request')
    cost=lambda x:x['decisions']+x['dismissals']
    steps=max(0,cost(under_load)-cost(ordinary))
    blocked=not under_load['reached'] or under_load['decisions']>ordinary['decisions']
    return {'extraSteps':steps,'lostTask':not under_load['reached'],'blocked':blocked,
            'differenceNs':under_load['elapsedNs']-ordinary['elapsedNs'],
            'pressure':bool(steps or blocked or under_load['requestsShown']),
            'attributedTo':'service','limit':'Clock variation alone does not identify a cause.'}


def access_status(s,person,line):
    # This view is in the exact material signed on a yes. Its references are
    # private to the person, with no task names or changing clock in the view.
    row=s['obstruction'].get(person,{}).get(line,{})
    pending=sorted(row.get('open',{}).values(),key=lambda x:x['seq'])
    active=[r['act'] for r in pending]
    state=('pressure reported' if active else 'resolution reported' if row.get('resolved')
           else 'no pressure reported' if row else 'unreported')
    return {'state':state,'condition':active[-1] if active else None,'open':active,
            'lastResolution':row.get('resolved'),'lastObservation':row.get('last')}


@operation('access-comparison','resolve-obstruction','service-summary')
def intervening(c):
    if c.op=='service-summary':
        c.expect('')
        c.require('operator')
        rows=[x for x in c.s['workLog'] if 'differenceNs' in x]
        # Never subtract one person's delay from another's. An excessive signed
        # measurement must not make the aggregate impossible to serialize.
        delay=sum(max(0,x['differenceNs']) for x in rows)
        c.set('reported comparisons only',against='service',comparisons=len(rows),
              blocked=sum(x['blocked'] for x in rows),lostTasks=sum(x['lostTask'] for x in rows),
              extraSteps=sum(x['extraSteps'] for x in rows),additionalNs=min(MAX_INT,delay),
              clipped=delay>MAX_INT)
        return
    resolve=c.op=='resolve-obstruction'
    c.expect('line quiet busy condition' if resolve else 'line quiet busy')
    who=c.holder()
    line=c.d['line']
    r=compare(c.d['quiet'],c.d['busy'])
    task=c.d['quiet']['task']
    index=c.s['obstruction'].setdefault(who,{}).setdefault(line,{'open':{}})
    current=index['open'].get(task)
    entry={'person':who,'at':c.now,'seq':c.seq,'act':c.request,'line':line,
           'quiet':c.d['quiet'],'busy':c.d['busy'],**r}
    if resolve:
        # A separate clean sample alone cannot close somebody's report.
        need(current and current['act']==c.d['condition'] and not r['pressure']
             and not c.d['busy']['decisions'] and not c.d['busy']['dismissals'],
             'name your current condition and repeat the unobstructed task')
        c.fresh_after(current['at'])
        entry['resolves']=current['act']
        del index['open'][task]
        index['resolved']=c.request
    elif r['pressure']:
        if current:
            entry['updates']=current['act']
        index['open'][task]={'seq':c.seq,'at':c.now,'act':c.request}
    c.s['workLog'].append(entry)
    index['last']=c.request
    status=access_status(c.s,who,line)
    c.set('resolution recorded' if resolve else 'service comparison',
          record=c.request,accessStatus=status,**r)
