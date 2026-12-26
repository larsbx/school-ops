import json
import shutil
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import render_source as r

URL = "https://www.arvindguptatoys.com/arvindgupta/14rats-hindi.pdf"
EN = ("The children made a pinhole camera from an old box. They looked through it "
      "and saw the world upside down, and then they drew what they saw on paper.")
HI = "बच्चों ने एक पुराने डिब्बे से कैमरा बनाया है और उसमें से दुनिया को उल्टा देखा।"
MR = "मुलांनी एका जुन्या खोक्यापासून कॅमेरा बनवला आहे आणि त्यातून जग उलटे पाहिले."
KRUTIDEV = "cPpksa us ,d iqjkus fMCcs ls dSejk cuk;k vkSj mlesa ls nqfu;k dks mYVk ns[kkA " * 8


class Script(unittest.TestCase):
    def test_dominant_script(self):
        self.assertEqual(r.dominant_script(EN), "Latin")
        self.assertEqual(r.dominant_script(HI), "Devanagari")
        self.assertEqual(r.dominant_script("తెలుగు పుస్తకం"), "Telugu")
        self.assertEqual(r.dominant_script("اردو کتاب"), "Arabic")
        self.assertIsNone(r.dominant_script("12 + 34 = 46 ..."))


class Language(unittest.TestCase):
    def test_latin_is_english(self):
        self.assertEqual(r.detect_lang(EN), "en")

    def test_devanagari_splits_hindi_and_marathi(self):
        self.assertEqual(r.detect_lang(HI), "hi")
        self.assertEqual(r.detect_lang(MR), "mr")

    def test_unknown_without_letters(self):
        self.assertEqual(r.detect_lang("1 2 3"), "und")

    def test_url_hint(self):
        self.assertEqual(r.url_lang(URL), "hi")
        self.assertEqual(r.url_lang("https://x/Dr-V-Marathi.pdf"), "mr")
        self.assertIsNone(r.url_lang("https://x/gunniwolf.pdf"))
        self.assertEqual(r.url_lang("https://x/10.sindhi-jolly-family.pdf"), "sd")  # Arabic script, not Urdu
        self.assertEqual(r.url_lang("https://x/16.%20NBTM-g-tottochan.pdf"), "gu")  # NBT series language letter
        self.assertEqual(r.url_lang("https://x/2.%20nbtm-h-bori-pul.pdf"), "hi")
        self.assertEqual(r.url_lang("https://x/nbt-e-kites.pdf"), "en")
        self.assertEqual(r.tess_langs("sd"), "snd+eng")
        self.assertTrue(set(r.TESS) <= set(r.NAMES))

    def test_url_hint_refines_detection_within_a_script(self):
        self.assertEqual(r.settle_lang("sd", "ur"), "sd")  # both Arabic script
        self.assertEqual(r.settle_lang("mr", "hi"), "mr")  # both Devanagari
        self.assertEqual(r.settle_lang("hi", "en"), "en")  # an English edition of a Hindi-named book
        self.assertEqual(r.settle_lang(None, "ta"), "ta")
        self.assertEqual(r.settle_lang("te", "und"), "te")
        self.assertTrue(set(r.TESS) <= set(r.LANG_SCRIPT))

    def test_bilingual_text_keeps_the_hinted_language(self):
        """A Hindi edition printed with its English original (e.g. pinghindi.pdf) is Hindi, though most
        letters are Latin; an English edition with only a Hindi title stays English."""
        english = "The story of Ping, a little duck on the wise eyed boat on the Yangtze river. " * 7
        hindi = "पिंग की कहानी यांग्त्सी नदी पर एक नाव में रहने वाली बत्तख की है। "
        self.assertEqual(r.text_lang("hi", english + hindi * 4), "hi")
        self.assertEqual(r.text_lang("hi", english + "पिंग"), "en")
        self.assertEqual(r.text_lang(None, english + hindi * 4), "en")
        self.assertEqual(r.text_lang("mr", hindi), "mr")


