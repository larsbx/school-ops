# Arvind Gupta source archive (arvindguptatoys.com)

Metadata for a private analysis archive of [arvindguptatoys.com](https://www.arvindguptatoys.com/),
Arvind Gupta's collection of toy-making guides, science books, and translations,
including the [archive.org](https://archive.org/) items and files it links to. Many
of the books are hosted there.
This is source material under study, not a reviewed resource. Nothing here is in
the [resource register](../../README.md).

**The repository holds metadata only.** Downloaded files live outside the repo:
locally, then in the owner's private Google Drive folder *Arvind Gupta archive*
(or another rclone remote). Much of the site is books by
other authors whose reuse rights are **unresolved**. Do not commit, share, or
redistribute the copies. Cite works by their source URL.

## Files

| File | Contents |
| --- | --- |
| [manifest.tsv](manifest.tsv) | One row per discovered URL, sorted by URL |
| [batches.tsv](batches.tsv) | Append-only log, one row per batch |
| [../../../tools/archive_source.py](../../../tools/archive_source.py) | The crawler; its tests are in `tools/test_archive_source.py` |

Manifest columns: `url`, `status`, `content_type`, `bytes`, `sha256`, `fetched_at`,
`title` (link text where first found), `found_on` (first referring page), `remote`
(`gdrive:<id>[,<id>…]`, the Drive file IDs of the stored file or its parts, in order).

| Status | Meaning |
| --- | --- |
| `pending` | Discovered on the site or as a linked archive.org item or file; not yet fetched |
| `fetched` | Downloaded and hashed, but the only copy is local (lost with its container) |
| `stored` | Downloaded and copied to the remote (Google Drive, or rclone) |
| `indexed` | archive.org item expanded through its metadata API into rows for its original files (`bytes` is their total) |
| `failed:<why>` | HTTP code or error class; retry with `--retry-failed` |
| `external` | Other off-site link (YouTube, other publishers); recorded, not fetched |

## Continue the archive

```sh
python3 -I tools/archive_source.py --archive ~/arvind-archive --batches 0 --git push \
  [--remote gdrive:ArvindGupta-archive --prune-stored]
```

- **Politeness:** per host, waits at least 10 s between site requests and 2 s between
  archive.org requests, or longer if `robots.txt` asks. It skips any path that
  `robots.txt` disallows.
- **Order:** site URLs first, then archive.org items and files. For an archive.org
  item it downloads the uploaded originals only, skipping generated derivatives
  (OCR text, page images) and bookkeeping files.
- **Disk:** stops cleanly once free space drops under `--min-free-gb` (default 5).
- **Resume:** each batch (default 100 URLs) rewrites the manifest atomically and
  appends to the log. `--git push` commits and pushes both after every batch.
  On a fresh machine, `fetched` rows with no local file go back to `pending`, so
  upload retries include existing local `fetched` rows even if no URLs remain
  pending. Each upload batch is bounded by `--batch-size`; a failed upload-only
  batch stops without pruning, ready for a later retry. `stored` records remote
  copy success, not independent long-term durability or a rights review.
- **Verify:** `sha256` lets you check any copy against the manifest.

## Store in Google Drive (connector)

The Drive connector uploads one file per call; a 10 MB request carries about 7.5 MB of file. Uploads therefore
run in three steps, which can repeat while the crawler keeps fetching:

```sh
A=~/arvind-archive S=~/arvind-stage
python3 -I tools/archive_source.py --archive $A --stage $S              # 1. plan
#   2. upload each part in $S/plan.jsonl into Drive folder <folder>, title <title>,
#      with base64Content "sha256:<sha256>:<path>"; write one JSONL line per file:
#      {"url": "...", "ids": ["<drive id of part 1>", ...]}  -> e.g. $S/results-1.jsonl
python3 -I tools/archive_source.py --archive $A --stage $S --mark-stored $S/results-*.jsonl --git push  # 3.
```

- **Large files:** files over `--part-mb` (default 7 MiB) are split into pieces named
  `<name>.part<i>of<n>`. To rejoin them, download all pieces and run
  `cat name.part1of3 name.part2of3 name.part3of3 > name`, then check the result
  against the row's `sha256`.
- **Drive layout:** *Arvind Gupta archive* has one subfolder each for
  `arvindguptatoys.com` and `archive.org`. Site files keep their file name;
  archive.org files are named `<item> - <file>`.
- **Marking stored:** a row becomes `stored` only when every one of its parts has a
  Drive ID. Its local copy and pieces are then deleted.
- **Running alongside the crawler:** the crawler re-reads `stored` marks before each
  save, so `--mark-stored` can run while a crawl is in progress.

## Rendered HTML and English translations

[renders.tsv](renders.tsv) indexes a uniform HTML rendering of every stored PDF,
office document and HTML page, for extracting exercises and activities in later
curriculum work. The HTML holds the works' full text, so it lives only in the private
Drive folders *html (original language)* and *html (English translations)*. The repo
keeps the converter, [../../../tools/render_source.py](../../../tools/render_source.py),
and this metadata.

Columns: `url`, `sha256` (source file rendered), `kind` (`pdf`, `office`, `html`),
`lang` (ISO 639-1, detected from the text and the URL), `pages`, `ocr_pages`
(pages read by Tesseract), `chars`, `status`, `html` and `en_html` (Drive ids),
`rendered_at`, and for non-English rows `scope`, `en_title` and `summary`.

Non-English rows are triaged before translation. A reader looks at the title and
opening pages and sets `scope`:

- `full`: activity, toy, science, mathematics or teaching books, the likely sources of
  exercises. These are translated in full.
- `summary`: everything else, such as fiction, poetry, essays and magazines. These get
  an English title and a short summary (at most 600 characters) instead of a
  translation. The summary is catalogue metadata written by Claude, not the work's
  text.

Rows translated before triage existed have an empty `scope` and full translations.

| Status | Meaning |
| --- | --- |
| `rendered` | Original-language HTML written locally |
| `translated` | English HTML ready: assembled translation (`scope` full or empty) or summary page (`scope` summary) |
| `stored` | All HTML for the row is in Drive |
| `failed:<why>` | Fetch, conversion or OCR error; retried on the next run |

Each page becomes `<section class="page" id="pN">`. Every file names its source URL
and hash and says that rights are unresolved. English files are Claude translations or,
for summary-scope rows, Claude summaries, and say which. Check them against the original before using them in teaching material.

```sh
python3 -I tools/render_source.py --archive A --out OUT --batches 0 --git push   # render
python3 -I tools/render_source.py --archive A --out OUT --retry-failed --batches 1  # failed rows again (skipped by default)
python3 -I tools/render_source.py --archive A --out OUT --triage-jobs OUT/triage.jsonl  # samples to triage
python3 -I tools/render_source.py --archive A --out OUT --triage RESULTS          # scopes, titles, summaries
python3 -I tools/render_source.py --archive A --out OUT --tx-jobs OUT/jobs.jsonl  # full-scope chunks
python3 -I tools/render_source.py --archive A --out OUT --tx-assemble             # English HTML
python3 -I tools/render_source.py --archive A --out OUT --stage OUT/plan.jsonl    # Drive upload plan
python3 -I tools/render_source.py --archive A --out OUT --stage OUT/plan.jsonl --mark-stored RESULTS
```

Re-fetching is polite in the same way as the crawl. Text comes from the PDF text
layer. Pages without one, and Indic pages set in legacy fonts that extract as Latin
gibberish, are OCR'd with Tesseract (`tesseract-ocr` plus the `hin mar ben pan guj ori
tam tel kan mal urd` packs). Office files are converted to PDF with LibreOffice first.

## Curriculum extraction

Finds the passages in the archive that fit the [curriculum](../../../curriculum/README.md) and
leaves the rest. Everything here is a **candidate**: not a reviewed resource, not in the
[resource register](../../README.md), and no claim about any learner. Music is excluded;
Islamic studies is outside this extraction's scope.

| File | Contents |
| --- | --- |
| [targets.tsv](targets.tsv) | The curriculum targets a segment can map to, generated by [curriculum_targets.py](../../../tools/curriculum_targets.py): scaffold investigations (`INV-G<grade>-<subject>-<n>`), Grade 2 mathematics outcomes (`O-MATH-001-NNN`) and authored pilots (`PILOT-…`) |
| [screen.tsv](screen.tsv) | Every stored source rated `high`/`medium`/`low`/`out` from its title and summary alone, with subjects, bands, type, flags and reason. A first sort, not a reading |
| [segments.tsv](segments.tsv) | Extracted segments: references only (no source text). Maintained by [archive_segments.py](../../../tools/archive_segments.py) |

1. **Screen** (done): judged from title and summary; `uncertain` marks thin evidence. Books
   with only an English summary are not read (`english_text` = `summary-only`).
2. **Read:** agents read the `high`, then `medium`, books in their English HTML in Drive and pick
   self-contained passages (an activity, experiment, model, puzzle, explanation, story or
   episode) that teach or exercise a named target. Each segment gets our own title and
   description (at most 300 characters, never 8+ consecutive source words), 1–3 targets, the
   Quadrivium art where there is one, a grammar/logic/rhetoric use, materials, and a safety
   note and flags (`safety`, `sensitive`, `religious`, `adult`).
3. **Catalogue:** `python3 tools/archive_segments.py add OUT.jsonl… --excerpts DIR` checks each
   segment against targets.tsv and renders.tsv, rejects bad ones, numbers the rest
   `AG-<sha256[:8]>-<nn>` per book, and writes segments.tsv. Re-adding a book replaces its
   segments. The verbatim passages go into one private excerpt page per book in the Drive
   folder *Arvind Gupta archive/excerpts*, named `AG-<sha256[:8]> <file> excerpts.html`; never in
   this repository.
4. `python3 tools/archive_segments.py check` reports segments whose source or target has gone.

Segments columns: `seg_id`, `url`, `drive_html` (the English HTML the pages refer to),
`pages`, `title`, `description`, `type`, `subjects`, `targets`, `bands`, `art`, `grammar`,
`logic`, `rhetoric`, `materials`, `safety`, `flags`, `status` (`candidate` until a curriculum
owner reviews it). Using a segment in a lesson still needs the resource review in
[docs/curriculum-model.md](../../../docs/curriculum-model.md): source, rights, access and
suitability.

## Archive paths and offline validation

New copies use `<host>/_urls/<digest-prefix>/<sha256-of-url>` below the archive
root. Exact URL identities remain distinct for directory/index, file/directory,
encoded path and query variants. The manifest maps each URL to its content hash;
the path digest identifies the URL, not its contents.

On resume, a legacy local `fetched` copy is moved into the new layout only when
its content hash matches the row. Missing or mismatched legacy copies return to
`pending`. Existing `stored` rows are not rewritten or independently verified;
legacy remote archives need a separate hash audit before relying on old aliases.
`--batch-size` must be positive, `--batches` nonnegative, and pruning requires a
remote. Robots checks and pacing use the actual Archive.org metadata endpoint.

Run `python -m unittest discover -s tools -p 'test_archive_source.py' -v`.
Tests mock network and rclone effects; they do not crawl, upload, commit or push.
