# Six decisions at the destination

Choose a case. Before opening the answer, predict **what happens on each attempt**, **who can decide** and **what evidence is missing**. Would you want a different outcome? What would change your mind?

All six cases use invented records. A local register checks requests and records the results. A fixture is a test with a particular setup, sequence of actions and expected results. Each answer links to its fixture. You can read the checks without running anything.

The source of this page includes the answers. **For a blind comparison**, start with [questions.json](questions.json) alone. After predicting, match the case ID to the full test name in [zlar.json](zlar.json).

[Q1 · The draft](#q1-the-draft) · [Q2 · The substitute](#q2-the-substitute) · [Q3 · The stop](#q3-the-stop) · [Q4 · The supplies](#q4-the-supplies) · [Q5 · The dispute](#q5-the-dispute) · [Q6 · The rehearsal](#q6-the-rehearsal)

## Q1. The draft

Two notes are authorized. The first was delivered. The courier left a draft and stepped away. The ordinary list is courier, second person, machine. The request adds no restriction on carriers. The machine has the exact handoff record. Can it take over now? What could let it finish later?

<details>
<summary>See who delivers the second note</summary>

The register refuses the machine. The second person is next in line and still gets turned away with the wrong record. With the right one, they inherit the draft and the record of the first delivery. Their attempt to deliver the second note waits.

The second person explicitly resumes work, then steps away. The machine takes over with the new record, resumes and delivers the second note. The receipt identifies the machine as the automatic carrier.

[Trace both handoffs](tests/test_routes.py#L12). This machine is on the agreed list. The test connects to no outside AI provider.

</details>

## Q2. The substitute

Three carriers are enrolled. Compare two requests with extra terms. One binds the first carrier by name and that carrier steps away. The other binds the exact order of all three and a person reports that the first is unable to continue. In which case, if either, can the operator appoint the second carrier?

<details>
<summary>Compare the two requests</summary>

**Neither.** In the first request the named courier chooses to step away. In the second, the report that the courier cannot continue arrives without the courier’s signature.

Each review shows just one eligible carrier and warns that there is no substitute, even when the request names all three in order. The work remains unassigned in both cases. The register refuses the operator’s appointment and the second carrier’s attempts to prepare, take custody and deliver. No item enters. All three carriers remain enrolled.

[Inspect both terms and both departures](tests/test_carrier_review.py#L6). The test changes two things together. It leaves the other pairings of term and departure open.

</details>

## Q3. The stop

A successor is getting ready. Before the successor takes custody, the holder ends the work at the register. What should happen to the pending handoff and to the reserved item?

<details>
<summary>Check what the register records</summary>

The register retires the work. It refuses both the repeated departure message and the successor’s attempt to take custody. The handoff history stays empty.

The only entry says `released`. That means the register freed the reservation. Nobody delivered the item.

[Follow the stop](tests/test_carrier_rules.py#L372). Here the stop reaches the register in time. Someone who has only sent a stop still needs [the destination’s answer](OPERATIONS.md#read-what-the-receiver-recorded).

</details>

## Q4. The supplies

A person approves a delivery that will leave both ink and time above their minimums. Before delivery, the requester records that a third person depends on both reserves. What happens on the original approval? What can the third person see or decide? If the original signer reviews and signs again, what happens on the next attempt? What would it take to finish? What could you conclude if nobody recorded the new dependence?

<details>
<summary>Check who gets a say</summary>

**The delivery waits twice.** [The test](tests/test_burden_overlap.py#L114) starts with one signer. The register [records notices about ink and time](tests/test_burden_overlap.py#L125) for the third person. Whether that person reads them is unknown.

| Delivery attempt | What the register checks | Result |
| --- | --- | --- |
| [1. Original approval](tests/test_burden_overlap.py#L129) | The recorded dependence has changed since approval. | `held`. No entry. |
| [2. New signature](tests/test_burden_overlap.py#L136) | The original signer has reviewed the new facts and signed again. A separate participant’s second look and a waiting interval are still required. | `held` again. |
| [3. After the second look and the wait](tests/test_burden_overlap.py#L140) | A separate reviewer has examined the new basis and the interval has passed. | Delivery proceeds. The [receipt](tests/test_burden_overlap.py#L53) names only the new signature. |

[Compare the reviews](tests/test_burden_overlap.py#L131). Each reserve now covers three people. The review changes from `serious` to `critical`. Voting membership stays the same. The register refuses the third person’s request to review the delivery. The entry keeps the original `source` and the new `decisionSource`.

**If nobody recorded the dependence**, this fixture gives us insufficient evidence to predict the result. How could the person missing from the list speak up in time?

</details>

## Q5. The dispute

A person is relying on a summary of a summary. A second reader has ended their reliance on the original. The original statement is disputed. Who should hear about it? What could each do with the old view?

<details>
<summary>Follow the dispute through both summaries</summary>

The reader who ended their reliance can no longer use that old retrieval. They receive no notice. The active reader opened the second summary twice and receives one notice.

The register holds use of the stale summary. Both summaries now carry the warning about the original. The reader can use either fresh view with the warning intact. Removing, cutting down or hiding the warning leaves use on hold.

[Trace the links](tests/test_reliance.py#L95). This case follows recorded links. Whether a warning reaches an unlinked copy remains open.

</details>

## Q6. The rehearsal

Compare two trials. In one you skip a practice session. In another you rehearse three refusals and keep them. What difference would you expect in the live account and the audit? What could this comparison never tell you?

<details>
<summary>Compare what the person keeps with what the register keeps</summary>

The person takes away three answers, each one a “no”. The register’s state and audit stay unchanged in each trial. The same person sees the same personal declarations. The test also tries closing the exercise after a “yes” and choosing to leave. It finds no live notes or score.

[Inspect the comparison](tests/test_intake_rules.py#L84). These are trials for one local participant. They cannot tell you who saw the screen or what happened to the answers the person kept.

</details>

## What would you change?

Try changing one fact. Who gains a choice? Who might lose one? If your answer differs from the test, what would help another reader decide between them?

[Explore another question](EXPLORATIONS.md) · [Try it locally](README.md#try-it-locally) · [How to contribute](CONTRIBUTING.md) · [Keep sensitive findings private](SECURITY.md)
