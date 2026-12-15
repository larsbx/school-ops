# Fictional switch-card workshop

Draft learner packet. Each card refers to the same single model tray at one instant. A, B, C are marks (yes/no), not physical wiring or safety instructions. Every binary combination below is possible *before* adding rules. Unknown in a log is absence of a recorded value, not a third mark.

| Row | A | B | C |
| --- | --- | --- | --- |
| a | yes | yes | yes |
| b | yes | yes | no |
| c | yes | no | yes |
| d | yes | no | no |
| e | no | yes | yes |
| f | no | yes | no |
| g | no | no | yes |
| h | no | no | no |

Workshop rules for a particular fictional round:
- R1: If A is yes, B is yes.
- R2: If B is yes, C is no.

A record may explicitly report yes, explicitly report no, or leave a value unknown. In the stipulated model rules have no exceptions. When checking a rule, only a row with a yes antecedent and a false consequent violates it. Do not use a rule backwards unless the reverse inference has its own justification.

A conclusion is forced if it holds in every remaining row **and at least one row remains**; ruled out if its negation is forced; undecided if both values remain; inconsistent if no row remains. Inconsistent input calls for review, not a conclusion. A minimal conflicting subset has no possible row, but deleting any one of its premises restores at least one.
