#!/usr/bin/env python3
"""Render archived Arvind Gupta sources as uniform HTML, with English translations.

Reads the archive manifest (archive_source.py) and keeps its own index,
renders.tsv, beside it: one row per rendered source URL, metadata only. The HTML
holds the works' full text, so it lives in the owner's private Google Drive, never
in this repository.

Pipeline per source, each step resumable from renders.tsv:

  render      re-fetch the file if no verified local copy exists, extract its text
              page by page (PDF text layer; Tesseract OCR for scanned pages or
              legacy-font garble; office files via LibreOffice), detect the
              language, write OUT/html/<id>.html            -> status rendered
  --triage-jobs  non-English rows: write OUT/triage/<id>.txt, the opening pages,
              for a reader to choose a scope and give an English title and summary
  --triage    record scope, en_title, summary. scope full: translate in full;
              scope summary: OUT/html/<id>.en.html is the English summary
                                                              -> status translated
  --tx-jobs   full-scope rows: write OUT/tx/<id>/<k>.src.txt chunks with
              "=== page N ===" markers for translation into <k>.en.txt
  --tx-assemble  rows whose every chunk is translated: OUT/html/<id>.en.html
                                                              -> status translated
  --stage     plan Drive uploads (same plan format as archive_source --stage)
  --mark-stored  record Drive ids and delete local copies   -> status stored

Status: rendered | translated | stored | skipped:<why> | failed:<why>
"""
import argparse
import fcntl
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir
import archive_source as a  # noqa: E402

FIELDS = ("url", "sha256", "kind", "lang", "pages", "ocr_pages", "chars", "status", "html", "en_html",
          "rendered_at", "scope", "en_title", "summary")
SCOPES = ("full", "summary")  # triage of non-English books: translate in full, or summarise in English
SUMMARY_MAX = 600
SAMPLE_CHARS = 4000
SCRIPTS = (("Devanagari", 0x0900, 0x097F), ("Bengali", 0x0980, 0x09FF), ("Gurmukhi", 0x0A00, 0x0A7F),
           ("Gujarati", 0x0A80, 0x0AFF), ("Oriya", 0x0B00, 0x0B7F), ("Tamil", 0x0B80, 0x0BFF),
           ("Telugu", 0x0C00, 0x0C7F), ("Kannada", 0x0C80, 0x0CFF), ("Malayalam", 0x0D00, 0x0D7F),
           ("Arabic", 0x0600, 0x06FF), ("Arabic", 0x0750, 0x077F), ("Arabic", 0xFB50, 0xFDFF),
           ("Arabic", 0xFE70, 0xFEFF), ("Latin", 0x0041, 0x024F))
SCRIPT_LANG = {"Latin": "en", "Bengali": "bn", "Gurmukhi": "pa", "Gujarati": "gu", "Oriya": "or",
               "Tamil": "ta", "Telugu": "te", "Kannada": "kn", "Malayalam": "ml", "Arabic": "ur"}
NAMES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "bn": "Bengali", "pa": "Punjabi", "gu": "Gujarati",
         "or": "Odia", "ta": "Tamil", "te": "Telugu", "kn": "Kannada", "ml": "Malayalam", "ur": "Urdu",
         "sd": "Sindhi", "as": "Assamese", "ne": "Nepali", "sa": "Sanskrit",
         "und": "an undetermined language"}
TESS = {"en": "eng", "hi": "hin", "mr": "mar", "bn": "ben", "pa": "pan", "gu": "guj", "or": "ori",
        "ta": "tam", "te": "tel", "kn": "kan", "ml": "mal", "ur": "urd",
        "sd": "snd", "as": "asm", "ne": "nep", "sa": "san"}
URL_LANG = (("hindi", "hi"), ("marathi", "mr"), ("urdu", "ur"), ("telugu", "te"), ("kannada", "kn"),
            ("tamil", "ta"), ("bengali", "bn"), ("bangla", "bn"), ("malayalam", "ml"), ("odia", "or"),
            ("oriya", "or"), ("punjabi", "pa"), ("gujarati", "gu"),
            ("sindhi", "sd"), ("assamese", "as"), ("nepali", "ne"), ("sanskrit", "sa"))
HI_WORDS = {"है", "हैं", "और", "के", "की", "में", "नहीं", "था", "थे", "से", "को", "ने", "यह", "वह"}
MR_WORDS = {"आहे", "आहेत", "आणि", "नाही", "होते", "होता", "हे", "व", "तो", "ती", "या", "त्या", "आपण"}
EN_WORDS = set("the and of to a in is it that was he for on are with as they i at be this have from or one "
               "had by but not what all were we when your can there an which their if do will each how them "
               "then she many some so these would other into has more her two like him see time could no "
               "make than first been its who now people my made over did down only way may very after "
               "just where most you".split())
OFFICE = ("msword", "ms-powerpoint", "ms-excel", "rtf", "officedocument", "opendocument")
CHUNK_CHARS = 8000
MARK = re.compile(r"^=== page (\d+) ===$", re.M)


