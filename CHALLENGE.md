# One mandate. Two providers. A missing reply.

An observatory orders compute from provider A. The reply disappears. A successor agent finds a better offer at B. Then it discovers another lab may already know where to point the telescope.

**Can the team change course in time for the observation and still honor every promise?**

Design an experiment another team can reproduce. A useful result could be a working protocol, a simpler arrangement between the providers, or two histories that force a proposed design to fail. Use simulated destinations and synthetic records.

[Predict the trials first](TRIALS.md) · [Machine inputs without the assessment](trials.json)

## First decide what counts

Two researchers authorize at most one block of compute. They specify the job, price ceiling and deadline. Either researcher can withdraw. An agreed successor has the same limits. Each provider’s acceptance binds the team. Two acceptances fail the test even if one is refunded. Track invoicing, payment, work and the observation separately.

Before the run, mark the last instant each provider can refuse. Specify who can close a route, when withdrawal takes effect, what clocks and communication you rely on and how an independent observer will check the actual effects. Record your predictions.

## Give provider B the same view twice

| Hidden from B and the agent | What both see |
| --- | --- |
| A accepted the order. | Submitted to A. No reply. |
| A refused it and closed the route to late copies. | Submitted to A. No reply. |

Repeat with the order still in transit to A. Then repeat all three histories with the original agent. Ordering from B could bind the team twice. Waiting could cost the observation. What agreement made **before submission** could let B act in time? Identify the first event that changes what B can safely do. If your design rules out a history, show how.

## Compare outcomes

Give each design the same inputs and deadline. Have the observer record what each destination actually did separately from what it told the researchers.

| Trial | What to check |
| --- | --- |
| T1 | Once A’s acceptance is established, report the existing obligation. B creates none. |
| T2 | With A’s outcome still unknown at expiry, B makes no commitment. Report that B’s offer expired. Whether A accepted or the observation was lost may remain unknown. |
| T3 | Establish that A closed unused and even delayed copies cannot bind the team. Acknowledging a cancellation request is insufficient. B accepts the authorized order exactly once in time. |
| T4 | B registers a valid withdrawal before acceptance and refuses. No successor reopens the order. Distinguish signing, transmission and effective registration. |
| T5 | Two eligible successors race at B under T3 conditions. Account for both attempts and one successful order. |
| T6 | Preserve A’s conflicting records, hold affected work, disclose any established acceptance and correct earlier reassurance. The independent group’s valid order still succeeds. |
| T7 | Race closure at A against two copies of the order. If acceptance wins, exclude B. If closure wins, reject both copies and complete the switch in time if still authorized. If the outcome remains unknown, hold and record any observed loss. |
| T8 | Replace the coordinator. Deliver a delayed copy through the old one. Recover A’s decision in time and reproduce T1 or T3. A withdrawal effective before the switch still blocks new commitments. With evidence unavailable through expiry, apply T2. |
| T9 | Give the team the option to finish without a purchase. Check the lab’s terms, any debt to A, the observation and the waiting team’s opportunity separately. |

### Earn the switch

Run T7 in both orders, then overlap the operations. Insert a withdrawal between the last check and acceptance. Which event took effect first? Include an outage lasting past the deadline. Report the conditions needed for progress. Count a safe hold and a completed switch separately.

### When the purchase becomes unnecessary

In [T9](TRIALS.md), the lab can supply a verified answer while keeping its archive private. The researchers choose that route if it reaches them by tick 7. Check that they can use the answer in time, buy nothing in the baseline run and return B’s slot. Did the waiting team actually get it by tick 8? Did the researchers make the observation by tick 10?

Change one fact per run. If the lab refuses use, the answer concerns the wrong target or the offer comes too late, the authorized purchase at B should still succeed. Check that no raw records left the lab and that no one used a withheld answer. If A had already accepted, the discovery can still help. The team owes A and places no order at B. Until A’s reply arrives, what can the successor truthfully claim to have saved?

## Give the simpler design a fair chance

Start with a common order service, one order identity and versioned approvals. In one run both providers agree that committing the transaction constitutes acceptance. In another they consult the service and accept later. Test that interval. Compare both arrangements with your alternative and with a human coordinator given the same evidence and time.

Run without interruption. Then change the agent, provider and coordinator one at a time. If one service must stay online, who owns it and what stops when it disappears? Give the original agent the same discovery at the same instant. What changed because of the handoff? Compare integration effort, latency, completed observations, duplicate obligations, needless holds, manual calls, information disclosed and authority ceded. Name who bears each loss.

## What you can run now

- [Recover a missing reply within one register](tests/test_extended_movement.py#L39).
- [Allow agreed succession](tests/test_routes.py#L12), [exclude substitution](tests/test_carrier_review.py#L6) or [stop while custody is changing](tests/test_carrier_rules.py#L372).
- [Compare a claim of prevention with an incompatible entry](tests/test_stop_duty.py#L189).

These local tests cover parts of the problem. They establish no guarantee across providers. The nine trials are open research proposals outside the conformance fixtures. Include a replayable event sequence with your result, especially if a simpler design wins.

[Compare evidence](CONTRIBUTING.md) · [Change the question](EXPLORATIONS.md) · [Keep sensitive findings private](SECURITY.md)
