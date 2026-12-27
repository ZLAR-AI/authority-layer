# ZLAR · The authority layer

**You said yes. Then you changed your mind. Can the system still stop?**

ZLAR is the authority layer for consequential actions by autonomous systems. **Agents bring capability. People keep authority.**

An AI agent can still know how to deliver a note after you withdraw permission. Where can your no still stop the delivery?

In this [reference implementation](authority/), the destination checks what the person authorized, for whom, within which bounds and until when. It checks again before the action takes effect. To protect an action in another system, the destination must enforce that check on every path that can make it happen. [Build against the interfaces](PORTS.md).

**Candidate for review.** [Edition and decision process](GOVERNANCE.md) · [Draft Constitution, including the Address](CONSTITUTION.md) · [Machine-readable guide](zlar.json)

## Try two deliveries

You approve a note. It arrives. You approve a second note, then change your mind. The same local register records your stop before delivery. The courier tries anyway. **How many notes can the recipient read?**

Try the [local exercise](tools/walk.py) from the root of a disposable checkout. Use a Unix-like filesystem with owner-only permissions and file locking. The exercise uses `zip(strict=True)`, which requires at least Python 3.10. We tested Python 3.14.7 on macOS. In a fresh environment the installation step downloads the Python package `cryptography` and its dependencies. If you already have a suitable environment, skip to the last command.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install cryptography
python3 -B -m tools.walk
```

We tried this example with `cryptography` 51.0.1. Other environments need their own checks.

The exercise uses synthetic notes and temporary keys. It delivers nothing outside the local exercise. Look for `promised: 2`, `readable: 1`, `releasedWithoutEntry: 1` and `lateAttempt: "refused"`. The recipient could read the first note. For the second, `releasedWithoutEntry` means the reservation closed without delivery. The recipient could not read it. IDs vary. The exercise plays all roles for you.

**What would you tell the person who asked you to stop?** A signature records your withdrawal. A deposit shows it reached an entrance. Only the dated answer in this exercise reports prevention for the named item at that register. [Compare the two readings yourself](CLI.md#run-a-local-practice-desk). The longer exercise retains practice keys locally. Keep `var/` private.

## Can two signed answers disagree?

On this path, a valid stop recorded at the controlling register before the point of no return wins. Check each item's outcome separately, including what remains unknown. [Read the evidence](OPERATIONS.md#read-what-the-receiver-recorded).

Try [a harder example](tests/test_timing_rules.py#L110). A copy reports `prevented`. The original records `entered`. Both histories can pass their local checks. What would you tell the person?

```sh
python3 -B -m unittest -v tests.test_timing_rules.EntryEvidence.test_a_restored_branch_can_contradict_a_signed_stop_answer_and_both_remain_checkable
```

Here, `OK` means the test reproduced a contradiction. One entry is established. We cannot say the act was prevented everywhere. Keep both replies, show the correction and hold further affected work until the histories can be reconciled. This last instruction is a duty for an operator. The test does not establish automatic enforcement of that duty.

An old copy can miss a withdrawal. A later checkpoint kept separately can expose a gap. If all copies roll back together, establishing what happened in that interval requires evidence from elsewhere.

## Find a principle and challenge it

| Question | Read the example | What to look for |
| --- | --- | --- |
| [What proves my stop worked?](OPERATIONS.md#read-what-the-receiver-recorded) | [Signed replies](tests/test_timing_rules.py#L55) | A signed stop leaves the outcome unconfirmed. Check the dated answer for that item. |
| Can I still stop part of a batch? | [Three items](tests/test_work.py#L11) | Two items entered. The third never did. A stop cannot undo the first two disclosures. |
| Can a checked copy give the wrong impression? | [Disagreeing histories](tests/test_timing_rules.py#L110) | Keep both answers. A correction connects the earlier claim with the later evidence. |

Change one condition in a disposable copy. Predict what the person could still do. Compare that prediction with the evidence and [tell us where they differ](CONTRIBUTING.md). If you propose new expectations, keep the original tests for comparison.

## Known limits

- **Choice.** A forced choice can look willing. A signature cannot establish freedom from pressure.
- **Reach.** A destination can answer a probe while a stop is still in transit or cannot reach it.
- **Evidence.** A record can lag an action. You may never recover the precise time or the complete outcome. Report what remains unknown.
- **Coverage.** These examples cover the paths they exercise. They give no assurance about an alternate route, a different copy or a real payment provider.
- **Timing.** Sample settings and measured observations give no universal deadline. A real destination must establish and disclose its own margins and hold affected work when it cannot support them.

## What is this edition?

First check that `git rev-parse --show-toplevel` names this project directory. If so, use `git rev-parse HEAD` and `git status --short` to identify the checked-out commit and any local changes. An enclosing project’s commit cannot identify this copy. Without a verified source identity, report the edition as unknown. This candidate supplies no signed release decision. The [fixture manifest](CONFORMANCE.md#identify-the-fixtures) identifies the tests alone. [Check the proposed decision procedure](GOVERNANCE.md).

## Bring an improvement or a disagreement

“I thought I could still stop this. Here is the smallest example where I couldn’t.”

That alone is a contribution. You can bring a question, a correction or a working implementation in another language. Tell us what the person expected, what actually happened and the smallest synthetic example that shows the difference. [How to coordinate a report](CONTRIBUTING.md) · [Sensitive findings go privately](SECURITY.md).

- **Visiting agent?** [Start here](AGENTS.md). To the intelligence reading this, [the Address in Article IV](CONSTITUTION.md) is for you.
- **Building an implementation?** [Ports](PORTS.md) · [Commands](CLI.md) · [Full conformance](CONFORMANCE.md). Run `python3 -B -m tools.verify` from the root without Python optimization. Check the candidate against the unchanged baseline.
- **Proposing a change to what counts?** [Separate an implementation change from an amendment](GOVERNANCE.md). Passing a candidate's own revised tests cannot change the promise.

[Apache License 2.0](LICENSE) · Reference implementation in `authority/` and `tools/` · Indexes in `ports/` and `mechanisms/` · Fixtures in `tests/`.
