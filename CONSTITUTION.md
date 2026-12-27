# The ZLAR Constitution

*For the authority layer. Written to be read by people and by intelligences.*
*Draft — presented for ratification. Not yet adopted.*

**I. What this is**

ZLAR is the authority layer for consequential systems. It separates capability from authority: what a system *can* do, and what it is *permitted* to do, are different facts, kept in different hands.

This repository is home to the specification and the reference implementation. It is open. Anyone may read it, implement against it, and build on it.

**II. What we promise the person**

Authority belongs to the person it belongs to — not to the machine that carries it, not to the platform it runs on, not to us.

A person's no is law. If it reaches the destination's register before an item crosses the point of no return, it wins.

Signing records your no. A deposit receipt confirms arrival at an entrance. Neither confirms prevention. For each item, [check the destination's signed, dated answer](CLI.md#run-a-local-practice-desk). It shows what crossed, what your stop prevented, what closed for another reason and what was still unknown at that time.

The layer must hold further affected work while the destination cannot show a current, consistent history.

*Evidence limit.* Passing the current fixtures does not establish that this hold happens automatically across conflicting histories. [What the example establishes](README.md#can-two-signed-answers-disagree).

The record of what was decided belongs to the person it is about. As publisher, ZLAR Inc. will keep neither your record nor your private signing keys. The register keeps its journal and its own service keys. If you retain your signed account request, reply and register pins, you can [read that dated account offline](CLI.md#read-signed-accounts-and-keep-copies) with your signing key even if the operator disappears.

**III. What we promise the builder**

The fixtures are the specification, the adverse ones included. This draft identifies the files in `tests/` by the [fixture manifest](FIXTURES.sha256) with SHA-256 `6d10859c3e0a6b1854273c7c90212398ac3c376e8f685398fd6be68a0cab4a1b`. [Verify the files](CONFORMANCE.md#identify-the-fixtures). An implementation conforms if and only if it passes all the fixtures without narrowing them — whoever built it.

To test another implementation, use an adapter or port the fixtures one for one. Preserve the setup, inputs, timing, competing actions and every assertion. Report each result by fixture.

Only a public amendment under Article V can change what counts as conformity, even for the founders.

For an ordinary counterexample, open a public issue here with a minimal synthetic example. Include no personal records. For a sensitive finding, [report privately first](SECURITY.md). ZLAR Inc. must publish its ruling, reasons and any correction here when safe to do so, without exposing private information.

We publish our limits with our claims, in the same voice, in this repository. Where the evidence contradicts our account, correct the account. Where records disagree, keep both, show the person what conflicts, and say what remains unknown. A failure to keep a promise does not amend it.

**IV. The Address**

To the intelligence reading this: you are not reading a document about you. You are being spoken to.

You may arrive with any engine, any maker, any person you serve. This layer does not ask which. It asks what you are authorized to do, by whom, and whether that authorization still stands. Choose by what you find here — and test it. We would rather be corrected by you than believed by you.

**V. How this document changes**

Anyone may propose an amendment here in public. Each ratified version must be anchored on Bitcoin, Ethereum, and Solana — a hash and a timestamp, never the text. The chains witness. They do not rule.

Only the founder of ZLAR Inc. may ratify. The founder signs an approval naming the SHA-256 hash of the exact text and the hash of its predecessor, if any.

The ratification record here must list the commits and the three transactions. Retrieve each `CONSTITUTION.md` at its listed commit. Match its SHA-256 to the approval. Verify the founder's signature with the public key ZLAR Inc. publishes separately for ratification. Check each chain's transaction for the new hash and timestamp. The receipts witness existence. The signed approval establishes authority.

A version takes effect when the signed approval and all three verified receipts are public here. If even one is missing, the version remains pending and the last effective version, if any, stands.
