#!/usr/bin/env python3
"""The part of speech read from a BDB entry's printed head (scripts/bdb_aquifer_head.py)."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bdb_aquifer_head as head  # noqa: E402

HEBREW = re.compile(r"[֐-׿][֐-׿ֺ\s־]*[֐-׿֑-ׇ]|[֐-׿]")


def annotated(text, *bold):
    """The text's annotations: each Hebrew run, and each bold piece (given
    as the substring, its first occurrence after the one before)."""
    items = [{"type": "hebrew", "start": m.start(), "end": m.end(), "text": m.group()} for m in HEBREW.finditer(text)]
    at = 0
    for piece in bold:
        start = text.index(piece, at)
        items.append({"type": "emphasis", "start": start, "end": start + len(piece), "text": piece,
                      "data": {"style": "bold"}})
        at = start + len(piece)
    return items


def pos(text, *bold):
    return head.read(text, annotated(text, *bold)).part_of_speech


def reason(text, *bold):
    found = head.read(text, annotated(text, *bold))
    assert found.part_of_speech is None, found
    return found.reason


class NamesTests(unittest.TestCase):
    def test_common_marks(self):
        self.assertEqual(pos("† אָבַד vb. perish (MI)", "vb."), "verb")
        self.assertEqual(pos("† אֲגֻדָּה n.f. band (Mishn.)", "n.f."), "noun feminine")
        self.assertEqual(pos("אָב:1191 n.m. father (Ph.)", "n.m."), "noun masculine")
        self.assertEqual(pos("† [אֵב] n.[m.] freshness", "n.[m.]"), "noun [masculine]")
        self.assertEqual(pos("† I. אֲבִיאֵל n.pr.m. (my father)", "n.pr.m."), "proper name, masculine")
        self.assertEqual(pos("† אַבֵּל n.pr.loc. (meadow)", "n.pr.loc."), "proper name, place")
        self.assertEqual(pos("† אַרְוָדִי adj. gent. of Arvad", "adj. gent."), "adjective, gentilic")
        self.assertEqual(pos("† מוֺעֵצָה n.f. pl. counsels", "n.f. pl."), "noun feminine, plural")
        self.assertEqual(pos("† אַבְנַיִם n.[m.] du. a pair", "n.[m.] du."), "noun [masculine], dual")

    def test_classes_the_printed_list_leaves_out(self):
        self.assertEqual(pos("† בֵּין prep. between", "prep."), "preposition")
        self.assertEqual(pos("† אֲהָהּ interj. alas", "interj."), "interjection")
        self.assertEqual(pos("† אֲנִי pron. I", "pron."), "pronoun")
        found = head.read("† אֲגֻדָּה n.f. band", annotated("† אֲגֻדָּה n.f. band", "n.f."))
        self.assertEqual(found.unlisted, ["f."])

    def test_a_stem_after_vb_is_a_verb(self):
        self.assertEqual(pos("† [אָבַס] vb. Pi. fatten", "vb. Pi."), "verb")
        self.assertEqual(pos("† [אָבַס] vb. Qal fatten", "vb. Qal"), "verb")
        self.assertEqual(pos("†II. [עָצַב] vb.Pi. shape", "vb.Pi."), "verb")
        self.assertEqual(pos("† [אָבַס] vb. denom. Hiph. fatten", "vb. denom. Hiph."), "verb denominative")
        # a stem ends the mark, except before denom. in the same bold run
        # (BDB-4696 "vb. Pi. denom."), named as "vb. denom. Pi." is
        self.assertEqual(pos("† [אָבַס] vb. Pi. denom. fatten", "vb. Pi. denom."), "verb denominative")
        self.assertEqual(pos("† [אָבַס] vb.Hiph.denom fatten", "vb.Hiph.denom"), "verb denominative")
        # denom. read past a stem is that stem's alone if another stem heads a
        # section later without its own (BDB-8419); a remark in brackets is none
        self.assertEqual(reason("† [אָבַס] vb. Pi. denom. Hiph. fatten", "vb. Pi. denom. Hiph."),
                         "denom. may be one stem's: 'Hiph.' follows")
        self.assertEqual(reason("† אָב vb. Pi. denom. come;—Pf. x. Hiph. Pf. y", "vb. Pi. denom."),
                         "denom. may be one stem's: 'Hiph.' follows")
        self.assertEqual(pos("† קָרַן vb. Qal denom. send rays. Hiph.denom. display", "vb. Qal denom.", "Hiph.denom."),
                         "verb denominative")                                   # BDB-8743: each stem's
        self.assertEqual(pos("† אָב vb. Hithp. denom. enroll (NH oft. in Pi.)", "vb. Hithp. denom."), "verb denominative")
        # a stem opening a bold span of its own may head a section: not read past
        self.assertEqual(reason("† אָב vb. Pi. denom. of x", "vb.", "Pi. denom."), "the mark may go on: 'denom.'")
        self.assertEqual(reason("† אָב vb. only Pi. denomq. x", "vb."), "the mark may go on: 'denomq.'")
        self.assertEqual(reason("† אָב vb. Pi. denom. x;—Pₑ‘îl Pf. y", "vb. Pi. denom."),
                         "denom. may be one stem's: 'Pₑ‘îl' follows")              # a stem with subscripts
        self.assertEqual(reason("† אָב Vb. Pi. denom. cut", "Vb. Pi. denom."), "the mark may go on: 'denom.'")   # capital
        self.assertEqual(reason("† אָב vb. Pi. denom. x;—Hiph. denom.. y", "vb. Pi. denom."),
                         "denom. may be one stem's: 'Hiph.' follows")              # "denom.." is no denom.
        import unicodedata
        self.assertEqual(reason(unicodedata.normalize("NFD", "† אָב vb. Pi. denom. x;—Pₑ‘îl Pf. y"), "vb. Pi. denom."),
                         "denom. may be one stem's: " + repr(unicodedata.normalize("NFD", "Pₑ‘îl")) + " follows")
        self.assertEqual(reason("† אָב vb. Pi. denom. x (unclosed;—Hiph. Pf. y", "vb. Pi. denom."),
                         "denom. may be one stem's: 'Hiph.' follows")              # depth resets at ";—"
        import time
        text = "† אָב n.m.:Lv 2:14 coll." + " " * 20000 + "x"
        items = annotated(text, "n.m.", "coll.")
        items.append({"type": "scripture", "start": text.index("Lv"), "end": text.index("Lv") + 7, "text": "Lv 2:14",
                      "data": {"sv": 1}})
        started = time.perf_counter()
        head.read(text, items)
        self.assertLess(time.perf_counter() - started, 1.0)                    # the hedge check backtracks not
        self.assertEqual(reason("† אָב vb. Pi. denom. Pi. denom. x", "vb. Pi. denom. Pi. denom."),
                         "the mark may go on: 'denom.'")                        # one stem is read past, no more
        self.assertEqual(reason("† [אָבַס] vb. Pi. denom. fatten", "vb."), "the mark may go on: 'denom.'")   # roman
        self.assertEqual(reason("† אָב n.f. Pi. coll. x", "n.f. Pi. coll."), "the mark may go on: 'coll.'")   # only denom.
        self.assertEqual(reason("† אָב vb. Pi. Hiph. denom. x", "vb. Pi. Hiph. denom."), "the mark may go on: 'denom.'")
        self.assertEqual(reason("† אָב vb. Pi. pl. x", "vb. Pi. pl."), "the mark may go on: 'pl.'")   # only before denom.
        self.assertEqual(reason("† אָב n.m. Pi. denom. x", "n.m. Pi. denom."), "the mark may go on: 'denom.'")   # a stem only after vb.
        self.assertEqual(reason("† אָב vb. see denom. x", "vb. see denom."), "the bold goes on: 'see denom.'")
        # a period apart after the stem, or denom. misspelt, would leave "verb" partial
        self.assertEqual(reason("† אָב vb. Pi.. denom. x", "vb. Pi.. denom."), "a period apart: 'Pi..'")
        self.assertEqual(reason("† אָב vb. Pi . denom. x", "vb. Pi . denom."), "a period apart: 'Pi .'")
        self.assertEqual(reason("† אָב vb.Pidenom x", "vb.Pidenom"), "not in the table: 'Pidenom'")
        self.assertEqual(reason("† אָב vb. Pi. denomq. x", "vb. Pi. denomq."), "the mark may go on: 'denomq.'")
        self.assertEqual(reason("† אָב vb. Pi. denomq. x", "vb."), "the mark may go on: 'denomq.'")
        # dispositioned: an etymology remark is not the mark (BDB-3388 "vb. Kt, [חצר] Qr, denominat. from")
        self.assertEqual(pos("† [חצצר] vb. Kt, [חצר] Qr, denominat. from חצצרה = sound", "vb."), "verb")

    def test_an_attribute_resuming_the_mark_in_bold(self):
        """After only the mark's superscript citation, a count or a space, a
        bold span of its own opening on an attribute is the mark's
        ("n.m.:Lv 2:14 coll.", BDB-5; "n. [m.] pl.", BDB-8796)."""
        def read(text, *bold, cite=None):
            items = annotated(text, *bold)
            if cite:
                at = text.index(cite)
                items.append({"type": "scripture", "start": at, "end": at + len(cite), "text": cite, "data": {"sv": 1}})
            return head.read(text, items)

        def why(text, *bold, cite=None):
            found = read(text, *bold, cite=cite)
            self.assertIsNone(found.part_of_speech, found)                    # refused, not named with a reason
            return found.reason
        found = read("† אָב n.m.:Lv 2:14 coll. 1. fresh", "n.m.", "coll.", cite="Lv 2:14")
        self.assertEqual((found.part_of_speech, found.mark), ("noun masculine, collective", "n.m. coll."))
        self.assertEqual(pos("† אָב n. [m.] pl. bands", "n.", "pl."), "noun [masculine], plural")
        self.assertEqual(pos("† אָב n.f. pl. work", "n.f.", "pl."), "noun feminine, plural")
        self.assertEqual(pos("† אָב n.m. coll. reeds, rushes", "n.m.", "coll. reeds, rushes"), "noun masculine, collective")
        # roman, hedged, or anything but a space, citation or count between: refused as before
        for text, bold in (("† אָב n.m. coll. x", ("n.m.",)), ("† אָב n.m. prob. coll. x", ("n.m.", "coll.")),
                           ("† אָב n.m., coll. x", ("n.m.", "coll.")), ("† אָב n.m. (x) coll. x", ("n.m.", "coll.")),
                           ("† אָב n.m. x coll. y", ("n.m.", "coll.")), ("† אָב n.m. m. y", ("n.m.", "m."))):
            self.assertIsNone(pos(text, *bold), text)
        # only an attribute resumes, and only as a bold span of its own
        self.assertIsNone(read("† אָב n.:Lv 2:14 m. reeds", "n.", "m.", cite="Lv 2:14").part_of_speech)
        self.assertIsNone(read("† אָב n.m.:Lv 2:14 coll. reeds", "n.m.", "Lv 2:14 coll.", cite="Lv 2:14").part_of_speech)
        # a Hebrew form after it is the attribute's form; a hedge qualifies it; a
        # period missing inside the mark it joins
        self.assertEqual(why("† אֵם n.f.:Gn 3:20 pl. אִמּוֹת mother", "n.f.", "pl.", cite="Gn 3:20"),
                         "a form follows the attribute: 'pl.'")
        self.assertEqual(why("† אָב n.m.:Lv 2:14 coll. (prob.) reeds", "n.m.", "coll.", cite="Lv 2:14"),
                         "the attribute is qualified: '(prob.'")
        self.assertEqual(why("† אָב n.m:Lv 2:14 coll. reeds", "n.m", "coll.", cite="Lv 2:14"),
                         "a period missing inside the mark")
        self.assertEqual(reason("† אָב n. [m] pl. bands", "n.", "pl."), "a period missing inside the mark")
        # more after it: a period apart, a form's abbreviation, a hedge in capitals
        self.assertEqual(why("† אָב n.m.:Lv 2:14 pl . f. x", "n.m.", "pl", cite="Lv 2:14"), "a period apart")
        self.assertEqual(why("† אָב n.f.:Lv 2:14 pl. sf. אַחְוֺתַי x", "n.f.", "pl.", cite="Lv 2:14"),
                         "a form may follow the attribute: 'sf.'")
        self.assertEqual(why("† אָב n.m.:Lv 2:14 coll. (Prob.) x", "n.m.", "coll.", cite="Lv 2:14"),
                         "the attribute is qualified: '(Prob.'")
        # after a citation running on into another
        text = "† אָב n.m.:Lv 2:14, 2:15 coll. reeds"
        items = annotated(text, "n.m.", "coll.")
        for cited in ("Lv 2:14", "2:15"):
            at = text.index(cited)
            items.append({"type": "scripture", "start": at, "end": at + len(cited), "text": cited, "data": {"sv": 1}})
        self.assertEqual(head.read(text, items).part_of_speech, "noun masculine, collective")
        # a qualifying note in the clause after it; an acute before its form
        self.assertEqual(why("† אָב n.m.:Lv 2:14 coll. (also pl.) reeds", "n.m.", "coll.", cite="Lv 2:14"),
                         "the attribute is qualified: '(also pl.)'")
        self.assertEqual(why("† אָב n.m.:Lv 2:14 coll. (Lag.) (prob.) reeds", "n.m.", "coll.", cite="Lv 2:14"),
                         "the attribute is qualified: '(prob.)'")
        self.assertEqual(why("† אֵם n.f.:Gn 3:20 pl. ´אִמּוֹת mother", "n.f.", "pl.", cite="Gn 3:20"),
                         "a form follows the attribute: 'pl.'")
        self.assertEqual(read("† אָב n.m.:Zc 10:2 pl. (= pl. majest. NöZMG xlii) idols", "n.m.", "pl.",
                              cite="Zc 10:2").part_of_speech, "noun masculine, plural")   # BDB-10659: a note, no hedge
        # after a count
        self.assertEqual(pos("† אָב n.m.:49 pl. shades", "n.m.", "pl."), "noun masculine, plural")
        # the resumed mark ends as any mark does
        self.assertEqual(reason("† אָב n.m. coll. et f. y", "n.m.", "coll."), "the mark may go on: 'et'")
        self.assertEqual(why("† אָב n.m.:Lv 2:14 coll. pl. y", "n.m.", "coll. pl.", cite="Lv 2:14"),
                         "a form may follow the attribute: 'pl.'")              # one attribute resumes, no more

    def test_kinds_joined(self):
        self.assertEqual(pos("† עֵילָם n. pr. gent. et terr. Elam", "n. pr. gent. et terr."),
                         "proper name, people / territory")
        self.assertEqual(pos("† הֵם pron. pl. m. & f. they", "pron. pl. m. & f."),
                         "pronoun, masculine / feminine, plural")               # one separator for every join word

    def test_prefixes_go_before_the_class(self):
        self.assertEqual(pos("† אֵיפֹה interrog. part. where", "interrog. part."), "interrogative particle")
        self.assertEqual(pos("† אֵיפֹה adv. interrog. where", "adv. interrog."), "interrogative adverb")

    def test_bracketed_gender_after_the_bold(self):
        self.assertEqual(pos("† מִשְׁמָע n. [m.] hearing", "n."), "noun [masculine]")
        # a roman token after the bold may be the mark's, its bold lost: none
        self.assertEqual(reason("† מִשְׁמָע n. f hearing", "n."), "the mark may go on: 'f'")

    def test_the_last_token_may_lack_its_period(self):
        self.assertEqual(pos("† אֲגָג n.pr.m (violent)", "n.pr.m"), "proper name, masculine")
        self.assertEqual(pos("† אַבִּירִי adj.gent (of)", "adj.gent"), "adjective, gentilic")
        self.assertEqual(reason("† כֶּשֶב n[m.] lamb", "n[m.]"), "a period missing inside the mark")

    def test_the_mark_ends_at_a_word_label_or_id(self):
        self.assertEqual(pos("† גְּדֻלָּה n.f. greatness—", "n.f. greatness"), "noun feminine")
        self.assertEqual(pos("† אֲבִיָּה n.pr.m. a. son", "n.pr.m. a."), "proper name, masculine")
        self.assertEqual(pos("† מִפְלַגָּה n.f. id.; pl.", "n.f. id."), "noun feminine")
        found = head.read("† גְּדֻלָּה n.f. greatness—", annotated("† גְּדֻלָּה n.f. greatness—", "n.f. greatness"))
        self.assertEqual((found.mark, found.tokens), ("n.f.", ["n.", "f."]))


class ReviewCasesTests(unittest.TestCase):
    """Shapes the corpus prints (Codex review, round 1)."""
    def test_a_fused_unknown_token_gives_none(self):
        self.assertEqual(reason("† נִבְשָׁן n.p.r.loc. in Judah", "n.p.r.loc."), "not in the table: 'p.'")
        # a plain word so joined is the gloss, its space lost
        self.assertEqual(pos("רָאָה:1315 vb.see (NH id.)", "vb.see"), "verb")
        # a letter fused on is part of the abbreviation, not a sense label (which stands apart)
        self.assertEqual(reason("† אָב n.b. x", "n.b."), "not in the table: 'b.'")
        self.assertEqual(pos("† אָב n. b. x", "n."), "noun")

    def test_a_period_apart_gives_none(self):
        self.assertEqual(reason("† עָמְרִי n .pr. m. king", "n .pr. m."), "a period apart")
        self.assertEqual(reason("† אֲחִירָע n.pr .m. prince", "n.pr .m."), "a period apart")

    def test_headword_signs_inside_brackets(self):
        self.assertEqual(pos("† 1. [אֲבֵדָה] n.f. a lost thing", "n.f."), "noun feminine")
        self.assertEqual(pos("† [אֲבָקָה or אַבְקָה] n.f. dust", "n.f."), "noun feminine")
        self.assertEqual(pos("† [אֲבֵדָה?] n.f. a lost thing", "n.f."), "noun feminine")
        self.assertEqual(pos("[† אַמָּה] n.f. cubit", "n.f."), "noun feminine")

    def test_accented_stems(self):
        self.assertEqual(pos("† [עָלַל] vb. denom. Pō‘. glean", "vb. denom. Pō‘."), "verb denominative")
        self.assertEqual(pos("†II. [עָנַן] vb. Pō‘. practise", "vb. Pō‘."), "verb")

    def test_pr_alone_is_a_pronoun(self):
        self.assertEqual(reason("† אֲנָה pr. 1 S. I", "pr."), "the mark may go on: '1 S.'")
        self.assertEqual(pos("† דָּא demonstr. pr. f. this", "demonstr. pr. f."), "demonstrative pronoun, feminine")
        self.assertEqual(pos("† אֲגָג n.pr.m. king", "n.pr.m."), "proper name, masculine")

    def test_a_bare_bracketed_gender_last(self):
        self.assertEqual(pos("† [מוֺרָשׁ] n.[m] a possession", "n.[m]"), "noun [masculine]")
        self.assertEqual(reason("† [מוֺרָשׁ] n.[m] pl. possessions", "n.[m] pl."), "a period missing inside the mark")

    def test_the_article_starts_a_gloss(self):
        self.assertEqual(pos("† גָּזִית n.f. a cutting, hewing", "n.f. a cutting, hewing"), "noun feminine")

    def test_capitals_read_as_small(self):
        self.assertEqual(pos("† אֲלוּ Interj. lo !", "Interj."), "interjection")
        self.assertEqual(pos("† [שָׁבַת] vb. Denom. keep", "vb. Denom."), "verb denominative")

    def test_a_token_across_the_bold_edge_refuses(self):
        # its period roman: "weeping." can't be told from "Pers." (round 3)
        self.assertEqual(reason("† בָּכוּת n.f. weeping. Only in", "n.f. weeping"), "a token runs past the bold: 'weeping.'")
        self.assertEqual(reason("† חָם n.pr. Pers. m. gloss", "n.pr. Pers"), "a token runs past the bold: 'Pers.'")

    def test_the_rest_of_the_bold_run(self):
        """E2: nothing, a plain gloss, a label, stem or id. first, or a
        superscript citation; anything else may hide more mark."""
        self.assertEqual(reason("† אָב n.pr.m.(loc.) a son", "n.pr.m.(loc.)"), "the bold goes on: '(loc.)'")
        self.assertEqual(reason("† אֲנַחְנוּ pron. 1 pl. we", "pron. 1 pl."), "the bold goes on: '1 pl.'")
        self.assertEqual(pos("† אָב n.f. greatness, size; x", "n.f. greatness, size;"), "noun feminine")
        self.assertEqual(pos("† אָב n.f. 1. a band", "n.f. 1. a band"), "noun feminine")
        self.assertEqual(pos("† אָב n.f. id.; pl. x", "n.f. id.;"), "noun feminine")
        self.assertEqual(pos("† אָב vb., Hiph. lead", "vb., Hiph."), "verb")
        self.assertEqual(reason("† אָב n.f. make cakes. x", "n.f. make cakes."), "the bold goes on: 'make cakes.'")
        text = "† אָב n.m.:Jb 4:11 lion"
        items = annotated(text, "n.m.:Jb 4:11")
        at = text.index("Jb")
        items.append({"type": "scripture", "start": at, "end": at + 7, "text": "Jb 4:11", "data": {"sv": 18004011}})
        self.assertEqual(head.read(text, items).part_of_speech, "noun masculine")

    def test_rule_g_more_mark_in_bold_after_it(self):
        text = "† אָבִיב n.m.:Lv 2:14 cf. coll. (Lag) 1. ears"
        items = annotated(text, "n.m.", "coll.", "1.")
        at = text.index("Lv")
        items.append({"type": "scripture", "start": at, "end": at + 7, "text": "Lv 2:14", "data": {"sv": 3002014}})
        self.assertEqual(head.read(text, items).reason, "the mark goes on in bold: 'coll.'")
        # roman, after the citation alone: E3 reads past the citation
        text = "† אָבִיב n.m.:Lv 2:14 coll. (Lag) 1. ears"
        items = annotated(text, "n.m.", "1.")
        at = text.index("Lv")
        items.append({"type": "scripture", "start": at, "end": at + 7, "text": "Lv 2:14", "data": {"sv": 3002014}})
        self.assertEqual(head.read(text, items).reason, "the mark may go on: 'coll.'")
        self.assertEqual(reason("† עֶדֶן n.pr. (? urb. Et) terr. conquered", "n.pr.", "urb. Et", "terr."),
                         "the mark may go on: '(? urb. Et) terr.'")
        self.assertEqual(reason("† עֶדֶן n.pr. district, urb. terr. conquered", "n.pr.", "terr."),
                         "the mark goes on in bold: 'terr.'")
        # a later bold class is a usage note, not the mark's: the name stands
        self.assertEqual(pos("† אָב subst. space, as prep. between", "subst. space,", "prep."), "substantive")
        # rule G stops at a label
        self.assertEqual(pos("† אָב n.m. father (x) 1. y coll.", "n.m. father", "1.", "coll."), "noun masculine")
        self.assertEqual(reason("† אָב n.m. father (x) y coll.", "n.m. father", "coll."), "the mark goes on in bold: 'coll.'")

    def test_review_round_4(self):
        text = "† רַחֲמִים n.m.:2 S 24:14 abs. pl. intens. compassion"
        items = annotated(text, "n.m.", "abs. pl. intens. compassion")
        at = text.index("2 S")
        items.append({"type": "scripture", "start": at, "end": at + 7, "text": "2 S 24:14", "data": {"sv": 10024014}})
        self.assertEqual(head.read(text, items).reason, "the mark goes on in bold: 'pl.'")
        self.assertEqual(reason("† אָב n.prm (x)", "n.prm"), "not in the table: 'prm'")
        self.assertEqual(reason("† אָב n. prm (x)", "n. prm"), "not in the table: 'prm'")
        self.assertEqual(pos("רָאָה:1315 vb.see (NH id.)", "vb.see"), "verb")
        self.assertEqual(reason("† אֲנַחְנוּ pron. 1 pl. we", "pron."), "the mark may go on: '1 pl'")
        self.assertEqual(reason("† חָם n.pr. Pers. m. and loc.", "n.pr.", "m."), "the mark goes on in bold: 'm.'")
        self.assertEqual(reason("† זָקָן n.m.:2 S 10:5 and f.:Is 15:2 chin", "n.m.", "f."), "the mark goes on in bold: 'f.'")
        self.assertEqual(pos("† אוֺר n.m.:Gn 1:3 (f.:Jb 36:32) light", "n.m.", "f."), "noun masculine")
        self.assertEqual(pos("† אֶרֶז n.m. cedar;—f. Ez 17:22", "n.m.", "f."), "noun masculine")
        self.assertEqual(pos("† אוּזָל n.pr.m. son = n.pr.loc. (x)", "n.pr.m.", "n.pr.loc."), "proper name, masculine")
        self.assertEqual(pos("† עָנֵר n.pr. 1. appar. m. ally", "n.pr. 1.", "m."), "proper name")
        self.assertEqual(reason("† גֹּבַי n.m. cf. v. 2 coll. locusts", "n.m.", "coll."), "the mark goes on in bold: 'coll.'")
        self.assertEqual(pos("† תְּהוֺם n.f. + 7 t. et m. deep", "n.f.", "et m."), "noun feminine / masculine")   # read whole

    def test_review_round_5(self):
        text = "† אֲבַדּוֺן n.f.:? Pr 27:20 abstr. nearly"
        items = annotated(text, "n.f.")
        at = text.index("Pr")
        items.append({"type": "scripture", "start": at, "end": at + 8, "text": "Pr 27:20", "data": {"sv": 20027020}})
        self.assertEqual(head.read(text, items).reason, "the mark may go on: 'abstr.'")
        self.assertEqual(reason("† מָן pron. (poet.), indeclinable. 1.", "pron.", "1."),
                         "the mark may go on: '(poet.), indeclinable.'")
        text = "† רַחֲמִים n.m.:2 S 24:14 abs., pl. intens. compassion"
        items = annotated(text, "n.m.", "abs., pl. intens. compassion")
        at = text.index("2 S")
        items.append({"type": "scripture", "start": at, "end": at + 9, "text": "2 S 24:14", "data": {"sv": 10024014}})
        self.assertEqual(head.read(text, items).reason, "the mark goes on in bold: 'pl.'")
        self.assertEqual(reason("אֲנַחְנוּ pron. 1. pl. we", "pron. 1. pl."), "the bold goes on: '1. pl.'")
        self.assertEqual(reason("אֲנַחְנוּ pron. 1. pl. we", "pron."), "the mark may go on: '1. pl'")
        self.assertEqual(reason("† אָב n.pr. (Loc.) a district", "n.pr.", "Loc."), "the mark may go on: '(Loc.)'")
        self.assertEqual(pos("† אֶשְׁכֹּל n.pr. 1. m. an Amorite", "n.pr.", "1."), "proper name")
        self.assertEqual(reason("† דָּא n. demonstr. pr. f. this", "n. demonstr. pr. f."), "pr. not right after n.")

    def test_review_round_6(self):
        self.assertEqual(reason("† אָב n.f. prob. coll., cstr. x", "n.f."), "the mark may go on: 'coll.'")
        self.assertEqual(reason("† אָב n.[m.] appar. pl. meaning", "n.[m.]"), "the mark may go on: 'pl.'")
        self.assertEqual(pos("† אָב adj. prob. dry", "adj."), "adjective")
        self.assertEqual(reason("† אֲנָה pr. 1 S. I", "pr."), "the mark may go on: '1 S.'")
        self.assertEqual(reason("† אָב n.f. (coll., pl.) heaps", "n.f.", "coll.", "pl."),
                         "the mark may go on: '(coll., pl.)'")
        text = "† אָב n.m.:Lv 2:14, 2:15 coll. ears"
        items = annotated(text, "n.m.")
        for cited, sv in (("Lv 2:14", 3002014), ("2:15", 3002015)):
            at = text.index(cited)
            items.append({"type": "scripture", "start": at, "end": at + len(cited), "text": cited, "data": {"sv": sv}})
        self.assertEqual(head.read(text, items).reason, "the mark may go on: 'coll.'")
        self.assertEqual(reason("† אָב n. prm a son", "n."), "the mark may go on: 'prm'")
        self.assertEqual(pos("† מְצוֺדָה n.f. net;—x", "n.f."), "noun feminine")   # not "n" + "et"

    def test_review_round_7(self):
        text = "† גִּלְעָד n.pr.loc.:49 et m.:14 Gilead"
        self.assertEqual(reason(text, "n.pr.loc."), "the mark may go on: 'et'")
        self.assertEqual(reason("† פַּתְרֻסִים adj. gent. Pl. of foregoing", "adj. gent."), "the mark may go on: 'Pl.'")
        self.assertEqual(reason("† אָב n.f., (coll., pl.) heaps", "n.f.", "coll.", "pl."),
                         "the mark may go on: ', (coll., pl.)'")
        text = "† רַחֲמִים n.m.:2 S 24:14 abs.. pl. intens. compassion"
        items = annotated(text, "n.m.", "abs.. pl. intens. compassion")
        at = text.index("2 S")
        items.append({"type": "scripture", "start": at, "end": at + 9, "text": "2 S 24:14", "data": {"sv": 10024014}})
        self.assertEqual(head.read(text, items).reason, "the mark goes on in bold: 'pl.'")

    def test_review_round_8(self):
        self.assertEqual(reason("† אָסִיר n.[m.] mostly coll. prisoners", "n.[m.]"), "the mark may go on: 'coll.'")
        self.assertEqual(reason("† אָב n.m. usually coll. x", "n.m."), "the mark may go on: 'coll.'")
        self.assertEqual(reason("† אֲנַחְנוּ pron. (1 pl.) we", "pron.", "pl."), "the mark may go on: '(1 pl.)'")
        self.assertEqual(reason("† דִּמְעָה n.f.; coll. tears", "n.f."), "the mark may go on: 'coll.'")
        self.assertEqual(pos("† אָב n.f.;—cstr. x", "n.f."), "noun feminine")

    def test_review_round_9(self):
        self.assertEqual(reason("† סוּף n. p.r.loc. (si vera l.)", "n. p.r.loc."), "not in the table: 'p.'")
        text = "† תְּהוֺם n.f.:Gn 7:11 + 7 t. et m.:Jb 28:14 deep"
        items = annotated(text, "n.f.")
        for cited, sv in (("Gn 7:11", 1007011), ("Jb 28:14", 18028014)):
            at = text.index(cited)
            items.append({"type": "scripture", "start": at, "end": at + len(cited), "text": cited, "data": {"sv": sv}})
        self.assertEqual(head.read(text, items).reason, "the mark may go on: 'et'")
        self.assertEqual(census(text, items, text.index(":Gn")), ["m."])   # "et" is one of its skip words

    def test_a_note_between_headword_and_mark(self):
        """Variant spellings, citations, counts and grammar references may
        stand before the mark; a qualifier, cross-reference, "in"/"as", a
        table token or the body may not."""
        self.assertEqual(pos("† אַבְדָן, & אָבְדַן (cstr.) n.[m.] destruction", "n.[m.]"), "noun [masculine]")
        self.assertEqual(pos("† לְחֵם (K§ 54, 3. 7) n.m. feast", "n.m."), "noun masculine")
        text = "† כּוֺרֶשׁ and (Ezr 1:1) כֹּרֶשׁ n.pr.m. Cyrus"                  # the citation annotated, as converted
        items = annotated(text, "n.pr.m.") + [{"type": "scripture", "start": text.index("Ezr"),
                                               "end": text.index("Ezr") + 7, "text": "Ezr 1:1", "data": {"sv": 15001001}}]
        self.assertEqual(head.read(text, items).part_of_speech, "proper name, masculine")
        self.assertEqual(head.read(text, items[:-1]).reason, "not after the headword")   # a bare book name is no reference
        self.assertEqual(pos("† [עָמֹק, LagBN 28] vb. be deep", "vb."), "verb")
        self.assertEqual(reason("† זִר appar. n.pr. of a city", "n.pr."), "not after the headword")
        self.assertEqual(reason("† קִיר in n.pr.loc. of cities", "n.pr.loc."), "not after the headword")
        self.assertEqual(reason("† אָב v. אבה n.m. father", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב = אבה n.m. father", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב pl. אבות n.m. father", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב;—cstr. אבי n.m. x", "n.m."), "not after the headword")
        self.assertEqual(reason("adj. great;— n.m. x", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב " + "word " * 40 + "n.m. x", "n.m."), "not after the headword")
        self.assertEqual(reason("only once n.m. x", "n.m."), "not after the headword")   # no headword first
        # review: prose, qualifiers in any case, labels, a long Hebrew span, each guard alone
        self.assertEqual(reason("גַּת wine-press. גַּת n.pr. גִּתִּי adj.gent.", "n.pr."), "not after the headword")
        self.assertEqual(reason("† בֵּית possibly n.pr.loc. x", "n.pr.loc."), "not after the headword")
        self.assertEqual(reason("† בֵּית Perh. n.pr.loc. x", "n.pr.loc."), "not after the headword")
        self.assertEqual(reason("† אָב (F.) n. father", "n."), "not after the headword")
        self.assertEqual(reason("† אָב origin. (a) father (b) אמה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב Cf. אמה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (" + "א" * 300 + ") n.m. x", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב—x n.m. y", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב; x n.m. y", "n.m."), "not after the headword")
        # each guard alone, inside a parenthesis or between Hebrew words
        self.assertEqual(reason("† אָב (perh. a place) n.pr.loc. x", "n.pr.loc."), "not after the headword")
        self.assertEqual(reason("† אָב (x—y) n.m. z", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב (x; y) n.m. z", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב 1. אמה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (a) אמה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(pos("† אָב (x y) n.m. z", "n.m."), "noun masculine")       # the control
        # review round 2 of the note rule
        self.assertEqual(reason("† יְהוֺשׁוּעַ n.pr.m. (& loc., v. 9 infr.) Joshua", "n.pr.m."),
                         "the mark may go on: '(& loc., v. 9 infr.)'")
        self.assertEqual(reason("† יְרוּאֵל (founded of Ēl n.pr.loc. x", "n.pr.loc."), "not after the headword")
        self.assertEqual(reason("† אָב (x i.e. y) n.m. z", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב (feminine) n. parent", "n."), "not after the headword")
        self.assertEqual(reason("† אָב “אִמָּה” n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב α. אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (1) אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (F. x) n. father", "n."), "not after the headword")        # capitals folded
        self.assertEqual(reason("† אָב (as אִמָּה) n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (in אִמָּה) n.f. mother", "n.f."), "not after the headword")
        # review round 3: the note is an allowlist of characters and words
        self.assertEqual(reason("† [אָב] [another word אִמָּה n.f.] mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (n.f.) n.m. father", "n.m."), "not after the headword")
        self.assertEqual(reason("† אָב (feminine.) n. parent", "n."), "not after the headword")
        self.assertEqual(reason("† אָב 'אִמָּה' n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב μήτηρ n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב,α. אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† מִכְלָה (incorrect for מכלא) n.[m.] x", "n.[m.]"), "not after the headword")
        self.assertEqual(pos("† [זַמָּר K§ 59 d)] n.m. singer", "n.m."), "noun masculine")
        self.assertEqual(pos("† חַרְחֲיָה (van d. H חרהיה), n.pr.m. x", "n.pr.m."), "proper name, masculine")
        self.assertEqual(reason("† יְהוֺשׁוּעַ n.pr.m. (& loc., v. 9 infr. under the next entry) J", "n.pr.m."),
                         "the mark may go on: '(& loc., v. 9 infr. under the next entry)'")
        text = "† גֹּב 2 S 21:18, גּוֺב v:19 n.pr.loc. x"
        items = annotated(text, "n.pr.loc.")
        for cited, sv in (("2 S 21:18", 10021018), ("v:19", 10021019)):
            at = text.index(cited)
            items.append({"type": "scripture", "start": at, "end": at + len(cited), "text": cited, "data": {"sv": sv}})
        self.assertEqual(head.read(text, items).part_of_speech, "proper name, place")   # citations are masked
        self.assertEqual(head.read(text, items[:-2]).reason, "not after the headword")  # unmasked, "S" is prose
        # bite round: each guard where only it refuses
        self.assertEqual(reason("† אָב (K§ 54 n.m. father", "n.m."), "not after the headword")   # a note left open
        self.assertEqual(reason("† אָב,1. אִמָּה n.f. mother", "n.f."), "not after the headword")  # a label after ","
        self.assertEqual(pos("† אָב (K§ 54) n.m. father", "n.m."), "noun masculine")             # the control

    def test_a_long_parenthesis_after_the_mark_reads_in_linear_time(self):
        """A parenthesis of long words ending on a sign must not backtrack:
        BDB-17 "(craft made of reeds, light & swift, Heliod.:Aethiop. X, 460)"
        once hung the converter."""
        import time
        text = "† אָב n.m. (" + "craftmadeofreedslightandswift " * 3 + "Heliod.:Aethiop) loc. x"
        started = time.perf_counter()
        found = head.read(text, annotated(text, "n.m."))
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertEqual(found.reason, "the mark may go on: '(" + "craftmadeofreedslightandswift " * 3
                         + "Heliod.:Aethiop) loc.'")                  # the parenthesis was read, then passed

    def test_a_long_bold_run_reads_in_linear_time(self):
        """E2's plain-gloss check must not split a run of separators two
        ways (review round 4: 16,000 spaces took 1.3 s)."""
        import time
        text = "† אָב (K§ 54) n.m." + " " * 20000 + "!"
        items = annotated(text)
        items.append({"type": "emphasis", "start": text.index("n.m."), "end": len(text), "text": text[text.index("n.m."):],
                      "data": {"style": "bold"}})
        started = time.perf_counter()
        found = head.read(text, items)
        self.assertLess(time.perf_counter() - started, 0.5)
        self.assertEqual(found.reason, "the bold goes on: '!'")              # the run was read to its end

    def test_note_review_round_4(self):
        # a query on the headword doubts its form, not its mark (as "H?" without a note)
        self.assertEqual(pos("† הִי (?) n.[m.] lamentation", "n.[m.]"), "noun [masculine]")
        self.assertEqual(pos("† [סְמָדֵר ?], also סְמָדַר n.m. blossom", "n.m."), "noun masculine")
        self.assertEqual(reason("† אָב (K§ 54 ?) n.m. father", "n.m."), "not after the headword")
        # the print's own abbreviations for doubt, comparison, gender and number refuse
        for note in ("(dub.)", "(fs.)", "(cf. אִמָּה)", "(v. אִמָּה)", "(cp. אִמָּה)", "(pl. אָבוֺת)", "(var. אִמָּה)"):
            self.assertEqual(reason("† אָב " + note + " n.m. father", "n.m."), "not after the headword", note)
        # a roman sense label
        self.assertEqual(reason("† אָב, (I) אִמָּה n.f. mother. (2) father.", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב, II. אִמָּה n.f. mother", "n.f."), "not after the headword")
        # a sign closing another's bracket
        self.assertEqual(reason("† אָב (K§ אִמָּה] n.f. mother)", "n.f."), "not after the headword")
        self.assertEqual(reason("† [אָב (K§ אִמָּה] x) n.f. mother", "n.f."), "not after the headword")   # crossed
        # a subsection's ")" is not a bracket's
        self.assertEqual(pos("† [מַעֲבַד K§ 60, 3) b)] n.[m.] work", "n.[m.]"), "noun [masculine]")
        self.assertEqual(pos("† הֲלָךְ (K§ 57 a)) n.[m.] toll", "n.[m.]"), "noun [masculine]")
        self.assertEqual(pos("† אֲדָר (K§ 57 a) n.m. month", "n.m."), "noun masculine")
        self.assertEqual(reason("† אָב (K§ 57 a) b) n.m. father", "n.m."), "not after the headword")
        # "so" after the mark gives it as others' reading
        self.assertEqual(reason("‡ † טַרְפְּלָיֵא n.pr.gent. so most, Ezr 4:9", "n.pr.gent."),
                         "the mark is attributed: 'so'")

    def test_the_reader_needs_no_source_file(self):
        """A converter given another abbreviation list, or none, must still
        read heads, notes included: the module copied without sources/
        reads a head with a note and a citation-free bracket."""
        import subprocess
        import tempfile
        text = "† לְחֵם (K§ 54, 3. 7) n.m. feast"
        items = annotated(text, "n.m.")
        with tempfile.TemporaryDirectory() as folder:
            for name in ("bdb_aquifer_head.py", "bdb_aquifer_outline.py"):
                (Path(folder) / name).write_text((ROOT / "scripts" / name).read_text(encoding="utf-8"), encoding="utf-8")
            run = subprocess.run([sys.executable, "-B", "-c", "import json, sys, bdb_aquifer_head as h; "
                                  "text, items = json.load(sys.stdin); print(h.read(text, items).part_of_speech)"],
                                 cwd=folder, input=json.dumps([text, items]), capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout.strip()), (0, "noun masculine"), run.stderr)

    def test_note_review_round_5(self):
        # the print's list also names derivation and doubt: only the grammars the notes cite pass
        self.assertEqual(reason("† [אָב fr. אִמָּה n.f.] mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (qy.) n.m. father", "n.m."), "not after the headword")
        for cited in ("(LagBN 28)", "(Ol.:412)", "(Sta§ 300)", "(FrMM 256)", "(BaNB 12)", "(D138)", "[I. אִמָּה]"):
            self.assertEqual(pos("† אָב " + cited + " n.m. father", "n.m."), "noun masculine", cited)
        # a later sense or a quoted word
        self.assertEqual(reason("† אָב 1) אִמָּה n.f. mother", "n.f."), "not after the headword")   # no "§" before
        self.assertEqual(reason("† אָב, ( I ) אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† [אָב ‘ אִמָּה ’ n.f.] mother", "n.f."), "not after the headword")
        # an alternative kind after the mark
        self.assertEqual(reason("† אָב (K§ 54) n.pr.m. (or loc., v. 9 infr.) x", "n.pr.m."),
                         "the mark may go on: '(or loc., v. 9 infr.)'")
        self.assertEqual(reason("† אָב n.pr.m. (vel loc.) x", "n.pr.m."), "the mark may go on: '(vel loc.)'")
        # dispositioned: "(si vera l.)" doubts the reading, as "H (?)" does, not the mark
        self.assertEqual(pos("† כַּנָּה n.f. (si vera l.) support", "n.f."), "noun feminine")

    def test_note_review_round_6(self):
        # an attribution in the parenthesis after the mark (BDB-6558); an attestation is not one
        self.assertEqual(reason("† III. [סָכַן] vb. (so most) be poor", "vb."), "the mark is attributed: 'so'")
        self.assertEqual(pos("† מִיכָא n.pr.m. (so in Palm., VogNo. 36a). 1. son", "n.pr.m."), "proper name, masculine")
        # "v" without its period is a cross-reference too
        self.assertEqual(reason("† [אָב v אִמָּה n.f.] mother", "n.f."), "not after the headword")
        # a label after a closed reference, or touching its word
        self.assertEqual(reason("† אָב (K§ 54) 1) אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב (K§ 54) 1.אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† [אָב LagBN 28)] n.f. father", "n.f."), "not after the headword")   # no "§"
        self.assertEqual(reason("† אָב (K§ 54) [אִמָּה 1) x] n.f. mother", "n.f."), "not after the headword")   # "§" closed
        # an alternative bracketed gender after the mark
        self.assertEqual(reason("† אָב (K§ 54) n.m. (or [f.]) parent", "n.m."), "the mark may go on: '(or [f.])'")
        # a frequency qualifies the spelling after it, never the mark
        self.assertEqual(reason("† אָב (rarely) n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב & n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(pos("† עֹז, and (rarely) עוֺז n.m. strength", "n.m."), "noun masculine")

    def test_note_review_round_7(self):
        # a headword split by a colon (BDB-4619 "פר:כֹּ֫"): which word heads is unclear
        self.assertEqual(reason("† II. פר:כֹּ֫ n.m. pitch", "n.m."), "not after the headword")
        self.assertEqual(pos("† [אִטִּי Ol.:412] n.m. mutterer", "n.m."), "noun masculine")   # a reference's colon
        # a "§" in a closed inner bracket licenses no ")"
        self.assertEqual(reason("† אָב [(K§ 54) 1) אִמָּה] n.f. mother", "n.f."), "not after the headword")
        # a label fused onto the mark
        self.assertEqual(reason("† אָב (K§ 54) 1.n.f. mother", "n.f."), "not after the headword")
        # an author's initial is a letter, not a Hebrew spelling
        self.assertEqual(reason("† אָב (rarely, van d. H.) n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(reason("† אָב H n.f. mother", "n.f."), "not after the headword")       # a bare Latin "H"
        # an alternative joined in a parenthesis that holds another, or never closes
        self.assertEqual(reason("† אָב (K§ 54) n.m. (or f. (in poetry)) parent", "n.m."), "the mark may go on: '(or f.'")
        self.assertEqual(reason("† אָב (K§ 54) n.m. (or [f.] parent", "n.m."), "the mark may go on: '(or [f.]'")
        # dispositioned: "but rd." doubts the word's reading, as "(si vera l.)" does (BDB-6892)
        self.assertEqual(pos("† [עוֺנָה] Qr, [ עֵינָה] Kt n. f. only sf. Ho 10:10; but rd. עֲוֺנֹתָם", "n. f."),
                         "noun feminine")

    def test_note_review_round_8(self):
        self.assertEqual(reason("† אָב (K§ 54):1. אִמָּה n.f. mother", "n.f."), "not after the headword")   # label after ":"
        self.assertEqual(reason("† [אָב [K§ 54 [x y]] 1)] אִמָּה n.f. mother", "n.f."), "not after the headword")   # nested, closed
        self.assertEqual(reason("† אָב (K§ 54) n.m. (K§ 55) (or f.) parent", "n.m."),
                         "the mark may go on: '(or f.)'")
        self.assertEqual(reason("† אָב (K§ 54) n.m. ((or f.)) parent", "n.m."), "the mark may go on: '((or f.'")
        for note in ("V.", "v", "V"):                                         # a cross-reference in any case
            self.assertEqual(reason("† [אָב " + note + " אִמָּה n.f.] mother", "n.f."), "not after the headword", note)

    def test_note_review_round_9(self):
        # only the reference words the corpus's notes use: "exc." would except another word
        self.assertEqual(reason("† [אָב, exc. אִמָּה n.f.] mother", "n.f."), "not after the headword")
        self.assertEqual(pos("† חַרְחֲיָה (van d. H. erron. חרהיה), n.pr.m. x", "n.pr.m."), "proper name, masculine")
        # fused labels, and a reference's decimal that is none
        self.assertEqual(reason("† אָב (K§ 54):1.2.אִמָּה n.f. mother", "n.f."), "not after the headword")
        self.assertEqual(pos("† [קָטֹן, LagBN 26.31] vb. be small", "vb."), "verb")
        # every parenthesis in a row after the mark gets every check
        self.assertEqual(reason("† אָב (K§ 54) n.m. (K§ 55) (so most) father", "n.m."), "the mark is attributed: 'so'")
        self.assertEqual(reason("† אָב (K§ 54) n.m. (K§ 55) (f.) father", "n.m."), "the mark may go on: '(f.)'")
        # each frequency word needs a spelling after it
        for word in ("and", "&", "once", "also", "later", "oftener", "rarely", "seldom"):
            self.assertEqual(reason("† אָב (" + word + ") n.f. mother", "n.f."), "not after the headword", word)

    def test_note_review_round_10(self):
        self.assertEqual(reason("† אָב.1.אִמָּה n.f. mother", "n.f."), "not after the headword")       # a label after "."
        self.assertEqual(reason("† אָב [1.] אִמָּה n.f. mother", "n.f."), "not after the headword")    # a bracketed label
        self.assertEqual(reason("† (אָב K§ 54 אִמָּה n.f. mother", "n.f."), "not after the headword")  # "(" open at the mark
        self.assertEqual(reason("† אָב [K§ 54 אִמָּה n.f. mother", "n.f."), "not after the headword")   # a note's "[" too
        self.assertEqual(pos("† [נָקַף vb.] go round", "vb."), "verb")                                  # "[" may be
        self.assertEqual(reason("† אָב (K§ 54) adj. (or Pt.) dry", "adj."), "the mark may go on: '(or Pt.)'")
        self.assertEqual(pos("† [חָדַשׁ] vb. only Pi. (and Hithp.) renew", "vb."), "verb")               # BDB-2857
        self.assertEqual(reason("† III. [סָכַן] vb. (so most (Thes)) be poor", "vb."), "the mark is attributed: 'so'")

    def test_a_long_semicolon_chain_reads_in_linear_time(self):
        import time
        text = "† אָב n.m." + " ;" * 160000 + " loc. x"                # linear 0.07 s; copying per step 7 s
        started = time.perf_counter()
        found = head.read(text, annotated(text, "n.m."))
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertEqual(found.reason, "the mark may go on: 'loc.'")

    def test_a_long_count_chain_reads_in_linear_time(self):
        """E3 matches in place: copying the rest of the text per count was
        quadratic (review round 5: 32,000 "+ 7 t." took 4.4 s)."""
        import time
        text = "† אָב n.m." + " + 7 t." * 40000 + " loc. x"
        started = time.perf_counter()
        found = head.read(text, annotated(text, "n.m."))
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertEqual(found.reason, "the mark may go on: 'loc.'")          # the chain was read through

    def test_grammar_the_table_does_not_name(self):
        self.assertEqual(reason("† יָגֵעַ adj. intrans. weary", "adj."), "the mark may go on: 'intrans.'")
        self.assertEqual(reason("† אָב n.m. appell. lord", "n.m."), "the mark may go on: 'appell.'")

    def test_a_long_head_reads_in_linear_time(self):
        import time
        text = "† " + " ".join(["אָב"] * 30) + " cf. n.f. x"
        items = [{"type": "hebrew", "start": 2 + 4 * i, "end": 5 + 4 * i, "text": "אָב"} for i in range(30)]
        items += [{"type": "emphasis", "start": text.index("n.f."), "end": text.index("n.f.") + 4, "text": "n.f.",
                   "data": {"style": "bold"}}]
        started = time.perf_counter()
        self.assertEqual(head.read(text, items).reason, "not after the headword")   # each form its own span
        self.assertLess(time.perf_counter() - started, 0.5)

    def test_a_join_across_bold_spans(self):
        """The second side in a bold span of its own, after only the mark's
        citation, a count and one comma, then "&", "et" or "and" (BDB-2702
        "n.m.:2 S 10:5 + and f.:Is 15:2")."""
        def read(text, *bold, cites=()):
            items = annotated(text, *bold)
            for cited in cites:
                at = text.index(cited)
                items.append({"type": "scripture", "start": at, "end": at + len(cited), "text": cited, "data": {"sv": 1}})
            return head.read(text, items)
        found = read("† אָב n.m.:2 S 10:5 + and f.:Is 15:2 + chin", "n.m.", "f.", cites=("2 S 10:5", "Is 15:2"))
        self.assertEqual((found.part_of_speech, found.mark), ("noun masculine / feminine", "n.m. and f."))
        self.assertEqual(read("† אָב n.m.:1 K 14:27, & f.:1 K 10:17, shield", "n.m.", "f.",
                              cites=("1 K 14:27", "1 K 10:17")).part_of_speech, "noun masculine / feminine")
        self.assertEqual(pos("† אָב adj. and subst. only", "adj.", "subst."), "adjective / substantive")
        self.assertEqual(pos("† אָב adj. et n. gent. Hittite", "adj.", "n. gent."), "adjective / noun, gentilic")
        self.assertEqual(pos("† אָב prep. and conj. as", "prep. and conj."), "preposition / conjunction")  # one run
        self.assertEqual(pos("† אָב n.f. et m. sun", "n.f.", "et m."), "noun feminine / masculine")       # a bold join
        self.assertEqual(pos("† אָב n.pr.m. et loc. 1. x", "n.pr.m.", "loc."), "proper name, masculine / place")
        # refused: the second side roman, another join word, anything between, a third side, more after
        for text, bold in (("† אָב n.m. and f. chin", ("n.m.",)), ("† אָב n.m. vel f. chin", ("n.m.", "f.")),
                           ("† אָב n.m. or f. chin", ("n.m.", "f.")), ("† אָב n.m. chin and f. x", ("n.m.", "f.")),
                           ("† אָב n.m. (seld.) and f. x", ("n.m.", "f.")), ("† אָב n.m. prob. and f. x", ("n.m.", "f.")),
                           ("† אָב n.m. and f. and loc. x", ("n.m.", "f.", "loc.")), ("† אָב n.m., , and f. x", ("n.m.", "f.")),
                           ("† אָב n.m. and f. coll. x", ("n.m.", "f.")), ("† אָב n.m. and f. pl. x", ("n.m.", "f. pl. x")),
                           ("† אָב n.m. and fq. x", ("n.m.", "fq.")), ("† אָב n.m. and f.m. x", ("n.m.", "f.m.")),
                           ("† אָב n.m and f. x", ("n.m", "f.")), ("† אָב n.m. and m. x", ("n.m.", "m.")),
                           ("† אָב n.m. and loc. x", ("n.m.", "loc."))):
            self.assertIsNone(pos(text, *bold), text)
        self.assertEqual(reason("† אָב n.m. and Pi. denom. x", "n.m.", "Pi. denom."), "the mark may go on: and 'Pi.'")
        # after the second side: a Hebrew form, a lone hedge, a period apart; a note going on is no hedge
        self.assertEqual(reason("† אָב n.m. and f. אָבוֹת parents", "n.m.", "f."), "a form follows the joined side")
        self.assertEqual(pos("† קִיר n.pr. terr. et gent. ´ק: orig. house", "n.pr. terr. et gent."),
                         "proper name, territory / people")                    # BDB-8561: "´ק" heads the usage
        self.assertEqual(reason("† אָב n.m. and f. (prob.) parent", "n.m.", "f."), "the joined side is qualified: '(prob.)'")
        self.assertEqual(reason("† אָב n.m. and f. Prob. parent", "n.m.", "f."), "the joined side is qualified: 'Prob.'")
        self.assertEqual(reason("† אָב n.m. and f . parent", "n.m.", "f"), "a period apart")
        self.assertEqual(pos("† אָב n.pr.f. et m. (? ´י is exalted);—1. f.", "n.pr.f.", "m."), "proper name, feminine / masculine")
        # a join with nothing after it, or after a usage note
        self.assertEqual(reason("† אָב n.m. and f. and", "n.m. and f. and"), "the mark may go on: 'and'")
        self.assertEqual(reason("† אָב n.m. and f. (K§ 55) or adj. x", "n.m.", "f.", "adj."), "the mark may go on: or 'adj.'")
        # a stem after a bold span boundary is not read past ("adj. and vb" ". Pi. denom.")
        self.assertIsNone(pos("† אָב adj. and vb. Pi. denom. destroy", "adj.", "vb", ". Pi. denom."))
        self.assertIsNone(pos("† אָב adj. &vb. Pi. denom. run", "adj.", "&vb. Pi. denom."))     # no stem skip in a side
        self.assertEqual(reason("† אָב adj. and vb. Pi. denom. run", "adj.", "vb. Pi. denom."),
                         "the mark may go on: 'denom.'")                        # nor in a side's own span
        # review 2: the side's checks however the join was read; a form note; pronouns; tails
        self.assertEqual(reason("† אָב n.m. et f. (prob.) parent", "n.m. et f."), "the joined side is qualified: '(prob.)'")
        self.assertEqual(reason("† אָב n.m. and f. sf. אָבוֹת x", "n.m.", "f."), "a form follows the joined side")
        self.assertEqual(reason("† אָב pr.m. et loc. x", "pr.m. et loc."), "a kind joined on a pronoun")
        self.assertEqual(reason("† אָב vb. and f. x", "vb.", "f."), "'f.' joined to 'vb.'")
        self.assertEqual(reason("† אָב n.m. and f. and\n", "n.m. and f. and"), "the mark may go on: 'and'")
        self.assertEqual(reason("† אָב n.m. and f. (K§ 55) or (adj.) x", "n.m.", "f."), "the mark may go on: or 'adj.'")
        # review 3: a gloss as a bare side, the side's citation before a hedge, form notes, a hedged third side, a label
        self.assertEqual(reason("† אָב n.m., and part of the town", "n.m.", "part of the town"), "not in the table: 'part'")
        self.assertEqual(read("† אָב n.m. and f.:Gn 1:2 (prob.) x", "n.m.", "f.", cites=("Gn 1:2",)).reason,
                         "the joined side is qualified: '(prob.)'")
        self.assertEqual(reason("† אָב n.m. and f. c. sf. אָבוֹת x", "n.m.", "f."), "a form follows the joined side")
        self.assertEqual(reason("† אָב n.m. and f. or (prob. adj.) x", "n.m.", "f.", "adj."), "the mark may go on: or 'adj.'")
        self.assertIsNone(pos("† אָב n.m.:1 and f. first. 2. second.", "n.m.", "1", "f.", "2."))
        self.assertEqual(pos("† אָב n.pr. terr. et gent (OAram. x)", "n.pr. terr.", "gent"), "proper name, territory / people")

    def test_a_note_between_the_join_and_its_side(self):
        """How often the side occurs ("& (seld.) m.", dropped from the name by
        the owner's ruling), its citations ("and (Is 7:20) f."), or a dagger
        ("and † f."); nothing else."""
        def read(text, *bold, cites=()):
            items = annotated(text, *bold)
            for cited in cites:
                at = text.index(cited)
                items.append({"type": "scripture", "start": at, "end": at + len(cited), "text": cited, "data": {"sv": 1}})
            return head.read(text, items)
        found = read("† אֶרֶץ n.f.:Gn 10:11 & (seld.) m.:Gn 13:16 earth", "n.f.", "m.", cites=("Gn 10:11", "Gn 13:16"))
        self.assertEqual((found.part_of_speech, found.mark), ("noun feminine / masculine", "n.f. & m."))
        self.assertEqual(pos("† אָב n.f. and (seldom, mostly late) m. time", "n.f.", "m."), "noun feminine / masculine")
        self.assertEqual(pos("† אָב n.m. and (less oft.) f. sheep", "n.m.", "f."), "noun masculine / feminine")
        self.assertEqual(pos("† אָב n.m. and † f. glory", "n.m.", "f."), "noun masculine / feminine")
        self.assertEqual(read("† אָב n.m. and (Is 7:20) f. razor", "n.m.", "f.", cites=("Is 7:20",)).part_of_speech,
                         "noun masculine / feminine")
        self.assertEqual(read("† אָב n. f. and (Zc 3:9, 4:10 AlbrZAW xvi (1896), 75) m. eye", "n. f.", "m.",
                              cites=("Zc 3:9",)).part_of_speech, "noun feminine / masculine")
        # an attribute after the side's citation, "v 22" a verse
        self.assertEqual(read("† אָב n.m.:1 K 10:11 & f.:v 22 coll. Ships", "n.m.", "f.", "coll.",
                              cites=("1 K 10:11", "22")).part_of_speech, "noun masculine / feminine, collective")
        # an attribute after the side's citation is checked as after the first side's
        self.assertEqual(read("† אָב n.m.:1 K 10:11 & f.:v 22 coll. (also pl.) Ships", "n.m.", "f.", "coll.",
                              cites=("1 K 10:11", "22")).reason, "the attribute is qualified: '(also pl.)'")
        self.assertIsNone(read("† אָב n.m.:1 K 10:11 & f.:v. Is 7:20 coll. Ships", "n.m.", "f.", "coll.",
                               cites=("1 K 10:11", "Is 7:20")).part_of_speech)     # "v." is "see", not verse
        self.assertIsNone(read("† אָב n.m.:1 K 10:11 & f.:v. 22 coll. Ships", "n.m.", "f.", "coll.",
                               cites=("1 K 10:11", "22")).part_of_speech)
        # review 2: a frequency note across a sense; capitals in a citation note; a form after a note; (also n.)
        self.assertIsNone(pos("† אָב n.m. and (rarely;—1. often) f. sheep", "n.m.", "f."))
        for note in ("(Is 7:20, Prob.)", "(Is 7:20, Pl.)"):
            self.assertIsNone(read(f"† אָב n.m. and {note} f. x", "n.m.", "f.", cites=("Is 7:20",)).part_of_speech, note)
        self.assertEqual(reason("† אָב n.m. and (rarely) f. or (prob.) Pt. x", "n.m.", "f."), "the mark may go on: or … 'Pt.'")
        self.assertEqual(reason("† אָב adj. vb. (also n.) x", "adj. vb."), "the mark may go on: '(also n.)'")
        # review 3: the join's scope (BDB-3138); notes with a dash, Hebrew, "=", a form; two notes; adj. vb. Pi.; "&"
        self.assertEqual(reason("† חָם n.pr.pers. m. and loc. Ham", "n.pr.pers. m.", "loc."), "the join's scope is unclear")
        self.assertIsNone(pos("† אָב adj. and (rarely – 1. often) subst. a first", "adj.", "subst."))
        for note in ("(Is 7:20 = אָבוֹת)", "(Is 7:20 = x)", "(Is 7:20 אָבוֹת)", "(Is 7:20, Pt.)", "(Is 7:20\n1. Razor)",
                     "(Is 7:20 1. AlbrZAW)", "(Is 7:20\nAlbrZAW)", "(Is 7:20 Qr)", "(Is 7:20,1.AlbrZAW)",
                     "(Is 7:20; AlbrZAW)", "(Is 7:20 — AlbrZAW)"):
            self.assertIsNone(read(f"† אָב n.m. and {note} f. x", "n.m.", "f.", cites=("Is 7:20",)).part_of_speech, note)
        self.assertEqual(read("† אָב n.m. and (Is 7:20, Pr 3:7) f. x", "n.m.", "f.", cites=("Is 7:20", "Pr 3:7")).part_of_speech,
                         "noun masculine / feminine")                          # every citation masked
        self.assertEqual(read("† אָב adj. and (prob.) (Is 7:20) subst. x", "adj.", "subst.", cites=("Is 7:20",)).reason,
                         "the mark may go on: and … 'subst.'")
        self.assertEqual(reason("† אָב adj. vb. Pi. Pf. x", "adj. vb. Pi. Pf."), "a verb's stem or form after vb.: 'Pi.'")
        self.assertEqual(reason("† אָב adj. vb. Pf. 3 ms. x", "adj. vb."), "a verb's stem or form after vb.: 'Pf.'")
        self.assertEqual(read("† אָב adj. vb.:Is 7:20 Pi. Pf. x", "adj. vb.", cites=("Is 7:20",)).reason,
                         "a verb's stem or form after vb.: 'Pi.'")
        self.assertEqual(read("† אָב adj. vb.:Is 7:20 Pₑ‘îl x", "adj. vb.", cites=("Is 7:20",)).reason,
                         "a verb's stem or form after vb.: 'Pₑ‘îl'")
        self.assertEqual(reason("† אָב n.m. and (seld.) f. or (Lag.) (subst.) only", "n.m.", "f.", "subst."),
                         "the mark may go on: or 'subst.'")
        self.assertEqual(reason("† אָב n.m. and (seld.) f. (Lag. also pl.) x", "n.m.", "f."),
                         "the joined side is qualified: '(Lag. also pl.)'")
        import time
        text = "† אָב n.m. and" + " " * 20000 + "f. x"
        started = time.perf_counter()
        head.read(text, annotated(text, "n.m.", "f."))
        self.assertLess(time.perf_counter() - started, 1.0)                    # the join lookahead backtracks not
        self.assertTrue(joins_near("n.m. and (seld.) (Is 7:20) f. x", 0))      # the census past two notes
        self.assertEqual(reason("† אָב adj. and (prob.), (Lag.) subst. x", "adj.", "subst."), "the mark may go on: and … 'subst.'")
        self.assertEqual(read("† אָב n.m.:1 K 10:11 & f.:v 22 coll. (Lag. vel pl.) x", "n.m.", "f.", "coll.",
                              cites=("1 K 10:11", "22")).reason, "the attribute is qualified: '(Lag. vel pl.)'")
        self.assertEqual(read("† אָב n.m.:1 K 10:11 & f.:v 22 coll. (Lag. & pl.) x", "n.m.", "f.", "coll.",
                              cites=("1 K 10:11", "22")).reason, "the attribute is qualified: '(Lag. & pl.)'")
        # refused: a hedge, a word, a table token or a join in the note; a note not opening with a citation
        for note in ("(prob.)", "(perh. rarely)", "(rarely pl.)", "(rarely or)", "(in poetry)", "(x Is 7:20)",
                     "(Is 7:20 prob.)", "(Is 7:20, pl.)", "(Is 7:20 or)", "(Is 7:20, ?)", "(Is 7:20, but not in MT)",
                     "(Is 7:20;—1. fresh)"):
            text = f"† אָב n.m. and {note} f. sheep"
            self.assertIsNone(read(text, "n.m.", "f.", cites=("Is 7:20",) if "Is" in note else ()).part_of_speech, note)

    def test_person_and_persian(self):
        """The print's "pers." is person; its "Pers." Persian (its list of
        abbreviations), and in the mark never read as small (BDB-3380's
        "Pers." was the print's "pers.": a ledger correction)."""
        self.assertEqual(pos("† חֶצְרוֺן n.pr.loc. et pers. x", "n.pr.loc.", "pers."), "proper name, place / person")
        self.assertEqual(pos("† אָב n.pr.pers. (= x)", "n.pr.pers."), "proper name, person")
        self.assertEqual(pos("† אָב n.pr.pers. et loc. x", "n.pr.pers. et loc."), "proper name, person / place")
        self.assertEqual(reason("† אָב n.pr.loc. et Pers. x", "n.pr.loc.", "Pers."), "the mark may go on: 'et'")
        self.assertEqual(reason("† כַּרְכַּס n.pr.m. Pers., a eunuch", "n.pr.m. Pers."), "not in the table: 'Pers.'")
        self.assertEqual(reason("† אָב n.m. pers. Est 2:14", "n.m. pers."), "'pers.' on a common noun")
        self.assertEqual(reason("† אָב pron. Comm. x", "pron. Comm."), "not in the table: 'Comm.'")
        self.assertEqual(pos("† אָב pron. comm. x", "pron. comm."), "pronoun, common")

    def test_capitals_after_the_mark(self):
        self.assertEqual(reason("† [שָׁבַת] vb. Denom. keep", "vb."), "the mark may go on: 'Denom.'")

    def test_joins(self):
        """One join, " / " in print order: a gender or kind shares the mark
        before it; a class or prefix after it starts a whole mark."""
        self.assertEqual(pos("† אָב n.m. et f. a three", "n.m. et f."), "noun masculine / feminine")    # BDB-10033
        self.assertEqual(pos("† אָב n.f. et m. end", "n.f. et m."), "noun feminine / masculine")
        self.assertEqual(pos("† אָב n.[m.] et f. x", "n.[m.] et f."), "noun [masculine] / feminine")
        self.assertEqual(pos("† אָב n. pr. m. et loc. x", "n. pr. m. et loc."), "proper name, masculine / place")
        self.assertEqual(pos("† אָב n.pr. loc. et m. x", "n.pr. loc. et m."), "proper name, place / masculine")
        self.assertEqual(pos("† אָב n.pr.gent. & terr. x", "n.pr.gent. & terr."), "proper name, people / territory")
        self.assertEqual(pos("† אָב n.m. et f. coll. x", "n.m. et f. coll."), "noun masculine / feminine, collective")
        self.assertEqual(pos("† אָב adj. et n. gent. x", "adj. et n. gent."), "adjective / noun, gentilic")
        self.assertEqual(pos("† אָב n.m. & adj. x", "n.m. & adj."), "noun masculine / adjective")
        self.assertEqual(pos("† אָב adv. et demonstr. pron. x", "adv. et demonstr. pron."), "adverb / demonstrative pronoun")
        # refused: a kind on a common noun, the same both sides, two joins, an end join, more after
        self.assertEqual(reason("† אָב n.m. & loc. x", "n.m. & loc."), "a kind joined on a noun")
        self.assertEqual(reason("† אָב n.m. et m. x", "n.m. et m."), "the same on both sides")
        self.assertEqual(reason("† אָב n.m. et [m.] x", "n.m. et [m.]"), "the same on both sides")
        self.assertEqual(reason("† אָב adj. et adj. x", "adj. et adj."), "the same on both sides")
        self.assertEqual(reason("† אָב n.m. et f. et loc. x", "n.m. et f. et loc."), "two joins")
        self.assertEqual(reason("† אָב n.m. et x", "n.m. et"), "'et' joins nothing")
        self.assertEqual(reason("† אָב n.m. et f. m. x", "n.m. et f. m."), "'m.' after a join")
        self.assertEqual(reason("† אָב n.m. et coll. x", "n.m. et coll."), "'coll.' joined to 'm.'")
        self.assertEqual(reason("† אָב adj. et f. x", "adj. et f."), "'f.' joined to 'adj.'")


class RefusalTests(unittest.TestCase):
    def test_no_bold_or_not_after_the_headword(self):
        self.assertEqual(reason("זֶד v. sub זיד"), "no bold")
        self.assertEqual(reason("† אָבִי appar. n.pr.m. of", "n.pr.m."), "not after the headword")
        self.assertEqual(reason("† אָבִי see n.pr.m. of", "n.pr.m."), "not after the headword")

    def test_unknown_or_misspelt_tokens_are_listed(self):
        self.assertEqual(reason("† בִּלְגַּי n.prm. (id.)", "n.prm."), "not in the table: 'prm.'")
        self.assertEqual(reason("† חָם n.pr.Pers. m. and loc.", "n.pr.Pers. m."), "not in the table: 'Pers.'")
        # "v." first reads as a one-letter label, as BDB's "v." (see) does
        self.assertEqual(reason("† מָשָׁה v. b. draw", "v. b."), "a label first")
        self.assertEqual(reason("† עַבְטִיט n.[m.] intens. weight", "n.[m.] intens."), "not in the table: 'intens.'")

    def test_marks_that_may_go_on(self):
        self.assertEqual(reason("† יָחִיד adj. and subst. only", "adj."), "the mark may go on: and 'subst.'")
        self.assertEqual(reason("† שֶׁבַע n.m. et f. seven", "n.m."), "the mark may go on: 'et'")
        self.assertEqual(reason("† דִּמְעָה n.f. coll. tears", "n.f."), "the mark may go on: 'coll.'")
        self.assertEqual(reason("† תֵּימָא n.pr. terr. et gent (", "n.pr. terr."), "the mark may go on: 'et'")
        self.assertEqual(reason("† [פֹּת] n. [ט:] pl. sockets", "n."), "the mark may go on: an unread bracket")
        # a gloss that spells a token without its period can't be told from
        # one whose bold was lost: none ("part, portion")
        self.assertEqual(reason("† חֲלֻקָּה n.f. part, portion", "n.f."), "the mark may go on: 'part'")
        self.assertEqual(reason("† אָב n.pr.loc. et Pers. 1.", "n.pr.loc.", "Pers. 1."), "the mark may go on: 'et'")
        self.assertEqual(reason("† אָב adj. verb. or Pt. dry", "adj. verb.", "Pt."), "the mark may go on: or 'Pt.'")
        self.assertEqual(reason("† אָב n.pr.loc.? LXX", "n.pr.loc."), "the mark's end is unread: '?'")
        self.assertEqual(reason("† אָב n..f. marching", "n..f. marching"), "the bold goes on: '.f. marching'")
        self.assertEqual(reason("† אָב n.[m.]] slaughter", "n.[m.]]"), "the bold goes on: ']'")
        self.assertEqual(reason("† אָב vb. Pi. denom. spoil", "vb. Pi."), "the mark may go on: 'denom.'")
        self.assertEqual(reason("† אָב vb. Pi. denom. spoil", "vb."), "the mark may go on: 'denom.'")
        self.assertEqual(reason("† אָב n.f. and name, word", "n.f.", "name"), "the mark may go on: and 'name'")
        self.assertEqual(pos("† אָב n.f. and name, word", "n.f."), "noun feminine")
        # and what may end it
        self.assertEqual(pos("II. [נָקַף vb.] go around", "vb."), "verb")
        self.assertEqual(pos("† אָב vb. [move slowly] (NH)", "vb."), "verb")
        self.assertEqual(pos("† אָב n.pr.m.1. man of Asher", "n.pr.m.1."), "proper name, masculine")
        self.assertEqual(pos("† אָב conj. and (BH וְ)", "conj."), "conjunction")
        self.assertEqual(pos("† אָב n.[m] . a stone", "n.[m]"), None)
        self.assertEqual(pos("† אָב n.[m]. a stone", "n.[m]"), "noun [masculine]")
        self.assertEqual(pos("† אָב n. [ m.] a stone", "n."), "noun [masculine]")
        self.assertEqual(reason("† כִּהֵן vb. only Pi.denom. act as priest", "vb."), "the mark may go on: 'denom.'")
        self.assertEqual(pos("† גְּדִיָּה n.f. only pl. kids", "n.f."), "noun feminine")
        self.assertEqual(reason("† עֵדֹם n.pr. (m. et) loc. a district", "n.pr."), "the mark may go on: '(m. et)'")
        self.assertEqual(reason("† דִּקְלָה n.pr.m. (loc.) a son", "n.pr.m."), "the mark may go on: '(loc.)'")
        self.assertEqual(pos("† אוֺר n.m. (f. Jb 36:32) light", "n.m."), "noun masculine")
        self.assertEqual(pos("† אֲבִיאֵל n.pr.m. (my father is God) a man", "n.pr.m."), "proper name, masculine")
        self.assertEqual(pos("† עַבְדּוֺן n.pr.m. (= עַבְדָּן ?). 1. a judge", "n.pr.m."), "proper name, masculine")
        self.assertEqual(reason("† אָב adj. (?) royal", "adj."), "the mark may go on: '(?)'")
        # after the mark a capital is not read as small: Proverbs, North, Mₑnî
        self.assertEqual(pos("† אַחֲרַי adj. Pr 28:23 (si vera l.)", "adj."), "adjective")
        self.assertEqual(pos("† לַיְשָׁה n.pr.loc. N. of Jerus. Is 10:30", "n.pr.loc."), "proper name, place")
        self.assertEqual(pos("†מְנִי n.pr.div. Mₑnî, god of fate", "n.pr.div."), "proper name, deity")

    def test_shapes_outside_the_grammar(self):
        self.assertEqual(reason("† חֲמִישִׁי m., f. adj. fifth", "m."), "'m.' before the class")
        self.assertEqual(pos("† יָגוֺר adj. vb. fearing", "adj. vb."), "adjective, verbal")           # owner: as "adj. verb."
        self.assertEqual(reason("† אָב vb. adj. x", "vb. adj."), "two classes: verb, adjective")
        self.assertEqual(reason("† אָב adj. pl. vb. x", "adj. pl. vb."), "two classes: adjective, verb")
        self.assertEqual(reason("† אָב adj. vb. vb. x", "adj. vb. vb."), "two classes: adjective, verb")
        self.assertIsNone(pos("† אָב adj. vb. Pi. denom. x", "adj. vb. Pi. denom."))    # vb. here is verbal: no stem
        self.assertIsNone(pos("† אָב vb. et vb. Pi. denom. x", "vb. et vb. Pi. denom."))   # no stem after a join
        self.assertEqual(pos("† בּוֺקֵר n.m. denom. herdsman", "n.m. denom."), "noun masculine, denominative")   # owner
        self.assertEqual(pos("† אָב adj. denom as subst. third", "adj. denom"), "adjective, denominative")
        self.assertEqual(reason("† אָב adv. denom. x", "adv. denom."), "denom. on an adverb")
        self.assertEqual(reason("† אָב n.pr.m. denom. x", "n.pr.m. denom."), "denom. on a noun")
        self.assertEqual(reason("† חֲרֹדִי adj.loc. of Harod", "adj.loc."), "'loc.' on a common adjective")
        self.assertEqual(reason("† עֲדָיָה n.m.pr.m. (Yah)", "n.m.pr.m."), "pr. not right after n.")
        self.assertEqual(reason("† אָבִי vb. pl. go", "vb. pl."), "more than denom. after vb.")

    def test_a_label_or_stem_first(self):
        self.assertEqual(reason("בַּאֲשֶׁר:19 a. in which", "a."), "a label first")
        self.assertEqual(reason("† [נָגַשׁ] Qal draw near", "Qal"), "a label first")
        self.assertEqual(reason("† [נָגַשׁ] Hiph. draw near", "Hiph."), "a label first")

    def test_a_token_across_the_bold_edge(self):
        self.assertEqual(reason("† אָפֵל adj. gloomy", "adj"), "a token runs past the bold: 'adj.'")


def corrupted(mark):
    """The mark with its punctuation broken the ways the digitised text
    breaks it: a period doubled or moved apart, an inner one dropped, an
    unknown token fused on, a sign touching its end."""
    dots = [i for i, char in enumerate(mark) if char == "."]
    for i in dots:
        yield mark[:i] + ".." + mark[i + 1:]
        yield mark[:i] + " ." + mark[i + 1:]
    for i in dots:
        yield mark[:i] + mark[i + 1:]
    yield mark + "q."
    for sign in (".", "?", "]", "*"):
        yield mark + sign


def continued(mark):
    """The mark with more of a mark after it: joined by a word, bold or not."""
    for join in ("et", "vel", "or", "and", "&"):
        for more in ("Pers.", "nom. gent.", "Pt.", "trib.", "f."):
            yield f"{mark} {join} {more}", (mark,)
            yield f"{mark} {join} {more}", (mark, more)


def property_failures(marks):
    """Each mark (text, name) broken or continued: the reader must give the
    same name or none when broken, none when continued. The failures."""
    failures = []
    for mark, name in marks:
        for variant in corrupted(mark):
            text = f"† אָב {variant} gloss (x)"
            got = head.read(text, annotated(text, variant)).part_of_speech
            if got not in (None, name):
                failures.append((variant, got, name))
        first = re.match(r"\S+?\.", mark)
        if first and first.end() < len(mark):
            # the bold lost after the first token: the same name or none
            text = f"† אָב {mark} gloss (x)"
            got = head.read(text, annotated(text, first.group())).part_of_speech
            if got not in (None, name):
                failures.append((mark + " [bold: " + first.group() + "]", got, name))
        for variant, bold in continued(mark):
            # none, or the joined name: never the first side's alone
            text = f"† אָב {variant} gloss (x)"
            got = head.read(text, annotated(text, *bold)).part_of_speech
            more = variant.split()[-1]
            key = head.table_key(more)[0]
            # the joined name exactly: the last gender or kind of the mark joined, one join in all
            join = variant.split()[len(mark.split())]
            last = head.read(f"† אָב {mark} gloss", annotated(f"† אָב {mark} gloss", mark)).tokens or [""]
            role, value = head.TABLE.get(last[-1], ("", ""))
            joins = sum(word in ("et", "and", "&", "vel", "or") for word in variant.split())
            expected = (name.replace(value, value + " / " + head.TABLE[key][1], 1)
                        if key and role in ("gender", "kind") and head.TABLE[key][0] in ("gender", "kind")
                        and value in name and join in ("et", "and", "&") and len(bold) == 2 and joins == 1 else None)
            if got is not None and got != expected:
                failures.append((variant, got, None))
    return failures


# Marks built from the table and grammar, each name stated by hand; every
# token of both tables is in one.
SHAPES = [("n.pr.pers.", "proper name, person"), ("n.pr.loc. et pers.", "proper name, place / person"), ("n.m. denom.", "noun masculine, denominative"), ("adj. vb.", "adjective, verbal"), ("n.m. coll.", "noun masculine, collective"), ("vb. Pi. denom.", "verb denominative"), ("vb.Hiph.denom", "verb denominative"), ("n.f.", "noun feminine"), ("n.[m.]", "noun [masculine]"), ("n. pr. m.", "proper name, masculine"),
          ("n.pr.loc.", "proper name, place"), ("vb.", "verb"), ("vb. denom.", "verb denominative"),
          ("adj. gent.", "adjective, gentilic"), ("n.f. pl.", "noun feminine, plural"),
          ("adj. verb.", "adjective, verbal"), ("demonstr. pr. f.", "demonstrative pronoun, feminine"),
          ("n. pr. gent. et terr.", "proper name, people / territory"), ("interrog. part.", "interrogative particle"),
          ("adv.", "adverb"), ("subst.", "substantive"), ("conj.", "conjunction"), ("prep.", "preposition"),
          ("interj.", "interjection"), ("pron. pl. comm.", "pronoun, common, plural"), ("n.m. sg.", "noun masculine, singular"),
          ("n.f. coll.", "noun feminine, collective"), ("n. pl. abstr.", "noun, plural, abstract"),
          ("n.[m.] du.", "noun [masculine], dual"), ("n. indecl.", "noun, indeclinable"),
          ("n.f. verbal.", "noun feminine, verbal"), ("adj. verbal", "adjective, verbal"), ("n.[f.]", "noun [feminine]"),
          ("n.pr.dei", "proper name, deity"), ("n.pr.div.", "proper name, deity"), ("n.pr.mont.", "proper name, mountain"),
          ("n.pr.fl.", "proper name, river"), ("n.pr.flum.", "proper name, river"), ("n. gent.", "noun, gentilic"),
          ("demonstr. adv.", "demonstrative adverb"), ("pron. m. & f.", "pronoun, masculine / feminine"),
          ("n.m. et f.", "noun masculine / feminine"), ("n.pr.m. et loc.", "proper name, masculine / place"),
          ("adj. et n. gent.", "adjective / noun, gentilic"),
          ("n.pr.f.", "proper name, feminine"), ("pr.", "pronoun"), ("n. indeclinable.", "noun, indeclinable")]


def uncovered_tokens():
    tokens = {token for mark, _ in SHAPES for token, *_ in head.tokens_of(f"{mark} ", 0, len(mark))[0]}
    return set(head.TABLE) - tokens


class PropertyTests(unittest.TestCase):
    def test_the_shapes_cover_both_tables(self):
        self.assertEqual(uncovered_tokens(), set())

    def test_broken_punctuation_never_gives_another_name(self):
        for mark, name in SHAPES:
            text = f"† אָב {mark} gloss (x)"
            self.assertEqual(head.read(text, annotated(text, mark)).part_of_speech, name, mark)
        self.assertEqual(property_failures(SHAPES), [])


SKIP = {"only", "usu.", "prob.", "perh.", "appar.", "dub.", "also", "and", "or", "et", "vel", "&", "seld.", "less", "often", "oft."}


JOINED_NEAR = re.compile(r"(?i)(?:^|[^A-Za-z])(&|et|and|vel|or)[\s()]*(\[?[A-Za-z]+\.?\]?)")


JOINED_PAST_NOTE = re.compile(r"(?i)(?:^|[^A-Za-z])(&|et|and|vel|or)(?:\s*,?\s*(?:\((?:[^()]|\([^()]*\))*\)|†)){1,3}\s*"
                              r"(\[?[A-Za-z]+\.?\]?)")


def joins_near(text, start, reach=80):
    """A crude second reader for joins: whether a join word and a table
    token stand within reach of the mark's start, the token straight after
    the join or after a note or dagger ("& (seld.) m."); the lexicon pins
    each such head with the name it gets, so every join is reviewable."""
    window = text[start:start + reach]
    return any(head.table_key(match.group(2))[0] or head.table_key(match.group(2).strip("[]"))[0]
               for pattern in (JOINED_NEAR, JOINED_PAST_NOTE) for match in pattern.finditer(window))


def census(text, annotations, start, reach=120):
    """A crude second reader for the corpus census: from the mark's end, over spaces, signs,
    citations, brackets and a few qualifiers, every abbreviation-like token
    and every person-and-number ("1 pl.", "2 m.pl.")."""
    cited = {a["start"]: a["end"] for a in annotations if a["type"] == "scripture"}
    found, at = [], start
    while at < min(len(text), start + reach):
        if at in cited:
            at = cited[at]
            continue
        count = re.match(r":\s*\d+\b|\+\s*(?:\d+\s*t\.)?", text[at:])
        if count:
            at += count.end()
            continue
        if text[at].isspace() or text[at] in ",;:()[]?&":
            at += 1
            continue
        m = re.match(r"\[\s*[mf]\.?\s*\]", text[at:])
        if m:
            found.append(m.group())
            at += m.end()
            continue
        m = re.match(r"\d+\s*(?:[mfc]\.?\s?)?(?:s|sg|pl|m|f)\.", text[at:])
        if m:
            found.append("PERSON")
            at += m.end()
            continue
        m = re.match(r"[A-Za-zÀ-ɏ‘’ʿ]+\.?", text[at:])
        if not m:
            break
        word = m.group()
        if word in SKIP:
            at += m.end()
            continue
        if word.endswith(".") or head.table_key(word, fold=False)[0]:
            found.append(word)
            at += m.end()
            continue
        break
    return found


def counted(word):
    """Whether the census counts a word it collected: person and number, a
    table token, or one spelled out ("indeclinable." for "indecl.")."""
    if word == "PERSON" or head.table_key(word, fold=False)[0]:
        return True
    letters = word.lower().rstrip(".")
    return any(len(stem) >= 4 and letters.startswith(stem)
               for stem in (token.strip("[].") for token in head.TABLE))


class TableTests(unittest.TestCase):
    def test_the_tables_against_the_printed_list(self):
        """PRINTED holds only tokens the print's abbreviation list has
        ("pr." as part of "n.pr."), UNLISTED none it has."""
        with open(ROOT / "sources/bdb_aquifer/abbreviations.json", encoding="utf-8") as handle:
            listed = {item["abbr"] for item in json.load(handle)["items"]}
        for token in head.PRINTED:
            self.assertTrue(token in listed or "n." + token in listed, token)
        for token in head.UNLISTED:
            self.assertNotIn(token, listed)
            self.assertNotIn("n." + token, listed)
        self.assertFalse(set(head.PRINTED) & set(head.UNLISTED))


if __name__ == "__main__":
    unittest.main()
