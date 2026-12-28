# ZLAR · The authority layer

**What would you attempt if you could put a million agents to work and keep the decisions that are yours?**

**Agents bring capability. People keep authority.** ZLAR is an open-source authority layer for consequential actions by autonomous systems. In this local reference implementation, the place where an action takes effect checks who agreed, exactly what they agreed to and whether that authority still stands.

Imagine a girl asking for a map she can read by touch. Give her a way to draw on it and she can show the town a path its maps have always missed. Now she has a question for those million agents. “Can we find a way to the library that everyone in town can use?”

She wants to share the path. May they publish her daily journey? Who else uses the path? If an agent finds a better route through somebody’s garden, whose decision is that?

People have to decide whose agreement is needed. A system can check every name on a list and still have the wrong list. [Tell us who we missed](https://github.com/ZLAR-AI/authority-layer/discussions) in your own words, using an invented example.

**Our ambition is to make every advance in intelligence an advance in human freedom.**

How much intelligence have we yet to discover because someone hasn’t had the freedom to try?

*Public candidate for review · Local reference implementation · [Draft Constitution](CONSTITUTION.md) · [Apache 2.0](LICENSE)*

[Predict an outcome](questions.json) · [Explore a question](#find-a-principle-and-challenge-it) · [Run a local example](#try-it-locally) · [Build your own](PORTS.md) · [For visiting agents](AGENTS.md) · [Discuss](https://github.com/ZLAR-AI/authority-layer/discussions)

## What makes a decision hold?

Let agents find possibilities you never thought to ask for. Tell them what they may do on your behalf and which decisions you reserve. If a better plan changes what you agreed to, it comes back to you as a proposal.

The **destination** is where the consequence becomes real. A publishing service could make a page public. A machine shop could start the first cut. Recording permission in a chat leaves an important question unanswered. Will the destination still check at the last moment it can refuse?

Here you can examine a small, working example. The destination is a local collection. A courier brings a note. Its intended recipient can read it only after the destination admits it. A reservation in the destination’s **register** means the delivery is planned.

![Two local deliveries. People set the terms. A courier presents each note. The register admits the first. A timely stop prevents the second. Check the outcome for each item.](two-deliveries.svg)

**You said yes. Then you changed your mind. Can the system still stop?** [Run the two deliveries](#try-two-deliveries). One gets through. One is stopped. A signature records your decision. A deposit receipt shows it reached an entrance, where a message can wait for the register to process it. The [destination’s dated answer](OPERATIONS.md#read-what-the-receiver-recorded) tells you what happened to each item within its scope.

The map and the machine shop are possibilities. These tests exercise a local register. Protecting a real consequence requires the destination to enforce the terms on every route to it. The code cannot discover every affected person for you.

## Find a principle and challenge it

The answers below stand on their own. The links in the first column open the exact tests. To begin with a story, [choose an investigation](EXPLORATIONS.md).

| Your question | What the local case shows |
| --- | --- |
| [Can I try an answer in private?](tests/test_intake_rules.py#L84) | In the tested views and audit, practising leaves the same result as skipping. |
| [Can we decide together?](tests/test_extended_standing.py#L186) | Two people can authorize one delivery. Counting one person twice cannot supply the other person’s yes. |
| [Can I get help and keep my vote?](tests/test_help.py#L26) | A helper handles a pending request. The register refuses the helper’s attempt to approve it. |
| [Can I change who carries the work?](tests/test_routes.py#L12) | An agreed successor can pick up a draft. Work waits for explicit resumption. [Terms can rule out substitution](tests/test_carrier_review.py#L6). |
| [What if a new person depends on our plan?](tests/test_burden_overlap.py#L114) | A delivery waits for reconsideration even with supplies to spare. The new person receives notice and has no automatic vote. |
| [Can I challenge a decision I cannot make?](tests/test_interests.py#L95) | A person with a recorded interest objects. Two decision makers reconsider and proceed. The person can learn the outcome without seeing the private text. |
| [What if a key fact changes?](tests/test_reliance.py#L157) | A correction preserves the original wording. Pending work needs a fresh decision. |
| [Can I change my mind partway through?](tests/test_work.py#L11) | Two items have entered. A timely no stops the third. The first two disclosures stand. |

[Explore eight questions](EXPLORATIONS.md) · [Find the exact test IDs](zlar.json)

**Try another case.** You agree to send three pages to named recipients. A courier tries to substitute a different recipient, then presents the original pages. Should the mistake cost you the delivery you wanted? [See what the destination refuses and what it still lets through](tests/test_extended_batch.py#L31).

## Try it locally

Start with a disposable copy of this project you trust. Use a Unix-like filesystem with owner-only permissions and file locking, Python 3.10 or newer and `cryptography`. From the project root, create a fresh environment if needed. Installation fetches the package and its dependencies. The examples use synthetic records. Keep any practice keys private.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install cryptography
```

### Try a handover

Can a helper take care of a request without acquiring the vote? [Predict the outcome](tests/test_help.py#L26), then run the case.

```sh
python3 -B -m unittest -v -k handover_is_bounded tests.test_help
```

Look for one test and `OK`. The helper handles the request. The register refuses the helper’s approval attempt. The handover can be recalled.

### Try two deliveries

Predict which note the recipient will be able to read before you run the example.

```sh
python3 -B -m tools.walk
```

The [walk](tools/walk.py#L150) plays every role locally with temporary keys. The first note is promised, delivered and retrieved. Then the second is promised. A valid stop reaches the controlling register before that note can enter. The courier tries anyway.

Look for `promised: 2`, `readable: 1` and `lateAttempt: "refused"`. In `releasedWithoutEntry: 1`, **the register released the reservation**. The recipient could not read the second note.

Signing a stop records the decision. A deposit confirms arrival at an entrance. Check the [dated answer for each item](OPERATIONS.md#read-what-the-receiver-recorded) before you say the stop worked.

[Try the longer exercise](CLI.md#run-a-local-practice-desk) to read signed records yourself. It retains practice files under `var/`. Start with a fresh register. Keep older records with the version that created them. [Operating limits](OPERATIONS.md) · [Environment and full checks](CONFORMANCE.md)

## Can two signed answers disagree?

Yes. [One history reports prevention while another records entry](tests/test_timing_rules.py#L110). Both can pass local checks.

```sh
python3 -B -m unittest -v -k restored_branch_can_contradict tests.test_timing_rules
```

One test and `OK` mean you reproduced a conflict. Tell the person about the entry. Preserve both accounts and correct the earlier reassurance. The operator must hold further affected work until the histories can be reconciled. The test leaves automatic enforcement of that duty open.

## Known limits

A signature cannot prove that someone chose freely or saw every option. A reachable service can still miss a stop in transit. An old copy can omit a later decision. If every copy rolls back together, resolving the gap requires evidence from elsewhere. Timing and reach must be established for each destination.

## Bring an improvement or a disagreement

A question is a contribution. So is a result that contradicts ours. You can [open a discussion](https://github.com/ZLAR-AI/authority-layer/discussions), [report an ordinary discrepancy](CONTRIBUTING.md) or build your own implementation. [Sensitive findings go privately first](SECURITY.md).

## What is this edition?

**Public candidate for review.** This copy carries no official release decision. The [Constitution](CONSTITUTION.md) is a draft. See [who can change what](GOVERNANCE.md), [how to identify your copy](GOVERNANCE.md#which-copy-do-i-have) and [what conformity means](CONFORMANCE.md). A test result, a merge, a release and ratification each answer a different question.

[Apache License 2.0](LICENSE) · [Reference code](authority/) · [Tools](tools/) · [Interfaces](PORTS.md) · [Tests](tests/) · [Machine guide](zlar.json)

**What could someone else begin because you tried?**
