#!/usr/bin/env python3
"""Tests for scripts/bdb_aquifer_supplements.py: printed text put back."""

import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bdb_aquifer_lexicon as lex  # noqa: E402
import bdb_aquifer_supplements as supplements  # noqa: E402


def spans_of(text, spans, kind):
    return [text[span[0]:span[1]] for span in spans if span[2] == kind]


class RenderTests(unittest.TestCase):
    def test_lines_join_and_paragraphs_start(self):
        text, spans, paragraphs = supplements.render(["¶first line", "and the trans¬", "gression", "¶second"])
        self.assertEqual(text, "first line and the transgression second")
        self.assertEqual(paragraphs, [0, text.index("second")])

    def test_a_line_ending_in_a_dash_or_a_hyphen_runs_on(self):
        # p.218: "inexplicable.—" / "<b>II.</b> …", "pre-" / "exilic".
        text, spans, _ = supplements.render(["inexplicable.—", "<b>II.</b> in pre-", "exilic writers, <i>the</i>—",
                                             "so Gn 1–", "2<sup>3</sup>; then", "next"])
        self.assertEqual(text, "inexplicable.—II. in pre-exilic writers, the—so Gn 1–2:3; then next")
        self.assertEqual(spans_of(text, spans, "italic"), ["the"])
        # Inside a closing tag too.
        text, spans, _ = supplements.render(["<i>far—</i>", "<b>1.</b> on"])
        self.assertEqual((text, spans_of(text, spans, "italic")), ("far—1. on", ["far—"]))
        # A hyphen before an opening tag too.
        text, spans, _ = supplements.render(["pre-<i>", "exilic</i> writers"])
        self.assertEqual((text, spans_of(text, spans, "italic")), ("pre-exilic writers", ["exilic"]))
        # An en dash ending a line is a range, before a number only.
        with self.assertRaises(supplements.SupplementError):
            supplements.render(["Gn 1<sup>1</sup>.–", "Ex 2<sup>3</sup>"])
        # A verse run divided after its dash.
        text, spans, _ = supplements.render(["Ex 3<sup>12–</sup>", "<sup>15</sup> J"])
        self.assertEqual((text, spans_of(text, spans, "printRef")), ("Ex 3:12–15 J", ["3:12–15"]))
        # A paragraph after one still starts after a space.
        text, _, paragraphs = supplements.render(["note.—", "¶<b>II.</b>"])
        self.assertEqual((text, paragraphs), ("note.— II.", [len("note.— ")]))

    def test_markup_becomes_spans(self):
        text, spans, _ = supplements.render(["<b>Pi.</b> <i>Pf.</i> go <i>far</i>"])
        self.assertEqual((spans_of(text, spans, "bold"), spans_of(text, spans, "italic")), (["Pi."], ["Pf.", "far"]))

    def test_verses_become_citations_in_the_text_s_style(self):
        text, spans, _ = supplements.render(["Gn 18<sup>33</sup> +, 1 K 6<sup>9.14</sup> 7<sup>1</sup>, v<sup>9</sup>"])
        self.assertEqual(text, "Gn 18:33 +, 1 K 6:9, 6:14, 7:1, v:9")
        self.assertEqual(spans_of(text, spans, "printRef"), ["18:33", "6:9", "6:14", "7:1", "v:9"])
        self.assertEqual(spans_of(text, spans, "sup"), [])
        # Not a verse: a superscript note stays one.
        text, spans, _ = supplements.render(["Buhl<sup>ZAW</sup> 1885, Kö<sup>i. 545</sup>"])
        self.assertEqual((text, spans_of(text, spans, "sup")), ("BuhlZAW 1885, Köi. 545", ["ZAW", "i. 545"]))
        # A range keeps its dash; a chapter range is one citation.
        self.assertEqual(supplements.render(["Ex 3<sup>12–15</sup>"])[0], "Ex 3:12–15")
        text, spans, _ = supplements.render(["Jb 3<sup>3</sup>; Gn 1–2<sup>3</sup>, 3<sup>4.5</sup>"])
        self.assertEqual((text, spans_of(text, spans, "printRef")),
                         ("Jb 3:3; Gn 1–2:3, 3:4, 3:5", ["3:3", "1–2:3", "3:4", "3:5"]))
        text, spans, _ = supplements.render(["Jb 3<sup>3</sup>; Gn 1 – 2<sup>3</sup>"])
        self.assertEqual(spans_of(text, spans, "printRef"), ["3:3", "1 – 2:3"])
        # A verse's c stays out of the citation after "v:".
        text, spans, _ = supplements.render(["Gn 1<sup>3</sup>, v<sup>4c</sup>"])
        self.assertEqual((text, spans_of(text, spans, "printRef")), ("Gn 1:3, v:4c", ["1:3", "v:4"]))

    def test_an_unknown_verse_shape_stops(self):
        for line in ("Ex 3<sup>12 – 15</sup>", "v<sup>4c–6d</sup>", "Gn 1<sup>3 ff</sup>"):
            with self.assertRaisesRegex(supplements.SupplementError, "unknown shape", msg=line):
                supplements.render([line])
        # A superscript note after a word is not a verse.
        self.assertEqual(supplements.render(["Dr<sup>§ 171</sup> and Kö<sup>ii. 3</sup>"])[0], "Dr§ 171 and Köii. 3")
        # Nor is a superscript of letters after a number ("2nd ed.").
        text, spans, _ = supplements.render(["Comm. 2<sup>nd</sup> ed."])
        self.assertEqual((text, spans_of(text, spans, "sup")), ("Comm. 2nd ed.", ["nd"]))

    def test_no_verse_in_the_committed_fills_is_left_a_superscript(self):
        # (That each is the citation the print means is checked against the
        # fill's witness: tests/test_bdb_aquifer_lexicon.py WitnessTests.)
        for gap in supplements.load():
            if "text" not in gap:
                continue
            text, spans, _ = supplements.render(gap["text"])
            # No superscript left over a citation.
            cited = [(a, b) for a, b, kind, *_ in spans if kind == "printRef"]
            self.assertEqual([text[a:b] for a, b, kind, *_ in spans if kind == "sup"
                              and any(a < y and x < b for x, y in cited)], [], gap["id"])
            # None is left a superscript where a verse stands (after a number,
            # or "v"); a note's number stays ("MI¹⁸", the inscription's line).
            self.assertEqual([text[max(0, a - 3):b] for a, b, kind, *_ in spans if kind == "sup" and text[a].isdigit()
                              and (text[a - 1].isdigit() or (text[a - 1] == "v" and not text[a - 2:a - 1].isalnum()))],
                             [], gap["id"])

    def test_a_dash_between_two_verses_is_one_range_across_chapters(self):
        # p.219: "Gn 2⁴ᵇ—3²³" (J); the digital text sets such a range "c:v–c:v".
        for dash in "—–":
            text, spans, _ = supplements.render([f"Gn 2<sup>4b</sup>{dash}3<sup>23</sup> (J), and 48<sup>35</sup>.—On"])
            self.assertEqual(text, "Gn 2:4b–3:23 (J), and 48:35.—On")
            self.assertEqual(spans_of(text, spans, "printRef"), ["2:4b–3:23", "48:35"])
            cited = lex.read_citations(text, spans, 0, Counter())
            self.assertEqual([(c.book, c.first, c.last) for c in cited], [(1, (2, 4), (3, 23)), (1, (48, 35), None)])

    def test_a_range_never_runs_into_a_paragraph_or_over_a_spaced_dash(self):
        # "Gn 2⁴–" / "¶3²³": the verse is no chapter of a range, and a range
        # into a paragraph is a shape not known.
        with self.assertRaises(supplements.SupplementError):
            supplements.render(["Gn 2<sup>4</sup>–", "¶3<sup>23</sup>"])
        text, spans, _ = supplements.render(["Gn 2<sup>4</sup>-3<sup>23</sup>"])
        self.assertEqual((text, spans_of(text, spans, "printRef")), ("Gn 2:4–3:23", ["2:4–3:23"]))
        with self.assertRaises(supplements.SupplementError):
            supplements.render(["Gn 1 –", "¶2<sup>3</sup>"])
        # A spaced dash between two citations is a shape not known.
        for dash in (" — ", " —", "— ", " – ", " - "):
            with self.assertRaises(supplements.SupplementError):
                supplements.render([f"Gn 2<sup>4b</sup>{dash}3<sup>23</sup>"])
        # A spaced chapter range is one citation, and stays.
        self.assertEqual(supplements.render(["Gn 1 – 2<sup>3</sup>"])[0], "Gn 1 – 2:3")

    def test_a_range_divided_between_lines_is_one(self):
        for lines in (["Gn 2<sup>4</sup>–", "3<sup>23</sup> J"], ["Gn 2<sup>4b</sup>—", "3<sup>23</sup> J"]):
            text, spans, _ = supplements.render(lines)
            self.assertEqual(len(spans_of(text, spans, "printRef")), 1, lines)
            cited = lex.read_citations(text, spans, 0, Counter())
            self.assertEqual([(c.book, c.first, c.last) for c in cited], [(1, (2, 4), (3, 23))], lines)

    def test_a_dash_joins_single_verses_only(self):
        # "v⁵—3²³" would read 5:1–3:23; "2⁴⁻⁶—3²³" is no range at all.
        # (A run's last verse is a single verse: "2⁴·⁶—3²³" joins 2:6–3:23,
        # which the fill's witness then confirms or refuses.)
        for line in ("Gn 2<sup>4</sup>; v<sup>5</sup>—3<sup>23</sup>", "Gn 2<sup>4–6</sup>—3<sup>23</sup>",
                     "Gn 2<sup>4</sup>—3<sup>23–25</sup>"):
            with self.assertRaises(supplements.SupplementError, msg=line):
                supplements.render([line])

    def test_a_number_left_superscript_after_a_citation_stops(self):
        for line in ("Is 1<sup>21</sup>—<sup>22</sup>.", "Is 1<sup>21</sup>\u2010<sup>22</sup>.",
                     "Is 1<sup>21</sup>\u207b<sup>22</sup>.", "Gn 1<sup>1</sup>; v<sup>18c</sup>—<sup>19</sup>",
                     "Gn 4<sup>5.6</sup> <sup>27</sup> x", "Gn 4<sup>5</sup>, <sup>7</sup>", "so (<sup>2</sup>)",
                     "Is 1<sup>21</sup>–<sup>[22]</sup>"):
            with self.assertRaises(supplements.SupplementError, msg=line):
                supplements.render([line])
        # A note's number after a word stays a superscript, and a note's
        # words may follow it across a line's end.
        self.assertEqual(supplements.render(["Gn 4<sup>5</sup> MI<sup>18</sup>"])[0], "Gn 4:5 MI18")
        self.assertEqual(supplements.render(["AE We", "<sup>JD Th xxi, 540</sup>); Di"])[0], "AE We JD Th xxi, 540); Di")
        with self.assertRaises(supplements.SupplementError):
            supplements.render(["AE We", "<sup>2</sup> x"])

    def test_a_line_end_hyphen_runs_on_inside_a_word_only(self):
        self.assertEqual(supplements.render(["pre-", "exilic"])[0], "pre-exilic")
        for lines in (["Gn 2<sup>4</sup> -", "Ex 3<sup>23</sup>"], ["pre-", "Exilic"], ["4-", "6"], ["pre-", "(x)"]):
            with self.assertRaises(supplements.SupplementError, msg=lines):
                supplements.render(lines)

    def test_one_plain_space_between_words(self):
        for line in ("Gn 2<sup>4</sup> —  3<sup>23</sup>", "a\u00a0b", "a\tb", "a\u2009b", "a  b"):
            with self.assertRaises(supplements.SupplementError, msg=repr(line)):
                supplements.render([line])

    def test_a_notes_number_stays_a_superscript(self):
        text, spans, _ = supplements.render(["God MI<sup>18</sup> (D<sup>2</sup>), Bonk<sup>ZAW 1891, 126 ff.</sup>"])
        self.assertEqual(spans_of(text, spans, "sup"), ["18", "2", "ZAW 1891, 126 ff."])
        self.assertEqual(spans_of(text, spans, "printRef"), [])

    def test_a_verse_run_divided_between_lines_stays_one(self):
        text, spans, _ = supplements.render(["Ex 5<sup>13.</sup>", "<sup>14</sup> J"])
        self.assertEqual((text, spans_of(text, spans, "printRef")), ("Ex 5:13, 5:14 J", ["5:13", "5:14"]))

    def test_a_divided_verse_run_mid_text(self):
        text, spans, _ = supplements.render(["Ex 5<sup>13.</sup>", "<sup>14</sup> J and", "more"])
        self.assertEqual(text, "Ex 5:13, 5:14 J and more")

    def test_a_hebrew_run_stops_at_a_paragraph(self):
        text, spans, _ = supplements.render(["v. אָב", "¶אֵם x"])
        self.assertEqual(spans_of(text, spans, "hebrew"), ["אָב", "אֵם"])
        # Not at an ordinary line end.
        text, spans, _ = supplements.render(["v. אָב", "אֵם x"])
        self.assertEqual(spans_of(text, spans, "hebrew"), ["אָב אֵם"])

    def test_a_citation_s_own_book_after_a_spaced_range(self):
        text, spans, _ = supplements.render(["Jb 3<sup>3</sup>; Gn 1 – 2<sup>3</sup>"])
        cited = lex.read_citations(text, spans, 0, Counter())
        self.assertEqual([c.book for c in cited], [18, 1])

    def test_counts_sigla_strokes_and_holam(self):
        text, spans, _ = supplements.render(["<b>Pi.</b><sub>140</sub> after 𝔊 𝔖 𝔗 𝔙 ψ 1<sup>1</sup> עַד־כ׳ וְנ׳ בְיָדוֹ"])
        self.assertEqual(text, "Pi.:140 after LXX SyrVer Targum Vulgate Psalm 1:1 ´עַד־כ ´וְנ בְיָדוֺ")
        self.assertEqual(spans_of(text, spans, "bold"), ["Pi."])
        self.assertEqual(spans_of(text, spans, "hebrew"), ["עַד־כ", "וְנ בְיָדוֺ"])

    def test_psi_inside_a_greek_word_is_the_letter(self):
        text, spans, _ = supplements.render(["ψυχή and ψ 1<sup>1</sup>"])
        self.assertEqual(text, "ψυχή and Psalm 1:1")
        self.assertEqual([text[a:b] for a, b, k, *_ in spans if k == "script"], ["ψυχή"])

    def test_a_run_of_sigla_is_parted_as_the_digital_text_parts_it(self):
        # p.774 prints "(𝔊𝔙)" and "(𝔊𝔖𝔙)"; the digital text has "LXX Vulgate".
        text, spans, _ = supplements.render(["Read (𝔊𝔙) <i>as now</i>, (𝔊𝔖𝔙), cf. 𝔊𝔖; not ψψυχή"])
        self.assertEqual(text, "Read (LXX Vulgate) as now, (LXX SyrVer Vulgate), cf. LXX SyrVer; not ψψυχή")
        self.assertEqual(spans_of(text, spans, "italic"), ["as now"])
        # The space between two takes only what both share.
        text, spans, _ = supplements.render(["<i>𝔊</i>𝔙 and <i>𝔊𝔖</i>"])
        self.assertEqual((text, spans_of(text, spans, "italic")), ("LXX Vulgate and LXX SyrVer", ["LXX", "LXX SyrVer"]))
        # A combining mark is part of a word: "𝔊̓" is not the siglum.
        self.assertEqual(supplements.render(["𝔊\u0313x"])[0], "𝔊\u0313x")
        # A run with ψ ("ψψ", which the citation reader would take for a
        # book: "Gn 2⁴ (ψψ), 3²³") is not known, and stops.
        with self.assertRaises(supplements.SupplementError):
            supplements.render(["Gn 2<sup>4</sup> (ψψ), 3<sup>23</sup>"])
        # A paragraph after a run moves with the text the run grows into.
        text, _, paragraphs = supplements.render(["cf. 𝔊𝔖", "¶next"])
        self.assertEqual(text[paragraphs[0]:], "next")

    def test_scripts_are_spans(self):
        text, spans, _ = supplements.render(["so כֹּחַ כָּלָה and Ἰαβέ here"])
        self.assertEqual(spans_of(text, spans, "hebrew"), ["כֹּחַ כָּלָה"])
        self.assertEqual([(text[a:b], d) for a, b, k, *d in spans if k == "script"], [("Ἰαβέ", [{"script": "greek"}])])

    def test_bad_markup_stops(self):
        for lines in (["<b>open"], ["</i>"], ["<i><i>x</i></i>"], ["<u>x</u>"], ["mid¶dle"], ["a¬", "¶b"],
                      ["<sub>x</sub>"], ["<u>x</u><b>ok</b>"], ["a¶b <i>c</i>"], ["<b>ok</b><I>x</I>"],
                      ["first<br/>second"], ["Gn 1<sup >2</sup >"]):
            with self.assertRaises(supplements.SupplementError, msg=lines):
                supplements.render(lines)