class NeedsOcr(unittest.TestCase):
    def test_empty_or_sparse_page(self):
        self.assertTrue(r.needs_ocr("", None))
        self.assertTrue(r.needs_ocr("  12  ", None))

    def test_good_text_layer(self):
        self.assertFalse(r.needs_ocr(EN, None))
        self.assertFalse(r.needs_ocr(HI * 3, "hi"))

    def test_legacy_font_garble(self):
        """Indic PDFs in legacy fonts (Kruti Dev etc.) extract as Latin gibberish."""
        self.assertTrue(r.needs_ocr(KRUTIDEV, None))
        self.assertTrue(r.needs_ocr(EN * 3, "hi"))  # Latin text where the URL promises Hindi

    def test_broken_unicode_mapping(self):
        """Indic text layers with a bad ToUnicode map: CJK/private-use junk, detached vowel signs."""
        self.assertTrue(r.needs_ocr("हे ऐकू न चोराने 䊔᠀यां नी आपले \uff00\x00या " * 8, "mr"))
        self.assertTrue(r.needs_ocr("डॉ वी. यां चा दन म ठरले ला होता सं पण जगात ने े ाला " * 8, "mr"))


class TessLangs(unittest.TestCase):
    def test_models(self):
        self.assertEqual(r.tess_langs("mr"), "mar+eng")
        self.assertEqual(r.tess_langs("en"), "eng+hin")  # bilingual Hindi-English books
        self.assertEqual(r.tess_langs("und"), "eng+hin")

    def test_bilingual_books_read_with_both_models(self):
        self.assertEqual(r.tess_langs(["en", "pa"]), "eng+pan")
        self.assertEqual(r.tess_langs(["te", "en"]), "tel+eng")
        self.assertEqual(r.tess_langs(["en"]), "eng+hin")
        self.assertEqual(r.tess_langs(["mr"]), "mar+eng")


class ModelTrial(unittest.TestCase):
    HEAD = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"

    def test_counts_letters_of_confident_words(self):
        tsv = self.HEAD + "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90\tlonger\n5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t30\tab\n" \
              "5\t1\t1\t1\t1\t3\t0\t0\t1\t1\t-1\t\n5\t1\t1\t1\t1\t4\t0\t0\t1\t1\t75\t7-a!\n"
        self.assertEqual(r.tsv_letters(tsv), 6 + 1)
        self.assertEqual(r.tsv_letters(self.HEAD), 0)

    def test_best_model_maps_to_language(self):
        self.assertEqual(r.best_lang({"hin": 1395, "guj": 4398, "eng": 915}), "gu")
        self.assertEqual(r.best_lang({"eng": 880, "hin": 600}), "en")
        self.assertEqual(r.best_lang({}), "und")

    def test_strong_runner_up_joins_for_bilingual_books(self):
        """Little Science in English and Punjabi: English reads most, Punjabi a large share."""
        self.assertEqual(r.best_langs({"eng": 6305, "pan": 3549, "hin": 1158}), ["en", "pa"])
        self.assertEqual(r.best_langs({"eng": 6000, "hin": 1200}), ["en"])
        self.assertEqual(r.best_langs({"eng": 150, "pan": 90}), ["en"])  # runner-up below TRIAL_MIN
        self.assertEqual(r.best_langs({"eng": 13}), ["und"])

    def test_too_little_text_is_undetermined(self):
        """Picture books: a few stray letters on the sample pages decide nothing."""
        self.assertEqual(r.best_lang({"eng": 13, "guj": 12, "hin": 2}), "und")
        self.assertEqual(r.best_lang({"hin": r.TRIAL_MIN, "eng": 0}), "hi")

    def test_trial_pages_come_in_adjacent_pairs(self):
        """Books alternating text and picture pages: evenly spaced odd pages would all be pictures."""
        self.assertEqual(r.trial_pages(list(range(1, 73))), [15, 16, 29, 30, 44, 45, 58, 59])
        self.assertEqual(r.trial_pages([3, 9, 10]), [3, 9, 10])


