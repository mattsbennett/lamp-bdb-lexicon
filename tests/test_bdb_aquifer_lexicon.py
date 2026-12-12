import hashlib
import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))

import bdb_aquifer_lexicon as lex  # noqa: E402
import bdb_aquifer_source as bdb  # noqa: E402

# Synthetic entries copy the source model's shape; the words are made up
# where they need not be real. The pinned tests at the end read the real
# pinned sources and core, and are skipped when the sources are absent.

# The verses the fake versify knows, Hebrew numbering to Lamp's.
VERSES = {
    1001001: 1001001, 1002003: 1002003, 2033007: 2033007, 2033011: 2033011, 3020002: 3020002,
    7009002: 7009002, 10022015: 10022015, 13001040: 13001040, 18003003: 18003003,
    19010016: 19010016, 19018015: 19018014, 19022020: 19022019, 19051003: 19051001,
    19077019: 19077018, 23001002: 23001002, 24030023: 24030023, 26006003: 26006003,
    31001012: 31001012, 32001006: 32001006, 32003009: 32003009, 46015055: 46015055,
    31001010: 31001010, 33007010: 33007010, 6010001: 6010001, 6010028: 6010028, 21002003: 21002003,
    4008007: 4008007, 11001001: 11001001, 14018007: 14018007, 7006019: 7006019, 7006021: 7006021,
    4005018: 4005018, 4005027: 4005027, 16012037: 16012037, 16012013: 16012013, 24023001: 24023001,
    26034031: 26034031, 22007010: 22007009, 15009002: 15009002, 15009003: 15009003,
    4004006: 4004006, 4004013: 4004013, 2027001: 2027001, 2027008: 2027008, 26011019: 26011019, 26036026: 26036026,
    26036028: 26036028, 2001001: 2001001, 26010014: 26010014, 14008005: 14008005, 18010001: 18010001,
    24001001: 24001001, 26007012: 26007012, 26007014: 26007014, 12002001: 12002001, 32003001: 32003001,
    32003003: 32003003, 1001002: 1001002, 1001003: 1001003, 14034027: 14034027, 12022019: 12022019,
    14036012: 14036012, 2014023: 2014023, 2015001: 2015001, 6007001: 6007001, 6007018: 6007018,
    15004019: 15004019, 2012051: 2012051, 2013002: 2013002, 39003018: 39003018, 39003019: 39004001,
    1002001: 1002001, 5001041: 5001041, 4014044: 4014044, 5001043: 5001043, 26001020: 26001020,
    26040027: 26040027, 26040028: 26040028, 1001005: 1001005, 26031016: 26031016, 23002001: 23002001,
    26021021: 26021016, 5007001: 5007001, 5007002: 5007002, 5007003: 5007003, 5007004: 5007004,
    5007005: 5007005, 7001005: 7001005, 26038008: 26038008, 24038008: 24038008,
    16007072: 16007072, 26016053: 26016053,
}


def fake_versify(references):
    return {reference: (VERSES[reference], 0) if reference in VERSES else None for reference in references}


def spanned(text, *marks):
    """Spans over `text`: each mark is (substring, kind[, data][, occurrence])."""
    spans, cursor = [], {}
    for mark in marks:
        word, kind = mark[0], mark[1]
        data = mark[2] if len(mark) > 2 and isinstance(mark[2], dict) else None
        start = text.index(word, cursor.get(word, 0))
        cursor[word] = start + 1
        span = [start, start + len(word), kind]
        if data:
            span.append(data)
        spans.append(span)
    spans.sort(key=lambda span: (span[0], -span[1]))
    return spans


def ref(word, start, end=None):
    return (word, "ref", {"start": f"{start:08d}", "end": f"{(end or start):08d}"})


def citations(text, spans):
    found = lex.read_citations(text, spans, 0, Counter())
    lex.place_citations(found, fake_versify)
    return found


def model_entry(key, number, text, spans, headword=None, page="1", article=None, language="hebrew",
                breaks=(), addenda=()):
    return {"key": key, "entry": number, "page": page, "article": article or f"BDB{number:05d}",
            "language": language, "headword": headword, "strongs": [], "strongsPrinted": None,
            "strongsOdd": [], "strongsRunIn": [], "text": text, "breaks": list(breaks), "spans": spans,
            "addenda": list(addenda)}


def item(abbr, expansion):
    return {"leaf": 16, "column": 1, "abbr": abbr, "expansion": expansion}


