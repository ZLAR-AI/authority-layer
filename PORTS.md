# Ports

Use the Python interfaces below to submit a signed operation to a local destination and read its response. See [CLI.md](CLI.md) for the command-line interface.

## Requests and replies

[`authority.codec.Key.act(book, op, data)`](authority/codec.py) creates a signed packet for the register identified by `book`. The packet has `by`, `kind`, `body`, and `signature` fields. The act body contains `book`, `op`, `id`, `at`, and `data`. Use [`encode` and `parse`](authority/codec.py) to write and read packet JSON.

| Interface | Implementation |
| --- | --- |
| Create and open a destination register | [`authority.record.Register.create`](authority/record.py), [`authority.record.Register`](authority/record.py) |
| Read the destination's signed declaration for a terms document | [`authority.record.Register.declare`](authority/record.py) |
| Submit a signed packet and get its signed response | [`authority.record.Register.response`](authority/record.py) |
| Lodge a signed `knock` at the intake door | [`authority.record.Register.lodge_knock`](authority/record.py) |
| Read a receipt or confirmation for the original request digest | [`authority.record.Register.receipt`](authority/record.py), [`authority.record.Register.confirmation`](authority/record.py) |
| Verify a receipt or match a response to a packet | [`authority.record.receipt_ok`](authority/record.py), [`authority.client.checked_reply`](authority/client.py) |
| Deposit a protective packet and read its deposit acknowledgement | [`authority.record.Entrance.leave`](authority/record.py) |
| Send and read separate signals | [`authority.record.Entrance.signal`](authority/record.py), [`authority.signals.Bell.listen`](authority/signals.py) |
| Read outstanding items and audit the register | [`authority.record.Register.outstanding`](authority/record.py), [`authority.record.Register.audit`](authority/record.py) |
| Compare a saved register proof or reconcile the local register | [`authority.record.Register.compare`](authority/record.py), [`authority.record.Register.reconcile`](authority/record.py) |

## Source indexes

- [`ports/operations.json`](ports/operations.json) is a JSON object keyed by the signed packet operation name. Each value is the Python path of its registered handler. Send the operation through the register interface to use that handler.
- [`mechanisms/fixtures.json`](mechanisms/fixtures.json) is a JSON object keyed by the full `unittest` test ID. Each value lists implementation modules identified from packet operations and Python references in that test and its fixture helpers. Open the fixture for its setup and assertions.
