# Grade 5 reasoning — private draft assessment forms

**Draft, unregistered, not ready.** Follow-up to [PR #76](https://github.com/larsbx/school-ops/pull/76), at `c3548b233b6283e81869410aa5074af9ba586b2c`. The [pilot](../curriculum/reasoning/grade-5-evidence-trees-pilot/README.md) remains the scope authority. No canonical IDs, learner records, adopted schedule or teaching approval are created by this tool.

## Independent review design

Use the pilot's E1–E4 entry probes and distinct R1–R4 rechecks; do not assume prior grade mastery. P3 requires P2 exit and its entry gate, and P4 requires P1/P2 exit and its entry gate (P3 evidence when comparing efficiency). Assess only after the relevant entry and readiness decisions. Remove worked solutions, not access supports. Untimed, with split sittings if needed; owner reviews actual reading load and time. A scribe records rather than chooses answers; use the same neutral directions for written, oral, sign, AAC or tactile labeled-card responses.

| Local outcome | Draft task | Evidence to inspect separately |
| --- | --- | --- |
| P1 | 1 | Origin chain, source counts, claim vs observation, conflicting reports, two compatible histories, current check and its limit |
| P2 | 2 | Exact partitions, all valid tree branches and reason, missing result, subsequent resolution, contradiction and stop reason |
| P3 | 3 | Both per-card path counts, both maxima, correct worst-case comparison, longest paths, lower bound and reason, no average conclusion without frequencies |
| P4 | 4 | Counterexample, every separating test, remaining possibilities when unavailable, argument reason, bounded report |

The six-record packet contains two direct reports, three dependent copies (the last has variable ancestry) and one claim. The four-card packet adds a third balanced test to the two balanced tests and singleton test of the exposed pilot. This produces new concrete evidence, multiple legitimate second tests and two discriminators for the deliberately ambiguous pair. Test names, polarities, record identifiers, objects, locations and row orders vary. Tree counts stay 2,2,2,2 and 1,2,3,3. These are structurally parallel review forms, not demonstrated psychometric equivalents; trace length varies and should be checked by the reviewer. A new seed is not in itself proof of independent exposure or mastery.

The exact oracle enumerates compatible rows for any partial result sequence, computes source paths from parent records, builds model trees, checks every branch and computes optimal depth by recursive partition minimization. It never converts ? into no or overwrites contradictory repeated tests. The human criteria in the key cover explanations and plausible histories, not literal string matching. `review` is a local reviewer aid: objective responses must be normalized from learner evidence and pass the exact check; every component additionally requires explicit reviewer judgment. The reviewer must inspect actual evidence for open explanations and must never mark an absent answer demonstrated. Omitted judgments and omitted objective answers are not assessed; wrong values or explicit incomplete judgments are not demonstrated. No total score can replace a missing component. `outcome_passes` means only that all recorded draft component criteria were marked demonstrated, not mastery, readiness or approval. Use a distinct reviewed form after remediation.

## Private local generation and exact replay

From the repository root, with Python 3.11+ on POSIX:

```sh
private_root="$(mktemp -d)"
python3 -m exercise_bank.grade5_reasoning new "$private_root" form-a
python3 -m exercise_bank.grade5_reasoning new "$private_root" form-b
python3 -m exercise_bank.grade5_reasoning resume "$private_root" form-a
```

Reuse the same owner-only root outside the checkout for the same audience. It contains one SQLite exposure registry and per-session directories with `learner.md`, `learner-linear.md`, `teacher.md`, and `session.json`. Seeds come from the OS CSPRNG; the existing `exercise_bank.core.Sampler`, `canonical` and `seal` provide deterministic replay and version binding. `resume` validates every file byte and both packet reservations, but prints no key or seed. Review locally. Distribute only the selected learner rendering through the school's approved private process; do not commit, share or print the seed, manifest, key or exposure registry. Keep backup access private and preserve the registry alongside session folders. A failed save can leave a reservation; use a new session name. Do not reuse the synthetic test counters for independent assessment.

Per-packet fingerprints reserve concrete lineage and diagnostic facts independently of display order in the same registry. They are not a proof against all relabelings, outside exposure, partial prompt overlap, or a malicious local owner. The new six-record/four-test packet shapes differ from the exposed full packets in #76; independent reviewer must check actual prompt overlap with all earlier practice and other sessions. Permissions are local filesystem controls, not encryption, authorization infrastructure or protection from an administrator. No learner data is collected by this CLI.

## Verification and reviewer gates

```sh
python -m unittest discover -s tests -p 'test_grade5_reasoning_forms.py' -v
```

The proposed CI policy adds the test module to the bank component/suite so it cannot disappear from targeted or full test runs. Locally test with synthetic data only. Before classroom use a reviewer other than the form preparer must independently check both renderings and key, prerequisite evidence, terminology, age suitability, neutral access and timing, exposure, and outcome thresholds. Keep the teaching and assessment decisions in private records. Fictional source lineage is not religious authentication, real device diagnosis or a source reliability claim. Islamic studies retains qualified religious-source, translation, hadith and fiqh review. Music remains excluded.