class CitationTests(unittest.TestCase):
    def test_a_book_in_the_citation_and_a_bare_chapter_and_verse_after_it(self):
        text = "Is 1:2, 30:23 and Jb 3:3"
        found = citations(text, spanned(text, ref("Is 1:2", 23001002), ref("30:23", 23030023),
                                        ref("Jb 3:3", 18003003)))
        self.assertEqual([c.reason for c in found], [None, "no-such-verse", None])
        self.assertEqual(found[0].sv, 23001002)
        self.assertEqual((found[1].book, found[1].first), (23, (30, 23)))

    def test_a_book_printed_just_before_the_tag_is_read_and_covered(self):
        text = "so (+ Ez 6:3 LXX) and n.m.:Ct 4:12 and 79 Ex4:8"
        found = citations(text, spanned(text, ref("6:3", 26006003), ref("4:12", 22004012), ref("4:8", 2004008)))
        self.assertEqual(found[0].book, 26)
        self.assertEqual(text[found[0].start:found[0].end], "Ez 6:3")
        self.assertEqual((found[1].book, found[1].book_from), (22, "before"))
        self.assertEqual((found[2].book, found[2].book_from), (2, "before"))

    def test_the_hebrew_numbering_is_converted_and_classed(self):
        text = "Psalm 51:3, 10:16, 18:15"
        found = citations(text, spanned(text, ref("Psalm 51:3", 19051001), ref("10:16", 19010016),
                                        ref("18:15", 24018015)))
        self.assertEqual(found[0].sv, 19051001)
        self.assertEqual([lex.classify(c) for c in found], ["equalAfterConversion", "equal", "bookDiffers"])
        text = "Psalm 10:16"
        found = citations(text, spanned(text, ref("Psalm 10:16", 19010017)))
        self.assertEqual(lex.classify(found[0]), "verseDiffers")

    def test_a_verse_the_hebrew_numbering_lacks_stays_text(self):
        text = "1 S 56:6"
        found = citations(text, spanned(text, ref("1 S 56:6", 23056006)))
        self.assertEqual((found[0].book, found[0].reason, found[0].sv), (9, "no-such-verse", None))

    def test_a_bare_number_is_a_verse_only_after_a_chapter_and_verse(self):
        text = "Ju 9 (cf. v:2) and 3"
        spans = spanned(text, ("Ju 9", "looseRef", {"ref": "Jdg 9"}), ref("2", 7009002), ref("3", 7009003, None))
        found = citations(text, spans)
        self.assertEqual(found[0].reason, "chapter-only")
        self.assertEqual((found[1].sv, text[found[1].start:found[1].end]), (7009002, "v:2"))
        self.assertEqual(found[2].reason, "no-chapter")
        text = "Lv 20:2, 3"
        found = citations(text, spanned(text, ref("Lv 20:2", 3020002), ref("3", 3020003)))
        self.assertEqual(found[1].first, (20, 3))

    def test_a_citation_in_brackets_does_not_carry_its_book_past_them(self):
        text = "Psalm 18:15 (on 2 S 22:15 v. infr.) 77:19"
        found = citations(text, spanned(text, ref("Psalm 18:15", 19018014), ref("2 S 22:15", 10022015),
                                        ref("77:19", 19077018)))
        self.assertEqual((found[2].book, found[2].sv), (19, 19077018))

    def test_a_book_named_between_citations_and_not_a_count_s_book(self):
        text = "1 S 20:38, and in Psalm Psalm: 22:20"
        found = citations(text, spanned(text, ref("1 S 20:38", 9020038), ref("22:20", 19022020)))
        self.assertEqual((found[1].book, found[1].book_from), (19, "mention"))
        text = "Gn 1:1 + 6 t. Pr; 2:3"
        found = citations(text, spanned(text, ref("Gn 1:1", 1001001), ref("2:3", 1002003)))
        self.assertEqual(found[1].book, 1)
        text = "Gn 1:1; 1 S. sf. 2:3"
        found = citations(text, spanned(text, ref("Gn 1:1", 1001001), ref("2:3", 1002003)))
        self.assertEqual(found[1].book, 1)

    def test_an_ambiguous_book_is_not_read_nor_carried(self):
        text = "Jn 1:6, 3:9 and Jer 30:23"
        found = citations(text, spanned(text, ref("Jn 1:6", 43001006), ref("3:9", 43003009),
                                        ref("Jer 30:23", 24030023)))
        self.assertEqual([c.reason for c in found], ["ambiguous-abbreviation", "context-book-unread", None])
        self.assertEqual(found[2].sv, 24030023)

    def test_a_dash_joins_a_range_aquifer_split(self):
        text = "Ex 33:7–11;"
        found = citations(text, spanned(text, ref("Ex 33:7", 2033007), ref("11", 2033011)))
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].sv, found[0].ev, text[found[0].start:found[0].end]),
                         (2033007, 2033011, "Ex 33:7–11"))

    def test_loose_references_link_only_with_their_own_chapter_and_verse(self):
        text = "Ex 26, 27; 1 Cor 15:55; Gn 1–2:3; Psalm 10:16"
        spans = spanned(text, ("Ex 26", "looseRef", {"ref": "Ex 26"}), ("27", "looseRef", {"ref": "Ex 27"}),
                        ("1 Cor 15:55", "looseRef", {"ref": "1Co 15:55"}), ("Gn 1–2:3", "looseRef", {"ref": "Gn 1"}),
                        ref("Psalm 10:16", 19010016))
        found = citations(text, spans)
        self.assertEqual([c.reason for c in found], ["chapter-only", "no-chapter", None, "loose-without-verse", None])
        self.assertEqual(found[2].sv, 46015055)
        text = "1 Cor 15:55:2"
        found = citations(text, spanned(text, ("1 Cor 15:55", "looseRef", {"ref": "1Co 15:55"})))
        self.assertEqual(found[0].reason, "loose-printed-past-span")

    def test_a_single_chapter_book_and_a_trailing_comma(self):
        text = "Ob:12, 1 Ch 1:40,"
        found = citations(text, spanned(text, ref("12", 31001012), ref("1 Ch 1:40,", 13001040)))
        self.assertEqual((found[0].sv, found[1].sv), (31001012, 13001040))
        self.assertEqual(text[found[1].start:found[1].end], "1 Ch 1:40")

    def test_a_book_off_bdb_s_list_is_not_the_context_s(self):
        text = "Ezr 9:2, 2 Macc 9:3, 9:4; Je 23:1 Ez 34:31; cf. Qal 3 Ct 7:10"
        found = citations(text, spanned(text, ref("Ezr 9:2", 15009002), ("9:3", "looseRef", {"ref": "Ezr 9:3"}),
                                        ref("9:4", 15009004), ref("Je 23:1", 24023001), ref("34:31", 26034031),
                                        ref("7:10", 22007010)))
        self.assertEqual([c.reason for c in found],
                         [None, "unknown-abbreviation", "context-book-unread", None, None, None])
        self.assertEqual([c.sv for c in found[3:]], [24023001, 26034031, 22007009])

    def test_a_book_before_a_verse_marker(self):
        text = "Mi 7:10, Ob v:10; Jos 10:1, Jos v:28; Gn 1:1, Ru v:3"
        found = citations(text, spanned(text, ref("Mi 7:10", 33007010), ref("v:10", 31001010), ref("Jos 10:1", 6010001),
                                        ref("28", 6010028), ref("Gn 1:1", 1001001), ref("3", 8001003)))
        self.assertEqual([(text[c.start:c.end], c.sv) for c in found[:4]],
                         [("Mi 7:10", 33007010), ("Ob v:10", 31001010), ("Jos 10:1", 6010001), ("Jos v:28", 6010028)])
        self.assertEqual((found[5].book, found[5].reason), (8, "chapter-only"))
        text = "Jos 10 (cf. Jos v:28); Gn 1:1; Jn v:1"
        found = citations(text, spanned(text, ("Jos 10", "looseRef", {"ref": "Jos 10"}), ref("28", 6010028),
                                        ref("Gn 1:1", 1001001), ref("v:1", 1001001)))
        self.assertEqual((text[found[1].start:found[1].end], found[1].sv), ("Jos v:28", 6010028))
        self.assertEqual(found[3].reason, "ambiguous-abbreviation")

    def test_a_book_named_in_prose_before_a_word_or_a_bracket(self):
        text = "Nu 8:7 (P). Ec. uses it 2:3; 1 K 1:1 = 2 Ch (18:7); Ho 1:1 & Is (rarely) 1:2"
        found = citations(text, spanned(text, ref("Nu 8:7", 4008007), ref("2:3", 21002003), ref("1 K 1:1", 11001001),
                                        ref("18:7", 14018007), ref("Ho 1:1", 28001001), ref("1:2", 28001002)))
        self.assertEqual([c.book for c in found], [4, 21, 11, 14, 28, 28])
        self.assertEqual(found[1].sv, 21002003)
        text = "Ex 1:1; Thus in Ez אני occurs once 36:28; Ex 1:1; חֲדָשָׁהEz 11:19, 36:26"
        found = citations(text, spanned(text, ref("Ex 1:1", 2001001), ref("36:28", 26036028), ref("Ex 1:1", 2001001),
                                        ref("11:19", 26011019), ref("36:26", 26036026)))
        self.assertEqual([c.sv for c in found], [2001001, 26036028, 2001001, 26011019, 26036026])
        text = "Jb 10:1 transpose ‘Ez 10:14’; cf.2 Ch 8:5; cf.v:3"
        found = citations(text, spanned(text, ref("Jb 10:1", 18010001), ref("10:14", 26010014), ref("8:5", 14008005),
                                        ref("3", 14008003)))
        self.assertEqual([(text[c.start:c.end], c.sv) for c in found[:3]],
                         [("Jb 10:1", 18010001), ("Ez 10:14", 26010014), ("2 Ch 8:5", 14008005)])
        self.assertEqual(text[found[3].start:found[3].end], "v:3")

    def test_ranges_a_hyphen_joins_or_aquifer_left_untagged(self):
        text = "Ju 6:19-21; Nu 5:18–27; Ne 12:37; (13) x"
        found = citations(text, spanned(text, ref("Ju 6:19", 7006019), ref("21", 7006021), ref("Nu 5:18", 4005018),
                                        ref("Ne 12:37", 16012037), ref("13", 16012013)))
        self.assertEqual([(text[c.start:c.end], c.sv, c.ev) for c in found[:2]],
                         [("Ju 6:19-21", 7006019, 7006021), ("Nu 5:18–27", 4005018, 4005027)])
        self.assertEqual(found[3].reason, "number-in-brackets")
        text = "Nu 4:6 – 13; Ex 27:1– 8"
        found = citations(text, spanned(text, ref("Nu 4:6", 4004006), ref("Ex 27:1", 2027001), ref("8", 2027008)))
        self.assertEqual([(text[c.start:c.end], c.sv, c.ev) for c in found],
                         [("Nu 4:6 – 13", 4004006, 4004013), ("Ex 27:1– 8", 2027001, 2027008)])

    def test_a_book_named_after_in_or_in_full_after_book_of(self):
        text = "Je 1:1, nor in Ez except 7:12, v:14; 2 K 2:1, cf. Ez; Book of Jonah: 3:1, v:3; Gn 1:2 ruin Ez a 1:3"
        found = citations(text, spanned(text, ref("Je 1:1", 24001001), ref("7:12", 26007012), ref("v:14", 26007014),
                                        ref("2 K 2:1", 12002001), ref("3:1", 32003001), ref("v:3", 32003003),
                                        ref("Gn 1:2", 1001002), ref("1:3", 1001003)))
        self.assertEqual([c.book for c in found], [24, 26, 26, 12, 32, 32, 1, 1])
        self.assertEqual([(c.book_from, c.form) for c in found if c.book_from == "mention"],
                         [("mention", "Ez"), ("mention", "Book of Jonah")])

    def test_square_brackets_are_asides_and_a_bracketed_psalm_after_a_citation_is_p(self):
        text = ("2 Ch 34:27 [‖ 2 K 22:19], 36:12; Ex 14:23 (Psalm), 15:1; Jos 7:1 (both Psalm), v:18; "
                "Gn 1:1 (only Ezr) 4:19")
        found = citations(text, spanned(text, ref("2 Ch 34:27", 14034027), ref("2 K 22:19", 12022019),
                                        ref("36:12", 14036012), ref("Ex 14:23", 2014023), ref("15:1", 2015001),
                                        ref("Jos 7:1", 6007001), ref("v:18", 6007018), ref("Gn 1:1", 1001001),
                                        ref("4:19", 15004019)))
        self.assertEqual([c.book for c in found], [14, 12, 14, 2, 2, 6, 6, 1, 15])
        self.assertEqual(found[2].sv, 14036012)

    def test_range_ends_with_a_chapter_or_a_part_verse_and_range_diagnostics(self):
        text = "Ex 12:51–13:2; Gn 1:1–3a; Ex 33:7–11;"
        found = citations(text, spanned(text, ref("Ex 12:51", 2012051), ref("Gn 1:1", 1001001), ref("Ex 33:7", 2033007),
                                        ref("11", 3033011)))
        self.assertEqual([(text[c.start:c.end], c.sv, c.ev) for c in found],
                         [("Ex 12:51–13:2", 2012051, 2013002), ("Gn 1:1–3a", 1001001, 1001003),
                          ("Ex 33:7–11", 2033007, 2033011)])
        self.assertEqual(lex.classify(found[2]), "bookDiffers")

    def test_a_text_only_form_after_in_and_a_book_returned_to(self):
        text = "Gn 1:1, of Job, 4:6; only in Job († 3:22, 5:26); esp. in Ezek., as 14:5; in Ezek's vision 2:3"
        found = citations(text, spanned(text, ref("Gn 1:1", 1001001), ref("4:6", 1004006), ref("3:22", 18003022),
                                        ref("5:26", 18005026), ref("14:5", 26014005), ref("2:3", 26002003)))
        self.assertEqual([c.book for c in found], [1, 1, 18, 18, 26, 26])
        self.assertEqual([c.book_from for c in found], ["printed", "context", "mention", "context", "mention", "context"])
        text = "Dt 1:41 (cf. Nu 14:44), though in Dt is v:43; Ex 2:1, in Dt is 9"
        found = citations(text, spanned(text, ref("Dt 1:41", 5001041), ref("Nu 14:44", 4014044), ref("v:43", 5001043),
                                        ref("Ex 2:1", 2002001), ref("9", 5001009)))
        self.assertEqual([(c.book, c.first, c.reason) for c in found[2:]],
                         [(5, (1, 43), None), (2, (2, 1), "no-such-verse"), (5, None, "no-chapter")])

    def test_a_book_before_an_untagged_citation_or_an_equals_sign(self):
        text = "Gn 1:5; cf. Ez 26:30, 31:16; Gn 1:5 so Is 26:30, 2:1; Gn 1:5 and (Ez = 21:21 = edge)"
        found = citations(text, spanned(text, ref("Gn 1:5", 1001005), ref("31:16", 26031016), ref("Gn 1:5", 1001005),
                                        ref("2:1", 23002001), ref("Gn 1:5", 1001005), ref("21:21", 26021021)))
        self.assertEqual([c.book for c in found], [1, 26, 1, 23, 1, 26])
        self.assertEqual(found[5].sv, 26021016)

    def test_a_book_run_into_an_abbreviation_and_a_bracketed_verse(self):
        text = "n.m.Ez1:20; Ez 40:[27], 40:28"
        found = citations(text, spanned(text, ref("1:20", 26001020), ref("Ez 40:[27]", 26040027), ref("40:28", 26040028)))
        self.assertEqual([(text[c.start:c.end], c.sv) for c in found],
                         [("Ez1:20", 26001020), ("Ez 40:[27]", 26040027), ("40:28", 26040028)])

    def test_an_unread_book_form_before_a_chapter_and_verse_is_not_the_context_s(self):
        # "Js" (for Jos) and a tractate are not read and not the context's
        # book; a reading's siglum and prose keep the context.
        text = "Dt 7:1, cf. Js 7:7, 7:8; Dt 7:2 (cf. Aboth 2:1); Dt 7:3, sf. Kt 7:4; —On 7:5"
        found = citations(text, spanned(text, ref("Dt 7:1", 5007001), ref("7:7", 6007007), ref("7:8", 6007008),
                                        ref("Dt 7:2", 5007002), ref("2:1", 5002001), ref("Dt 7:3", 5007003),
                                        ref("7:4", 5007004), ref("7:5", 5007005)))
        self.assertEqual([c.reason for c in found], [None, "unknown-abbreviation", "context-book-unread", None,
                                                     "unknown-abbreviation", None, None, None])
        self.assertEqual([c.book for c in found], [5, None, None, 5, None, 5, 5, 5])
        self.assertTrue(lex.unread_book_form(lex.BOOK_BEFORE.fullmatch("LV ")))
        self.assertFalse(lex.unread_book_form(lex.BOOK_BEFORE.fullmatch("Lv ")))

    def test_a_commentary_s_siglum_names_its_book(self):
        text = "Gn 1:1; v. GFMJu 1:5, DrDt1:7"
        found = citations(text, spanned(text, ref("Gn 1:1", 1001001), ref("1:5", 7001005), ref("1:7", 5001007)))
        self.assertEqual([(text[c.start:c.end], c.sv) for c in found],
                         [("Gn 1:1", 1001001), ("Ju 1:5", 7001005), ("Dt1:7", None)])
        self.assertEqual(found[2].reason, "no-such-verse")   # not in fake_versify's table: read as Dt 1:7
        self.assertEqual(found[2].book, 5)

    def test_a_count_s_book_with_incl_after_it_names_the_book(self):
        text = "Je 10:1; Je 10 t. Ez 14 t. 38:8; Je 10 t. Ez 14 t.—incl. 38:8"
        found = citations(text, spanned(text, ref("Je 10:1", 24010001), ref("38:8", 24038008),
                                        ref("38:8", 26038008)))
        self.assertEqual([c.sv for c in found], [None, 24038008, 26038008])

    def test_a_bracketed_verse_tagged_apart_from_its_chapter_and_a_fourth_part(self):
        counts = Counter()
        text = "Ne 7:[72], 7:73; Ez 16:53d Psalm"
        spans = spanned(text, ref("Ne 7", 16007072), ref("72", 16007072), ref("7:73", 16007073),
                        ref("Ez 16:53d", 26016053))
        found = lex.read_citations(text, spans, 0, counts)
        lex.place_citations(found, fake_versify)
        self.assertEqual([(text[c.start:c.end], c.first) for c in found],
                         [("Ne 7:[72]", (7, 72)), ("7:73", (7, 73)), ("Ez 16:53d", (16, 53))])
        self.assertEqual((counts["citations.bracketedVerseJoined"], found[0].sv, found[2].sv), (1, 16007072, 26016053))

    def test_a_book_before_a_chapter_range_is_read(self):
        # "Js 6–7:7" stays unread; "GFMJu 6–7:7" is Moore on Judges.
        text = "Dt 7:1; cf. Js 6–7:7"
        found = citations(text, spanned(text, ref("Dt 7:1", 5007001), ref("6–7:7", 5006001, 5007007)))
        self.assertEqual([(c.form, c.reason) for c in found], [("Dt", None), ("Js", "unknown-abbreviation")])
        text = "Dt 7:1; GFMJu 6–7:7"
        found = citations(text, spanned(text, ref("Dt 7:1", 5007001), ref("6–7:7", 7006001, 7007007)))
        self.assertEqual(found[1].form, "Ju")

    def test_a_siglum_before_a_bare_verse_is_no_book(self):
        # "RV 2": a version's reading of verse 2, still in Deuteronomy 7.
        text = "Dt 7:1, RV 2, 7:3"
        found = citations(text, spanned(text, ref("Dt 7:1", 5007001), ref("2", 5007002), ref("7:3", 5007003)))
        self.assertEqual([c.sv for c in found], [5007001, 5007002, 5007003])

    def test_an_edition_number_is_not_a_chapter(self):
        # "Dn 2d ed.": a second edition, so a verse tagged after it has no chapter.
        text = "Pusey:Dn 2d ed. 340; v:6"
        found = citations(text, spanned(text, ("Dn 2d", "looseRef", {"ref": "Da 2"}), ref("v:6", 27002006)))
        # The verse is looked for in no chapter, not in Daniel 2.
        self.assertEqual([(c.sv, c.reason) for c in found], [(None, "unreadable"), (None, "no-chapter")])

    def test_a_verse_past_999_is_no_verse(self):
        text = "Gn 1:1001; Gn 1000:1"
        found = citations(text, spanned(text, ref("Gn 1:1001", 1002001), ref("Gn 1000:1", 2000001)))
        self.assertEqual([(c.reason, c.sv) for c in found], [("no-such-verse", None), ("no-such-verse", None)])

    def test_unreadable_and_unknown_citations_stay_text(self):
        text = "Ez 7:l2; 3 Esdr 9:36; b"
        found = citations(text, spanned(text, ref("Ez 7:l2", 26007012), ref("Esdr 9:36", 17009036), ref("b", 26040012)))
        self.assertEqual([c.reason for c in found], ["unreadable", "unknown-abbreviation", "unreadable"])
        text = "Gn 2:3–1:1"
        found = citations(text, spanned(text, ref("Gn 2:3–1:1", 1002003, 1001001)))
        self.assertEqual((found[0].reason, found[0].sv), ("range-backwards", None))


