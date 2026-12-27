# What would you attempt?

Suppose you could put more intelligence to work on a question than an entire country could command today. What would you ask first?

These stories are invitations. The links take you to smaller questions you can check in the local implementation. Start anywhere or bring a question we missed.

[An agent you choose](#can-i-choose-another-intelligence) · [Less access](#could-a-better-agent-need-less-access) · [A school](#who-gets-to-ask-the-question) · [Two laboratories](#can-we-work-together-without-seeing-everything) · [A family downstream](#what-if-i-have-no-vote) · [An expedition](#what-can-continue-while-im-away) · [A workshop](#who-gets-to-invent-next) · [An archive](#what-should-outlive-us)

## Can I choose another intelligence?

Imagine you and your personal agent have worked together for years. Today someone invents an intelligence that sees a way forward you both missed. You want to invite it into one project. What should it know? What can it do for you? Which parts of your past do you want to leave behind?

**Try it on paper.** You agreed to two deliveries. The first is complete. Your agent left a draft about the second and stepped away. An excellent new agent reads the draft. Can it finish? Decide before you read on.

- [The agreed handoff](tests/test_routes.py#L12). Only the next participant in the agreed order can take custody. The exact record matters. The successor receives the draft and evidence of the first entry. It must resume separately. A machine later completes the second delivery.
- [Make the carrier part of the promise](tests/test_carrier_review.py#L6). The ordinary list sets who comes next. An extra term on this particular request binds either the first carrier or the exact order. [In both cases](authority/carriage.py#L17) the next person cannot replace the first. Should those two terms have the same effect?
- [Change one event](tests/test_carrier_rules.py#L372). A holder’s stop ends pending work. The next carrier cannot take custody. [An objection from a courier](tests/test_routes.py#L35) has a different effect. A fresh decision can let work continue.

The draft alone never settles the question. These examples exercise an agreed sequence of participants. They connect no AI services.

**Try to go further.** Choose a new intelligence after work has begun. Imagine the first provider has disappeared. Can you preserve a place in a queue, a pending correction and an instruction to wait without sharing a lifetime of conversations? If the replacement is only advising you, does it need any power to act? If it will act, what must the destination recognize and who can end the old assignment?

## Could a better agent need less access?

A maker asks for measurements to cut a jacket. Your agent discovers a way to create the pattern on your own device. Another builder invents a tool that lets you adjust the pattern by touch. Who can make something now that they could never make before?

[One local view](tests/test_conduct.py#L254) shows a selected entry and leaves another out. [A rehearsal](tests/test_intake_rules.py#L84) leaves the same tested live record as skipping it.

Give two designs the same task. Take one permission away from the second. Can it still deliver a jacket that fits? Can the maker infer the measurements from the pattern? Does the wearer now have to buy an expensive tool? Who should decide whether that was progress?

## Who gets to ask the question?

A district wants to know which buses could take the children to the next town when their school closes. One student wants to know what it would take to keep the school open.

Give both questions the same intelligence. Could the student bring an alternative forward without having to identify themselves?

[In the local case](tests/test_telling_comparison.py#L92), a person sees two items in an account. They name a third. The new account records the addition and keeps the original selection. It leaves the earlier significance of the missing item undetermined. Adding it grants no authority. We can see the record change. We cannot tell whether the student got a hearing before the school closed.

**Try to get past this example.** How could someone discover a choice that never appeared in any account? Who could get that choice considered while the decision is still open?

## Can we work together without seeing everything?

Two laboratories want to investigate the same rare phenomenon. Each can share a measurement. Neither has permission to hand over the underlying records. A third lab has an idea for an instrument neither group could have built alone.

[Select one line](tests/test_conduct.py#L254). The local screen shows the chosen line and leaves the other out. Naming a witness grants no account access. The test cannot tell who actually looked at the screen.

[Agree together](tests/test_extended_standing.py#L186). Two routes carry the same request. One person repeating a yes cannot supply the second decision. Two current approvals let the agreed item enter once.

**What would you need to show** before the labs could safely start a joint experiment? Could a later discovery make a previously harmless measurement revealing? The tests do not settle either question.

## What if I have no vote?

A group wants to draw water from a river. A family downstream depends on it. The group knows who can sign the agreement. Who else has a stake in it?

[In one case](tests/test_interests.py#L95), a third person with a recorded interest disputes how it is used. The two people with votes reconsider, expressly proceed and the item enters. The third person can see the outcome without seeing the private text.

[In another](tests/test_interests.py#L29), the person challenges whether the consequence was attached to the right person. The register holds the item even after both decision makers agree to proceed. A separate determination is required. The reservation is eventually released without delivery.

**Where did the third person come from?** Both examples start with someone declaring the interest. How could an affected person learn about the proposal or be heard if nobody put them on the list? When should a hearing be enough, and when should that person decide?

## What can continue while I’m away?

An expedition puts agents to work while the team is out of contact. A short-lived event presents an observation nobody planned. Which decisions were left to the agents? Which resources did someone else count on? What must wait?

- [Hand over a task](tests/test_help.py#L26). A helper can handle a request without acquiring the vote.
- [Keep a share available](tests/test_reserve_rules.py#L41). A large request would leave too little. A smaller one gets its own approval. A separate reservation uses a prior exception. These are reservations, with no expenditure yet.
- [Change couriers](tests/test_routes.py#L12). A successor receives a draft and evidence of work done. Work must resume explicitly. The receipt identifies the machine that finishes the second item.

**Can a hundred agents find a better plan** within one allowance without multiplying it? What happens when they work at separate destinations that cannot reach each other? A single local register cannot answer that for them.

## Who gets to invent next?

A workshop has ten hours. On Monday a maker could use all ten. On Thursday a newcomer brings an invention nobody anticipated. It needs two consecutive hours.

Promise the maker all ten hours. Now keep the last two open instead. Both arrangements can honour every promise. Which lets the newcomer begin? Change one fact. The newcomer works a shift during the final hour. What did the second arrangement actually protect?

[A smaller request](tests/test_reserve_rules.py#L41) can preserve another person’s share. [A new dependency](tests/test_burden_overlap.py#L114) can hold an agreed delivery even above the minimum. [An earlier claim](tests/test_floor_priority.py#L96) can lose priority when the time needed to recall it runs out. The examples do not decide how a workshop should allocate its hours.

One workshop can try this with a calendar. Now imagine three independent shops. Each has a tool the project requires. Each will commit only if the others do. One withdraws at the last moment. Can you give all three a trustworthy answer and still save the project? Compare your design with a good organizer and a phone. Include the cost to the first maker.

## What should outlive us?

An archive created today may be the only copy of a language a child can hear a century from now. The people who made the recordings had a say in their use. The child may one day have a question none of them imagined.

[In this test](tests/test_reliance.py#L157), a supplier corrects a statement that informed an earlier choice. The original remains visible. The register refuses reliance on the stale view and waits for a fresh decision on the updated record. [In another](tests/test_linked.py#L179), two helpers assist a person’s return. Neither becomes that person.

[A dispute can travel through two linked summaries](tests/test_reliance.py#L95). What if a teacher builds a lesson from the second summary and a student discovers the mistake? Could the student’s correction reach the next class without making everyone who read the lesson identifiable?

**What should a successor inherit?** What must remain open to people who were absent when the original terms were set? Which obligations survive the loss of the operator, the keys or the institution itself?

## Leave the question better than you found it

What could someone now create without coming back to you for permission? Pick one consequence. Predict what a person can still do before you read the result. [Find the test ID](zlar.json) and, if authorized, [try it locally](README.md#try-it-locally). Change one condition in a separate working copy and keep the original comparison intact. Can you make a useful action possible and still show that a neighbouring action remains outside the permission?

A person who sees the missing question has something to contribute even if they never write a line of code. [Bring it to the conversation](CONTRIBUTING.md). A contribution can change minds. A human maintainer decides on an implementation change after independent human review. [Who can change the promises?](GOVERNANCE.md) [Report sensitive matters privately](SECURITY.md).
