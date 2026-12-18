#!/usr/bin/env python3
"""Batched, resumable, polite archive of a website, tracked by a TSV manifest.

The manifest (committed to the repo) holds metadata only: one row per discovered
URL with its status. Downloaded files live outside the repo in --archive and are
optionally copied to an rclone remote, or staged with --stage as <= --part-mb pieces
for Google Drive connector uploads and recorded with --mark-stored. Any session can
continue from the manifest.

Fetchable: the site itself, plus archive.org items (expanded via the metadata API
into their original files) and archive.org file downloads it links to.

Status: pending | fetched (local copy only) | stored (on remote) | indexed
(archive.org item expanded into file rows) | failed:<why> | external
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

HOST = "www.arvindguptatoys.com"
IA = "archive.org"
HOSTS = {"arvindguptatoys.com": HOST, HOST: HOST, "www.archive.org": IA, IA: IA}
IA_SKIP_FORMATS = {"Metadata", "Item Tile", "Archive BitTorrent"}
SEED = f"https://{HOST}/"
FIELDS = ("url", "status", "content_type", "bytes", "sha256", "fetched_at", "title", "found_on", "remote")
UA = "school-ops-archive/1.0 (polite; honours robots.txt crawl-delay)"
LINK_ATTRS = {"a": "href", "link": "href", "img": "src", "iframe": "src", "embed": "src", "source": "src"}


# ---- pure helpers -----------------------------------------------------------

def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def canonical(href, base):
    """Absolute, fragment-free, consistently quoted URL; None if not http(s)."""
    href = (href or "").strip()
    if not href or href.startswith("#"):
        return None
    parts = urlsplit(urljoin(base, href))
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    host = parts.netloc.lower()
    scheme, host = ("https", HOSTS[host]) if host in HOSTS else (parts.scheme, host)
    path = quote(unquote(parts.path) or "/", safe="/:@!$&'()*+,;=~-._")
    return urlunsplit((scheme, host, path, parts.query, ""))


def is_internal(url):
    return urlsplit(url).netloc == HOST


def _ia_path(url):
    parts = urlsplit(url)
    return [s for s in parts.path.split("/") if s] if parts.netloc == IA else []


def ia_item(url):
    """Item id for an archive.org item page (details/<id>/... or download/<id>/), else None."""
    segs = _ia_path(url)
    is_item = segs[:1] == ["details"] or (segs[:1] == ["download"] and len(segs) == 2)
    return unquote(segs[1]) if is_item and len(segs) > 1 else None


def fetchable(url):
    segs = _ia_path(url)
    return is_internal(url) or bool(ia_item(url)) or (segs[:1] == ["download"] and len(segs) > 2)


def order(url):
    return (not is_internal(url), url)


def ia_originals(meta):
    return [f for f in meta.get("files", [])
            if f.get("source") == "original" and f.get("format") not in IA_SKIP_FORMATS]


def ia_files(item, meta):
    """Download URLs (with item title) for an item's original, non-bookkeeping files."""
    title = clean(str(meta.get("metadata", {}).get("title", "")))
    return [(f"https://{IA}/download/{quote(item)}/{quote(f['name'])}", title) for f in ia_originals(meta)]


