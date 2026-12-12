import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))

import bdb_aquifer_source as bdb  # noqa: E402
import fetch_bdb_aquifer_sources as fetcher  # noqa: E402

# Synthetic fixtures copy the shapes of Aquifer's articles and raw.html's
# entry starts; the words are made up. The pinned tests at the end read the
# real pinned files and are skipped when they have not been fetched.

STYLE = "<style> body { margin: 0; } </style> "
STR = '<abbr>[Str<span class="strongs-number">{}</span>]</abbr> '


def article(content_id, html, title="x"):
    return {"content_id": content_id, "reference_id": content_id, "version": "1.0.4", "title": title,
            "media_type": "Text", "index_reference": title, "language": "eng", "review_level": "None",
            "content": STYLE + html, "associations": {"passage": [], "resource": [], "acai": []}}


def entry_p(body, strongs=None):
    return '<p class="p">' + (STR.format(strongs) if strongs else "") + body + "</p>"


def quote(body, strongs=None, after=""):
    return "<blockquote>" + entry_p(body, strongs) + after + "</blockquote> "


def raw_entry(number, page, text, strongs=None, upper=False):
    if upper:
        start = f'<!--<ENTRY><ENTRYNUM>{number}</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">{page}:</span> <!--</PAGE>-->'
    else:
        start = (f'<!--<entry><entrynum>--><!--{number}--><!--</entrynum>--><!--<page>-->'
                 f'<span style="color:blue">{page}:</span> <!--</page>-->')
    marker = f"<STRONGS>{strongs}</STRONGS> " if strongs else ""
    return f'<p class="p">{start}{marker}<span class="Bwhebb">&#97;</span> {text}</p>\n'


def raw_html(hebrew, aramaic, addenda=""):
    return ("<html><body><h1>Front</h1><p class=\"p\">Preface words.</p><h1>Lexicon</h1>\n" + hebrew
            + "<h1>Biblical Aramaic</h1>\n" + aramaic + "<h1>Addenda et Corrigenda</h1>\n" + addenda
            + "</body></html>")


ABBREVIATION = article("ABBR.1", "<h1>zq.</h1><p>zaqqum quoted</p>", title="zq.")
METADATA = json.dumps({"resource_metadata": {"version": "1.1.2", "license_info": {"licenses": [{"eng": {"name": "CC0"}}]}}})
MANIFEST = {"sources": [{"id": "aquifer-hebrew", "repository": "x/h", "tag": "t", "commit": "a" * 40},
                        {"id": "aquifer-aramaic", "repository": "x/a", "tag": "t", "commit": "b" * 40},
                        {"id": "jcuenod-raw", "repository": "x/r", "commit": "c" * 40}]}

# A Hebrew root article (entries 1-3), a second article (entry 4) and an
# Aramaic article (entries 20-21), with raw.html to match.
HEBREW_ARTICLES = [
    article("BDB00001", entry_p('<span class="hebrew">אבג</span> (<i>bright</i>, <abbr data-bdb="ABBR.1">zq.</abbr> '
                                'pelo)') + " <b>Hiph.</b> run on "
            + quote('<span class="hebrew">אֵבֶג</span> <b>n.m.</b> kelp <data class="bible-ref" '
                    'data-start-ref="01002003" data-end-ref="01002003">Gn 2:3</data>; <span class="greek">λόγος</span>'
                    '<sup>w</sup>', strongs="10, 11")
            + quote('<span class="hebrew">אֲבָגָה</span> v. <data class="resource-ref" data-content-id="BDB00004" '
                    'data-resource-code="BDBHebrewLexicon" data-language="eng"><span class="hebrew">דלה</span></data> '
                    '<span class="ref" data-ref="Ex 26">Ex 26</span>', strongs="143–44",
                    after=' <p class="addenda"><p class="p">Page 2:b. <span class="hebrew">אֲבָגָה</span>: '
                          'zorn adds.</p></p>')),
    article("BDB00004", entry_p('<span class="hebrew">דלה</span> vurt', strongs="20")),
]
ARAMAIC_ARTICLES = [
    article("BDB00020", entry_p('<span class="hebrew">טוב</span> narb', strongs="30")
            + quote('<span class="hebrew">טָבָא</span> yelt', strongs="31")),
]
RAW_HEBREW = (raw_entry(1, 1, "(bright, zq. pelo) Hiph. run on")
              + raw_entry(2, 1, "n.m. kelp Gn 2:3", strongs="10, 11")
              + raw_entry(3, 2, "v. Ex 26", strongs="143-44")
              + raw_entry(4, 2, "vurt", strongs="20", upper=True))
RAW_ARAMAIC = raw_entry(20, 9, "narb", strongs="30", upper=True) + raw_entry(21, 9, "yelt", strongs="31", upper=True)


def files_for(hebrew=None, aramaic=None, raw=None, abbreviations=(ABBREVIATION,)):
    hebrew = HEBREW_ARTICLES if hebrew is None else hebrew
    aramaic = ARAMAIC_ARTICLES if aramaic is None else aramaic
    raw = raw_html(RAW_HEBREW, RAW_ARAMAIC) if raw is None else raw
    return {
        ("aquifer-hebrew", "eng/json/000.content.json"): json.dumps(list(abbreviations)).encode(),
        ("aquifer-hebrew", "eng/json/001.content.json"): json.dumps(hebrew).encode(),
        ("aquifer-hebrew", "eng/metadata.json"): METADATA.encode(),
        ("aquifer-aramaic", "eng/json/000.content.json"): json.dumps(list(abbreviations)).encode(),
        ("aquifer-aramaic", "eng/json/001.content.json"): json.dumps(aramaic).encode(),
        ("aquifer-aramaic", "eng/metadata.json"): METADATA.encode(),
        ("jcuenod-raw", "data/raw.html"): raw.encode(),
    }


def build(**kwargs):
    return bdb.build(files_for(**kwargs), MANIFEST)


def entries_of(model):
    return {entry["key"]: entry for entry in model["entries"]}


def span_text(entry, kind):
    return [entry["text"][s:e] for s, e, k, *_ in entry["spans"] if k == kind]


def one_entry(html, strongs=None):
    """Build a single Hebrew entry 1 from its paragraph markup, with a raw
    entry whose Latin letters match it."""
    raw_text = re.sub(r"<[^>]+>", " ", html)
    return entries_of(build(hebrew=[article("BDB00001", entry_p(html, strongs))],
                            raw=raw_html(raw_entry(1, 1, raw_text), RAW_ARAMAIC))[0])["BDB-1"]


