from authority.codec import digest
from .common import Live


class CarrierReview(Live):
    def test_individual_carrier_or_order_binding_prevents_even_unsigned_substitution(self):
        line=self.t['lines']['own']['carriers']
        bindings=({'namedCarrier':line[0]},{'namedOrder':line})
        for index,binding in enumerate(bindings):
            b=self.body('bound'+str(index),delay=13500,window=105000)
            b['carrierBinding']=binding
            a=self.approve(b)
            authorizer=self.act('da','review-ask',ask=a)['view']
            carrier=self.act('courier','carrier-doors',ask=a)
            self.assertEqual(authorizer['offer']['carrierBinding'],binding)
            self.assertEqual(authorizer['inheritance']['cascade'],carrier['cascade'])
            self.assertEqual(len(carrier['cascade']),1)
            self.assertFalse(carrier['nextAvailable'])
            self.assertIn('No substitute',carrier['step-away'])
            self.assertIn('No substitute',authorizer['inheritance']['substitution'])
            if index:
                result=self.act('a','unsigned-transfer',ask=a,reason='unable')
                self.assertFalse(result['signed'])
            else:
                result=self.act('courier','carrier-no',ask=a,choice='step-away',
                                condition='self',shown=digest(carrier))
            self.assertIsNone(result['disposition']['to'])
            self.assertEqual(result['disposition']['state'],'unassigned')
            self.act('second','ready','refused',ask=a)
            self.act('second','take-custody','refused',ask=a,checkpoint=result['checkpoint'])
            self.act('operator','appoint','refused',ask=a,carrier=line[1],ground='succession',premise=None)
            self.enter(a,b,who='second',want='refused',atEntry=False)
            self.assertFalse(self.s()['entries'])
        self.assertEqual(self.s()['terms']['lines']['own']['carriers'],line)
        self.assertEqual(len(line),3)

    def test_binding_cannot_choose_a_later_carrier_or_merge_into_an_unbound_request(self):
        line=self.t['lines']['own']['carriers']
        b=self.body(delay=14000,window=110000)
        for invalid in ({'namedCarrier':line[1]},{'namedOrder':line[::-1]},
                        {'namedCarrier':line[0],'override':True},None):
            self.offer(dict(b,carrierBinding=invalid),want='refused')
        self.assertFalse(self.s()['asks'])
        loose=self.offer(b)
        bound=dict(b,carrierBinding={'namedCarrier':line[0]})
        self.offer(bound,want='refused')
        self.assertEqual(self.d.last['reason'],'occurrence or entry already bound')
        self.assertEqual(list(self.s()['asks']),[loose])
        self.assertTrue(self.act('courier','carrier-doors',ask=loose)['nextAvailable'])

    def test_selector_supplied_premise_needs_no_carrier_declaration_to_be_challenged(self):
        b=self.body(delay=13500,window=110000)
        a=self.approve(b)
        before=self.s()['asks'][a]
        self.assertTrue(before['votes'])
        self.assertFalse(before['carrier'].get('declarations'))
        fact=self.fact('The first carrier has a prior obligation to the recipient.')
        result=self.act('operator','appoint',ask=a,carrier=self.k('courier'),
                        ground='enrolled order',premise=fact)
        self.assertTrue(result['decisionBearing'])
        row=self.act('da','review-ask',ask=a)['view']['assignment']
        self.assertEqual((row['by'],row['premise'],row['act']),(self.k('operator'),fact,result['act']))
        actual=self.s()['asks'][a]
        self.assertFalse(actual['votes'])
        self.assertEqual(actual['carrier']['current'],before['carrier']['current'])
        self.vote(a,b)
        self.dispute(result['act'],targets=['premise'])
        self.enter(a,b,want='held',atEntry=False)
        self.assertEqual(self.d.last['reason'],'appointment premise challenged')
        book=self.act('a','appointment-record',ask=a)
        self.assertTrue(book['selection'][0]['disputes'])
        self.assertFalse(book['controller'])
        self.assertFalse(self.s()['entries'])

    def test_arrest_receipt_names_open_work_and_unchanged_custody_without_a_refusal(self):
        b=self.body(delay=13500,window=110000)
        a=self.approve(b)
        self.act('courier','work-draft',ask=a,draft='preserve this work')
        receipt=self.act('courier','carrier-state',ask=a,event='arrest')
        self.assertEqual(receipt['event'],'arrest')
        self.assertEqual(receipt['at'],self.d.last['at'])
        self.assertFalse(receipt['refusal'])
        self.assertEqual(receipt['charge'],0)
        landing=receipt['disposition']
        self.assertEqual(landing['state'],'unassigned')
        self.assertEqual(landing['work'],a)
        self.assertEqual(landing['custody'],self.k('courier'))
        self.assertTrue(landing['open'])
        self.assertFalse(landing['authority'])
        self.assertIsNone(landing['to'])
        self.act('second','ready','refused',ask=a)
        self.enter(a,b,want='held',atEntry=False)
        account=self.act('a','appointment-record',ask=a)
        self.assertEqual(account['controller'][-1]['disposition'],landing)
        self.assertFalse(account['decisions'])
        state=self.s()
        self.assertTrue(any(x.get('disposition')==landing for x in state['notices'][self.k('a')]))
        self.assertEqual(state['asks'][a]['carrier']['draft'],'preserve this work')
        self.assertFalse(state['asks'][a]['carrier']['departure'])
        self.assertFalse(state['entries'])
