"""Local, unsigned preparation and exact comparison. No key or desk unlock."""
from __future__ import annotations

from .ceremony import reference
from .codec import (digest, encode, fields, identifier, integer, public, require,
                    unique, verifies)
from .enrollment import declaration, duties, review_material
from .record import valid_packet, receipt_ok
from .terms import check_terms, LOCAL


def check_pins(pins):
    require(fields(pins,'book prior services created scope version') and
            integer(pins['version'],1,1) and identifier(pins['book']) and
            pins['scope']==LOCAL and public(pins['prior']) and
            unique(pins['services'],3,3,public) and pins['prior'] not in pins['services'] and
            type(pins['created']) is list and len(pins['created'])==3 and
            all(integer(x) for x in pins['created']), 'invalid local pins')


def review(terms, person):
    material=review_material(terms,person)
    return {'review':material, 'material':digest(material), 'arrangement':digest(terms),
            'risks':digest(material['terms']['tradeoffs'])}


def checked_act(pins, packet, op=None, actor=None):
    require(valid_packet(packet,pins['book']), 'unverified act')
    body=packet['body']
    require(op is None or body['op']==op, 'different operation')
    require(actor is None or packet['by']==actor, 'different signer')
    return body['data']


def checked_reply(pins, reply, packet=None):
    service,_,witness=pins['services']
    book=pins['book']
    require(receipt_ok(reply,service,book) or verifies(reply,service,'caller-reply')
            or verifies(reply,witness,'local-confirmation') or verifies(reply,service,'door-receipt'), 'unverified desk reply')
    body=reply['body']
    require(body.get('book')==book,'different desk')
    if packet is not None:
        checked_act(pins,packet,'knock' if reply['kind']=='door-receipt' else None)
        key='act' if reply['kind']=='local-confirmation' else 'request'
        require(body.get(key)==digest(packet),'response is for a different act')
    return body


def accepted(pins, packet, reply):
    body=checked_reply(pins,reply,packet)
    require(reply['kind'] in ('caller-reply','receipt') and body.get('status')=='ok',
            'need a matching successful response')
    return body['result']


def proposal(pins, terms, proof):
    check_terms(terms)
    require(verifies(proof,pins['services'][0],'declaration',declaration(pins['book'],terms)),
            'receiver declaration and terms must match')
    return {'terms':terms,'declaration':proof}


class Election:
    """Build unsigned inputs only from a specific received proposal and signed steps."""

    def __init__(self,pins,packet,reply):
        data=checked_act(pins,packet,'propose-setup',pins['prior'])
        require(fields(data,'terms declaration'),'setup fields')
        proposal(pins,data['terms'],data['declaration'])
        result=accepted(pins,packet,reply)
        self.pins=pins
        self.terms=data['terms']
        self.id=digest(packet)
        self.arrangement=digest(self.terms)
        require(result['proposal']==self.id and result['arrangement']==self.arrangement,
                'different proposal')
        self.required,self.helpers=duties(self.terms)

    def duty(self):
        return {'book':self.pins['book'],'proposal':self.id,'arrangement':self.arrangement}

    def bundle(self, consents):
        require(1<=len(consents)<=128,'one to 128 independent consents')
        seen=set()
        for signed in consents:
            key=signed['by']
            require(key in self.required|self.helpers and key not in seen
                    and verifies(signed,key,'accept-duty',self.duty()),
                    'unknown, repeated or mismatched duty')
            seen.add(key)
        return {'proposal':self.id,'consents':consents}

    def start(self,person,shown):
        require(encode(review(self.terms,person))==encode(shown),'different personal review')
        return {'proposal':self.id,'material':shown['material']}

    def choose(self,packet,reply,selection):
        data=checked_act(self.pins,packet,'start-setup')
        person=packet['by']
        shown=review(self.terms,person)
        result=accepted(self.pins,packet,reply)
        require(data=={'proposal':self.id,'material':shown['material']}
                and result['review']==digest(packet),'different start')
        p=self.terms['people'][person]
        require(fields(selection,'roster clearing readers') and
                selection['roster'] in p['help']['alternatives'] and
                selection['clearing'] is p['clearing'] and selection['readers']==p['read'],
                'state your own roster, clearing and readers for this review')
        return {'proposal':self.id,'review':digest(packet),'arrangement':self.arrangement,
                'risks':shown['risks'],**selection}

    def occasion(self,packet,reply):
        data=checked_act(self.pins,packet,'choose-setup')
        who=packet['by']
        result=accepted(self.pins,packet,reply)
        choice=digest(packet)
        step=result['step']
        require(data['proposal']==self.id and data['arrangement']==self.arrangement and
                who in self.terms['people'] and result['choice']==choice and
                step['occasion']==choice and step['kind']=='confirm-setup','different choice')
        exact={'proposal':self.id,'choice':choice}
        return reference(who,'confirm-setup',choice,exact),exact

    def support(self,packet,reply,witness):
        label,_=self.occasion(packet,reply)
        expected=self.terms['safety'][packet['by']]['witness']
        require(checked_act(self.pins,witness,'critical-presence',expected)==label,
                'different witness statement')
        return {**label,'witness':witness}

    def finish(self,packet,reply,confirmation,response):
        _,exact=self.occasion(packet,reply)
        expected=self.terms['safety'][packet['by']]['confirm']
        content=checked_act(self.pins,confirmation,'confirm-choice',expected)
        require(content==self.support(packet,reply,content['witness']),'different confirmation')
        accepted(self.pins,confirmation,response)
        return exact