class OcrLang(unittest.TestCase):
    """The language whose models OCR a book's scanned pages."""
    def trial(self, result):
        calls = []
        return calls, (lambda: calls.append(1) or result)

    def test_url_hint_wins_without_a_trial(self):
        calls, trial = self.trial("pa")
        self.assertEqual(r.ocr_lang("te", "Paper folding", [3, 4], trial), ["te"])
        self.assertEqual(calls, [])

    def test_scanned_pages_are_tried_even_beside_an_english_text_layer(self):
        """A Punjabi book with an English foreword in its text layer: OCR its scans as Punjabi."""
        calls, trial = self.trial(["pa"])
        self.assertEqual(r.ocr_lang(None, "Geometry by paper folding was written by", [3, 4], trial), ["pa"])
        self.assertEqual(calls, [1])

    def test_undetermined_trial_falls_back_to_the_text_layer(self):
        """Picture pages decide nothing: keep the language the text layer shows."""
        self.assertEqual(r.ocr_lang(None, "the boy and the kite", [5], self.trial(["und"])[1]), ["en"])
        self.assertEqual(r.ocr_lang(None, "", [5], self.trial(["und"])[1]), ["und"])

    def test_no_scanned_pages_uses_the_text_layer(self):
        calls, trial = self.trial("pa")
        self.assertEqual(r.ocr_lang(None, "the boy and the kite", [], trial), ["en"])
        self.assertEqual(r.ocr_lang(None, "", [], trial), ["und"])
        self.assertEqual(calls, [])


class OcrTsv(unittest.TestCase):
    HEAD = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"

    @staticmethod
    def row(b, p, l, conf, word):
        return f"5\t1\t{b}\t{p}\t{l}\t1\t0\t0\t1\t1\t{conf}\t{word}\n"

    def test_keeps_confident_words_by_line_and_paragraph(self):
        tsv = self.HEAD + "".join([self.row(1, 1, 1, 91, "The"), self.row(1, 1, 1, 12, "~@#"),
                                   self.row(1, 1, 1, 88, "rats"), self.row(1, 1, 2, 90, "ran."),
                                   self.row(2, 1, 1, 95, "Next"), self.row(2, 1, 1, 93, "page.")])
        self.assertEqual(r.tsv_text(tsv), "The rats\nran.\n\nNext page.")

    def test_drops_lines_without_letters(self):
        tsv = self.HEAD + self.row(1, 1, 1, 70, "|") + self.row(1, 1, 2, 70, "=") + self.row(1, 1, 3, 80, "ok")
        self.assertEqual(r.tsv_text(tsv), "ok")


class Paragraphs(unittest.TestCase):
    def test_joins_wrapped_lines_and_hyphens(self):
        text = "The chil-\ndren made\na camera.\n\nThen they\nlooked.\n"
        self.assertEqual(r.paragraphs(text), ["The children made a camera.", "Then they looked."])

    def test_drops_blank_and_number_only(self):
        self.assertEqual(r.paragraphs("\n\n 12 \n\nText.\n"), ["Text."])


class Html(unittest.TestCase):
    META = {"url": URL, "sha256": "ab" * 32, "title": "14 rats"}

    def test_uniform_template(self):
        doc = r.render_html(self.META, [(1, ["a < b"]), (2, ["second"])], "hi")
        self.assertIn('<html lang="hi">', doc)
        self.assertIn("<title>14 rats</title>", doc)
        self.assertIn('<section class="page" id="p1" data-page="1">', doc)
        self.assertIn("<p>a &lt; b</p>", doc)
        self.assertIn(URL, doc)
        self.assertIn("ab" * 32, doc)

    def test_translation_note(self):
        doc = r.render_html(self.META, [(1, ["x"])], "en", translated_from="hi")
        self.assertIn('<html lang="en">', doc)
        self.assertIn("Translated from Hindi", doc)

    def test_summary_page_says_it_is_not_a_translation(self):
        doc = r.render_html(self.META, [], "en", summary=("Fourteen <rats>", "A counting story.", "hi"))
        self.assertIn("English summary of the Hindi original", doc)
        self.assertIn("not a translation", doc)
        self.assertIn("<h2>Fourteen &lt;rats&gt;</h2>", doc)
        self.assertIn("<p>A counting story.</p>", doc)
        self.assertNotIn('class="page"', doc)


