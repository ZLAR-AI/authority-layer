"""Compare a signed rendering with the exact private reading issued to its maker."""
from .codec import MAX_INT, digest, fields, integer, public, word
from .kernel import operation, need, hold
from .faces import _dated
from .evidence import challenged_rows, forward_notices, may_read, record_fact, usable_statement, visible


FORMS=('summary','paraphrase','quotation','translation','downstream record','score')


def draft(c,line,view):
    """An authorized reliance reading can also request a single derivative."""
    item=c.d['derivative']
    need(c.d['kind']=='reliance' and (c.role('supplier') or c.role('examiner')),
         'a derivative requires both reading and writing authority')
    need(fields(item,'form value') and item['form'] in FORMS and
         (integer(item['value'],-MAX_INT) if item['form']=='score' else word(item['value'])),
         'name a derivative and its value')
    hold(usable_statement(c,view),'source no longer usable')
    page=dict(challenges=view['challenges'],source=view['id'],maker=c.by,asOf=c.now,
              until=view['until'],basis=digest(view),**item)
    c.out['draft']=page
    remember(c,line,page)


def history_page(rows,at):
    # Compare the dated face the caller actually received, including its notice.
    page=dict(asOf=at,statements=rows)
    _dated(page,at)
    return page


def issue_history(c,line,supplier):
    # The inquiry still returns only dated, individual statements. A reader
    # cannot gain authority to issue claims by asking for this history.
    if (c.role('examiner') or c.role('supplier')) and public(supplier):
        remember(c,line,history_page(c.out['statements'],c.now),supplier=supplier)


def remember(c,line,page,**context):
    c.s.setdefault('issuedPresentations',{})[c.request]=dict(
        maker=c.by,line=line,at=c.now,basis=digest(page),**context)


@operation('file-presentation')
def file_presentation(c):
    """The maker can file one signed rendering of this particular copy."""
    c.expect('issue basis shown')
    token=c.d['issue']
    issued=c.s.get('issuedPresentations',{}).get(token)
    need(issued and issued['maker']==c.by and issued['basis']==c.d['basis']
         and 'filed' not in issued and may_read(c,issued['line']),'unavailable presentation')
    history='supplier' in issued
    if not history:
        reading=c.s['reliance'][token]
        need(not reading.get('closed'),'closed reliance')
        forward_notices(c,reading['subject'])
    issued['filed']=c.request
    page=c.d['shown']
    # Compare to issuance first. A later challenge cannot turn a faithful
    # earlier copy into a misstatement. The owner can recover the original
    # signed act and comparison. A refusal gives callers no private details.
    if digest(page)!=issued['basis']:
        finding=dict(kind='misstatement of record shape' if history else 'derivative misstatement',
                     maker=c.by,issue=token,issuedAt=issued['at'],basis=issued['basis'])
        if not history:
            finding.update(source=reading['subject'],challenges=reading['view']['challenges'])
        c.keep('refused','signed rendering differs from the issued copy',misstatement=finding)
        return
    if history:
        rows=challenged_rows(c.s,issued['line'],issued['supplier'])
        if digest(history_page(rows,issued['at']))!=issued['basis']:
            c.keep('held','statement history changed')
            return
        c.set('individual statement records matched',record=c.request)
        return
    view=visible(c.s,reading['subject'])
    if digest(view)!=page['basis'] or not usable_statement(c,view):
        c.keep('held','source changed or no longer usable')
        return
    reading['uses'].append(dict(act=c.request,at=c.now,view=view))
    reading['lastUseSeq']=c.seq
    record_fact(c,issued['line'],str(page['value']),view['until'],None,[view['id']],
                derivative=dict(form=page['form'],value=page['value']))
