# ZLAR · The authority layer

**Can delegated work survive a change of agent without outliving the authority people gave it?**

ZLAR separates the power to execute an action from the authority to decide whether it may take effect. At the last point where the [destination](authority/record.py#L178) can still refuse, it must establish [whose agreement is required](authority/work.py#L602-L649), exactly what each person authorized and [whether that authority still holds](authority/work.py#L697-L721).

[In one local test](tests/test_carrier_rules.py#L344-L370), an [agreed successor resumes the work](tests/test_carrier_rules.py#L23-L31). The requester then records a second person whose agreement is required. The register clears the earlier vote and holds delivery until both people agree.

**What if the evidence itself conflicts?** In ZLAR’s local disclosure register, **entry** makes an item retrievable by its named recipient. Two copies process the same signed withdrawal. One reports `prevented`, the other `entered`. Both pass local replay.

![Replay of a synthetic disclosure test. The initial answer is unconfirmed. The restored register processes the stop first and reports prevented. The original admits the item first and reports entered. Both local audits match. The original links a correction to the earlier answer.](register-replay.gif)

[Local test replay](tests/test_timing_rules.py#L110-L147) · Illustrative timing · [Reverse comparison](tests/test_stop_duty.py#L189-L270) · [Python setup](#try-it-locally)

```sh
python3 -B -m unittest -v -k restored_branch_can_contradict \
  -k another_signed_entry tests.test_timing_rules tests.test_stop_duty
```

Expect **two tests** and `OK`. Each answer fits its own history. Without that scope the answers appear to contradict each other. **One entry proves availability on that path. Local prevention cannot rule out entry elsewhere.**

[Two deliveries](#try-two-deliveries) · [Register architecture](BOUNDARY.md) · [Agent guide](AGENTS.md) · [Machine index](zlar.json) · [Draft Constitution](CONSTITUTION.md) · [Governance](GOVERNANCE.md)

## Can two signed answers disagree?

**What can a successor safely do with both answers?** Start by checking [who can stop this line of work](authority/protection.py#L136-L154). In the local tests, someone with a recorded interest can [object and still be overruled](tests/test_interests.py#L95-L108). The same role [cannot issue a stop](tests/test_interests.py#L29-L44).

For an authorized stop, distinguish [signing, deposit and the destination’s answer](CLI.md#sign-a-stop-place-it-and-check-the-result). If the destination applies the stop before entry, it prevents disclosure on that path. After entry, it cannot recall the item. Availability alone leaves retrieval unknown.

The animation replays a local test trace with illustrative timing. It is not a screen recording. The [first test](tests/test_timing_rules.py#L110-L147) copies the register after a test role signs a stop and before the register processes it. Each copy orders the stop and the disclosure differently.

| History | First event | Outcome | Signed answer |
| --- | --- | --- | --- |
| A · restored | Withdrawal takes effect | No entry on this copy | `prevented` |
| B · original | Item enters for the recipient | Withdrawal arrives after entry | `entered` |

**Two experiments compare the evidence in opposite directions.** An earlier signature alone cannot establish that a withdrawal reached a particular copy before entry.

- [First experiment](tests/test_timing_rules.py#L128-L147). B receives A’s assurance of prevention. B can exhibit the entry. It reports `entered` and records a correction to the earlier assurance.
- [Separate experiment](tests/test_stop_duty.py#L189-L220). Here the original prevents entry and the restored copy admits the item. Shown the restored copy’s evidence, the original retains its local `prevented` result, reports `unconfirmed` and leaves the combined count unknown. The dispute [survives a restart](tests/test_stop_duty.py#L221-L249). Even after acknowledgment, the register [records a fresh vote](tests/common.py#L201-L222) but [holds the request to reserve capacity](tests/test_stop_duty.py#L266-L270) on the affected line.

The [draft Constitution](CONSTITUTION.md#ii-the-person) requires affected work to wait where a current, consistent history cannot be shown. These cases establish a local response to conflicting evidence. They leave open how every independent destination would learn of the conflict in time.

**Can you prevent inconsistent assurances without needlessly refusing authorized work?** If your design prevents a failure a fixture requires, report both results using synthetic evidence. [Article III](CONSTITUTION.md#iii-the-builder) makes this a question about the standard itself. [How to compare implementations](CONFORMANCE.md#what-if-you-prevent-a-failure-the-test-reproduces)

## Try two deliveries

[Inspect the walkthrough](tools/walk.py#L142-L183) · [Open the diagram](two-deliveries.svg) · [Setup](#try-it-locally)

```sh
python3 -B -m tools.walk
```

The walkthrough plays all roles locally. Two items are authorized. The recipient retrieves the first. A timely stop prevents the second. Another process [reopens the register](tools/walk.py#L172-L181) and recovers the receipt. Compare these fields in the JSON output.

```json
{"promised": 2, "readable": 1, "releasedWithoutEntry": 1,
 "lateAttempt": "refused", "processReplay": "matched"}
```

`releasedWithoutEntry` counts reservations that freed capacity without making the item available. Here the register released the second reservation. The recipient could retrieve only the first item.

![Two local deliveries. The register admits the first and a timely withdrawal prevents the second.](two-deliveries.svg)

| What can you establish? | Inspect the mechanism |
| --- | --- |
| The register verified the test roles’ signatures on the exact terms and reserved capacity. | [Check the basis and votes](authority/work.py#L602-L649) · [Reserve](authority/work.py#L651-L694) |
| The destination admitted an item under the terms it recognized at entry. | [Check the carrier, content, current decisions and time window](authority/work.py#L697-L721) |
| The register returned the content to the designated recipient. Whether someone used it remains unknown. | [Read the shelf](authority/work.py#L735-L745) · [Compare three items after a stop](tests/test_work.py#L26-L37) |
| Signing a stop records a decision. Depositing it records arrival at an entrance. A signed destination answer can establish prevention for this item. | [Request a signed answer](CLI.md#sign-a-stop-place-it-and-check-the-result) · [Interpret it](OPERATIONS.md#read-what-the-receiver-recorded) |

The register controls availability on its own path. It cannot recall another copy or enforce a decision at a payment network, compute provider or device that operates independently.

## What survives a change of intelligence?

The intelligence that finishes a ten-year investigation may not exist when it begins. Can you replace every agent on the project, preserve what they discovered and keep the right to change course?

| Change one condition | What the reference checks |
| --- | --- |
| [Delegate the work](tests/test_help.py#L26) | A helper can handle the request. The register refuses its attempt to vote. |
| [Require two independent votes](tests/test_extended_standing.py#L186) | Two routes converge on one request. Repeating one person’s vote cannot supply the other’s. |
| [Replace the agent](tests/test_routes.py#L12) | A successor takes custody of a draft and prior evidence. Work waits for explicit resumption. [Other terms prohibit substitution.](tests/test_carrier_review.py#L6) |
| [Correct a premise](tests/test_reliance.py#L95) | A dispute reaches two generations of linked summaries. [Correction still requires a new decision.](tests/test_reliance.py#L157) |
| [Someone else comes to depend on a shared resource](tests/test_burden_overlap.py#L114) | The original approval becomes insufficient without anyone withdrawing it. Even a renewed signature alone fails to clear the hold. |

That last case changes whose circumstances count without granting the new person a vote. [Who can challenge that assignment?](BOUNDARY.md#who-can-change-the-decision) A system can enforce every recorded decision and still omit the person most affected.

## One mandate, two independent providers

An agent submits an order for compute. The provider goes silent. A successor has seconds to act and can reach a second provider. One history contains a binding order. In another the first provider refused it. Both look identical to the successor.

**Can a successor preserve the opportunity without risking a second obligation?** Now let the successor discover a method that needs no purchase. Which commitment survives, and whose permission would it need to use another institution’s data?

[Design the experiment](CHALLENGE.md) · [Compare nine proposed trials](TRIALS.md) · [Machine inputs](trials.json) · [Investigate another premise](EXPLORATIONS.md)

These are open problems. A working independent destination would need to enforce the decision on every route to the effect. Show where your design makes that possible, where it waits and who pays the cost of waiting.

## Try it locally

Use a disposable, isolated copy you trust, a Unix-like filesystem with private permissions and file locking, Python 3.10 or later with optimization off and `cryptography`. Run from the repository root. If needed, set up a fresh environment. Installation fetches dependencies. Use synthetic records only and keep generated keys and receipts private.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install cryptography
python3 -B -m tools.walk
```

[Compare conflicting answers](#can-two-signed-answers-disagree) · [Inspect signed records yourself](CLI.md#run-a-local-practice-desk) · [Implement the interfaces](PORTS.md) · [Run the reference suite](CONFORMANCE.md#run-a-reference-check)

## Make every advance in intelligence an advance in human freedom

What could people undertake together if they could change the intelligence, the operator and eventually the authority infrastructure itself, while retaining the decisions that belong to them?

[Predict six outcomes](PREDICT.md) · [Answer-free inputs](questions.json) · [Propose a change](CONTRIBUTING.md) · [Discuss](https://github.com/ZLAR-AI/authority-layer/discussions) · [Report sensitive findings privately](SECURITY.md)

**Candidate for public review** · [Apache 2.0](LICENSE) · [Independent review](GOVERNANCE.md#an-independent-decision) · [Who decides](GOVERNANCE.md#four-decisions) · [Draft Constitution](CONSTITUTION.md) · [Amendment and ratification](CONSTITUTION.md#v-amendment-and-ratification)