# ---- pure ---------------------------------------------------------------------

def _script(ch):
    o = ord(ch)
    return next((name for name, lo, hi in SCRIPTS if lo <= o <= hi), None)


def dominant_script(text):
    counts = Counter(s for ch in text if unicodedata.category(ch)[0] in "LM" and (s := _script(ch)))
    return counts.most_common(1)[0][0] if counts else None


def _words(text):
    """Whitespace/punctuation tokens; unlike \\w+ this keeps Indic vowel signs inside words."""
    return [w for w in re.split(r"[\s.,;:!?\u0964\u0965\"'()\[\]{}<>/\\|-]+", text.lower()) if w]


def detect_lang(text):
    script = dominant_script(text)
    if script != "Devanagari":
        return SCRIPT_LANG.get(script, "und")
    words = Counter(_words(text))
    return "mr" if sum(words[w] for w in MR_WORDS) > sum(words[w] for w in HI_WORDS) else "hi"


LANG_SCRIPT = {**{lang: script for script, lang in SCRIPT_LANG.items()},
               "hi": "Devanagari", "mr": "Devanagari", "ne": "Devanagari", "sa": "Devanagari",
               "sd": "Arabic", "as": "Bengali"}


def settle_lang(hint, detected):
    """Detection fixes the script; a URL hint naming a language of that script picks among them."""
    if detected == "und":
        return hint or "und"
    return hint if hint and LANG_SCRIPT.get(hint) == LANG_SCRIPT.get(detected) else detected


BILINGUAL_SHARE = 0.2


def text_lang(hint, text):
    """The text's language, settled against the URL hint; a hinted script holding a fifth or more of
    the letters marks a bilingual edition, which takes the hinted language."""
    counts = Counter(s for ch in text if unicodedata.category(ch)[0] in "LM" and (s := _script(ch)))
    script = LANG_SCRIPT.get(hint)
    if script and script != "Latin" and counts[script] >= BILINGUAL_SHARE * sum(counts.values()) > 0:
        return hint
    return settle_lang(hint, detect_lang(text))


NBT_LANG = {"e": "en", "h": "hi", "m": "mr", "g": "gu"}  # National Book Trust file names: nbt[m]-<letter>-


def url_lang(url):
    low = unquote(url).lower()
    nbt = re.search(r"nbtm?-([a-z])-", low)
    return next((code for name, code in URL_LANG if name in low), NBT_LANG.get(nbt[1]) if nbt else None)


JUNK_RANGES = ((0x1800, 0x18AF), (0x3400, 0x9FFF), (0xE000, 0xF8FF), (0xFF00, 0xFFEF), (0xFFFD, 0xFFFD))


def garbled(text):
    """A text layer decoded through a broken font map: CJK/private-use/control junk or detached vowel signs."""
    letters = sum(unicodedata.category(ch)[0] == "L" for ch in text) or 1
    junk = sum(any(lo <= ord(ch) <= hi for lo, hi in JUNK_RANGES)
               or (unicodedata.category(ch) == "Cc" and ch not in "\n\r\t\f") for ch in text)
    marks = [i for i, ch in enumerate(text) if unicodedata.category(ch) in ("Mn", "Mc")]
    detached = sum(i > 0 and text[i - 1].isspace() for i in marks)
    return junk / letters > 0.01 or (len(marks) >= 20 and detached / len(marks) > 0.05)


def needs_ocr(text, hint):
    """No usable text layer: too few letters, a broken font map, or Latin gibberish from legacy Indic fonts."""
    letters = sum(unicodedata.category(ch)[0] == "L" for ch in text)
    if letters < 40 or garbled(text):
        return True
    if dominant_script(text) != "Latin":
        return False
    if hint and hint != "en":
        return True
    words = _words(text)
    return len(words) >= 30 and sum(w in EN_WORDS for w in words) / len(words) < 0.05


def paragraphs(text):
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    blocks = (" ".join(b.split()) for b in re.split(r"\n\s*\n", text))
    return [b for b in blocks if any(unicodedata.category(ch)[0] == "L" for ch in b)]


def tsv_text(tsv, min_conf=60):
    """Tesseract TSV -> text from words with confidence >= min_conf; lines joined by \\n, paragraphs by \\n\\n."""
    lines = {}
    for row in tsv.splitlines()[1:]:
        f = row.split("\t")
        if len(f) == 12 and f[0] == "5" and f[11].strip() and float(f[10]) >= min_conf:
            lines.setdefault((int(f[2]), int(f[3]), int(f[4])), []).append(f[11].strip())
    kept = [(key[:2], " ".join(ws)) for key, ws in lines.items()
            if any(unicodedata.category(ch)[0] == "L" for ch in "".join(ws))]
    return "".join(("\n\n" if i and par != kept[i - 1][0] else "\n" if i else "") + line
                   for i, (par, line) in enumerate(kept))