def cite(**extra):
    row = {"book": "Gn", "chapter": 1, "verse": 2, "chapterEnd": None, "verseEnd": None, "printed": "Gn 1²"}
    row.update(extra)
    return row


def gap(**extra):
    record = {"id": "BDB-1/1", "entry": "BDB-1", "before": "end.", "after": "", "page": 1, "column": "left",
              "text": ["¶<b>Pi.</b> Gn 1<sup>2</sup>"], "join": {"before": "¶", "after": ""},
              "reads": {"A": "a", "B": "b", "compared": "agree"},
              "cites": [cite()]}
    record.update(extra)
    return record


def model(text="x head end.", spans=((0, 1, "hebrew"),), breaks=(), runs=()):
    return {"entries": [{"key": "BDB-1", "text": text, "spans": [list(s) for s in spans], "breaks": list(breaks),
                         "strongsRunIn": [dict(r) for r in runs], "addenda": []}]}


class ApplyTests(unittest.TestCase):
    def test_a_filled_gap_goes_in_at_its_place(self):
        result, applied = supplements.apply(model(), [gap()])
        entry = result["entries"][0]
        self.assertEqual(entry["text"], "x head end. Pi. Gn 1:2")
        self.assertEqual(entry["breaks"], [entry["text"].index("Pi.")])
        self.assertEqual([(entry["text"][a:b], k) for a, b, k, *_ in entry["spans"]],
                         [("x", "hebrew"), ("Pi.", "bold"), ("1:2", "printRef")])
        self.assertEqual(applied, [{"id": "BDB-1/1", "entry": "BDB-1", "at": 11, "length": 11, "start": 12, "end": 22}])
        self.assertEqual(entry["text"][12:22], "Pi. Gn 1:2")

    def test_what_follows_moves(self):
        source = model("x a b c", spans=((0, 1, "hebrew"), (4, 5, "italic")), breaks=(6,), runs=({"at": 4},))
        result, _ = supplements.apply(source, [gap(before="x a", after=" b", text=["new"],
                                                   join={"before": " ", "after": " "})])
        entry = result["entries"][0]
        self.assertEqual(entry["text"], "x a new b c")
        self.assertEqual(entry["spans"], [[0, 1, "hebrew"], [8, 9, "italic"]])
        # A run-in marker at the place marks what follows: it moves too.
        self.assertEqual((entry["breaks"], entry["strongsRunIn"]), ([10], [{"at": 8}]))
        # Joined to the following word, as join.after "" says.
        result, _ = supplements.apply(model("x a b"), [gap(before="x a", after=" b", text=["new"],
                                                           join={"before": " ", "after": ""})])
        self.assertEqual(result["entries"][0]["text"], "x a newb")
        # A paragraph after: the text that follows starts one.
        result, _ = supplements.apply(model("x a b"), [gap(before="x a", after=" b", text=["new"],
                                                           join={"before": " ", "after": "¶"})])
        entry = result["entries"][0]
        self.assertEqual((entry["text"], entry["breaks"]), ("x a new b", [8]))
        # A paragraph starting at the place moves on, unless the supplement
        # itself begins a paragraph.
        result, _ = supplements.apply(model("x a b", breaks=(4,)), [gap(before="x a ", after="b", text=["new"],
                                                                         join={"before": " ", "after": " "})])
        entry = result["entries"][0]
        self.assertEqual((entry["text"], entry["breaks"]), ("x a new b", [8]))
        result, _ = supplements.apply(model("x a b", breaks=(4,)), [gap(before="x a ", after="b", text=["new"],
                                                                         join={"before": "¶", "after": " "})])
        self.assertEqual(result["entries"][0]["breaks"], [4])
        # Which anchor holds the space between the words makes no difference.
        for before, after in (("x a", " b"), ("x a ", "b")):
            result, _ = supplements.apply(model("x a b", breaks=(4,)), [gap(before=before, after=after, text=["¶new"],
                                                                             join={"before": "¶", "after": " "})])
            entry = result["entries"][0]
            self.assertEqual((entry["text"], entry["breaks"]), ("x a new b", [4]), (before, after))
        # Joined to the word before: before the space, whichever anchor holds it.
        for before, after in (("x a", " b"), ("x a ", "b")):
            result, _ = supplements.apply(model("x a b"), [gap(before=before, after=after, text=[", new"],
                                                               join={"before": "", "after": " "})])
            self.assertEqual(result["entries"][0]["text"], "x a, new b", (before, after))
        # A join adds no space the digital text already has, and takes none
        # away (its own double space stays where it was).
        result, _ = supplements.apply(model("x a  b"), [gap(before="x a ", after=" b", text=["new"],
                                                            join={"before": " ", "after": " "})])
        self.assertEqual(result["entries"][0]["text"], "x a  new b")
        result, _ = supplements.apply(model("x (a)"), [gap(before="x (", after="a)", text=["new"],
                                                           join={"before": "", "after": " "})])
        self.assertEqual(result["entries"][0]["text"], "x (new a)")

    def test_open_gaps_change_nothing(self):
        open_gap = {k: v for k, v in gap().items() if k not in ("text", "join", "reads")}
        self.assertEqual(supplements.apply(model(), [open_gap])[0], model())

    def test_refusals(self):
        def refused(source, gaps, message):
            with self.assertRaisesRegex(supplements.SupplementError, message):
                supplements.apply(source, gaps)
        refused(model("x end. end."), [gap()], "occurs 2 times")
        refused(model("x head end.", spans=((0, 1, "hebrew"), (7, 11, "italic"))), [gap(before="end", after=".")],
                "inside a italic span")
        refused(model(), [gap(), gap(id="BDB-1/2")], "at one place")
        refused(model(), [gap(entry="BDB-2")], "does not have")
        refused(model(), [gap(join={"before": "¶", "after": " "})], "nothing follows")
        # An empty after is the entry's end; overlapping occurrences count.
        refused(model("x end. more"), [gap()], "entry's end")
        refused(model("x ababa"), [gap(before="ab", after="a")], "occurs 2 times")
        # One entry's gaps stand in the file as in the text: its citations
        # are their cites in file order.
        later = gap(id="BDB-1/2", before="x head end.", after="", text=["¶later"])
        earlier = gap(before="x", after=" head", text=["early"], join={"before": " ", "after": " "})
        refused(model(), [later, earlier], "not listed in the order")
        # Applied in two batches: the first's witness stays; an entry is
        # supplemented once.
        other = {"entries": model()["entries"] + [dict(model()["entries"][0], key="BDB-2")]}
        first, _ = supplements.apply(other, [gap(id="BDB-2/1", entry="BDB-2")])
        both, _ = supplements.apply(first, [gap()])
        self.assertEqual(sorted(both["supplementCites"]), ["BDB-1", "BDB-2"])
        refused(first, [gap(id="BDB-2/2", entry="BDB-2", before="x", after=" head", text=["early"],
                            join={"before": " ", "after": " "})], "supplemented already")
        result, _ = supplements.apply(model(), [earlier, later])
        blocks = result["supplementCites"]["BDB-1"]
        self.assertEqual([block["gap"] for block in blocks], ["BDB-1/1", "BDB-1/2"])
        # Each witness covers its own fill's text, where it stands at the end.
        text = result["entries"][0]["text"]
        self.assertEqual([text[block["start"]:block["end"]] for block in blocks], ["early", "later"])


