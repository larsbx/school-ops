# From ore to plate · Factorio practice pilot

- Status: draft. Audience and access review pending.
- Source activity: `L-FACTORIO-SMELTING-01`. This pilot has no canonical course, unit, or outcome assignment.
- Resource: [R-FACTORIO-001](../../../resources/r-factorio-001.md).
- Time: 10–15 minutes, with breaks or a longer run as needed.

**Entry check.** Ask the learner to count three objects, open an in-game inventory,
and place an object. Demonstrate controls or offer an oral or physical model when
needed. The pilot practices one-to-one counting in a process.

| Stage | Learner task | Staff check |
| --- | --- | --- |
| Build and observe | Place and fuel a stone furnace; put in two iron ore and observe two plates. | Ask the learner to point to ore, fuel and output. |
| Predict | Predict the output from three pieces of iron ore with enough fuel. | Three plates, with one plate paired to each piece of ore. |
| Name and explain | Identify the material input and explain how to predict the output to a partner. | Iron ore is the material input; coal supplies energy. Accept oral, drawn or object-based explanations. |

Arithmetic is the primary Quadrivium art. Grammar names the process parts,
logic uses one-to-one correspondence, and rhetoric explains the prediction.
If the explanation is incomplete, model two pairs with counters and ask for a
new prediction with three. The game checks production and two questions.
Staff can observe the explanation separately.

## Guided practice course (draft candidate)

The Factorio panel can guide the learner through three existing original activities
without adding a canonical curriculum unit or copying Grade 2 material:

| Course step | Gameplay and reasoning | Prerequisite |
| --- | --- | --- |
| From ore to plate | Observe actual smelting, then answer counting and input questions. | None |
| [Ratio Loading Bay](ratio-loading-bay/README.md) | Produce both metals, transfer real furnace output to staging, transport a 15-plate proportional shipment, retain the remaining stock, and explain the common multiplier. | Completed content-bound smelting checkpoint |
| [Factory Supply Order](factory-supply-order/README.md) | Allocate 17 plates as three distinct crates of four and five in reserve; answer arithmetic and vocabulary. | Completed and currently valid ratio shipment |

The guided course button opens the first incomplete step. Course credit is a
prefix of the sequence, not a stored fourth completion flag. Standalone
supply practice and ordinary gameplay remain available; a completed later activity does not establish
course credit ahead of an incomplete prerequisite. At panel interaction,
the mod revalidates logistics inventories and content-bound answer checkpoints.
Invalidating an earlier step removes subsequent *course credit*; it does not
erase a separate valid activity checkpoint. Restoring a shipment after an
observed invalidation requires fresh inspection and answers.

Smelting records a historical actual production observation; it does not
require finished plates to remain in the furnace indefinitely. The previous
producer lock used independent ratio stock. The forward-tested ratio producer
uses two real furnace outputs for ratio and the existing production-fed
supply handoff. Ratio dispatch and staging are separate from supply crates
and reserve; 15 iron plates for ratio plus 17 for supply are distinct debits
of the observed iron furnace, with 15 copper plates produced separately.
Standalone supply retains its original independent practice route.

The draft [guided-course.json](guided-course.json) remains the ordered
runtime projection for the accepted producer. The additive draft
[ratio-material.json](ratio-material.json) binds the ratio step to actual
two-furnace handoff, conserved inventories and reasoning, without changing
the accepted v1 course projection. Run `python3 tools/factorio_practice.py
--guided-course-lua` and `python3 tools/factorio_practice.py --ratio-material-lua`
from the repository root to reproduce the two Lua blocks; candidate
acceptance compares them byte-for-byte with the embedded runtime tables. This is build-time synchronization, not a network fetch. No new course receipt, learner record, mastery claim or teaching
approval is introduced. Grammar, logic and arithmetic are practiced in the
existing activities; rhetoric and teacher review remain separate.

The compatibility lock pins Factorio `456f28cd76dd8238f7aa00246b34c067bba0d24a` with 26 source
commitments, after [hosted forward acceptance 47723390622](https://github.com/larsbx/factorio-mods/actions/runs/47723390622).
The independent strict reverse lane re-executes that producer with the
two course projections, actual engine and save/reload gates, formal and Lua
model checks, and all three receipt classifications. The teaching record
remains draft; software compatibility does not grant mastery or approval.

## Practice receipt

Follow the [Factorio guide](https://github.com/larsbx/factorio-mods/pull/6) in a
fresh local save. After finishing, choose **Export SchoolOps practice receipt**.
In a SchoolOps checkout, inspect that file locally:

```sh
python3 tools/factorio_practice.py /path/to/script-output/schoolops/from-ore-to-plate.json
python3 -m unittest discover -s tests -p test_factorio_practice.py
```

The inspector reads the receipt and checks the activity mapping in [activity.json](activity.json).
It accepts the exact smelting receipt for `0.2.0` and `0.3.0`. The current mapping
was added after inspecting the actual engine's disposable save/reload export;
other versions are not accepted automatically.
Its result is a self-reported practice claim for staff review. It creates no
assignment, identity link, grade or learner record. A receipt can be edited or
replayed. For this pilot, keep any private teaching observations in the school's
existing authorized workflow, outside the public curriculum repository and game.
The Biz-kit SchoolOps catalog and private learner workflow are outside this
offline pilot.

Khan Academy and Membean interfaces in the mod currently use original synthetic
items. This pilot has no provider sign-in or reporting.

The [automated compatibility workflow](../../../docs/factorio-automation.md)
prepares software evidence and a mod package for owner review. Practice and
classroom suitability remain separate decisions.

## Optional next factory contract: measure and improve throughput (draft)

After a currently valid ordinary-world 17-plate supply contract, the learner
can register a different empty-output stone furnace, measure two iron-plate
production windows of 600–3600 game ticks, and compare plates per tick by
cross multiplication. Keep output in the furnace during each measurement;
move the first batch out before the next. Choose a concrete improvement to
ore or fuel availability, and explain why elapsed time matters. Neither
observation counts nor clicking through instruction alone award mastery.
The candidate preserves normal gameplay, has no item issuance or new receipt,
and does not constitute proof of a particular automation design or causal
bottleneck diagnosis. Grammar: throughput and rate; logic: matched
comparisons and denominator; arithmetic: integer products; rhetoric: explain
which intervention was attempted and its limitations. Staff review remains
separate. The exact original metadata is in [factory-throughput.json](factory-throughput.json);
`python3 tools/factorio_practice.py --throughput-lua` emits the deterministic
runtime projection. Actual-engine acceptance of this extension is pending.
