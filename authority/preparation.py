"""Unsigned preparation on the holder's own files. No time, key, register or submission."""
from . import client
from .ceremony import reference
from .codec import digest, fields, identifier, integer, public, require, verifies


def place(pins, request, caller, token, expiry):
    """The issuer can sign a single place for this caller and exact request."""
    client.check_pins(pins)
    require(type(request) is dict and public(caller) and identifier(token)
            and integer(expiry,1),'request, caller, unused name and expiry required')
    return dict(book=pins['book'],caller=caller,request=digest(request),id=token,until=expiry)


def paid(pins,request,caller,issuer,proof):
    require(verifies(proof,issuer,'attention'),'verify the enrolled issuer')
    b=proof['body']
    require(b==place(pins,request,caller,b['id'],b['until']),'ticket for another request')
    return {'request':request,'ticket':proof}


def reply_to(pins,packet,reply,operation,actor=None):
    client.check_pins(pins)
    data=client.checked_act(pins,packet,operation,actor)
    require(type(reply) is dict and reply.get('kind')=='caller-reply','use the caller copy')
    return data,client.accepted(pins,packet,reply)


class Original:
    """A commitment for precisely the original request. The desk checks its private basis."""

    def __init__(self,pins,packet,reply):
        data,result=reply_to(pins,packet,reply,'ask')
        body=data['request']
        require(fields(data,'request ticket') and result.get('ask')==digest(packet)
                and result.get('occurrence')==body['occurrence'],'need the original admitted request')
        self.pins=pins
        self.caller=packet['by']
        self.ident=digest(packet)
        self.body=body
        self.fingerprint=digest(body)

    def target(self):
        return dict(ask=self.ident)

    def reservation(self):
        # No vote or personal review, even by reference, enters this request.
        return dict(ask=self.ident,basis={'original':self.fingerprint})

    def entry(self,commit,reply,row):
        data,result=reply_to(self.pins,commit,reply,'commit',self.caller)
        require(data==self.reservation() and result['commitment']==digest(commit)
                and row in result['rows'] and digest(self.body)==self.fingerprint,
                'different commitment or row')
        item=next((x for x in self.body['batch'] if x['id']==row),None)
        require(item,'row outside this request')
        return dict(ask=self.ident,row=row,content=digest(item))


class Reading:
    """One holder's signed review. Keep this on their side of the desk."""

    def __init__(self,pins,packet,reply):
        data,result=reply_to(pins,packet,reply,'review-ask')
        require(fields(data,'ask') and result.get('review')==digest(packet)
                and result['step']['occasion']==digest(packet)
                and result['step']['kind']=='yes','review does not match the ask')
        self.pins=pins
        self.ask=data['ask']
        self.review=digest(packet)
        self.shown=digest(result['view'])
        self.timing=result['step']['timing']

    def exercise(self,at,duration):
        from .work import try_duration
        return try_duration(self.timing,at,duration)

    def close(self):
        return dict(ask=self.ask,review=self.review,shown=self.shown)

    def _choice(self,until):
        require(integer(until,1),'name an absolute end for this yes')
        return dict(**self.close(),until=until)

    def support(self,person,until):
        require(public(person),'identify the deciding holder')
        return dict(reference(person,'yes',self.review,self._choice(until)),witness=None)

    def choice(self,person,until,confirmation,response,expected):
        data,result=reply_to(self.pins,confirmation,response,'confirm-choice',expected)
        require(data==self.support(person,until) and result.get('permission') is False,
                'need separate confirmation of that exact choice')
        return self._choice(until)