HEADWORDS = [
    model_entry("BDB-1", 1, "I. אבה (√ of foll.)", [[3, 6, "hebrew"]], "אבה", page="2", article="BDB00001"),
    model_entry("BDB-2", 2, "II. אבה (√ of foll.)", [[4, 7, "hebrew"]], "אבה", page="3", article="BDB00002"),
    model_entry("BDB-3", 3, "† אָבַד vb. perish", [[2, 7, "hebrew"]], "אָבַד", page="4", article="BDB00003"),
    model_entry("BDB-4", 4, "† אֵבֶד n.m. ruin", [[2, 6, "hebrew"]], "אֵבֶד", page="4", article="BDB00003"),
    model_entry("BDB-5", 5, "רַק v. I. רקק", [[0, 3, "hebrew"]], "רַק", page="6", article="BDB00005"),
    model_entry("BDB-6", 6, "רַק adj. thin", [[0, 3, "hebrew"]], "רַק", page="7", article="BDB00006"),
    model_entry("BDB-7", 7, "† [אבד] vb. perish (Aram.)", [[3, 6, "hebrew"]], "אבד", page="1080",
                article="BDB00007", language="aramaic"),
]


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.index = lex.headwords(HEADWORDS)

    def find(self, word, numeral=None, pages=None, hebrew_only=False, source_key="BDB-99", language="hebrew"):
        found, reason = lex.find_entry(self.index, word, numeral, pages, hebrew_only, source_key, language)
        return found.key if found else reason

    def test_numerals_pages_pointing_roots_and_sections_narrow_the_entry(self):
        self.assertEqual(self.find("אבה"), "ambiguous")
        self.assertEqual(self.find("אבה", numeral=2), "BDB-2")
        self.assertEqual(self.find("אבה", numeral=3), "numeral")
        self.assertEqual(self.find("אבה", pages=(2,)), "BDB-1")
        self.assertEqual(self.find("אבה", pages=(3,)), "ambiguous")
        self.assertEqual(self.find("אבה", pages=(90, 4)), "BDB-2")
        self.assertEqual(self.find("אבה", pages=(90,)), "page")
        self.assertEqual(self.find("אֵבֶד"), "BDB-4")
        self.assertEqual(self.find("אָבֵד"), "pointing")
        self.assertEqual(self.find("אבד"), "BDB-3")
        self.assertEqual(self.find("אבד", source_key="BDB-99", language="aramaic"), "BDB-7")
        self.assertEqual(self.find("אבד", hebrew_only=True, language="aramaic"), "BDB-3")
        self.assertEqual(self.find("רַק"), "BDB-6")
        self.assertEqual(self.find("נֹגַהּ"), "no-entry")
        # An entry never links to itself; one entry left is taken whatever its pointing.
        self.assertEqual(self.find("אבה", numeral=1, source_key="BDB-1"), "numeral")
        self.assertEqual(self.find("אֵבֶד", source_key="BDB-4"), "BDB-3")

    def test_the_link_reads_its_keyword_numeral_and_pages(self):
        text = "x v. sub II. אבה p. 3, 5; v. BH אבד; cf. אבה"
        spans = spanned(text, ("אבה", "hebrew"), ("אבד", "hebrew"), ("אבה", "hebrew"))
        links = lex.read_links(text, spans, 0)
        self.assertEqual([(l.word, l.numeral, l.page, l.hebrew_only) for l in links],
                         [("אבה", 2, (3, 5), False), ("אבד", None, None, True)])
        text = "y v.I. אבה. p. 2; v.אבד; v.[אבה]; v. sub. אבד. p. 4"
        links = lex.read_links(text, spanned(text, ("אבה", "hebrew"), ("אבד", "hebrew"), ("אבה", "hebrew"),
                                             ("אבד", "hebrew")), 0)
        self.assertEqual([(l.word, l.numeral, l.page) for l in links],
                         [("אבה", 1, (2,)), ("אבד", None, None), ("אבה", None, None), ("אבד", None, (4,))])

    def test_another_lexicon_s_s_v_is_not_a_link(self):
        text = "Lex s.v. אבה; loc.v. אבד"
        links = lex.read_links(text, spanned(text, ("אבה", "hebrew"), ("אבד", "hebrew")), 0)
        self.assertEqual([l.word for l in links], ["אבד"])

    def test_page_ranges(self):
        self.assertEqual(lex.page_numbers("992–93"), (992, 993))
        self.assertEqual(lex.page_numbers("831-32, 840"), (831, 832, 840))
        self.assertEqual(lex.page_numbers("100–2"), (100, 101, 102))
        self.assertEqual(lex.page_numbers("21, 22"), (21, 22))
        self.assertEqual(lex.page_numbers("10–90"), (10, 90))
        text = "v. שׁגה. p. 992–93"
        links = lex.read_links(text, spanned(text, ("שׁגה", "hebrew")), 0)
        self.assertEqual([l.page for l in links], [(992, 993)])

    def test_exact_pointing_counts_before_the_section_for_an_aramaic_entry_only(self):
        def entry(key, number, word, page, language):
            text = f"† {word} n.m. x"
            return model_entry(key, number, text, spanned(text, (word, "hebrew")), word, page=page,
                               article=f"BDB{number:05d}", language=language)
        index = lex.headwords([entry("BDB-30", 30, "שַׁעַר", "1044", "hebrew"),
                               entry("BDB-31", 31, "שַׁעַר", "1045", "hebrew"),
                               entry("BDB-35", 35, "מֹשֶׁה", "602", "hebrew"),
                               entry("BDB-36", 36, "משֶׁה", "1100", "aramaic"),
                               entry("BDB-32", 32, "שְׂעַר", "1114", "aramaic")])
        def find(word, language):
            found, reason = lex.find_entry(index, word, None, None, False, "BDB-99", language)
            return found.key if found else reason
        self.assertEqual(find("שַׁעַר", "aramaic"), "ambiguous")
        self.assertEqual(find("מֹשֶׁה", "aramaic"), "BDB-35")
        self.assertEqual(find("משֶׁה", "hebrew"), "BDB-35")


class AbbreviationTests(unittest.TestCase):
    def test_printed_forms(self):
        self.assertEqual(lex.printed_forms("Xen(oph)."), [("Xenoph.", False), ("Xen.", True)])
        self.assertEqual([f for f, _ in lex.printed_forms("RP2(1)")], ["RP2", "RP1"])
        self.assertEqual([f for f, _ in lex.printed_forms("LagM, or Mitth.")], ["LagM", "Mitth."])
        self.assertEqual([f for f, _ in lex.printed_forms("D (in BAram. Appendix)")], ["D"])
        self.assertEqual([f for f, _ in lex.printed_forms("KitGesch. (or Hist.)")], ["KitGesch."])
        self.assertEqual([f for f, _ in lex.printed_forms("f., f.")], ["f."])
        self.assertEqual(lex.printed_forms("="), [])

    def annotate(self, items, text, blocked=(), language="hebrew", ends=()):
        abbreviations = lex.Abbreviations(items)
        found = abbreviations.annotate(text, blocked, language, Counter(), ends)
        return [(a["text"], a["data"]["expansion"]) for a in found]

    def test_longest_first_whole_tokens_and_joined_parts(self):
        items = [item("n.", "noun."), item("m.", "masculine."), item("pr.", "proper."), item("loc.", "local."),
                 item("cf.", "confer."), item("c.", "circa, about; also cum with."), item("J", "Jehovist."),
                 item("E", "Elohist."), item("Gn", "Genesis.")]
        self.assertEqual(self.annotate(items, "n.m. n.pr.loc. cf. c. JE Gnade"),
                         [("n.", "noun."), ("m.", "masculine."), ("n.", "noun."), ("pr.", "proper."),
                          ("loc.", "local."), ("cf.", "confer."), ("c.", "circa, about; also cum with."),
                          ("J", "Jehovist."), ("E", "Elohist.")])

    def test_never_in_a_blocked_stretch_nor_where_it_is_a_word(self):
        items = [item("Gn", "Genesis."), item("R", "Redactor."), item("Na", "Nahum."), item("Is", "Isaiah."),
                 item("t. (following a number)", "times."), item("TelAm.", "TA, q.v."), item("Am", "Amos.")]
        text = "Gn 1:1, Ges§ 98, R. 4, (R) Na-ri-ma Is it, in Is: + 7 t. a t. Tel Am. Am I"
        self.assertEqual(self.annotate(items, text, blocked=[(0, 6)]),
                         [("R", "Redactor."), ("Is", "Isaiah."), ("t.", "times."), ("Tel Am.", "TA, q.v.")])

    def test_listed_forms_that_are_words_or_a_patriarch_s_name(self):
        items = [item("To", "Tobler."), item("Say", "A. H. Sayce."), item("Joseph", "Fl. Josephus (sts.)."),
                 item("Jacob", "G. Jacob.")]
        text = ("3. To denote; 2. Say in the heart; v. Say. Herod.; wife of Joseph Gn 41:45; Joseph.:Ant.; "
                "tents of Jacob Nu 24:5; Jacob ZAW; v. Jacob: ZAW; from Jacob. 2. tread; of Joseph.")
        self.assertEqual(self.annotate(items, text),
                         [("Say", "A. H. Sayce."), ("Joseph", "Fl. Josephus (sts.)."), ("Jacob", "G. Jacob."),
                          ("Jacob", "G. Jacob.")])

    def test_more_names_and_words(self):
        items = [item("Hast", "James Hastings."), item("Herod(ot.)", "Herodotus."), item("Jacob", "G. Jacob."),
                 item("Castle", "Castell.")]
        text = "Hast thou slain; Hast. DB; Herod's temple; Herod.:ii, 159; wife of Jacob: Gn 29:6; Castle of Mish"
        self.assertEqual(self.annotate(items, text), [("Hast", "James Hastings."), ("Herod", "Herodotus.")])

    def test_the_pronoun_we_and_a_grammar_s_remark(self):
        items = [item("We", "J. Wellhausen."), item("R", "Redactor.")]
        text = "they said, We are not able; We have; We may add; but We rds.; Ges§ 63 R 2; Gn 15:1 (R); 5 R 42:56"
        self.assertEqual(self.annotate(items, text), [("We", "J. Wellhausen."), ("R", "Redactor."),
                                                      ("R", "Redactor.")])

    def test_a_sense_opening_be_and_the_god_ra_are_words(self):
        items = [item("Be", "E. Bertheau."), item("Ra", "Rashi.")]
        text = "3. Be willing; v. Be; Be thinks; b. Be put; III. Be often; sun-god Ra and Amon Ra; so Ra AE; whom the Ra gave"
        self.assertEqual(self.annotate(items, text), [("Be", "E. Bertheau."), ("Be", "E. Bertheau."),
                                                      ("Ra", "Rashi.")])
        self.assertEqual(self.annotate(items, "Be acquainted with"), [])
        self.assertEqual(self.annotate([item("Is", "Isaiah.")], "Is ´א then title ? Is 1:2"), [("Is", "Isaiah.")])

    def test_only_the_participle_is_matched_without_case(self):
        items = [item("pt(cp).", "participle."), item("cf.", "confer, compare.")]
        self.assertEqual(self.annotate(items, "Pt. pt. Ptcp. PT. Cf. cf."),
                         [("Pt.", "participle."), ("pt.", "participle."), ("Ptcp.", "participle."),
                          ("PT.", "participle."), ("cf.", "confer, compare.")])

    def test_following_after_a_citation_scopes_and_shared_forms(self):
        items = [item("f., f.", "feminine."), item("f, or ff", "and following."),
                 item("D", "Deuteronomist."), item("D (in BAram. Appendix)", "G. Dalman."),
                 item("Dict.Bib.", "Smith."), item("Hast(ings)DB, or Dict.Bib.", "Hastings."),
                 item("Perles", "F. Perles."), item("Perles(Anal.)", "Id., Analekten.")]
        self.assertEqual(self.annotate(items, "Gn 1:2 f. n.f. D Dict.Bib. Perles", ends=[6]),
                         [("f.", "and following."), ("f.", "feminine."), ("D", "Deuteronomist."),
                          ("Dict.Bib.", "Smith. / Hastings."), ("Perles", "F. Perles.")])
        self.assertEqual(self.annotate(items, "D", language="aramaic"), [("D", "G. Dalman.")])

    def test_the_committed_list_reads(self):
        abbreviations = lex.Abbreviations.from_file(lex.ABBREVIATIONS)
        self.assertEqual(len(abbreviations.items), 889)
        self.assertEqual([abbreviations.items[n]["expansion"] for n in abbreviations.items_for("cf.", "hebrew")],
                         ["confer, compare."])
        self.assertNotIn("The", abbreviations.forms)


