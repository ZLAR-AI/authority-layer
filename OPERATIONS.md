# Local register operations

[Trace a delivery](authority/work.py#L697-L721) · [Check a receipt](CLI.md#read-signed-accounts-and-keep-copies) · [Compare conflicting records](README.md#can-two-signed-answers-disagree)

An audit reports `localEntries: 3`. How many disclosures took place?

In the [three-item case](tests/test_work.py#L11), two people authorize
three private items. After the first two enter the register, one person
withdraws. The third entry records a release without delivery.

**Two items were available. Which did the recipient retrieve?** The
first two rows say `fulfilled` and the third says `released`. Look at
who asks to read each one. The register refuses a different recipient’s
request for the first item. The named recipient gets the second and
cannot retrieve the third. We still don’t know whether the named
recipient read the first item.

Tell the people who entrusted the work to an agent what the register
made available, what someone retrieved, what a stop prevented and what
still needs checking. When someone else takes over, include the date
and paths covered for each item they’re entitled to see. Keep private
receipts with their owners.

**Start with a fresh register.** Keep each earlier register, its pending
reviews and its signed records with the exact version that created them.
Even a change to words someone signed can break replay. This edition has
no migration. Starting fresh leaves outstanding obligations in place
and renews no permission.

For a local exercise, use [the setup instructions](README.md#try-it-locally)
and [the practice desk](CLI.md#run-a-local-practice-desk). Run commands
from the repository root with `deskctl() { python3 -B -m authority "$@"; }`.
Keep the enrollment pins separately. Save the exact signed packet, its
digest and every reply. Use the [CLI guide](CLI.md) to prepare and submit
packets with those pins. Keep practice keys and records private.

## Read what the receiver recorded

The signed reply to a review request identifies a `line` and lists the paths it covers.
A valid stop recorded at the controlling register applies to all pending
work on that line and holds new work. A page that entered before the
stop stays disclosed.

| Evidence you hold | What you can establish |
| --- | --- |
| Signed act | The named key signed this exact packet for this register. Signing a stop records the person’s withdrawal. |
| Protective deposit from `leave` | A local entrance took the packet. Entry and effect remain unconfirmed. |
| Signed door receipt from `lodge-knock` | The intake gate reports whether it credited the knock. Processing is separate. |
| Signed caller reply from `submit` | The receiver answered this request. Read `status`, `reason` and `result`. A signed answer can be a refusal. |
| Signed local confirmation | The witness reports agreement among the three local copies for this act. Check `onTime` for timing. |
| Dated `stop-status` reply | The receiver reports what it knows about this item and stop at the time of the answer. |
| Signed lower bound | You can compare a later history with a known journal position and head. |

Verify the signature and match the reply to the register and original
request. Check the kind of reply before drawing a conclusion. A successful
`commit` reserves items. Each item has its own outcome. A single batch
can contain fulfilled reservations, releases without entry and unresolved
items.

In [a case about a correction credit](tests/test_late_accounts.py#L56),
one person accepts that the outcome is uncertain. Their account shows
`answersOwed` at zero while `openCount` stays at one. The other person
is still owed an answer. The obligation stays open until the register
records the credit.

For a stop, use the person’s signed review, the matching reply and the
row in question. [Compare the signed stop with the dated answer](CLI.md#run-a-local-practice-desk).
The answer must match the exact signed inquiry. Read each state as of
that date, for that item at that register.

| State | What you can tell the person |
| --- | --- |
| `unconfirmed` | The outcome remains unresolved. Check for conflicting signed answers. Another copy may already have admitted the item. |
| `entered` | This item entered the local collection. |
| `expired` | The entry window passed. The register released this item without entry. |
| `released` | The reservation closed without entry. This answer doesn’t say your stop caused it. |
| `closed` | The request closed without a commitment. |
| `prevented` | This register confirms that your stop prevented this item from entering. |

**When two histories disagree, keep both replies.** In the
[conflicting histories test](tests/test_timing_rules.py#L110), one copy
says `prevented` and the other establishes entry. Both can pass their
local checks.

Show the person where the records conflict. Report any established
entry, correct the earlier account and say what remains unknown. You can
include the earlier signed answer with `--claimed FILE` in a new
`stop-query` for the same item and stop. Hold further affected work until
you can reconcile the histories. This is your duty as operator. Passing
the test does not establish that the hold happens automatically.

In [a second test](tests/test_stop_duty.py#L189-L270), the copy that reported prevention receives incompatible entry evidence. It preserves the local result and reports uncertainty. It records a fresh vote but holds the request to reserve capacity on the affected line. That specific local hold does not establish that a different copy has learned of the conflict. Accepting uncertainty grants no new authority.

## Recover after a missing or interrupted response

A command can fail after the receiver commits and before the reply is
saved. **Use `receipt` to look up the original packet digest before any
further attempt.** A new packet can have a different identity and cannot
establish what happened to the first one. Verify any reply or receipt
you have, then check `confirmation` for timing and `outstanding` for
unresolved commitments.

| Command | What to check |
| --- | --- |
| `deskctl receipt DESK PACKET_DIGEST --pins PINS` | The owner can look for a journal receipt by the original packet digest without resubmitting the packet. |
| `deskctl verify DESK REPLY --pins PINS --for PACKET` | For a supported reply or receipt, check the signature, register and match to the original signed packet using the saved pins. |
| `deskctl confirmation DESK PACKET_DIGEST --pins PINS` | Look for the witness’s signed confirmation of local copy agreement and its timing. |
| `deskctl outstanding DESK --pins PINS` | Read the signed, dated inventory of unresolved local commitments. An empty list grants no clearance. |

The operator’s receipt can reveal more than the caller’s reply. Keep it
in the operator’s custody. If you present a `knock`, keep your own door
receipt. The register records a separate arrival, so looking up the
original packet digest cannot recover that door receipt.

If a lookup returns `{"effect":"unknown","verifiedReceipt":false}`, keep
the outcome unknown. For a stop, a separate signed status inquiry from
the matching review can give you dated evidence for the row. That
inquiry does not resend the stop.

**Would you ask another carrier to deliver it?** Compare two cases.

- [The reply went missing](tests/test_extended_movement.py#L39).
  Reopening the desk and looking up the original packet recovers the
  signed receipt. Its row matches the item the recipient retrieves.
  The delivery is already complete here.
- [The evidence later went missing](tests/test_account_integrity.py#L320).
  A dated account lists twelve rows and none open. When the local copy
  of one item disappears, the next inventory flags that row. Preserve
  the earlier account and investigate the gap. The missing copy cannot
  tell you whether someone already saw the item.

If work remains and the carrier has stepped away, check the
[succession terms](PORTS.md#requests-and-replies). A new carrier needs
its own standing to act. Keep any disputed effect visible.

## Check and reconcile a register

| Command | What it does |
| --- | --- |
| `deskctl audit DESK --pins PINS` | Replays the journal and checks signed receipts, stored state and recipient rows. Reports the sequence, head, local entry and commitment counts, waiting deposits and whether local confirmation is outstanding. |
| `deskctl checkpoint DESK --pins PINS --out LOWER_BOUND` | Exports the signed lower bound. Keep it separately. |
| `deskctl compare DESK LOWER_BOUND --pins PINS` | Checks the current journal against that bound. When reopening a copy, use the latest bound you kept. |
| `deskctl reconcile DESK --pins PINS` | Processes existing arrivals and protective deposits, settles recorded obligations that are due and returns the resulting audit. |
| `deskctl attend DESK THROUGH --pins PINS` | Settles due work in the foreground. Set `THROUGH` to the upper wait limit in UTC epoch milliseconds. It may return early if it detects no further deadline in that window. It leaves no listener running and extends no expiry. |

A matching checkpoint establishes the saved position and head. Treat
the interval after it as unaccounted for until you have evidence covering
that interval. If every copy rolled back together, you may need evidence
from elsewhere. For a person keeping a dated account, see
[how to read it offline and keep copies](CLI.md#read-signed-accounts-and-keep-copies).

## Local limits

The register, signed copies and clocks share one host. Replay can establish
local consistency within the history checked. Another path might have
acted, or a stop might still be on its way. Read the recorded path
coverage and local timestamps. A local probe or deposit acknowledgement
cannot establish that a stop could reach a remote destination.

A failure to store or publish a reply can leave the record behind the
effect. Keep the affected row unknown while you reconcile the evidence.
Some gaps may remain. Even a complete set of signatures cannot tell you
whether a person chose freely.
