# Local register operations

**Start with a fresh register.** Keep any earlier register, pending reviews and signed records with the exact version that created them. Even a change in the wording someone signed can prevent a later version from replaying the history. This edition provides no migration. Starting fresh neither settles outstanding obligations nor renews earlier permissions.

Run these commands from the repository root with
`deskctl() { python3 -B -m authority "$@"; }`. Save the enrollment pins,
the exact signed packet, its digest, and every reply you receive. Use the
[CLI guide](CLI.md) to prepare and submit packets with those pins.

## Read what the receiver recorded

| Evidence | What it establishes |
| --- | --- |
| Signed act | The named key signed the exact packet for this register. |
| Protective deposit from `leave` | The local path took the packet. Entry and effect are still unconfirmed. |
| Signed door receipt from `lodge-knock` | Admission at the standing gate. Processing is a later event. |
| Signed caller reply from `submit` | The receiver reports a result for the named request. Read its status, reason, and result. |
| Signed local confirmation | Evidence of the agreement of the local register copies for that specific act. |
| Dated stop-status reply | The receiver's reported state of the named row at the time of the answer. |
| Signed lower bound | A known journal position and head against which a later local history can be compared. |

A verified signature identifies a signed statement. Read the reply kind
and the relevant row state before telling anyone what took effect. A
reservation and a destination entry are separate records. A batch can
contain fulfilled rows, rows closed without entry, and unresolved rows
at the same time.

Read each dated stop answer for its own item at that register.

| State | What you can tell the person |
| --- | --- |
| `unconfirmed` | It could still happen. We do not have confirmation. |
| `entered` | This item entered the local collection. |
| `expired` | The entry window passed and the item was released without entry. |
| `released` | The reservation closed without entry. The answer does not credit the stop. |
| `closed` | The request closed without a commitment. |
| `prevented` | This register confirms that your stop prevented this item from entering. |

If two histories disagree, preserve both replies. Show the person what conflicts and report any established entry. Hold further affected work until the histories can be reconciled. This is an operator's duty. The [conflicting histories example](README.md#can-two-signed-answers-disagree) shows why local checks alone cannot establish that the duty was met.

## Recover after a missing or interrupted response

1. Retain the signed packet with its original digest. The CLI can return
   an error after the receiver commits and before the reply is saved.
2. Look up the original packet digest with `receipt`. If a reply or
   receipt is available, verify it against the signed packet and saved
   pins. The operator receipt can contain more information than the
   caller reply. Keep it within the operator's custody.
3. Check `confirmation` for timing evidence and `outstanding` for
   unresolved commitments. If a lookup returns
   `{"effect":"unknown","verifiedReceipt":false}`, carry the outcome as
   unknown. For a stop viewed from a signed review, the exact signed
   status inquiry can provide a dated result for that row.

| Command | Result |
| --- | --- |
| `deskctl receipt DESK PACKET_DIGEST --pins PINS` | Owner retrieval of a journal receipt by original packet digest. It does not resubmit the packet. |
| `deskctl confirmation DESK PACKET_DIGEST --pins PINS` | Witness-signed local copy agreement when available. |
| `deskctl verify DESK REPLY --pins PINS --for PACKET` | Signature, register, and request binding for a supported reply kind. |
| `deskctl outstanding DESK --pins PINS` | Signed, dated local inventory of unresolved commitments. |

Use the original digest for lookup before any further attempt. A
subsequent packet can have a different identity and cannot establish the
earlier outcome.

## Check and reconcile a register

- `deskctl audit DESK --pins PINS` replays the local journal and checks
  signed receipts, stored state, and recipient rows. The result includes
  the current sequence and head, local entry and commitment counts,
  waiting deposits, and whether local confirmation is outstanding.
- `deskctl checkpoint DESK --pins PINS --out LOWER_BOUND` exports the
  signed lower bound for separate retention.
- `deskctl compare DESK LOWER_BOUND --pins PINS` checks the current
  journal against that saved bound. After reopening a copy, compare it
  with the latest bound you retained. A match establishes that bound.
  Treat the later interval as unaccounted for until you have evidence
  that covers it.
- `deskctl reconcile DESK --pins PINS` processes existing arrivals and
  protective deposits and settles recorded obligations that are due.
  Its response is the resulting audit.
- `deskctl attend DESK THROUGH --pins PINS` settles due work in the
  foreground, with an upper wait limit in UTC epoch milliseconds. It
  may return earlier when there is no further detected deadline inside
  that window. It leaves no continuing listener and extends no expiry.

## Local limits

The register, its signed copies, and the clocks used in its checks share
one host. Local replay and a matching checkpoint establish local
consistency within their recorded scope. They cannot establish whether
another path took effect, whether a stop is still upstream, or which
records existed after the latest retained checkpoint. A signature cannot
establish freedom from coercion.

When storage or publication of a reply fails, the record can lag the
effect. Carry the affected row as unknown while you reconcile the evidence.
Use local timestamps and recorded path coverage when interpreting a stop.
A local probe and a deposit acknowledgement leave remote reachability open.