class Chunks(unittest.TestCase):
    def test_groups_pages_under_limit(self):
        pages = [(1, ["a" * 40]), (2, ["b" * 40]), (3, ["c" * 40])]
        self.assertEqual([[n for n, _ in c] for c in r.chunks(pages, 90)], [[1, 2], [3]])

    def test_oversized_page_is_its_own_chunk(self):
        self.assertEqual(len(r.chunks([(1, ["x" * 500]), (2, ["y"])], 90)), 2)

    def test_marker_round_trip(self):
        pages = [(3, ["One.", "Two."]), (4, ["Three."])]
        self.assertEqual(r.parse_marked(r.marked(pages)), pages)


    def test_translation_must_keep_its_source_pages(self):
        src = r.marked([(3, ["Ek."]), (4, ["Do."])])
        self.assertTrue(r.same_pages(src, "=== page 3 ===\n\nOne.\n\n=== page 4 ===\n\nTwo.\n"))
        self.assertTrue(r.same_pages(src, "=== page 3 ===\n\nOne.\n\n=== page 4 ===\n\n"))  # empty page kept
        self.assertFalse(r.same_pages(src, "=== page 3 ===\n\nOne. Two.\n"))                 # page dropped
        self.assertFalse(r.same_pages(src, src + "\n=== page 5 ===\n\nThree.\n"))         # another chunk's page


class Plan(unittest.TestCase):
    def test_kind(self):
        self.assertEqual(r.kind("application/pdf", "x.pdf"), "pdf")
        self.assertEqual(r.kind("application/msword", "x.doc"), "office")
        self.assertEqual(r.kind("text/html", "x.htm"), "html")
        self.assertEqual(r.kind("image/jpeg", "x.jpg"), None)

    def test_todo_skips_done_and_unrenderable(self):
        manifest = {u: {"url": u, "status": "stored", "content_type": t, "sha256": "s"}
                    for u, t in (("a.pdf", "application/pdf"), ("b.jpg", "image/jpeg"),
                                 ("c.pdf", "application/pdf"), ("d.pdf", "application/pdf"))}
        manifest["d.pdf"]["status"] = "pending"
        index = {"a.pdf": {"url": "a.pdf", "status": "stored"}}
        self.assertEqual(r.todo(manifest, index), ["c.pdf"])

    def test_todo_skips_failed_unless_retrying(self):
        manifest = {u: {"url": u, "status": "stored", "content_type": "application/pdf", "sha256": "s"}
                    for u in ("a.pdf", "b.pdf")}
        index = {"a.pdf": {"url": "a.pdf", "status": "failed:pdfinfo"}}
        self.assertEqual(r.todo(manifest, index), ["b.pdf"])
        self.assertEqual(r.todo(manifest, index, retry_failed=True), ["a.pdf", "b.pdf"])

    def test_upload_waits_for_triage_and_translation(self):
        row = lambda u, lang, st, scope="": {**dict.fromkeys(r.FIELDS, ""), "url": u, "lang": lang, "status": st,
                                             "scope": scope}
        index = {u: row(u, *rest) for u, *rest in (("en.pdf", "en", "rendered"), ("hi.pdf", "hi", "rendered"),
                                                   ("gu.pdf", "gu", "rendered", "full"),
                                                   ("mr.pdf", "mr", "translated"), ("x.pdf", "en", "stored"))}
        with tempfile.TemporaryDirectory() as d:
            Path(d, "html").mkdir()
            for u in index:
                Path(d, "html", r.doc_id(u) + ".html").write_text("<p>x</p>")
            Path(d, "html", r.doc_id("mr.pdf") + ".en.html").write_text("<p>x</p>")
            plan = r.upload_plan(index, d)
        self.assertEqual(sorted((e["url"], e["folder"]) for e in plan),
                         [("en.pdf", "html"), ("mr.pdf", "html"), ("mr.pdf", "html-en")])


