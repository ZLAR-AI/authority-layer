# Where the decision takes effect

A person can delegate execution while keeping a vote. In this reference the destination controls access to an item. The register rechecks authority at delivery even when the requester already holds a reservation.

| Operation | Enforcement and evidence |
| --- | --- |
| [Commit](authority/work.py#L651-L694) | Verify the decision basis and reserve capacity. The item remains unavailable. |
| [Deliver](authority/work.py#L697-L721) | Check the current carrier, item digest, reservation and delivery window. [Re-evaluate required signatures, holds and interests](authority/work.py#L602-L649) before entry. |
| [Read](authority/work.py#L736-L745) | Require an entered item and the designated recipient. A successful reply includes the content. |
| [Compare signed answers](authority/screen.py#L236) | [Two histories](README.md#can-two-signed-answers-disagree) can disagree about one item. A local replay cannot exclude a second history. |

```mermaid
flowchart TB
  A["People with authority · exact terms and later decisions"] --> R
  B["Agents · plans, requests and handovers"] --> R
  C["Recorded changes · objections and corrections"] --> R
  subgraph D["Destination · local register"]
    R["Check the current decision for this item"] --> H["Hold or refuse"]
    R --> E["Enter the item for its named recipient"]
  end
  E --> F["Recipient can request the item"]
  E --> G["Dated evidence for this item"]
  H --> G
```

The register signs its account of an operation. Entry establishes availability on this path. Even a successful retrieval leaves human understanding and subsequent use unknown.

[Receiver code](authority/work.py#L697) · [Requests and replies](PORTS.md#requests-and-replies) · [Read the outcome](OPERATIONS.md#read-what-the-receiver-recorded)

## Reverse the order

Two requests reach one register. One identifies another person whose agreement is now required. The other delivers an already approved item. The receiver records an order for them.

| First recorded | Second recorded | What the recipient can retrieve |
| --- | --- | --- |
| The additional person | Delivery is held. Old votes are cleared. | Nothing from this item. The reservation remains open. |
| Delivery | The added person changes the record going forward. | The original item. A later change cannot undo that disclosure. |

[Try both orders](tests/test_ordering_series.py#L135) · [Inspect the assertions after retry and reopening](tests/test_ordering_series.py#L40)

This is one local ordering decision. An event that happened earlier elsewhere may still arrive too late. A second destination needs its own means of enforcing the decision on every path to the consequence.

## Who can change the decision?

A person can be affected by a decision without acquiring a vote. An [interested party](tests/test_interests.py#L95) can bring an objection and still be overruled. Someone [newly covered by the decision](tests/test_interests.py#L182) can become a required participant. A [person relying on shared capacity](tests/test_burden_overlap.py#L114) can trigger reconsideration without gaining a vote.

The grounds for a challenge also matter. In a [separate case](tests/test_interests.py#L29), a person without a vote challenges whether the consequence belongs to the right person. Even after both decision makers expressly proceed, entry stays on hold for a separate determination. The operator cannot simply declare it cleared.

These are different relationships. The software can enforce a recorded distinction and still leave a real person in the wrong position. [Propose a way to challenge that assignment](EXPLORATIONS.md#who-decides-whose-agreement-counts).

## Where an independent builder could start

Choose one effect your system controls. Identify every way it can happen, the last reversible step, who may change the terms, how the destination learns of a change and how someone independent could observe the outcome. Demonstrate both an authorized success and a timely refusal. Preserve uncertainty when histories conflict. [Take the two-provider challenge](CHALLENGE.md) or [compare an implementation](CONFORMANCE.md).
