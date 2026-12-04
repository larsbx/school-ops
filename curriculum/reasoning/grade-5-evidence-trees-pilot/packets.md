# Original fictional packets — learner-facing

These invented records and test tables describe no real institution or device.

## Record lineage

The classroom is investigating a fictional card delivery. An observation is a person's recorded check; a copy is a new document but not a new observation. Record dates here are document dates, not proof that a later record is more accurate.

- L1: 09:00, Lin records that the tray label reads A. Lin looked at the tray.
- L2: 09:05, the notice board repeats L1. No additional check.
- L3: 09:10, the digest copies L2. No additional check.
- L4: 09:12, Mo records that the tray label reads B. Mo looked at the tray separately.
- L5: 09:15, editor writes "three documents say A, so A is certain." The editor made no check.

We do not know whether the label changed, a person misread it, or a record is mistaken. No time-of-check comparison beyond the stated times is supplied.

## Diagnostic packet

Exactly one of A, B, C, D is the sealed card. Each test costs one token and returns yes or no according to the table if performed correctly. The table is complete for this model; no guessing, random results or hidden alternatives are assumed. An unavailable test gives ?, not no. A result that eliminates every candidate means stop and investigate the model or record.

| Card | Left mark | Stripe | Dot |
| --- | --- | --- | --- |
| A | yes | yes | no |
| B | yes | no | no |
| C | no | yes | no |
| D | no | no | yes |

A decision tree is a sequence of questions where the next question depends on earlier answers. A leaf lists the remaining candidates. A successful identifying leaf has exactly one candidate. Do not force a single leaf if multiple candidates remain. A path is a sequence of tested answers; worst-case count is the largest number of tests on any permitted identifying path. Checks of evidence quality are separate from the idealized test costs.