class ReadTests(unittest.TestCase):
    def test_the_file_is_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "s.json"
            for document, message in (({"gaps": {}}, "a list"), ({"gaps": [gap(), gap()]}, "twice"),
                                      ({"gaps": [gap(text="x")]}, "printed lines"),
                                      ({"gaps": [gap(join={"before": "x", "after": ""})]}, "join"),
                                      ({"gaps": [{k: v for k, v in gap().items() if k != "reads"}]}, "reads"),
                                      ({"gaps": [gap(reads={"A": "a", "compared": "x"})]}, "two reads"),
                                      ({"gaps": [gap(text=["a", " "])]}, "none empty"),
                                      ({"gaps": [gap(text=["¶a", "<i></i>"])]}, "none empty"),
                                      ({"gaps": [gap(text=["new"])]}, "disagree on a paragraph"),
                                      ({"gaps": [gap(text=["¶new"], join={"before": " ", "after": ""})]},
                                       "disagree on a paragraph"),
                                      ({"gaps": [gap(before=None)]}, "must be text"),
                                      # Its witness: the citations a reader listed from the scan.
                                      ({"gaps": [{k: v for k, v in gap().items() if k != "cites"}]}, "cites"),
                                      ({"gaps": [{k: v for k, v in gap().items() if k != "text"}]}, "without its text"),
                                      ({"gaps": [{k: v for k, v in gap().items() if k not in ("text", "join", "reads")}]},
                                       "without its text"),
                                      ({"gaps": [gap(cites=[dict(cite(), extra=1)])]}, "fields"),
                                      ({"gaps": [gap(cites=[cite(chapter=0)])]}, "a chapter"),
                                      ({"gaps": [gap(cites=[cite(chapter=True)])]}, "a chapter"),
                                      ({"gaps": [gap(cites=[cite(verse="2")])]}, "numbers or null"),
                                      ({"gaps": [gap(cites=[cite(book="")])]}, "abbreviation or null"),
                                      ({"gaps": [gap(cites=[cite(book=None)])]}, "without a book"),
                                      ({"gaps": [gap(cites=[cite(book=None, unlinked="no-such-verse", note="n")])]},
                                       "contextBook"),
                                      ({"gaps": [gap(cites=[cite(contextBook="Ex")])]}, "contextBook"),
                                      ({"gaps": [gap(cites=[cite(unlinked="bad", note="n")])]}, "one of"),
                                      ({"gaps": [gap(cites=[cite(unlinked="no-such-verse")])]}, "says why"),
                                      ({"gaps": [gap(cites=[cite(verse=None)])]}, "chapter-only"),
                                      ({"gaps": [gap(cites=[cite(unlinked="chapter-only", note="n")])]}, "chapter-only"),
                                      ({"gaps": [gap(cites=[cite(chapterEnd=3)])]}, "end chapter")):
                path.write_text(json.dumps(document))
                with self.assertRaisesRegex(supplements.SupplementError, message):
                    supplements.read(path)
            path.write_text(json.dumps({"gaps": [gap()]}))
            gaps, digest = supplements.read(path)
            self.assertEqual((len(gaps), len(digest)), (1, 64))


