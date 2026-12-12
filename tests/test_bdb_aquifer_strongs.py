import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))

import bdb_aquifer_source as bdb  # noqa: E402
import bdb_aquifer_strongs as strongs  # noqa: E402

# Synthetic entries and Open Scriptures files in the real shapes. The pinned
# tests at the end read the real pinned sources and are skipped without them.


def entry(key, page, letters, language="hebrew", numbers=(), points=(), text=""):
    return strongs.Entry(key, language, page, set(letters), list(numbers), set(points),
                         strongs.opening_bigrams(text))


def item(key, number, page, headword, text, numbers=(), language="hebrew", run_in=()):
    """A source-model entry."""
    return {"key": key, "entry": number, "page": page, "language": language, "headword": headword,
            "strongs": list(numbers), "strongsRunIn": [{"numbers": list(n)} for n in run_in],
            "text": text, "spans": []}


HEADER = ('<?xml version="1.0" encoding="UTF-8"?>\n<{root} xmlns="http://openscriptures.github.com/morphhb/namespace" '
          'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n')


def bdb_xml(parts):
    """parts: [(lang, [(id, page, body)])]."""
    out = [HEADER.format(root="lexicon")]
    for number, (lang, entries) in enumerate(parts):
        out.append(f'<part id="p{number}" xml:lang="{lang}"><section id="s{number}">')
        for bdb_id, page, body in entries:
            out.append(f'<entry id="{bdb_id}">{body}\n<status p="{page}">done</status>\n</entry>')
        out.append("</section></part>")
    return "".join(out) + "</lexicon>\n"


def index_xml(pairs):
    out = [HEADER.format(root="index"), '<part xml:lang="heb">']
    for number, (bdb_id, strong) in enumerate(pairs):
        attribute = f' strong="{strong}"' if strong is not None else ""
        out.append(f'<entry id="e{number}"><w>x</w><xref bdb="{bdb_id}"{attribute}/></entry>')
    return "".join(out) + "</part></index>\n"


def strongs_xml(languages):
    out = [HEADER.format(root="lexicon")]
    for number, lang in languages.items():
        out.append(f'<entry id="H{number}"><w xml:lang="{lang}">x</w></entry>')
    return "".join(out) + "</lexicon>\n"


def write_open_scriptures(directory, parts, pairs, languages):
    directory = Path(directory)
    (directory / "BrownDriverBriggs.xml").write_text(bdb_xml(parts), encoding="utf-8")
    (directory / "LexicalIndex.xml").write_text(index_xml(pairs), encoding="utf-8")
    (directory / "HebrewStrong.xml").write_text(strongs_xml(languages), encoding="utf-8")
    return directory


