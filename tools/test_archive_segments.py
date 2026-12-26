import json
import tempfile
import unittest
from pathlib import Path

import archive_segments as s

TARGETS = "target_id\tkind\tgrade\tsubject\ttitle\tpath\nINV-G03-geometry-3\tinvestigation\t3\tgeometry\tExplain area by tiling\tx.md\n"
RENDERS = ("url\tsha256\tkind\tlang\tpages\tocr_pages\tchars\tstatus\thtml\ten_html\trendered_at\tscope\ten_title\tsummary\n"
           "https://x.org/a.pdf\tabcdef0123456789\tpdf\ten\t48\t0\t9\tstored\tgdrive:H1\t\t\t\t\t\n"
           "https://x.org/b.pdf\t9876543210fedcba\tpdf\thi\t20\t0\t9\tstored\tgdrive:H2\tgdrive:E2\t\tfull\tB\t\n")


def seg(**kw):
    return {"url": "https://x.org/a.pdf", "pages": "43", "title": "Equal-area triangles",
            "description": "Learners count squares under triangles sharing a base and height.",
            "type": "activity", "subjects": ["geometry"], "targets": ["INV-G03-geometry-3"],
            "bands": ["3-5"], "art": "geometry",
            "grammar": "name base and height", "logic": "test whether area changes", "rhetoric": "explain why",
            "materials": "squared paper, elastic", "safety": "", "flags": [], "excerpt": "AREA OF A TRIANGLE ...", **kw}


class Segments(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        root = Path(self.d.name)
        (root / "targets.tsv").write_text(TARGETS)
        (root / "renders.tsv").write_text(RENDERS)
        self.ctx = s.Context.load(root / "targets.tsv", root / "renders.tsv")

    def tearDown(self):
        self.d.cleanup()

    def test_record_gets_stable_id_and_drive_reference_without_excerpt(self):
        rows = s.records([seg(), seg(pages="47", title="Tangram")], self.ctx)
        self.assertEqual([r["seg_id"] for r in rows], ["AG-abcdef01-01", "AG-abcdef01-02"])
        self.assertEqual(rows[0]["drive_html"], "gdrive:H1")
        self.assertEqual(rows[0]["targets"], "INV-G03-geometry-3")
        self.assertEqual(rows[0]["status"], "candidate")
        self.assertNotIn("excerpt", rows[0])

    def test_translated_book_references_english_html(self):
        rows = s.records([seg(url="https://x.org/b.pdf")], self.ctx)
        self.assertEqual(rows[0]["drive_html"], "gdrive:E2")

    def test_problems_are_reported(self):
        bad = [seg(targets=["INV-G99-x-1"]), seg(url="https://x.org/none.pdf"), seg(type="song"),
               seg(flags=["music"]), seg(description="x" * 400), seg(pages="9-3"), seg(subjects=[])]
        problems = [s.problems(r, self.ctx) for r in bad]
        self.assertTrue(all(problems), problems)
        self.assertEqual(s.problems(seg(), self.ctx), [])

    def test_gap_stands_in_for_a_missing_target(self):
        x = seg(targets=[], gap="simple interest", flags=["damaged"])
        self.assertEqual(s.problems(x, self.ctx), [])
        self.assertEqual(s.records([x], self.ctx)[0]["gap"], "simple interest")
        self.assertTrue(s.problems(seg(targets=[]), self.ctx))

    def test_description_must_not_copy_the_excerpt(self):
        text = "Because the triangles are on the same base and have the same height their area stays"
        self.assertTrue(s.problems(seg(description=text, excerpt="..." + text + "..."), self.ctx))

    def test_excerpt_page_groups_segments_by_book(self):
        page = s.excerpt_html("https://x.org/a.pdf", [("AG-abcdef01-01", seg())])
        self.assertIn('id="AG-abcdef01-01"', page)
        self.assertIn("AREA OF A TRIANGLE ...", page)
        self.assertIn("Do not share or redistribute", page)

    def test_merge_keeps_other_books_and_replaces_rerun_book(self):
        old = s.records([seg(), seg(url="https://x.org/b.pdf")], self.ctx)
        new = s.records([seg(title="Changed")], self.ctx)
        merged = s.merge(old, new)
        self.assertEqual([(r["url"][-5:], r["title"]) for r in merged],
                         [("a.pdf", "Changed"), ("b.pdf", "Equal-area triangles")])


if __name__ == "__main__":
    unittest.main()