class SegmentTests(unittest.TestCase):
    def test_entries_are_keyed_joined_and_paged(self):
        model, report = build()
        entries = entries_of(model)
        self.assertEqual(list(entries), ["BDB-1", "BDB-2", "BDB-3", "BDB-4", "BDB-20", "BDB-21"])
        self.assertEqual([entries[k]["page"] for k in entries], ["1", "1", "2", "2", "9", "9"])
        self.assertEqual(entries["BDB-3"]["article"], "BDB00001")
        self.assertEqual(entries["BDB-20"]["language"], "aramaic")
        self.assertEqual(report["counts"]["join.order"], 6)
        self.assertEqual(report["counts"]["join.strongsCompared"], 5)
        self.assertEqual(report["hardZeros"], {"sourceMismatches": 0, "unknownMarkup": 0, "entriesUnkeyedOrUnjoined": 0,
                                               "duplicateKeys": 0, "addendaUnplaced": 0})

    def test_first_entry_runs_on_after_its_paragraph_with_a_break(self):
        entry = entries_of(build()[0])["BDB-1"]
        self.assertEqual(entry["text"], "אבג (bright, zq. pelo) Hiph. run on")
        self.assertEqual(entry["breaks"], [entry["text"].index("Hiph.")])
        self.assertEqual(span_text(entry, "bold"), ["Hiph."])

    def test_abbr_wrappers_are_stripped_and_their_text_kept(self):
        model, report = build()
        entry = entries_of(model)["BDB-1"]
        self.assertIn("zq. pelo", entry["text"])
        self.assertNotIn("abbr", json.dumps(entry["spans"]))
        self.assertEqual(report["counts"]["abbrWrappersStripped"], 1)

    def test_strongs_marker_comes_off_the_text_as_numbers(self):
        entries = entries_of(build()[0])
        self.assertEqual(entries["BDB-2"]["strongs"], [10, 11])
        self.assertEqual(entries["BDB-2"]["strongsPrinted"], "10, 11")
        self.assertEqual(entries["BDB-3"]["strongs"], [143, 144])
        self.assertTrue(entries["BDB-2"]["text"].startswith("אֵבֶג"))
        self.assertNotIn("Str", entries["BDB-2"]["text"])

    def test_spans_carry_their_kinds_and_data(self):
        entries = entries_of(build()[0])
        two, three = entries["BDB-2"], entries["BDB-3"]
        self.assertEqual(two["headword"], "אֵבֶג")
        self.assertEqual(three["headword"], "אֲבָגָה")
        ref = next(span for span in two["spans"] if span[2] == "ref")
        self.assertEqual(two["text"][ref[0]:ref[1]], "Gn 2:3")
        self.assertEqual(ref[3], {"start": "01002003", "end": "01002003"})
        script = next(span for span in two["spans"] if span[2] == "script")
        self.assertEqual((two["text"][script[0]:script[1]], script[3]), ("λόγος", {"script": "greek"}))
        self.assertEqual(span_text(two, "sup"), ["w"])
        self.assertEqual(span_text(two, "italic"), [])
        resource = next(span for span in three["spans"] if span[2] == "resourceRef")
        self.assertEqual(resource[3], {"contentId": "BDB00004", "resourceCode": "BDBHebrewLexicon", "language": "eng"})
        loose = next(span for span in three["spans"] if span[2] == "looseRef")
        self.assertEqual(loose[3], {"ref": "Ex 26"})

    def test_addenda_are_cut_out_and_attached(self):
        model, report = build()
        three = entries_of(model)["BDB-3"]
        self.assertNotIn("zorn", three["text"])
        self.assertEqual(len(three["addenda"]), 1)
        addendum = three["addenda"][0]
        self.assertEqual(addendum["printedAt"], {"page": "2", "column": "b"})
        self.assertEqual(addendum["headword"], "אֲבָגָה")
        self.assertEqual(report["counts"]["addendaPlaced"], 1)
        self.assertEqual(report["addendumHeadwordMismatches"], [])

    def test_addendum_headword_mismatch_is_listed(self):
        hebrew = [HEBREW_ARTICLES[0], article("BDB00004", entry_p(
            '<span class="hebrew">דלה</span> vurt', strongs="20")
            + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">חלם</span>: zorn.</p></p>')]
        report = build(hebrew=hebrew)[1]
        self.assertEqual([m["key"] for m in report["addendumHeadwordMismatches"]], ["BDB-4"])
        self.assertEqual(report["addendumPageMismatches"], [])

    def test_addendum_pointed_differently_is_listed_with_the_entry_it_spells(self):
        # The addendum on entry 4 (דָּלָה) names דְּלָה, the headword of entry 5.
        hebrew = [HEBREW_ARTICLES[0], article("BDB00004", entry_p('<span class="hebrew">דָּלָה</span> vurt', strongs="20")
                  + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">דְּלָה</span>: zorn.</p></p>'
                  + quote('<span class="hebrew">דְּלָה</span> bucket'))]
        raw = raw_html(RAW_HEBREW + raw_entry(5, 2, "bucket"), RAW_ARAMAIC)
        report = build(hebrew=hebrew, raw=raw)[1]
        self.assertEqual(report["addendumHeadwordMismatches"], [])
        self.assertEqual([(d["key"], d["entriesSpellingIt"]) for d in report["addendumPointingDifferences"]],
                         [("BDB-4", ["BDB-5"])])

    def test_addendum_page_outside_its_entry_is_listed(self):
        hebrew = [HEBREW_ARTICLES[0], article("BDB00004", entry_p(
            '<span class="hebrew">דלה</span> vurt', strongs="20")
            + ' <p class="addenda"><p class="p">1:a. <span class="hebrew">דלה</span>: zorn.</p></p>')]
        report = build(hebrew=hebrew)[1]
        self.assertEqual([m["key"] for m in report["addendumPageMismatches"]], ["BDB-4"])

    def test_raw_addenda_that_aquifer_lacks_are_listed(self):
        addenda = ('<p class="p"><!--<ENTRY><ENTRYNUM>30</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->Page 2:b. <span class="Bwhebb">&#97;</span>: zorn adds.</p>\n'
                   '<p class="p"><!--<ENTRY><ENTRYNUM>31</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->4:a. <span class="Bwhebb">&#97;</span>: quite another correction here.</p>\n'
                   '<p class="p">— <span class="Bwhebb">&#97;</span>: and a further note following it.</p>\n')
        report = build(raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda))[1]
        self.assertEqual(report["counts"]["raw.addendaParagraphs"], 3)
        self.assertEqual(report["rawAddendaNotPlacedByAquifer"],
                         [{"rawEntry": 31, "continuation": False, "label": "4:a", "printedAt": "4:a"},
                          {"rawEntry": 31, "continuation": True, "label": None, "printedAt": "4:a"}])

    def test_a_raw_addendum_split_across_two_aquifer_addenda_is_not_carried(self):
        # Its Latin letters run to three probes of 20: the first is in one
        # Aquifer addendum, the second in another, the third in none. No one
        # Aquifer addendum holds half of them.
        hebrew = [HEBREW_ARTICLES[0], article("BDB00004", entry_p('<span class="hebrew">דלה</span> vurt', strongs="20")
                  + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">דלה</span>: quinque sex septem octo.</p></p>'
                  + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">דלה</span>: novem decem undevigint.</p></p>')]
        addenda = ('<p class="p"><!--<ENTRY><ENTRYNUM>30</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->2:a. <span class="Bwhebb">&#97;</span>: quinque sex septem octo novem decem '
                   'undevigint lorum ipsum dolor sitam.</p>\n')
        report = build(hebrew=hebrew, raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda))[1]
        self.assertEqual([a["rawEntry"] for a in report["rawAddendaNotPlacedByAquifer"]], [30])

    def test_a_raw_addendum_whose_tail_aquifer_lacks_is_not_carried(self):
        # 59 letters: Aquifer has the first 20 only.
        hebrew = [HEBREW_ARTICLES[0], article("BDB00004", entry_p('<span class="hebrew">דלה</span> vurt', strongs="20")
                  + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">דלה</span>: quinque sex septem octo.</p></p>')]
        addenda = ('<p class="p"><!--<ENTRY><ENTRYNUM>30</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->2:a. <span class="Bwhebb">&#97;</span>: quinque sex septem octo novem decem '
                   'undevigint lorum ipsum dolor sit.</p>\n')
        report = build(hebrew=hebrew, raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda))[1]
        self.assertEqual([a["rawEntry"] for a in report["rawAddendaNotPlacedByAquifer"]], [30])

    def test_one_excerpt_counts_for_one_probe(self):
        # The raw paragraph repeats its first 20 letters; Aquifer holds them once.
        self.assertEqual(bdb.probes_in_order(["a" * 20, "a" * 20, "b" * 20], "a" * 20), 1)
        self.assertEqual(bdb.probes_in_order(["a" * 20, "b" * 20], "a" * 20 + "b" * 20), 2)
        self.assertEqual(bdb.probes_in_order(["b" * 20, "a" * 20], "a" * 20 + "b" * 20), 1)

    def test_a_repeated_excerpt_does_not_carry_a_raw_addendum(self):
        hebrew = [HEBREW_ARTICLES[0], article("BDB00004", entry_p('<span class="hebrew">דלה</span> vurt', strongs="20")
                  + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">דלה</span>: quinque sex septem octo.</p></p>')]
        addenda = ('<p class="p"><!--<ENTRY><ENTRYNUM>30</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->2:a. <span class="Bwhebb">&#97;</span>: quinque sex septem octo quinque sex septem octo '
                   'lorum ipsum dolor sitam.</p>\n')
        report = build(hebrew=hebrew, raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda))[1]
        self.assertEqual([a["rawEntry"] for a in report["rawAddendaNotPlacedByAquifer"]], [30])

    def test_raw_addendum_label_may_end_in_a_comma(self):
        addenda = ('<p class="p"><!--<ENTRY><ENTRYNUM>30</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->54:a, 1. 17 <span class="Bwhebb">&#97;</span>: quite another correction here.</p>\n')
        report = build(raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda))[1]
        self.assertEqual(report["rawAddendaNotPlacedByAquifer"][0]["label"], "54:a")

    def test_a_short_raw_addendum_must_match_at_its_own_page(self):
        # "zorn" occurs in the Aquifer addendum printed at 2:b, not at 4:a.
        addenda = ('<p class="p"><!--<ENTRY><ENTRYNUM>30</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">10:</span> '
                   '<!--</PAGE>-->4:a. <span class="Bwhebb">&#97;</span>: zorn.</p>\n')
        report = build(raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda))[1]
        self.assertEqual([a["rawEntry"] for a in report["rawAddendaNotPlacedByAquifer"]], [30])
        for label in ("2:b.", "3:a."):  # the same page, or the next
            report = build(raw=raw_html(RAW_HEBREW, RAW_ARAMAIC, addenda.replace("4:a.", label)))[1]
            self.assertEqual(report["rawAddendaNotPlacedByAquifer"], [], label)

    def test_abbreviation_articles_are_kept_not_entries(self):
        model, report = build()
        self.assertEqual([a["id"] for a in model["abbreviations"]], ["ABBR.1"])
        self.assertEqual(model["abbreviations"][0]["expansion"], "zaqqum quoted")
        self.assertEqual(model["abbreviations"][0]["repositories"], ["hebrew", "aramaic"])
        self.assertFalse(any(e["article"].startswith("ABBR") for e in model["entries"]))
        self.assertEqual(report["counts"]["hebrew.abbreviationArticles"], 1)

    def test_abbreviations_differing_between_repositories_stop(self):
        files = files_for()
        files[("aquifer-aramaic", "eng/json/000.content.json")] = json.dumps(
            [article("ABBR.1", "<h1>zq.</h1><p>other</p>", title="zq.")]).encode()
        with self.assertRaises(bdb.UnknownMarkup):
            bdb.build(files, MANIFEST)

    def test_front_articles_are_left_out(self):
        front = article("BDBHebrewLexicon-FRONT-001", "<h1>Title</h1><p class=\"center\"><i>words</i></p>")
        model, report = build(abbreviations=(ABBREVIATION, front))
        self.assertEqual(report["counts"]["hebrew.frontArticles"], 1)
        self.assertEqual(len(model["entries"]), 6)

    def test_empty_spans_are_dropped_and_counted(self):
        html = '<span class="hebrew">אב</span> on <span class="hebrew"></span>—<span class="hebrew">ָ</span>'
        model, report = build(hebrew=[article("BDB00001", entry_p(html))],
                              raw=raw_html(raw_entry(1, 1, "on"), RAW_ARAMAIC))
        self.assertEqual(len(span_text(entries_of(model)["BDB-1"], "hebrew")), 2)
        self.assertEqual(report["counts"]["emptySpansDropped"], 1)

    def test_white_space_between_run_in_elements_in_a_blockquote_is_kept(self):
        html = (entry_p('<span class="hebrew">אב</span> zz')
                + quote('<span class="hebrew">גד</span> yy', after=' <b>Hiph.</b> <i>Pf.</i> qq'))
        model = build(hebrew=[article("BDB00001", html)],
                      raw=raw_html(raw_entry(1, 1, "zz") + raw_entry(2, 1, "yy Hiph. Pf. qq"), RAW_ARAMAIC))[0]
        self.assertEqual(entries_of(model)["BDB-2"]["text"], "גד yy Hiph. Pf. qq")

    def test_white_space_between_run_in_elements_is_kept(self):
        html = entry_p('<span class="hebrew">אב</span> zz') + ' <b>Hiph.</b> <i>Pf.</i> <span class="hebrew">גד</span> <data class="bible-ref" data-start-ref="04024019" data-end-ref="04024019">Nu 24:19</data>'
        model = build(hebrew=[article("BDB00001", html)], raw=raw_html(raw_entry(1, 1, "zz Hiph. Pf. Nu 24:19"), RAW_ARAMAIC))[0]
        self.assertEqual(entries_of(model)["BDB-1"]["text"], "אב zz Hiph. Pf. גד Nu 24:19")

    def test_entry_with_no_text_is_refused(self):
        with self.assertRaisesRegex(bdb.UnknownMarkup, "no text"):
            build(hebrew=[article("BDB00001", entry_p("", strongs="5"))],
                  raw=raw_html(raw_entry(1, 1, "", strongs="5"), RAW_ARAMAIC))

    def test_white_space_is_collapsed(self):
        entry = one_entry('<span class="hebrew">אב</span>   one\n\n  <i> two </i>  ')
        self.assertEqual(entry["text"], "אב one two")
        self.assertEqual(span_text(entry, "italic"), ["two"])


class StrongsTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(bdb.parse_strongs("6, 8"), ([6, 8], []))
        self.assertEqual(bdb.parse_strongs("2005–06,518"), ([2005, 2006, 518], []))
        self.assertEqual(bdb.parse_strongs("3588+5921+3651"), ([3588, 5921, 3651], []))
        self.assertEqual(bdb.parse_strongs("3964,410l"), ([3964], ["410l"]))
        self.assertEqual(bdb.parse_strongs("7418,1192–7418"), ([7418], ["1192–7418"]))
        self.assertEqual(bdb.parse_strongs("3068,3097, etc"), ([3068, 3097], ["etc"]))
        self.assertEqual(bdb.parse_strongs("60–50"), ([], ["60–50"]))

    def test_odd_tokens_are_kept(self):
        entry = one_entry('<span class="hebrew">אב</span> zz', strongs="3964,410l")
        self.assertEqual((entry["strongs"], entry["strongsOdd"]), ([3964], ["410l"]))

    def test_run_in_marker_after_a_break_is_data(self):
        html = entry_p('<span class="hebrew">אב</span> zz', strongs="5") + " " + STR.format("6") + '† II. <span class="hebrew">גד</span> qq'
        model = build(hebrew=[article("BDB00001", html)], raw=raw_html(raw_entry(1, 1, "zz qq", strongs="5"), RAW_ARAMAIC))[0]
        entry = entries_of(model)["BDB-1"]
        self.assertEqual(entry["strongsRunIn"], [{"at": entry["text"].index("†"), "printed": "6", "numbers": [6], "odd": []}])
        self.assertNotIn("Str", entry["text"])

    def test_marker_elsewhere_is_refused(self):
        with self.assertRaises(bdb.UnknownMarkup):
            one_entry('<span class="hebrew">אב</span> zz ' + STR.format("6"))


class MarkupTests(unittest.TestCase):
    def refused(self, html):
        with self.assertRaises(bdb.UnknownMarkup):
            one_entry(html)

    def test_unknown_tag(self):
        self.refused('<span class="hebrew">אב</span> <u>zz</u>')

    def test_unknown_class(self):
        self.refused('<span class="hebrew">אב</span> <span class="coptic">zz</span>')

    def test_unknown_attribute(self):
        self.refused('<span class="hebrew">אב</span> <data class="bible-ref" data-start-ref="01001001" '
                     'data-end-ref="01001001" title="t">Gn 1:1</data>')

    def test_bad_verse_id(self):
        self.refused('<span class="hebrew">אב</span> <data class="bible-ref" data-start-ref="Gn1" '
                     'data-end-ref="01001001">Gn 1:1</data>')

    def test_abbr_with_other_attribute(self):
        self.refused('<span class="hebrew">אב</span> <abbr title="x">zz</abbr>')

    def test_other_comment(self):
        self.refused('<span class="hebrew">אב</span> <!-- note --> zz')

    def test_end_tag_that_closes_nothing_open(self):
        self.refused('<span class="hebrew">אב</span> <i>zz</b>')

    def test_style_with_attributes(self):
        odd = dict(article("BDB00001", entry_p("zz")), content='<style class="alien">x</style> ' + entry_p("zz"))
        with self.assertRaisesRegex(bdb.UnknownMarkup, "<style> with attributes"):
            build(hebrew=[odd], raw=raw_html(raw_entry(1, 1, "zz"), RAW_ARAMAIC))

    def test_start_tag_of_unknown_shape(self):
        self.refused('<span class="hebrew">אב</span> <b/ >zz</b>')
        self.refused("<span class=hebrew>אב</span> zz")

    def test_end_tag_with_attributes(self):
        self.refused('<span class="hebrew">אב</span> <b>zz</b alien>')
        self.refused('<span class="hebrew">אב</span> <b>zz</b/alien>')

    def test_article_without_style(self):
        bare = dict(article("BDB00001", entry_p("zz")), content=entry_p("zz"))
        with self.assertRaisesRegex(bdb.UnknownMarkup, "no leading <style>"):
            build(hebrew=[bare], raw=raw_html(raw_entry(1, 1, "zz"), RAW_ARAMAIC))

    def test_other_paragraph_between_blockquotes(self):
        with self.assertRaisesRegex(bdb.UnknownMarkup, "between blockquotes"):
            build(hebrew=[article("BDB00001", entry_p("zz") + quote("yy") + '<p class="p">ww</p>')],
                  raw=raw_html(raw_entry(1, 1, "zz") + raw_entry(2, 1, "yy"), RAW_ARAMAIC))

    def test_unknown_article_kind(self):
        with self.assertRaises(bdb.UnknownMarkup):
            build(abbreviations=(ABBREVIATION, article("XYZ.1", "<h1>a</h1><p>b</p>")))

    def test_unknown_article_field(self):
        odd = dict(ABBREVIATION, extra=1)
        with self.assertRaises(bdb.UnknownMarkup):
            build(abbreviations=(odd,))

    def test_stray_tags_by_name(self):
        entry = one_entry('<span class="hebrew">אב</span> <chbr idref="2 Ch 19:13">19:13</chbr>; '
                          '<d>f.</d> <l>Rēš</l> Eth. <eht> <span class="ethiopic">ሐረመ</span> zz.</eht>')
        loose = next(span for span in entry["spans"] if span[2] == "looseRef")
        self.assertEqual(loose[3], {"ref": "2 Ch 19:13", "unchecked": True})
        self.assertEqual([span[3] for span in entry["spans"] if span[2] == "marker"], [{"tag": "d"}, {"tag": "l"}])
        self.assertEqual(span_text(entry, "marker"), ["f.", "Rēš"])
        self.assertIn("ሐረመ zz.", entry["text"])

    def test_esp_page_residue_is_dropped(self):
        html = '<p class="p"><esp. as="" grouppage="">188' + STR.format("1740") + '<span class="hebrew">דוח</span> rinse</esp.></p>'
        model, report = build(hebrew=[article("BDB00001", html)], raw=raw_html(raw_entry(1, 188, "rinse", strongs="1740"), RAW_ARAMAIC))
        entry = entries_of(model)["BDB-1"]
        self.assertEqual(entry["text"], "דוח rinse")
        self.assertEqual(entry["strongs"], [1740])
        self.assertEqual(entry["page"], "188")
        self.assertEqual(report["counts"]["stray.esp."], 1)

    def test_esp_without_page_digits_is_refused(self):
        html = '<p class="p"><esp. as="" grouppage="">rinse</esp.></p>'
        with self.assertRaises(bdb.UnknownMarkup):
            build(hebrew=[article("BDB00001", html)], raw=raw_html(raw_entry(1, 188, "rinse"), RAW_ARAMAIC))

    def test_stray_tag_with_unknown_attribute(self):
        self.refused('<span class="hebrew">אב</span> <d class="x">f.</d>')


COMMENT = '<!-- <p class="p"><entry><entrynum>{n}</entrynum><page><span style="color:blue">{page}:</span> </page> -->'


class SplitTests(unittest.TestCase):
    def raw(self, page=2):
        return raw_html(raw_entry(1, 1, "zz") + raw_entry(2, page, "qq yy"), RAW_ARAMAIC)

    def test_commented_entry_start_splits_the_entry(self):
        html = entry_p('<span class="hebrew">אב</span> zz ' + COMMENT.format(n=2, page=2) + '<span class="hebrew">גד</span> qq yy')
        model, report = build(hebrew=[article("BDB00001", html)], raw=self.raw())
        entries = entries_of(model)
        self.assertEqual((entries["BDB-1"]["text"], entries["BDB-2"]["text"]), ("אב zz", "גד qq yy"))
        self.assertEqual(entries["BDB-2"]["page"], "2")
        self.assertEqual(report["counts"]["entryStartComments"], 1)

    def test_the_join_must_agree_with_the_comment(self):
        html = entry_p('<span class="hebrew">אב</span> zz ' + COMMENT.format(n=2, page=3) + '<span class="hebrew">גד</span> qq yy')
        with self.assertRaises(bdb.JoinFailed):
            build(hebrew=[article("BDB00001", html)], raw=self.raw())

    def test_addendum_in_a_split_entry_is_refused(self):
        html = (entry_p('<span class="hebrew">אב</span> zz ' + COMMENT.format(n=2, page=2) + '<span class="hebrew">גד</span> qq yy')
                + ' <p class="addenda"><p class="p">2:a. <span class="hebrew">גד</span>: zorn.</p></p>')
        with self.assertRaises(bdb.AddendumUnplaced):
            build(hebrew=[article("BDB00001", html)], raw=self.raw())


class JoinTests(unittest.TestCase):
    def test_contradicted_order_falls_back_to_text_and_is_reported(self):
        # Aquifer gives entries 2 and 3 in the other order from raw.html.
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> v. pagina centum', strongs="151")
                          + quote('<span class="hebrew">הו</span> v. sub supra', strongs="150"))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "v. sub supra", strongs="150")
                       + raw_entry(3, 1, "v. pagina centum", strongs="151"), RAW_ARAMAIC)
        model, report = build(hebrew=hebrew, raw=raw)
        entries = entries_of(model)
        self.assertEqual(entries["BDB-2"]["strongs"], [150])
        self.assertEqual(entries["BDB-3"]["strongs"], [151])
        moved = [(f["entry"], f["byOrder"]) for f in report["joinFallbacks"] if f["moved"]]
        self.assertEqual(moved, [(3, 2), (2, 3)])
        self.assertEqual(report["counts"]["join.text"], 3)
        self.assertEqual(report["joinDoubts"], [])

    def test_alignment_weighs_strongs_numbers(self):
        # Entries 2 and 3 read alike; only their Strong's numbers tell them apart.
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> v. supra', strongs="151")
                          + quote('<span class="hebrew">הו</span> v. supra', strongs="150"))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "v. supra", strongs="150")
                       + raw_entry(3, 1, "v. supra", strongs="151"), RAW_ARAMAIC)
        entries = entries_of(build(hebrew=hebrew, raw=raw)[0])
        self.assertEqual((entries["BDB-2"]["strongs"], entries["BDB-3"]["strongs"]), ([150], [151]))
        self.assertEqual((entries["BDB-2"]["headword"], entries["BDB-3"]["headword"]), ("הו", "גד"))

    def test_alignment_gives_each_raw_entry_once(self):
        # The second Aquifer entry reads most like raw entry 2, which the
        # third takes outright; it must settle for raw entry 3.
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> alpha beta gamm')
                          + quote('<span class="hebrew">הו</span> alpha beta gamma', strongs="7"))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "alpha beta gamma")
                       + raw_entry(3, 1, "alpha beta delta", strongs="8"), RAW_ARAMAIC)
        entries = entries_of(build(hebrew=hebrew, raw=raw)[0])
        self.assertEqual((entries["BDB-2"]["headword"], entries["BDB-3"]["headword"]), ("הו", "גד"))

    def test_text_alike_but_strongs_differ_is_contradicted(self):
        part = bdb.Part("BDB00001", "hebrew", 0, text="same words here", strongs=[1])
        entry = bdb.RawEntry(1, "1", "hebrew", "x", [2], bdb.latin_key("same words here"))
        self.assertTrue(bdb.disagrees(part, entry))
        entry.strongs = [1]
        self.assertFalse(bdb.disagrees(part, entry))
        entry.latin = "zzzzzzzzzzzzz"
        self.assertTrue(bdb.disagrees(part, entry))

    def test_counts_differing_stop_naming_the_raw_entry_left_over(self):
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">הו</span> sit amet consectetur'))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "adipiscing elit sed")
                       + raw_entry(3, 1, "sit amet consectetur"), RAW_ARAMAIC)
        with self.assertRaises(bdb.JoinFailed) as caught:
            build(hebrew=hebrew, raw=raw)
        self.assertIn("[2]", str(caught.exception))

    def test_entry_matching_nothing_stops(self):
        # The counts agree; the second pair is contradicted, and its Aquifer
        # entry reads like no raw entry of the article.
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">הו</span> quite another thing'))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "sit amet consectetur"), RAW_ARAMAIC)
        with self.assertRaisesRegex(bdb.JoinFailed, "entry 2 of 2 matches no raw entry by text"):
            build(hebrew=hebrew, raw=raw)

    def test_similar_entries_in_the_wrong_order_are_moved(self):
        # No Strong's numbers; each Aquifer entry reads exactly as the other
        # raw entry, and only passably as its own.
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> alpha beta delta')
                          + quote('<span class="hebrew">הו</span> alpha beta gamma'))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "alpha beta gamma")
                       + raw_entry(3, 1, "alpha beta delta"), RAW_ARAMAIC)
        model, report = build(hebrew=hebrew, raw=raw)
        entries = entries_of(model)
        self.assertEqual((entries["BDB-2"]["headword"], entries["BDB-3"]["headword"]), ("הו", "גד"))
        self.assertEqual(sorted(f["entry"] for f in report["joinFallbacks"] if f["moved"]), [2, 3])

    def test_entries_differing_only_at_their_ends_in_the_wrong_order_are_moved(self):
        opening = "the season of the year that comes between winter and the next "
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> ' + opening + "summer")
                          + quote('<span class="hebrew">הו</span> ' + opening + "spring"))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, opening + "spring")
                       + raw_entry(3, 1, opening + "summer"), RAW_ARAMAIC)
        entries = entries_of(build(hebrew=hebrew, raw=raw)[0])
        self.assertEqual((entries["BDB-2"]["headword"], entries["BDB-3"]["headword"]), ("הו", "גד"))

    def test_long_entries_differing_only_at_their_ends_are_moved(self):
        opening = " ".join(["the season of the year that comes between winter and the next"] * 4) + " "
        self.assertGreater(len(bdb.latin_key(opening)), 160)
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> ' + opening + "summer")
                          + quote('<span class="hebrew">הו</span> ' + opening + "spring"))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, opening + "spring")
                       + raw_entry(3, 1, opening + "summer"), RAW_ARAMAIC)
        entries = entries_of(build(hebrew=hebrew, raw=raw)[0])
        self.assertEqual((entries["BDB-2"]["headword"], entries["BDB-3"]["headword"]), ("הו", "גד"))

    def test_a_fallback_keeps_entries_reading_alike_in_order(self):
        # The root's contradicted Strong's number sends the article to the
        # fallback; the two derivatives that read alike must not trade places.
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor', strongs="5")
                          + quote('<span class="hebrew">גד</span> v. supra') + quote('<span class="hebrew">הו</span> v. supra'))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor", strongs="5") + raw_entry(2, 1, "v. supra")
                       + raw_entry(3, 1, "v. supra"), RAW_ARAMAIC)
        model, _ = build(hebrew=hebrew, raw=raw)
        self.assertEqual(bdb.best_assignment([[1.0, 0.5, 0.5], [0.5, 1.0, 1.0], [0.5, 1.0, 1.0]], 0.6), [0, 1, 2])
        tie = [[0.8, 0.8889, 0.8889], [0.8889, 1.0, 1.0], [0.8889, 1.0, 1.0]]  # review round 3's case
        self.assertEqual(bdb.best_assignment(tie, 0.6), [0, 1, 2])
        self.assertEqual(bdb.best_assignment([[0.5, 1.0, 1.0], [0.5, 1.0, 1.0], [1.0, 0.5, 0.5]], 0.6), [1, 2, 0])
        self.assertEqual(entries_of(model)["BDB-2"]["headword"], "גד")

    def test_entries_reading_exactly_alike_keep_their_order(self):
        hebrew = [article("BDB00001", entry_p('<span class="hebrew">אב</span> lorem ipsum dolor')
                          + quote('<span class="hebrew">גד</span> v. supra') + quote('<span class="hebrew">הו</span> v. supra'))]
        raw = raw_html(raw_entry(1, 1, "lorem ipsum dolor") + raw_entry(2, 1, "v. supra") + raw_entry(3, 1, "v. supra"), RAW_ARAMAIC)
        model, report = build(hebrew=hebrew, raw=raw)
        self.assertEqual(entries_of(model)["BDB-2"]["headword"], "גד")
        self.assertEqual(report["joinFallbacks"], [])

    def test_raw_strongs_marker_with_a_comment_is_read(self):
        raw = raw_html(raw_entry(1, 1, "zz qq").replace("<span class=\"Bwhebb\">", "<STRONGS><!--&#60;-->6</STRONGS> <span class=\"Bwhebb\">", 1), RAW_ARAMAIC)
        with self.assertRaisesRegex(bdb.JoinFailed, "matches no raw entry by text"):
            build(hebrew=[article("BDB00001", entry_p('<span class="hebrew">אב</span> zz qq', strongs="5"))], raw=raw)

    def test_best_assignment_pairs_every_row_it_can(self):
        self.assertEqual(bdb.best_assignment([[1.0, 0.7], [0.7, 0.4]], 0.6), [1, 0])
        self.assertEqual(bdb.best_assignment([[1.0, 0.7], [0.5, 0.4]], 0.6), [0, None])
        self.assertEqual(bdb.best_assignment([[0.9, 0.8, 0.1], [0.8, 0.1, 0.7]], 0.6), [0, 2])
        self.assertEqual(bdb.best_assignment([[0.9, 0.8, 0.1], [0.85, 0.1, 0.1]], 0.6), [1, 0])
        # Pairing both rows beats a higher total on one (Strong's lifts a score to 1.5).
        self.assertEqual(bdb.best_assignment([[1.5, 0.6], [0.6, 0.1]], 0.6), [1, 0])

    def test_article_id_with_no_raw_entry_stops(self):
        with self.assertRaisesRegex(bdb.JoinFailed, "no entry 7 to start"):
            build(hebrew=[article("BDB00007", entry_p("zz"))], raw=raw_html(raw_entry(1, 1, "zz"), RAW_ARAMAIC))

    def test_raw_entry_left_over_stops(self):
        with self.assertRaises(bdb.JoinFailed):
            build(hebrew=[article("BDB00001", entry_p("zz"))],
                  raw=raw_html(raw_entry(1, 1, "zz") + raw_entry(2, 1, "qq"), RAW_ARAMAIC))

    def test_a_lone_pair_whose_strongs_numbers_differ_stops(self):
        # Nothing else in the article to move it to: the contradiction is
        # not joined over.
        with self.assertRaisesRegex(bdb.JoinFailed, "matches no raw entry by text"):
            build(hebrew=[article("BDB00001", entry_p('<span class="hebrew">אב</span> zz qq', strongs="5"))],
                  raw=raw_html(raw_entry(1, 1, "zz qq", strongs="6"), RAW_ARAMAIC))

    def test_raw_entry_before_the_first_article_stops(self):
        with self.assertRaisesRegex(bdb.JoinFailed, r"no Aquifer entry takes: \[1\]"):
            build(hebrew=[article("BDB00002", entry_p("qq"))],
                  raw=raw_html(raw_entry(1, 1, "zz") + raw_entry(2, 1, "qq"), RAW_ARAMAIC))

    def test_aramaic_numbers_overlapping_the_hebrew_stop(self):
        raw = raw_html(RAW_HEBREW, raw_entry(3, 9, "narb", upper=True))
        with self.assertRaises(bdb.UnknownMarkup):
            build(raw=raw)

    def test_raw_entry_start_of_unknown_shape_stops(self):
        raw = raw_html(RAW_HEBREW + '<p class="p"><!--<entry>5--> zz</p>\n', RAW_ARAMAIC)
        with self.assertRaises(bdb.UnknownMarkup):
            build(raw=raw)

    def test_raw_entry_start_off_the_paragraph_start_stops(self):
        for odd, message in (
                ('<p class="p">\n<!--<ENTRY><ENTRYNUM>5</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">2:</span> <!--</PAGE>--> zz</p>\n',
                 "entry-number markers"),
                ('<p class="p" id="x"><!--<ENTRY><ENTRYNUM>5</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">2:</span> <!--</PAGE>--> zz</p>\n',
                 "paragraphs but")):
            with self.assertRaisesRegex(bdb.UnknownMarkup, message):
                build(raw=raw_html(RAW_HEBREW + odd, RAW_ARAMAIC))

    def test_raw_paragraph_of_another_shape_stops(self):
        for odd in ('<p class="p" id="x"><!--<ENTRY><ENTRYNUM >5</ENTRYNUM>--> xx</p>\n',
                    '<P class="p">zz</P>\n',
                    '<p class="p">xx <!--<ENTRY><ENTRYNUM >5</ENTRYNUM>--></p>\n'):
            with self.assertRaises(bdb.UnknownMarkup):
                build(raw=raw_html(RAW_HEBREW + odd, RAW_ARAMAIC))

    def test_raw_strongs_marker_spaced_or_lower_case_is_read(self):
        for marker in ("<STRONGS> 6 </STRONGS>", "<strongs>6</strongs>"):
            raw = raw_html(raw_entry(1, 1, "zz qq").replace("<span class=\"Bwhebb\">", marker + " <span class=\"Bwhebb\">", 1), RAW_ARAMAIC)
            with self.assertRaisesRegex(bdb.JoinFailed, "matches no raw entry by text", msg=marker):
                build(hebrew=[article("BDB00001", entry_p('<span class="hebrew">אב</span> zz qq', strongs="5"))], raw=raw)

    def test_raw_entry_start_in_mixed_case_stops(self):
        odd = '<p class="p"><!--<Entry><EntryNum>5</EntryNum>--> zz</p>\n'
        with self.assertRaises(bdb.UnknownMarkup):
            build(raw=raw_html(RAW_HEBREW + odd, RAW_ARAMAIC))

    def test_raw_heading_missing_stops(self):
        with self.assertRaises(bdb.UnknownMarkup):
            build(raw=raw_html(RAW_HEBREW, RAW_ARAMAIC).replace("<h1>Biblical Aramaic</h1>", ""))


