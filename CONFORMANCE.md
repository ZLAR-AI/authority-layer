# What did the implementation establish?

A [passing test](tests/test_timing_rules.py#L110-L147) can reproduce mutually inconsistent answers. Separate reproduction of a single result, conformity to the full fixture set and enforcement at an independent destination. Each needs its own evidence.

A [delegation](tests/test_help.py#L26) must preserve useful work and refuse the helper’s attempt to approve. A system that refuses both loses the capability. A system that permits both transfers a decision the person kept.

The [two-provider experiment](CHALLENGE.md) and [research questions](EXPLORATIONS.md) invite new results. They do not extend the fixture set.

A **fixture** fixes the setup, actions and expected results for a case. Under [Article III of the draft Constitution](CONSTITUTION.md#iii-the-builder), conformity requires passing every fixture without narrowing any of them. A single passing case can teach you a great deal. Report it as one case.

## Run a reference check

Use a clean, trusted checkout. Follow [the setup instructions](README.md#try-it-locally) in an isolated environment. The walkthrough ran on macOS with Python 3.14.7 and `cryptography` 46.0.5 and 51.0.1. Other environments need their own checks. Run from the project root with Python optimization off.

| To examine | Run |
| --- | --- |
| Two synthetic deliveries | `python3 -B -m tools.walk` |
| One question | `python3 -B -m unittest -v` followed by a single full `fixture` ID from [zlar.json](zlar.json) |
| The reference implementation against its whole suite | `python3 -B -m tools.verify` |

**Run one full check at a time on a quiet machine.** Some fixtures use real deadlines. Keep load tests separate. If a deadline is missed, retain the result, run the check in isolation and report both outcomes even if the second passes.

Allow time for the full check. The runner uses the implementation, tests and indexes in that checkout. A successful exit and final `PASS` describe that combination. It expects 802 fixtures and coverage of 263 registered operations. The numbers alone cannot show whether someone changed an assertion. [One passing test shows how two locally consistent answers can disagree](README.md#can-two-signed-answers-disagree).

## Identify the fixtures

The [manifest](FIXTURES.sha256) gives each file digest followed by two spaces and a path. Start from a fresh copy with LF line endings. Check the entire set, including extra files, then compare the printed SHA-256 with Article III.

```sh
python3 -B - <<'PY'
from hashlib import sha256
from pathlib import Path

manifest = Path("FIXTURES.sha256").read_bytes()
files = sorted(p for p in Path("tests").rglob("*") if p.is_file())
actual = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.as_posix()}\n" for p in files)
if not files or actual.encode("utf-8") != manifest:
    raise SystemExit("Fixture files differ from the manifest")
print(sha256(manifest).hexdigest())
PY
```

This establishes internal consistency. The same person could change both the manifest and the draft. For an official edition, check the revision and expected digest against an independently authenticated [release record](GOVERNANCE.md). If you lack it, report what you observed locally and leave acceptance unknown.

## What if you prevent a failure the test reproduces?

Suppose your design prevents the two conflicting histories in [this test](tests/test_timing_rules.py#L110). Keep the original timing and competing actions. Identify the first event your design rules out. What could an independent observer establish?

- If withdrawal won, show how the observer can rule out both prior entry and any remaining path to entry under that authorization.
- If an authorized entry won, show where and when it happened and why no copy could give a conflicting assurance of prevention.
- If the order remains unresolved, identify which actions must wait and what evidence would settle the question.

If your design needs a shared witness, repeat with the witness unavailable. Record what the person learns, what remains possible and how long they must wait.

Then run a case in which delivery is still authorized. Show that the intended recipient can obtain the item before the deadline. A design that refuses every request would avoid conflicting answers at the cost of the work itself. These are proposed comparisons, outside the current fixture set.

Under the present draft, an assertion you cannot reproduce remains an unmet assertion. Keep that result visible even if you believe your design serves the person better. [Propose a change to the standard](GOVERNANCE.md) with the original expectation, your alternative and a case that would expose a weaker guarantee. A reviewer cannot waive the assertion by agreeing with your reasoning.

## Compare a change

1. Identify the exact candidate. Keep an independent copy of the reviewer’s original fixtures, expected results, indexes and checking tools in a clean environment.
2. Run the comparison against those unchanged expectations. If the interface makes it impossible, describe that incompatibility. Keep any proposed new tests and their results separate.
3. For another implementation, use an adapter or port the fixtures one by one. Preserve setup, inputs, timing, competing actions and every assertion. Publish a mapping with one result per fixture when safe and authorized. Mark missing coverage unknown. The Python runner alone cannot certify another implementation.
4. Record the revision, baseline digest, environment, commands, outcomes, skips and differences. Separate what you observed from what you inferred. [Keep sensitive evidence private](SECURITY.md).

If the only way to make a test pass is to remove a choice a person had, tell us about that choice. The test itself may deserve a challenge. [Who can change the standard?](GOVERNANCE.md)