def split_pages(text):
    pages = text.split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def render_html(meta, pages, lang, translated_from=None, summary=None):
    """summary: (English title, summary, source language) renders a summary page in place of pages."""
    esc = html.escape
    note = (f"<p class=\"note\">Translated from {NAMES.get(translated_from, translated_from)} by Claude "
            f"(machine translation). Check against the original before use.</p>" if translated_from else
            f"<p class=\"note\">English summary of the {NAMES.get(summary[2], summary[2])} original by Claude "
            f"(machine summary, not a translation). Check against the original before use.</p>" if summary else "")
    body = (f'<section class="summary">\n<h2>{esc(summary[0])}</h2>\n<p>{esc(summary[1])}</p>\n</section>'
            if summary else
            "\n".join(f'<section class="page" id="p{n}" data-page="{n}">\n<h2>Page {n}</h2>\n'
                      + "\n".join(f"<p>{esc(p)}</p>" for p in paras) + "\n</section>" for n, paras in pages))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(meta["title"])}</title>
<style>
body {{ font: 17px/1.6 system-ui, "Noto Sans", sans-serif; max-width: 42rem; margin: 2rem auto; padding: 0 1rem; }}
header {{ border-bottom: 1px solid #ccc; margin-bottom: 1.5rem; font-size: .9rem; color: #444; }}
section.page h2 {{ font-size: .8rem; color: #888; border-top: 1px dotted #ccc; padding-top: .5rem; }}
.note {{ background: #fff4d6; padding: .5rem .75rem; }}
</style>
</head>
<body>
<header>
<h1>{esc(meta["title"])}</h1>
<p>Source: <a href="{esc(meta["url"])}">{esc(meta["url"])}</a><br>
SHA-256 of source file: <code>{meta["sha256"]}</code><br>
Rights unresolved: private analysis copy. Do not share or redistribute.</p>
{note}
</header>
<main>
{body}
</main>
</body>
</html>
"""


def chunks(pages, limit=CHUNK_CHARS):
    out, size = [], 0
    for page in pages:
        n = sum(len(p) for p in page[1])
        if out and size + n <= limit:
            out[-1].append(page)
            size += n
        else:
            out.append([page])
            size = n
    return out


def marked(pages):
    return "\n\n".join(f"=== page {n} ===\n\n" + "\n\n".join(paras) for n, paras in pages) + "\n"


def parse_marked(text):
    parts = MARK.split(text)[1:]
    return [(int(n), paragraphs(body)) for n, body in zip(parts[::2], parts[1::2])]


def kind(ctype, url):
    ext = Path(urlsplit(url).path).suffix.lower()
    if ctype == "application/pdf" or ext == ".pdf":
        return "pdf"
    if any(k in ctype for k in OFFICE) or ext in (".doc", ".docx", ".ppt", ".pptx", ".rtf", ".odt"):
        return "office"
    return "html" if ctype == "text/html" else None


def todo(manifest, index, retry_failed=False):
    """Renderable stored sources without a render; failed rows only when retrying them."""
    done = {u for u, x in index.items() if x["status"] and not (retry_failed and x["status"].startswith("failed"))}
    return sorted(u for u, m in manifest.items()
                  if m["status"] in ("stored", "fetched") and kind(m["content_type"], u) and u not in done)


def doc_id(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def title_of(url, manifest_row):
    return manifest_row.get("title") or a.drive_name(url)


# ---- effects ------------------------------------------------------------------

def load_index(path):
    return a.load(path, FIELDS)


RANK = {"rendered": 1, "translated": 2, "stored": 3}


def merge_index(disk, mem):
    """Rows advanced on disk by a concurrent process (rendered < translated < stored) beat stale memory."""
    rank = lambda x: RANK.get(x["status"], 0)
    pick = lambda d, m: (m if rank(m) > rank(d) else d if rank(d) > rank(m)
                         else {**d, **{k: v for k, v in m.items() if v}})  # tie: memory, keeping disk-only fields
    return {**disk, **{u: x if u not in disk else pick(disk[u], x) for u, x in mem.items()}}


def save_index(path, rows, replace=False):
    """Merge with the file under an exclusive lock, so renderer and stage/mark runs can overlap; `replace`
    overwrites the given rows instead (a re-render deliberately moves a stored row back)."""
    key = hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:16]
    with open(Path(tempfile.gettempdir(), f"render-index-{key}.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        disk = load_index(path) if Path(path).is_file() else {}
        a.save(path, {**disk, **rows} if replace else merge_index(disk, rows), FIELDS)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, check=True, **kw)


def obtain(m, root, polite):
    """A local copy of the manifest row's file, fetched politely if missing; (path, sha256, fetched)."""
    path = a.local_path(root, m["url"])
    if path.is_file():
        return path, a.sha256_file(path), False
    if not polite.allowed(m["url"]):
        raise RuntimeError("robots")
    polite.wait(m["url"])
    fields, _ = a.fetch(m["url"], path)
    if fields["status"] != "fetched":
        raise RuntimeError(fields["status"].removeprefix("failed:"))
    return path, fields["sha256"], True


def page_png(pdf, n, tmp):
    prefix = Path(tmp, f"p{n}")
    run(["pdftoppm", "-r", "200", "-gray", "-png", "-singlefile", "-f", str(n), "-l", str(n), str(pdf), str(prefix)])
    return Path(f"{prefix}.png")


def tess_tsv(png, models):
    out = run(["tesseract", str(png), "-", "-l", models, "--psm", "1", "tsv"],  # mode 1 un-rotates pages
              env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    return out.stdout.decode("utf-8", "replace")


def ocr_page(pdf, n, lang, tmp):
    png = page_png(pdf, n, tmp)
    try:
        return tsv_text(tess_tsv(png, lang))
    finally:
        png.unlink(missing_ok=True)


def tsv_letters(tsv, min_conf=60):
    """Letters in confidently read words: a model for the wrong script reads little, and badly."""
    return sum(sum(unicodedata.category(ch)[0] == "L" for ch in f[11])
               for f in (row.split("\t") for row in tsv.splitlines()[1:])
               if len(f) == 12 and f[0] == "5" and float(f[10]) >= min_conf)


TRIAL_MODELS = ("eng", "hin", "guj", "ben", "pan", "ori", "tam", "tel", "kan", "mal", "urd", "snd")
TRIAL_MIN = 100  # confident letters below which the sample pages are too bare to tell


SECOND_SHARE = 0.4  # a runner-up model reading this share of the best one marks a bilingual book


def best_langs(scores):
    """{model: confident letters} -> [language of the model that reads most, if it reads enough], plus the
    runner-up's language when it reads a large share too (bilingual books, e.g. English and Punjabi)."""
    lang = lambda model: next(code for code, m in TESS.items() if m == model)
    ranked = sorted((m for m in scores if scores[m] >= TRIAL_MIN), key=scores.get, reverse=True)
    if not ranked:
        return ["und"]
    second = ranked[1:2] if len(ranked) > 1 and scores[ranked[1]] >= SECOND_SHARE * scores[ranked[0]] else []
    return [lang(m) for m in ranked[:1] + second]


def best_lang(scores):
    return best_langs(scores)[0]


def trial_pages(pages, pairs=4):
    """Pairs of adjacent pages spread through the body, so books that alternate text and picture pages
    cannot be sampled on pictures alone."""
    if len(pages) <= 2 * pairs:
        return pages
    at = [len(pages) * (i + 1) // (pairs + 1) for i in range(pairs)]
    return list(dict.fromkeys(pages[j] for i in at for j in (i, i + 1) if j < len(pages)))


def trial_lang(pdf, pages, tmp):
    """Scripts of the models that read the sample pages best. Script detection (OSD) confuses Gujarati
    with Devanagari on these scans; trying each model does not. Hindi vs Marathi is left to the text."""
    pngs = [page_png(pdf, n, tmp) for n in trial_pages(pages)]
    score = lambda m: sum(tsv_letters(tess_tsv(p, m)) for p in pngs)
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        scores = dict(zip(TRIAL_MODELS, pool.map(score, TRIAL_MODELS)))
    for p in pngs:
        p.unlink(missing_ok=True)
    return best_langs(scores)


def ocr_lang(hint, good, ocr, trial):
    """Languages whose models read the scanned pages: the URL hint, else the model trial on those pages
    (a text layer in another language, such as an English foreword, says nothing about the scans),
    else the text layer's language."""
    tried = trial() if ocr and not hint else ["und"]
    return [hint] if hint else tried if tried != ["und"] else [detect_lang(good) if good.strip() else "und"]


def tess_langs(langs):
    """Tesseract models for a page: each language's own plus English; English or unknown scans add Hindi,
    since many books in the archive are bilingual Hindi-English."""
    langs = [langs] if isinstance(langs, str) else langs
    if set(langs) <= {"en", "und"}:
        return "eng+hin"
    return "+".join(dict.fromkeys([TESS.get(code, "eng") for code in langs if code != "und"] + ["eng"]))


def page_count(pdf):
    return int(re.search(r"Pages:\s+(\d+)", run(["pdfinfo", str(pdf)], text=True).stdout)[1])


OBJ = re.compile(rb"(?<![0-9])(\d+)\s+0\s+obj\b")


def salvage_pdf(data):
    """(bytes, page count) for a PDF cut off before its page tree: complete objects only, every
    surviving page hung on a new page tree, and a catalog and trailer appended."""
    ends = [m.end() for m in re.finditer(rb"endobj", data)]
    data = data[:ends[-1] if ends else 0]
    objs = [(int(m[1]), m.start()) for m in OBJ.finditer(data)]
    bodies = (data[s:e] for (_, s), (_, e) in zip(objs, objs[1:] + [(0, len(data))]))
    pages = [n for (n, _), body in zip(objs, bodies) if re.search(rb"/Type\s*/Page(?![A-Za-z])", body)]
    tree = max((n for n, _ in objs), default=0) + 1
    data = re.sub(rb"/Parent\s+\d+\s+0\s+R", b"/Parent %d 0 R" % tree, data)
    kids = b" ".join(b"%d 0 R" % n for n in pages)
    data += (b"\n%d 0 obj\n<< /Type /Pages /Kids [%s] /Count %d >>\nendobj\n" % (tree, kids, len(pages))
             + b"%d 0 obj\n<< /Type /Catalog /Pages %d 0 R >>\nendobj\n" % (tree + 1, tree)
             + b"trailer\n<< /Size %d /Root %d 0 R >>\n%%%%EOF\n" % (tree + 2, tree + 1))
    return data, len(pages)


def repair_pdf(pdf, tmp):
    """A rebuilt copy of a PDF poppler cannot open: mupdf's repair for a lost trailer or xref table;
    when the cut also took the page tree, a new tree over the surviving pages first."""
    fixed = Path(tmp, "repaired.pdf")
    try:
        run(["mutool", "clean", str(pdf), str(fixed)])
        if page_count(fixed):
            return fixed
    except subprocess.CalledProcessError:
        pass
    data, pages = salvage_pdf(Path(pdf).read_bytes())
    if not pages:
        raise RuntimeError("unrepairable PDF: no complete page objects")
    salvaged = Path(tmp, "salvaged.pdf")
    salvaged.write_bytes(data)
    run(["mutool", "clean", str(salvaged), str(fixed)])
    return fixed


def extract_pdf(pdf, hint):
    """[(page, text)], language, OCR'd page count; an unreadable PDF is read from a repaired copy."""
    try:
        count = page_count(pdf)
    except subprocess.CalledProcessError:
        with tempfile.TemporaryDirectory() as tmp:
            fixed = repair_pdf(pdf, tmp)
            return read_pdf(fixed, page_count(fixed), hint)
    return read_pdf(pdf, count, hint)


def read_pdf(pdf, count, hint):
    layer = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True)
    texts = split_pages(layer.stdout.decode("utf-8", "replace")) if layer.returncode == 0 else []
    texts = (texts + [""] * count)[:count]
    ocr = [n for n, t in enumerate(texts, 1) if needs_ocr(t, hint)]
    good = "\n".join(t for n, t in enumerate(texts, 1) if n not in set(ocr))
    with tempfile.TemporaryDirectory() as tmp:
        tess = tess_langs(ocr_lang(hint, good, ocr, lambda: trial_lang(pdf, ocr, tmp)))
        with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            for n, t in zip(ocr, pool.map(lambda n: ocr_page(pdf, n, tess, tmp), ocr)):
                texts[n - 1] = t
    return list(enumerate(texts, 1)), text_lang(hint, "\n".join(texts)), len(ocr)


def extract(path, m, hint):
    k = kind(m["content_type"], m["url"])
    if k == "pdf":
        return extract_pdf(path, hint)
    with tempfile.TemporaryDirectory() as tmp:
        ext = Path(urlsplit(m["url"]).path).suffix.lower() or (".html" if k == "html" else ".doc")
        src = Path(tmp, "source" + ext)
        shutil.copyfile(path, src)
        if k == "html":
            text = run(["pandoc", "-f", "html", "-t", "plain", "--wrap=none", str(src)], text=True).stdout
            return [(1, text)], text_lang(hint, text), 0
        run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)], timeout=600)
        return extract_pdf(Path(tmp, "source.pdf"), hint)


def render_one(m, root, out, polite):
    path, sha, fetched = obtain(m, root, polite)
    try:
        pages, lang, ocr = extract(path, m, url_lang(m["url"]))
    finally:
        if fetched and m["status"] == "stored":
            path.unlink(missing_ok=True)
    paras = [(n, paragraphs(t)) for n, t in pages]
    meta = {"url": m["url"], "sha256": sha, "title": title_of(m["url"], m)}
    did = doc_id(m["url"])
    (out / "html").mkdir(parents=True, exist_ok=True)
    (out / "text").mkdir(parents=True, exist_ok=True)
    Path(out, "html", f"{did}.html").write_text(render_html(meta, paras, lang), encoding="utf-8")
    Path(out, "text", f"{did}.json").write_text(json.dumps({"meta": meta, "lang": lang, "pages": paras},
                                                           ensure_ascii=False), encoding="utf-8")
    return {"sha256": sha, "kind": kind(m["content_type"], m["url"]), "lang": lang, "pages": len(pages),
            "ocr_pages": ocr, "chars": sum(len(p) for _, ps in paras for p in ps), "status": "rendered"}


def render_batch(manifest, index, args, polite):
    for url in todo(manifest, index, args.retry_failed)[:args.batch_size]:
        base = {**dict.fromkeys(FIELDS, ""), **index.get(url, {}), "url": url, "rendered_at": a.now()}
        try:
            index[url] = {**base, **render_one(manifest[url], args.archive, args.out, polite)}
        except (RuntimeError, subprocess.SubprocessError, OSError, ValueError, TypeError) as e:
            index[url] = {**base, "status": f"failed:{type(e).__name__ if not str(e) else str(e)[:40]}"}
        x = index[url]
        print(f"{x['status']:<10} {x['lang']:<3} {x['pages']:>4}p {x['ocr_pages']:>4}ocr  {url}", flush=True)
    return index


def render_step(manifest, index_path, args, polite):
    """Render one batch against a fresh index and save only that batch's rows, so edits made on disk
    meanwhile (triage, stored ids, replaced files) are never overwritten by a stale in-memory copy."""
    index = load_index(index_path)
    batch = todo(manifest, index, args.retry_failed)[:args.batch_size]
    index = render_batch(manifest, index, args, polite)
    save_index(index_path, {u: index[u] for u in batch})
    return load_index(index_path)


SWEEP_GAIN = 1.3  # a re-OCR replaces a stored render when it reads another language or this much more text


def resweep(manifest, index_path, urls, args, polite, log):
    """Re-render stored rows (e.g. after an OCR fix) and adopt only a clearly better read. An adopted row
    goes back to the step its new text needs: triage for a new language, a fresh summary page or
    translation for the old one. Each URL is logged once with the Drive ids it replaces, so a run resumes."""
    seen = {json.loads(l)["url"] for l in log.read_text(encoding="utf-8").splitlines() if l} if log.is_file() else set()
    for url in [u for u in urls if u not in seen][:args.batch_size]:
        old, did = load_index(index_path)[url], doc_id(url)
        try:
            new = render_one(manifest[url], args.archive, args.out, polite)
        except (RuntimeError, subprocess.SubprocessError, OSError, ValueError, TypeError) as e:
            entry = {"url": url, "adopted": False, "error": str(e)[:80]}
        else:
            relang = new["lang"] not in (old["lang"], "und")
            chars, before = int(new["chars"]), int(old["chars"] or 0)
            adopt = chars > 0 and (chars >= before if relang else chars >= SWEEP_GAIN * before)
            entry = {"url": url, "adopted": adopt, "old": [old["lang"], old["chars"]], "new": [new["lang"], new["chars"]]}
            if adopt:
                x = {**old, **new, "status": "rendered", "html": "", "en_html": "", "rendered_at": a.now()}
                x = ({**x, "scope": "", "en_title": "", "summary": ""} if relang
                     else summary_page(x, args.out) if old["scope"] == "summary" else x)
                shutil.rmtree(Path(args.out, "tx", did), ignore_errors=True)
                entry["replaced"] = [i.removeprefix("gdrive:") for i in (old["html"], old["en_html"]) if i]
                save_index(index_path, {url: x}, replace=True)
            else:
                for p in (Path(args.out, "html", f"{did}.html"), Path(args.out, "text", f"{did}.json")):
                    p.unlink(missing_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(f"{'adopted' if entry['adopted'] else 'kept':<8} {entry.get('old')} -> {entry.get('new', entry.get('error'))}"
              f"  {url}", flush=True)
    return len(urls) - len(seen) - min(args.batch_size, len(urls) - len(seen))


def english(x):
    return x["lang"] in ("en", "und")


def needs_triage(x):
    return x["status"] == "rendered" and not english(x) and not x["scope"]


def needs_translation(x):
    return x["status"] == "rendered" and not english(x) and x["scope"] == "full"


def opening(pages, limit=SAMPLE_CHARS):
    """Leading pages whose text fits the limit (at least one), for triage."""
    taken, size = [], 0
    for n, paras in pages:
        size += sum(len(p) for p in paras)
        if taken and size > limit:
            break
        taken.append((n, paras))
    return taken


def triage_jobs(index, out):
    jobs = []
    for url, x in sorted(index.items()):
        text = Path(out, "text", f"{doc_id(url)}.json")
        if not needs_triage(x) or not text.is_file():
            continue
        doc = json.loads(text.read_text(encoding="utf-8"))
        sample = Path(out, "triage", f"{doc_id(url)}.txt")
        sample.parent.mkdir(parents=True, exist_ok=True)
        sample.write_text(marked(opening([tuple(p) for p in doc["pages"] if p[1]])), encoding="utf-8")
        jobs.append({"url": url, "lang": NAMES[x["lang"]], "title": doc["meta"]["title"], "pages": x["pages"],
                     "sample": str(sample)})
    return jobs


def summary_page(x, out):
    """Write a summary-scope row's English summary page; the row is then ready to upload."""
    meta = json.loads(Path(out, "text", f"{doc_id(x['url'])}.json").read_text(encoding="utf-8"))["meta"]
    Path(out, "html", f"{doc_id(x['url'])}.en.html").write_text(
        render_html(meta, [], "en", summary=(x["en_title"], x["summary"], x["lang"])), encoding="utf-8")
    return {**x, "status": "translated"}


def apply_triage(index, out, results):
    """results: [{url, scope, en_title, summary}]. Full-scope rows wait for translation; summary-scope rows
    get an English summary page and are ready to upload. Invalid or stale results are reported and skipped."""
    done = []
    for t in results:
        x = index.get(t.get("url"))
        title, summary = a.clean(t.get("en_title")), a.clean(t.get("summary"))
        if not (x and needs_triage(x) and t.get("scope") in SCOPES and title and summary
                and len(summary) <= SUMMARY_MAX):
            print(f"triage result skipped: {t.get('url')}", file=sys.stderr)
            continue
        x = {**x, "scope": t["scope"], "en_title": title, "summary": summary}
        if t["scope"] == "summary":
            x = summary_page(x, out)
        index[x["url"]] = x
        done.append(x["url"])
    return done


def tx_jobs(index, out):
    jobs = []
    for url, x in sorted(index.items()):
        did = doc_id(url)
        text = Path(out, "text", f"{did}.json")
        if not needs_translation(x) or not text.is_file():
            continue
        doc = json.loads(text.read_text(encoding="utf-8"))
        for k, chunk in enumerate(chunks([tuple(p) for p in doc["pages"] if p[1]]), 1):
            src = Path(out, "tx", did, f"{k:03}.src.txt")
            src.parent.mkdir(parents=True, exist_ok=True)
            if not src.with_name(f"{k:03}.en.txt").is_file():
                src.write_text(marked(chunk), encoding="utf-8")
                jobs.append({"url": url, "lang": NAMES[x["lang"]], "src": str(src),
                             "dst": str(src.with_name(f"{k:03}.en.txt")), "chars": sum(len(q) for _, ps in chunk for q in ps)})
    return jobs


def same_pages(src, dst):
    """A translated chunk carries exactly its source's page markers, in order."""
    return MARK.findall(src) == MARK.findall(dst)


def tx_assemble(index, out):
    """Assemble English HTML for rows whose chunks are all translated; skip (and report) rows where a
    chunk's page markers differ from its source's, since its pages would land in the wrong place."""
    done = []
    for url, x in index.items():
        did, tx = doc_id(url), Path(out, "tx", doc_id(url))
        srcs = sorted(tx.glob("*.src.txt")) if tx.is_dir() else []
        if not needs_translation(x) or not srcs or not all(s.with_name(s.name[:3] + ".en.txt").is_file() for s in srcs):
            continue
        bad = [s.name[:3] for s in srcs if not same_pages(
            s.read_text(encoding="utf-8"), s.with_name(s.name[:3] + ".en.txt").read_text(encoding="utf-8"))]
        if bad:
            print(f"page markers differ in chunks {bad}; not assembled: {url}", file=sys.stderr)
            continue
        doc = json.loads(Path(out, "text", f"{did}.json").read_text(encoding="utf-8"))
        pages = [p for s in srcs for p in parse_marked(s.with_name(s.name[:3] + ".en.txt").read_text(encoding="utf-8"))]
        Path(out, "html", f"{did}.en.html").write_text(
            render_html(doc["meta"], pages, "en", translated_from=x["lang"]), encoding="utf-8")
        index[url] = {**x, "status": "translated"}
        done.append(url)
    return done


def upload_plan(index, out):
    """Rows ready for Drive: English/undetermined once rendered, others once translated or summarised. A
    row becomes `stored` when uploaded, so uploading an untriaged or untranslated row would end its work."""
    plan = []
    for url, x in sorted(index.items()):
        ready = x["status"] == "translated" or (x["status"] == "rendered" and english(x))
        if not ready:
            continue
        did, name = doc_id(url), a.drive_name(url)
        for suffix, folder in ((".html", "html"), (".en.html", "html-en")):
            p = Path(out, "html", did + suffix)
            if p.is_file():
                plan.append({"url": url, "name": name + suffix, "folder": folder, "parts": [
                    {"path": str(p), "title": name + suffix, "sha256": a.sha256_file(p),
                     "bytes": p.stat().st_size, "mime": "text/html"}]})
    return plan


def mark_stored(index, plan, results, out):
    """results: {(url, folder): id}. A row is stored when all its planned files have ids."""
    by_url = {}
    for e in plan:
        by_url.setdefault(e["url"], []).append(e)
    stored = []
    for url, entries in by_url.items():
        ids = {e["folder"]: results.get((url, e["folder"])) for e in entries}
        if all(ids.values()):
            index[url] = {**index[url], "status": "stored", "html": "gdrive:" + (ids.get("html") or ""),
                          "en_html": "gdrive:" + ids["html-en"] if ids.get("html-en") else ""}
            did = doc_id(url)
            for p in (Path(out, "html", did + ".html"), Path(out, "html", did + ".en.html"),
                      Path(out, "text", did + ".json")):
                p.unlink(missing_ok=True)
            shutil.rmtree(Path(out, "tx", did), ignore_errors=True)
            stored.append(url)
    return stored


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here = Path(__file__).resolve().parent.parent / "resources/sources/arvindguptatoys"
    ap.add_argument("--manifest-dir", type=Path, default=here)
    ap.add_argument("--archive", type=Path, required=True, help="local download root (archive_source --archive)")
    ap.add_argument("--out", type=Path, required=True, help="working directory for HTML, text and chunks")
    ap.add_argument("--batch-size", type=int, default=25)
    ap.add_argument("--batches", type=int, default=1, help="render batches to run; 0 = until done")
    ap.add_argument("--delay", type=float, default=10.0)
    ap.add_argument("--ia-delay", type=float, default=2.0)
    ap.add_argument("--retry-failed", action="store_true", help="render failed rows again")
    ap.add_argument("--only", type=Path, metavar="FILE", help="render only the URLs listed in FILE")
    ap.add_argument("--triage-jobs", type=Path, metavar="JSONL", help="write triage jobs for non-English rows")
    ap.add_argument("--triage", type=Path, nargs="+", metavar="RESULTS",
                    help="apply JSONL triage results {url, scope: full|summary, en_title, summary}")
    ap.add_argument("--tx-jobs", type=Path, metavar="JSONL", help="write translation chunk jobs, then exit")
    ap.add_argument("--tx-assemble", action="store_true", help="build English HTML from finished chunks")
    ap.add_argument("--stage", type=Path, metavar="JSONL", help="write the Drive upload plan, then exit")
    ap.add_argument("--mark-stored", type=Path, nargs="+", metavar="RESULTS",
                    help='with --stage PLAN: JSONL {"url", "folder" (or "part"), "id"} upload results')
    ap.add_argument("--resweep", type=Path, metavar="LOG",
                    help="re-render the stored --only URLs, adopting clearly better reads; JSONL log of results")
    ap.add_argument("--git", choices=("off", "commit", "push"), default="off")
    ap.add_argument("--trailer", default="")
    args = ap.parse_args(argv)
    index_path = args.manifest_dir / "renders.tsv"
    index, manifest = load_index(index_path), a.load(args.manifest_dir / "manifest.tsv")
    if args.only:
        only = set(args.only.read_text(encoding="utf-8").split())
        manifest = {u: m for u, m in manifest.items() if u in only}
    commit = (lambda msg: a.git_commit([index_path], f"{msg}\n\n{args.trailer}".strip(), push=args.git == "push")
              if args.git != "off" else None)

    if args.triage_jobs:
        jobs = triage_jobs(index, args.out)
        args.triage_jobs.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
        print(f"{len(jobs)} triage jobs -> {args.triage_jobs}")
        return
    if args.triage:
        results = [json.loads(l) for f in args.triage for l in f.read_text(encoding="utf-8").splitlines() if l]
        done = apply_triage(index, args.out, results)
        save_index(index_path, index)
        scopes = Counter(index[u]["scope"] for u in done)
        print(f"triaged {len(done)} sources: {dict(scopes)}")
        return commit(f"Render Arvind Gupta sources: {len(done)} triaged") if done else None
    if args.tx_jobs:
        jobs = tx_jobs(index, args.out)
        args.tx_jobs.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
        print(f"{len(jobs)} chunks, {sum(j['chars'] for j in jobs)} chars -> {args.tx_jobs}")
        return
    if args.tx_assemble:
        done = tx_assemble(index, args.out)
        save_index(index_path, index)
        print(f"translated {len(done)} sources")
        return commit(f"Render Arvind Gupta sources: {len(done)} translated to English") if done else None
    if args.stage and not args.mark_stored:
        plan = upload_plan(index, args.out)
        args.stage.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in plan), encoding="utf-8")
        print(f"staged {len(plan)} HTML files in {args.stage}")
        return
    if args.mark_stored:
        plan = [json.loads(l) for l in args.stage.read_text(encoding="utf-8").splitlines() if l]
        results = {(r["url"], r.get("folder", r.get("part"))): r["id"] for f in args.mark_stored
                   for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()) if r.get("id")}
        stored = mark_stored(index, plan, results, args.out)
        save_index(index_path, index)
        print(f"stored {len(stored)} sources")
        return commit(f"Render Arvind Gupta sources: {len(stored)} stored in Google Drive") if stored else None

    polite = a.Polite({a.HOST: args.delay, a.IA: args.ia_delay})
    n = 0
    if args.resweep:
        if not args.only:
            ap.error("--resweep needs --only")
        left = True
        while left and (args.batches == 0 or n < args.batches):
            n += 1
            left = resweep(manifest, index_path, sorted(manifest), args, polite, args.resweep)
            log = [json.loads(l) for l in args.resweep.read_text(encoding="utf-8").splitlines() if l]
            print(f"re-rendered {len(log)}, adopted {sum(e['adopted'] for e in log)}, {left} left", flush=True)
            commit(f"Re-OCR Arvind Gupta sources: {sum(e['adopted'] for e in log)} of {len(log)} re-read better")
        return
    while (args.batches == 0 or n < args.batches) and todo(manifest, index, args.retry_failed):
        n += 1
        index = render_step(manifest, index_path, args, polite)
        counts = Counter(x["status"].split(":")[0] for x in index.values())
        print(dict(counts), flush=True)
        commit(f"Render Arvind Gupta sources: {counts['rendered']} rendered, {counts['stored']} stored, "
               f"{counts['failed']} failed")


if __name__ == "__main__":
    sys.exit(main())
