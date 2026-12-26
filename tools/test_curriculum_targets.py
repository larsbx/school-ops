import tempfile
import unittest
from pathlib import Path

import curriculum_targets as t

SCAFFOLD = """# Grade 3 — Natural science

## Proposed sequence (not authored units)

| Order | Investigation | Observable demonstration to develop |
| --- | --- | --- |
| 1 | Model habitats and food webs | Show an example. |
| 2 | Compare heat transfer | Show an example. |

## Proposed culminating performance
"""

COURSE = """# Second-grade mathematics

| Outcome ID | Observable outcome | Art | Evidence |
| --- | --- | --- | --- |
| O-MATH-001-001 | Choose a counting unit; compose tens | Arithmetic | [check](x.md) |
| O-MATH-001-008 | Compare magnitudes and measure | Geometry | [plan](y.md) |
"""


class Targets(unittest.TestCase):
    def tree(self, d):
        root = Path(d)
        for rel, text in {"curriculum/scaffolds/grade-3/natural-science.md": SCAFFOLD,
                          "curriculum/scaffolds/grade-k/geometry.md": SCAFFOLD.replace("Grade 3", "Kindergarten"),
                          "curriculum/mathematics/grade-2/README.md": COURSE,
                          "curriculum/astronomy/grade-4-daylight-pilot/README.md": "# Grade 4 daylight pilot\n",
                          "curriculum/islamic-studies/grade-2-prototype/README.md": "# Prototype\n"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        return root

    def test_investigations_outcomes_and_pilots_have_stable_ids(self):
        with tempfile.TemporaryDirectory() as d:
            rows = t.targets(self.tree(d))
        ids = {r["target_id"]: r for r in rows}
        self.assertEqual(ids["INV-G03-natural-science-1"]["title"], "Model habitats and food webs")
        self.assertEqual(ids["INV-GK-geometry-2"]["grade"], "K")
        self.assertEqual(ids["O-MATH-001-008"]["subject"], "geometry")
        self.assertEqual(ids["O-MATH-001-008"]["grade"], "2")
        self.assertEqual(ids["PILOT-astronomy-grade-4-daylight-pilot"]["grade"], "4")
        self.assertEqual(ids["PILOT-astronomy-grade-4-daylight-pilot"]["title"], "Grade 4 daylight pilot")

    def test_out_of_scope_subjects_are_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            rows = t.targets(self.tree(d))
        self.assertFalse([r for r in rows if r["subject"] == "islamic-studies"])


if __name__ == "__main__":
    unittest.main()
