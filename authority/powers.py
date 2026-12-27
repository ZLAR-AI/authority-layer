"""Role descriptions and office request handling."""
from .kernel import operation, need
from .codec import word, unique, digest, require

ELIGIBLE=frozenset()
LOCAL_ONLY='Direct presentations to this private collection. No service appointment.'


DUTIES = {
    'agent':'Present work, request a place or use an existing instruction.',
    'scheduler':'Read declared unavailable dates in the permitted view.',
    'supplier':'Submit, dispute, correct or retract a statement.',
    'carrier':'Accept custody, object or present an authorized item.',
    'auditor':'Request a local examination or record a discrepancy.',
    'examiner':'Examine admitted records under the selected procedure and time limits.',
    'reader':'Request a clearing statement if enabled.',
    'attester':'Submit or correct evidence within the assigned scope.',
    'caretaker':'Preserve the enrolled instrument under its existing terms.',
    'knocker':'Report a concern using a class credential.',
    'operator':'Record service conditions and account for handling or reassignment.',
    'reviewer':'Review independently or witness a critical choice.',
    'custodian':'Retain evidence or hold a specified consequence.',
    'support':'Perform the assigned handling duty.',
}


def existing(terms):
    roles=terms['roles']
    require(set(roles)==set(DUTIES) and not terms['officePowers'],'only existing functions')
    return {'roster':digest(roles),'functions':dict(DUTIES),'officeGrants':[],
            'basis':'Enrollment takes the role list as input. Its origin is unverified.',
            'loss':'A missing witness or custodian can block work. Carrier deadlines can expire. '
                   'Host loss can prevent reading and entry. Silence supplies no answer or replacement.'}


def eligibility(power):
    return power in ELIGIBLE


@operation('office-request')
def request(c):
    c.expect('office powers')
    need(c.by==c.s['pins']['prior'],'prior mandate required')
    names=c.d['powers']
    need(word(c.d['office'],140) and unique(names,1,128,test=lambda n:word(n,256)),'name each power')
    c.keep('refused','no service grant',considered=len(names),granted=[],
           withheld=[k for k in names if not eligibility(k)],scope=LOCAL_ONLY)
