"""The next standard delivery time comes from the signed rhythm and activation."""
from .kernel import notice, advance
from .codec import digest


def next_slot(s,when):
    start=s['activation']['at']
    beat=s['terms']['limits']['notice']
    return start+(max(0,when-start)//beat+1)*beat


def later(c,person,kind,**details):
    key=digest([c.request,person,kind,details])
    c.s['due'][key]=dict(recipient=person,due=next_slot(c.s,c.now),kind=kind,details=details)
    return c.s['due'][key]['due']


@advance
def present_due(c):
    if not c.s['terms']:
        return
    for key,n in sorted(list(c.s['due'].items()),key=lambda x:(x[1]['due'],x[0])):
        if not c.passed(n['due']):
            continue
        person=n['recipient']
        if n['kind']=='a changed fact':
            p=c.s['people'][person]
            quiet=max((p.get('returnAt') or 0)+c.w['quiet'],p.get('defer',0))
            if not c.passed(quiet) or p['absent'] or p['competing'] or p['loss']:
                continue
        notice(c.s,person,n['kind'],c.now,scheduled=n['due'],**n['details'])
        del c.s['due'][key]