class AssemblyTests(unittest.TestCase):
    def convert(self, entries, abbreviations=None, glosses=None):
        return lex.convert({"entries": entries}, fake_versify, abbreviations, glosses)

    def test_a_confirmed_gloss_goes_on_the_head_sense_where_the_text_has_it(self):
        """From bdb_aquifer_gloss's confirmed_heads.json; a gloss the text no
        longer has right after the mark, or one without a part of speech,
        stops the run."""
        text = "† אָבַד vb. perish Jb 3:3"
        spans = spanned(text, ("אָבַד", "hebrew"), ("vb.", "bold"), ref("Jb 3:3", 18003003))
        entry = model_entry("BDB-3", 3, text, spans, "אָבַד")
        lexicon, report = self.convert([entry], glosses={"BDB-3": {"verdict": "confirmed", "gloss": "perish", "skipped": []}})
        self.assertEqual({k: v for k, v in lexicon["entries"][0]["senses"][0].items() if k != "definition"},
                         {"id": "1", "partOfSpeech": "verb", "gloss": "perish", "references": [
                             lexicon["entries"][0]["senses"][0]["references"][0]]})
        self.assertEqual(report["head"]["glosses"], 1)
        with self.assertRaisesRegex(lex.ConversionError, "is not after its mark"):
            self.convert([entry], glosses={"BDB-3": {"verdict": "confirmed", "gloss": "perish utterly", "skipped": []}})
        import bdb_aquifer_gloss as gloss_reads
        def judged_on(converted):                                  # the head sense as generate() judges it
            definition = converted[0]["entries"][0]["senses"][0]["definition"]
            return gloss_reads.definition_sha256(definition["text"], definition.get("annotations", []))
        bold_sha = judged_on(self.convert([entry]))
        judged = {"verdict": "confirmed", "gloss": "perish", "skipped": [], "definitionSha256": bold_sha}
        self.assertEqual(self.convert([entry], glosses={"BDB-3": judged})[0]["entries"][0]["senses"][0]["gloss"], "perish")
        with self.assertRaisesRegex(lex.ConversionError, "judged on another text"):   # a changed model
            self.convert([entry], glosses={"BDB-3": dict(judged, definitionSha256="0" * 64)})
        held = {"verdict": "held", "reads": {}}                    # a held head too: fresh reads might confirm it now
        self.assertNotIn("gloss", self.convert([entry], glosses={"BDB-3": dict(
            held, definitionSha256=bold_sha)})[0]["entries"][0]["senses"][0])
        with self.assertRaisesRegex(lex.ConversionError, "judged on another text"):
            self.convert([entry], glosses={"BDB-3": dict(held, definitionSha256="0" * 64)})
        plain = model_entry("BDB-3", 3, text, spanned(text, ("אָבַד", "hebrew"), ref("Jb 3:3", 18003003)), "אָבַד")
        # the mark's bold restored, the text the same: a verdict on the plain head is stale (round 5)
        plain_sha = judged_on(self.convert([plain]))
        self.assertNotEqual(plain_sha, bold_sha)
        with self.assertRaisesRegex(lex.ConversionError, "judged on another text"):
            self.convert([entry], glosses={"BDB-3": dict(held, definitionSha256=plain_sha)})
        with self.assertRaisesRegex(lex.ConversionError, "no part of speech"):
            self.convert([plain], glosses={"BDB-3": {"verdict": "confirmed", "gloss": "perish", "skipped": []}})

    def test_text_breaks_addenda_and_annotation_kinds(self):
        text = "† אָבַד vb. perish (ܐܶܒܰܕ ἀπόλλυμι) Jb 3:3 x a further paragraph, Gn 1:1"
        spans = spanned(text, ("אָבַד", "hebrew"), ("vb.", "bold"), ("perish", "italic"),
                        ("ܐܶܒܰܕ", "script", {"script": "syriac"}), ("ἀπόλλυμι", "script", {"script": "greek"}),
                        ref("Jb 3:3", 18003003), ("x", "sup"), ref("Gn 1:1", 1001001))
        breaks = [text.index("a further")]
        addendum_text = "Page 4:a. אָבַד add Gn 1:1"
        addendum = {"text": addendum_text, "spans": spanned(addendum_text, ("אָבַד", "hebrew"),
                                                             ref("Gn 1:1", 1001001)),
                    "paragraphs": 1, "printedAt": {"page": "4", "column": "a"}, "headword": "אָבַד"}
        lexicon, report = self.convert([model_entry("BDB-3", 3, text, spans, "אָבַד", breaks=breaks,
                                                    addenda=[addendum])])
        entry = lexicon["entries"][0]
        self.assertEqual(lexicon["meta"]["schemaVersion"], "3.0")
        self.assertEqual([s["id"] for s in entry["senses"]], ["1", "addendum-1"])
        main = entry["senses"][0]["definition"]
        self.assertIn("x\na further", main["text"])
        self.assertEqual(entry["senses"][1]["definition"]["text"], addendum_text)
        kinds = [(a["type"], a["text"], a.get("data")) for a in main["annotations"]]
        self.assertEqual(kinds, [("hebrew", "אָבַד", None), ("emphasis", "vb.", {"style": "bold"}),
                                 ("emphasis", "perish", {"style": "italic"}), ("greek", "ἀπόλλυμι", None),
                                 ("scripture", "Jb 3:3", {"sv": 18003003}), ("scripture", "Gn 1:1", {"sv": 1001001})])
        self.assertEqual(main["annotations"][-1]["start"], len(text) - len("Gn 1:1"))
        self.assertEqual(entry["senses"][0]["references"], [{"sv": 18003003}, {"sv": 1001001}])
        self.assertEqual(entry["senses"][1]["references"], [{"sv": 1001001}])
        self.assertEqual(report["counts"]["scripts.syriac"], 1)
        self.assertEqual(report["counts"]["spans.sup.textOnly"], 1)

    def test_links_are_written_or_listed_and_aquifer_compared(self):
        text = "y v. II. אבה, v. אבה, v. נֹגַהּ"
        spans = spanned(text, ("אבה", "hebrew"), ("אבה", "hebrew"), ("נֹגַהּ", "hebrew"))
        first = text.index("אבה")
        spans.insert(0, [first, first + 3, "resourceRef", {"contentId": "BDB00001",
                                                          "resourceCode": "BDBHebrewLexicon", "language": "eng"}])
        entries = HEADWORDS + [model_entry("BDB-9", 9, text, spans, None)]
        lexicon, report = self.convert(entries)
        links = [a for a in lexicon["entries"][-1]["senses"][0]["definition"]["annotations"]
                 if a["type"] == "lexicon-ref"]
        self.assertEqual([a["data"]["lexiconId"] for a in links], ["BDB-2"])
        self.assertEqual(sorted(x["reason"] for x in report["unresolvedLinks"]), ["ambiguous", "no-entry"])
        self.assertEqual(report["counts"]["resourceRefs.disagree"], 1)
        self.assertEqual(report["resourceRefsDisagreeing"][0]["ours"], "BDB-2")

    def test_the_hard_zeros_stop_the_conversion(self):
        text = "Jb 3:3"
        with self.assertRaises(lex.ConversionError):
            self.convert([model_entry("BDB-3", 3, text, [[0, 6, "underline"]])])
        with self.assertRaises(lex.ConversionError):
            lex.check_annotations(text, [{"type": "emphasis", "start": 0, "end": 2, "text": "Jb "}], set(), "x")
        with self.assertRaises(lex.ConversionError):
            lex.check_annotations(text, [{"type": "scripture", "start": 0, "end": 6, "text": text}], set(), "x")
        with self.assertRaises(lex.ConversionError):
            lex.check_annotations(text, [{"type": "lexicon-ref", "start": 0, "end": 2, "text": "Jb",
                                          "data": {"lexiconId": "BDB-1"}}], {"BDB-2"}, "x")
        with self.assertRaises(lex.ConversionError):
            self.convert([model_entry("BDB-3", 3, "a b", [], breaks=[2]), model_entry("BDB-3", 4, "c", [])])

    def test_a_range_renumbered_only_at_its_end_is_counted(self):
        text = "Mal 3:18–19"
        entries = [model_entry("BDB-1", 1, text, [[0, 11, "ref", {"start": "39003018", "end": "39003019"}]])]
        lexicon, report = self.convert(entries)
        annotation = lexicon["entries"][0]["senses"][0]["definition"]["annotations"][0]
        self.assertEqual(annotation["data"], {"sv": 39003018, "ev": 39004001})
        self.assertEqual(report["counts"]["citations.renumbered"], 1)

    def test_a_second_conversion_reports_only_its_own_readings(self):
        abbreviations = lex.Abbreviations([item("TelAm.", "TA, q.v.")])
        entries = [model_entry("BDB-1", 1, "so Tel Am. x", [])]
        for _ in range(2):
            lexicon, report = self.convert(entries, abbreviations)
            self.assertEqual(report["abbreviationsReadSpacedOrInContext"], {"Tel Am. read as TelAm.": 1})

    def test_search_text_is_core_s_depth_first_walk(self):
        entry = {"senses": [
            {"id": "1", "definition": {"text": "first"}, "gloss": "g", "senses": [
                {"id": "1.a", "shortDefinition": "short", "definition": ""},
                {"id": "1.b", "definition": {"text": "deep"}}]},
            {"id": "2", "definition": "second"}]}
        self.assertEqual(lex.search_text(entry), "first • g • short • deep • second")


