# Original model cards — draft

All coordinates and turns are invented for instruction, not observations or ephemeris data. A round Earth model approximates a sphere; the equator is midway between the poles. The rotation axis connects the poles; longitude labels positions east/west around the axis. An equatorial cross-section is a circle. Draw a circle viewed from above the north pole, label A at 0°, B at 90°, C at 180°, D at 270° measured in the chosen direction. One full turn is 360°.

**Spin card:** In this idealized drawing, a fixed light illuminates the A-facing half at step 0. Turn the Earth model a quarter-turn at each step, without moving its center. A returns to its initial orientation at step 4. Do not equate model steps with clock time or real daylight lengths. **Orbit card:** Now move Earth's center around a separate Sun counter while keeping a marked arrow pointing in the same room direction. Four quarter-orbit steps return the center; this does not specify how many spins occurred. These are different motions that can coexist.

**Shadow card:** Place Sun on the left. In a side view, Sun–Moon–Earth is the order for a possible solar eclipse; Sun–Earth–Moon is the order for a possible lunar eclipse. The receiver of the shadow is the far object. A top-view line alone does not show vertical offset. In reality the Moon's orbit is inclined relative to Earth's orbital plane; new/full phase alone is not sufficient. No scale, size or duration is inferred from the counters.

**Toy alignment card:** The order must be one of the two above. Define signed offset h in invented grid units at the receiver's center plane: the shadow center is h units above (+) or below (−) its center. For a known correct order, the *toy candidate* rule is abs(h) ≤ 2 (inclusive). This is an invented symmetric threshold, not the real criterion for an eclipse. With a measured center m and nonnegative error e, the true h is assumed to be in the closed interval [m−e, m+e]. Classify candidate as **forced** if every h is inside [−2,2]; **excluded** if no h is inside; otherwise **undetermined**. Unknown offset means undetermined for a correct order. A wrong order excludes either candidate in this model.

| Card | Order (S = Sun, E = Earth, M = Moon) | m | e |
| --- | --- | --- | --- |
| P | S-M-E | 1 | 1 |
| Q | S-E-M | -4 | 1 |
| R | S-M-E | 3 | 1 |
| T | S-E-M | -1 | 2 |
| U | S-E-M | unknown | unknown |
| V | E-S-M | 0 | 0 |

Draw the target band as a raised or printed strip from −2 to 2, inclusive. Compare an interval to the band, not just its center. A boundary touch is possible overlap, not forced unless the entire interval lies inside.
