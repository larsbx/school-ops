#!/usr/bin/env python3
"""Catalogue curriculum-relevant segments extracted from archived sources.

Extraction agents write one JSON object per segment (see SEGMENT_FIELDS). This tool
checks them against the curriculum targets and the render index, gives each a stable
id, and writes two things:

- segments.tsv in the repository: references only (source, Drive file, pages, our own
  description and curriculum mapping). No source text.
- one private excerpt page per book, holding the verbatim passages, for Drive.

    python3 tools/archive_segments.py add OUT.jsonl... [--excerpts DIR]
    python3 tools/archive_segments.py check
"""
import argparse
import csv
import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "resources/sources/arvindguptatoys"
TYPES = {"activity", "experiment", "puzzle", "problems", "model", "observation", "exposition",
         "biography", "history", "story", "poetry", "reference"}
SUBJECTS = {"mathematics", "geometry", "astronomy", "natural-science", "language", "reasoning",
            "history-geography"}
BANDS = {"K-2", "3-5", "6-8", "9-12"}
ARTS = {"", "arithmetic", "geometry", "astronomy"}
FLAGS = {"sensitive", "religious", "adult", "safety", "damaged"}
DESCRIPTION_MAX = 300
COPY_RUN = 8  # this many consecutive source words in a description counts as copying
FIELDS = ("seg_id", "url", "drive_html", "pages", "title", "description", "type", "subjects",
          "targets", "gap", "bands", "art", "grammar", "logic", "rhetoric", "materials", "safety", "flags",
          "status")
PAGES = re.compile(r"^(\d+)(?:-(\d+))?$")


def read_tsv(path):
    csv.field_size_limit(sys.maxsize)
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


@dataclass(frozen=True)
class Context:
    targets: frozenset
    books: dict  # url -> render row

    @classmethod
    def load(cls, targets=HERE / "targets.tsv", renders=HERE / "renders.tsv"):
        return cls(frozenset(r["target_id"] for r in read_tsv(targets)),
                   {r["url"]: r for r in read_tsv(renders) if r["status"] == "stored"})


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def copies(description, excerpt):
    src = " ".join(words(excerpt))
    w = words(description)
    return any(" ".join(w[i:i + COPY_RUN]) in src for i in range(len(w) - COPY_RUN + 1))


def problems(x, ctx):
    m = PAGES.match(str(x.get("pages", "")))
    checks = {
        "unknown source": x.get("url") not in ctx.books,
        "bad pages": not m or (m[2] and int(m[2]) < int(m[1])),
        # a segment maps to real targets, or names the curriculum gap it would fill
        "unknown target": not set(x.get("targets", [])) <= ctx.targets,
        "no target or gap": not x.get("targets") and not x.get("gap", "").strip(),
        "bad type": x.get("type") not in TYPES,
        "bad subjects": not x.get("subjects") or not set(x["subjects"]) <= SUBJECTS,
        "bad bands": not set(x.get("bands", [])) <= BANDS,
        "bad art": x.get("art", "") not in ARTS,
        "bad flags": not set(x.get("flags", [])) <= FLAGS,  # music is not a flag: it is excluded
        "no title": not x.get("title", "").strip(),
        "description length": not 0 < len(x.get("description", "")) <= DESCRIPTION_MAX,
        "description copies source": copies(x.get("description", ""), x.get("excerpt", "")),
        "no excerpt": not x.get("excerpt", "").strip(),
    }
    return [k for k, bad in checks.items() if bad]


def drive_ref(book):
    return book["en_html"] or book["html"]


def records(segments, ctx):
    """Catalogue rows; segments of one book are numbered in their given order."""
    seen = {}
    out = []
    for x in segments:
        book = ctx.books[x["url"]]
        seen[x["url"]] = seen.get(x["url"], 0) + 1
        out.append({"seg_id": f"AG-{book['sha256'][:8]}-{seen[x['url']]:02d}", "url": x["url"],
                    "drive_html": drive_ref(book), "pages": x["pages"],
                    **{k: x.get(k, "") for k in ("title", "description", "type", "art", "grammar", "logic",
                                                  "rhetoric", "materials", "safety", "gap")},
                    **{k: " ".join(x.get(k, [])) for k in ("subjects", "targets", "bands", "flags")},
                    "status": "candidate"})
    return out


def merge(old, new):
    """Replace every segment of the books in new; keep the other books' segments."""
    redone = {r["url"] for r in new}
    return sorted([r for r in old if r["url"] not in redone] + new, key=lambda r: (r["url"], r["seg_id"]))


def excerpt_html(url, segs):
    esc = html.escape
    body = "\n".join(f'<section id="{sid}">\n<h2>{esc(sid)} — {esc(x["title"])} (p. {esc(x["pages"])})</h2>\n'
                     + "\n".join(f"<p>{esc(p)}</p>" for p in x["excerpt"].split("\n\n") if p.strip())
                     + "\n</section>" for sid, x in segs)
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Excerpts: {esc(url.rsplit('/', 1)[-1])}</title></head>
<body>
<header><p>Source: <a href="{esc(url)}">{esc(url)}</a><br>
Rights unresolved: private curriculum-review excerpts. Do not share or redistribute.</p></header>
<main>
{body}
</main>
</body>
</html>
"""


def write_tsv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("add", "check"))
    ap.add_argument("inputs", nargs="*", type=Path)
    ap.add_argument("--catalogue", type=Path, default=HERE / "segments.tsv")
    ap.add_argument("--excerpts", type=Path, help="directory for the private excerpt pages")
    a = ap.parse_args()
    ctx = Context.load()
    old = read_tsv(a.catalogue) if a.catalogue.exists() else []
    if a.command == "check":
        bad = [r["seg_id"] for r in old if r["url"] not in ctx.books
               or not set(r["targets"].split()) <= ctx.targets]
        print(f"{len(old)} segments, {len(bad)} with stale references", *bad[:20])
        sys.exit(1 if bad else 0)
    segs = [json.loads(l) for p in a.inputs for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    segs = [x for x in segs if not x.get("skip")]
    bad = [(x.get("url"), x.get("title"), p) for x in segs if (p := problems(x, ctx))]
    for b in bad:
        print("REJECT", *b, file=sys.stderr)
    good = [x for x in segs if not problems(x, ctx)]
    new = records(good, ctx)
    write_tsv(a.catalogue, merge(old, new))
    if a.excerpts:
        a.excerpts.mkdir(parents=True, exist_ok=True)
        by_book = {}
        for r, x in zip(new, good):
            by_book.setdefault(x["url"], []).append((r["seg_id"], x))
        for url, s in by_book.items():
            (a.excerpts / f"{s[0][0][:11]} {url.rsplit('/', 1)[-1]} excerpts.html").write_text(excerpt_html(url, s), encoding="utf-8")
    print(f"added {len(new)} segments from {len({r['url'] for r in new})} books; rejected {len(bad)}")


if __name__ == "__main__":
    main()
