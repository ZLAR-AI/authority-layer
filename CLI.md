# ZLAR at the command line

[Run the conflicting histories](README.md) · [Follow the delivery code](authority/work.py#L697-L721) · [Check a signed answer](authority/screen.py#L135)

Reproduce one disclosure and one effective withdrawal. Compare the reservation, the recipient’s ability to retrieve the item and the destination’s account. Then [run a case where histories disagree](README.md#can-two-signed-answers-disagree).

Follow [the setup instructions](README.md#try-it-locally). Work from the
root of a disposable, isolated checkout. Use Python 3.10 or later,
`cryptography` and a Unix-like filesystem with owner-only permissions and
file locking. To unlock a key or the register, use a terminal that can
read a passphrase without echoing it. Use synthetic records throughout.
Keep all actions inside the exercise.

```sh
python3 -B -m tools.walk
python3 -B -m authority --help
python3 -B -m authority scope
```

The first command plays every role in the exercise and checks both
outcomes. To examine the records yourself, [keep a practice desk](#run-a-local-practice-desk).

`--help` lists the commands. Put it after a command or
preparation step to see its exact arguments. `scope` lists the local limits
and registered operations.

See [Ports](PORTS.md) for the fixture interfaces. Run
`python3 -B -m tools.verify` separately for [full verification](CONFORMANCE.md).

## Run a local practice desk

The desk receives signed requests. Its register records what happens to
each item. From the [repository root](README.md#try-it-locally), you can
keep the keys, register and signed evidence under `var/cli-lab`.

**One practice passphrase unlocks every role.** Enter a new one twice.
Use these keys for practice only. Keep `var/` private and out of Git.
Never share the keys or include them in a contribution. To run without
keeping the desk, use `python3 -B -m tools.walk` without `--keep`.

Choose a fresh name for each run you keep. If you change `cli-lab`,
change `lab` below too. Use the same shell throughout so the `deskctl`
function stays available.

```sh
umask 077
deskctl() { python3 -B -m authority "$@"; }
python3 -B -m tools.walk --keep cli-lab
```

The exercise checks the signed records. Look for `"promised": 2` and
`"readable": 1`. [Follow the recipient’s attempts](tools/walk.py#L145).
The recipient tries to read each note as soon as the desk reserves it.
Both attempts fail. After the first delivery, the recipient gets the
exact text back. The second reservation closes without delivery. The
desk refuses both the courier’s later attempt and the recipient’s
request to read that note.

**Did your stop make the difference?** Compare two readings of the same
row, named `stopped`. Start with the saved enrollment pins (the register’s
identity and public keys), the signed review, its reply and the signed
stop. Then add the status inquiry and the destination’s answer.

```sh
lab=cli-lab
deskctl stop-read "$lab/pins" "$lab/review" "$lab/review.reply" stopped \
  --signed "$lab/stop"
deskctl stop-read "$lab/pins" "$lab/review" "$lab/review.reply" stopped \
  --signed "$lab/stop" --inquiry "$lab/inquiry" --answer "$lab/answer"
```

| What you read | What you can tell the person who signed |
| --- | --- |
| Signed stop | “Your no took effect when you signed” records your withdrawal. Whether it stopped this delivery is `unconfirmed`. |
| Stop with matching inquiry and dated answer | This register reports `prevented`. Your stop kept this item from entering here. |

These readings use saved files. Neither opens the register or sends the
stop again. Check the row and the date on the answer before relying on it.
In [another case](tests/test_transmission.py#L76), the person signs before
entry and keeps the stop in hand. The register receives it after entry.
For other outcomes and conflicting answers,
[read what the receiver recorded](OPERATIONS.md#read-what-the-receiver-recorded).

Both commands below compare the desk’s current pins with your saved
pins. `verify` checks the signed answer against the original inquiry.
`audit` replays the journal. Only `audit` needs the register passphrase.

```sh
deskctl verify "$lab/desk" "$lab/answer" --pins "$lab/pins" --for "$lab/inquiry"
deskctl audit "$lab/desk" --pins "$lab/pins"
```

## Working with files and keys

- **Paths.** Start under this checkout’s `var/`. Type `cli-lab/pins` for
  `var/cli-lab/pins`. Create the parent folders first. Use one to six
  components of up to 120 characters each. Start each with an ASCII
  letter, digit or underscore. Later characters can also include `.`,
  `:`, `@` and `-`. Use directories you own with mode `0700` and regular
  files you own with mode `0600`. The CLI rejects links and traversal.
- **Inputs.** Use `-` for one JSON value from standard input. Ordinary
  inputs have a 1 MiB limit. For a larger saved reply, `verify` and
  `read-account` accept an owner-only file.
- **Outputs.** Commands print canonical JSON by default. `--out FILE`
  writes a new private file. Choose a fresh name for every output and
  keep each input separate.
- **Passphrases.** Enter new passphrases twice. Each must be 12 to 1,023
  bytes. The terminal asks for existing passphrases as needed.
- **Public keys.** Give the encoded key or use `@FILE` for a JSON object
  with a single `public` field. Both `new-key` and `public` can write that
  object.

**If a reply goes missing, check the original receipt before trying again.**
A command can take effect before the CLI writes its output. Keep the
signed packet, its digest and every reply. See [Operations](OPERATIONS.md)
for recovery after an interruption.

## Initialize an empty register

To practice enrollment, use a fresh folder and the `deskctl` function
above. The prior key signs the proposal to set up this desk.

```sh
deskctl folder blank-lab
deskctl new-key blank-lab/prior.key --out blank-lab/prior.pub
deskctl init blank-lab/desk @blank-lab/prior.pub --out blank-lab/pins
deskctl audit blank-lab/desk --pins blank-lab/pins
```

`new-key` creates an encrypted signing key. `public KEY` reads its public
key. Pin the designated prior public key at initialization. Save the
returned register pins separately. Use `--pins FILE` with desk commands to
require a match. Offline commands rely directly on the pins you supply.
`pins DESK` shows the current keys. Those keys alone cannot establish
which desk you originally trusted.

A key and an empty register give nobody permission to carry out work.
Use distinct passphrases for separate private instruments outside practice.
For a separate channel to report contradictions, `new-bell KEY` creates
an encrypted receiving key. `listen DESK KEY` reads local signals with it.

## Inspect, sign, submit and verify

Run one command at a time. Substitute your filenames and operation.
`@PUBLIC` names the expected public key file. Fill in each digest as
you go.

```sh
deskctl show payload.json
deskctl act DESK KEY OPERATION payload.json --pins PINS --by @PUBLIC \
  --expect INPUT_DIGEST --out packet.json
deskctl inspect DESK packet.json --pins PINS --by @PUBLIC
deskctl submit DESK packet.json --pins PINS --expect PACKET_DIGEST --out reply.json
deskctl verify DESK reply.json --pins PINS --for packet.json
```

1. Read the exact input in `show`. If it matches what you intend, copy
   its `digest` into `INPUT_DIGEST`.
2. `act` checks that digest and the expected key, signs the operation for
   this register and saves the packet locally. Nothing has reached the
   receiver yet.
3. Check the signer and body in `inspect`. Copy the `request` field into
   `PACKET_DIGEST`. This digest covers the signed packet.
4. `submit` gives that packet to the receiver and returns the limited
   reply available to the caller.
5. `verify` with `--for` checks the reply against the original signed
   request. Read `status`, `reason` and `result`. A successful command
   can return a signed refusal.

For a separate statement such as `accept-duty` or `attention`, use
`sign KEY PURPOSE INPUT`. It signs locally for the named purpose and
also accepts `--by` and `--expect`.

### How to compare inputs

`show INPUT` prints the canonical value and its `digest`. `hash INPUT`
returns a JSON object containing the `digest` alone. Both use SHA-256 over
UTF-8 JSON with sorted object keys and compact separators, excluding the
output newline. Values can be strings, booleans, null, arrays, objects
with unique keys or integers from −(2⁵³ − 1) through 2⁵³ − 1. The
[codec](authority/codec.py#L61) sets nesting, key, encoding and size limits.

## Prepare enrollment inputs

Start with a private terms file. Run `tools.walk` with `--keep` for
sample terms and keys. Use `review TERMS PERSON` to see the terms for that person.
To try a work window privately, give `practice TERMS PERSON INPUT` a JSON
object with `line`, `units`, `durationMs` and `interrupted`. Use
`{ "answer": "leave" }` to leave the rehearsal.

`declare DESK TERMS` gets the receiver’s signed declaration for those exact
terms. It needs the register passphrase.

Use `deskctl prepare DESK STEP ... --pins PINS --out FILE`, replacing
`STEP ...` with a row below. The output is unsigned. Use the appropriate
key for each signature. Keep each operation you submit and its reply in
separate files.

| Step and arguments | What to do with the result |
| --- | --- |
| `proposal TERMS DECLARATION` | Match the declaration to the terms for `propose-setup`. |
| `election PACKET REPLY` | Keep the verified proposal and its successful reply together as `ELECTION`. |
| `duties ELECTION` | See who must sign and who can help. |
| `duty ELECTION` | Each required signer uses `sign KEY accept-duty` with this statement. |
| `bundle ELECTION CONSENT...` | Check the independent signatures and collect them for `present-duties`. |
| `start ELECTION PERSON REVIEW` | Match the person’s exact review for `start-setup`. |
| `choose ELECTION START REPLY SELECTION` | Tie `choose-setup` to the signed start, its reply and the person’s selection of `roster`, `clearing` and `readers`. |
| `occasion ELECTION CHOICE REPLY` | Have the witness sign the `critical-presence` act with this label. Keep it for the next step. |
| `support ELECTION CHOICE REPLY WITNESS` | Check the signed witness act and prepare `confirm-choice` for the designated separate key. |
| `finish ELECTION CHOICE REPLY CONFIRMATION RESPONSE` | Prepare the person’s `confirm-setup` using the separate confirmation and its reply. |
| `target ELECTION` | Identify the proposal to `activate` or `cancel-setup`. |
| `exit CHOICE` | Identify the signed choice for `private-exit`. You can do this without a reply to the choice. |

## Prepare work from a signed request

One request can cover several items. A successful `commit` reserves them.
The recipient can read each item after it enters the local collection.

Use `deskctl draft PINS STEP ... --out FILE` with the saved pins and the
files named below. Drafting works offline without the register or a
signing key. `EXPIRY`, `AT` and `UNTIL` are UTC epoch milliseconds.
`DURATION` is an interval in milliseconds.

| Step and arguments | What to do with the result |
| --- | --- |
| `place REQUEST CALLER TOKEN EXPIRY` | Use a fresh token. Have the issuer sign this one-use ticket as `attention`. |
| `ask REQUEST CALLER ISSUER TICKET` | Check the signed ticket against the original request and prepare `ask`. |
| `target PACKET REPLY` | Identify the admitted request for `review-ask`. |
| `exercise REVIEW REPLY AT DURATION` | Try a signing time and duration against the signed review. |
| `close REVIEW REPLY` | Prepare `review-only` or `reject-set`. |
| `support REVIEW REPLY PERSON UNTIL` | Prepare the exact choice and end time for a separate `confirm-choice` act. |
| `yes REVIEW REPLY PERSON UNTIL PUBLIC CONFIRMATION RESPONSE` | Prepare `yes` after checking the separate confirmation, its reply and the expected public key. |
| `reserve PACKET REPLY` | Tie `commit` to the original request as admitted. |
| `entry PACKET REPLY COMMIT RESPONSE ROW` | Check the successful commitment for that request and prepare the exact `deliver` handoff for one row. |

Match each signed act with its caller reply.

- In `target`, `reserve` and `entry`, `PACKET` and `REPLY` are the signed
  `ask` and its caller reply.
- In the review steps, `REVIEW` and `REPLY` are the signed `review-ask`
  and its caller reply.
- In `entry`, `COMMIT` and `RESPONSE` are the signed `commit` and its
  caller reply.

The carrier submits `deliver`. After entry, the named recipient can
submit `read-shelf` with a JSON object containing the `row` identifier.
Check each row before reporting delivery. In the
[three-item example](tests/test_work.py#L11), two items entered before
the stop. The third never did. If the carrier steps away, first check
[who, if anyone, may finish the work](PORTS.md#requests-and-replies).

## Sign a stop, place it and check the result

**A stop applies to a whole line of work.** Look at the paths it covers.
A valid stop recorded at the register covers all pending work on that
line and holds new work. It cannot undo an earlier disclosure.

### Choose how to sign offline

- **You know the line.** Open `stop-line PINS LINE`. Use `--activation FILE`
  with the matching signed activation reply to see which paths the desk
  covered at activation. Add `--key KEY` to sign or `--signed STOP` to
  read a saved signature. The receiver must still establish the signer’s
  current standing and confirm arrival.
- **You have a review.** Use `stop-read PINS REVIEW REPLY ROW` to verify
  the review and see the selected row’s context and recorded cutoff.
  `stop-sign PINS REVIEW REPLY ROW KEY` signs with the key used for the
  review. The signed stop names the whole line.

### Deposit the stop and ask about a row

1. `leave DESK STOP --pins PINS --expect PACKET_DIGEST` deposits the
   signed stop locally without unlocking the register. The acknowledgment
   confirms the deposit. The effect at the destination remains unconfirmed.
2. With the register unlocked, `reconcile DESK --pins PINS` processes
   waiting deposits and obligations that are due.
3. With the signed review, use `stop-query PINS REVIEW REPLY ROW KEY STOP`
   to sign a separate status inquiry. Add `--claimed FILE` to include a
   previous signed answer for comparison. Send the inquiry with `submit`.
   Asking for status never sends the stop itself.
4. `stop-read PINS REVIEW REPLY ROW --signed STOP --inquiry INQUIRY --answer ANSWER`
   checks the exact dated answer offline. Keep the original packet and all
   replies. [Check the state for each item](OPERATIONS.md#read-what-the-receiver-recorded).

For a signed `knock`, `lodge-knock DESK PACKET` returns a door receipt
on admission. Processing follows separately. For an eligible contradiction,
`signal DESK PACKET` posts to the separate local channel. Each of `leave`,
`signal`, `submit` and `lodge-knock` accepts `--expect PACKET_DIGEST`.

## Read signed accounts and keep copies

You can come back to a dated account even when the desk is unavailable.
Keep your signing key, saved pins, original signed request and matching
reply private.

With `account`, choose a starting position, sections and order. To request
your rows from the start, sign and submit `account` with the input
`{"since":0,"sections":["rows"],"order":"forward"}`. Verify the reply
against your original signed act.

**What still needs attention?** Check the reply’s date and coverage.
To ask what changed since that answer on the same register, use its
[`through` position](authority/account.py#L42) as the new `since` value.
Include both `rows` and `open` in the sections you request. The first
shows changes in the interval. The second carries forward unresolved
items, even ones that haven’t changed.

Try [comparing two accounts from the same starting point](tests/test_moments.py#L71).
The first shows no changed rows and one open item. Find that item’s
identifier in the answer after delivery. It now appears as fulfilled.
Keep both dates so someone can check what was known when.

### Read a saved reply offline

`read-account PINS REQUEST REPLY KEY INPUT` takes a successful `account`,
`return-account` or `own-return` reply, the matching signed act and the
requester’s key. It reads the saved answer without creating a register
event.

Choose exactly one direction in the input.

- `order` takes a list of section and zero-based index pairs. If the
  reply has rows, `[["rows",0]]` selects the first. Add a third value
  to select a particular text field.
- `resume` takes the returned `direction` identifier of a page with an
  unread portion.
- `replay` takes the identifier of a page you want to see again.

Use `pace` to limit the page by character count and `weight` to label
the reading. Omit both for a replay, which keeps the original values.
`showTo` and `reader` label this reading without granting anyone access.

To save your place, use `--save FILE`. It stores encrypted, signed
directions in a fresh file and returns `head`, the digest of the last
direction in the chain. Keep that digest separately. To resume or replay,
use `--history FILE --head DIGEST` to check the saved directions against
that head. Keep the original signed reply too.

[Check what resumes](tests/test_client.py#L416). With the desk offline,
the reader pauses after the word “Local” and returns to the rest of the
same sentence. The qualifications follow both parts. The register’s audit
stays unchanged. To learn what happened since, request a new account.

### Keep a personal receipt

| Command and arguments | What you can do |
| --- | --- |
| `keep DESK KEY PACKET RECEIPT COPY` | If you chose retention, save an encrypted personal copy using your matching act and a successful reply containing `personalReceipt`. |
| `read-copy DESK KEY COPY` | Unlock and read your own copy. |
| `destroy-copy DESK KEY COPY` | Remove this local copy. The result leaves the status of external copies unknown. |
| `check-custody COPY FINGERPRINT` | Compare a sealed deposit with the expected fingerprint without opening its contents. |

To try an unrelated task without opening the register, use `task NAME`.

For the operator commands `receipt`, `confirmation`, `outstanding`, `audit`,
`checkpoint`, `compare`, `reconcile` and `attend`, see [Operations](OPERATIONS.md).
