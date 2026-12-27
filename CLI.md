# Command-line interface

Follow the [setup instructions](README.md#try-two-deliveries). Run these commands from the repository root. The CLI uses Python 3.10 or later, the
`cryptography` package, and a Unix-like filesystem with owner-only
permissions and file locking. Commands that unlock keys or the register
need a terminal that can read passphrases without echoing them.

```sh
python3 -B -m tools.walk
python3 -B -m authority --help
python3 -B -m authority scope
```

The first command runs the short synthetic exercise. For [full verification](CONFORMANCE.md), run `python3 -B -m tools.verify` separately. `scope`
prints the local limits and registered operation names. Use `--help` after
a command or a preparation step to see its exact operands. See [Ports](PORTS.md)
for the fixture interfaces and [Operations](OPERATIONS.md) for interpreting
evidence and recovering from interruptions.

## Run a local practice desk

```sh
umask 077
deskctl() { python3 -B -m authority "$@"; }
python3 -B -m tools.walk --keep cli-lab
```

Choose an unused name for each kept run. Enter a new practice passphrase
when prompted. That single passphrase unlocks every role in this synthetic
run. Use these keys for practice only. The tool creates keys and a new
register under `var/cli-lab`, runs a local delivery and a stopped delivery,
and checks their signed evidence. To run without keeping the generated
desk, use `python3 -B -m tools.walk`. Keep `var/` private. Never share practice keys or include them in a contribution.

The walk saves the enrollment pins and the exact signed review, stop,
status inquiry, and response from this run. Read the signed stop before
reading the destination's reply.

```sh
lab=cli-lab
deskctl stop-read "$lab/pins" "$lab/review" "$lab/review.reply" stopped \
  --signed "$lab/stop"
deskctl stop-read "$lab/pins" "$lab/review" "$lab/review.reply" stopped \
  --signed "$lab/stop" --inquiry "$lab/inquiry" --answer "$lab/answer"
```

“Your no took effect when you signed” records your withdrawal. Only the destination can say whether it prevented that item. The first view reports `unconfirmed`. The second reports `prevented`
with dated evidence for that row in the local register. Neither command
opens the register or transmits the stop again.

To verify a reply against the desk's live pins and the saved original act,
or to check the register by replaying its journal, run the following.
Only `audit` prompts for the register passphrase.

```sh
deskctl verify "$lab/desk" "$lab/answer" --pins "$lab/pins" --for "$lab/inquiry"
deskctl audit "$lab/desk" --pins "$lab/pins"
```

## Files, inputs, and output

- File operands name files or directories under this checkout's `var/`
  directory. For example, `cli-lab/pins` means `var/cli-lab/pins`. Parent
  folders must exist. Paths have one to six components. Each component
  starts with an ASCII letter, digit, or underscore, and can also contain
  `.`, `:`, `@`, and `-` after that, up to 120 characters. Use mode `0700`
  for directories and `0600` for regular files you own. The CLI rejects
  links and traversal.
- JSON inputs can use `-` to read one value from standard input.
  Ordinary input is limited to 1 MiB. Saved reply operands accepted by
  `verify` and `read-account` allow larger files. Use an owner-only file for
  a large reply.
- A public-key argument accepts the encoded key or `@FILE`, where the file
  contains a JSON object with a single `public` field. `new-key` and `public`
  can write that object.
- Commands print canonical JSON by default. `--out FILE` creates a new
  private file. Use a fresh output name and keep inputs and outputs in
  separate files. A command can act before writing its output.
- New passphrases must contain 12 to 1,023 bytes and are entered twice.
  The terminal prompts for existing passphrases when a command needs them.
- Pin the designated prior key at initialization. Save the returned
  register pins separately and use `--pins FILE` with desk commands to
  require a match. Offline commands use the supplied pins directly. A
  copy of the desk's current pins by itself establishes no prior trust.

## Initialize an empty register

```sh
deskctl folder blank-lab
deskctl new-key blank-lab/prior.key --out blank-lab/prior.pub
deskctl init blank-lab/desk @blank-lab/prior.pub --out blank-lab/pins
deskctl audit blank-lab/desk --pins blank-lab/pins
```

Use separate passphrases for separate private instruments outside practice.
`new-key` creates an encrypted signing key. `public KEY` reads its public
key. A key and an empty register carry no operating standing. If an
arrangement uses a separate contradiction channel, `new-bell KEY` creates
its encrypted receiving instrument. Use `listen DESK KEY` to read local
signals with that key.

## Inspect, sign, submit, and verify

`show INPUT` prints the canonical value with its `digest`. `hash INPUT`
prints a JSON object with a `digest` field. The digest is SHA-256 over UTF-8 JSON with sorted
object keys and compact separators, before the output newline. The value
grammar accepts strings, booleans, null, arrays, objects with unique keys,
and integers from −(2⁵³ − 1) through 2⁵³ − 1. See the [codec](authority/codec.py#L61) for nesting, key, encoding and size limits. For a desk operation, use the
following sequence with your own names, the exact input you reviewed, and
the expected key.

```sh
deskctl show payload.json
deskctl act DESK KEY OPERATION payload.json --pins PINS --by @PUBLIC \
  --expect INPUT_DIGEST --out packet.json
deskctl inspect DESK packet.json --pins PINS --by @PUBLIC
deskctl submit DESK packet.json --pins PINS --expect PACKET_DIGEST --out reply.json
deskctl verify DESK reply.json --pins PINS --for packet.json
```

Copy `INPUT_DIGEST` from `show` and `PACKET_DIGEST` from the
`request` field printed by `inspect`. `act` signs an operation for this
register and writes the packet. `sign KEY PURPOSE INPUT` signs a separate
statement, such as `accept-duty` or `attention`, for a specified purpose.
It also accepts `--by` and `--expect`. Signing is a local step. `submit`
is the receiving step and returns a limited caller reply. Read the
reply's `status`, `reason`, and `result` for its disposition. A command can
complete successfully and return a signed refusal. The `--for` operand
checks the reply against the original signed request.

## Prepare enrollment inputs

Start with a private terms file. `review TERMS PERSON` opens that person's
terms, and `practice TERMS PERSON INPUT` exercises a private rehearsal.
`declare DESK TERMS` gets the local receiver's signed declaration for the
exact terms. The declaration needs the register passphrase.

Practice accepts `{ "answer": "leave" }` to leave, or a JSON object with
`line`, `units`, `durationMs`, and `interrupted` to evaluate one proposed
work window. Use `tools.walk` to generate example terms and keys locally.

Run each row as `deskctl prepare DESK STEP ... --pins PINS --out FILE`.
The steps produce unsigned data. Sign and submit the indicated operations
with the corresponding instruments, keeping the signed acts and replies
as separate files.

| Step and operands | Output and use |
| --- | --- |
| `proposal TERMS DECLARATION` | Exact terms and matching declaration for `propose-setup`. |
| `election PACKET REPLY` | Verified proposal and successful reply, paired for later steps. |
| `duties ELECTION` | Required signers and optional helpers. |
| `duty ELECTION` | Statement each required signer can sign with `sign KEY accept-duty`. |
| `bundle ELECTION CONSENT...` | Checked independent signatures for `present-duties`. |
| `start ELECTION PERSON REVIEW` | Matches the person's exact review for `start-setup`. |
| `choose ELECTION START REPLY SELECTION` | Binds `choose-setup` to the signed start, its reply, and the person's selection with `roster`, `clearing`, and `readers`. |
| `occasion ELECTION CHOICE REPLY` | Label for a `critical-presence` witness act. |
| `support ELECTION CHOICE REPLY WITNESS` | Checks the exact signed witness act and prepares data for the separate `confirm-choice` instrument. |
| `finish ELECTION CHOICE REPLY CONFIRMATION RESPONSE` | Personal `confirm-setup` tied to the separate confirmation and reply. |
| `target ELECTION` | Proposal reference for `activate` or `cancel-setup`. |
| `exit CHOICE` | Reference to the signed choice for `private-exit`. Requires no reply to the choice. |

## Prepare work from a signed request

Run each row as `deskctl draft PINS STEP ... --out FILE`. These steps use
explicit files and the saved pins. They need neither the register nor a
signing key. In the arguments below, `EXPIRY`, `AT`, and `UNTIL` are UTC
epoch milliseconds. `DURATION` is a number of milliseconds.

| Step and operands | Output and use |
| --- | --- |
| `place REQUEST CALLER TOKEN EXPIRY` | One-use ticket payload for the issuer to sign as `attention`. Use a fresh token. |
| `ask REQUEST CALLER ISSUER TICKET` | Validates the signed ticket against the original request and prepares the `ask` payload. |
| `target PACKET REPLY` | Reference to an admitted original request for `review-ask`. |
| `exercise REVIEW REPLY AT DURATION` | Tests a proposed signing time and duration against the signed review. |
| `close REVIEW REPLY` | Payload for `review-only` or `reject-set`. |
| `support REVIEW REPLY PERSON UNTIL` | Exact payload for a separate `confirm-choice` act. |
| `yes REVIEW REPLY PERSON UNTIL PUBLIC CONFIRMATION RESPONSE` | Payload for `yes`, checked against the separate confirmation, its reply, and its expected public key. |
| `reserve PACKET REPLY` | Binds `commit` to the admitted original request. |
| `entry PACKET REPLY COMMIT RESPONSE ROW` | Checks the successful commitment for the original request and prepares an exact `deliver` handoff for one row. |

`PACKET` and `REPLY` in `target`, `reserve`, and `entry` refer to the
signed `ask` and its caller reply. Similarly, `REVIEW` and `REPLY` in the
review steps refer to the signed `review-ask` and its caller reply.
`COMMIT` and `RESPONSE` refer to the signed `commit` and its caller
reply. The carrier submits `deliver`. The named recipient can submit
`read-shelf` with a JSON object containing the `row` identifier after
entry. A successful `commit` records a reservation. Check each row's entry
before treating it as delivered.

## Sign a stop, place it, and check the result

- `stop-line PINS LINE` opens the offline view for a known line.
  `--activation FILE` supplies a matching signed activation for recorded
  coverage at activation. Add `--key KEY` to sign or `--signed STOP` to view
  a held signature. Current standing and arrival need receiver evidence.
- `stop-read PINS REVIEW REPLY ROW` opens a specific row's verified review
  offline. `stop-sign PINS REVIEW REPLY ROW KEY` makes a stop with the
  reviewing instrument. The row supplies the context and recorded cutoff
  for the screen. The signed stop names the line. A valid stop at the
  register covers all pending work on that line and holds new work. It
  cannot undo an earlier disclosure.
- `leave DESK STOP --pins PINS --expect PACKET_DIGEST` uses the local
  protective deposit without unlocking the register. It acknowledges a
  deposit. `reconcile DESK --pins PINS` processes pending deposits and due
  obligations with the register unlocked.
- `stop-query PINS REVIEW REPLY ROW KEY STOP` signs a separate status
  inquiry. Use `--claimed FILE` to include a prior signed answer for the
  receiver to compare. Submit the resulting inquiry with `submit`.
- `stop-read PINS REVIEW REPLY ROW --signed STOP --inquiry INQUIRY --answer ANSWER`
  verifies the exact dated response locally. Keep the original packet and
  all its replies. A signed stop or a deposit alone leaves destination
  effect unconfirmed.

For a signed `knock`, `lodge-knock DESK PACKET` returns the door receipt
at admission. Processing follows separately. For an eligible
contradiction, use `signal DESK PACKET` to post to the separate local
channel. `leave`, `signal`, `submit`, and `lodge-knock` all accept
`--expect PACKET_DIGEST`.

## Read signed accounts and keep copies

The `account` operation asks for a dated, personal view. Its signed input
can select a starting position, sections, and order. For example, the
input `{"since":0,"sections":["rows"],"order":"forward"}` requests rows
from the start for the signing holder. Verify the returned account
against the original signed act.

`read-account PINS REQUEST REPLY KEY INPUT` opens selected parts of an
existing personal account offline. Use a successful `account`,
`return-account`, or `own-return` reply and the matching original act.
The key must match the requester.
Supply one of `order`, `resume`, or `replay` in the input. `order` is a
list of section and zero-based index pairs, such as `[["rows",0]]` for a
reply with at least one row. A selection may add a third value for an
exact text field. Use `pace` to limit the page by character count and
`weight` to label the reading. `showTo` and `reader` label this reading
without granting access. To retain or resume a reading, use the signed
direction references in the response:

- `--save FILE` stores encrypted directions in a fresh file and returns
  `head`, the digest of the saved chain's final direction.
- `--history FILE --head DIGEST` opens those saved directions against
  that head. Set `resume` to a returned `direction` identifier with an
  unread portion, or set `replay` to the identifier for a previous page.

The command reads a held reply and creates no register event.

| Command and operands | Local use |
| --- | --- |
| `keep DESK KEY PACKET RECEIPT COPY` | If you chose retention, save an encrypted personal copy from your matching act and successful reply containing `personalReceipt`. |
| `read-copy DESK KEY COPY` | Unlock and read your own copy. |
| `destroy-copy DESK KEY COPY` | Remove the specified local copy. The return value leaves external copies unknown. |
| `check-custody COPY FINGERPRINT` | Compare a sealed deposit with its expected fingerprint without opening its contents. |
| `task NAME` | Exercise an independent task path without opening the register. |

See [Operations](OPERATIONS.md) for the operator commands `receipt`,
`confirmation`, `outstanding`, `audit`, `checkpoint`, `compare`,
`reconcile`, and `attend`.
