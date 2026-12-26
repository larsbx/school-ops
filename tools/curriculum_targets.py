#!/usr/bin/env python3
"""List the curriculum targets an archive segment can be mapped to.

Targets are derived from the curriculum files themselves, so they follow every
change there: the proposed investigations of each grade/subject planning scaffold,
the Grade 2 mathematics course outcomes, and each authored subject pilot.

    python3 tools/curriculum_targets.py > resources/sources/arvindguptatoys/targets.tsv
"""
import csv
import re
import sys
from pathlib import Path

# Subjects the archive extraction serves; music is excluded from the curriculum and
# Islamic studies is outside this extraction's chosen scope.
SUBJECTS = ("mathematics", "geometry", "astronomy", "natural-science", "language", "reasoning",
            "history-geography")
ART_SUBJECT = {"arithmetic": "mathematics", "geometry": "geometry", "astronomy": "astronomy"}
FIELDS = ("target_id", "kind", "grade", "subject", "title", "path")
ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|")
OUTCOME = re.compile(r"^\|\s*(O-MATH-001-\d{3})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|")


def grade_of(name):
    m = re.search(r"grade-(k|\d+)", name)
    return m[1].upper() if m else ""


def investigations(root):
    for path in sorted(root.glob("curriculum/scaffolds/grade-*/*.md")):
        subject, grade = path.stem, grade_of(path.parent.name)
        if subject not in SUBJECTS:
            continue
        section = path.read_text(encoding="utf-8").split("## Proposed sequence", 1)[-1].split("\n## ", 1)[0]
        for order, title in (m.groups() for line in section.splitlines() if (m := ROW.match(line))):
            yield {"target_id": f"INV-G{grade.zfill(2) if grade != 'K' else 'K'}-{subject}-{order}",
                   "kind": "investigation", "grade": grade, "subject": subject, "title": title,
                   "path": path.relative_to(root).as_posix()}


def outcomes(root):
    path = root / "curriculum/mathematics/grade-2/README.md"
    for oid, title, art in (m.groups() for line in path.read_text(encoding="utf-8").splitlines()
                            if (m := OUTCOME.match(line))):
        subject = next((s for a, s in ART_SUBJECT.items() if art.lower().startswith(a)), "mathematics")
        yield {"target_id": oid, "kind": "outcome", "grade": "2", "subject": subject, "title": title,
               "path": path.relative_to(root).as_posix()}


def pilots(root):
    for readme in sorted(root.glob("curriculum/*/grade-*-*/README.md")):
        subject, name = readme.parent.parent.name, readme.parent.name
        if subject not in SUBJECTS:
            continue
        heading = next((l[2:].strip() for l in readme.read_text(encoding="utf-8").splitlines() if l.startswith("# ")), name)
        yield {"target_id": f"PILOT-{subject}-{name}", "kind": "pilot", "grade": grade_of(name),
               "subject": subject, "title": heading, "path": readme.relative_to(root).as_posix()}


def targets(root):
    return [*investigations(root), *outcomes(root), *pilots(root)]


def main():
    root = Path(__file__).resolve().parent.parent
    out = csv.DictWriter(sys.stdout, FIELDS, delimiter="\t", lineterminator="\n")
    out.writeheader()
    out.writerows(targets(root))


if __name__ == "__main__":
    main()
