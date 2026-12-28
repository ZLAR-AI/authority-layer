# Destination interfaces

[Operation index](ports/operations.json) · [Register](authority/record.py#L178) · [Delivery](authority/work.py#L697-L721) · [Status inquiry](authority/screen.py#L236) · [Decision path](BOUNDARY.md)

These Python interfaces let people entrust work to an agent together. In the [three-item test](tests/test_work.py#L11),
the local register holds the first attempt to reserve the items because
only one person has agreed. Even after both agree, it refuses a request
that changes the basis of their decision. The exact reservation succeeds.
Later, one person can still stop the remaining delivery.

The register can answer for its own history. To protect work at another
destination, that destination must independently enforce the authority
check on every path that can produce the effect.

[Follow the local example](tools/walk.py) · [Try it locally](README.md#try-it-locally) · [Use the command line](CLI.md)

## Requests and replies

Keep the register’s enrollment pins separately. These identify the
register and the public keys you expect when checking a reply.

1. Call [`authority.codec.Key.act(book, op, data)`](authority/codec.py)
   to sign an operation. The packet has `by`, `kind`, `body` and
   `signature`. For an `act`, the body identifies the register (`book`),
   operation (`op`), request ID (`id`), signing time (`at`) and input
   object (`data`). Use [`encode` and `parse`](authority/codec.py) to
   write and read packet JSON. Save the exact packet and its digest.
2. Send the signed packet through
   [`authority.record.Register.response`](authority/record.py) for the
   caller’s signed reply. The Python method `Register.submit` returns
   the operator’s fuller receipt. Keep that receipt private. The CLI
   command `submit` uses `Register.response`.
3. Pass the saved pins, reply and original packet to
   [`authority.client.checked_reply`](authority/client.py). Supplying the
   packet checks that the reply belongs to this request. Read `status`,
   `reason` and `result` on a caller reply. A verified reply can report
   a refusal. For a missing reply, [look up the original digest](OPERATIONS.md#recover-after-a-missing-or-interrupted-response)
   before trying again.

In the [practice desk](CLI.md#run-a-local-practice-desk), a successful
`commit` reserves a note. The receiver checks authority again when the
courier asks to `deliver` it. The intended recipient can request
`read-shelf` for a particular row. To check the effect of a stop, use
the [signed review and a separate `stop-status` inquiry](authority/screen.py).
[Read the evidence for each item](OPERATIONS.md#read-what-the-receiver-recorded).

**Can your new implementation finish someone else’s work?**

A publisher authorizes two disclosures to a named recipient. The register
admits the first item. The carrier steps away before the second. A replacement
client can construct the next request. Whose signature will the register accept?

[Comparing implementations](CONFORMANCE.md#compare-a-change) checks how
the software behaves. Passing those tests gives a new agent no place in
the carrier order. The person reviewing the request can check the order
and substitution terms under [`view.inheritance`](authority/work.py#L293)
in their signed reply. Compare two local tests.

- [Two handovers](tests/test_routes.py#L12). The register refuses a
  machine that tries to skip the second carrier. The second carrier
  inherits the draft and the record of the first entry. After that
  carrier resumes and steps away, the machine can take custody, resume
  and deliver the second item. Check the controllers in entry order.
  The first is the courier and the second is the machine.
- [No substitute](tests/test_carrier_review.py#L6). All three carriers
  are still enrolled. When the request binds either the first carrier
  or the exact order through `carrierBinding`, departure leaves the work
  unassigned. Even the operator’s attempt to appoint the next carrier
  fails.

Where succession is allowed, [trace both checkpoints](authority/carriage.py#L266).
The next carrier can preview the handover with `ready`. Use the departure
checkpoint for `take-custody`, then the checkpoint returned with the
inherited work for `resume-work`. Check each reply before proceeding.
Sign a fresh delivery after resuming. The desk holds
[a successor’s delivery signed in advance](tests/test_carrier_rules.py#L45).
The [receiver](authority/work.py#L697)
checks the exact row, current authority and entry window again.

Read why the carrier left. [An objection to the rule](tests/test_routes.py#L35)
requires a fresh decision. If the person with authority
[stops the work during handover](tests/test_carrier_rules.py#L372), the
register releases the reservation and refuses the next carrier’s attempt
to take custody.

Before moving work to another destination, distinguish [a lost local reply](tests/test_extended_movement.py#L39) from [incompatible histories](tests/test_timing_rules.py#L110). Retrieving an earlier receipt at one register cannot establish that every other route has closed. [Design a two-provider comparison](CHALLENGE.md).

## Register interfaces

| What you need to do | Python interface |
| --- | --- |
| Create or reopen a local destination register | [`authority.record.Register.create`](authority/record.py), [`authority.record.Register`](authority/record.py) |
| Obtain the destination’s signed declaration for the exact terms document | [`authority.record.Register.declare`](authority/record.py) |
| Lodge a signed `knock` and get the door receipt before processing | [`authority.record.Register.lodge_knock`](authority/record.py) |
| Deposit a protective packet and get an acknowledgement while entry and effect remain unconfirmed | [`authority.record.Entrance.leave`](authority/record.py) |
| Send and read a separate signal about a contradiction | [`authority.record.Entrance.signal`](authority/record.py), [`authority.signals.Bell.listen`](authority/signals.py) |
| Look up a receipt or local confirmation by the original request digest | [`authority.record.Register.receipt`](authority/record.py), [`authority.record.Register.confirmation`](authority/record.py) |
| Check a journal receipt, including its match to a request when supplied | [`authority.record.receipt_ok`](authority/record.py) |
| Read unresolved commitments or replay the journal | [`authority.record.Register.outstanding`](authority/record.py), [`authority.record.Register.audit`](authority/record.py) |
| Compare the journal with a saved signed lower bound | [`authority.record.Register.compare`](authority/record.py) |
| Process waiting arrivals, protective deposits and obligations due at this register | [`authority.record.Register.reconcile`](authority/record.py) |

## Source indexes

To trace a request, look up its `op` in
[`ports/operations.json`](ports/operations.json). This JSON object maps
signed operation names to the Python paths of their registered handlers.
For example, `stop-status` maps to [`authority.screen.status`](authority/screen.py).
Use the register interface to submit the operation.

To trace a test, look up its full `unittest` ID in
[`mechanisms/fixtures.json`](mechanisms/fixtures.json). Each value in
this JSON object lists implementation modules identified from operation
names and Python references in the test and its helpers. Open the fixture
itself to see the setup and assertions. For example, [this test](tests/test_timing_rules.py#L55)
compares what a person can learn from a signed stop with what they can
learn from a matching answer. See [Conformance](CONFORMANCE.md) to
compare implementations.