class Triage(unittest.TestCase):
    row = staticmethod(lambda lang="hi", scope="", status="rendered": {
        **dict.fromkeys(r.FIELDS, ""), "url": URL, "lang": lang, "status": status, "scope": scope})

    def test_only_triaged_full_books_are_translated(self):
        self.assertTrue(r.needs_triage(self.row()))
        self.assertFalse(r.needs_triage(self.row(lang="en")))
        self.assertFalse(r.needs_triage(self.row(scope="summary")))
        self.assertFalse(r.needs_translation(self.row()))
        self.assertTrue(r.needs_translation(self.row(scope="full")))
        self.assertFalse(r.needs_translation(self.row(scope="summary")))

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.out = Path(self.dir.name)
        for sub in ("html", "text"):
            (self.out / sub).mkdir()
        doc = {"meta": {"url": URL, "sha256": "ab" * 32, "title": "14 rats"}, "pages": [[1, [HI]], [2, [HI]]]}
        (self.out / "text" / (r.doc_id(URL) + ".json")).write_text(r.json.dumps(doc), encoding="utf-8")

    def tearDown(self):
        self.dir.cleanup()

    def test_job_carries_a_sample_of_the_opening_pages(self):
        [job] = r.triage_jobs({URL: self.row()}, self.out)
        self.assertEqual((job["url"], job["lang"], job["title"]), (URL, "Hindi", "14 rats"))
        self.assertEqual(Path(job["sample"]).read_text(encoding="utf-8"), r.marked([(1, [HI]), (2, [HI])]))
        self.assertEqual(r.triage_jobs({URL: self.row(scope="full")}, self.out), [])

    def test_summary_scope_gets_an_english_summary_page(self):
        index = {URL: self.row()}
        ok = r.apply_triage(index, self.out, [{"url": URL, "scope": "summary", "en_title": "Fourteen rats",
                                               "summary": "A counting\tstory\nabout rats."}])
        self.assertEqual(ok, [URL])
        x = index[URL]
        self.assertEqual((x["status"], x["scope"], x["en_title"], x["summary"]),
                         ("translated", "summary", "Fourteen rats", "A counting story about rats."))
        self.assertIn("English summary of the Hindi original",
                      (self.out / "html" / (r.doc_id(URL) + ".en.html")).read_text(encoding="utf-8"))

    def test_full_scope_waits_for_translation(self):
        index = {URL: self.row()}
        r.apply_triage(index, self.out, [{"url": URL, "scope": "full", "en_title": "Fourteen rats",
                                          "summary": "Making toys from waste."}])
        self.assertEqual((index[URL]["status"], index[URL]["scope"]), ("rendered", "full"))
        self.assertTrue(r.needs_translation(index[URL]))

    def test_rejects_bad_or_stale_results(self):
        bad = [{"url": URL, "scope": "maybe", "en_title": "T", "summary": "S"},
               {"url": URL, "scope": "summary", "en_title": "", "summary": "S"},
               {"url": URL, "scope": "summary", "en_title": "T", "summary": "x" * (r.SUMMARY_MAX + 1)},
               {"url": "other.pdf", "scope": "full", "en_title": "T", "summary": "S"}]
        index = {URL: self.row()}
        self.assertEqual(r.apply_triage(index, self.out, bad), [])
        self.assertEqual(index[URL]["scope"], "")
        index = {URL: self.row(scope="full")}  # already triaged
        self.assertEqual(r.apply_triage(index, self.out, [{"url": URL, "scope": "summary", "en_title": "T",
                                                           "summary": "S"}]), [])


