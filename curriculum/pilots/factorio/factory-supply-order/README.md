# Factory Supply Order · original Factorio guided practice pilot

- **Status:** draft, not approved for classroom use or canonical course inclusion.
- **Original activity:** `L-FACTORIO-SUPPLY-01`, in [Factorio PR #8](https://github.com/larsbx/factorio-mods/pull/8).
- **Provisional internal resource:** [R-FACTORIO-003](../../../../resources/r-factorio-003.md).
- **Intended setting:** upper-elementary arithmetic and vocabulary, with grade placement and accessibility pending teacher review. This does not add to, copy, or assume completion of Grade 2 coursework.

**Entry checks:** Ask the learner to count 17 counters, make three equal groups of four, and identify which five counters are unassigned. Confirm they can move items between chests and distinguish three separate crates. If not, model one transfer and check independently. These are proposed readiness checks, not prior mastery records.

| Trivium | World action / reasoning | Separate teacher review |
| --- | --- | --- |
| Grammar | Identify *crate*, *stock*, *shipment*, *reserve* and accurately label the four distinct chests. | Have the learner explain why reserve means unshipped stock. |
| Logic | Move 4 iron plates into **each** of three distinct steel crates and retain 5 in the separate wooden reserve chest, with 17 initially supplied. | Independently verify `3 × 4 = 12` and `17 − 12 = 5` with equal groups and a subtraction check. |
| Rhetoric | Describe the allocation using a spoken explanation, table, drawing or counters. | Look for all three distinct groups, the five held back, and an intelligible conservation argument. |

**Quadrivium:** Arithmetic is the genuine connection. Geometry, music and astronomy mastery are not asserted.

The mod uses actual Factorio inventory counts; the answer choices alone cannot complete the in-world task. Negative cases include unevenly loaded crates, unrelated items, incorrect reserve count and removing plates after completion but before export. Content/build-bound checkpoints reset on mismatch. A reset does not mint new stock, and a missing saved chest blocks reissuance.

## Gameplay-to-objective progression (draft)

The Factorio learning panel now projects **three practice objectives from the live
game state**. These are not SchoolOps grades or authenticated student records.

1. **World/Logic:** physically distribute 17 iron plates as four in each of
   three distinct shipping crates, with five in reserve. The mod checks actual
   entities, inventory contents, saved station identities and positions.
2. **Arithmetic/Logic:** after the world condition passes, explain the
   multiplication and subtraction. The answer checkpoint is not reachable by
   choosing answers before the physical shipment is valid.
3. **Vocabulary/Grammar:** explain the meaning of *reserve* after passing the
   arithmetic checkpoint. Rechecking the world condition remains mandatory.

The mod displays each objective as pending or done; a removed plate or altered
station makes **all three objectives show pending**, even if an old question
checkpoint was stored. Reopening the panel invalidates stale completion,
and exporting requires a fresh physical validation. The objective display
is a read-only projection, not an extra source of truth or evidence of
teacher approval.

This implements a small Trivium progression with actual world activity.
A later course orchestrator may compose multiple such activities, but the
existing four-field, unsigned practice receipt cannot prove a specific learner
or authorize an assignment/grade/provider-mastery write. Neither a completed
panel nor a catalog manifest is approval for classroom teaching or external
content reuse.

## Draft receipt classification

The local inspector accepts **only** the exact four-field claim in [activity.json](activity.json), using the already-defined `schoolops.factorio.practice.v1` schema. The producer path is `script-output/schoolops/factory-supply-order.json`.

```sh
python3 tools/factorio_practice.py /path/to/script-output/schoolops/factory-supply-order.json
python3 -m unittest discover -s tests -p test_factorio_practice.py -v
```

This metadata registration **does not prove** the game produced the receipt.
The compatibility lock identifies the forward-tested producer and requires
actual engine, save/reload, genuine exported bytes and independent SchoolOps
classification for all three activities. Do not treat a synthetic fixture as
engine evidence.

The receipt is unsigned, editable and replayable. Successful inspection returns `unverified_practice_completion_claim`, *not* assignment completion, grade, learner record, provider mastery or authenticated teacher evidence. No actual learner names, credentials, private observations, account or provider content are included. Both original exercise and written content remain draft pending owner pedagogy, accessibility and class acceptance. A manifest does not authorize reuse of outside content.

## Production-fed supply order (new draft candidate)

The next producer candidate adds an optional physical handoff from the observed
smelting furnace to a new Factory Supply Order. After the smelting reasoning
checkpoint, smelt 17 iron plates and keep them in the output. The guided
course can transfer those 17 from the furnace output to the reserve chest
instead of creating a separate fixture stock. Then load three crates with four
each and retain five, using the same arithmetic and vocabulary checkpoints.
The earlier supply producer used independent ratio stock. The forward-tested
ratio producer creates a separate production-fed batch (15 iron and 15
copper); 17 more iron plates must remain available for this supply handoff.
It neither consumes the completed ratio shipment nor counts the same
furnace output twice. The existing supply acceptance and standalone
practice behavior remain unchanged.

The handoff is a local, historical transfer of fungible items from the observed
furnace output. It does not authenticate the individual origin of each item,
the learner, the save, or a provider record. A blocked station, insufficient
output, foreign surface, changed checkpoint or previously issued order must
not cause a second stock issue. Old standalone orders are not relabelled as
production-fed. The four-field practice receipt and independent teacher review
boundary remain unchanged. The producer lock was advanced after the successful
[forward acceptance](https://github.com/larsbx/factorio-mods/actions/runs/47723390622)
of the production-fed ratio and supply paths; strict reverse acceptance
independently re-executes engine and reload gates against that exact source.

## Ordinary-world factory contract (draft candidate)

The existing activity can also arise in the learner's own factory, rather
than in the dedicated lab: register an empty stone furnace output and four
distinct player-force chests; produce 17 new plates; transport 12 as three
crates of four and retain five. No stock or machines are issued by the mod.
Use the opt-in `/factory-contract` command. The arithmetic and vocabulary
checkpoints unlock only after the current production and delivery conditions
pass; a later invalid allocation withdraws the checkpoint. The player can
hide the guidance, resume, or restart without modifying inventory. This is
not a new canonical unit or a new receipt. Separate staff review of spoken,
written or drawn reasoning remains important. The [original draft contract](../ordinary-supply.json)
validates exact supported quantities, roles, evidence policy and prompts;
`python3 tools/factorio_practice.py --ordinary-supply-lua` produces the bounded
Lua projection. No provider data, learner record, grades, or rights asserted.
This candidate is not yet pinned; actual engine, reload, package and exact
consumer acceptance must complete before changing the compatibility lock.