def local_path(root, url):
    """URL-addressed objects avoid directory/index, query and file/tree aliases."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return Path(root, urlsplit(url).netloc, "_urls", digest[:2], digest)


def legacy_local_path(root, url):
    parts = urlsplit(url)
    segs = [s for s in unquote(parts.path).split("/") if s not in ("", ".", "..")]
    if parts.path.endswith("/") or not segs:
        segs.append("index.html")
    if parts.query:
        segs[-1] += "?" + parts.query.replace("/", "%2F")
    return Path(root, parts.netloc, *segs)


class _LinkParser(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.links, self._open = base, [], None

    def handle_starttag(self, tag, attrs):
        attr = LINK_ATTRS.get(tag)
        url = attr and canonical(dict(attrs).get(attr), self.base)
        if url:
            self.links.append([url, ""])
            self._open = self.links[-1] if tag == "a" else None

    def handle_data(self, data):
        if self._open is not None:
            self._open[1] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self._open = None


def extract_links(html, base):
    p = _LinkParser(base)
    p.feed(html)
    return [(u, clean(t)) for u, t in p.links]


def row(url, **kw):
    return {**dict.fromkeys(FIELDS, ""), "url": url, **kw}


def discover(rows, links, found_on):
    """New manifest with unseen links added (first title / referrer wins)."""
    new = {}
    for url, title in links:
        if url not in rows and url not in new:
            new[url] = row(url, status="pending" if fetchable(url) else "external",
                           title=clean(title), found_on=found_on)
    return {**rows, **new}


def reconcile(rows, root, retry_failed):
    """Requeue lost local-only copies (new container), newly fetchable externals,
    and, optionally, failures."""
    def requeue(r):
        dest = local_path(root, r["url"])
        if r["status"] == "fetched" and not dest.is_file():
            old = legacy_local_path(root, r["url"])
            # A legacy alias may hold another URL's bytes. Migrate only a verified copy.
            if old.is_file() and r["sha256"]:
                with old.open("rb") as src:
                    digest = hashlib.file_digest(src, "sha256").hexdigest()
                if digest == r["sha256"]:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    old.replace(dest)
        lost = r["status"] == "fetched" and not dest.is_file()
        promoted = r["status"] == "external" and fetchable(r["url"])
        failed = retry_failed and r["status"].startswith("failed")
        return {**r, "status": "pending"} if lost or promoted or failed else r
    return {u: requeue(r) for u, r in rows.items()}


def load(path, fields=FIELDS):
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = ({**dict.fromkeys(fields, ""), **dict(zip(fields, l.split("\t")))} for l in lines[1:] if l)
    return {r["url"]: r for r in rows}


def save(path, rows, fields=FIELDS):
    tmp = path.with_suffix(".tmp")
    body = ["\t".join(fields)] + ["\t".join(clean(str(rows[u][f])) for f in fields) for u in sorted(rows)]
    tmp.write_text("\n".join(body) + "\n", encoding="utf-8")
    tmp.replace(path)


def drive_name(url):
    """Readable Drive title: the file name (archive.org: item - path), query kept."""
    parts = urlsplit(url)
    segs = [unquote(seg) for seg in parts.path.split("/") if seg]
    if parts.netloc == IA and segs[:1] == ["download"]:
        name = " - ".join(segs[1:])
    else:
        name = segs[-1] if segs and not parts.path.endswith("/") else "index.html"
    if parts.query:
        name += "?" + unquote(parts.query)
    return name.replace("/", "\u2215")


def keep_stored(disk, rows):
    """`stored` is terminal: a mark written on disk meanwhile beats an in-memory row."""
    return {u: disk[u] if disk.get(u, {}).get("status") == "stored" else r for u, r in rows.items()}


def mark_stored(rows, plan, results):
    """Rows whose every planned part has a Drive id become stored; others unchanged."""
    done = {e["url"]: results[e["url"]] for e in plan if len(results.get(e["url"], ())) == len(e["parts"])}
    return {u: ({**r, "status": "stored", "remote": "gdrive:" + ",".join(done[u])} if u in done else r)
            for u, r in rows.items()}


# ---- effects ----------------------------------------------------------------

def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _stage_one(r, root, stage_dir, part_bytes):
    src, name = local_path(root, r["url"]), drive_name(r["url"])
    size = src.stat().st_size
    if size <= part_bytes:
        parts = [{"path": str(src), "title": name, "sha256": sha256_file(src), "bytes": size,
                  "mime": r["content_type"] or "application/octet-stream"}]
    else:
        n, out = math.ceil(size / part_bytes), Path(stage_dir, src.name)
        out.mkdir(parents=True, exist_ok=True)
        parts = []
        with open(src, "rb") as f:
            for i in range(1, n + 1):
                piece = out / f"part{i}"
                piece.write_bytes(f.read(part_bytes))
                parts.append({"path": str(piece), "title": f"{name}.part{i}of{n}", "sha256": sha256_file(piece),
                              "bytes": piece.stat().st_size, "mime": "application/octet-stream"})
    folder = "arvindguptatoys.com" if is_internal(r["url"]) else urlsplit(r["url"]).netloc
    return {"url": r["url"], "name": name, "folder": folder, "parts": parts}


def stage(rows, root, stage_dir, part_bytes):
    """Upload plan for local-only copies; files over part_bytes are split into stage_dir."""
    return [_stage_one(rows[u], root, stage_dir, part_bytes) for u in sorted(rows, key=order)
            if rows[u]["status"] == "fetched" and local_path(root, u).is_file()]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(url, dest):
    """Stream url to dest; return (row fields, html text or None)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            ctype = resp.headers.get_content_type()
            dest.parent.mkdir(parents=True, exist_ok=True)
            h, part = hashlib.sha256(), dest.with_name(dest.name + ".part")
            with open(part, "wb") as out:
                while chunk := resp.read(1 << 20):
                    h.update(chunk)
                    out.write(chunk)
            part.replace(dest)
            charset = resp.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as e:
        return {"status": f"failed:{e.code}"}, None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {"status": f"failed:{type(e).__name__}"}, None
    fields = {"status": "fetched", "content_type": ctype, "bytes": dest.stat().st_size,
              "sha256": h.hexdigest(), "fetched_at": now()}
    html = dest.read_text(encoding=charset, errors="replace") if ctype == "text/html" else None
    return fields, html