SOURCES_PRESENT = all((bdb.SOURCE_ROOT / name).is_dir()
                      for name in ("BDBHebrewLexicon", "BDBAramaicLexicon", "jcuenod-BDB"))


@unittest.skipUnless(SOURCES_PRESENT, "the pinned BDB sources have not been fetched")
class PinnedLexiconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model = lex.load_model(None, bdb.SOURCE_ROOT)
        cls.lexicon, cls.report = lex.convert(model, lex.core_versify,
                                              lex.Abbreviations.from_file(lex.ABBREVIATIONS))
        cls.counts = cls.report["counts"]

    def test_pinned_counts(self):
        expected = {
            "citations.printRef": 713, "citations.printRef.linked": 708, "citations.printRef.spans": 713,
            "citations.printRef.unresolved.no-such-verse": 5,
            "annotations.abbrev": 144011, "annotations.emphasis": 75916, "annotations.greek": 5832,
            "annotations.hebrew": 116557, "annotations.lexicon-ref": 3047, "annotations.scripture": 168238,
            "citations.bookMentionedBefore": 73, "citations.bookPrintedBefore": 10825,
            "citations.bracketedVerseJoined": 1, "citations.commentaryBook": 18, "citations.looseRef": 755,
            "citations.looseRef.linked": 4, "citations.looseRef.spans": 755,
            "citations.looseRef.unresolved.chapter-only": 549,
            "citations.looseRef.unresolved.context-book-unread": 5,
            "citations.looseRef.unresolved.loose-without-verse": 49, "citations.looseRef.unresolved.no-chapter": 119,
            "citations.looseRef.unresolved.no-such-verse": 1,
            "citations.looseRef.unresolved.unknown-abbreviation": 27,
            "citations.looseRef.unresolved.unreadable": 1, "citations.ref": 168130,
            "citations.ref.bookFrom.before.bookDiffers": 4, "citations.ref.bookFrom.before.equal": 10299,
            "citations.ref.bookFrom.before.equalAfterConversion": 38,
            "citations.ref.bookFrom.before.verseDiffers": 1, "citations.ref.bookFrom.context.bookDiffers": 151,
            "citations.ref.bookFrom.context.equal": 56208,
            "citations.ref.bookFrom.context.equalAfterConversion": 215,
            "citations.ref.bookFrom.context.verseDiffers": 50, "citations.ref.bookFrom.mention.bookDiffers": 3,
            "citations.ref.bookFrom.mention.equal": 67, "citations.ref.bookFrom.mention.equalAfterConversion": 1,
            "citations.ref.bookFrom.printed.bookDiffers": 50, "citations.ref.bookFrom.printed.equal": 100394,
            "citations.ref.bookFrom.printed.equalAfterConversion": 33,
            "citations.ref.bookFrom.printed.verseDiffers": 12, "citations.ref.class.bookDiffers": 208,
            "citations.ref.class.equal": 166968, "citations.ref.class.equalAfterConversion": 287,
            "citations.ref.class.verseDiffers": 63, "citations.ref.dashRangesJoined": 42,
            "citations.ref.linked": 167526, "citations.ref.spans": 168173,
            "citations.ref.unresolved.ambiguous-abbreviation": 13, "citations.ref.unresolved.chapter-only": 1,
            "citations.ref.unresolved.context-book-unread": 22, "citations.ref.unresolved.no-book": 12,
            "citations.ref.unresolved.no-chapter": 1, "citations.ref.unresolved.no-such-verse": 535,
            "citations.ref.unresolved.number-in-brackets": 1, "citations.ref.unresolved.unknown-abbreviation": 16,
            "citations.ref.unresolved.unreadable": 3, "citations.renumbered": 14112,
            "citations.untaggedRangeEndRead": 11, "entries": 11508, "links.found": 4098, "links.resolved": 3047,
            "links.unresolved.ambiguous": 781, "links.unresolved.no-entry": 154, "links.unresolved.numeral": 27,
            "links.unresolved.page": 26, "links.unresolved.pointing": 63, "resourceRefs.agree": 1336,
            "resourceRefs.disagree": 504, "scripts.arabic": 3331, "scripts.ethiopic": 690, "scripts.greek": 5832,
            "scripts.persian": 11, "scripts.samaritan": 23, "scripts.syriac": 2129, "senses.addenda": 201,
            "spans.marker.textOnly": 2, "spans.sup.textOnly": 11635,
        }
        self.assertEqual(dict(self.counts), expected)
        self.assertEqual(self.counts["annotations.scripture"],
                         self.counts["citations.ref.linked"] + self.counts["citations.looseRef.linked"]
                         + self.counts["citations.printRef.linked"])
        per_item = self.report["abbreviationsPerItem"]
        self.assertEqual((len(per_item), len(self.report["abbreviationItemsNeverFound"])), (659, 230))
        # A form two items share counts once for each of them.
        shared = sum(1 for entry in self.lexicon["entries"] for sense in entry["senses"]
                     for a in sense["definition"].get("annotations", [])
                     if a["type"] == "abbrev" and " / " in a["data"]["expansion"])
        self.assertEqual((sum(per_item.values()), shared), (self.counts["annotations.abbrev"] + shared, 127))
        self.assertEqual({k: per_item[k] for k in ("cf.", "v.", "c.", "t. (following a number)", "n.")},
                         {"cf.": 11320, "v.": 7639, "c.": 5180, "t. (following a number)": 5124, "n.": 4813})
        self.assertEqual(self.report["signs"], {"†": 10429, "‖": 5033, "√": 1374, "[": 5287, "]": 5247, "=": 8125,
                                                "+": 13081, ">": 421, "<": 240, "′": 0, "´": 16753, "‸": 0})
        self.assertTrue(self.report["pageAnnotations"].startswith("none"))
        self.assertEqual(len(self.report["unresolvedLinks"]), self.counts["links.found"] - self.counts["links.resolved"])

    def test_every_tagged_citation_is_linked_or_listed(self):
        self.assertEqual(self.counts["citations.ref.spans"],
                         self.counts["citations.ref"] + self.counts["citations.ref.dashRangesJoined"]
                         + self.counts["citations.bracketedVerseJoined"])
        self.assertEqual(self.counts["citations.looseRef.spans"],
                         self.counts["citations.looseRef"] + self.counts.get("citations.looseRef.dashRangesJoined", 0))
        unresolved = sum(1 for x in self.report["unresolvedCitations"] if x["kind"] == "ref")
        self.assertEqual(self.counts["citations.ref.linked"] + unresolved, self.counts["citations.ref"])
        classes = sum(self.counts[f"citations.ref.class.{c}"]
                      for c in ("equal", "equalAfterConversion", "bookDiffers", "verseDiffers"))
        self.assertEqual(classes, self.counts["citations.ref.linked"])
        self.assertEqual(len(self.report["citationsDisagreeingWithAquifer"]),
                         self.counts["citations.ref.linked"] - self.counts["citations.ref.class.equal"])

    def test_examples(self):
        entries = {entry["key"]: entry for entry in self.lexicon["entries"]}
        main = entries["BDB-8"]["senses"][0]["definition"]
        ez = next(a for a in main["annotations"] if a["type"] == "scripture" and a["text"] == "Ez 6:3")
        self.assertEqual(ez["data"], {"sv": 26006003})
        self.assertEqual([s["id"] for s in entries["BDB-19"]["senses"]], ["1", "addendum-1"])
        links = [a["data"]["lexiconId"] for a in entries["BDB-6"]["senses"][0]["definition"]["annotations"]
                 if a["type"] == "lexicon-ref"]
        self.assertEqual(links, ["BDB-23", "BDB-18"])
        jonah = [x for x in self.report["unresolvedCitations"] if x["key"] == "BDB-8" and x["text"] == "Jn 1:6"]
        self.assertEqual([x["reason"] for x in jonah], ["ambiguous-abbreviation"])
        joshua = [x for x in self.report["unresolvedCitations"] if x["key"] == "BDB-8" and x["text"] == "7:7"]
        self.assertEqual([x["reason"] for x in joshua], ["unknown-abbreviation"])
        nehemiah = [a for a in entries["BDB-9653"]["senses"][0]["definition"]["annotations"]
                    if a["type"] == "scripture" and a["text"] == "Ne 7:[72]"]
        self.assertEqual([a["data"] for a in nehemiah], [{"sv": 16007073}])
        moore = [a for a in entries["BDB-150"]["senses"][1]["definition"]["annotations"]
                 if a["type"] == "scripture" and a["text"] == "Ju 1:5"]
        self.assertEqual([a["data"] for a in moore], [{"sv": 7001005}])

    def test_printed_text_put_back(self):
        # BDB-4465 כָּלָה: Piel and Pual, p. 478, transcribed from the print
        # (supplements.json); its citations read from the print.
        entry = next(item for item in self.lexicon["entries"] if item["key"] == "BDB-4465")
        definition = entry["senses"][0]["definition"]
        self.assertRegex(definition["text"], r"†\.\nPi\.:140 Pf\. \S+ Gn 18:33 \+,")
        self.assertTrue(definition["text"].endswith("Gn 2:1 be completed (P)."))
        verses = [a["data"]["sv"] for a in definition["annotations"] if a["type"] == "scripture" and a["text"] == "Gn 18:33"]
        self.assertEqual(verses, [1018033, 1018033])        # cited twice in the Piel
        # Its citations are checked against its witness (WitnessTests).
        # The print's "1 Ch 31¹" (1 Chronicles has 29 chapters) stays text.
        self.assertIn({"key": "BDB-4465", "text": "1 Ch 31:1", "reason": "no-such-verse"},
                      [{k: x[k] for k in ("key", "text", "reason")} for x in self.report["unresolvedCitations"]])

    def test_core_inspects_it_clean_and_writes_the_same_search_text(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bdb.json"
            path.write_text(json.dumps(self.lexicon, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(lex.inspect_clean(path), [])
        self.assertEqual(lex.search_text_differences(self.lexicon), [])

    def test_the_head_s_part_of_speech(self):
        """bdb_aquifer_head: the printed mark's name on sense "1" only, and
        what was read, refused and listed, pinned."""
        import bdb_aquifer_head as head
        head_report = self.report["head"]
        self.assertEqual(head_report["partOfSpeech"], {"verb": 1524, "proper name, masculine": 1335, "noun feminine": 1234, "noun masculine": 1189, "noun [masculine]": 1033, "proper name, place": 589, "adjective": 338, "adjective, gentilic": 190, "verb denominative": 143, "proper name, feminine": 95, "proper name": 80, "noun [feminine]": 52, "adverb": 49, "noun [masculine], plural": 34, "proper name, people": 31, "noun feminine, plural": 26, "noun masculine, plural": 24, "noun masculine / feminine": 22, "substantive": 20, "proper name, deity": 19, "proper name, territory": 16, "proper name, river": 15, "preposition": 15, "interjection": 14, "proper name, mountain": 14, "adjective, verbal": 13, "noun masculine, collective": 10, "conjunction": 10, "proper name, people / territory": 8, "noun": 7, "noun feminine, collective": 6, "noun feminine / masculine": 6, "noun [feminine], plural": 6, "noun [masculine], dual": 5, "proper name, people, plural": 5, "particle": 5, "noun [masculine], plural, abstract": 5, "adjective / substantive": 5, "noun, plural, abstract": 5, "proper name, territory / people": 5, "proper name, [masculine]": 4, "noun [masculine], collective": 4, "adjective / noun masculine": 4, "proper name, masculine / people": 4, "adjective, gentilic, plural": 4, "noun, gentilic": 4, "noun, plural, indeclinable": 4, "noun, indeclinable": 4, "demonstrative pronoun, plural": 4, "proper name, masculine / feminine": 3, "proper name, masculine, plural": 3, "demonstrative particle": 3, "adjective, feminine": 3, "noun feminine, abstract": 3, "noun, plural": 3, "proper name, place / person": 3, "noun feminine, verbal": 2, "adjective, masculine": 2, "adjective / noun, gentilic": 2, "noun, verbal": 2, "proper name, masculine / territory": 2, "preposition / conjunction": 2, "noun, gentilic, plural": 2, "proper name, masculine / place": 2, "proper name, feminine / masculine": 2, "noun feminine, dual": 2, "noun feminine, denominative": 2, "demonstrative pronoun, common": 2, "pronoun, masculine / feminine, plural": 1, "proper name, masculine, collective": 1, "noun masculine / feminine, collective": 1, "noun feminine, abstract, plural": 1, "noun masculine, denominative": 1, "proper name, territory, masculine": 1, "proper name, place / people": 1, "pronoun, common": 1, "pronoun, feminine": 1, "demonstrative pronoun / adverb": 1, "noun masculine / adjective": 1, "noun feminine, plural, abstract": 1, "adjective, plural": 1, "substantive / adverb": 1, "proper name, person": 1, "proper name, person / place": 1, "adverb / conjunction": 1, "interrogative pronoun": 1, "interrogative adverb": 1, "noun masculine, dual": 1, "noun, plural, gentilic": 1, "adjective / noun [masculine]": 1, "noun masculine, plural, abstract": 1, "proper name, people, collective": 1, "adjective / noun": 1, "pronoun": 1, "proper name, feminine / place": 1, "adjective, masculine, gentilic, plural": 1, "adjective, feminine, gentilic": 1, "proper name, place / masculine": 1, "adjective, indeclinable": 1, "demonstrative pronoun, feminine": 1, "interrogative particle": 1, "adjective, denominative": 1})
        self.assertEqual(head_report["noPartOfSpeech"], {"no bold": 2541, "not after the headword": 379, "the mark may go on": 72, "not in the table": 57, "the bold goes on": 34, "no mark": 24, "the mark goes on in bold": 19, "a label first": 13, "'m.' before the class": 10, "the mark's end is unread": 9, "the mark is attributed": 8, "a period missing inside the mark": 8, "a token runs past the bold": 5, "'f.' before the class": 2, "a form may follow the attribute": 2, "the join's scope is unclear": 1, "'loc.' on a common adjective": 1, "denom. may be one stem's": 1, "'et' joins nothing": 1, "the attribute is qualified": 1, "'pr.' joined to 'f.'": 1, "pr. not right after n.": 1, "'dei' on a common noun": 1})
        self.assertEqual(head_report["unlistedTokens"], {"m.": 2618, "f.": 1414, "[m.]": 1086, "denom.": 147, "[f.]": 58, "et": 42, "&": 40, "terr.": 32, "prep.": 17, "interj.": 14, "mont.": 14, "verb.": 12, "fl.": 11, "demonstr.": 11, "pron.": 9, "indecl.": 9, "du.": 8, "dei": 5, "flum.": 4, "comm.": 3, "interrog.": 3, "verbal.": 2})
        self.assertEqual(len(head_report["marksListed"]), 234)
        named = 0
        for entry in self.lexicon["entries"]:
            first = entry["senses"][0]
            read = head.read(first["definition"]["text"], first["definition"].get("annotations", []))
            self.assertEqual(first.get("partOfSpeech"), read.part_of_speech, entry["key"])
            named += "partOfSpeech" in first
            for sense in entry["senses"][1:]:
                self.assertNotIn("partOfSpeech", sense, entry["key"])
        self.assertEqual(named, 8317)

    def test_heads_as_printed(self):
        """Corpus heads with the name each prints, stated by hand (None: a
        mark the reader must refuse: partial, broken or going on)."""
        expected = {"BDB-8": "verb", "BDB-102": "noun feminine", "BDB-4": "noun [masculine]", "BDB-19": "noun masculine", "BDB-7": "proper name, masculine", "BDB-81": "proper name, place", "BDB-38": "adjective, gentilic", "BDB-2196": None, "BDB-656": None, "BDB-684": None, "BDB-9684": "verb denominative", "BDB-1217": None, "BDB-3766": None, "BDB-8249": "noun feminine", "BDB-8517": "noun [masculine]", "BDB-5": "noun masculine, collective", "BDB-10155": None, "BDB-6502": None, "BDB-7206": "proper name, masculine", "BDB-10858": "demonstrative pronoun, feminine", "BDB-10732": None, "BDB-6324": "verb", "BDB-2037": "verb", "BDB-4615": None, "BDB-7306": "verb", "BDB-1172": None, "BDB-374": "adjective", "BDB-4900": "proper name, place", "BDB-5403": "proper name, deity", "BDB-8804": "verb", "BDB-1457": "adjective", "BDB-3380": "proper name, place / person", "BDB-5437": None, "BDB-7927": None, "BDB-4548": None, "BDB-776": "proper name, masculine", "BDB-10720": "interjection", "BDB-4369": None, "BDB-3972": None, "BDB-386": None, "BDB-1033": "proper name, masculine", "BDB-9026": None, "BDB-2702": None, "BDB-262": "noun masculine", "BDB-290": "proper name, masculine", "BDB-13": None, "BDB-2547": None, "BDB-906": "proper name", "BDB-4123": None, "BDB-2408": None, "BDB-85": None, "BDB-3961": None, "BDB-9807": "verb", "BDB-9936": "proper name, place / masculine", "BDB-7970": "adjective, gentilic, plural", "BDB-707": None, "BDB-8688": None, "BDB-105": "noun [masculine]", "BDB-12": "noun [masculine]", "BDB-11096": "noun masculine", "BDB-4405": "proper name, masculine", "BDB-2555": None, "BDB-8560": None, "BDB-4696": "verb denominative", "BDB-10299": "verb denominative", "BDB-3388": "verb", "BDB-8796": "noun [masculine], plural", "BDB-10659": "noun masculine, plural", "BDB-4640": None, "BDB-6423": None, "BDB-8419": None, "BDB-8743": "verb denominative", "BDB-476": "pronoun, masculine / feminine, plural", "BDB-10033": "noun masculine / feminine", "BDB-5849": "proper name, masculine / place", "BDB-899": "proper name, people / territory", "BDB-2702": "noun masculine / feminine", "BDB-3891": "adjective / substantive", "BDB-4033": "preposition / conjunction", "BDB-10155": "noun feminine / masculine", "BDB-2039": "proper name, place / people", "BDB-9048": "adjective", "BDB-647": "noun masculine / feminine, collective", "BDB-2501": None}
        found = {entry["key"]: entry["senses"][0].get("partOfSpeech") for entry in self.lexicon["entries"]
                 if entry["key"] in expected}
        self.assertEqual(found, expected)

    def test_the_head_s_mark_ends_where_it_may(self):
        """Every distinct named mark, its punctuation broken or more mark
        after it, gives the same name or none (test_bdb_aquifer_head's
        property); what touches each named mark's end, the plain-type
        abbreviations after it, the marks whose end is unread, and a crude
        second reader's census of table tokens after the mark (usage notes:
        "only pl.", "(f. Psalm 42:2)"), pinned."""
        import bdb_aquifer_head as head
        sys.path.insert(0, str(REPOSITORY_ROOT / "tests"))
        from test_bdb_aquifer_head import census, counted as census_counts, joins_near, property_failures
        marks, touching, roman, unread, counted, joins = set(), Counter(), Counter(), [], {}, {}
        for entry in self.lexicon["entries"]:
            definition = entry["senses"][0]["definition"]
            text, annotations = definition["text"], definition.get("annotations", [])
            read = head.read(text, annotations)
            if read.mark_start is not None and joins_near(text, read.mark_start):
                joins[entry["key"]] = read.part_of_speech
            if (read.reason or "").startswith("the mark's end is unread"):
                unread.append(entry["key"])
            if not read.part_of_speech:
                continue
            marks.add((read.mark, read.part_of_speech))
            after = text[read.read_end:read.read_end + 1]
            touching["end" if not after else "space" if after.isspace() else "digit" if after.isdigit()
                     else "letter" if after.isalpha() else after] += 1
            following = head.NEXT.match(text, read.read_end)
            if following and head.abbreviation_like(following.group(1)) and not following.group(1).startswith("[") \
                    and head.table_key(following.group(1), fold=False)[0] is None:
                roman[following.group(1)] += 1
            left = [word for word in census(text, annotations, read.read_end) if census_counts(word)]
            if left:
                counted[entry["key"]] = " ".join(left)
        self.assertEqual(len(marks), 198)
        self.assertEqual(property_failures(sorted(marks)), [])
        self.assertEqual(dict(touching), {"space": 7557, ":": 673, "letter": 17, "\u2014": 9, ";": 8, ",": 40, "(": 5, "digit": 7, "]": 1})
        self.assertEqual(dict(roman), {"a": 313, "exclam.": 1, "cstr.": 5, "Niph.": 21, "Hiph.": 34, "v.": 77, "Canaan.": 1, "id.": 108, "odorif.": 1, "folly.": 1, "flame.": 1, "fr.": 4, "perh.": 18, "app.": 1, "prop.": 3, "Pi.": 49, "c.": 29, "Ephrathite.": 1, "prob.": 37, "Isr.": 1, "acc.": 2, "E.": 4, "appar.": 23, "Po.": 1, "mt.": 1, "dub.": 25, "alw.": 6, "i.": 3, "contr.": 1, "deriv.": 1, "mng.": 6, "etym.": 1, "Pilp.": 4, "Hithp.": 11, "unitedness.": 1, "born.": 1, "a.": 1, "sf.": 2, "Impf.": 1, "Levites.": 1, "poss.": 1, "V.": 1, "N.": 1, "M": 2, "Assyr.": 1, "usu.": 13, "term.": 1, "S": 1, "architect.": 1, "Hithpô‘.": 1, "archit.": 1, "I.": 1, "Hitp.": 1, "A": 1, "Pō‘.": 4, "E": 1, "Can.": 1, "Hoph.": 3, "erron.": 1, "Ephr.": 1, "burning.": 1, "Pō‘l.": 1, "lit.": 1, "love.": 1, "kg.": 1, "Pu.": 2, "Bab.": 2, "SW.": 1, "abbrev.": 1, "Haph.": 11, "Pa.": 17, "Pe.": 1, "Hithpa.": 5, "Ithpe.": 1, "N": 1, "Hithpe.": 2, "Ethpō‘l.": 1, "Pers.": 2})
        self.assertEqual(unread, ["BDB-367", "BDB-1172", "BDB-1205", "BDB-4204", "BDB-7360", "BDB-8748", "BDB-8883", "BDB-9007", "BDB-9703"])
        self.assertEqual(counted, {"BDB-7": "Pers.", "BDB-71": "m.", "BDB-208": "f.", "BDB-240": "f.", "BDB-262": "f.", "BDB-455": "f.", "BDB-483": "f.", "BDB-562": "pl", "BDB-819": "n. gent.", "BDB-831": "f.", "BDB-879": "m. f. m.", "BDB-970": "pl.", "BDB-1014": "Pers.", "BDB-1015": "Pers.", "BDB-1062": "n. pr. loc.", "BDB-1122": "f.", "BDB-1539": "f.", "BDB-1570": "f.", "BDB-1650": "pl.", "BDB-1781": "f.", "BDB-1833": "pl.", "BDB-1901": "m.", "BDB-2041": "pl.", "BDB-2095": "PERSON", "BDB-2142": "m.", "BDB-2331": "du.", "BDB-2440": "pl.", "BDB-2637": "pl.", "BDB-2739": "pl.", "BDB-2760": "pl.", "BDB-2763": "n. pr.", "BDB-2859": "f.", "BDB-2925": "n. pr.", "BDB-3053": "n. pr. m.", "BDB-3061": "n. pr.", "BDB-3316": "n. pr.", "BDB-3532": "pl.", "BDB-3558": "pl.", "BDB-3701": "pl.", "BDB-3740": "n. pr.", "BDB-3754": "m.", "BDB-3778": "PERSON", "BDB-3797": "m.", "BDB-3823": "m.", "BDB-3824": "n. pr.", "BDB-3880": "pl.", "BDB-3984": "pl.", "BDB-4078": "pl.", "BDB-4081": "pl.", "BDB-4253": "pl.", "BDB-4460": "n. pr.", "BDB-4511": "pl.", "BDB-4543": "du. pl.", "BDB-4635": "pl.", "BDB-4658": "f.", "BDB-4992": "pl.", "BDB-5103": "pl.", "BDB-5142": "pl.", "BDB-5594": "f.", "BDB-5610": "PERSON", "BDB-5966": "m.", "BDB-6079": "f.", "BDB-6118": "f.", "BDB-6135": "pl.", "BDB-6289": "pl.", "BDB-6603": "n. pr. div.", "BDB-6724": "n. pr. m.", "BDB-6837": "n. pr.", "BDB-6849": "n. pr. div.", "BDB-6869": "pl.", "BDB-6883": "m.", "BDB-6942": "pl.", "BDB-7091": "adj.", "BDB-7128": "n. pr.", "BDB-7327": "pron.", "BDB-7531": "PERSON", "BDB-7644": "m.", "BDB-7684": "pl.", "BDB-7750": "sg.", "BDB-7784": "n. pr. m.", "BDB-7819": "m. f.", "BDB-7942": "f.", "BDB-7979": "m.", "BDB-8186": "m.", "BDB-8314": "m.", "BDB-8801": "m.", "BDB-8955": "m.", "BDB-9189": "n. pr.", "BDB-9537": "n. pr. m.", "BDB-9599": "m.", "BDB-9617": "pl.", "BDB-9637": "f.", "BDB-9784": "pl.", "BDB-10063": "pl.", "BDB-10112": "n. pr.", "BDB-10411": "PERSON", "BDB-10597": "PERSON", "BDB-10643": "m.", "BDB-10737": "du.", "BDB-10781": "f.", "BDB-10923": "pl.", "BDB-11293": "Pers.", "BDB-11497": "Pers.", "BDB-11529": "Pers."})
        self.assertEqual(joins, {"BDB-23": "proper name, feminine", "BDB-26": "proper name, masculine / feminine", "BDB-29": "proper name, masculine / feminine", "BDB-476": "pronoun, masculine / feminine, plural", "BDB-590": "verb", "BDB-647": "noun masculine / feminine, collective", "BDB-739": "noun [masculine]", "BDB-864": "noun feminine / masculine", "BDB-879": "noun feminine", "BDB-899": "proper name, people / territory", "BDB-1652": None, "BDB-1812": "proper name, masculine", "BDB-1861": None, "BDB-1880": "noun masculine / feminine", "BDB-1885": "noun masculine / feminine", "BDB-1927": None, "BDB-2039": "proper name, place / people", "BDB-2218": "noun masculine / feminine", "BDB-2279": None, "BDB-2331": "proper name, feminine", "BDB-2336": None, "BDB-2345": "proper name, masculine", "BDB-2501": None, "BDB-2544": "demonstrative pronoun / adverb", "BDB-2576": "noun [feminine]", "BDB-2625": "noun masculine / adjective", "BDB-2668": None, "BDB-2687": "verb", "BDB-2702": "noun masculine / feminine", "BDB-2738": "noun [masculine]", "BDB-2744": "noun feminine / masculine", "BDB-2795": "adjective / noun masculine", "BDB-2985": "adjective / noun masculine", "BDB-3050": "noun masculine", "BDB-3085": "noun masculine / feminine", "BDB-3138": None, "BDB-3211": "noun masculine / feminine", "BDB-3229": "noun masculine / feminine", "BDB-3300": "verb", "BDB-3367": "noun masculine / feminine", "BDB-3380": "proper name, place / person", "BDB-3505": None, "BDB-3532": "noun masculine", "BDB-3576": "adjective / noun, gentilic", "BDB-3661": "proper name, masculine / people", "BDB-3686": "proper name, place / person", "BDB-3767": "proper name, place / person", "BDB-3821": "noun [masculine]", "BDB-3842": "proper name, masculine / territory", "BDB-3863": "substantive / adverb", "BDB-3891": "adjective / substantive", "BDB-3893": "adverb", "BDB-3972": None, "BDB-4033": "preposition / conjunction", "BDB-4072": "proper name, person / place", "BDB-4308": "adverb / conjunction", "BDB-4323": "noun masculine / feminine", "BDB-4406": None, "BDB-4410": None, "BDB-4487": "adjective / substantive", "BDB-4543": "noun masculine", "BDB-4546": "proper name, masculine / territory", "BDB-4654": "noun [masculine]", "BDB-4683": "adjective, gentilic", "BDB-4686": "proper name, people / territory", "BDB-4821": "proper name, masculine / people", "BDB-4875": "noun masculine / feminine", "BDB-4963": None, "BDB-5052": "proper name, people / territory", "BDB-5088": "proper name, people / territory", "BDB-5388": "proper name, masculine / place", "BDB-5431": "proper name, masculine / feminine", "BDB-5503": None, "BDB-5581": None, "BDB-5656": "proper name, feminine / masculine", "BDB-5681": "adjective / substantive", "BDB-5702": "proper name, people / territory", "BDB-5716": None, "BDB-5809": None, "BDB-5849": "proper name, masculine / place", "BDB-5873": "substantive", "BDB-5899": "adjective / noun masculine", "BDB-6063": "noun [masculine]", "BDB-6130": "substantive", "BDB-6131": "adjective / substantive", "BDB-6434": "substantive", "BDB-6534": "noun masculine / feminine", "BDB-6615": None, "BDB-6741": None, "BDB-6748": "adjective / noun, gentilic", "BDB-6757": "noun", "BDB-6763": "noun masculine / feminine", "BDB-6825": None, "BDB-6843": "noun masculine / feminine", "BDB-6925": "adjective / noun [masculine]", "BDB-7022": "noun feminine / masculine", "BDB-7096": "substantive", "BDB-7161": "verb", "BDB-7225": None, "BDB-7232": "substantive", "BDB-7351": "proper name, masculine / people", "BDB-7416": "noun masculine / feminine", "BDB-7482": "noun masculine / feminine", "BDB-7507": "adjective / noun", "BDB-7530": "proper name, feminine / masculine", "BDB-7699": "noun masculine", "BDB-7807": "proper name, people / territory", "BDB-7819": "noun masculine", "BDB-8153": "adjective / noun masculine", "BDB-8561": "proper name, territory / people", "BDB-8658": None, "BDB-8871": "noun masculine / feminine", "BDB-8929": None, "BDB-9048": "adjective", "BDB-9214": "adjective", "BDB-9261": "proper name, feminine / place", "BDB-9368": "noun masculine / feminine", "BDB-9530": None, "BDB-9532": "proper name, masculine / people", "BDB-9616": "proper name, people / territory", "BDB-9624": None, "BDB-9653": "noun masculine / feminine", "BDB-9683": None, "BDB-9698": "verb", "BDB-9714": "noun feminine", "BDB-9724": "noun masculine / feminine", "BDB-9936": "proper name, place / masculine", "BDB-10027": None, "BDB-10033": "noun masculine / feminine", "BDB-10155": "noun feminine / masculine", "BDB-10212": "noun feminine", "BDB-10448": "noun feminine / masculine", "BDB-10451": "proper name, territory / people", "BDB-10492": "noun [masculine]", "BDB-10494": "adjective / substantive", "BDB-10498": "proper name, territory / people", "BDB-10504": "proper name, territory / people", "BDB-10876": "particle", "BDB-11108": "proper name, people / territory", "BDB-11173": "noun feminine / masculine", "BDB-11231": "preposition / conjunction", "BDB-11286": "noun masculine / feminine", "BDB-11309": "proper name, territory / people", "BDB-11381": "noun masculine / feminine"})                      # every head with a join near its mark, and its name


@unittest.skipUnless(SOURCES_PRESENT, "the pinned BDB sources have not been fetched")
class WitnessTests(unittest.TestCase):
    """Text put back from the print is checked by its witness: each fill's
    citations as a blind reader listed them from the scan (supplements.json
    "cites"). The converter's reading must be that list, or it stops."""

    @classmethod
    def setUpClass(cls):
        import bdb_aquifer_corrections as corrections
        import bdb_aquifer_supplements as supplements
        cls.supplements = supplements
        cls.gaps = supplements.load()
        keys = {gap["entry"] for gap in cls.gaps}
        base = lex.load_model(None, bdb.SOURCE_ROOT, corrections.load(), None)
        cls.base = {"entries": [entry for entry in base["entries"] if entry["key"] in keys]}

    def convert(self, gaps):
        return lex.convert(self.supplements.prepared(self.base, None, gaps), lex.core_versify)

    def changed(self, gap_id, **change):
        import copy
        gaps = copy.deepcopy(self.gaps)
        gap = next(g for g in gaps if g["id"] == gap_id)
        for name, edit in change.items():
            gap[name] = edit(gap[name])
        return gaps

    def changed_both(self):
        gaps = self.changed("BDB-7232/1", text=lambda text: [line.replace("48<sup>14</sup>", "48:14") for line in text])
        gap = next(g for g in gaps if g["id"] == "BDB-7232/2")
        gap["text"] = ["¶ψ 48<sup>14</sup>. " + gap["text"][0][1:]] + gap["text"][1:]
        return gaps

    def test_a_model_prepared_without_its_witness_stops_it(self):
        model = self.supplements.prepared(self.base, None, self.gaps)
        del model["supplementCites"]
        with self.assertRaisesRegex(lex.ConversionError, "no fill's witness"):
            lex.convert(model, lex.core_versify)

    def refused(self, gaps, gap_id):
        with self.assertRaisesRegex(lex.ConversionError, gap_id.split("/")[0]):
            self.convert(gaps)

    def test_every_fill_reads_as_its_witness_lists(self):
        _, report = self.convert(self.gaps)
        counts = report["counts"]
        # Pinned literally: a citation dropped from a fill and its witness
        # alike still shows.
        self.assertEqual({gap["id"]: len(gap["cites"]) for gap in self.gaps},
                         {"BDB-2315/1": 381, "BDB-2675/1": 1, "BDB-4434/1": 17, "BDB-4465/1": 144,
                          "BDB-4730/1": 3, "BDB-6337/1": 50, "BDB-7227/1": 61, "BDB-7230/1": 34,
                          "BDB-7232/1": 17, "BDB-7232/2": 3, "BDB-7982/1": 0, "BDB-8804/1": 3, "BDB-10098/1": 1})
        self.assertEqual((counts["citations.printRef"], counts["citations.printRef.linked"],
                          counts["citations.printRef.unresolved.no-such-verse"]), (713, 708, 5))
        unlinked = sorted((gap["id"], row["printed"], row["unlinked"]) for gap in self.gaps
                          for row in gap["cites"] if "unlinked" in row)
        self.assertEqual(unlinked, [
            ("BDB-2315/1", "chap. 9", "chapter-only"), ("BDB-2315/1", "ψ 42–83", "chapter-only"),
            ("BDB-4465/1", "1 Ch 31¹", "no-such-verse"), ("BDB-7227/1", "20⁷·²³", "no-such-verse"),
            ("BDB-7227/1", "46³⁴", "no-such-verse"), ("BDB-7227/1", "Jo 14¹⁰·¹⁰", "no-such-verse"),
            ("BDB-7227/1", "Jo 14¹⁰·¹⁰", "no-such-verse")])
        # The range across chapters is one citation, Gn 2:4–3:23, linked as one.
        gn = next(row for row in self.gaps[0]["cites"] if row["printed"] == "Gn 2⁴ᵇ—3²³")
        self.assertEqual((gn["chapter"], gn["verse"], gn["chapterEnd"], gn["verseEnd"]), (2, 4, 3, 23))
        lexicon, _ = self.convert(self.gaps)
        yhwh = next(entry for entry in lexicon["entries"] if entry["key"] == "BDB-2315")
        self.assertEqual([a["data"] for a in yhwh["senses"][0]["definition"]["annotations"]
                          if a["type"] == "scripture" and a["text"] == "Gn 2:4b–3:23"], [{"sv": 1002004, "ev": 1003023}])

    def test_each_fill_links_the_verses_its_witness_lists(self):
        # What is written out, not only what was read: each fill's scripture
        # annotations, in order, are its linked rows versified.
        lexicon, _ = self.convert(self.gaps)
        model = self.supplements.prepared(self.base, None, self.gaps)
        entries = {entry["key"]: entry for entry in lexicon["entries"]}
        linked = [row for gap in self.gaps for row in gap["cites"] if row["verse"] is not None and "unlinked" not in row]
        ids = set()
        for row in linked:
            book = lex.look_up_book(row["book"])[0]
            ids.add(lex.hebrew_id(book, row["chapter"], row["verse"]))
            if row["verseEnd"]:
                ids.add(lex.hebrew_id(book, row["chapterEnd"] or row["chapter"], row["verseEnd"]))
        english = lex.core_versify(ids)
        total = 0
        for key, blocks in model["supplementCites"].items():
            sense = entries[key]["senses"][0]
            annotations = sense["definition"]["annotations"]
            links = [a for a in annotations if a["type"] == "scripture"]
            # No two links overlap anywhere in the entry, and the sense's
            # references are its links.
            for one, two in zip(links, links[1:]):
                self.assertLessEqual(one["end"], two["start"], key)
            self.assertEqual(sense.get("references"), [a["data"] for a in links], key)
            for block in blocks:
                placed = [a for a in annotations if a["type"] == "scripture" and block["start"] <= a["start"] < block["end"]]
                written = [a["data"] for a in placed]
                # Each link on its own citation: none overlap, and each shows its verse.
                for one, two in zip(placed, placed[1:]):
                    self.assertLessEqual(one["end"], two["start"], block["gap"])
                rows = [row for row in block["cites"] if row["verse"] is not None and "unlinked" not in row]
                for a, row in zip(placed, rows):
                    # One citation per link, of a citation's own shape: book (or
                    # none), chapter:verse or v:verse, and a range's end.
                    self.assertRegex(a["text"], r"^(?:(?:[1-3] )?[^\W\d_]+\.? )?(?:\d+[–-])?(?:\d+|v):\d+[a-d]?"
                                                r"(?:[–-](?:\d+:)?\d+[a-d]?)?$", (block["gap"], row["printed"]))
                    # A book it shows is the witness's own, whole ("2 K", not "K").
                    shown = re.match(r"((?:[1-3] )?[^\W\d_]+\.?) ", a["text"])
                    if shown and row["book"] is not None:
                        self.assertEqual(shown.group(1), "Psalm" if row["book"] == "ψ" else row["book"].strip(),
                                         (block["gap"], row["printed"]))
                    self.assertRegex(a["text"], rf"(?:(?<!\d){row['chapter']}|v):{row['verse']}(?!\d)",
                                     (block["gap"], row["printed"]))
                    if row["verseEnd"]:
                        end = (f"{row['chapterEnd']}:" if row["chapterEnd"] else r"(?<!:)") + f"{row['verseEnd']}"
                        self.assertRegex(a["text"], rf"[–-]{end}[a-d]?$", (block["gap"], row["printed"]))
                wanted = []
                for row in block["cites"]:
                    if row["verse"] is None or "unlinked" in row:
                        continue
                    book = lex.look_up_book(row["book"])[0]
                    first = english[lex.hebrew_id(book, row["chapter"], row["verse"])][0]
                    data = {"sv": first}
                    if row["verseEnd"]:
                        data["ev"] = english[lex.hebrew_id(book, row["chapterEnd"] or row["chapter"], row["verseEnd"])][0]
                    wanted.append(data)
                self.assertEqual(written, wanted, block["gap"])
                total += len(written)
        self.assertEqual(total, 708)

    def test_the_digital_text_round_a_fill_reads_as_without_it(self):
        # A fill changes no citation of the digital text: each supplemented
        # entry's own links (outside its fills) are those it has unfilled.
        filled = self.supplements.prepared(self.base, None, self.gaps)
        with_fills, _ = lex.convert(filled, lex.core_versify)
        without, _ = lex.convert({"entries": self.base["entries"]}, lex.core_versify)
        def links(lexicon, key, blocks=()):
            entry = next(e for e in lexicon["entries"] if e["key"] == key)
            return [(a["text"], a["data"]) for a in entry["senses"][0]["definition"].get("annotations", [])
                    if a["type"] == "scripture" and not any(b["start"] <= a["start"] < b["end"] for b in blocks)]
        for key, blocks in filled["supplementCites"].items():
            self.assertEqual(links(with_fills, key, blocks), links(without, key), key)

    def test_a_fill_never_reaches_a_digital_citation(self):
        # The digital text's "Gn 1:1, 1:2", a fill put in before "1:2".
        template = self.base["entries"][0]
        key = template["key"]
        text = "אָב Gn 1:1, 1:2 go."
        first, second = text.index("Gn 1:1"), text.index("1:2")
        source = dict(template, text=text, breaks=[], addenda=[], strongsRunIn=[],
                      spans=[[0, 3, "hebrew"], [first, first + 6, "ref", {"start": "01001001", "end": "01001001"}],
                             [second, second + 3, "ref", {"start": "01001002", "end": "01001002"}]])
        def fill(words):
            return [{"id": f"{key}/1", "entry": key, "before": "Gn 1:1,", "after": " 1:2 go.", "text": [words],
                     "join": {"before": " ", "after": " "}, "reads": {}, "cites": []}]
        lex.convert(self.supplements.prepared({"entries": [source]}, None, fill("cf.")), lex.core_versify)
        # A book read from the fill ("Js", an abbreviation BDB lacks) would unlink 1:2.
        with self.assertRaisesRegex(lex.ConversionError, "reaches into a fill"):
            lex.convert(self.supplements.prepared({"entries": [source]}, None, fill("Js")), lex.core_versify)
        # A fill between a book and its citation: 1:2 still Genesis, but no
        # longer printed "Gn 1:2".
        text = "אָב Gn 1:1; Gn 1:2 go."
        second = text.index("1:2")
        split = dict(source, text=text, spans=[[0, 3, "hebrew"], [4, 10, "ref", {"start": "01001001", "end": "01001001"}],
                                               [second, second + 3, "ref", {"start": "01001002", "end": "01001002"}]])
        between = [{"id": f"{key}/1", "entry": key, "before": "Gn 1:1; Gn", "after": " 1:2 go.", "text": ["cf."],
                    "join": {"before": " ", "after": " "}, "reads": {}, "cites": []}]
        with self.assertRaisesRegex(lex.ConversionError, "changes the digital text's citation"):
            lex.convert(self.supplements.prepared({"entries": [split]}, None, between), lex.core_versify)
        # A book the fill mentions would move 1:2 to Exodus.
        with self.assertRaisesRegex(lex.ConversionError, "changes the digital text's citation"):
            lex.convert(self.supplements.prepared({"entries": [source]}, None, fill("Ex, cf.")), lex.core_versify)

    def test_a_range_placed_as_one_verse_stops_it(self):
        from unittest import mock
        place = lex.place_citations

        def as_one_verse(citations, versify):
            place(citations, versify)
            for citation in citations:
                if citation.kind == "printRef" and citation.last:
                    citation.ev = citation.sv
        with mock.patch.object(lex, "place_citations", as_one_verse):
            self.refused(self.gaps, "BDB-")

        def a_verse_on(citations, versify):
            place(citations, versify)
            first = next(c for c in citations if c.kind == "printRef" and c.sv is not None and not c.last)
            first.sv += 1
            first.ev += 1
        with mock.patch.object(lex, "place_citations", a_verse_on):
            self.refused(self.gaps, "BDB-")

    def test_a_witness_row_changed_stops_it(self):
        self.refused(self.changed("BDB-6337/1", cites=lambda rows: [dict(rows[0], verse=rows[0]["verse"] + 1)] + rows[1:]),
                     "BDB-6337/1")
        # The end chapter of a range is compared too.
        self.refused(self.changed("BDB-2315/1", cites=lambda rows: [
            dict(row, chapterEnd=2) if row["printed"] == "Gn 2⁴ᵇ—3²³" else row for row in rows]), "BDB-2315/1")
        self.refused(self.changed("BDB-4434/1", cites=lambda rows: rows[1:]), "BDB-4434/1")
        self.refused(self.changed("BDB-4434/1", cites=lambda rows: rows + [rows[0]]), "BDB-4434/1")
        # Unlinked, and only for the reason it names.
        self.refused(self.changed("BDB-4465/1", cites=lambda rows: [
            {k: v for k, v in row.items() if k not in ("unlinked", "note")} if row["printed"] == "1 Ch 31¹" else row
            for row in rows]), "BDB-4465/1")
        self.refused(self.changed("BDB-4465/1", cites=lambda rows: [
            dict(row, unlinked="no-such-verse", note="n") if i == 0 else row for i, row in enumerate(rows)]),
            "BDB-4465/1")

    def test_a_fill_changed_stops_it(self):
        def edit(old, new):
            def lines(text):
                joined = "\n".join(text)
                self.assertEqual(joined.count(old), 1, old)
                return joined.replace(old, new).split("\n")
            return lines
        # A book abbreviation deleted: the next citation takes the context's book.
        self.refused(self.changed("BDB-7230/1", text=edit("thou hast done this, Dt 1", "thou hast done this, 1")),
                     "BDB-7230")
        # …to a verse that exists there too: "Ju 2²⁰" read as Jos 2:20.
        self.refused(self.changed("BDB-7230/1", text=edit("Ju 2<sup>20</sup>", "2<sup>20</sup>")), "BDB-7230")
        # The range's em dash made a clause dash: two citations, not one range.
        self.refused(self.changed("BDB-2315/1", text=edit("2<sup>4b</sup>—3<sup>23</sup>", "2<sup>4b</sup>.—3<sup>23</sup>")),
                     "BDB-2315")
        # A fill's only citation unmarked: the entry is checked all the same.
        self.refused(self.changed("BDB-2675/1", text=edit("Is 1<sup>21</sup>", "Is 1:21")), "BDB-2675")
        # The context a bookless citation inherits changed (2 K bracketed off).
        self.refused(self.changed("BDB-7227/1", text=edit("2 K 13<sup>23</sup>;", "(2 K 13<sup>23</sup>);")), "BDB-7227")
        # A book named where the print names none, even the context's own.
        self.refused(self.changed("BDB-7227/1", text=edit("clause with מִן, 46<sup>34</sup>", "clause with מִן, Ex 46<sup>34</sup>")),
                     "BDB-7227")
        self.refused(self.changed("BDB-7227/1", text=edit("clause with מִן, 46<sup>34</sup>", "clause with מִן, 2 K 46<sup>34</sup>")),
                     "BDB-7227")
        # A number run on to a citation, the digital text's or the fill's own.
        self.refused(self.changed("BDB-8804/1", text=lambda text: ["1" + text[0]] + text[1:]), "BDB-8804")
        self.refused(self.changed("BDB-8804/1", text=edit("Ez 40<sup>4</sup>", "Ez 40<sup>4</sup>1")), "BDB-8804")
        # A fill running the digital text's citation on ("Ez 40:4" + "–5").
        self.refused(self.changed("BDB-8804/1", text=lambda text: ["–5" + text[0]] + text[1:]), "BDB-8804")
        # One fill's citation moved into another's: each fill answers for its own.
        self.refused(self.changed_both(), "BDB-7232")
        # The print's slip made a real chapter while its row stays unlinked.
        self.refused(self.changed("BDB-4465/1", text=edit("1 Ch 31<sup>1</sup>", "1 Ch 21<sup>1</sup>")), "BDB-4465")


if __name__ == "__main__":
    unittest.main()
