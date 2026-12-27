# Who can change what?

**Proposed procedure.** This candidate has no official release or recorded acceptance. This procedure concerns official ZLAR editions. You can build and publish your own implementation under the [license](LICENSE). The [Constitution](CONSTITUTION.md) is a draft. Its Article V has not taken effect. No branch protection, reviewer, signature or chain receipt is established by this document.

The draft identifies its proposed fixture baseline by the SHA-256 of [FIXTURES.sha256](FIXTURES.sha256), `6d10859c3e0a6b1854273c7c90212398ac3c376e8f685398fd6be68a0cab4a1b`. [Check the files](CONFORMANCE.md#identify-the-fixtures). That identifier describes a set of tests. It does not identify the revision you are reading. First check that `git rev-parse --show-toplevel` names this project directory. If so, use `git rev-parse HEAD` and `git status --short` to identify the checked-out commit and any local changes. An enclosing project’s commit cannot identify this copy. With only an export, use a verified release record or report the revision as unknown.

| What changes? | What the proposal must show | Who decides under this proposal? |
|---|---|---|
| Implementation | Compare against unchanged fixtures. Show what a person can allow, stop or establish afterwards. | A human maintainer accepts after independent human review of the exact revision. |
| Interface | Show old and new requests, replies and migration impact. Treat compatibility as a public question even when all tests pass. | Maintainers review compatibility. A changed promise also takes the amendment path. |
| Fixture or verifier | Separate new evidence from revised expectations. Run both editions independently. Report disagreements. [Handle sensitive findings privately first](SECURITY.md). | Separate review for test machinery. Any change to what counts as conformity requires a public amendment under the draft. |
| Constitutional promise | Name the old and proposed promises and whose choices would change. | Anyone may propose. The draft reserves ratification to the founder under Article V. |

To try the existing reference checks, run `python3 -B -m tools.verify` from the root. [What the result means](CONFORMANCE.md). A successful run, a merge, publication of a release and ratification are separate events. Even a founder's merge cannot amend the proposed standard under its own terms.

A thread may give evidence. It cannot grant authority. Group copies by source. An official ZLAR release requires a separate recorded decision by the designated human release authority for this exact edition. If it is missing, hold publication and state what is missing.

An agent using a maintainer’s account is still an agent. A reviewer should be able to say what they checked, which revision they saw and what finding would have made them decline. If new changes land, review the new revision.

A published edition should carry a separate record of its source revision, test baseline, evidence, known limits, decision and authorized signer. Verify the signer's authority separately. When records conflict, report both and hold the claim open.

For a future tagged edition, look under [Releases](https://github.com/ZLAR-AI/authority-layer/releases) for a signed `release.json` and its verification instructions. Match the exact commit, fixture edition and artifact digest. Confirm the signer's role and key via an independently trusted channel. A record without that trust check is only a claim. No official signer or record is supplied with this candidate.
