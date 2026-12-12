#!/usr/bin/env python3
"""Tests for scripts/bdb_aquifer_corrections.py: the corrections ledger."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bdb_aquifer_corrections as corrections  # noqa: E402


def item(entry="BDB-1", before="", frm="", after="", to="", **extra):
    return {"entry": entry, "before": before, "from": frm, "after": after, "to": to, "class": "test",
            "page": 1, "column": "left", "reader": "test", "confidence": "high", **extra}


def model(text, spans=(), breaks=(), runs=()):
    return {"entries": [{"key": "BDB-1", "text": text, "spans": [list(span) for span in spans],
                         "breaks": list(breaks), "strongsRunIn": [dict(run) for run in runs], "addenda": []}]}


def corrected(source, items):
    result, applied = corrections.apply(source, items)
    return result["entries"][0], applied


class SmallestEditTests(unittest.TestCase):
    def test_the_shared_start_and_end_stay(self):
        self.assertEqual(corrections.smallest_edit("3", "3."), (1, 1, "."))
        self.assertEqual(corrections.smallest_edit("(I)", "(1)"), (1, 2, "1"))
        self.assertEqual(corrections.smallest_edit("Qal.", "Qal"), (3, 4, ""))
        self.assertEqual(corrections.smallest_edit("ב:", "b."), (0, 2, "b."))
        # A shared mark after an edited letter is part of the edit ("Ṭ̄" to "ṭ̄").
        self.assertEqual(corrections.smallest_edit("Ṭ\u0304", "ṭ\u0304"), (0, 2, "ṭ\u0304"))


class ApplyTests(unittest.TestCase):
    def test_an_insertion_moves_what_follows_and_not_a_span_ending_there(self):
        source = model("x (a b 2. c", spans=[(3, 4, "italic"), (5, 6, "bold"), (7, 9, "bold")],
                       breaks=[7], runs=[{"at": 10}])
        entry, applied = corrected(source, [item(before="(a ", frm="", after="b 2", to=")")])
        # The edit is the closer after "b": the bold "b" ends there, so it stays outside.
        entry2, _ = corrected(source, [item(before="(a b", frm="", after=" 2.", to=")")])
        self.assertEqual(entry2["text"], "x (a b) 2. c")
        self.assertEqual(entry2["spans"], [[3, 4, "italic"], [5, 6, "bold"], [8, 10, "bold"]])
        self.assertEqual(entry2["breaks"], [8])
        self.assertEqual(entry2["strongsRunIn"], [{"at": 11}])
        # An insertion at a span's start goes before it.
        self.assertEqual(entry["text"], "x (a )b 2. c")
        self.assertEqual(entry["spans"], [[3, 4, "italic"], [6, 7, "bold"], [8, 10, "bold"]])
        self.assertEqual(applied, [{"entry": "BDB-1", "at": 5, "from": "", "to": ")", "class": "test", "page": 1}])

    def test_a_same_length_edit_moves_nothing_but_drops_hebrew_read_for_latin(self):
        source = model("א a. ב: be set", spans=[(0, 1, "hebrew"), (2, 4, "bold"), (5, 6, "hebrew"), (8, 14, "italic")])
        entry, _ = corrected(source, [item(before="a. ", frm="ב:", after=" be", to="b.", bold=True)])
        self.assertEqual(entry["text"], "א a. b. be set")
        self.assertEqual(entry["spans"], [[0, 1, "hebrew"], [2, 4, "bold"], [5, 7, "bold"], [8, 14, "italic"]])
        # The shared period is outside the smallest edit, but the Hebrew span
        # over "ב." still goes.
        source = model("א a. ב. be", spans=[(0, 1, "hebrew"), (5, 7, "hebrew")])
        entry, _ = corrected(source, [item(before="a. ", frm="ב.", after=" be", to="b.", bold=True)])
        self.assertEqual(entry["spans"], [[0, 1, "hebrew"], [5, 7, "bold"]])
        # A Latin span inside a same-length edit stays.
        entry, _ = corrected(model("x (I) y", spans=[(2, 5, "bold")]), [item(before="x ", frm="(I)", to="(1)")])
        self.assertEqual((entry["text"], entry["spans"]), ("x (1) y", [[2, 5, "bold"]]))

    def test_a_shorter_edit_shrinks_the_span_round_it(self):
        entry, _ = corrected(model("—Qal. Pf. x", spans=[(1, 5, "bold"), (6, 9, "italic")]),
                             [item(before="—", frm="Qal.", after=" Pf", to="Qal")])
        self.assertEqual(entry["text"], "—Qal Pf. x")
        self.assertEqual(entry["spans"], [[1, 4, "bold"], [5, 8, "italic"]])
        # A deletion at a span's start keeps the start.
        entry, _ = corrected(model("xabcd!", spans=[(1, 5, "bold")]), [item(before="x", frm="ab", after="cd", to="")])
        self.assertEqual((entry["text"], entry["spans"]), ("xcd!", [[1, 3, "bold"]]))

    def test_bold_replaces_an_italic_span_inside_the_corrected_words(self):
        entry, _ = corrected(model(";—Qal Pf.", spans=[(2, 5, "italic"), (6, 9, "italic")]),
                             [item(before=";—", frm="Qal", after=" Pf", to="Qal", bold=True)])
        self.assertEqual(entry["spans"], [[2, 5, "bold"], [6, 9, "italic"]])

    def test_a_bold_correction_joins_the_bold_it_meets(self):
        entry, _ = corrected(model("x 1 go", spans=[(2, 3, "bold")]),
                             [item(before="x ", frm="1", after=" go", to="1.", bold=True)])
        self.assertEqual((entry["text"], entry["spans"]), ("x 1. go", [[2, 4, "bold"]]))

    def test_a_bold_correction_joins_bold_ending_where_it_starts(self):
        entry, _ = corrected(model("1 a", spans=[(0, 1, "bold")]), [item(before="1", frm="", after=" a", to=".", bold=True)])
        self.assertEqual((entry["text"], entry["spans"]), ("1. a", [[0, 2, "bold"]]))

    def test_a_bold_correction_joins_a_run_of_bold_spans(self):
        entry, _ = corrected(model("12 a", spans=[(0, 1, "bold"), (1, 2, "bold")]),
                             [item(before="12", frm="", after=" a", to=".", bold=True)])
        self.assertEqual((entry["text"], entry["spans"]), ("12. a", [[0, 3, "bold"]]))

    def test_another_script_is_only_replaced_whole_by_latin(self):
        # A Latin letter outside the plainest ranges ("ḳ").
        entry, _ = corrected(model("א x ב. y", spans=[(0, 1, "hebrew"), (4, 6, "hebrew")]),
                             [item(before="x ", frm="ב.", after=" y", to="ḳ.")])
        self.assertEqual(entry["spans"], [[0, 1, "hebrew"]])
        refusals = [
            # Hebrew to Hebrew, and Hebrew left in "to".
            (model("א בגד x", spans=[(0, 1, "hebrew"), (2, 5, "hebrew")]), item(before="ב", frm="ג", after="ד", to="ז")),
            (model("א x א ב. y", spans=[(0, 1, "hebrew"), (4, 5, "hebrew"), (6, 8, "hebrew")]),
             item(before="x ", frm="א ב.", after=" y", to="א b.")),
            # Part of a span, Latin and Hebrew then mixed.
            (model("א x בג y", spans=[(0, 1, "hebrew"), (4, 6, "hebrew")]), item(before="x ב", frm="ג", after=" y", to="g")),
            # A same-length edit reaching past the span ("ב," to "1ג").
            (model("א x ב, y", spans=[(0, 1, "hebrew"), (4, 5, "hebrew")]), item(before="x ", frm="ב,", after=" y", to="1ג")),
            # Greek read as Hebrew.
            (model("א x β y", spans=[(0, 1, "hebrew"), (4, 5, "script", {"script": "greek"})]),
             item(before="x ", frm="β", after=" y", to="ג")),
        ]
        for source, refused in refusals:
            with self.assertRaisesRegex(corrections.CorrectionError, "touches a (hebrew|script) span|another script"):
                corrections.apply(source, [refused])
        # Untagged: a point inserted beside a Hebrew span, Greek with no span.
        with self.assertRaisesRegex(corrections.CorrectionError, "writes another script"):
            corrections.apply(model("א x", spans=[(0, 1, "hebrew")]), [item(frm="א", after=" x", to="אְ")])
        with self.assertRaisesRegex(corrections.CorrectionError, "changes another script"):
            corrections.apply(model("א x ω y", spans=[(0, 1, "hebrew")]), [item(before="x ", frm="ω", after=" y", to="o")])
        # Untagged Greek beside a tagged span the item reads whole.
        with self.assertRaisesRegex(corrections.CorrectionError, "changes another script"):
            corrections.apply(model("א x Σαραγ̄ω y", spans=[(0, 1, "hebrew"), (4, 9, "script", {"script": "greek"})]),
                              [item(before="x ", frm="Σαραγ̄ω", after=" y", to="Saragō")])
        # A Syriac vowel, and a Latin combining mark, after another script's letter.
        with self.assertRaisesRegex(corrections.CorrectionError, "writes another script"):
            corrections.apply(model("א x ܐܒ y", spans=[(0, 1, "hebrew"), (4, 6, "script", {"script": "syriac"})]),
                              [item(before="x ܐܒ", frm="", after=" y", to="ܶ")])
        with self.assertRaisesRegex(corrections.CorrectionError, "marks another script"):
            corrections.apply(model("א x ב y", spans=[(0, 1, "hebrew"), (4, 5, "hebrew")]),
                              [item(before="x ב", frm="", after=" y", to="\u0304")])
        # Bold over Hebrew kept in a shortened item, and over untagged Greek.
        with self.assertRaisesRegex(corrections.CorrectionError, "covers another script"):
            corrections.apply(model("א —Qal. Pf. ב y", spans=[(0, 1, "hebrew"), (12, 13, "hebrew")]),
                              [item(before="—", frm="Qal. Pf. ב", after=" y", to="Qal Pf. ב", bold=True)])
        with self.assertRaisesRegex(corrections.CorrectionError, "covers another script"):
            corrections.apply(model("א x ω y", spans=[(0, 1, "hebrew")]), [item(before="x ", frm="ω", after=" y", to="ω", bold=True)])
        # A mark on a Greek letter is Greek: neither removed nor added to.
        greek = model("א x Σαραγ̄ω y", spans=[(0, 1, "hebrew")])
        with self.assertRaisesRegex(corrections.CorrectionError, "changes another script"):
            corrections.apply(greek, [item(before="Σαραγ", frm="\u0304", after="ω", to="")])
        with self.assertRaisesRegex(corrections.CorrectionError, "marks another script"):
            corrections.apply(greek, [item(before="Σαραγ\u0304", frm="", after="ω", to="\u0301")])
        # Nor does an edit pass a mark to another letter: deleting "u" in
        # "aχu̇", "Σαραγ" before the macron read as "Sarag".
        with self.assertRaisesRegex(corrections.CorrectionError, "parts a mark"):
            corrections.apply(model("א aχu\u0307 y", spans=[(0, 1, "hebrew")]), [item(before="aχ", frm="u", after="\u0307 y", to="")])
        with self.assertRaisesRegex(corrections.CorrectionError, "parts a mark"):
            corrections.apply(model("א x Σαραγ̄ω y", spans=[(0, 1, "hebrew"), (4, 9, "script", {"script": "greek"})]),
                              [item(before="x ", frm="Σαραγ", after="\u0304ω", to="Sarag")])
        # A tagged span goes only for a Latin reading with a letter in it.
        for to in ("", "."):
            with self.assertRaisesRegex(corrections.CorrectionError, "touches a hebrew span|another script"):
                corrections.apply(model("א x ב: y", spans=[(0, 1, "hebrew"), (4, 5, "hebrew")]),
                                  [item(before="x ", frm="ב:", after=" y", to=to)])
        # Bold over Hebrew, or over a citation, with the text the same.
        with self.assertRaisesRegex(corrections.CorrectionError, "covers another script"):
            corrections.apply(model("א x בג y", spans=[(0, 1, "hebrew"), (4, 6, "hebrew")]),
                              [item(before="x ", frm="בג", after=" y", to="בג", bold=True)])
        with self.assertRaisesRegex(corrections.CorrectionError, "covers another script"):
            corrections.apply(model("א Gn 1:1 y", spans=[(0, 1, "hebrew"), (2, 8, "ref", {"start": "01001001"})]),
                              [item(before="א ", frm="Gn", after=" 1", to="Gn", bold=True)])

    def test_latin_with_a_combining_mark_drops_the_hebrew_it_replaces(self):
        entry, _ = corrected(model("א x בּ y", spans=[(0, 1, "hebrew"), (4, 6, "hebrew")]),
                             [item(before="x ", frm="בּ", after=" y", to="b\u0304")])
        self.assertEqual((entry["text"], entry["spans"]), ("א x b\u0304 y", [[0, 1, "hebrew"]]))

    def test_edits_find_their_places_in_the_uncorrected_text(self):
        # The second item's passage includes the first item's place.
        entry, applied = corrected(model("1 2 3"), [item(before="1", frm="", after=" 2", to="."),
                                                   item(before="1 2", frm="", after=" 3", to=".")])
        self.assertEqual(entry["text"], "1. 2. 3")
        self.assertEqual([a["at"] for a in applied], [1, 3])
        # The later insertion would break the earlier one's passage in the
        # corrected text (BDB-1607: a closer, then the lost "2 Ch").
        entry, _ = corrected(model("ff. 13:2"), [item(before="ff.", frm="", after=" 13", to=")"),
                                                item(before="ff. ", frm="", after="13", to="2 Ch ")])
        self.assertEqual(entry["text"], "ff.) 2 Ch 13:2")

    def test_the_model_given_is_not_changed(self):
        source = model("a b")
        corrections.apply(source, [item(before="a", frm="", after=" b", to=".")])
        self.assertEqual(source["entries"][0]["text"], "a b")


class RefusalTests(unittest.TestCase):
    def assertRefused(self, source, items, message):
        with self.assertRaisesRegex(corrections.CorrectionError, message):
            corrections.apply(source, items)

    def test_a_passage_must_occur_once(self):
        self.assertRefused(model("a b a b"), [item(before="a", frm="", after=" b", to=".")], "occurs 2 times")
        self.assertRefused(model("a b"), [item(before="c", frm="", to=".")], "occurs 0 times")
        # Overlapping occurrences count: "aa" starts twice in "aaa".
        self.assertRefused(model("aaa"), [item(frm="aa", to="b")], "occurs 2 times")

    def test_a_citation_is_never_touched(self):
        source = model("Gn 1:2 x", spans=[(0, 6, "ref", {"start": "01001002"})])
        self.assertRefused(source, [item(before="Gn ", frm="1:2", after=" x", to="1:3")], "touches a ref span")
        self.assertRefused(source, [item(before="Gn 1", frm="", after=":2", to=")")], "touches a ref span")
        # Straight after a citation is outside it.
        entry, _ = corrected(source, [item(before="1:2", frm="", after=" x", to=")")])
        self.assertEqual(entry["spans"], [[0, 6, "ref", {"start": "01001002"}]])

    def test_an_edit_may_not_cut_a_span_or_fall_inside_hebrew(self):
        self.assertRefused(model("ab cd", spans=[(1, 4, "italic")]), [item(frm="ab ", after="cd", to="x")],
                           "cuts a italic span")
        self.assertRefused(model("א אב x", spans=[(0, 1, "hebrew"), (2, 4, "hebrew")]),
                           [item(before="א א", frm="", after="ב", to=")")], "touches a hebrew span")
        # A span read for Latin must lie within the item's words.
        self.assertRefused(model("א בג. x", spans=[(0, 1, "hebrew"), (2, 5, "hebrew")]),
                           [item(before="א ", frm="בג", after=". x", to="bg")], "changes another script")

    def test_the_headword_and_a_paragraph_s_space_are_never_touched(self):
        self.assertRefused(model("אב x", spans=[(0, 2, "hebrew")]), [item(frm="אב", after=" x", to="ab")],
                           "touches the headword")
        self.assertRefused(model("old new", breaks=[4]), [item(before="old", frm=" ", after="new", to="-")],
                           "paragraph's space")
        entry, _ = corrected(model("old new", breaks=[4]), [item(before="old ", frm="", after="new", to="(")])
        self.assertEqual((entry["text"], entry["breaks"]), ("old (new", [4]))

    def test_overlapping_edits_stop_the_run(self):
        self.assertRefused(model("abc"), [item(frm="ab", after="c", to="x"), item(before="a", frm="bc", to="y")],
                           "overlap")
        self.assertRefused(model("ab"), [item(before="a", frm="", after="b", to="."),
                                         item(before="a", frm="", after="b", to=",")], "overlap")
        # A bold item covers all its words: an insertion between them overlaps.
        self.assertRefused(model("xab y"), [item(before="x", frm="ab", after=" y", to="Ab", bold=True),
                                           item(before="xa", frm="", after="b y", to="-")], "overlap")
        # Items side by side whose smallest edits are insertions at one place.
        self.assertRefused(model("ab"), [item(frm="a", after="b", to="a!"), item(before="a", frm="b", to="?b")],
                           "meet")
        # So does an insertion where a replacement starts.
        self.assertRefused(model("xab"), [item(before="x", frm="ab", to="cd"),
                                         item(before="x", frm="", after="ab", to="(")], "overlap")

    def test_an_unknown_entry_stops_the_run(self):
        self.assertRefused(model("a"), [item(entry="BDB-2", before="a", to=".")], "does not have")

    def test_the_ledger_file_is_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            broken = item(before="a", to=".")
            del broken["page"]
            path.write_text(json.dumps({"corrections": [broken]}))
            with self.assertRaisesRegex(corrections.CorrectionError, "missing \\['page'\\]"):
                corrections.load(path)
            path.write_text(json.dumps({"corrections": [item(before="a", frm="b", to="b")]}))
            with self.assertRaisesRegex(corrections.CorrectionError, "changes nothing"):
                corrections.load(path)
            path.write_text(json.dumps({"corrections": {}}))
            with self.assertRaisesRegex(corrections.CorrectionError, "must be a list"):
                corrections.load(path)
            path.write_text(json.dumps({"corrections": [item(before="a", frm="b", to="b", bold="false")]}))
            with self.assertRaisesRegex(corrections.CorrectionError, "wrong type"):
                corrections.load(path)
            path.write_text(json.dumps({"corrections": [item(before=None, frm="b", to="c")]}))
            with self.assertRaisesRegex(corrections.CorrectionError, "wrong type"):
                corrections.load(path)
            for field, value in (("page", True), ("page", "12"), ("page", 0), ("column", 1), ("column", "middle"),
                                 ("printShows", {}), ("readId", None), ("notes", 3)):
                path.write_text(json.dumps({"corrections": [item(before="a", frm="b", to="c", **{field: value})]}))
                with self.assertRaisesRegex(corrections.CorrectionError, f"wrong type or value for \\['{field}'\\]"):
                    corrections.load(path)


class LedgerFileTests(unittest.TestCase):
    def test_every_item_is_a_confident_read_of_a_page(self):
        items = corrections.load()
        self.assertTrue(items)
        for number, entry in enumerate(items):
            self.assertEqual(entry["confidence"], "high", number)
            self.assertIn(entry["column"], ("left", "right"), number)
            self.assertIs(type(entry["page"]), int, number)
            self.assertTrue(1 <= entry["page"] <= 1200, number)
            self.assertRegex(entry["entry"], r"^BDB-\d+$")


if __name__ == "__main__":
    unittest.main()
