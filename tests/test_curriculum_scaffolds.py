"""Validate the K–12 planning matrix, references and source-review guards."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "curriculum" / "scaffolds"
GRADES = ("k", *map(str, range(1, 13)))
SUBJECTS = ("mathematics", "geometry", "astronomy", "language", "reasoning", "natural-science", "history-geography", "islamic-studies",)


class CurriculumScaffoldTests(unittest.TestCase):
    def test_complete_matrix_and_planning_disclaimers(self):
        for grade in GRADES:
            directory = BASE / f"grade-{grade}"
            self.assertTrue((directory / "README.md").is_file())
            self.assertEqual({p.stem for p in directory.glob("*.md")} - {"README"}, set(SUBJECTS))
            for subject in SUBJECTS:
                with self.subTest(grade=grade, subject=subject):
                    body = (directory / f"{subject}.md").read_text(encoding="utf-8")
                    for token in ("planning scaffold", "unassigned", "not ready",
                                  "Proposed entry evidence", "Proposed sequence",
                                  "Proposed culminating performance", "**Grammar:**",
                                  "**Logic:**", "**Rhetoric:**", "Gates before course"):
                        self.assertIn(token, body)
                    if (grade, subject) != ("2", "mathematics"):
                        self.assertNotRegex(body, r"C-[A-Z]+-[0-9]{3}")

    def test_relative_links_exist(self):
        for file in BASE.rglob("*.md"):
            for target in re.findall(r"[]][(]([^)]+)[)]", file.read_text(encoding="utf-8")):
                if target.startswith(("http:", "https:", "#")):
                    continue
                linked = (file.parent / target.split("#")[0]).resolve()
                with self.subTest(file=file.name, target=target):
                    self.assertTrue(linked.is_file(), f"broken link in {file}: {target}")

    def test_islamic_studies_source_and_scope_guards(self):
        guide = (BASE / "islamic-studies-guide.md").read_text(encoding="utf-8")
        for term in ("Qur'an", "hadith", "fiqh", "isnād", "matn", "not yet verified",
                     "private faith", "qualified"):
            self.assertIn(term, guide)
        for grade in GRADES:
            plan = (BASE / f"grade-{grade}" / "islamic-studies.md").read_text(encoding="utf-8")
            overview = (BASE / f"grade-{grade}" / "README.md").read_text(encoding="utf-8")
            with self.subTest(grade=grade):
                self.assertIn("Islamic studies", plan)
                self.assertIn("[Open plan](islamic-studies.md)", overview)
                self.assertIn("Do not grade private faith", plan)
                self.assertIn("islamic-studies-guide.md", plan)

    def test_existing_grade_two_course_retained(self):
        body = (BASE / "grade-2" / "mathematics.md").read_text(encoding="utf-8")
        self.assertIn("C-MATH-001", body)
        self.assertIn("seven-unit progression", body)



    def test_grade3_islamic_source_literacy_pilot_integrity(self):
        from test_islamic_studies_prototype import local_link_errors
        root = ROOT / "curriculum" / "islamic-studies" / "grade-3-source-literacy-pilot"
        self.assertTrue(root.is_dir())
        doc = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("not ready", doc)
        self.assertIn("unassigned", doc)
        self.assertIn("G3-IS-P1", doc)
        self.assertIn("G3-IS-P2", doc)
        self.assertEqual(2, len(list((root / "lessons").glob("*.md"))))
        check = (root / "draft-assessments" / "unit-check-learner.md").read_text(encoding="utf-8")
        key = (root / "draft-assessments" / "unit-check-teacher.md").read_text(encoding="utf-8")
        for number in (1, 2, 3, 4, 5):
            self.assertIn(f"**Task {number}", check)
        self.assertIn("4/5", key)
        self.assertIn("3/4", key)
        self.assertIn("T4", key)
        self.assertIn("Card B", key)
        for path in root.rglob("*.md"):
            with self.subTest(path=path.name):
                self.assertEqual([], local_link_errors(path))
                body = path.read_text(encoding="utf-8")
                self.assertNotRegex(body, r"(?:C|U|L|O|A)-ISLM-[0-9]{3}")
        for lesson in (root / "lessons").glob("*.md"):
            body = lesson.read_text(encoding="utf-8")
            self.assertIn("## Trivium", body)
            mins = [int(parts[-2].strip()) for row in body.splitlines() if row.startswith("| ") and (parts := row.split("|")) and parts[-2].strip().isdigit()]
            self.assertEqual(25, sum(map(int, mins)))


    def test_grade3_new_practice_sessions_and_replay(self):
        from importlib.util import module_from_spec, spec_from_file_location
        from tempfile import TemporaryDirectory
        path = (ROOT / "curriculum" / "islamic-studies" /
                "grade-3-source-literacy-pilot" / "generate_practice.py")
        spec = spec_from_file_location("islamic_grade3_practice", path)
        self.assertIsNotNone(spec)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        first = module.build("0" * 32)
        self.assertEqual(first, module.build("0" * 32))
        second = module.build("1" * 32)
        self.assertNotEqual(first[0], second[0])
        self.assertNotEqual(first[2]["form_id"], second[2]["form_id"])
        self.assertEqual(set(module.KINDS), {card["kind"] for card in first[2]["records"]})
        self.assertEqual(set(module.CLAIMS), {card["kind"] for card in first[2]["claims"]})
        self.assertEqual(5, len(first[2]["records"]))
        self.assertEqual(4, len(first[2]["claims"]))
        self.assertNotIn("## Task 1: record classifications", first[0])
        self.assertIn("## Task 1: record classifications", first[1])
        with self.assertRaises(ValueError):
            module.build("learner-name")
        with TemporaryDirectory() as directory:
            target = Path(directory) / "form"
            manifest = module.new_session(target, "0" * 32)
            self.assertEqual(manifest, module.resume_session(target))
            before = [(target / name).read_bytes()
                      for name in ("learner.md", "teacher.md", "manifest.json")]
            module.resume_session(target)
            self.assertEqual(before, [(target / name).read_bytes()
                                      for name in ("learner.md", "teacher.md", "manifest.json")])
            with self.assertRaises(FileExistsError):
                module.new_session(target, "1" * 32)
            (target / "learner.md").write_text("tampered", encoding="utf-8")
            with self.assertRaises(ValueError):
                module.resume_session(target)


    def test_grade3_geometry_exposed_reference_math_and_links(self):
        """Check supplied tile-count and edge-count controls and link custody."""
        pilot = ROOT / "curriculum" / "geometry" / "grade-3-tiling-pilot"
        examples = (
            (("###", "###"), 6, 10),
            (("####",), 4, 10),
            (("##.", "###"), 5, 10),
            (("######",), 6, 14),
            (("###", "###", "###"), 9, 12),
        )
        for rows, area, boundary in examples:
            filled = {(x, y) for y, row in enumerate(rows) for x, value in enumerate(row) if value == "#"}
            perimeter = sum(
                (x + dx, y + dy) not in filled
                for x, y in filled
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            )
            with self.subTest(rows=rows):
                self.assertEqual(area, len(filled))
                self.assertEqual(boundary, perimeter)
        key = (pilot / "draft-assessments" / "reference-teacher.md").read_text(encoding="utf-8")
        for label in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"):
            self.assertIn(label, key)
        for token in ("6 square units", "4 square units", "5 square units", "9 square units",
                      "10 length units", "12 length units", "14 length units", "6 length units"):
            self.assertIn(token, key)
        for file in pilot.rglob("*.md"):
            body = file.read_text(encoding="utf-8")
            with self.subTest(file=file.relative_to(ROOT)):
                self.assertNotRegex(body, r"(?:C|U|L|O|A)-GEO-[0-9]{3}")
                for dest in re.findall(r"\]\(([^)]+)\)", body):
                    if dest.startswith(("https:", "http:", "mailto:", "#")):
                        continue
                    target = (file.parent / dest.split("#", 1)[0]).resolve()
                    self.assertTrue(target.is_file(), f"bad pilot link: {file} -> {dest}")
        for file in ("entry-learner.md", "guided-learner.md",
                     "draft-assessments/reference-learner.md"):
            learner = (pilot / file).read_text(encoding="utf-8")
            self.assertNotIn("entry-teacher.md", learner)
            self.assertNotIn("guided-teacher.md", learner)
            self.assertNotIn("reference-teacher.md", learner)
        self.assertIn("grade-3-tiling-pilot/README.md",
                      (BASE / "grade-3" / "geometry.md").read_text(encoding="utf-8"))


    def test_grade3_geometry_transfer_clinic_cases_and_key_separation(self):
        """Replay all new physical boundary cases, and guard public learner/key separation."""
        root = ROOT / "curriculum" / "geometry" / "grade-3-tiling-pilot"
        learner = (root / "transfer-learner.md").read_text(encoding="utf-8")
        key = (root / "transfer-teacher.md").read_text(encoding="utf-8")
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("transfer-learner.md", readme)
        self.assertIn("transfer-teacher.md", readme)
        self.assertIn("not an adopted timetable", readme)
        self.assertNotIn("transfer-teacher.md", learner)
        self.assertNotIn("reference-teacher.md", learner)
        self.assertIn("not a secure assessment", learner)
        for n in range(1, 6):
            with self.subTest(task=n):
                self.assertIn(f"## T{n} ", learner)
                self.assertIn(f"**T{n}**", key)
        # The oracle counts each complete shared tile side twice when removing
        # internal sides, including the inner boundary of the eight-tile ring.
        examples = (
            (("###", "#.#", "###"), 8, 16),
            (("#.", ".#"), 2, 8),
            (("##",), 2, 6),
            (("###", "#..", "##."), 6, 14),
            (("###", "###"), 6, 10),
            (("##", "##", "##"), 6, 10),
        )
        for rows, expected_area, expected_boundary in examples:
            cells = {(x, y) for y, row in enumerate(rows)
                     for x, symbol in enumerate(row) if symbol == "#"}
            boundary = sum((x + dx, y + dy) not in cells
                           for x, y in cells
                           for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            with self.subTest(rows=rows):
                self.assertEqual(expected_area, len(cells))
                self.assertEqual(expected_boundary, boundary)
        self.assertEqual(12 + 4, 16)  # outer plus inner ring exposed edges
        self.assertEqual(4 * (2 * 2), 16)  # cm²: 4 tiles of 2cm by 2cm
        self.assertEqual(4 * (1 * 1), 4)   # cm²: 4 tiles of 1cm by 1cm
        for token in ("8 square units", "12 length units", "16 length units",
                      "not side-connected", "6 length units", "14 length units",
                      "4 cm²", "16 cm²", "8 cm", "16 cm",
                      "not an adopted grade expectation"):
            self.assertIn(token, key)
        self.assertNotRegex(learner + key, r"(?:C|U|L|O|A)-GEO-[0-9]{3}")

class RamadanPracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from importlib.util import module_from_spec, spec_from_file_location

        path = BASE / "grade-4" / "generate_ramadan_practice.py"
        spec = spec_from_file_location("grade4_ramadan_practice", path)
        cls.practice = module_from_spec(spec)
        spec.loader.exec_module(cls.practice)

    def test_generated_keys_agree_with_learner_plans(self):
        variants = set()
        for index in range(128):
            seed = f"{index:032x}"
            artifacts = self.practice.build(seed)
            learner = artifacts["learner.md"].decode("utf-8")
            teacher = artifacts["teacher.md"].decode("utf-8")
            with self.subTest(seed=seed):
                self.assertNotIn(seed, learner)
                self.assertNotIn("L3: Accept plan", learner)
                plans = re.findall(r"^Plan ([AB]): (.+)$", learner, re.MULTILINE)
                self.assertEqual(["A", "B"], [label for label, _ in plans])
                valid = []
                for label, description in plans:
                    access = "step-free entrance" in description
                    privacy = "anonymous drop box" in description
                    self.assertIn(
                        f"L2 plan {label}: access {'met' if access else 'unmet'}, "
                        f"privacy {'met' if privacy else 'unmet'}.",
                        teacher,
                    )
                    if access and privacy:
                        valid.append(label)
                    else:
                        self.assertNotEqual(access, privacy)
                        failed_rule = "privacy" if access else "access"
                self.assertEqual(1, len(valid))
                self.assertIn(f"L3: Accept plan {valid[0]} or a feasible revision", teacher)
                variants.add((valid[0], failed_rule))
        self.assertEqual(
            {(label, rule) for label in "AB" for rule in ("access", "privacy")},
            variants,
        )

    def test_resume_preserves_bytes_and_rejects_each_altered_artifact(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            target = Path(directory) / "session"
            other = Path(directory) / "other"
            self.practice.new_session(target)
            self.practice.new_session(other)
            original = {path.name: path.read_bytes() for path in target.iterdir()}
            self.assertNotEqual(original["manifest.json"], (other / "manifest.json").read_bytes())
            self.practice.resume_session(target)
            with self.assertRaises(FileExistsError):
                self.practice.new_session(target)
            self.assertEqual(original, {path.name: path.read_bytes() for path in target.iterdir()})
            for name, data in original.items():
                with self.subTest(artifact=name):
                    path = target / name
                    path.write_bytes(data + b" ")
                    with self.assertRaises(ValueError):
                        self.practice.resume_session(target)
                    self.assertEqual(data + b" ", path.read_bytes())
                    path.write_bytes(data)
            self.practice.resume_session(target)




class Grade3ArithmeticBridgeDraftTests(unittest.TestCase):
    """Check the original unregistered Grade 3 pilot without claiming pedagogy."""

    BASE = ROOT / "curriculum/mathematics/grade-3-bridge-pilot"

    def test_scope_status_and_separate_reference_keys(self):
        course_index = (ROOT / "curriculum/README.md").read_text(encoding="utf-8")
        bridge = (self.BASE / "README.md").read_text(encoding="utf-8")
        scaffold = (BASE / "grade-3/mathematics.md").read_text(encoding="utf-8")
        self.assertNotIn("grade-3-bridge-pilot", course_index)  # still unregistered
        self.assertIn("not ready", bridge)
        self.assertIn("unassigned", bridge)
        self.assertIn("unregistered", scaffold)
        self.assertIn("grade-3-bridge-pilot/README.md", scaffold)
        self.assertIn("Music is excluded", bridge)
        self.assertIn("qualified religious-source", bridge)
        for target in ("G3M-P1", "G3M-P2", "G3M-P3"):
            self.assertIn(target, bridge)
        learner = (self.BASE / "draft-assessments/reference-learner.md").read_text(encoding="utf-8")
        teacher = (self.BASE / "draft-assessments/reference-teacher.md").read_text(encoding="utf-8")
        for i in range(1, 10):
            self.assertEqual(1, learner.count(f"**S{i}.**"))
            self.assertEqual(1, teacher.count(f"| S{i} |"))
        self.assertNotRegex(learner, r"\]\([^)]*(?:teacher|README\.md)")
        self.assertNotIn("## Provisional criteria", learner)
        self.assertIn("fixed, publicly exposed", learner)
        self.assertIn("not ready", teacher)
        for i in range(1, 5):
            self.assertIn(f"**E{i} ", (self.BASE / "entry-learner.md").read_text(encoding="utf-8"))
            self.assertIn(f"| E{i} |", (self.BASE / "entry-teacher.md").read_text(encoding="utf-8"))

    def test_three_trivium_lessons_with_25_minute_authoring_blocks(self):
        lessons = sorted((self.BASE / "lessons").glob("*.md"))
        self.assertEqual(["01-four-place-number.md", "02-arrays-and-parts.md",
                          "03-equal-parts.md"], [p.name for p in lessons])
        for i, path in enumerate(lessons, 1):
            body = path.read_text(encoding="utf-8")
            self.assertIn("DRAFT", body)
            self.assertIn("Grammar", body)
            self.assertIn("Logic", body)
            self.assertIn("Rhetoric", body)
            self.assertIn(f"X{i}", body)
            mins = [int(n) for n in re.findall(r"^\| [^|]+ \| (\d+) \|$", body, re.M)]
            self.assertEqual(25, sum(mins), path.name)
        teacher = (self.BASE / "draft-assessments/reference-teacher.md").read_text(encoding="utf-8")
        for i in range(1, 4):
            self.assertIn(f"X{i}", teacher)

    def test_exposed_arithmetic_and_local_markdown_references(self):
        from test_islamic_studies_prototype import local_link_errors
        teacher = (self.BASE / "draft-assessments/reference-teacher.md").read_text(encoding="utf-8")
        expected = {
            "S1": (5006, 5 * 1000 + 0 * 100 + 0 * 10 + 6),
            "S2": (2480, 2804),
            "S3": (3099, 3909),
            "S4": (4 * 8, 4 * 3 + 4 * 5),
            "S5": (6 * 3, 6 * 1 + 6 * 2),
            "S6": (4 * (2 + 3), 4 * 2 + 4 * 3),
            "S7": (12 // 2, 12 // 4),
            "S8": (4 * 4 // 4, 4),
            "S9": (8 // 2, 8 // 4),
        }
        for tag, (left, right) in expected.items():
            with self.subTest(tag=tag):
                if tag in ("S2", "S3", "S7", "S9"):
                    self.assertGreater(right, left if tag in ("S2", "S3") else 0)
                else:
                    self.assertEqual(left, right)
                self.assertIn(f"| {tag} |", teacher)
        for expected_token in ("5,006", "2,480 < 2,804", "3,099 < 3,909",
                               "12 + 20 = 32", "6 + 12 = 18", "8 + 12 = 20",
                               "6 squares", "4 squares", "4 squares > 2 squares"):
            self.assertIn(expected_token, teacher)
        for file in self.BASE.rglob("*.md"):
            with self.subTest(file=str(file.relative_to(self.BASE))):
                self.assertEqual([], local_link_errors(file))
                # Existing Grade 2 outcome IDs are legitimate *references*.
                # The Grade 3 pilot must not prematurely allocate its own IDs.
                self.assertNotRegex(file.read_text(encoding="utf-8"),
                                    r"(?:C|U|L|O|A)-MATH-002(?:-[0-9]{2,3})?")


class Grade3LanguageEvidenceDraftTests(unittest.TestCase):
    """Draft document and model-answer invariants; not teaching approval."""

    PILOT = ROOT / "curriculum/language/grade-3-evidence-writing-pilot"

    def test_entry_outcomes_and_no_ids(self):
        pilot = (self.PILOT / "README.md").read_text(encoding="utf-8")
        scaffold = (BASE / "grade-3/language.md").read_text(encoding="utf-8")
        self.assertIn("not ready", pilot)
        self.assertIn("unassigned", pilot)
        self.assertIn("Music is excluded", pilot)
        self.assertIn("Islamic studies", pilot)
        self.assertIn("grade-3-evidence-writing-pilot/README.md", scaffold)
        entry = (self.PILOT / "entry-learner.md").read_text(encoding="utf-8")
        key = (self.PILOT / "entry-teacher.md").read_text(encoding="utf-8")
        for i in range(1, 5):
            self.assertIn(f"**E{i}.**", entry)
            self.assertIn(f"| E{i} |", key)
            self.assertIn(f"G3-LANG-P{i}", pilot)

    def test_lessons_keys_and_exposed_reference(self):
        lessons = (self.PILOT / "lessons.md").read_text(encoding="utf-8")
        guide = (self.PILOT / "teacher-guide.md").read_text(encoding="utf-8")
        for i in range(1, 5):
            self.assertIn(f"Episode {i}", lessons)
            self.assertIn(f"X{i}", lessons)
            self.assertIn(f"**X{i}:**", guide)
        self.assertEqual(4, lessons.count("| Rhetoric"))
        for art in ("Grammar", "Logic", "Rhetoric"):
            self.assertIn(art, lessons)
        practice = (self.PILOT / "guided-learner.md").read_text(encoding="utf-8")
        for i in range(1, 9):
            self.assertEqual(1, practice.count(f"**G{i}.**"))
            self.assertIn(f"| G{i} |", guide)
        student = (self.PILOT / "draft-assessments/reference-learner.md").read_text(encoding="utf-8")
        key = (self.PILOT / "draft-assessments/reference-teacher.md").read_text(encoding="utf-8")
        for i in range(1, 11):
            self.assertEqual(1, student.count(f"**S{i}.**"))
            self.assertIn(f"| S{i} |", key)
        self.assertNotIn("reference-teacher.md", student)
        self.assertIn("9 − 12 = −3", key)
        self.assertIn("11 − 10 = +1", key)

    def test_source_lines_and_relative_links(self):
        from test_islamic_studies_prototype import local_link_errors
        packet = (self.PILOT / "source-packet.md").read_text(encoding="utf-8")
        for letter, end in (("A", 6), ("B", 4)):
            for i in range(1, end + 1):
                self.assertEqual(1, packet.count(f"**{letter}{i}.**"))
        for file in self.PILOT.rglob("*.md"):
            with self.subTest(file=file.name):
                self.assertEqual([], local_link_errors(file))
                self.assertNotRegex(file.read_text(encoding="utf-8"),
                                    r"(?:C|U|L|O|A)-LANG-[0-9]{3}")

class Unit4GeometryDraftTests(unittest.TestCase):
    def test_grade_two_unit_four_authored_geometry_and_keys(self):
        """Unit 4 draft has full lessons, distinct learner/key sheets and exact math."""
        unit = ROOT / "curriculum/mathematics/grade-2/units/form-measure"
        assessment = ROOT / "assessments/C-MATH-001"
        lesson_dir = unit / "lessons"
        lesson_files = sorted(lesson_dir.glob("*.md"))
        self.assertEqual(
            ["01-form-tiles.md", "02-magnitude-units.md",
             "03-marked-line.md", "04-partition-explain.md"],
            [f.name for f in lesson_files],
        )
        record = (unit / "README.md").read_text(encoding="utf-8")
        self.assertIn("U-MATH-001-04", record)
        self.assertIn("not teaching-ready", record)
        for outcome in ("O-MATH-001-008", "O-MATH-001-009", "O-MATH-001-012"):
            self.assertIn(outcome, record)
        for path in lesson_files:
            body = path.read_text(encoding="utf-8")
            for required in ("Grammar:", "Logic:", "Rhetoric:", "Observable goal:",
                             "Independent exit", "status: draft"):
                with self.subTest(path=path.name, required=required):
                    self.assertIn(required, body)

        practice_learner = (unit / "practice-learner.md").read_text(encoding="utf-8")
        practice_teacher = (unit / "practice-teacher.md").read_text(encoding="utf-8")
        learner = (assessment / "form-measure-learner.md").read_text(encoding="utf-8")
        teacher = (assessment / "form-measure-teacher.md").read_text(encoding="utf-8")
        for prefix in ("E1", "E2", "E3", "E4", "G1", "G2", "G3", "G4",
                       "G5", "G6", "G7", "G8", "L1-X1", "L2-X1", "L3-X1", "L4-X1"):
            self.assertIn(prefix, practice_learner)
            self.assertIn(prefix, practice_teacher)
        rows = {}
        for number in range(1, 9):
            item = f"G4-{number:02d}"
            self.assertEqual(1, learner.count(f"**{item}."))
            row = re.search(rf"^\| {item} \|[^\n]*$", teacher, re.M)
            self.assertIsNotNone(row, f"missing teacher key row for {item}")
            rows[number] = row.group()
        self.assertNotIn("## Independent worked keys", learner)
        self.assertNotIn("| G4-01 |", learner)
        self.assertNotIn("practice-teacher.md", practice_learner)
        self.assertNotIn("form-measure-teacher.md", learner)
        self.assertIn("not assigned a new assessment ID", learner)

        # Recompute independent quantities rather than trusting the prose alone.
        expected = {
            1: (3 * 3, 1 * 9),
            2: (2 * 2, 1 * 4),
            3: (14, 14 // 2),
            4: (12 - 5 * 2, 12 // 2),
            5: (2 + 7 - 3,),
            6: (11 - 3,),
            7: (4 * 4, 4 * 2),
            8: (2 * 3, 2 * 4, 7),
        }
        for number, answers in expected.items():
            for answer in answers:
                with self.subTest(item=number, answer=answer):
                    self.assertRegex(rows[number], rf"\b{answer}\b")

        # All internal Markdown references in this coherent draft must resolve.
        documents = [
            unit / "README.md", unit / "practice-learner.md",
            unit / "practice-teacher.md", *lesson_files,
            assessment / "form-measure-learner.md",
            assessment / "form-measure-teacher.md",
            ROOT / "curriculum/scaffolds/grade-2/geometry.md",
            ROOT / "curriculum/mathematics/grade-2/course-design.md",
        ]
        for path in documents:
            body = path.read_text(encoding="utf-8")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if dest.startswith(("https:", "http:", "mailto:")):
                    continue
                relative, sep, anchor = dest.partition("#")
                target = (path.parent / relative).resolve() if relative else path.resolve()
                with self.subTest(file=path.name, dest=dest):
                    self.assertTrue(target.is_file(), f"missing {dest} from {path}")
                    if sep and target.is_file() and target.suffix == ".md":
                        headings = re.findall(
                            r"^#{1,6} +(.+)$", target.read_text(encoding="utf-8"), re.M
                        )
                        slugs = {
                            re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
                            for heading in headings
                        }
                        self.assertIn(anchor, slugs, f"missing anchor {dest} in {target}")




if __name__ == "__main__":
    unittest.main()

class Grade4WaterPathwayDraftTests(unittest.TestCase):
    """Draft structural/numeric controls, not pedagogy, science or readiness."""

    PILOT = ROOT / "curriculum/natural-science/grade-4-water-pathways-pilot"

    def test_scope_and_entry_rechecks(self):
        info = (self.PILOT / "README.md").read_text(encoding="utf-8")
        plan = (BASE / "grade-4/natural-science.md").read_text(encoding="utf-8")
        entry = (self.PILOT / "entry-learner.md").read_text(encoding="utf-8")
        key = (self.PILOT / "entry-teacher.md").read_text(encoding="utf-8")
        for term in ("not ready", "unassigned", "invented", "Music is excluded",
                     "qualified religious-source"):
            self.assertIn(term, info)
        self.assertIn("grade-4-water-pathways-pilot/README.md", plan)
        for i in range(1, 5):
            self.assertIn(f"G4-SCI-P{i}", info)
            self.assertEqual(1, entry.count(f"**E{i}."))
            self.assertIn(f"| E{i} ", key)
        for correct in ("24 mL", "41 mL", "12 mL", "15 mL"):
            self.assertIn(correct, key)

    def test_key_separation_and_arithmetic_replay(self):
        learner = (self.PILOT / "draft-assessments/reference-learner.md").read_text(encoding="utf-8")
        key = (self.PILOT / "draft-assessments/reference-teacher.md").read_text(encoding="utf-8")
        coached = (self.PILOT / "guided-learner.md").read_text(encoding="utf-8")
        coached_key = (self.PILOT / "guided-teacher.md").read_text(encoding="utf-8")
        self.assertNotIn("reference-teacher.md", learner)
        self.assertNotIn("guided-teacher.md", coached)
        for i in range(1, 9):
            self.assertEqual(1, coached.count(f"**G{i}."))
            self.assertIn(f"| G{i} ", coached_key)
        for i in range(1, 11):
            self.assertEqual(1, learner.count(f"**S{i}."))
            self.assertIn(f"| S{i} ", key)
        fixtures = [(100, 72, 68, 70), (100, 41, 39, 40),
                    (100, 26, 30, 28), (80, 60, 56, 58),
                    (80, 36, 40, 38), (80, 22, 26, 24),
                    (120, 86, 90, 88)]
        for volume, r1, r2, expected in fixtures:
            self.assertEqual(expected, (r1+r2)//2)
            self.assertGreaterEqual(volume-r1, 0)
            self.assertGreaterEqual(volume-r2, 0)
        self.assertEqual((70-40, 70-28, 58-38, 58-24, 88-58),
                         (30, 42, 20, 34, 30))
        for fragment in ("20 mL", "34 mL", "44 mL", "88 mL", "120 mL"):
            self.assertIn(fragment, key)

    def test_lessons_links_and_unassigned_ids(self):
        lesson = (self.PILOT / "lessons.md").read_text(encoding="utf-8")
        guide = (self.PILOT / "teacher-guide.md").read_text(encoding="utf-8")
        for i in range(1, 5):
            self.assertIn(f"Episode {i}", lesson)
            self.assertIn(f"**X{i}.**", lesson)
            self.assertIn(f"X{i}", guide)
        for term in ("Grammar:", "Logic:", "Rhetoric:"):
            self.assertEqual(4, lesson.count("| " + term))
        for episode in re.split(r"(?=^## Episode \d)", lesson, flags=re.M)[1:]:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
        for file in self.PILOT.rglob("*.md"):
            with self.subTest(file=file.name):
                body = file.read_text(encoding="utf-8")
                self.assertNotRegex(body, r"(?:C|U|L|O|A)-SCI-\d{3}")
                for raw in re.findall(r"\]\(([^)]+)\)", body):
                    if raw.startswith(("http:", "https:", "mailto:", "#")):
                        continue
                    target = (file.parent / raw.split("#", 1)[0]).resolve()
                    self.assertTrue(target.is_file(), f"broken pilot link: {file} -> {raw}")


class Grade4DaylightDraftTests(unittest.TestCase):
    """Check original arithmetic controls and public answer separation."""

    PILOT = ROOT / "curriculum/astronomy/grade-4-daylight-pilot"

    def test_daylight_duration_and_missing_records(self):
        def minutes(value):
            hour, minute = map(int, value.split(":"))
            return 60 * hour + minute

        cases = (("08:10", "16:40", 510), ("06:30", "18:50", 740),
                 ("05:20", "20:40", 920), ("07:10", "17:50", 640),
                 ("07:25", "17:05", 580), ("05:50", "19:10", 800),
                 ("06:10", "19:50", 820))
        packets = ((self.PILOT / "records.md", "Alder", 4),
                   (self.PILOT / "draft-assessments/reference-learner.md", "Cedar", 3))
        actual = []
        for path, site, count in packets:
            rows = re.findall(r"^\| " + site + r" \| [^|]+ \| ([^|]+) \| ([^|]+) \|$",
                              path.read_text(encoding="utf-8"), re.MULTILINE)
            complete = [(a.strip(), b.strip()) for a, b in rows if "—" not in (a + b)]
            self.assertEqual(count, len(complete))
            self.assertEqual(count + 1, len(rows))
            actual.extend(complete)
        self.assertEqual([(start, end) for start, end, _ in cases], actual)
        for start, end, expected in cases:
            self.assertEqual(expected, minutes(end) - minutes(start))
        guided = (self.PILOT / "guided-teacher.md").read_text(encoding="utf-8")
        teacher = (self.PILOT / "draft-assessments/reference-teacher.md").read_text(encoding="utf-8")
        for value in (510, 740, 920, 640, 410):
            self.assertIn(str(value), guided)
        for value in (580, 800, 820, 240):
            self.assertIn(str(value), teacher)
        self.assertIn("unknown", teacher)
        for start, end, turn in ((330, 30, 60), (315, 15, 60), (345, 15, 30),
                                 (105, 255, 150), (120, 240, 120)):
            self.assertEqual(turn, (end - start) % 360)
            self.assertEqual(turn // 15, (end // 15 - start // 15) % 24)

    def test_pairs_links_status_and_lesson_duration(self):
        for learner, teacher, label, count in (
            ("entry-learner.md", "entry-teacher.md", "E", 4),
            ("guided-learner.md", "guided-teacher.md", "G", 8),
            ("draft-assessments/reference-learner.md",
             "draft-assessments/reference-teacher.md", "S", 10),
        ):
            prompts = (self.PILOT / learner).read_text(encoding="utf-8")
            answers = (self.PILOT / teacher).read_text(encoding="utf-8")
            self.assertNotRegex(prompts, r"\]\([^)]*teacher[^)]*\)")
            for index in range(1, count + 1):
                self.assertIn(f"**{label}{index}.**", prompts)
                self.assertIn(f"| {label}{index} |", answers)
        for file in self.PILOT.rglob("*.md"):
            body = file.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-AST-[0-9]{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("https:", "http:", "#")):
                    self.assertTrue((file.parent / dest.split("#")[0]).is_file(), dest)
        for episode in (self.PILOT / "lessons.md").read_text(encoding="utf-8").split("## Episode ")[1:]:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.MULTILINE))))
            for term in ("Grammar:", "Logic:", "Rhetoric"):
                self.assertIn(term, episode)
        self.assertIn("not ready", (self.PILOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("grade-4-daylight-pilot/README.md", (BASE / "grade-4/astronomy.md").read_text(encoding="utf-8"))


class Grade4IslamicAgreementEvidenceTests(unittest.TestCase):
    def test_agreement_pilot_labels_and_custody(self):
        root = ROOT / "curriculum" / "islamic-studies" / "grade-4-agreement-evidence-pilot"
        learner = (root / "learner.md").read_text(encoding="utf-8")
        key = (root / "teacher-key.md").read_text(encoding="utf-8")
        expected = {f"{prefix}{i}" for prefix, count in
                    (("E", 4), ("R", 4), ("G", 8), ("X", 4), ("S", 8))
                    for i in range(1, count + 1)}
        for body in (learner, key):
            labels = re.findall(r"^\*\*([ERGXS]\d+)\.", body, re.M)
            self.assertEqual(expected, set(labels))
            self.assertEqual(len(expected), len(labels))
        self.assertNotIn("teacher-key.md", learner)
        self.assertNotIn("sunnah.com", learner)
        self.assertIn("invented classroom examples", learner)
        for file in root.glob("*.md"):
            body = file.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-[A-Z]+-\d{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("http:", "https:", "#")):
                    self.assertTrue((file.parent / dest.split("#")[0]).resolve().is_file(), dest)
        ledger = (root / "source-review.md").read_text(encoding="utf-8")
        for token in ("2731 and 2732", "Qualified review pending", "not admitted",
                      "Translation/translator/edition", "No external wording"):
            self.assertIn(token, ledger)
        self.assertIn("grade-4-agreement-evidence-pilot/README.md",
                      (BASE / "grade-4" / "islamic-studies.md").read_text(encoding="utf-8"))

    def test_agreement_conditions_and_episode_budgets(self):
        root = ROOT / "curriculum" / "islamic-studies" / "grade-4-agreement-evidence-pilot"
        learner = (root / "learner.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| (K[123]) \| (yes|no|unknown) \| \? \|$", learner, re.M)
        self.assertEqual([("K1", "yes"), ("K2", "no"), ("K3", "unknown")], rows)
        key = (root / "teacher-key.md").read_text(encoding="utf-8")
        self.assertIn("K1 yes; K2 no", key)
        self.assertIn("Not established; check return log", key)
        teaching = (root / "teaching.md").read_text(encoding="utf-8")
        episodes = teaching.split("## Episode ")[1:]
        self.assertEqual(4, len(episodes))
        for episode in episodes:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
            for art in ("Grammar:", "Logic:", "Rhetoric:"):
                self.assertIn(art, episode)


class Grade5ClauseSummaryDraftTests(unittest.TestCase):
    PILOT = ROOT / "curriculum/language/grade-5-clause-summary-pilot"

    def test_task_pairs_and_custody(self):
        for learner, teacher, groups in (
            ("entry-learner.md", "entry-teacher.md", (("E", 4), ("R", 4))),
            ("practice-learner.md", "practice-teacher.md", (("G", 8), ("X", 4))),
            ("reference-learner.md", "reference-teacher.md", (("S", 10),)),
        ):
            prompts = (self.PILOT / learner).read_text(encoding="utf-8")
            answers = (self.PILOT / teacher).read_text(encoding="utf-8")
            expected = {f"{prefix}{i}" for prefix, count in groups
                        for i in range(1, count + 1)}
            actual = re.findall(r"^\*\*([ERGXS]\d+)\.\*\*", prompts, re.M)
            keyed = re.findall(r"^\| ([ERGXS]\d+) \|", answers, re.M)
            self.assertEqual(expected, set(actual))
            self.assertEqual(expected, set(keyed))
            self.assertEqual(len(expected), len(actual))
            self.assertEqual(len(expected), len(keyed))
            self.assertNotRegex(prompts, r"\]\([^)]*teacher[^)]*\)")
        for path in self.PILOT.glob("*.md"):
            body = path.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-[A-Z]+-\d{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("http:", "https:", "#")):
                    self.assertTrue((path.parent / dest.split("#")[0]).is_file(), dest)
        for path in (ROOT / "curriculum/README.md", BASE / "grade-5/language.md"):
            self.assertIn("grade-5-clause-summary-pilot/README.md",
                          path.read_text(encoding="utf-8"))

    def test_time_and_reference_omission_controls(self):
        episodes = (self.PILOT / "lessons.md").read_text(encoding="utf-8").split("## Episode ")[1:]
        self.assertEqual(4, len(episodes))
        for episode in episodes:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
            for art in ("Grammar:", "Logic:", "Rhetoric:"):
                self.assertIn(art, episode)
        learner = (self.PILOT / "reference-learner.md").read_text(encoding="utf-8")
        key = (self.PILOT / "reference-teacher.md").read_text(encoding="utf-8")
        self.assertEqual(["C1", "C2", "C3", "C4", "D1", "D2", "D3"],
                         re.findall(r"^- ([CD]\d+):", learner, re.M))
        for token in ("have not been inspected", "only folders", "has not confirmed arrival"):
            self.assertIn(token, learner)
        for token in ("converse is not entailed", "does not establish positive permission",
                      "unsupported, not proven false", "Confirm actual guide presence"):
            self.assertIn(token, key)
        self.assertIn("not ready", (self.PILOT / "README.md").read_text(encoding="utf-8"))


class Grade5EvidenceTreesDraftTests(unittest.TestCase):
    PILOT = ROOT / "curriculum/reasoning/grade-5-evidence-trees-pilot"

    def test_partitions_and_worst_case(self):
        for name, labels, expected in (
            ("packets.md", "ABCD", (3, 3, 2, 1)),
            ("reference-learner.md", "UVWZ", (3, 3, 1, 2)),
        ):
            body = (self.PILOT / name).read_text(encoding="utf-8")
            rows = re.findall(r"^\| ([A-Z]) \| (yes|no) \| (yes|no) \| (yes|no) \|$", body, re.M)
            self.assertEqual(list(labels), [row[0] for row in rows])
            self.assertEqual(4, len({tuple(row[1:3]) for row in rows}))
            self.assertEqual({"yes", "no"}, {row[1] for row in rows})
            self.assertEqual(1, sum(row[3] == "yes" for row in rows))
            slow = []
            for label, first, second, third in rows:
                fast_leaf = [row[0] for row in rows if row[1:3] == (first, second)]
                self.assertEqual([label], fast_leaf)
                if third == "yes":
                    candidates = [row[0] for row in rows if row[3] == third]
                    count = 1
                else:
                    candidates = [row[0] for row in rows if row[3] == third and row[1] == first]
                    count = 2
                    if len(candidates) > 1:
                        candidates = [row[0] for row in rows if row[3] == third
                                      and row[1:3] == (first, second)]
                        count = 3
                self.assertEqual([label], candidates)
                slow.append(count)
            self.assertEqual(expected, tuple(slow))
            self.assertEqual(3, max(slow))
            self.assertFalse(any(row[1] == "yes" and row[3] == "yes" for row in rows))
            for column in range(1, 4):
                self.assertLess(len({row[column] for row in rows}), len(rows))
        key = (self.PILOT / "reference-teacher.md").read_text(encoding="utf-8")
        for token in ("U=3,V=3,W=1,Z=2", "leaves Z", "no tile", "without frequencies"):
            self.assertIn(token, key)

    def test_task_pairs_links_and_scope(self):
        for learner, teacher, groups in (
            ("entry-learner.md", "entry-teacher.md", (("E", 4), ("R", 4))),
            ("practice-learner.md", "practice-teacher.md", (("G", 8), ("X", 4))),
            ("reference-learner.md", "reference-teacher.md", (("S", 10),)),
        ):
            prompts = (self.PILOT / learner).read_text(encoding="utf-8")
            answers = (self.PILOT / teacher).read_text(encoding="utf-8")
            expected = {f"{prefix}{i}" for prefix, count in groups for i in range(1, count + 1)}
            actual = re.findall(r"^\*\*([ERGXS]\d+)\.\*\*", prompts, re.M)
            keyed = re.findall(r"^\| ([ERGXS]\d+) \|", answers, re.M)
            self.assertEqual(expected, set(actual))
            self.assertEqual(expected, set(keyed))
            self.assertEqual(len(expected), len(actual))
            self.assertEqual(len(expected), len(keyed))
            self.assertNotRegex(prompts, r"\]\([^)]*teacher[^)]*\)")
        for path in self.PILOT.glob("*.md"):
            body = path.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-[A-Z]+-\d{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("http:", "https:", "#")):
                    self.assertTrue((path.parent / dest.split("#")[0]).resolve().is_file(), dest)
        episodes = (self.PILOT / "lessons.md").read_text(encoding="utf-8").split("## Episode ")[1:]
        self.assertEqual(4, len(episodes))
        for episode in episodes:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
            for art in ("Grammar:", "Logic:", "Rhetoric:"):
                self.assertIn(art, episode)
        for path in (ROOT / "curriculum/README.md", BASE / "grade-5/reasoning.md"):
            self.assertIn("grade-5-evidence-trees-pilot/README.md", path.read_text(encoding="utf-8"))
        self.assertIn("not ready", (self.PILOT / "README.md").read_text(encoding="utf-8"))


class Grade5SettlementEvidenceDraftTests(unittest.TestCase):
    PILOT = ROOT / "curriculum/history-geography/grade-5-settlement-evidence-pilot"

    def test_survey_totals_and_shares(self):
        from fractions import Fraction
        for name, cells, totals, shares in (
            ("records.md", "ABCD", (20, 30), (Fraction(14, 20), Fraction(22, 30))),
            ("reference-learner.md", "JKLM", (20, 20), (Fraction(10, 20), Fraction(15, 20))),
        ):
            body = (self.PILOT / name).read_text(encoding="utf-8")
            rows = re.findall(r"^\| ([A-Z]) \| (\d+) \| (\d+) \|$", body, re.M)
            self.assertEqual(list(cells), [r[0] for r in rows])
            vals = [(int(r[1]), int(r[2])) for r in rows]
            self.assertEqual(totals, tuple(sum(r[i] for r in vals) for i in range(2)))
            self.assertEqual(shares, tuple(Fraction(sum(r[i] for r in vals[:2]), totals[i]) for i in range(2)))
            self.assertIn("unknown", body)
        key = (self.PILOT / "reference-teacher.md").read_text(encoding="utf-8")
        for phrase in ("18 known", "L unknown", "06-01 precedes", "neither provides figure", "no completion evidence"):
            self.assertIn(phrase, key)

    def test_pairs_links_and_time(self):
        for learner, teacher, groups in (
            ("entry-learner.md", "entry-teacher.md", (("E", 4), ("R", 4))),
            ("practice-learner.md", "practice-teacher.md", (("G", 8), ("X", 4))),
            ("reference-learner.md", "reference-teacher.md", (("S", 10),)),
        ):
            expected = {f"{prefix}{i}" for prefix, count in groups for i in range(1, count + 1)}
            prompts = (self.PILOT / learner).read_text(encoding="utf-8")
            answers = (self.PILOT / teacher).read_text(encoding="utf-8")
            actual = re.findall(r"^\*\*([ERGXS]\d+)\.\*\*", prompts, re.M)
            keyed = re.findall(r"^\| ([ERGXS]\d+) \|", answers, re.M)
            for labels in (actual, keyed):
                self.assertEqual(expected, set(labels))
                self.assertEqual(len(expected), len(labels))
            self.assertNotRegex(prompts, r"\]\([^)]*teacher[^)]*\)")
        episodes = (self.PILOT / "lessons.md").read_text(encoding="utf-8").split("## Episode ")[1:]
        self.assertEqual(4, len(episodes))
        for episode in episodes:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
            for art in ("Grammar:", "Logic:", "Rhetoric:"):
                self.assertIn(art, episode)
        for path in self.PILOT.glob("*.md"):
            body = path.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-[A-Z]+-\d{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("http:", "https:", "#")):
                    self.assertTrue((path.parent / dest.split("#")[0]).resolve().is_file(), dest)
        for path in (ROOT / "curriculum/README.md", BASE / "grade-5/history-geography.md"):
            self.assertIn("grade-5-settlement-evidence-pilot/README.md", path.read_text(encoding="utf-8"))
        self.assertIn("not ready", (self.PILOT / "README.md").read_text(encoding="utf-8"))


class Grade6EclipseAlignmentDraftTests(unittest.TestCase):
    PILOT = ROOT / "curriculum/astronomy/grade-6-eclipse-alignment-pilot"

    def test_toy_alignment_cases(self):
        body = (self.PILOT / "models.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| ([PQRSTUV]) \| ([SEM-]+) \| (-?\d+|unknown) \| (\d+|unknown) \|$", body, re.M)
        self.assertEqual([r[0] for r in rows], list("PQRTUV"))
        result = {}
        for card, order, center, error in rows:
            if order not in ("S-M-E", "S-E-M"):
                result[card] = "excluded"
            elif center == "unknown":
                result[card] = "undetermined"
            else:
                lo, hi = int(center) - int(error), int(center) + int(error)
                result[card] = ("forced" if -2 <= lo <= hi <= 2 else
                                "excluded" if hi < -2 or lo > 2 else "undetermined")
        self.assertEqual(result, dict(P="forced", Q="excluded", R="undetermined",
                                      T="undetermined", U="undetermined", V="excluded"))
        key = (self.PILOT / "practice-teacher.md").read_text(encoding="utf-8")
        for phrase in ("[0,2] forced", "[−5,−3] excluded", "[2,4] undetermined",
                       "[−3,1] undetermined", "missing is not 0", "excluded by order"):
            self.assertIn(phrase, key)

    def test_pairs_links_and_time(self):
        for stem, groups in (("entry", (("E", 4), ("R", 4))),
                             ("practice", (("G", 8), ("X", 4))),
                             ("reference", (("S", 10),))):
            expected = {f"{prefix}{i}" for prefix, count in groups for i in range(1, count + 1)}
            learner = (self.PILOT / f"{stem}-learner.md").read_text(encoding="utf-8")
            teacher = (self.PILOT / f"{stem}-teacher.md").read_text(encoding="utf-8")
            for actual in (re.findall(r"^\*\*([ERGXS]\d+)\.\*\*", learner, re.M),
                           re.findall(r"^\| ([ERGXS]\d+) \|", teacher, re.M)):
                self.assertEqual(expected, set(actual))
                self.assertEqual(len(expected), len(actual))
            self.assertNotRegex(learner, r"\]\([^)]*teacher[^)]*\)")
        episodes = (self.PILOT / "lessons.md").read_text(encoding="utf-8").split("## Episode ")[1:]
        self.assertEqual(4, len(episodes))
        for episode in episodes:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
            for art in ("Grammar:", "Logic:", "Rhetoric:"):
                self.assertIn(art, episode)
        for path in self.PILOT.glob("*.md"):
            body = path.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-[A-Z]+-\d{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("http:", "https:", "#")):
                    self.assertTrue((path.parent / dest.split("#")[0]).resolve().is_file(), dest)
        for path in (ROOT / "curriculum/README.md", BASE / "grade-6/astronomy.md"):
            self.assertIn("grade-6-eclipse-alignment-pilot/README.md", path.read_text(encoding="utf-8"))


class Grade7ProportionsEquationsSamplesDraftTests(unittest.TestCase):
    PILOT = ROOT / "curriculum/mathematics/grade-7-proportion-equations-samples-pilot"

    def test_pairs_links_time_and_status(self):
        for stem, groups in (("entry", (("E", 4), ("R", 4))),
                             ("practice", (("G", 8), ("X", 4))),
                             ("reference", (("S", 10),))):
            expected = {f"{prefix}{i}" for prefix, count in groups for i in range(1, count + 1)}
            learner = (self.PILOT / f"{stem}-learner.md").read_text(encoding="utf-8")
            teacher = (self.PILOT / f"{stem}-teacher.md").read_text(encoding="utf-8")
            for actual in (re.findall(r"^\*\*([ERGXS]\d+)\.\*\*", learner, re.M),
                           re.findall(r"^\| ([ERGXS]\d+) \|", teacher, re.M)):
                self.assertEqual(expected, set(actual))
                self.assertEqual(len(expected), len(actual))
            self.assertNotRegex(learner, r"\]\([^)]*teacher[^)]*\)")
        episodes = (self.PILOT / "lessons.md").read_text(encoding="utf-8").split("## Episode ")[1:]
        self.assertEqual(4, len(episodes))
        for episode in episodes:
            self.assertEqual(25, sum(map(int, re.findall(r"\| (\d+) \|$", episode, re.M))))
            for art in ("Grammar:", "Logic:", "Rhetoric:"):
                self.assertIn(art, episode)
        for path in self.PILOT.glob("*.md"):
            body = path.read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?:C|U|L|O|A)-[A-Z]+-\d{3}")
            for dest in re.findall(r"\]\(([^)]+)\)", body):
                if not dest.startswith(("http:", "https:", "#")):
                    self.assertTrue((path.parent / dest.split("#")[0]).resolve().is_file(), dest)
        for path in (ROOT / "curriculum/README.md", BASE / "grade-7/mathematics.md"):
            self.assertIn("grade-7-proportion-equations-samples-pilot/README.md",
                          path.read_text(encoding="utf-8"))
        self.assertIn("not ready", (self.PILOT / "README.md").read_text(encoding="utf-8"))

    def test_reference_arithmetic_controls(self):
        from fractions import Fraction
        from statistics import median
        learner = (self.PILOT / "reference-learner.md").read_text(encoding="utf-8")
        key = (self.PILOT / "reference-teacher.md").read_text(encoding="utf-8")
        self.assertIn("5/4 m", learner)
        self.assertEqual([Fraction(5, 4)*n for n in (0, 4, 10)],
                         [0, 5, Fraction(25, 2)])
        self.assertIn("25/2 m", key)
        self.assertEqual(Fraction(6, 4), Fraction(15, 10))
        self.assertEqual(14 * Fraction(3, 2), 21)
        self.assertEqual([x for x in range(-20, 21) if 4*x-9 == 19], [7])
        self.assertEqual([y for y in range(-20, 21) if 2*(3+y) == 4*y-2], [4])
        self.assertEqual(Fraction(26-5, 6), Fraction(7, 2))
        self.assertFalse(any(5+6*c == 26 for c in range(5)))
        self.assertIn("not a whole count", key)
        for label, values, expected in (
            ("S7", [12,4,4,8,2], (6,4,10)),
            ("S8", [12,4,4,8,2,18], (8,6,16)),
            ("S10-C", [1,1,1,17], (5,1,16)),
            ("S10-D", [4,4,4,4], (4,4,0)),
        ):
            self.assertEqual((Fraction(sum(values), len(values)),
                              median(values), max(values)-min(values)), expected, label)
        self.assertIn("mean 48/6=8; median (4+8)/2=6; range 16", key)
        self.assertEqual([h for h in range(11) if 4*h == 9+h], [3])
        self.assertLess(4*2, 9+2)
        self.assertGreater(4*5, 9+5)
        self.assertIn("no sampling or predictive model", key)