class PreparedTests(unittest.TestCase):
    def test_a_confirmation_names_where_a_fill_goes(self):
        self.assertNotEqual(supplements.text_digest(gap()), supplements.text_digest(gap(before="other")))
        self.assertNotEqual(supplements.text_digest(gap()), supplements.text_digest(gap(after="other")))
        self.assertNotEqual(supplements.text_digest(gap()), supplements.text_digest(gap(join={"before": "¶", "after": " "})))
        self.assertNotEqual(supplements.text_digest(gap()), supplements.text_digest(gap(text=["¶other"])))
        self.assertEqual(supplements.text_digest(gap()), supplements.text_digest(gap(page=9, reads={})))

    def test_bdb_s_less_than_sign_stays(self):
        self.assertEqual(supplements.render(["Kt (< Qr) and a > b"])[0], "Kt (< Qr) and a > b")

    def test_the_ledger_goes_first(self):
        # The gap's place exists only once the ledger has closed the bracket.
        ledger = [{"entry": "BDB-1", "before": "x (a", "from": "", "after": " end.", "to": ")", "class": "t",
                   "page": 1, "column": "left", "reader": "r", "confidence": "high"}]
        result = supplements.prepared(model("x (a end."), ledger, [gap(before="(a) end.")])
        self.assertEqual(result["entries"][0]["text"], "x (a) end. Pi. Gn 1:2")


class CitationTests(unittest.TestCase):
    def test_a_print_citation_is_read_as_a_tagged_one_with_nothing_to_compare(self):
        text = "go Gn 18:33 and 19:2"
        spans = [[3, 11, "printRef"], [16, 20, "printRef"]]
        counts = Counter()
        citations = lex.read_citations(text, spans, 0, counts)
        self.assertEqual([(c.kind, c.book, c.first, c.aquifer) for c in citations],
                         [("printRef", 1, (18, 33), None), ("printRef", 1, (19, 2), None)])
        self.assertEqual(counts["citations.printRef.spans"], 2)
        # A chapter range takes its own book, not the one cited before.
        text, spans, _ = supplements.render(["Jb 3<sup>3</sup>; Gn 1–2<sup>3</sup>"])
        cited = lex.read_citations(text, spans, 0, Counter())
        self.assertEqual([(c.book, c.first, c.last) for c in cited], [(18, (3, 3), None), (1, (1, 1), (2, 3))])


if __name__ == "__main__":
    unittest.main()