class Files(unittest.TestCase):
    def test_extract_txt_pages_from_form_feeds(self):
        self.assertEqual(r.split_pages("one\fTwo words\f"), ["one", "Two words"])

    def test_index_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "renders.tsv")
            rows = {URL: {**dict.fromkeys(r.FIELDS, ""), "url": URL, "status": "rendered", "lang": "hi"}}
            r.save_index(p, rows)
            self.assertEqual(r.load_index(p), rows)

    def test_save_keeps_rows_advanced_by_a_concurrent_process(self):
        row = lambda u, st: {**dict.fromkeys(r.FIELDS, ""), "url": u, "status": st}
        other = URL + "?2"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "renders.tsv")
            r.save_index(p, {URL: row(URL, "stored"), other: row(other, "rendered")})
            r.save_index(p, {URL: row(URL, "rendered"), "new": row("new", "rendered")})  # stale in-memory copy
            self.assertEqual({u: x["status"] for u, x in r.load_index(p).items()},
                             {URL: "stored", other: "rendered", "new": "rendered"})


class RenderStep(unittest.TestCase):
    def test_renderer_saves_only_its_batch_and_keeps_rows_changed_meanwhile(self):
        """A same-status edit made on disk during a batch (e.g. a replaced Drive id) must survive."""
        row = lambda u, **kw: {**dict.fromkeys(r.FIELDS, ""), "url": u, **kw}
        other, new = URL + "?2", URL + "?3"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "renders.tsv")
            r.save_index(p, {other: row(other, status="stored", en_html="gdrive:old")})
            def fake_render(m, root, out, polite):
                disk = r.load_index(p)
                r.save_index(p, {other: {**disk[other], "en_html": "gdrive:new"}})
                return {"status": "rendered", "lang": "en"}
            manifest = {new: {"url": new, "status": "stored", "content_type": "application/pdf"}}
            args = type("A", (), {"batch_size": 5, "retry_failed": False, "archive": Path(d), "out": Path(d)})
            with mock.patch.object(r, "render_one", fake_render):
                index = r.render_step(manifest, p, args, None)
            self.assertEqual(r.load_index(p)[other]["en_html"], "gdrive:new")
            self.assertEqual(index[other]["en_html"], "gdrive:new")
            self.assertEqual(index[new]["status"], "rendered")


