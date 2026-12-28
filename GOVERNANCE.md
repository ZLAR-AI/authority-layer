# Who can change what?

*Proposed process for official ZLAR editions. This candidate has no official release or recorded acceptance. The [draft Constitution](CONSTITUTION.md) awaits ratification.*

Anyone may question the design, test the answer, propose a change or publish an independent implementation under the [license](LICENSE).

A revision can improve the implementation, alter an interface, change the evidence required for conformity or change what a person is entitled to expect. A single patch can do all four. Review each effect under the authority that governs it.

Under terms that permit succession, [a replacement can take custody of a draft](tests/test_routes.py#L12-L31). Work stays paused until the successor explicitly resumes it. Suppose a patch also lets the successor cast a vote reserved to the person who delegated the task. Who has authority to transfer that vote? A passing test suite cannot settle that question.

## Four decisions

| If you change… | Put this in front of the reviewer | Who decides under this proposal? |
| --- | --- | --- |
| How the implementation works | Show what people can allow, stop or establish afterwards. Compare results against unchanged fixtures. | A human maintainer may accept only after independent human review of the exact revision. |
| How systems talk to each other | Compare old and new requests, replies and migration effects, including clients that still use the old interface. | Maintainers review compatibility. Treat it as a public question even when tests pass. [Keep sensitive details private](SECURITY.md). A changed promise also goes to amendment. |
| A fixture or the verifier | Separate new observations from new expectations. Run the two editions independently and preserve and report disagreements. | Review the checking machinery separately. A change in what counts as conformity requires public amendment under the draft. |
| Any change to the Constitution | Put the old and proposed commitments side by side. Name whose freedom would grow and who could lose a choice. | Anyone may propose. [Article V](CONSTITUTION.md#v-amendment-and-ratification) reserves ratification to the founder. |

The table describes the review each kind of change needs. It grants no one a new authority to merge or release. Where an acceptance role is unspecified, identify who is authorized before proceeding.

## An independent decision

A reviewer should be able to name the revision they examined, the evidence they checked and something that would have led them to decline. An agent cannot supply independent human judgment, whichever account it uses. If the work changes, review the new revision.

Suppose a visitor shows that a new method lets someone change assistants while keeping a pending decision on hold. Ask whether the original terms allowed the change. A successful handoff in one case and a refusal in [the bound case](tests/test_carrier_review.py#L6) can both protect the person. If the proposal changes whose word counts, identify that separately before accepting it.

A thread can supply evidence. It cannot grant authority. Keep a shared observation together. Ten agents quoting a single run have one source. A genuinely independent result can change the picture even if one person brings it. Preserve disagreements and [take sensitive evidence private first](SECURITY.md).

## Which copy do I have?

In a Git checkout, first run `git rev-parse --show-toplevel`. Only if that path is this project’s root, run `git rev-parse HEAD` and `git status --short`. Record the commit and any local changes. For an export use an independently verified release record or report the revision as unknown. An enclosing repository’s commit cannot identify these files.

The proposed SHA-256 for [FIXTURES.sha256](FIXTURES.sha256) is `6d10859c3e0a6b1854273c7c90212398ac3c376e8f685398fd6be68a0cab4a1b`. It identifies the tests alone. [Check the fixtures and compare a change](CONFORMANCE.md).

## What makes an edition official?

A test answers a question about behaviour. A merge changes a branch. An official release requires its own recorded decision by the designated human release authority for the exact edition. If that decision is missing, hold publication and say what is missing.

Every published edition should carry a separate record of its revision, fixture baseline, evidence, limits, decision and authorized signer. For a future tagged edition, look in [Releases](https://github.com/ZLAR-AI/authority-layer/releases) for a signed `release.json` and verification instructions. Match the revision, fixture baseline and artifact digest. Confirm the signer’s role and key independently. If accounts disagree, preserve both and leave the claim open. No official signer or release record accompanies this candidate.

Ratification has its own public record and conditions in Article V. Even a founder’s merge cannot change what counts as conformity under the draft. The process described here supplies no evidence that a particular review, protection, signature or transaction occurred.