class KeyTests(unittest.TestCase):
    def test_keys_never_match_old_keys(self):
        self.assertEqual(bdb.make_key(1431), "BDB-1431")
        self.assertIsNone(bdb.OLD_KEY.fullmatch(bdb.make_key(1431)))
        with self.assertRaises(bdb.RefusedKey):
            bdb.check_keys([{"key": "BDB1431"}])

    def test_keys_unique_case_insensitively(self):
        with self.assertRaises(bdb.RefusedKey):
            bdb.check_keys([{"key": "BDB-1a"}, {"key": "bdb-1A"}])
        bdb.check_keys([{"key": "BDB-1"}, {"key": "BDB-2"}])


class SourceTests(unittest.TestCase):
    def make_root(self, root: Path, data: bytes = b"hello"):
        manifest = {"sources": [{"id": "s", "repository": "x/y", "commit": "d" * 40, "directory": "y",
                                 "files": {"a.txt": {"size": len(b"hello"), "gitBlob": fetcher.git_blob_id(b"hello"),
                                                     "sha256": hashlib.sha256(b"hello").hexdigest()}}}]}
        (root / "y").mkdir()
        (root / "y/a.txt").write_bytes(data)
        return manifest

    def test_matching_source_is_read(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = self.make_root(Path(directory))
            self.assertEqual(bdb.read_pinned(Path(directory), manifest), {("s", "a.txt"): b"hello"})

    def test_changed_source_stops(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = self.make_root(Path(directory), b"hellp")
            with self.assertRaises(bdb.SourceChanged):
                bdb.read_pinned(Path(directory), manifest)

    def test_missing_source_stops(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = self.make_root(Path(directory))
            (Path(directory) / "y/a.txt").unlink()
            with self.assertRaises(bdb.SourceChanged):
                bdb.read_pinned(Path(directory), manifest)

    def test_each_pin_is_checked(self):
        pin = {"size": 5, "gitBlob": fetcher.git_blob_id(b"hello"), "sha256": hashlib.sha256(b"hello").hexdigest()}
        fetcher.check_bytes(b"hello", pin, "x")
        for name, value in (("size", 6), ("gitBlob", "0" * 40), ("sha256", "0" * 64)):
            with self.assertRaises(fetcher.SourceMismatch):
                fetcher.check_bytes(b"hello", dict(pin, **{name: value}), "x")

    def test_fetch_writes_only_matching_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.make_root(root)
            (root / "y/a.txt").unlink()
            with mock.patch.object(fetcher, "fetch", return_value=b"hellp"):
                with self.assertRaises(fetcher.SourceMismatch):
                    fetcher.run(root, manifest, check_only=False, replace=False)
            self.assertFalse((root / "y/a.txt").exists())
            with mock.patch.object(fetcher, "fetch", return_value=b"hello") as fetch, redirect_stdout(io.StringIO()):
                self.assertEqual(fetcher.run(root, manifest, check_only=False, replace=False), [])
            fetch.assert_called_once()
            self.assertEqual((root / "y/a.txt").read_bytes(), b"hello")

    def test_fetch_leaves_a_changed_file_unless_told(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.make_root(root, b"hellp")
            with mock.patch.object(fetcher, "fetch", return_value=b"hello") as fetch:
                self.assertEqual(len(fetcher.run(root, manifest, check_only=False, replace=False)), 1)
                self.assertEqual(len(fetcher.run(root, manifest, check_only=True, replace=True)), 1)
                fetch.assert_not_called()
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(fetcher.run(root, manifest, check_only=False, replace=True), [])
            self.assertEqual((root / "y/a.txt").read_bytes(), b"hello")

    def test_manifest_must_pin_commits_and_every_file(self):
        manifest = fetcher.load_manifest()
        fetcher.check_manifest(manifest)
        branch = json.loads(json.dumps(manifest))
        branch["sources"][0]["commit"] = "main"
        with self.assertRaisesRegex(fetcher.SourceMismatch, "not a full commit id"):
            fetcher.check_manifest(branch)
        short = json.loads(json.dumps(manifest))
        del short["sources"][0]["files"]["eng/json/000.content.json"]
        with self.assertRaisesRegex(fetcher.SourceMismatch, "differ from the inventory"):
            fetcher.check_manifest(short)
        for repository in ("jcuenod/.", "../BDB"):
            dotted = json.loads(json.dumps(manifest))
            dotted["sources"][2]["repository"] = repository
            with self.assertRaisesRegex(fetcher.SourceMismatch, "not owner/name"):
                fetcher.check_manifest(dotted)
        moved = json.loads(json.dumps(manifest))
        moved["sources"][2]["repository"] = "jcuenod/BDB/main/data/raw.html#"
        with self.assertRaisesRegex(fetcher.SourceMismatch, "not owner/name"):
            fetcher.check_manifest(moved)
        odd = json.loads(json.dumps(manifest))
        odd["sources"][2]["files"]["data/raw.html"]["sha256"] = "x"
        with self.assertRaisesRegex(fetcher.SourceMismatch, "unknown shape"):
            fetcher.check_manifest(odd)

    def test_fetch_leaves_a_file_that_appeared_during_the_download(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.make_root(root)
            (root / "y/a.txt").unlink()

            def appear(source, path):
                (root / "y/a.txt").write_bytes(b"other")
                return b"hello"
            with mock.patch.object(fetcher, "fetch", side_effect=appear):
                problems = fetcher.run(root, manifest, check_only=False, replace=False)
            self.assertEqual(len(problems), 1)
            self.assertEqual((root / "y/a.txt").read_bytes(), b"other")

    def test_fetch_leaves_a_matching_file_that_appeared_and_a_dangling_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.make_root(root)
            (root / "y/a.txt").unlink()

            def appear(source, path):
                (root / "y/a.txt").write_bytes(b"hello")
                return b"hello"
            with mock.patch.object(fetcher, "fetch", side_effect=appear), \
                    mock.patch.object(fetcher, "write_atomically") as write:
                self.assertEqual(fetcher.run(root, manifest, check_only=False, replace=False), [])
            write.assert_not_called()
            (root / "y/a.txt").unlink()
            (root / "y/a.txt").symlink_to(root / "nowhere")
            with mock.patch.object(fetcher, "fetch", return_value=b"hello") as fetch:
                problems = fetcher.run(root, manifest, check_only=False, replace=False)
            self.assertEqual(len(problems), 1)
            fetch.assert_not_called()
            self.assertTrue((root / "y/a.txt").is_symlink())

    def test_fetch_url_names_the_commit(self):
        source = {"repository": "x/y", "commit": "d" * 40}
        with mock.patch.object(fetcher.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b"z"
            fetcher.fetch(source, "a/b.json")
        self.assertEqual(urlopen.call_args[0][0].full_url, f"https://raw.githubusercontent.com/x/y/{'d' * 40}/a/b.json")


class ManifestTests(unittest.TestCase):
    """The manifest is the record of what the reader was checked against."""

    @classmethod
    def setUpClass(cls):
        cls.manifest = fetcher.load_manifest()
        cls.sources = {source["id"]: source for source in cls.manifest["sources"]}

    def test_pins(self):
        self.assertEqual(self.sources["aquifer-hebrew"]["commit"], "977f7445a39828f077a4b4d583a5328fbeb1fba1")
        self.assertEqual(self.sources["aquifer-hebrew"]["tag"], "v2026-11-20")
        self.assertEqual(self.sources["aquifer-aramaic"]["commit"], "ac639121a4d4a4762aedc5110eb905dc4f42e9a1")
        self.assertEqual(self.sources["aquifer-aramaic"]["tag"], "v2026-11-20")
        self.assertEqual(self.sources["jcuenod-raw"]["commit"], "96a250094944cc439a8f7f7c56812eed90370fd8")

    def test_files(self):
        for source_id in ("aquifer-hebrew", "aquifer-aramaic"):
            files = self.sources[source_id]["files"]
            self.assertEqual(sorted(files), [f"eng/json/{n:03d}.content.json" for n in range(23)] + ["eng/metadata.json"])
        self.assertEqual(list(self.sources["jcuenod-raw"]["files"]), ["data/raw.html"])
        for _, path, pin in fetcher.pinned_files(self.manifest):
            self.assertRegex(pin["gitBlob"], r"^[0-9a-f]{40}$", path)
            self.assertRegex(pin["sha256"], r"^[0-9a-f]{64}$", path)
            self.assertGreater(pin["size"], 0)
        self.assertEqual(len({source["directory"] for source in self.manifest["sources"]}), 3)

    def test_local_files_match_when_fetched(self):
        present = [(source, path, pin) for source, path, pin in fetcher.pinned_files(self.manifest)
                   if fetcher.local_path(fetcher.SOURCE_ROOT, source, path).exists()]
        if not present:
            self.skipTest("pinned BDB sources not fetched")
        for source, path, pin in present:
            self.assertIsNone(fetcher.check_file(fetcher.local_path(fetcher.SOURCE_ROOT, source, path), pin), path)


class OutputTests(unittest.TestCase):
    def test_report_records_the_model_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "o"
            bdb.write_output(out, {"entries": []}, {"counts": {}})
            model = (out / bdb.MODEL_FILE).read_bytes()
            report = json.loads((out / bdb.REPORT_FILE).read_text())
            self.assertEqual(report["modelSha256"], hashlib.sha256(model).hexdigest())

    def test_failed_write_leaves_the_old_file_and_no_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "m.json"
            target.write_bytes(b"old")
            with mock.patch.object(bdb.os, "replace", side_effect=OSError("disk")):
                with self.assertRaises(OSError):
                    bdb.write_atomically(target, b"new")
            self.assertEqual(target.read_bytes(), b"old")
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["m.json"])

    def test_main_stops_on_a_manifest_of_the_wrong_shape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(json.dumps({"sources": []}))
            with redirect_stderr(io.StringIO()) as err:
                code = bdb.main(["--sources", str(root), "--output", str(root / "out")])
            self.assertEqual(code, 1)
            self.assertIn("Stopped", err.getvalue())
            self.assertFalse((root / "out").exists())

    def test_main_stops_without_writing_on_a_changed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = SourceTests().make_root(root, b"hellp")
            (root / "manifest.json").write_text(json.dumps(manifest))
            with redirect_stderr(io.StringIO()) as err, mock.patch.object(fetcher, "check_manifest"):
                code = bdb.main(["--sources", str(root), "--output", str(root / "out")])
            self.assertEqual(code, 1)
            self.assertIn("Stopped", err.getvalue())
            self.assertFalse((root / "out").exists())


def pinned_sources_present() -> bool:
    try:
        manifest = fetcher.load_manifest()
    except FileNotFoundError:
        return False
    return all(fetcher.local_path(fetcher.SOURCE_ROOT, source, path).exists()
               for source, path, _ in fetcher.pinned_files(manifest))


@unittest.skipUnless(pinned_sources_present(), "pinned BDB sources not fetched (scripts/fetch_bdb_aquifer_sources.py)")
class PinnedSourceTests(unittest.TestCase):
    """Counts read from the pinned files. A change here is a change in what
    the reader does with the same bytes."""

    @classmethod
    def setUpClass(cls):
        manifest = fetcher.load_manifest()
        cls.model, cls.report = bdb.build(bdb.read_pinned(fetcher.SOURCE_ROOT, manifest), manifest)
        cls.entries = entries_of(cls.model)
        cls.counts = cls.report["counts"]

    def test_hard_zeros(self):
        self.assertEqual(set(self.report["hardZeros"].values()), {0})
        self.assertEqual(self.counts["joinDoubts"], 0)
        self.assertEqual(self.counts["entriesWithoutHeadword"], 0)

    def test_entry_counts(self):
        self.assertEqual(self.counts["entries"], 11508)
        self.assertEqual(self.counts["entries.hebrew"], 10674)
        self.assertEqual(self.counts["entries.aramaic"], 834)
        self.assertEqual(self.counts["hebrew.segments"], 10673)
        self.assertEqual(self.counts["aramaic.segments"], 834)
        self.assertEqual(self.counts["raw.hebrew.entries"], 10674)
        self.assertEqual(self.counts["raw.aramaic.entries"], 834)
        self.assertEqual((self.counts["hebrew.entryArticles"], self.counts["aramaic.entryArticles"]), (2277, 336))

    def test_left_out_articles(self):
        for language in ("hebrew", "aramaic"):
            self.assertEqual(self.counts[f"{language}.abbreviationArticles"], 726)
            self.assertEqual(self.counts[f"{language}.frontArticles"], 2)
        self.assertEqual(len(self.model["abbreviations"]), 726)
        self.assertTrue(all(a["repositories"] == ["hebrew", "aramaic"] for a in self.model["abbreviations"]))

    def test_keys(self):
        keys = list(self.entries)
        self.assertEqual(len({key.casefold() for key in keys}), 11508)
        self.assertFalse(any(re.fullmatch(r"BDB\d+", key) for key in keys))
        self.assertTrue(all(re.fullmatch(r"BDB-\d+", key) for key in keys))
        numbers = [entry["entry"] for entry in self.model["entries"]]
        self.assertEqual((min(numbers), max(numbers)), (1, 11529))
        hebrew = [e["entry"] for e in self.model["entries"] if e["language"] == "hebrew"]
        aramaic = [e["entry"] for e in self.model["entries"] if e["language"] == "aramaic"]
        self.assertEqual((max(hebrew), min(aramaic)), (10676, 10678))

    def test_join(self):
        self.assertEqual(self.counts["joinFallbacks"], 11)
        moved = sorted((f["entry"], f["byOrder"]) for f in self.report["joinFallbacks"] if f["moved"])
        self.assertEqual(moved, [(164, 165), (165, 164)])
        self.assertEqual(self.entries["BDB-164"]["strongs"], [151])
        self.assertEqual(self.entries["BDB-1"]["page"], "1")
        self.assertEqual(self.entries["BDB-10678"]["page"], "1078")

    def test_run_in_white_space(self):
        text = self.entries["BDB-8"]["text"]
        self.assertRegex(text, r"Hiph\. Pf\. \S+ Nu 24:19; \S+ Jb 14:19 etc\.")

    def test_split_and_strays(self):
        self.assertEqual((self.entries["BDB-375"]["article"], self.entries["BDB-375"]["page"]), ("BDB00371", "30"))
        self.assertTrue(self.entries["BDB-375"]["text"].startswith("אָדָם אַחֲרַי"))
        self.assertEqual(self.entries["BDB-2065"]["page"], "188")
        self.assertTrue(self.entries["BDB-2065"]["text"].startswith("†"))
        self.assertEqual(self.entries["BDB-2065"]["strongs"], [1740])
        for tag in ("chbr", "d", "eht", "esp.", "l"):
            self.assertEqual(self.counts[f"stray.{tag}"], 1, tag)
        self.assertEqual(self.counts["entryStartComments"], 1)

    def test_strongs(self):
        self.assertEqual(self.counts["strongsMarkers"], 10621)
        self.assertEqual(self.counts["strongsRunIn"], 1)
        self.assertEqual(self.counts["strongsMarkersWithOddTokens"], 10)
        self.assertEqual(self.entries["BDB-8"]["strongs"], [6, 8])

    def test_spans(self):
        self.assertEqual(self.counts["abbrWrappersStripped"], 81315)
        self.assertEqual(self.counts["span.ref"], 168173)
        self.assertEqual(self.counts["span.resourceRef"], 1840)
        self.assertEqual(self.counts["paragraphBreaks"], 141)
        self.assertEqual(self.counts["emptySpansDropped"], 25)

    def test_addenda(self):
        self.assertEqual(self.counts["addendaPlaced"], 201)
        self.assertEqual([m["key"] for m in self.report["addendumHeadwordMismatches"]], ["BDB-8015"])
        self.assertEqual(self.counts["addendumPageMismatches"], 0)
        self.assertEqual(self.counts["addendaWithoutLabel"], 18)
        self.assertEqual(self.counts["raw.addendaParagraphs"], 305)
        self.assertEqual(self.counts["rawAddendaNotPlacedByAquifer"], 104)
        self.assertIn(11774, [a["rawEntry"] for a in self.report["rawAddendaNotPlacedByAquifer"]])
        self.assertEqual(self.counts["addendumPointingDifferences"], 52)
        homograph = next(d for d in self.report["addendumPointingDifferences"] if d["key"] == "BDB-360")
        self.assertIn("BDB-362", homograph["entriesSpellingIt"])
        self.assertEqual(self.entries["BDB-19"]["addenda"][0]["printedAt"], {"page": "3", "column": "b"})

    def test_model_carries_the_pins(self):
        commits = {source["id"]: source["commit"] for source in self.model["sources"]}
        self.assertEqual(commits["aquifer-hebrew"], "977f7445a39828f077a4b4d583a5328fbeb1fba1")
        self.assertEqual(self.model["aquiferMetadata"]["hebrew"]["resourceVersion"], "1.1.2")
        self.assertEqual(self.counts["hebrew.articleVersion.1.0.4"], 3005)


if __name__ == "__main__":
    unittest.main()