class Resweep(unittest.TestCase):
    """Re-OCR of stored rows: adopt only a clearly better read, and log the Drive files it replaces."""
    BASE = "https://www.arvindguptatoys.com/arvindgupta/"

    def run_sweep(self, rows, renders):
        with tempfile.TemporaryDirectory() as d:
            p, log = Path(d, "renders.tsv"), Path(d, "sweep.jsonl")
            r.save_index(p, {u: {**dict.fromkeys(r.FIELDS, ""), "url": u, **x} for u, x in rows.items()})

            def fake_render(m, root, out, polite):
                did = r.doc_id(m["url"])
                for sub, name in (("html", did + ".html"), ("text", did + ".json")):
                    Path(out, sub).mkdir(parents=True, exist_ok=True)
                    Path(out, sub, name).write_text(json.dumps({"meta": {"url": m["url"], "title": "T", "sha256": "s"}}))
                return {"status": "rendered", **renders[m["url"]]}
            manifest = {u: {"url": u, "status": "stored", "content_type": "application/pdf"} for u in rows}
            args = type("A", (), {"batch_size": 10, "archive": Path(d), "out": Path(d)})
            with mock.patch.object(r, "render_one", fake_render):
                r.resweep(manifest, p, sorted(rows), args, None, log)
                r.resweep(manifest, p, sorted(rows), args, None, log)  # resumable: nothing left to do
            entries = [json.loads(l) for l in log.read_text().splitlines()]
            return r.load_index(p), entries, {f.name for f in Path(d, "html").glob("*")}

    def test_worse_or_equal_read_keeps_the_stored_row(self):
        u = self.BASE + "picture.pdf"
        index, log, html = self.run_sweep({u: {"lang": "en", "chars": "100", "status": "stored", "html": "gdrive:A"}},
                                          {u: {"lang": "en", "chars": 110}})
        self.assertEqual(index[u]["status"], "stored")
        self.assertEqual(index[u]["html"], "gdrive:A")
        self.assertEqual([(e["url"], e["adopted"]) for e in log], [(u, False)])
        self.assertEqual(html, set())  # the discarded render is removed

    def test_no_text_or_an_undetermined_language_is_never_better(self):
        a, b = self.BASE + "empty.pdf", self.BASE + "sakal.pdf"
        index, log, _ = self.run_sweep({a: {"lang": "en", "chars": "0", "status": "stored", "html": "gdrive:A"},
                                        b: {"lang": "en", "chars": "164", "status": "stored", "html": "gdrive:B"}},
                                       {a: {"lang": "en", "chars": 0}, b: {"lang": "und", "chars": 0}})
        self.assertEqual({index[a]["status"], index[b]["status"]}, {"stored"})
        self.assertEqual([e["adopted"] for e in log], [False, False])

    def test_language_change_is_adopted_and_needs_triage(self):
        u = self.BASE + "telugu-tota.pdf"
        index, log, _ = self.run_sweep({u: {"lang": "en", "chars": "555", "status": "stored", "html": "gdrive:A"}},
                                       {u: {"lang": "te", "chars": 8769}})
        self.assertEqual((index[u]["status"], index[u]["lang"], index[u]["html"]), ("rendered", "te", ""))
        self.assertTrue(r.needs_triage(index[u]))
        self.assertEqual(log[0]["replaced"], ["A"])

    def test_relabelled_language_with_the_same_text_is_adopted(self):
        u = self.BASE + "chuskithindi.pdf"
        index, _, _ = self.run_sweep({u: {"lang": "en", "chars": "17817", "status": "stored", "html": "gdrive:A"}},
                                     {u: {"lang": "hi", "chars": 17817}})
        self.assertEqual((index[u]["status"], index[u]["lang"]), ("rendered", "hi"))

    def test_more_text_keeps_a_summary_and_rewrites_its_page(self):
        u = self.BASE + "h-book.pdf"
        index, log, html = self.run_sweep(
            {u: {"lang": "hi", "chars": "1000", "status": "stored", "scope": "summary", "en_title": "Book",
                 "summary": "About it.", "html": "gdrive:A", "en_html": "gdrive:B"}},
            {u: {"lang": "hi", "chars": 5000}})
        self.assertEqual((index[u]["status"], index[u]["scope"], index[u]["en_html"]), ("translated", "summary", ""))
        self.assertIn(r.doc_id(u) + ".en.html", html)
        self.assertEqual(sorted(log[0]["replaced"]), ["A", "B"])

    def test_more_text_in_a_translated_book_is_translated_again(self):
        u = self.BASE + "h-full.pdf"
        index, _, _ = self.run_sweep(
            {u: {"lang": "hi", "chars": "1000", "status": "stored", "scope": "full", "en_title": "Book",
                 "summary": "S", "html": "gdrive:A", "en_html": "gdrive:B"}},
            {u: {"lang": "hi", "chars": 2000}})
        self.assertEqual((index[u]["status"], index[u]["scope"]), ("rendered", "full"))
        self.assertTrue(r.needs_translation(index[u]))


class Merge(unittest.TestCase):
    def test_further_status_wins_and_ties_go_to_memory(self):
        disk = {"a": {"status": "stored"}, "b": {"status": "rendered", "lang": "hi"}, "c": {"status": "translated"}}
        mem = {"a": {"status": "translated"}, "b": {"status": "rendered", "lang": "mr"}, "d": {"status": "failed:x"}}
        self.assertEqual(r.merge_index(disk, mem), {"a": {"status": "stored"}, "b": {"status": "rendered", "lang": "mr"},
                                                    "c": {"status": "translated"}, "d": {"status": "failed:x"}})

    def test_tie_keeps_fields_only_disk_has(self):
        """A stale renderer copy must not erase a triage scope written meanwhile."""
        disk = {"a": {"status": "rendered", "lang": "hi", "scope": "full"}}
        mem = {"a": {"status": "rendered", "lang": "hi", "scope": ""}}
        self.assertEqual(r.merge_index(disk, mem)["a"]["scope"], "full")