class ReadingTests(unittest.TestCase):
    def test_open_scriptures_entries_by_part_page_and_heading(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "b.xml"
            path.write_text(bdb_xml([
                ("heb", [("a.aa.aa", 1, "<w>אָב</w> n.m. father, a word long enough to push "
                                        "the next word past the head <w>בֵּן</w>")]),
                ("arc", [("xa.aa.aa", 1079, "<w>אַב</w> n.m. father")])]), encoding="utf-8")
            first, second = strongs.read_open_scriptures_bdb(path)
        self.assertEqual((first.key, first.language, first.page, first.letters, first.points),
                         ("a.aa.aa", "hebrew", 1, {"אב"}, {"אָב"}))
        self.assertEqual((second.language, second.page), ("aramaic", 1079))
        self.assertEqual((first.root, second.root), (False, False))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "b.xml"
            path.write_text(bdb_xml([("heb", [("a.ab.aa", 1, "<w>אבב</w> (fresh)")])]).replace(
                '<entry id="a.ab.aa">', '<entry id="a.ab.aa" type="root">'), encoding="utf-8")
            self.assertTrue(strongs.read_open_scriptures_bdb(path)[0].root)
        self.assertFalse(any("done" in pair for pair in first.bigrams))
        self.assertEqual(first.bigrams, strongs.opening_bigrams(
            "אָב n.m. father, a word long enough to push the next word past the head בֵּן"))

    def test_open_scriptures_errors(self):
        bad = {
            "language": bdb_xml([("grc", [("a", 1, "<w>א</w>")])]),
            "page": bdb_xml([("heb", [("a", "x", "<w>א</w>")])]),
            "id": bdb_xml([("heb", [("a", 1, "<w>א</w>"), ("a", 1, "<w>ב</w>")])]),
        }
        for name, text in bad.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "b.xml"
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(strongs.MappingError):
                    strongs.read_open_scriptures_bdb(path)

    def test_the_index_keeps_numbers_and_sets_prefix_codes_aside(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "i.xml"
            path.write_text(index_xml([("a.aa.ab", "3"), ("a.ae.ab", "1"), ("a.ae.ab", "1"), ("b.aa.aa", "b"),
                                       ("a.aa.aa", None), ("a.af.aa", "1")]), encoding="utf-8")
            pairs, other = strongs.read_index(path)
        self.assertEqual(pairs, {3: ["a.aa.ab"], 1: ["a.ae.ab", "a.af.aa"]})
        self.assertEqual(other, [{"strong": "b", "bdb": "b.aa.aa"}])

    def test_model_entries_carry_leading_and_run_in_numbers_once(self):
        model = {"entries": [item("BDB-2", 2, 5, "בֵּן", "n.m. son", [1121], run_in=[[1121, 1123]]),
                             item("BDB-1", 1, 5, "אָב", "n.m. father", [1])]}
        first, second = strongs.model_entries(model)
        self.assertEqual((first.key, second.key), ("BDB-1", "BDB-2"))
        self.assertEqual(second.strongs, [1121, 1123])
        self.assertEqual(second.letters, {"בנ"})

    def test_pages_out_of_order_are_mended(self):
        run = [entry("a", 350, ["א"]), entry("b", 301, ["ב"]), entry("c", 351, ["ג"]),
               entry("d", 352, ["ד"]), entry("e", 900, ["ה"]), entry("f", 353, ["ו"]),
               entry("x", 9, ["ז"], language="aramaic"), entry("y", 10, ["ח"], language="aramaic"),
               entry("w", 8, ["ט"], language="aramaic")]
        mended = strongs.mend_pages(run)
        # Each section by itself: the Aramaic appendix starts its own run.
        self.assertEqual(mended, [{"id": "b", "printed": 301, "read": 350}, {"id": "e", "printed": 900, "read": 352},
                                  {"id": "w", "printed": 8, "read": 10}])
        self.assertEqual([e.page for e in run], [350, 350, 351, 352, 352, 353, 9, 10, 10])


class AlignmentTests(unittest.TestCase):
    def test_one_apart(self):
        self.assertTrue(strongs.one_apart("צמח", "חמח"))
        self.assertTrue(strongs.one_apart("אבנר", "אבר"))
        self.assertFalse(strongs.one_apart("אב", "אג"))
        self.assertFalse(strongs.one_apart("אבגד", "אבהו"))
        self.assertFalse(strongs.one_apart("אבג", "אבגדה"))

    def test_likeness(self):
        self.assertEqual(strongs.likeness(entry("a", 1, ["אב", "גד"]), entry("b", 1, ["גד"])), "same")
        self.assertEqual(strongs.likeness(entry("a", 1, ["צמח"]), entry("b", 1, ["חמח"])), "near")
        self.assertEqual(strongs.likeness(entry("a", 1, ["אב"]), entry("b", 1, ["גד"])), "other")

    def test_an_entry_either_side_lacks_is_left_out(self):
        ours = [entry("1", 1, ["אב"]), entry("2", 1, ["גד"]), entry("3", 2, ["הו"])]
        theirs = [entry("x", 1, ["אב"]), entry("stub", 1, ["זח"]), entry("y", 1, ["גד"]), entry("z", 2, ["הו"])]
        self.assertEqual(strongs.align(ours, theirs), [(0, 0), (1, 2), (2, 3)])
        self.assertEqual(strongs.align(theirs, ours), [(0, 0), (2, 1), (3, 2)])

    def test_pairs_only_within_a_page(self):
        ours = [entry("1", 10, ["אב"], text="n.m. father")]
        self.assertEqual(strongs.align(ours, [entry("x", 12, ["אב"], text="n.m. father")]), [])
        self.assertEqual(strongs.align(ours, [entry("x", 11, ["אב"], text="n.m. father")]), [(0, 0)])

    def test_pointing_and_opening_text_choose_between_homographs(self):
        ours = [entry("root", 5, ["הוד"], text="of foll"), entry("1", 5, ["הוד"], text="n.pr.m. splendour vigour")]
        theirs = [entry("x", 5, ["הוד"], text="n.pr.m. splendour, vigour, a man")]
        self.assertEqual(strongs.align(ours, theirs), [(1, 0)])
        ours = [entry("1", 5, ["אב"], points=["אַב"]), entry("2", 5, ["אב"], points=["אֵב"])]
        self.assertEqual(strongs.align(ours, [entry("x", 5, ["אב"], points=["אֵב"])]), [(1, 0)])

    def test_a_bare_root_of_ours_pairs_only_with_a_root(self):
        ours = [entry("root", 788, ["ערב"], text="(of foll.; cf. Ar. be black, crow"),
                entry("noun", 788, ["ערב"], points=["עֹרֵב"], text="n.m. Lv 11:15 raven; Gn 8:7 (J)")]
        ours[0].root = True
        theirs = [entry("stub", 788, ["ערב"], text="new"), entry("raven", 788, ["ערב"], points=["עֹרֵב"], text="n.m. raven"),
                  entry("name", 788, ["ערב"], points=["עֹרֵב"], text="n.pr.m. raven, a Midianite prince")]
        theirs[0].root = True
        self.assertEqual(strongs.align(ours, theirs), [(0, 0), (1, 1)])
        theirs[0].root = False
        self.assertNotIn((0, 0), strongs.align(ours, theirs))
        model = {"entries": [item("BDB-1", 1, 1, "ערב", "VI. ערב(√ of foll.; cf. Ar."),
                             item("BDB-2", 2, 1, "עֹרֵב", "† עֹרֵב n.m. raven")]}
        self.assertEqual([e.root for e in strongs.model_entries(model)], [True, False])

    def test_pages_that_go_back_are_an_error(self):
        with self.assertRaises(strongs.MappingError):
            strongs.align([entry("1", 2, ["א"]), entry("2", 1, ["ב"])], [entry("x", 1, ["א"])])
        with self.assertRaises(strongs.MappingError):
            strongs.align([entry("1", 1, ["א"])], [entry("x", 2, ["א"]), entry("y", 1, ["ב"])])

    def test_between_pairs_like_gaps_on_one_page(self):
        ours = [entry(str(k), page, ["א"]) for k, page in enumerate([1, 1, 1, 1, 2, 2, 3, 3])]
        theirs = [entry(str(k), page, ["ב"]) for k, page in enumerate([1, 1, 1, 1, 2, 2, 3, 3, 3])]
        pairs = [(0, 0), (3, 3), (4, 4), (6, 6)]
        # 1-2 with 1-2 (same pages); 5 with 5; 7 alone against 7-8: not like.
        self.assertEqual(strongs.between(ours, theirs, pairs), [(1, 1), (2, 2), (5, 5)])
        theirs[2].page = 2
        self.assertEqual(strongs.between(ours, theirs, pairs), [(5, 5)])
        self.assertEqual(strongs.between(ours[:3], theirs[:3], []), [])
        # Three on each side: not paired.
        ours3 = [entry(str(k), 1, ["א"]) for k in range(5)]
        theirs3 = [entry(str(k), 1, ["ב"]) for k in range(5)]
        self.assertEqual(strongs.between(ours3, theirs3, [(0, 0), (4, 4)]), [])
        # A bare root of ours is not paired with an entry that is not a root.
        ours[5].root = True
        self.assertEqual(strongs.between(ours, theirs, pairs), [])

    def test_between_pairs_one_with_the_like_one_of_two(self):
        ours = [entry("A", 1, ["אב"], text="n.m. one"), entry("pointer", 1, ["גד"], text="Psalm reign vi"),
                entry("garbled", 1, ["זזז"], text="n.m. thought; sf. Am, read prob."), entry("D", 1, ["הו"], text="n.m. four")]
        theirs = [entry("a", 1, ["אב"], text="n.m. one"), entry("x", 1, ["שח"], text="n.m. thought; sf. Am ref"),
                  entry("d", 1, ["הו"], text="n.m. four")]
        pairs = [(0, 0), (3, 2)]
        self.assertEqual(strongs.between(ours, theirs, pairs), [(2, 1)])
        self.assertEqual(strongs.between(theirs, ours, [(0, 0), (2, 3)]), [(1, 2)])
        # Not when both are alike, nor when neither is.
        ours[1] = entry("pointer", 1, ["גד"], text="n.m. thought; sf. Am, read")
        self.assertEqual(strongs.between(ours, theirs, pairs), [])
        ours[1] = entry("pointer", 1, ["גד"], text="Psalm reign vi")
        ours[2] = entry("garbled", 1, ["זזז"], text="vb. Qal Pf. Impf")
        self.assertEqual(strongs.between(ours, theirs, pairs), [])
        ours[2] = entry("garbled", 2, ["זזז"], text="n.m. thought; sf. Am, read prob.")
        self.assertEqual(strongs.between(ours, theirs, pairs), [])

    def test_which_pairs_are_kept(self):
        def e(key, page, letters):
            return entry(key, page, letters, text=f"n.m. word {key.lower()}")
        ours = [e("A", 1, ["אבג"]), e("B", 1, ["דהו"]), e("C", 2, ["זחט"]), e("D", 3, ["יכל"]),
                e("E", 4, ["מנס"]), e("F", 4, ["עפצ"]), e("G", 5, ["קרש"])]
        theirs = [e("a", 1, ["אבג"]), e("b", 1, ["דהז"]), e("c", 2, ["זחט"]), e("d", 2, ["יכנ"]),
                  e("e", 4, ["מנס"]), e("f", 4, ["שתא"]), e("g", 5, ["קרש"])]
        counts = Counter()
        matched = strongs.matched_entries(ours, theirs, counts)
        # b near on its page; d near a page off between two kept same pairs;
        # f other on its page.
        self.assertEqual(matched, {"a": "A", "b": "B", "c": "C", "d": "D", "e": "E", "f": "F", "g": "G"})
        # Without like neighbours: b, on its page, is kept; d, a page off, not.
        theirs[0] = e("a", 1, ["פפפ"])
        theirs[4] = e("e", 4, ["פפפ"])
        counts = Counter()
        matched = strongs.matched_entries(ours, theirs, counts)
        self.assertEqual((matched.get("b"), matched.get("d")), ("B", None))
        self.assertEqual(counts["alignment.hebrew.pairs.near.dropped"], 1)

    def test_entries_align_leaves_out_on_both_sides_are_paired_on_one_page(self):
        ours = [entry("A", 1, ["אבג"], text="n.m. one"), entry("B", 1, ["דהו"], text="xx zz"),
                entry("C", 1, ["זחט"], text="n.m. three")]
        theirs = [entry("a", 1, ["אבג"], text="n.m. one"), entry("b", 1, ["שתא"], text="qq ww"),
                  entry("c", 1, ["זחט"], text="n.m. three")]
        self.assertEqual(strongs.align(ours, theirs), [(0, 0), (2, 2)])
        counts = Counter()
        self.assertEqual(strongs.matched_entries(ours, theirs, counts), {"a": "A", "b": "B", "c": "C"})
        self.assertEqual(counts["alignment.hebrew.pairs.other"], 1)


def mapping_entries(*specs):
    return [entry(key, 1, ["א"], language=language, numbers=numbers) for key, language, numbers in specs]


class MappingTests(unittest.TestCase):
    def build(self, ours, index, matched, groups=None):
        counts = Counter()
        mapping, details = strongs.build_mapping(ours, index, matched, counts, groups)
        return mapping, details, counts

    def test_the_four_classes_and_the_index_winning(self):
        ours = mapping_entries(("BDB-1", "hebrew", [1]), ("BDB-2", "hebrew", [2]), ("BDB-3", "hebrew", [3, 2]),
                               ("BDB-4", "hebrew", [4]), ("BDB-5", "aramaic", [6]))
        index = {1: ["a"], 2: ["b"], 3: ["d"], 5: ["e"], 6: ["lost"], 7: ["lost"], 8: ["c"]}
        matched = {"a": "BDB-1", "b": "BDB-2", "c": "BDB-3", "d": "BDB-5", "e": "BDB-4"}
        mapping, details, counts = self.build(ours, index, matched)
        self.assertEqual(mapping, {"H1": ["BDB-1"], "H2": ["BDB-2"], "H3": ["BDB-5"], "H4": ["BDB-4"],
                                   "H5": ["BDB-4"], "H6": ["BDB-5"], "H8": ["BDB-3"]})
        self.assertEqual(details["classes"], {1: "bothAgree", 2: "conflict", 3: "conflict", 4: "sourceOnly",
                                              5: "indexOnly", 6: "sourceOnly", 8: "indexOnly"})
        self.assertEqual(details["conflicts"], [
            {"strong": "H2", "index": ["BDB-2"], "source": ["BDB-2", "BDB-3"], "kind": "overlap"},
            {"strong": "H3", "index": ["BDB-5"], "source": ["BDB-3"], "kind": "disjoint"}])
        self.assertEqual(details["sourceOnly"], [
            {"strong": "H4", "source": ["BDB-4"], "why": "not in the index", "indexEntries": []},
            {"strong": "H6", "source": ["BDB-5"], "why": "index entry unmatched", "indexEntries": ["lost"]}])
        self.assertEqual(details["indexPairsLost"], {"H6": ["lost"], "H7": ["lost"]})
        self.assertEqual({k: v for k, v in counts.items() if k.startswith(("strongs.", "mapping."))}, {
            "strongs.bothAgree": 1, "strongs.conflict": 2, "strongs.conflict.overlap": 1,
            "strongs.conflict.disjoint": 1, "strongs.indexOnly": 2, "strongs.sourceOnly": 2,
            "strongs.sourceOnly.not in the index": 1, "strongs.sourceOnly.index entry unmatched": 1,
            "mapping.numbers": 7, "mapping.pairs": 7, "mapping.pairs.aramaicEntries": 2})

    def test_targets_in_printed_order_and_partly_matched_index_pairs(self):
        ours = mapping_entries(("BDB-9", "hebrew", []), ("BDB-10", "hebrew", []), ("BDB-11", "hebrew", [9]))
        mapping, details, _ = self.build(ours, {9: ["c", "lost", "a"]}, {"a": "BDB-9", "c": "BDB-11"})
        self.assertEqual(mapping, {"H9": ["BDB-9", "BDB-11"]})
        self.assertEqual(details["classes"], {9: "conflict"})
        self.assertEqual(details["indexPairsLost"], {"H9": ["lost"]})

    def test_a_split_printed_entry_is_one_target(self):
        ours = mapping_entries(("BDB-1", "hebrew", []), ("BDB-2", "hebrew", [5]), ("BDB-3", "hebrew", []))
        groups = {"BDB-1": ["BDB-1", "BDB-2"], "BDB-2": ["BDB-1", "BDB-2"]}
        mapping, details, _ = self.build(ours, {4: ["b"], 5: ["a"]}, {"a": "BDB-1", "b": "BDB-2"}, groups)
        self.assertEqual(mapping, {"H4": ["BDB-1", "BDB-2"], "H5": ["BDB-1", "BDB-2"]})
        self.assertEqual(details["classes"], {4: "indexOnly", 5: "bothAgree"})

    def test_a_continuation_is_left_out_of_the_alignment(self):
        ours = [entry("A", 1, ["אב"], text="n.m. one"), entry("cont", 1, ["גד"], text="pl. forms, v. above"),
                entry("B", 1, ["גד"], text="vb. other")]
        ours[1].continuation = True
        theirs = [entry("a", 1, ["אב"], text="n.m. one"), entry("b", 1, ["גד"], text="pl. forms, v. above")]
        self.assertEqual(strongs.matched_entries(ours, theirs, Counter()), {"a": "A", "b": "B"})

    def test_numbers_outside_strongs_range_are_counted(self):
        _, details, counts = self.build(mapping_entries(("BDB-1", "hebrew", [8751])), {}, {})
        self.assertEqual(details["outside" + "H1-H8674"], ["H8751"])
        self.assertEqual(counts["strongs.outsideH1-H8674"], 1)

    def test_split_printed_entries(self):
        model = {"entries": [
            item("BDB-1", 1, 1, "סָבַב", "† סָבַב vb. turn about"),
            item("BDB-2", 2, 1, "הֵסֵב", "Hiph. Pf. 3 ms. הֵסֵב"),
            item("BDB-3", 3, 1, "יוּסָּב", "Hoph. Impf. 3 ms. יוּסָּב"),
            item("BDB-4", 4, 1, "עַל", "עַל I. subst. height"),
            item("BDB-5", 5, 1, "על", "II. As prep. upon"),
            item("BDB-6", 6, 1, "מָנוֺחַ", "I. II. מָנוֺחַ v. נוח."),
            item("BDB-7", 7, 1, "תֵּימָן", "I. II תֵּימָן v. ימן."),
            item("BDB-8", 8, 1, "שֵׁת", "II. v. שֵׁאת"),
            item("BDB-9", 9, 1, "נחל", "I. I. נחל (√ of foll."),
            item("BDB-10", 10, 1, "שְׂבָכָה", "† שְׂבָכָה n.f. lattice-work, network;—abs."),
            item("BDB-11", 11, 1, "שְׂבָכוֺת", "´ר: 1 K 7:18 +, pl. שְׂבָכוֺת v:41"),
            item("BDB-12", 12, 1, "שְׂבָכִים", "שְׂבָכִים v. שְׂבָכָה. above"),
            # A stem's forms cut after "1 s.", and a phrase printed under the entry before.
            item("BDB-13", 13, 1, "שִיחַ", "† שִיחַ vb. muse: Impf. 3 ms. יְשוֺחֵחַ Is 53:8 (abs.); 1 S."),
            item("BDB-14", 14, 1, "אֲשוֺחֵחַ", "אֲשוֺחֵחַ Psalm 143:5"),
            item("BDB-15", 15, 1, "אַחֲרַי", "† אַחֲרַי adj. Pr 28:23"),
            item("BDB-16", 16, 1, "אָדָם אַחֲרַי", "אָדָם אַחֲרַי a man that turneth backwards"),
            item("BDB-17", 17, 1, "חֲצִי", "† חֲצִי n.m. half"),
            item("BDB-18", 18, 1, "חֲצִי הַמְּנֻחוֺת", "חֲצִי הַמְּנֻחוֺת 1 Ch 2:52, v. מָנַהַת"),
            item("BDB-19", 19, 1, "חֲצִי הַמָּנַחְתִּי", "† חֲצִי הַמָּנַחְתִּי n.pr."),
            # Not a phrase of the one before: a dagger, or the headword inside another word.
            item("BDB-20", 20, 1, "רַב", "† רַב adj. much"),
            item("BDB-21", 21, 1, "רַב שָׁקֵה", "† רַב שָׁקֵה n.pr. a title"),
            item("BDB-22", 22, 1, "רַב", "† רַב n.m. chief"),
            item("BDB-23", 23, 1, "רַבָּה גְדוֹלָה", "רַבָּה גְדוֹלָה Is 9:9"),
            # An open ending, then a daggered headword: a new entry.
            item("BDB-24", 24, 1, "אֵם", "† אֵם n.f. mother: abs. Gn 3:20; 2 S."),
            item("BDB-25", 25, 1, "אָמָה", "† אָמָה n.f. maid"),
        ]}
        groups = strongs.printed_entries(model)
        self.assertEqual(groups, {"BDB-1": ["BDB-1", "BDB-2", "BDB-3"], "BDB-2": ["BDB-1", "BDB-2", "BDB-3"],
                                  "BDB-3": ["BDB-1", "BDB-2", "BDB-3"], "BDB-4": ["BDB-4", "BDB-5"],
                                  "BDB-5": ["BDB-4", "BDB-5"], "BDB-10": ["BDB-10", "BDB-11"],
                                  "BDB-11": ["BDB-10", "BDB-11"], "BDB-13": ["BDB-13", "BDB-14"],
                                  "BDB-14": ["BDB-13", "BDB-14"], "BDB-15": ["BDB-15", "BDB-16"],
                                  "BDB-16": ["BDB-15", "BDB-16"]})


class ConvertTests(unittest.TestCase):
    PARTS = [("heb", [("a.aa.aa", 1, "<w>אָב</w> n.m. father"), ("a.aa.ab", 1, "<w>אֵב</w> n.m. freshness"),
                      ("a.aa.ac", 2, "<w>גַּד</w> n.pr.m. Gad")]),
             ("arc", [("xa.aa.aa", 1079, "<w>אַב</w> n.m. father")])]
    MODEL = {"entries": [
        item("BDB-1", 1, 1, "אָב", "n.m. father", [1]),
        item("BDB-2", 2, 1, "אֵב", "n.m. freshness", [3]),
        item("BDB-3", 3, 2, "גָּד", "n.pr.m. Gad", [1410]),
        item("BDB-4", 4, 1079, "אַב", "n.m. father", [2], language="aramaic"),
    ]}

    def convert(self, pairs, parts=None, languages=None):
        with tempfile.TemporaryDirectory() as directory:
            write_open_scriptures(directory, parts or self.PARTS, pairs,
                                  languages or {1: "heb", 2: "arc", 3: "arc", 1410: "x-pn"})
            return strongs.convert(self.MODEL, Path(directory))

    def test_the_mapping_keeps_the_bundle_s_contract(self):
        document, report = self.convert([("a.aa.aa", "1"), ("xa.aa.aa", "2"), ("a.aa.ab", "3"), ("a.aa.ac", "1410"),
                                         ("a.aa.aa", "b")])
        current_meta = {"schemaVersion": "1.0", "id": "strongs_hebrew_to_bdb", "type": "lexicon-mapping",
                        "source": "strongs-hebrew", "target": "bdb"}
        self.assertEqual({k: document["meta"][k] for k in current_meta}, current_meta)
        self.assertEqual(document["meta"]["sourceVersion"], strongs.INDEX_VERSION)
        self.assertEqual(document["mappings"], {"H1": ["BDB-1"], "H2": ["BDB-4"], "H3": ["BDB-2"],
                                                "H1410": ["BDB-3"]})
        counts = report["counts"]
        self.assertEqual((counts["strongs.bothAgree"], counts["index.prefixCodesLeftOut"],
                          counts["aramaic.strongsNumbers"], counts["aramaic.strongsNumbers.mapped"],
                          counts["aramaic.strongsNumbers.mappedToAramaicEntries"], counts["aramaic.entries.reached"]),
                         (4, 1, 2, 2, 1, 1))
        self.assertEqual(report["indexPrefixCodesLeftOut"], [{"strong": "b", "bdb": "a.aa.aa"}])
        self.assertEqual(counts["strongs.noTarget"], 8674 - 4)
        self.assertNotIn("comparedWithCurrent", report)

    def test_a_split_entry_s_continuation_is_not_aligned(self):
        parts = [("heb", [("u.ac.ac", 959, "<w>שְׂבָכָה</w> n.f. lattice-work, network"),
                          ("u.ac.ad", 959, "<w>שְׂבָכִים</w> v. <w>שְׂבָכָה</w>"),
                          ("u.ac.ae", 959, "<w>שְׂבָם</w> n.pr.loc. in Moab")])]
        model = {"entries": [
            item("BDB-1", 1, 959, "שְׂבָכָה", "† שְׂבָכָה n.f. lattice-work, network;—abs.", [7639]),
            item("BDB-2", 2, 959, "שְׂבָכִים", "´ר: 1 K 7:18 +, pl. שְׂבָכִים v:17;—1. window-lattice", [7638]),
            item("BDB-3", 3, 959, "שְׂבָכִים", "שְׂבָכִים v. שְׂבָכָה. above"),
            item("BDB-4", 4, 959, "שְׂבָם", "† שְׂבָם n.pr.loc Nu 32:3", [7643])]}
        with tempfile.TemporaryDirectory() as directory:
            write_open_scriptures(directory, parts, [("u.ac.ac", "7638"), ("u.ac.ac", "7639"), ("u.ac.ae", "7643")],
                                  {7638: "heb", 7639: "heb", 7643: "x-pn"})
            document, report = strongs.convert(model, Path(directory))
        self.assertEqual(document["mappings"], {"H7638": ["BDB-1", "BDB-2"], "H7639": ["BDB-1", "BDB-2"],
                                                "H7643": ["BDB-4"]})
        self.assertEqual(report["openScripturesUnmatched"], [])
        self.assertEqual([u["key"] for u in report["oursUnmatched"]], ["BDB-2"])

    def test_an_index_entry_the_dictionary_lacks_is_an_error(self):
        with self.assertRaises(strongs.MappingError):
            self.convert([("a.zz.zz", "1")])

    def test_an_unmatched_entry_is_reported_with_its_numbers(self):
        parts = [("heb", self.PARTS[0][1] + [("a.ab.aa", 2, "<w>זֶה</w> pron. this")]), self.PARTS[1]]
        _, report = self.convert([("a.ab.aa", "2088")], parts=parts)
        self.assertEqual(report["openScripturesUnmatched"],
                         [{"id": "a.ab.aa", "language": "hebrew", "page": 2, "letters": ["זה"], "strongs": ["H2088"]}])
        self.assertEqual(report["sourceOnly"][0]["why"], "not in the index")

    def test_written_files_and_the_mapping_hash(self):
        document, report = self.convert([("a.aa.aa", "1")])
        with tempfile.TemporaryDirectory() as directory:
            strongs.write_output(document, report, Path(directory))
            text = (Path(directory) / strongs.MAPPING_FILE).read_text(encoding="utf-8")
            written = json.loads((Path(directory) / strongs.REPORT_FILE).read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                             sorted([strongs.MAPPING_FILE, strongs.REPORT_FILE]))
        import hashlib
        self.assertEqual(written["mappingSha256"], hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertEqual(json.loads(text), document)


SOURCES_PRESENT = all((bdb.SOURCE_ROOT / name).is_dir()
                      for name in ("BDBHebrewLexicon", "BDBAramaicLexicon", "jcuenod-BDB")) and (
    strongs.OPEN_SCRIPTURES / "LexicalIndex.xml").exists()


@unittest.skipUnless(SOURCES_PRESENT, "the pinned BDB sources have not been fetched")
class PinnedMappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = strongs.load_model(None, bdb.SOURCE_ROOT)
        cls.document, cls.report = strongs.convert(cls.model, strongs.OPEN_SCRIPTURES)
        cls.counts = cls.report["counts"]

    def test_pinned_counts(self):
        expected = PINNED_COUNTS
        self.assertEqual(dict(self.counts), expected)

    def test_contract(self):
        keys = {e["key"] for e in self.model["entries"]}
        mappings = self.document["mappings"]
        self.assertTrue(all(re.fullmatch(r"H[1-9]\d*", key) for key in mappings))
        self.assertTrue(all(targets and set(targets) <= keys for targets in mappings.values()))
        self.assertEqual(self.document["meta"]["type"], "lexicon-mapping")
        self.assertEqual(self.document["meta"]["id"], "strongs_hebrew_to_bdb")
        import hashlib
        text = json.dumps(self.document, ensure_ascii=False, indent=2) + "\n"
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(),
                         "14c66e72664f1b205468404c1f2dc6ec3109149f6aa12fb887b03deb731bc44c")

    def test_classes_add_up(self):
        c = self.counts
        classes = c["strongs.bothAgree"] + c["strongs.conflict"] + c["strongs.indexOnly"] + c["strongs.sourceOnly"]
        self.assertEqual(classes, c["mapping.numbers"])
        self.assertEqual(c["strongs.conflict"], c["strongs.conflict.overlap"] + c["strongs.conflict.disjoint"])
        self.assertEqual(len(self.report["conflicts"]), c["strongs.conflict"])
        self.assertEqual(len(self.report["strongsWithoutTarget"]), c["strongs.noTarget"])
        self.assertEqual(c["mapping.numbers"] - c["strongs.outsideH1-H8674"] + c["strongs.noTarget"], 8674)

    def test_examples(self):
        mappings = self.document["mappings"]
        # The homographs the alignment once paired one off: הוֹד splendour and
        # the man named for it; II. מִבְצָר; III. שֵׁשׁ.
        self.assertEqual(mappings["H1935"], ["BDB-2305"])
        self.assertEqual(mappings["H1936"], ["BDB-2306"])
        self.assertEqual(mappings["H4014"], ["BDB-5012"])
        self.assertEqual(mappings["H8336"][-1], "BDB-10375")
        # עַל, which Aquifer split in two.
        self.assertEqual(mappings["H5920"], ["BDB-7101", "BDB-7102"])
        # A phrase printed under the entry before, and a stem's forms cut in two.
        self.assertEqual(mappings["H310"], ["BDB-373", "BDB-374", "BDB-375"])
        self.assertEqual(mappings["H7878"], ["BDB-9423", "BDB-9424"])
        self.assertEqual(self.report["strongsWithoutTarget"], ["H747", "H1519", "H3210", "H7984"])


PINNED_COUNTS = {
    "alignment.aramaic.openScriptures": 852, "alignment.aramaic.ours": 834, "alignment.aramaic.pairs.near": 32,
    "alignment.aramaic.pairs.other": 5, "alignment.aramaic.pairs.same": 797,
    "alignment.hebrew.openScriptures": 10993, "alignment.hebrew.ours": 10668, "alignment.hebrew.pairs.near": 80,
    "alignment.hebrew.pairs.other": 14, "alignment.hebrew.pairs.same": 10558, "aramaic.entries": 834,
    "aramaic.entries.reached": 693, "aramaic.strongsNumbers": 653, "aramaic.strongsNumbers.mapped": 651,
    "aramaic.strongsNumbers.mappedToAramaicEntries": 650, "hebrew.entries.reached": 8132, "index.numbers": 8673,
    "index.pairs": 9280, "index.prefixCodesLeftOut": 8, "mapping.numbers": 8671, "mapping.pairs": 9290,
    "mapping.pairs.aramaicEntries": 705, "openScriptures.pagesMended": 4, "openScriptures.unmatched": 359,
    "openScriptures.unmatched.withStrongs": 14, "ours.splitPrintedEntries": 5, "ours.unmatched": 22,
    "strongs.bothAgree": 5614, "strongs.conflict": 3019, "strongs.conflict.disjoint": 101,
    "strongs.conflict.overlap": 2918, "strongs.indexOnly": 27, "strongs.noTarget": 4, "strongs.noTarget.arc": 2,
    "strongs.noTarget.x-pn": 2, "strongs.outsideH1-H8674": 1, "strongs.sourceOnly": 11,
    "strongs.sourceOnly.index entry unmatched": 9, "strongs.sourceOnly.not in the index": 2,
}


if __name__ == "__main__":
    unittest.main()
