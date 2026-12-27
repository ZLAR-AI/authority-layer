# What did you test?

**Run one full check at a time on each machine.** Some cases use real deadlines. Run `python3 -B -m tools.verify` on a quiet machine, separately from load tests. If a case misses a deadline, keep the result and repeat the check in isolation. Report both runs, even if the second one passes.

Quick exercise — `python3 -B -m tools.walk`. Full reference check — `python3 -B -m tools.verify`. See the [environment requirements](README.md#try-two-deliveries). Run from the root without optimization. Allow time for a full run.

The reference runner loads code, tests and indexes from the checkout. A successful exit and final `PASS` describe that combination. It currently expects 802 fixtures and coverage of 263 registered operations. These counts help identify an edition. They cannot establish that its assertions are unchanged.

## Identify the fixtures

A fixture is a repeatable case with its setup, actions and expected results. The [draft Constitution](CONSTITUTION.md) identifies this set by the SHA-256 digest of [FIXTURES.sha256](FIXTURES.sha256). Each line lists a file digest, two spaces and its path. Use a fresh checkout with LF line endings. From the root, compare the entire file list and contents, then compare the printed digest with the one in Article III.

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

This checks consistency inside one copy. Someone could change the draft and manifest together. To check an official edition, obtain the expected digest and revision from an independently authenticated [release record](GOVERNANCE.md). Without that evidence, report the local result and leave acceptance unknown.

## Compare a change

Try the [two histories example](README.md#can-two-signed-answers-disagree) before interpreting a green test. Some tests pass because they successfully reproduce a limit.

For a proposed implementation, compare against the [identified baseline](GOVERNANCE.md) in an independent clean environment. Keep the reviewer-controlled tests, expected results, indexes and checking machinery fixed. Check the exact candidate under review. A revised test suite belongs in a separate comparison. If the interface prevents a comparison, report the incompatibility. Do not silently adapt a failing expectation.

For another language, show the mapping for each fixture and preserve setup, inputs, timing, competing actions and every assertion. The supplied Python runner does not certify a second implementation. Report absent coverage as unknown.

Record the candidate revision, baseline, environment, commands, outcomes, skipped cases and differences. Respect [the private reporting boundary](SECURITY.md). A disagreement with an expected result can be a valuable finding even when the proposed change cannot be accepted.