def expand(url, title):
    """Fetch an archive.org item's metadata; return (row fields, file links)."""
    item = ia_item(url)
    req = urllib.request.Request(metadata_url(url), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            meta = json.load(resp)
    except urllib.error.HTTPError as e:
        return {"status": f"failed:{e.code}"}, []
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return {"status": f"failed:{type(e).__name__}"}, []
    if not meta:
        return {"status": "failed:no-item"}, []
    links, info = ia_files(item, meta), meta.get("metadata", {})
    return {"status": "indexed", "content_type": f"ia-item/{info.get('mediatype', '')}",
            "bytes": sum(int(f.get("size") or 0) for f in ia_originals(meta)),
            "fetched_at": now(), "title": title or clean(str(info.get("title", "")))}, links


def metadata_url(url):
    return f"https://{IA}/metadata/{quote(ia_item(url), safe='')}"


def rclone_store(root, remote, urls):
    rels = [str(local_path(root, u).relative_to(root)) for u in urls]
    listing = Path(root, ".batch-files")
    listing.write_text("\n".join(rels) + "\n", encoding="utf-8")
    try:
        ok = subprocess.run(["rclone", "copy", str(root), remote, "--files-from", str(listing)]).returncode == 0
    except OSError as error:
        print(f"warning: rclone unavailable: {error}", file=sys.stderr)
        ok = False
    return set(urls) if ok else set()


def git_commit(paths, message, push):
    subprocess.run(["git", "add", *map(str, paths)], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return
    subprocess.run(["git", "commit", "-q", "-m", message], check=True)
    for wait in (0, 2, 4, 8, 16) if push else ():
        time.sleep(wait)
        if subprocess.run(["git", "push", "-q", "-u", "origin", "HEAD"]).returncode == 0:
            return
    if push:
        print("warning: push failed; commit is local", file=sys.stderr)


class Polite:
    """Per-host robots.txt rules and minimum spacing between requests."""

    def __init__(self, delays):
        self.delays, self.rules, self.last = delays, {}, {}

    def _rules(self, host):
        if host not in self.rules:
            rp = urllib.robotparser.RobotFileParser(f"https://{host}/robots.txt")
            try:
                rp.read()
            except (urllib.error.URLError, OSError):
                rp.parse([])
            self.rules[host] = rp
        return self.rules[host]

    def allowed(self, url):
        return self._rules(urlsplit(url).netloc).can_fetch(UA, url)

    def wait(self, url):
        host = urlsplit(url).netloc
        delay = max(self.delays.get(host, max(self.delays.values())), float(self._rules(host).crawl_delay(UA) or 0))
        time.sleep(max(0.0, self.last.get(host, 0.0) + delay - time.monotonic()))
        self.last[host] = time.monotonic()


def disk_low(root, min_free_gb):
    return shutil.disk_usage(root).free < min_free_gb * 2**30


def run_batch(n, rows, args, polite):
    todo = [u for u in sorted(rows, key=order) if rows[u]["status"] == "pending"][: args.batch_size]
    started, fetched, attempted = now(), [], []
    for i, url in enumerate(todo):
        if disk_low(args.archive, args.min_free_gb):
            print(f"stopping: under {args.min_free_gb} GB free in {args.archive}", flush=True)
            break
        attempted.append(url)
        target = metadata_url(url) if ia_item(url) else url
        if not polite.allowed(target):
            rows = {**rows, url: {**rows[url], "status": "failed:robots"}}
            continue
        polite.wait(target)
        if ia_item(url):
            fields, links = expand(url, rows[url]["title"])
            rows = discover({**rows, url: {**rows[url], **fields}}, links, found_on=url)
        else:
            fields, html = fetch(url, local_path(args.archive, url))
            rows = {**rows, url: {**rows[url], **fields}}
            if html is not None and is_internal(url):
                rows = discover(rows, extract_links(html, url), found_on=url)
        if fields["status"] == "fetched":
            fetched.append(url)
        print(f"[{n}:{i + 1}/{len(todo)}] {fields['status']:<14} {url}", flush=True)
    uploads = [u for u in sorted(rows, key=order)
               if rows[u]["status"] == "fetched" and local_path(args.archive, u).is_file()][:args.batch_size]
    stored = rclone_store(args.archive, args.remote, uploads) if args.remote and uploads else set()
    rows = {u: ({**r, "status": "stored"} if u in stored else r) for u, r in rows.items()}
    if args.prune_stored:
        for u in stored:
            local_path(args.archive, u).unlink(missing_ok=True)
    stats = {"batch": n, "started": started, "ended": now(), "attempted": len(attempted),
             "fetched": len(fetched), "stored": len(stored),
             "failed": sum(rows[u]["status"].startswith("failed") for u in attempted),
             "bytes": sum(int(rows[u]["bytes"] or 0) for u in fetched),
             "pending_after": sum(r["status"] == "pending" for r in rows.values()), "known": len(rows)}
    return rows, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here = Path(__file__).resolve().parent.parent / "resources/sources/arvindguptatoys"
    ap.add_argument("--manifest-dir", type=Path, default=here)
    ap.add_argument("--archive", type=Path, required=True, help="local download root (outside the repo)")
    ap.add_argument("--batch-size", type=int, default=100)
    ap.add_argument("--batches", type=int, default=1, help="0 = until nothing is pending")
    ap.add_argument("--delay", type=float, default=10.0, help="minimum seconds between site requests")
    ap.add_argument("--ia-delay", type=float, default=2.0, help="minimum seconds between archive.org requests")
    ap.add_argument("--min-free-gb", type=float, default=5.0, help="stop when the archive disk has less free")
    ap.add_argument("--remote", help="rclone destination, e.g. gdrive:ArvindGupta-archive")
    ap.add_argument("--prune-stored", action="store_true", help="delete local copies once on the remote")
    ap.add_argument("--retry-failed", action="store_true")
    ap.add_argument("--stage", type=Path, metavar="DIR",
                    help="write DIR/plan.jsonl (splitting large files into DIR) for connector uploads, then exit")
    ap.add_argument("--part-mb", type=float, default=7.0,
                    help="largest upload piece for --stage, in MiB (connector carries ~7.5 MB per call)")
    ap.add_argument("--mark-stored", type=Path, nargs="+", metavar="RESULTS",
                    help='with --stage DIR: JSONL {"url", "ids"} results; record stored rows and free their disk')
    ap.add_argument("--git", choices=("off", "commit", "push"), default="off",
                    help="commit (and push) manifest + log after every batch")
    ap.add_argument("--trailer", default="", help="extra lines appended to commit messages")
    args = ap.parse_args(argv)
    if args.batch_size < 1:
        ap.error("--batch-size must be at least 1")
    if args.batches < 0:
        ap.error("--batches must be zero or positive")
    if args.prune_stored and not args.remote:
        ap.error("--prune-stored requires --remote")
    if args.mark_stored and not args.stage:
        ap.error("--mark-stored requires --stage DIR (its plan.jsonl)")

    manifest, log = args.manifest_dir / "manifest.tsv", args.manifest_dir / "batches.tsv"
    if args.stage:
        return drive_handoff(args, manifest)
    args.manifest_dir.mkdir(parents=True, exist_ok=True)
    args.archive.mkdir(parents=True, exist_ok=True)
    rows = reconcile(load(manifest), args.archive, args.retry_failed) or {SEED: row(SEED, status="pending")}
    polite = Polite({HOST: args.delay, IA: args.ia_delay})
    n0 = 0
    if log.exists():
        with log.open(encoding="utf-8") as history:
            n0 = sum(1 for _ in history) - 1
    n = n0
    while args.batches == 0 or n - n0 < args.batches:
        if not any(r["status"] == "pending" or
                   (args.remote and r["status"] == "fetched") for r in rows.values()):
            print("nothing pending")
            break
        n += 1
        rows, stats = run_batch(n, rows, args, polite)
        rows = keep_stored(load(manifest), rows)
        save(manifest, rows)
        if not log.exists():
            log.write_text("\t".join(stats) + "\n", encoding="utf-8")
        with log.open("a", encoding="utf-8") as f:
            f.write("\t".join(map(str, stats.values())) + "\n")
        print(stats, flush=True)
        if args.git != "off":
            msg = (f"Archive Arvind Gupta sources batch {n}: {stats['fetched']} fetched, "
                   f"{stats['failed']} failed, {stats['pending_after']} pending\n\n{args.trailer}").strip()
            git_commit([manifest, log], msg, push=args.git == "push")
        if disk_low(args.archive, args.min_free_gb):
            break
        if not stats["attempted"] and not stats["stored"]:
            print("stopping: no progress; local-only copies retained for a later upload retry")
            break


def drive_handoff(args, manifest):
    rows, plan_file = load(manifest), args.stage / "plan.jsonl"
    if not args.mark_stored:
        plan = stage(rows, args.archive, args.stage, int(args.part_mb * 2**20))
        args.stage.mkdir(parents=True, exist_ok=True)
        plan_file.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in plan), encoding="utf-8")
        print(f"staged {len(plan)} files as {sum(len(e['parts']) for e in plan)} uploads in {plan_file}")
        return
    plan = [json.loads(l) for l in plan_file.read_text(encoding="utf-8").splitlines() if l]
    results = {r["url"]: r["ids"] for f in args.mark_stored
               for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()) if r.get("ids")}
    updated = mark_stored(rows, plan, results)
    stored = [e for e in plan if updated[e["url"]]["status"] == "stored" and rows[e["url"]]["status"] != "stored"]
    for e in stored:
        local_path(args.archive, e["url"]).unlink(missing_ok=True)
        for p in e["parts"]:
            Path(p["path"]).unlink(missing_ok=True)
    save(manifest, updated)
    print(f"stored {len(stored)} of {len(plan)} planned files")
    if args.git != "off" and stored:
        msg = f"Archive Arvind Gupta sources: {len(stored)} files stored in Google Drive\n\n{args.trailer}".strip()
        git_commit([manifest], msg, push=args.git == "push")


if __name__ == "__main__":
    main()
