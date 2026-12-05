# Exposed reference rehearsal — draft

These are original public examples, not a secure independent assessment. Read tables or listen to all entries. Use only the stated model, not guessed frequencies.

A fictional archive contains these records:

- F1: Ada directly observes a box at North.
- F2: A list copies F1.
- F3: A report summarizes F2 without looking at the box.
- F4: Ben separately observes the box at South.
- F5: A clerk asserts North because F1, F2, F3 agree.

**S1.** Draw or describe the origin chain for F3. How many independent observations support North?

**S2.** How many independent observations support South? Does F5 independently observe anything?

**S3.** Give two possible histories compatible with F1/F4 and propose a current observation that would not settle the earlier history by itself.

Exactly one of U,V,W,Z is a fictional coded tile. Tests are exact in this model, each costs one token; unavailable means ?, not no.

| Tile | Ring | Bar | Corner |
| --- | --- | --- | --- |
| U | yes | no | no |
| V | yes | yes | no |
| W | no | no | yes |
| Z | no | yes | no |

**S4.** Partition the tiles by Bar. List both candidate sets and a second test that resolves each pair.

**S5.** Construct a two-level tree starting with Ring. Show all paths and leaf names. State why it identifies every tile.

**S6.** Ring no, Bar unavailable, Corner no: what remains? If Ring yes and Corner yes are both reported, what should happen? Explain both.

**S7.** Compare Tree A (Ring then Bar) and Tree B (Corner first; yes stop; no ask Ring; Ring no stop; Ring yes ask Bar). For each tile list the number of tests in each tree and identify the better worst-case tree.

**S8.** Prove that no single binary test identifies all four possibilities in every case. Does the better tree achieve the lower bound? Does that prove it is better for all possible frequency distributions? Explain.

**S9.** Compare the clerk's claim F5 with "There are two original observations in disagreement; the list and report do not resolve it." Which follows, and why? Write one sentence that does not overstate the evidence.

**S10.** Only U and W remain. A person says Bar no proves U. Give a compatible counterexample and every test in the table that separates U from W. State the result if these tests are unavailable.