def tiny_pdf(text, tree_last=False):
    """A one-page PDF whose text layer holds `text`, with a correct xref table; tree_last writes the
    page tree and catalog after the page, as many PDF writers do."""
    stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
    page = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
            b" /Resources << /Font << /F1 5 0 R >> >> >>")
    content = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    pages, catalog = b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>", b"<< /Type /Catalog /Pages 2 0 R >>"
    order = [(3, page), (4, content), (5, font), (2, pages), (1, catalog)] if tree_last else \
        [(1, catalog), (2, pages), (3, page), (4, content), (5, font)]
    return pdf_bytes(order)


def pdf_bytes(order):
    out, offsets = bytearray(b"%PDF-1.4\n"), {}
    for n, o in order:
        offsets[n] = len(out)
        out += b"%d 0 obj\n" % n + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(order) + 1)
    out += b"".join(b"%010d 00000 n \n" % offsets[n] for n in sorted(offsets))
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(order) + 1, xref)
    return bytes(out)


@unittest.skipUnless(all(map(shutil.which, ("pdfinfo", "pdftotext", "mutool"))), "poppler and mupdf needed")
class DamagedPdf(unittest.TestCase):
    def test_pdf_cut_off_before_its_trailer_is_repaired_and_read(self):
        """Some site PDFs end before their xref/trailer; poppler refuses them, mupdf can rebuild them."""
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d, "cut.pdf")
            whole = tiny_pdf("Hello repaired world")
            pdf.write_bytes(whole[:whole.index(b"xref")])
            pages, _, _ = r.extract_pdf(pdf, "en")
            self.assertEqual(len(pages), 1)
            self.assertIn("Hello repaired world", pages[0][1])
            self.assertEqual(pdf.read_bytes(), whole[:whole.index(b"xref")])  # the source is left as it was

    def test_pdf_cut_off_inside_its_page_tree_gets_a_new_tree(self):
        """Cut mid-object before the page tree and catalog: mupdf alone finds no pages; rebuilding the
        tree from the surviving page objects recovers them."""
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d, "cut.pdf")
            whole = tiny_pdf("Salvaged page text", tree_last=True)
            pdf.write_bytes(whole[:whole.index(b"2 0 obj") + 20])
            pages, _, _ = r.extract_pdf(pdf, "en")
            self.assertEqual(len(pages), 1)
            self.assertIn("Salvaged page text", pages[0][1])

    def test_page_tree_salvage_keeps_complete_page_objects_only(self):
        cut = tiny_pdf("x", tree_last=True)
        cut = cut[:cut.index(b"2 0 obj") + 20]
        fixed, count = r.salvage_pdf(cut)
        self.assertEqual(count, 1)
        self.assertIn(b"/Type /Pages /Kids [3 0 R] /Count 1", fixed)
        self.assertTrue(fixed.rstrip().endswith(b"%%EOF"))

    def test_pdf_without_any_complete_page_stays_failed(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d, "stub.pdf")
            whole = tiny_pdf("x", tree_last=True)
            pdf.write_bytes(whole[:whole.index(b"3 0 obj") + 30])
            with self.assertRaisesRegex(RuntimeError, "unrepairable"):
                r.extract_pdf(pdf, "en")

    def test_ocr_lets_tesseract_turn_rotated_pages(self):
        """Some scans are rotated 90 or 180 degrees; page segmentation mode 1 detects and corrects the
        orientation, mode 3 (the default) reads them as junk."""
        with mock.patch.object(r, "run") as run:
            run.return_value.stdout = b""
            r.tess_tsv(Path("p.png"), "tel+eng")
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[cmd.index("--psm") + 1], "1")

    def test_intact_pdf_is_read_directly(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d, "ok.pdf")
            pdf.write_bytes(tiny_pdf("Plain text page"))
            with mock.patch.object(r, "repair_pdf", side_effect=AssertionError("no repair needed")):
                pages, _, _ = r.extract_pdf(pdf, "en")
            self.assertIn("Plain text page", pages[0][1])


if __name__ == "__main__":
    unittest.main()
