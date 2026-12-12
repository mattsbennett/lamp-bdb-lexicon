import copy
import json
import sys
import unittest
from unittest import mock
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))

import bdb_aquifer_lexicon as lex  # noqa: E402
import bdb_aquifer_outline as outline  # noqa: E402
import bdb_aquifer_source as bdb  # noqa: E402

# Synthetic entries in the source model's shape, written with marks: «bold»,
# ‹italic›, ¶ a printed paragraph. The pinned tests at the end read the real
# pinned sources and are skipped without them.

MARKS = {"«": ("bold", True), "»": ("bold", False), "‹": ("italic", True), "›": ("italic", False)}


def entry(marked, key="BDB-1", links=()):
    """A source-model entry from marked text, and its flat annotations:
    `links` are substrings that are cross-reference links."""
    text, spans, opened, breaks = "", [], {}, []
    for char in marked:
        if char in MARKS:
            kind, opens = MARKS[char]
            if opens:
                opened[kind] = len(text)
            else:
                spans.append([opened.pop(kind), len(text), kind])
        elif char == "¶":
            breaks.append(len(text))
        else:
            text += char
    item = {"key": key, "entry": 1, "page": 1, "headword": "x", "language": "hebrew", "text": text,
            "breaks": breaks, "spans": spans}
    annotations = []
    for link in links:
        start = text.index(link)
        annotations.append({"type": "lexicon-ref", "start": start, "end": start + len(link), "text": link,
                            "data": {"target": "BDB-2"}})
    return item, annotations


def run(marked, links=()):
    item, annotations = entry(marked, links=links)
    return outline.outline(item, outline.entry_text(item), annotations)


def verdict_of(result, label, nth=0):
    found = [record for record in result["labels"] if record["label"] == label]
    record = found[nth]
    return record["verdict"], record.get("reason")


class TokeniserTests(unittest.TestCase):
    def test_a_part_of_speech_fused_with_the_first_sense(self):
        result = run("x «n.pr.m.1.» man of Asher 1 Ch 7:32. «2.» father of two 1 Ch 11:44.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual(result["counts"]["tokens.partOfSpeechRunIntoNumber"], 1)

    def test_a_gender_without_its_period(self):
        result = run("x «n. pr. m 1.» a Levite Ex 6:21. «2.» a son of David 2 S 5:15.")
        self.assertEqual(result["listing"], "0 | 1 | 2")

    def test_a_double_label_and_a_part_of_speech_run_into_a_letter(self):
        result = run("x vb.—«1. a.» go Gn 1:1. «b.» come Gn 1:2. «2. m.a.» walk Gn 1:3. «b.» run Gn 1:4.")
        self.assertEqual(result["listing"], "0 | 1 [a b] | 2 [a b]")
        self.assertEqual(verdict_of(result, "m."), ("text", "part of speech"))

    def test_a_later_part_opens_its_series(self):
        # "2. m." is a sense and a part of speech, not a double label.
        result = run("x «1.» go Gn 1:1. «2. m.» come Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")

    def test_a_period_outside_the_bold(self):
        result = run("x «1.» go Gn 1:1. «2».—come Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual(result["counts"]["tokens.periodOutsideBold"], 1)

    def test_a_bare_first_needs_its_series_to_go_on(self):
        # "pron. 1 pl. we": a bare 1 with no 2 after it is not a sense.
        result = run("x «pron.» «1» pl. we Gn 1:1.")
        self.assertEqual(result["listing"], "0")
        self.assertEqual(result["lists"]["missingPeriods"], [])

    def test_greek_labels_past_mu(self):
        letters = " ".join(f"({letter}) of it Gn 1:{number};" for number, letter in enumerate("αβγδεζηθικλμνξο", 1))
        result = run(f"x «1.» go: {letters} «2.» come.")
        self.assertEqual(result["listing"], "0 | 1 [(α) (β) (γ) (δ) (ε) (ζ) (η) (θ) (ι) (κ) (λ) (μ) (ν) (ξ) (ο)] | 2")

    def test_a_bare_bold_number_is_a_reference(self):
        result = run("x «1.» go Gn 1:1 (v. «2» supr.); come Gn 1:3. «2.» walk Gn 1:2.")
        self.assertEqual(verdict_of(result, "2"), ("reference", "bare number"))
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual(len(result["lists"]["bareNumbers"]), 1)


    def test_a_bare_roman_is_a_bare_reference(self):
        result = run("x «I.» first Gn 1:1, cf. «II» Gn 1:2. «II.» second Gn 1:3.")
        self.assertEqual(verdict_of(result, "II"), ("reference", "bare number"))
        self.assertEqual(result["listing"], "0 | I | II")


class CitationTests(unittest.TestCase):
    def test_cue_words_and_following_syntax(self):
        result = run("x «1.» go Gn 1:1, v. «2.» infr.; cf. «3.» Gn 1:3 (so «2.» above). «2.» come Gn 1:2.")
        self.assertEqual(verdict_of(result, "2.", 0), ("reference", "after a cue word"))
        self.assertEqual(verdict_of(result, "3."), ("reference", "after a cue word"))
        self.assertEqual(verdict_of(result, "2.", 1)[0], "reference")
        self.assertEqual(verdict_of(result, "2.", 2), ("sense", None))

    def test_exc_sub_is_a_citation(self):
        result = run("x «1.» god Gn 1:1, chiefly this sense, exc. sub «b.» Then «2.» lord Gn 1:2.")
        self.assertEqual(verdict_of(result, "b."), ("reference", "after a cue word"))

    def test_infr_ending_a_citation_is_not_a_cue(self):
        result = run("x Hiph. «A.» Pf. Gn 1:1; —For this v. esp. «B.» infr. «B.» Pf. Gn 1:2.")
        self.assertEqual(verdict_of(result, "B.", 0), ("reference", "after a cue word"))
        self.assertEqual(verdict_of(result, "B.", 1), ("sense", None))
        result = run("x «I.» be Gn 1:1: «1.» fall out Gn 1:2, v. a. (‹e›) supr. «II.» come into being Gn 1:3.")
        self.assertEqual(verdict_of(result, "II."), ("sense", None))

    def test_a_label_after_a_link_or_an_open_bracket(self):
        result = run("x «1.» go Gn 1:1; see אָב «2.» there; (« 3.» Gn 1:3). «2.» come Gn 1:2.", links=("אָב",))
        self.assertEqual(verdict_of(result, "2.", 0), ("reference", "after a cross-reference"))
        self.assertEqual(verdict_of(result, "2.", 1), ("sense", None))

    def test_inside_brackets(self):
        result = run("x «1.» go Gn 1:1 (the «2.» here) there. «2.» come Gn 1:2.")
        self.assertEqual(verdict_of(result, "2.", 0), ("reference", "inside brackets"))

    def test_a_repeat_after_a_function_word_or_a_hebrew_word(self):
        result = run("x «1.» go Gn 1:1. «2.» come Gn 1:2, and «1.» there; = שַׁמּוּעַ «1.» here. «3.» walk Gn 1:3.")
        self.assertEqual(verdict_of(result, "1.", 1), ("reference", "back after a function word"))
        self.assertEqual(verdict_of(result, "1.", 2), ("reference", "back after a Hebrew word"))
        self.assertEqual(result["listing"], "0 | 1 | 2 | 3")
        self.assertEqual(result["lists"]["midClause"], [result["labels"][2]["at"]])

    def test_a_gap_mid_clause_is_a_reference(self):
        result = run("x «1.» go Gn 1:1, noun, «10.» there. «2.» come Gn 1:2.")
        self.assertEqual(verdict_of(result, "10."), ("reference", "gap mid-clause"))
        self.assertEqual(result["skips"], [])

    def test_a_gap_at_a_clause_start_is_kept_and_counted(self):
        result = run("x «1.» go Gn 1:1. «3.» come Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 3")
        self.assertEqual([(skip["label"], skip["missing"]) for skip in result["skips"]], [("3.", 1)])

    def test_a_lone_label_mid_clause_is_text(self):
        result = run("x «1.» go Gn 1:1. «2.» come, see also Sta, «v.» p. 335, Ency. Brit (9), 126.")
        self.assertEqual(verdict_of(result, "v."), ("text", "lone label"))
        self.assertEqual(verdict_of(result, "(9)"), ("text", "lone label"))

    def test_an_orphan_at_a_clause_start_is_unsettled(self):
        result = run("x go Gn 1:1. «2.» come Gn 1:2. «3.» walk.")
        self.assertEqual(verdict_of(result, "2."), ("unsettled", "orphan"))
        self.assertEqual(verdict_of(result, "3."), ("unsettled", "contained"))
        # Lone, but at a clause's start: a sense whose series lost its first.
        result = run("x «1.» go Gn 1:1. «c.» come Gn 1:2.")
        self.assertEqual(verdict_of(result, "c."), ("unsettled", "orphan"))

    def test_an_ambiguous_label_is_unsettled_and_holds_later_labels(self):
        # Held until a label above it is proved: here the next stem.
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:1. «2.» come Gn 1:2. «2.» walk Gn 1:3. «a.» run Gn 1:4. "
                     "«3.» sit Gn 1:5. «Hiph.» Pf. Gn 1:6;—«1.» make go Gn 1:7.")
        self.assertEqual(verdict_of(result, "2.", 1), ("unsettled", "repeat"))
        self.assertEqual(verdict_of(result, "a."), ("unsettled", "contained"))
        self.assertEqual(verdict_of(result, "3."), ("unsettled", "contained"))
        self.assertEqual(result["listing"], "0 | Qal [1 2 [?2 ?a ?3]] | Hiph [1]")

    def test_only_an_accepted_sense_changes_state(self):
        # A reference "a." does not open a letter series: the next "a." is the first.
        result = run("x «1.» go Gn 1:1 (cf. «a.» there). «a.» come Gn 1:2. «b.» walk Gn 1:3.")
        self.assertEqual(result["listing"], "0 | 1 [a b]")

    def test_counted_forms_are_not_senses(self):
        result = run("x Qal Pf. Gn 1:1; Impf. rarely «a.» יִהֲלֹךְ Je 9:3; usually «b.» (629 t.) as if fr. ילך.—"
                     "«1.» go Gn 1:2. «2.» come Gn 1:3.")
        self.assertEqual(verdict_of(result, "a."), ("text", "forms counted"))
        self.assertEqual(verdict_of(result, "b."), ("text", "forms counted"))


    def test_supr_after_what_it_cites_ends_the_citation(self):
        result = run("x «I.» first Gn 1:1, v. «Hiph.» supr. «II.» second Gn 1:2.")
        self.assertEqual(result["listing"], "0 | I | II")

    def test_v_supr_is_a_whole_citation(self):
        # BDB-720 "as sub 1 v. supr. b. made", BDB-3116 "v. infr. Pi. Pf.".
        result = run("x «1.» go Gn 1:1: «a.» on foot Gn 1:2, as sub 1 v. supr. «b.» by sea Gn 1:3.")
        self.assertEqual(result["listing"], "0 | 1 [a b]")


class StemTests(unittest.TestCase):
    def test_stems_head_their_forms(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2. «2.» come Gn 1:3. «Hiph.» Pf. Gn 1:4.")
        self.assertEqual(result["listing"], "0 | Qal [1 2] | Hiph")

    def test_a_dagger_and_a_count_before_the_forms(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1. †«Pi.» 2 ms. Gn 1:2. «Hiph.»:12 Pf. Gn 1:3.")
        self.assertEqual(result["listing"], "0 | Qal | Pi | Hiph")

    def test_a_stem_after_a_cue_or_inline(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1 (v. «Hiph.»); like «Pi.» in sense. «Niph.» Pf. Gn 1:2.")
        self.assertEqual(verdict_of(result, "Hiph."), ("reference", "stem after a cue"))
        self.assertEqual(verdict_of(result, "Pi.")[0], "reference")
        self.assertEqual(result["listing"], "0 | Qal | Niph")

    def test_a_stem_in_the_head_s_part_of_speech(self):
        result = run("x «vb. Pi.» denom.—«Pi.» Pf. Gn 1:1.")
        self.assertEqual(verdict_of(result, "Pi.", 0), ("text", "stem in the head's part of speech"))
        self.assertEqual(result["listing"], "0 | Pi")

    def test_a_stem_in_the_head_s_part_of_speech_beside_stem_headings_holds_the_entry(self):
        # BDB-8570: "vb. Niph." is never repeated and "Hiph." heads later: Niph.
        # may head its own section, so the entry stays flat.
        result = run("x «vb. Niph.» be esteemed, Dt 25:3. «Hiph.» treat with contempt, Pt. 1 S 2:3.")
        self.assertEqual(result["listing"], "0 | Hiph")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [{"at": 6, "label": "Niph."}])
        self.assertIn("stem in the head beside stem headings", outline.eligibility(result, False))
        # Repeated later, the head's stem names what its gloss is of.
        result = run("x «vb. Hiph.» ban.—«Hiph.» Pf. Dt 1:1. «Hoph.» Impf. Ex 1:1.")
        self.assertEqual(result["listing"], "0 | Hiph | Hoph")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        # A later stem that is cited, in an aside or under a note is no heading.
        for marked in ("x «vb. Pi.» refuse Ex 4:23; «Hiph.» infr.",
                       "x «vb. Pi.» refuse Ex 4:23 (some read «Hiph.» Pf. instead).",
                       "x «vb. Pi.» refuse;—«1.» reject Gn 1:1. Note.—On a different verb: «Hiph.» Pf. Ex 1:1."):
            self.assertEqual(run(marked)["lists"]["stemsInHeadBesideStems"], [], marked)
        # BDB-10792: the opening "Pa." has lost its bold.
        result = run("x «vb.» Pa. alarm, dismay;—Impf. Dn 4:16. «Hithpe.» hasten Dn 2:25. «Hithpa.» Pt. Dn 3:24.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [{"at": 6, "label": "Pa."}])
        # The opening stem is found before any bracketed mention, and with or without a period.
        result = run("x «vb.» Pa. alarm (cf. «vb. Niph.» Gn 9:9);—Impf. Dn 4:16. «Hithpe.» Pf. Dn 2:25.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [{"at": 6, "label": "Pa."}])
        result = run("x «vb.» Qal go;—Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [{"at": 6, "label": "Qal"}])
        result = run("x (cf. «vb. Niph.» Gn 9:9) «vb.» Pa. alarm;—Impf. Dn 4:16. «Hithpe.» Pf. Dn 2:25.")
        self.assertEqual([item["label"] for item in result["lists"]["stemsInHeadBesideStems"]], ["Pa."])
        # "vb.denom. Pi." run together; and the search stops at the first "vb.".
        result = run("x «vb.denom. Pi.» make;—Pf. Gn 1:1. «Pu.» Pt. Gn 1:2.")
        self.assertEqual([item["label"] for item in result["lists"]["stemsInHeadBesideStems"]], ["Pi."])
        result = run("x «vb.» go; cf. another «vb. Niph.» Gn 9:9;—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        # A bracket lost before ";—" does not hide the opening verb; a long stem spelling is read whole.
        result = run("x [etymology;—«vb. Niph.» walk;—Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual([item["label"] for item in result["lists"]["stemsInHeadBesideStems"]], ["Niph."])
        result = run("x «vb.» Hithpō‘leēl. go;—Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual([item["label"] for item in result["lists"]["stemsInHeadBesideStems"]], ["Hithpō‘leēl."])
        # Brackets as depth_at counts them; a cited verb is not the opening one.
        result = run("x [etymology) «vb. Niph.» walk;—Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual([item["label"] for item in result["lists"]["stemsInHeadBesideStems"]], ["Niph."])
        result = run("x verb. walk; cf. «vb. Niph.» of a related root;—«Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        # BDB-10034 opens with the stem itself; "vb. cf. Qal" cites.
        result = run("† 1. [שִׁלֵּשׁ]«Pi. denom.» do a third time;—Pf. Dt 19:3. «Pu.» Pt. Ec 4:12.")
        self.assertEqual([item["label"] for item in result["lists"]["stemsInHeadBesideStems"]], ["Pi."])
        result = run("x «vb.» cf. «Qal» infr.;—«Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        # BDB-7953: only "Pi." is bold, so the parser makes it the first heading;
        # it is still the opening stem, and not its own repeat.
        result = run("x vb. «Pi.» engrave (NH Pi. id.), 2 Ch 2:6. «Pu.» Pt. Ex 28:11.")
        self.assertEqual(result["listing"], "0 | Pi | Pu")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [{"at": 6, "label": "Pi."}])
        # BDB-10955 "vb. Pa. Haph.": every stem in the opening run is checked, so
        # Pa.'s repeat does not hide the opening Haph. promoted to a heading.
        result = run("x vb. Pa. «Haph.» declare;—«Pa.» Impf. Dn 2:4. «Haph.» Impf. Dn 2:6.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [{"at": 10, "label": "Haph."}])
        # The opening stem is on the head's printed line: a heading starting the
        # next paragraph is not it, after "vb." or after the headword.
        for marked in ("x vb.\n«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.",
                       "[שָׁמַד]\n«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2."):
            result = run(marked)
            self.assertEqual(result["listing"], "0 | Qal | Hiph", marked)
            self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [], marked)
        # A sentence-initial cue cites too ("Cf. vb. Niph.").
        result = run("x Cf. vb. Niph. of a related root;—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        # A bracketed mention of another verb's stem before the first heading is not the opening one.
        result = run("x «vb. Qal» go (cf. «vb. Niph.» Gn 9:9);—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        result = run("x vb. go (cf. «vb. Niph.» Gn 9:9);—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])
        # Only the opening head's stem: one in a later part-of-speech run is not.
        result = run("x vb.—«Qal» Pf. Gn 1:1. Cf. another «vb. Niph.» used of walking. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemsInHeadBesideStems"], [])

    def test_a_stem_section_starting_after_its_heading_holds_the_entry(self):
        # BDB-4238: "Niph." in the head's gloss is taken as the heading, and the
        # section's own start, "…)—Niph. pf.", reads as its repeat.
        # (Bold here, the head's "Hiph." heads its section too, so the later
        # "Hiph. Pf." after a full stop, Niph. between, is listed as well.)
        marked = "x vb. «Hiph.» deliver; «Niph.» intrans. (Ar. wide)—«Niph.» pf. Dt 33:29. «Hiph.» Pf. Ex 14:30."
        result = run(marked)
        self.assertEqual(result["lists"]["stemSectionsAfterHeading"],
                         [{"at": 47, "label": "Niph."}, {"at": 67, "label": "Hiph."}])
        self.assertIn("stem section after its heading", outline.eligibility(result, False))
        # The same when the stem and its first sense print in one bold run.
        result = run("x vb. «Hiph.» deliver; «Niph.» intrans. (Ar. wide)—«Niph. 1.» be saved Dt 33:29. «2.» be "
                     "delivered Is 45:17. «Hiph.» Pf. Ex 14:30.")
        self.assertEqual([item["label"] for item in result["lists"]["stemSectionsAfterHeading"]], ["Niph.", "Hiph."])
        # BDB-3901: a section starting after a full stop, another stem heading between.
        marked = ("x vb. Hiph. deliver; «Pi.» await (Ar. wait);—«Niph.» Pf. Ru 1:13. «Pi.» Pf. Gn 8:12. "
                  "«Hiph.» Pf. Ex 1:1.")
        result = run(marked)
        self.assertEqual([item["label"] for item in result["lists"]["stemSectionsAfterHeading"]], ["Pi."])
        # Not after an abbreviation, nor in brackets, nor with no heading between.
        for marked in ("x vb. Hiph. deliver; «Pi.» await (Ar. wait);—«Niph.» Pf. Ru 1:13 i.q. «Pi.» Pf. Gn 8:12. "
                       "«Hiph.» Pf. Ex 1:1.",
                       "x vb. Hiph. deliver; «Pi.» await (Ar. wait);—«Niph.» Pf. Ru 1:13 (cf. Gn 1:1. «Pi.» Pf. "
                       "Gn 8:12). «Hiph.» Pf. Ex 1:1.",
                       "x vb. Hiph. deliver; «Pi.» await Ru 1:13. «Pi.» Pf. Gn 8:12. «Hiph.» Pf. Ex 1:1."):
            self.assertEqual(run(marked)["lists"]["stemSectionsAfterHeading"], [], marked)
        # BDB-5893: a remark after a dash ("—Qal not in D.") starts no section.
        result = run("x vb.—«Qal» Pf. Gn 1:1.—«Qal» not in D. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemSectionsAfterHeading"], [])
        # The head's stem repeated where its section starts is the heading itself.
        result = run("x «vb. Hiph.» ban.—«Hiph.» Pf. Dt 1:1. «Hoph.» Impf. Ex 1:1.")
        self.assertEqual(result["lists"]["stemSectionsAfterHeading"], [])

    def test_a_stem_heading_s_start_is_routed_to_a_boundary_read(self):
        # Named once, its forms next: it starts where its section starts.
        result = run("x vb.—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["lists"]["stemBoundaryReads"], [])
        # A gloss first, or the stem named elsewhere (bold or not, bracketed
        # or not): a reader confirms the start. No eligibility reason.
        for marked in ("x vb.—«Qal» Pf. Gn 1:1. «Hiph.» make go Gn 1:2.",
                       "x vb. go (cf. Hiph.);—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2."):
            result = run(marked)
            self.assertEqual([item["label"] for item in result["lists"]["stemBoundaryReads"]], ["Hiph."], marked)
            self.assertEqual(outline.eligibility(result, False), [], marked)
        # A stem named inside "Qal/Hiph."; a gloss that only looks like a form
        # ("part the waters"); and stem headings below the top level (BDB-8365).
        for marked, routed in (
                ("x vb. go (Qal/Hiph. alike);—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.", ["Qal", "Hiph."]),
                ("x vb.—«Qal» Pf. Gn 1:1. «Hiph.» part the waters Gn 1:2.", ["Hiph."]),
                ("x vb.—«Qal» Pf. Gn 1:1. «Hiph.» Part the waters Gn 1:2.", ["Hiph."]),
                ("x vb. go (Qal-Hiph. alike);—«Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2.", ["Qal", "Hiph."]),
                # No verb before the stems (BDB-1030's noun), and forms derived
                # from elsewhere (BDB-3087).
                ("x n.f. town Jos 16:9; but rd. prob. «Hoph.» Pt. Jos 16:9.", ["Hoph."]),
                ("x vb.—«Qal» Pf. Gn 1:1. «Polel» Pt. fr. 1. חוּל Jb 1:1.", ["Polel"]),
                # Run on to "NH" (BDB-8283).
                ("x vb. go (NHPi.= BH);—«Qal» Pf. Gn 1:1. «Pi.» Pf. Gn 1:2.", ["Pi."]),
                # "Pₑ‘îl" (BDB-10846) is "Pe‘îl".
                ("x vb. go (cf. Pe‘îl);—«Pe.» Pf. Dn 1:1. «Pₑ‘îl» Pf. Dn 1:2.", ["Pₑ‘îl"]),
                ("x «A.» vb. go. «Qal» Pf. Gn 1:1. «B.» vb. come. «Qal» Pf. Gn 1:2.", ["Qal", "Qal"])):
            result = run(marked)
            self.assertEqual([item["label"] for item in result["lists"]["stemBoundaryReads"]], routed, marked)

    def test_a_cue_does_not_reach_across_a_printed_line(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1, Inf. abs.¶«Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["listing"], "0 | Qal | Hiph")
        # The plain-label proof sees the same boundary: "—1." after it is recovered.
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2, Inf. abs.¶«Hiph.» Pf. Gn 1:3;—1. make go Gn 1:4. "
                     "«2.» bring Gn 1:5.")
        self.assertEqual(result["listing"], "0 | Qal [1] | Hiph [1 2]")
        # Nor does a citation cue: "cf." ending a paragraph cites nothing in the next.
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2, cf.¶«Hiph.» Pf. Gn 1:3;—1. make go Gn 1:4. "
                     "«2.» bring Gn 1:5.")
        self.assertEqual(result["listing"], "0 | Qal [1] | Hiph [1 2]")

    def test_a_prose_cue_word_ending_a_sentence_cues_nothing(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1. a different root is sometimes supposed. «Hiph.» Pf. Gn 1:2.")
        self.assertEqual(result["listing"], "0 | Qal | Hiph")
        # "abs." and "Inf. abs." cue nothing (BDB-7895's "Inf. abs. Pi‘lēl" is a print reading).
        for marked in ("x vb.—«Qal» Pf. Gn 1:1, used abs. «Hiph.» Impf. Gn 1:2.",
                       "x vb.—«Qal» Pf. Gn 1:1, used only as Inf. abs. «Hiph.» Pf. Gn 1:2."):
            self.assertEqual(run(marked)["listing"], "0 | Qal | Hiph", marked)

    def test_a_stem_named_in_a_sentence_is_mentioned(self):
        # BDB-3976, BDB-3991, BDB-2391, BDB-8812, BDB-8982, BDB-6145, BDB-9932.
        for marked, stem in (("x «vb.» assumed in Thes to expl. «Hiph.» הֵימִיר Je 2:11.", "Hiph"),
                             ("x Qr, must mean foundations; Kt perhaps intends «Pu.» Pt. founded.", "Pu"),
                             ("x «vb.» only «Qal» or «Hiph.» Impf. Gn 1:1.", "Hiph"),
                             ("x «n.» seeing Gn 16:13. Jb 7:8 is «Qal» Pt. sf.", "Qal"),
                             ("x LXX and most mod. to explain «Hithpō‘.» Pt. Jb 1:1.", "Hithp"),
                             ("x (Ar. id.);—for supposed «Hiph.» Inf. sf. Is 33:1.", "Hiph"),
                             ("x Klo Kit; but probably «Pi.» Pt. as v:19.", "Pi")):
            self.assertNotIn(stem, run(marked)["listing"], marked)

    def test_a_repeated_stem_is_a_mention(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1. «Niph.» Pf. Gn 1:2;—= «Qal» Gn 1:3. «Hiph.» Pf. Gn 1:4.")
        self.assertEqual(result["listing"], "0 | Qal | Niph | Hiph")

    def test_a_repeated_stem_at_a_clause_start(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1. «Niph.» Pf. Gn 1:2. «Qal» Pf. Gn 1:3 here. «Hiph.» Pf. Gn 1:4.")
        self.assertEqual(verdict_of(result, "Qal", 1), ("text", "repeated stem"))
        self.assertEqual(result["listing"], "0 | Qal | Niph | Hiph")

    def test_a_stem_and_its_first_sense_in_two_runs(self):
        result = run("x vb.—«Pe.» «1.» pay reverence Dn 3:12. «2.» serve Dn 7:14.")
        self.assertEqual(result["listing"], "0 | Pe [1 2]")

    def test_a_cited_stem_is_not_proved_by_a_restart(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2. «2.» come Gn 1:3 (yet cf.√«Hiph.» supr.). Pual Impf. "
                     "Gn 1:4;—«1.» be gone Gn 1:5.")
        self.assertEqual(verdict_of(result, "Hiph.")[0], "reference")
        self.assertEqual(result["lists"]["stemsByRestart"], [])
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2. «2.» come Gn 1:3, the «Hiph.» supr. here. «1.» be gone.")
        self.assertEqual(result["lists"]["stemsByRestart"], [])
        self.assertNotIn("Hiph", result["listing"])
        result = run("x vb.—«Qal» Pf. Gn 1:1. Pf. v. √«Hiph.» Gn 1:2.")
        self.assertEqual(verdict_of(result, "Hiph."), ("reference", "stem after a cue"))

    def test_a_stem_mentioned_before_a_label(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2. «Niph.» Pf. Je 12:11;—= «Qal: 1.» be desolated Lv 26:22. "
                     "«2.» be appalled Je 4:9.")
        self.assertEqual(result["listing"], "0 | Qal [1] | Niph [1 2]")
        record = next(record for record in result["labels"] if record["label"] == "Qal 1.")
        self.assertEqual(record["parts"], ["text (stem mentioned)", "sense"])

    def test_a_plain_stem_after_a_dash_is_a_correction(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2. «2.» come Gn 1:3. «Hiph.» Pf. Gn 1:4;—1. make go "
                     "Gn 1:5. «2.» bring Gn 1:6.")
        self.assertEqual(result["listing"], "0 | Qal [1 2] | Hiph [1 2]")
        self.assertEqual([item["label"] for item in result["lists"]["plainForBold"]], ["1."])
        result = run("x (Ar. id.)—Qal Pf. Gn 1:1;—«1.» go Gn 1:2. «Pi.» Pf. Gn 1:3.")
        self.assertEqual(result["listing"], "0 | Qal [1] | Pi")
        self.assertEqual([item["label"] for item in result["lists"]["plainForBold"]], ["Qal"])
        result = run("x vb. (Ar. id.). Qal Pf. Gn 1:1. «Pi.» Pf. Gn 1:3.")
        self.assertEqual(result["lists"]["plainForBold"], [])


    def test_a_stem_after_infr_heads(self):
        # BDB-1214: "v. בֹּכִים infr." ends a citation; "Pi." heads its forms.
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2, v. בֹּכִים infr. «Pi.» Pt. fs. Gn 1:3;—«1.» weep Gn 1:4.")
        self.assertEqual(result["listing"], "0 | Qal [1] | Pi [1]")

    def test_a_stem_after_exc_is_cited_and_no_restart_proves_it(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—«1.» go Gn 1:2. «2.» come Gn 1:3, exc. «Hiph.» 9 t. there. "
                     "«1.» be gone Gn 1:4.")
        self.assertEqual(verdict_of(result, "Hiph."), ("reference", "stem after a cue"))
        self.assertEqual(result["lists"]["stemsByRestart"], [])
        self.assertNotIn("Hiph", result["listing"])


    def test_an_italic_orphan_at_a_clause_start_is_unsettled(self):
        result = run("x «1.» go Gn 1:1. (‹b›) on water Gn 1:2.")
        self.assertEqual(verdict_of(result, "(b)"), ("unsettled", "orphan"))


class HeadTests(unittest.TestCase):
    def test_a_numbered_gloss_summary_is_head_text(self):
        result = run("x «n.f.» «1.» finger; «2.» toe;—«1.» finger Dn 5:5. «2.» toe Dn 2:41.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual(len(result["lists"]["summaryLists"]), 1)
        self.assertEqual(result["headChildren"], 0)

    def test_a_label_cited_after_a_hebrew_word_does_not_set_the_head_s_rank(self):
        result = run("x n.f.—«a.» lewdness Gn 1:1. «b.» fornication Gn 1:2, cf. זָנָה «3.»")
        self.assertEqual(result["listing"], "0 | a | b")

    def test_an_etymology_s_own_numbering(self):
        result = run("x (Moab. id.; origin dub.: «1.» acc. to Ts; «2.» acc. to Ph) part.:—«1.» it includes Gn 1:1. "
                     "«2.» instances Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual(verdict_of(result, "1.", 0), ("reference", "inside brackets"))

    def test_a_dash_closes_a_lost_bracket(self):
        result = run("x vb. (Aram. אֲנַק—«Qal» Impf. Je 51:52. «Niph.» id. Impf. Ez 26:15.")
        self.assertEqual(result["listing"], "0 | Qal | Niph")
        self.assertEqual(result["lists"]["unclosedBrackets"], [])


    def test_a_label_with_no_text_sets_no_head_rank(self):
        result = run("x n.f.—«a.» first Gn 1:1. «b.» second Gn 1:2. «1.»")
        self.assertEqual(verdict_of(result, "1."), ("reference", "no text of its own"))
        self.assertEqual(result["listing"], "0 | a | b")
        self.assertEqual(result["headChildren"], 0)


    def test_a_reference_under_a_label_gives_it_no_text(self):
        result = run("x n.f.—«a.» first Gn 1:1; «b.» second Gn 1:2. «1.» «c.» above")
        self.assertEqual(verdict_of(result, "1."), ("reference", "no text of its own"))
        self.assertEqual(result["listing"], "0 | a | b")


class FreeRankTests(unittest.TestCase):
    def test_bracketed_numbers_open_below_the_open_sense(self):
        result = run("x «1.» go Gn 1:1: (1) on foot Gn 1:2; (2) by sea Gn 1:3. «2.» come Gn 1:4.")
        self.assertEqual(result["listing"], "0 | 1 [(1) (2)] | 2")

    def test_a_bracketed_sentence_ends_a_clause(self):
        result = run("x «1.» go Gn 1:1: (1) on foot Gn 1:2; (2) by sea Gn 1:3. (It is rare.) (3) by air Gn 1:4.")
        self.assertEqual(result["listing"], "0 | 1 [(1) (2) (3)]")

    def test_paren_roman_one_is_a_correction(self):
        result = run("x «1.» go Gn 1:1: (I) on foot Gn 1:2; (2) by sea Gn 1:3. «2.» come Gn 1:4.")
        self.assertEqual(result["listing"], "0 | 1 [(1) (2)] | 2")
        self.assertEqual(result["tree"][1]["senses"][0]["read"], "(1)")
        self.assertEqual(len(result["lists"]["parenRomanForNumber"]), 1)

    def test_a_bracketed_number_mid_clause_is_text(self):
        result = run("x «1.» go Gn 1:1, Ges§ 86 (1) here; (2) by sea. «2.» come.")
        self.assertEqual(verdict_of(result, "(1)"), ("text", "bracketed number mid-clause"))

    def test_capitals_open_under_a_stem(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1. «Hiph. A.» Pf. Gn 1:2;—«1.» rest Gn 1:3. «B.» Pf. Gn 1:4;—«1.» lay Gn 1:5.")
        self.assertEqual(result["listing"], "0 | Qal | Hiph [A [1] B [1]]")

    def test_a_printed_alpha_opens_a_greek_series(self):
        result = run("x «1.» go Gn 1:1: (α) on foot Gn 1:2; (β) by sea Gn 1:3. «2.» come Gn 1:4.")
        self.assertEqual(result["listing"], "0 | 1 [(α) (β)] | 2")
        self.assertEqual(len(result["lists"]["greekOpened"]), 1)

    def test_an_italic_a_before_beta_is_alpha(self):
        result = run("x «1.» go Gn 1:1: «a.» on foot: (‹a›) slowly Gn 1:2; (β) fast Gn 1:3. «b.» by sea.")
        self.assertEqual(result["listing"], "0 | 1 [a [(a) (β)] b]")
        self.assertEqual(len(result["lists"]["alphaAsA"]), 1)
        self.assertEqual(len(result["lists"]["alphaAgainstA"]), 1)

    def test_a_summary_list_restarts_after_a_dash(self):
        result = run("x «1.» go: «a.» old man, «b.» elder;—«a.» old man Gn 1:1. «b.» elder Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 [a b]")
        self.assertEqual(result["lists"]["summaryLists"][0]["earlier"], ["a.", "b."])
        result = run("x n.m.: «1.» rod. «2.» tribe;—abs. Gn 49:10;—† «1.» rod Ex 21:20. «2.» tribe Gn 49:16.")
        self.assertEqual(result["listing"], "0 | 1 | 2")

    def test_a_label_s_part_above_a_hold_releases_it(self):
        result = run("x «1.» go: «a.» on foot Gn 1:1. «b.» by sea Gn 1:2. «b.» again Gn 1:3. «2. a.» come Gn 1:4.")
        self.assertEqual(result["listing"], "0 | 1 [a b [?b]] | 2 [a]")

    def test_a_free_rank_orphan_holds_at_its_own_level(self):
        result = run("x «1.» go: «A.» on foot Gn 1:1. «C.» by sea Gn 1:2. «2.» come Gn 1:3.")
        self.assertEqual(result["listing"], "0 | 1 [A [?C]] | 2")

    def test_a_free_rank_series_is_held_below_an_unsettled_label(self):
        result = run("x «1.» go Gn 1:1. «2.» come Gn 1:2. «2.» walk Gn 1:3: (1) on foot; (2) by sea.")
        self.assertEqual(result["listing"], "0 | 1 | 2 [?2 ?(1) ?(2)]")


    def test_the_next_of_a_series_above_a_hold_releases_it(self):
        result = run("x «1.» go Gn 1:1: (1) here Gn 1:2; «b.» orphan Gn 1:3. (2) there Gn 1:4. «2.» come Gn 1:5.")
        self.assertEqual(verdict_of(result, "(2)"), ("sense", None))
        self.assertEqual(result["listing"], "0 | 1 [(1) [?b] (2)] | 2")


    def test_a_cited_beta_infers_no_alpha(self):
        result = run("x «1.» go Gn 1:1: (‹a›) red Gn 1:2, see (β) above. (‹b›) blue Gn 1:3.")
        self.assertEqual(result["lists"]["alphaAsA"], [])
        self.assertEqual(result["listing"], "0 | 1 [(a) (b)]")


    def test_a_repeated_bracketed_number_holds_its_siblings(self):
        result = run("x «1.» root Gn 1:1: (1) first Gn 1:2; (2) second Gn 1:3. (2) repeated Gn 1:4. (3) third Gn 1:5.")
        self.assertEqual(verdict_of(result, "(3)"), ("unsettled", "contained"))

    def test_a_bracketed_beta_infers_no_alpha(self):
        result = run("x «1.» first Gn 1:1: (‹a›) red Gn 1:2 (compare (β) elsewhere); (‹b›) blue Gn 1:3.")
        self.assertEqual(result["lists"]["alphaAsA"], [])
        self.assertEqual(result["listing"], "0 | 1 [(a) (b)]")


class PrintReadingTests(unittest.TestCase):
    def outline_of(self, marked, key):
        item, annotations = entry(marked, key=key)
        return outline.outline(item, outline.entry_text(item), annotations)

    def test_an_article_reading_drops_the_label(self):
        # BDB-4189 "n.f. (a) possession": the article (p. 440).
        marked = "x «n.f.» (a) possession, inheritance;—abs. Dt 2:5."
        self.assertEqual(self.outline_of(marked, "BDB-4189")["listing"], "0")
        self.assertEqual(self.outline_of(marked, "BDB-1")["listing"], "0 | (a)")

    def test_a_chi_reading_is_a_correction(self):
        # BDB-472 "(χ) in poetry" is "(c)" in print (p. 39).
        marked = "x «a.» ‹(a)› with a verb Gn 1:1. ‹(b)› without a verb Gn 1:2. (χ) in poetry Gn 1:3. «b.» once."
        result = self.outline_of(marked, "BDB-472")
        self.assertEqual(result["listing"], "0 | a [(a) (b) (c)] | b")
        self.assertEqual([item["label"] for item in result["lists"]["greekForLetter"]], ["(χ)"])
        self.assertEqual(self.outline_of(marked, "BDB-1")["listing"], "0 | a [(a) (b)] | b")

    def test_a_mention_reading_drops_the_stem(self):
        # BDB-7895 "Inf. abs. Pi‘lēl (Ges§ 56)": the stem names the form (p. 831).
        marked = "x (Baer), Inf. abs. «Pi‘lēl» (Ges§ 56) from פָּרַש."
        self.assertEqual(self.outline_of(marked, "BDB-7895")["listing"], "0")
        self.assertEqual(self.outline_of(marked, "BDB-1")["listing"], "0 | Pi‘lēl")
        # Dropped before the plain-label recovery, the mention bounds no stem's
        # window there: the plain "1." after it is not read as a lost bold "1.".
        marked = "x «Qal» go;—«1.» walk Gn 1:1, Inf. abs. «Pi‘lēl» (Ges§ 56);—1. tread Gn 1:2. «2.» run Gn 1:3."
        self.assertEqual(self.outline_of(marked, "BDB-7895")["lists"]["plainForBold"], [])
        self.assertEqual(len(self.outline_of(marked, "BDB-1")["lists"]["plainForBold"]), 1)

    def test_a_spelling_reading_keeps_the_stem_as_printed(self):
        # BDB-1734 "—Qal. Pf.": the print has the period (p. 158).
        # Only that heading: a "Hitph." beside it stays a candidate.
        marked = "x vb. so AV RV;—«Qal.» Pf. Gn 1:1; «Hitph.» Pf. Gn 1:2."
        result = self.outline_of(marked, "BDB-1734")
        self.assertEqual([item["label"] for item in result["lists"]["stemSpellings"]], ["Hitph."])
        self.assertEqual(result["listing"], "0 | Qal | Hitph")
        self.assertEqual([item["label"] for item in self.outline_of(marked, "BDB-1")["lists"]["stemSpellings"]],
                         ["Qal.", "Hitph."])

    def test_a_reading_whose_passage_is_not_found_once_stops(self):
        with self.assertRaises(ValueError):
            self.outline_of("x «n.f.» possession.", "BDB-4189")
        with self.assertRaises(ValueError):
            self.outline_of("x «n.f.» (a) possession; «2.» n.f. (a) possession.", "BDB-4189")


class CorrectionTests(unittest.TestCase):
    def test_a_stem_heading_spelt_as_the_print_never_spells_it(self):
        # Batch-4 reads: "Qa1", "Pie1", "Paul", "Poïlel" (Po‘lel), "Niph" without
        # its period, and "Qal." with one.
        result = run("x vb.—«Qa1» Pf. Gn 1:1. «Niph» Pf. Gn 1:2. «Pie1» Pf. Gn 1:3. «Paul» Pf. Gn 1:4. "
                     "«Poïlel» Pf. Gn 1:5. «Hiph.» Pf. Gn 1:6.")
        self.assertEqual([item["label"] for item in result["lists"]["stemSpellings"]],
                         ["Qa1", "Niph", "Pie1", "Paul", "Poïlel"])
        self.assertIn("correction candidate", outline.eligibility(result, False))
        result = run("x vb.—«Qal.» Pf. Gn 1:1. «Hitph.» Pf. Gn 1:2. «Hilph.» Pf. Gn 1:3. «Po‘1.» Pf. Gn 1:4.")
        self.assertEqual([item["label"] for item in result["lists"]["stemSpellings"]],
                         ["Qal.", "Hitph.", "Hilph.", "Po‘1."])
        # A split "Pe‘ al‘ al" (BDB-3195) and "Nithp" without its period.
        result = run("x vb.—«Pe‘» al‘ al Pf. Dn 1:1. «Nithp» Pf. Dn 1:2. «Pō‘.» Pf. Dn 1:3. «Hithpo’l» Pf. Dn 1:4. "
                     "«Pe‘îl» Pf. Dn 1:5.")
        self.assertEqual([item["label"] for item in result["lists"]["stemSpellings"]], ["Pe‘", "Nithp", "Hithpo’l"])
        result = run("x vb.—«Pe’» Pf. Dn 1:1. «Hithpo‘l.» Pf. Dn 1:2.")
        self.assertEqual([item["label"] for item in result["lists"]["stemSpellings"]], ["Pe’"])
        # BDB-8992 "Hithpō‘leēl", BDB-9423 "Pôl‘el", "Pil" and "Pu‘l" without periods;
        # "Pil." and "Po‘lel" as printed.
        result = run("x vb.—«Hithpō‘leēl» Pt. Pr 13:7. «Pôl‘el» Pf. Gn 1:1. «Pil» Pf. Gn 1:2. «Pu‘l» Pf. Gn 1:3. "
                     "«Pil.» Pf. Gn 1:4. «Po‘lel» Pf. Gn 1:5. «Poe‘l» Pf. Gn 1:6.")
        self.assertEqual([item["label"] for item in result["lists"]["stemSpellings"]],
                         ["Hithpō‘leēl", "Pôl‘el", "Pil", "Pu‘l", "Poe‘l"])
        # BDB-5637: a stem straight after a cited Hebrew word names that word's stem.
        self.assertEqual(run("x מֹרֶה v. ירה «Hiph.» Pt., and II. מוֺרֶה.")["listing"], "0")
        self.assertEqual(run("x vb. v. בֹּכִים infr. «Pi.» Pt. Gn 1:1.")["listing"], "0 | Pi")
        # Only a stem: a letter there can be the entry's own (BDB-3765 "e.").
        self.assertEqual(run("x «a.» go Gn 1:1. «b.» come Gn 1:2 v. נבל «c.» sit Gn 1:3.")["listing"], "0 | a | b | c")
        # As printed: "Qal", the abbreviations with their periods, "Pe‘îl", "Po‘lel".
        result = run("x vb.—«Qal» Pf. Gn 1:1. «Niph.» Pf. Gn 1:2. «Pe‘îl» Pf. Gn 1:3. «Po‘lel» Pf. Gn 1:4.")
        self.assertEqual(result["lists"]["stemSpellings"], [])
        self.assertNotIn("correction candidate", outline.eligibility(result, False))

    def test_a_missing_period(self):
        result = run("x «1.» go Gn 1:1. «2» come Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual(result["lists"]["missingPeriods"][0]["applied"], True)

    def test_l_for_one_and_one_for_l(self):
        result = run("x n.m.—«l.» wealth Ps 112:3. «2.» enough Pr 30:15.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        letters = " ".join(f"«{letter}.» of it Gn 1:{number}." for number, letter in enumerate("abcdefghijk", 1))
        result = run(f"x «1.» sound: {letters} «1.» flame Jo 2:5. «m.» millstones Je 25:10.")
        self.assertEqual(result["listing"], "0 | 1 [a b c d e f g h i j k l m]")
        self.assertEqual(result["tree"][1]["senses"][11]["read"], "l.")

    def test_one_for_roman_one(self):
        result = run("x n.m.—«1.» sg. speech: «1.» of men Gn 1:1. «2.» of God Gn 1:2. «II.» pl. words: «1.» of men.")
        self.assertEqual(result["listing"], "0 | I [1 2] | II [1]")
        self.assertEqual(result["lists"]["oneMisread"][0]["label"], "1.")

    def test_roman_one_for_one(self):
        result = run("x n.m.—«I.» speech Gn 1:1. «2.» word Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")

    def test_an_unclosed_bracket(self):
        result = run("x «1.» go Ho 7:12 (of י, Ez 12:13. «2.» come Gn 1:2. «3.» walk (Gn 1:3).")
        self.assertEqual(result["listing"], "0 | 1 | 2 | 3")
        self.assertEqual([item["label"] for item in result["lists"]["unclosedBrackets"]], ["2."])

    def test_a_plain_first_label_after_a_dash(self):
        result = run("x prep.:—1. with verbs Gn 1:1. «2.» out of Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        self.assertEqual([item["label"] for item in result["lists"]["plainForBold"]], ["1."])

    def test_a_hebrew_letter_for_a_letter(self):
        result = run("x «1.» go: «a.» be excluded Ezr 10:8. ב: be set apart 1 Ch 23:13.")
        self.assertEqual(result["listing"], "0 | 1 [a b]")
        self.assertEqual(result["tree"][1]["senses"][1]["read"], "b.")

    def test_italic_for_bold_is_listed_not_applied(self):
        result = run("x «1.» go Gn 1:1. «a.» come Gn 1:2. ‹b.› walk Gn 1:3.")
        self.assertEqual(result["listing"], "0 | 1 [a]")
        self.assertEqual(len(result["lists"]["italicForBold"]), 1)


    def test_plain_for_bold_takes_its_proof_from_its_own_stem(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—1. gloss Gn 1:2. «Hiph.» Pf. Gn 1:3;—«2.» sense Gn 1:4.")
        self.assertEqual(result["lists"]["plainForBold"], [])
        result = run("x vb.—«Qal» Pf. Gn 1:1;—1. gloss Gn 1:2; «2.» more Gn 1:3. «Hiph.» Pf. Gn 1:4;—«1.» sense Gn 1:5.")
        self.assertEqual(result["listing"], "0 | Qal [1 2] | Hiph [1]")
        self.assertEqual(len(result["lists"]["plainForBold"]), 1)


    def test_plain_for_bold_proof_stops_at_a_restored_stem(self):
        result = run("x vb.—«Qal» Pf. Gn 1:1;—1. gloss Gn 1:2.—Hiph. Pf. Gn 1:3;—«2.» sense Gn 1:4.")
        self.assertEqual([item["label"] for item in result["lists"]["plainForBold"]], ["Hiph."])


class ParagraphTests(unittest.TestCase):
    def test_a_note_after_the_outline_is_a_paragraph(self):
        result = run("x «1.» go Gn 1:1. «2.» come Gn 1:2. ‹Note› I.—In Gn 20:13 so. ‹Note› 2.—Thus (‹a›) here; "
                     "(‹b›) there.")
        self.assertEqual(result["listing"], "0 | 1 | 2 | ¶ | ¶ [(a) (b)]")
        self.assertEqual([piece["path"] for piece in result["pieces"]][3:],
                         [("¶1",), ("¶2",), ("¶2", "(a)"), ("¶2", "(b)")])

    def test_a_note_mid_outline_is_the_open_sense_s_text(self):
        result = run("x «1.» go Gn 1:1. Note.—so read. «2.» come Gn 1:2.")
        self.assertEqual(result["listing"], "0 | 1 | 2")
        result = run("x «1.» go: «A.» on foot Gn 1:1. «B.» by sea Gn 1:2. Note.—so read. «C.» by air Gn 1:3.")
        self.assertEqual(result["listing"], "0 | 1 [A B C]")


    def test_a_label_with_no_text_does_not_continue_past_a_note(self):
        result = run("x «1.» go Gn 1:1: «a.» first Gn 1:2; «b.» second Gn 1:3. Note.—there is a note Gn 1:4; «c.»")
        self.assertEqual(result["listing"], "0 | 1 [a b] | ¶")

    def test_senses_under_a_note_are_a_level_down(self):
        result = run("x «1.» go Gn 1:1. «2.» come Gn 1:2. Note.—there is a note: (1) one Gn 1:4; (2) two Gn 1:5.")
        self.assertEqual(result["listing"], "0 | 1 | 2 | ¶ [(1) (2)]")
        self.assertEqual(result["depth"], 2)


    def test_a_mid_clause_number_does_not_stop_the_note_lookahead(self):
        result = run("x «1.» first Gn 1:1; «2.» second Gn 1:2. Note.—a note discussing point (1) again. «3.» third Gn 1:3.")
        self.assertEqual(result["listing"], "0 | 1 | 2 | 3")


class GateTests(unittest.TestCase):
    TEXT = "x vb.—«1.» go Gn 1:1, Gn 1:2. «2.» come Gn 1:3."

    def setUp(self):
        self.item, _ = entry(self.TEXT)
        self.text = outline.entry_text(self.item)
        start = self.text.index("Gn 1:1, Gn 1:2. 2.")
        self.annotations = [
            {"type": "scripture", "start": start, "end": start + 6, "text": "Gn 1:1", "data": {"sv": 1001001}},
            # One across two senses (through the label "2."), as a split must handle.
            {"type": "emphasis", "start": start + 8, "end": self.text.index("come") + 4,
             "text": self.text[start + 8:self.text.index("come") + 4], "data": {"style": "italic"}},
        ]
        self.result = outline.outline(self.item, self.text, self.annotations)

    def problems(self, built=None, dropped=None, reference=None):
        reference = copy.deepcopy(self.annotations) if reference is None else reference
        if built is None:
            built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        return outline.annotation_problems(self.text, self.result, reference, built, dropped, self.annotations)

    def test_a_clean_split(self):
        self.assertEqual(outline.partition_problems(self.text, self.result), [])
        problems, fates = self.problems()
        self.assertEqual(problems, [])
        self.assertEqual(fates, {"kept": 1, "label": 0, "cut": 1})

    def test_pieces_must_be_copies(self):
        built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        number = next(index for index, items in enumerate(built) if items)
        reference = copy.deepcopy(self.annotations)
        built[number][0]["data"] = self.annotations[built[number][0]["source"]]["data"]
        problems, _ = outline.annotation_problems(self.text, self.result, reference, built, dropped, self.annotations)
        self.assertTrue(any("not a copy" in problem for problem in problems))

    def test_the_gate_compares_against_a_copy(self):
        # Changing a flat annotation while splitting shows against the copy.
        reference = copy.deepcopy(self.annotations)
        self.annotations[0]["data"]["sv"] = 9
        built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        problems, _ = outline.annotation_problems(self.text, self.result, reference, built, dropped, self.annotations)
        self.assertTrue(any("type and data" in problem for problem in problems))

    def test_offsets_and_sources_must_be_integers(self):
        built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        number = next(index for index, items in enumerate(built) if items)
        built[number][0]["source"] = True
        self.assertTrue(self.problems(built, dropped)[0])
        built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        built[number][0]["start"] = float(built[number][0]["start"])
        self.assertTrue(any("out of its sense's text" in problem for problem in self.problems(built, dropped)[0]))
        result = copy.deepcopy(self.result)
        result["pieces"][1]["end"] = float(result["pieces"][1]["end"])
        self.assertTrue(any("not an integer" in problem for problem in outline.partition_problems(self.text, result)))

    def test_equal_paths_are_refused(self):
        result = copy.deepcopy(self.result)
        result["pieces"][2]["path"] = result["pieces"][1]["path"]
        self.assertIn("two senses at 1.", outline.partition_problems(self.text, result))

    def test_a_lost_or_doubled_annotation(self):
        built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        number = next(index for index, items in enumerate(built) if items)
        lost = [items[:] for items in built]
        lost[number] = []
        self.assertTrue(any("lost" in problem or "not covered" in problem for problem in self.problems(lost, dropped)[0]))
        doubled = [items[:] for items in built]
        doubled[number] = doubled[number] + [copy.deepcopy(doubled[number][0])]
        self.assertTrue(self.problems(doubled, dropped)[0])

    def test_an_annotation_cut_within_one_sense(self):
        # The scripture "Gn 1:1" lies in one sense: two pieces of it there
        # cover its span but are a cut no label explains.
        built, dropped = outline.sense_annotations(self.text, self.result, self.annotations)
        number, item = next((index, piece) for index, items in enumerate(built) for piece in items
                            if piece["source"] == 0)
        first, second = copy.deepcopy(item), copy.deepcopy(item)
        first["end"] = second["start"] = item["start"] + 2
        first["text"], second["text"] = item["text"][:2], item["text"][2:]
        cut = [items[:] for items in built]
        cut[number] = [first, second] + [piece for piece in built[number] if piece is not item]
        self.assertIn("annotation 0 cut within one sense", self.problems(cut, dropped)[0])

    def test_an_unlabelled_sense_s_text_kept(self):
        result = copy.deepcopy(self.result)
        head = result["pieces"][0]
        head["labelEnd"] = head["textStart"] = head["textEnd"]
        self.assertTrue(outline.partition_problems(self.text, result))

    def test_a_partition_that_doesn_t_join(self):
        result = copy.deepcopy(self.result)
        result["pieces"][1]["end"] -= 1
        self.assertTrue(outline.partition_problems(self.text, result))

    def test_the_audit_refuses_to_write_over_its_inputs(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / outline.AUDIT_FILE
            model.write_text(json.dumps({"entries": []}))
            lexicon = Path(folder) / "lexicon.json"
            lexicon.write_text(json.dumps({"entries": []}))
            code = outline.main(["--model", str(model), "--lexicon", str(lexicon), "--output", folder,
                                 "--no-open-scriptures"])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(model.read_text()), {"entries": []})


class LoadTests(unittest.TestCase):
    def test_load_applies_the_ledger_to_a_lexicon_converted_with_it(self):
        import hashlib
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            model, lexicon, ledger = folder / "model.json", folder / "lexicon.json", folder / "ledger.json"
            item, _ = entry("x «1» go Gn 1:1.", key="BDB-1")
            model.write_text(json.dumps({"entries": [item]}))
            lexicon.write_text(json.dumps({"entries": []}))
            ledger.write_text(json.dumps({"corrections": [
                {"entry": "BDB-1", "before": "x 1", "from": "", "after": " go", "to": ".", "class": "missingPeriods",
                 "page": 1, "column": "left", "reader": "test", "confidence": "high"}]}))
            supplied = folder / "supplements.json"
            supplied.write_text(json.dumps({"gaps": []}))
            report = folder / "lexicon_report.json"
            def sha(path):
                return hashlib.sha256(path.read_bytes()).hexdigest()
            glosses = folder / "confirmed_heads.json"
            patched = mock.patch.object(outline, "GLOSSES_FILE", glosses)
            patched.start()
            self.addCleanup(patched.stop)
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger), "supplementsSha256": sha(supplied)}))
            loaded, _ = outline.load(model, lexicon, ledger, supplied)
            self.assertEqual(loaded["entries"][0]["text"], "x 1. go Gn 1:1.")
            # A filled gap goes in after the ledger.
            supplied.write_text(json.dumps({"gaps": [{"id": "BDB-1/1", "entry": "BDB-1", "before": "Gn 1:1.", "after": "",
                                                      "text": ["more"], "join": {"before": " ", "after": ""},
                                                      "reads": {"A": "a", "B": "b", "compared": "agree"},
                                                      "cites": []}]}))
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger),
                                          "supplementsSha256": sha(supplied)}))
            loaded, _ = outline.load(model, lexicon, ledger, supplied)
            self.assertEqual(loaded["entries"][0]["text"], "x 1. go Gn 1:1. more")
            # The supplements changed since: refused.
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger),
                                          "supplementsSha256": "0" * 64}))
            with self.assertRaisesRegex(ValueError, "again"):
                outline.load(model, lexicon, ledger, supplied)
            supplied.write_text(json.dumps({"gaps": []}))
            # The whole document, and the digest of its bytes as written.
            lexicon.write_text(json.dumps({"meta": {"id": "bdb"}, "entries": []}, indent=3))
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger), "supplementsSha256": sha(supplied)}))
            _, document, digest = outline.load_inputs(model, lexicon, ledger, supplied)
            self.assertEqual((document, digest), ({"meta": {"id": "bdb"}, "entries": []}, sha(lexicon)))
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": "0" * 64, "supplementsSha256": sha(supplied)}))
            # …or with other confirmed glosses (bdb_aquifer_gloss) than stand now
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger),
                                          "supplementsSha256": sha(supplied)}))
            outline.load(model, lexicon, ledger, supplied)
            import bdb_aquifer_gloss as gloss
            glosses.write_text(gloss.dumps({"inputs": gloss.inputs(sha(ledger), sha(supplied)), "heads": {}}))
            with self.assertRaisesRegex(ValueError, "confirmed_heads.json as they stand"):
                outline.load(model, lexicon, ledger, supplied)
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger),
                                          "supplementsSha256": sha(supplied), "glossesSha256": sha(glosses)}))
            outline.load(model, lexicon, ledger, supplied)
            # …and refused once the reads move on (a read withdrawn) though lexicon and verdicts match
            glosses.write_text(gloss.dumps({"inputs": dict(gloss.inputs(sha(ledger), sha(supplied)), readsSha256="0" * 64),
                                            "heads": {}}))
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": sha(ledger),
                                          "supplementsSha256": sha(supplied), "glossesSha256": sha(glosses)}))
            with self.assertRaisesRegex(ValueError, "run scripts/bdb_aquifer_gloss.py again"):
                outline.load(model, lexicon, ledger, supplied)
            # …and refused when regenerated between reads: the bytes hashed are the bytes checked
            stale, fresh = glosses.read_bytes(), gloss.dumps({"inputs": gloss.inputs(sha(ledger), sha(supplied)),
                                                              "heads": {}}).encode("utf-8")
            real, seen = Path.read_bytes, []
            def regenerated(path):
                if path == glosses:
                    seen.append(path)
                    return stale if len(seen) == 1 else fresh
                return real(path)
            with mock.patch.object(Path, "read_bytes", regenerated):
                with self.assertRaisesRegex(ValueError, "run scripts/bdb_aquifer_gloss.py again"):
                    outline.load(model, lexicon, ledger, supplied)
            glosses.unlink()
            # A lexicon converted with another ledger, or changed since, stops the load.
            report.write_text(json.dumps({"lexiconSha256": sha(lexicon), "correctionsSha256": "0" * 64, "supplementsSha256": sha(supplied)}))
            with self.assertRaisesRegex(ValueError, "run scripts/bdb_aquifer_lexicon.py again"):
                outline.load(model, lexicon, ledger, supplied)
            report.write_text(json.dumps({"lexiconSha256": "0" * 64, "correctionsSha256": sha(ledger), "supplementsSha256": sha(supplied)}))
            with self.assertRaisesRegex(ValueError, "again"):
                outline.load(model, lexicon, ledger, supplied)
            report.unlink()
            with self.assertRaisesRegex(ValueError, "again"):
                outline.load(model, lexicon, ledger, supplied)


    def test_neither_cli_writes_over_its_ledger(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            empty = folder / "supplements.json"
            empty.write_text(json.dumps({"gaps": []}))
            item, _ = entry("אָב n.m. father go. 2. come.", key="BDB-1")
            item.update({"article": "BDB00001", "headword": "אָב", "strongs": [], "strongsRunIn": [], "addenda": [],
                         "spans": [[0, 3, "hebrew"]]})
            (folder / "m.json").write_text(json.dumps({"entries": [item]}))
            ledger = json.dumps({"corrections": [{"entry": "BDB-1", "before": "go. ", "from": "2.", "after": " come",
                                                  "to": "2.", "bold": True, "class": "plainForBold", "page": 1,
                                                  "column": "left", "reader": "test", "confidence": "high"}]})
            for name in (lex.LEXICON_FILE, lex.REPORT_FILE):
                (folder / name).write_text(ledger)
                with mock.patch.object(lex, "core_versify", lambda references: {}):
                    self.assertEqual(lex.main(["--model", str(folder / "m.json"), "--supplements", str(empty), "--corrections", str(folder / name),
                                               "--output", str(folder)]), 1)
                self.assertEqual((folder / name).read_text(), ledger)
                (folder / name).unlink()
            (folder / outline.AUDIT_FILE).write_text("{}")
            self.assertEqual(outline.main(["--model", str(folder / "m.json"), "--lexicon", str(folder / "l.json"),
                                           "--output", str(folder), "--corrections", str(folder / outline.AUDIT_FILE)]), 1)
            self.assertEqual((folder / outline.AUDIT_FILE).read_text(), "{}")
            # Nor over the default ledger, reached through a link.
            real = folder / "ledger.json"
            real.write_text(ledger)
            out = folder / "out"
            out.mkdir()
            (out / outline.AUDIT_FILE).symlink_to(real)
            with mock.patch.object(lex.corrections, "LEDGER", real):
                self.assertEqual(outline.main(["--model", str(folder / "m.json"), "--lexicon", str(folder / "l.json"),
                                               "--output", str(out)]), 1)
            self.assertEqual(real.read_text(), ledger)
            # Nor over one named but for case (a macOS volume ignores it).
            self.assertEqual(outline.main(["--model", str(folder / "m.json"), "--lexicon", str(folder / "l.json"),
                                           "--output", str(folder), "--corrections",
                                           str(folder / outline.AUDIT_FILE.upper())]), 1)
            (folder / lex.LEXICON_FILE).write_text(ledger)
            with mock.patch.object(lex, "core_versify", lambda references: {}):
                self.assertEqual(lex.main(["--model", str(folder / "m.json"), "--supplements", str(empty), "--corrections",
                                           str(folder / lex.LEXICON_FILE.upper()), "--output", str(folder)]), 1)
            self.assertEqual((folder / lex.LEXICON_FILE).read_text(), ledger)

    def test_the_converter_s_report_lets_load_see_a_bold_only_correction(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            model, ledger = folder / "model.json", folder / "ledger.json"
            supplied = folder / "supplements.json"
            # A filled gap: the converter's main() must put it in.
            supplied.write_text(json.dumps({"gaps": [{"id": "BDB-1/1", "entry": "BDB-1", "before": "come.", "after": "",
                                                      "text": ["3. go on Gn 1<sup>2</sup>."],
                                                      "join": {"before": " ", "after": ""},
                                                      "reads": {"A": "a", "B": "b", "compared": "agree"},
                                                      "cites": [{"book": "Gn", "chapter": 1, "verse": 2,
                                                                 "chapterEnd": None, "verseEnd": None,
                                                                 "printed": "Gn 1²"}]}]}))
            item, _ = entry("אָב n.m. father go. 2. come.", key="BDB-1")
            item.update({"article": "BDB00001", "headword": "אָב", "strongs": [], "strongsRunIn": [], "addenda": [],
                         "spans": [[0, 3, "hebrew"]]})
            model.write_text(json.dumps({"entries": [item]}))
            bold = {"entry": "BDB-1", "before": "go. ", "from": "2.", "after": " come", "to": "2.", "bold": True,
                    "class": "plainForBold", "page": 1, "column": "left", "reader": "test", "confidence": "high"}
            ledger.write_text(json.dumps({"corrections": [bold]}))
            # Every verse versified as itself: the fill's Gn 1:2 links, as its witness lists it.
            glosses = folder / "confirmed_heads.json"           # none confirmed
            patched = mock.patch.object(outline, "GLOSSES_FILE", glosses)
            patched.start()
            self.addCleanup(patched.stop)
            with mock.patch.object(lex, "core_versify", lambda references: {r: (r,) for r in references}):
                # verdicts generated from another ledger stop the converter
                import bdb_aquifer_gloss as gloss
                glosses.write_text(gloss.dumps({"inputs": gloss.inputs("0" * 64, "0" * 64), "heads": {}}))
                self.assertEqual(lex.main(["--model", str(model), "--corrections", str(ledger), "--supplements", str(supplied),
                                           "--glosses", str(glosses), "--output", str(folder / "stale")]), 1)
                glosses.unlink()                                 # a verdict file named but not there: stops
                self.assertEqual(lex.main(["--model", str(model), "--corrections", str(ledger), "--supplements", str(supplied),
                                           "--glosses", str(glosses), "--output", str(folder / "missing")]), 1)
                stamp = gloss.inputs(lex.corrections.read(ledger)[1], lex.supplements.read(supplied)[1])
                held = {"BDB-1": {"verdict": "held", "reads": {}, "definitionSha256": "0" * 64}}   # judged on another text
                glosses.write_text(gloss.dumps({"inputs": stamp, "heads": held}))
                self.assertEqual(lex.main(["--model", str(model), "--corrections", str(ledger), "--supplements", str(supplied),
                                           "--glosses", str(glosses), "--output", str(folder / "held")]), 1)
                glosses.write_text(gloss.dumps({"inputs": stamp, "heads": {}}))
                self.assertEqual(lex.main(["--model", str(model), "--corrections", str(ledger), "--supplements", str(supplied),
                                           "--glosses", str(glosses), "--output", str(folder)]), 0)
            audit = folder / "audit"
            self.assertEqual(outline.main(["--model", str(model), "--lexicon", str(folder / lex.LEXICON_FILE),
                                           "--output", str(audit), "--no-open-scriptures", "--corrections", str(ledger),
                                           "--supplements", str(supplied)]), 0)
            # The audit read the bold-only correction: "2." is a label.
            written = json.loads((audit / outline.AUDIT_FILE).read_text())["outlines"]["BDB-1"]["listing"]
            self.assertIn("2", written)
            _, lexicon = outline.load(model, folder / lex.LEXICON_FILE, ledger, supplied)
            emphasis = [(a["text"], a["data"]["style"]) for a in lexicon["BDB-1"]["senses"][0]["definition"]["annotations"]
                        if a["type"] == "emphasis"]
            self.assertIn(("2.", "bold"), emphasis)
            definition = lexicon["BDB-1"]["senses"][0]["definition"]
            self.assertTrue(definition["text"].endswith("come. 3. go on Gn 1:2."))
            # Its citation reached the converter as one (core's numbering is stood in for here).
            report = json.loads((folder / lex.REPORT_FILE).read_text())
            self.assertEqual(report["counts"]["citations.printRef.spans"], 1)
            # The ledger's bytes changed after the conversion, its items not.
            original = ledger.read_text()
            ledger.write_text(json.dumps(json.loads(original), indent=2))
            with self.assertRaisesRegex(ValueError, "again"):
                outline.load(model, folder / lex.LEXICON_FILE, ledger, supplied)
            ledger.write_text(original)
            # The ledger changed after the conversion: bold only, the text the same.
            ledger.write_text(json.dumps({"corrections": [{**bold, "before": "father ", "from": "go", "after": ". 2", "to": "go"}]}))
            with self.assertRaisesRegex(ValueError, "again"):
                outline.load(model, folder / lex.LEXICON_FILE, ledger, supplied)
            self.assertEqual(outline.main(["--model", str(model), "--lexicon", str(folder / lex.LEXICON_FILE),
                                           "--output", str(audit), "--no-open-scriptures", "--corrections", str(ledger),
                                           "--supplements", str(supplied)]), 1)


class ReadingGateTests(unittest.TestCase):
    def gate(self, evidence, eligible, single=(), routed=(), starts=None, depth=None, trees=None, gaps=()):
        import tempfile
        from unittest import mock
        outlines = {key: {"tree": tree} for key, tree in (trees or {}).items()}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "confirmed.json"
            path.write_text(json.dumps({"confirmed": {}, "held": {}, "dismissed": {}, **evidence}))
            supplements = Path(folder) / "supplements.json"
            supplements.write_text(json.dumps({"gaps": list(gaps), "checked": {}}))
            with mock.patch.object(outline, "CONFIRMED_FILE", path), \
                    mock.patch.object(outline, "SUPPLEMENTS_FILE", supplements):
                return outline.reading_gate(eligible, set(single), set(routed), outlines,
                                            starts or {key: [] for key in outlines}, depth or {key: 2 for key in outlines})

    def tree(self, marked):
        item, annotations = entry(marked)
        return outline.outline(item, outline.entry_text(item), annotations)["tree"]

    def test_a_nested_entry_nests_only_on_its_confirmed_listing(self):
        nested = self.tree("x «1.» go «a.» walk Gn 1:1. «b.» run Gn 1:2. «2.» come Gn 1:3.")
        listing = outline.stored_listing(nested)
        self.assertEqual(listing, "0 | 1. [a. b.] | 2.")
        trees = {"BDB-1": nested}
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": {"listing": listing, "read": "r"}}}, ["BDB-1"], trees=trees)
        self.assertEqual((nest, dict(flat), changed), (["BDB-1"], {}, []))
        nest, flat, changed = self.gate({}, ["BDB-1"], trees=trees)
        self.assertEqual((nest, dict(flat), changed), ([], {"outline not confirmed": 1}, []))
        # A confirmed listing the parser no longer gives: flat, and listed loudly.
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": {"listing": "0 | 1. [a.] | 2.", "read": "r"}}},
                                        ["BDB-1"], trees=trees)
        self.assertEqual((nest, dict(flat), changed), ([], {"outline not confirmed": 1}, ["BDB-1"]))
        # A confirmed entry no longer eligible is listed too.
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": {"listing": listing, "read": "r"}}}, [], trees=trees)
        self.assertEqual((nest, changed), ([], ["BDB-1"]))

    def test_single_level_entries_stand_on_the_sample_but_a_paragraph_needs_a_read(self):
        plain, paragraph = self.tree("x «1.» go Gn 1:1. «2.» come Gn 1:2."), [{"kind": "head"}, {"kind": "paragraph"}]
        self.assertEqual(outline.stored_listing(paragraph), "0 | ¶")
        nest, flat, _ = self.gate({}, ["BDB-1", "BDB-2"], single=["BDB-1", "BDB-2"],
                                  trees={"BDB-1": plain, "BDB-2": paragraph})
        self.assertEqual((nest, dict(flat)), (["BDB-1"], {"outline not confirmed": 1}))
        # Confirmed, the paragraph entry nests.
        nest, flat, _ = self.gate({"confirmed": {"BDB-2": {"listing": "0 | ¶", "read": "r"}}}, ["BDB-1", "BDB-2"],
                                  single=["BDB-1", "BDB-2"], trees={"BDB-1": plain, "BDB-2": paragraph})
        self.assertEqual((nest, dict(flat)), (["BDB-1", "BDB-2"], {}))

    def test_an_entry_missing_printed_text_stays_flat_until_filled(self):
        plain = self.tree("x «1.» go Gn 1:1. «2.» come Gn 1:2.")
        confirmed = {"confirmed": {"BDB-1": {"listing": "0 | 1. | 2.", "read": "r"}}}
        gap = {"id": "BDB-1/1", "entry": "BDB-1", "before": "Gn 1:2.", "after": "", "join": {"before": " ", "after": ""}}
        nest, flat, changed = self.gate(confirmed, ["BDB-1"], single=["BDB-1"], trees={"BDB-1": plain}, gaps=[gap])
        self.assertEqual((nest, dict(flat), changed), ([], {"printed text missing": 1}, []))
        # Filled, and its outline confirmed with the supplement in.
        import bdb_aquifer_supplements as supplements
        filled = {**gap, "text": ["3. run Gn 1:3."]}
        confirmed["confirmed"]["BDB-1"]["supplements"] = {"BDB-1/1": supplements.text_digest(filled)}
        nest, flat, _ = self.gate(confirmed, ["BDB-1"], single=["BDB-1"], trees={"BDB-1": plain},
                                  gaps=[filled])
        self.assertEqual((nest, dict(flat)), (["BDB-1"], {}))

    def test_a_supplemented_entry_needs_its_own_confirmation(self):
        plain = self.tree("x «1.» go Gn 1:1. «2.» come Gn 1:2.")
        filled = {"id": "BDB-1/1", "entry": "BDB-1", "before": "Gn 1:2.", "after": "", "text": ["3. run"],
                  "join": {"before": " ", "after": ""}}
        record = {"listing": "0 | 1. | 2.", "read": "r"}
        # Single-level, yet the sample does not stand for it.
        nest, flat, changed = self.gate({}, ["BDB-1"], single=["BDB-1"], trees={"BDB-1": plain}, gaps=[filled])
        self.assertEqual((nest, dict(flat), changed), ([], {"supplemented, outline not confirmed": 1}, []))
        # Confirmed before the supplement went in: flat, and listed.
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": record}}, ["BDB-1"], single=["BDB-1"],
                                        trees={"BDB-1": plain}, gaps=[filled])
        self.assertEqual((nest, dict(flat), changed), ([], {"supplemented, outline not confirmed": 1}, ["BDB-1"]))
        # Confirmed with it.
        import bdb_aquifer_supplements as supplements
        named = {**record, "supplements": {"BDB-1/1": supplements.text_digest(filled)}}
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": named}}, ["BDB-1"],
                                        single=["BDB-1"], trees={"BDB-1": plain}, gaps=[filled])
        self.assertEqual((nest, dict(flat), changed), (["BDB-1"], {}, []))
        # The transcription edited since: flat again, and listed.
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": named}}, ["BDB-1"], single=["BDB-1"],
                                        trees={"BDB-1": plain}, gaps=[{**filled, "text": ["3. walk"]}])
        self.assertEqual((nest, dict(flat), changed), ([], {"supplemented, outline not confirmed": 1}, ["BDB-1"]))

    def test_the_gate_uses_the_gaps_it_is_given(self):
        # The file has none; the loader's checked records say BDB-1 is open.
        plain = self.tree("x «1.» go Gn 1:1. «2.» come Gn 1:2.")
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            confirmed, supplied = Path(folder) / "c.json", Path(folder) / "s.json"
            confirmed.write_text(json.dumps({"confirmed": {}, "held": {}, "dismissed": {}}))
            supplied.write_text(json.dumps({"gaps": []}))
            with mock.patch.object(outline, "CONFIRMED_FILE", confirmed), mock.patch.object(outline, "SUPPLEMENTS_FILE", supplied):
                nest, flat, _ = outline.reading_gate(["BDB-1"], {"BDB-1"}, set(), {"BDB-1": {"tree": plain}},
                                                     {"BDB-1": []}, {"BDB-1": 2},
                                                     [{"id": "BDB-1/1", "entry": "BDB-1", "before": "x", "after": ""}])
        self.assertEqual((nest, dict(flat)), ([], {"printed text missing": 1}))
        # So are the filled ones: a fill the file lacks still needs its confirmation.
        with tempfile.TemporaryDirectory() as folder:
            confirmed, supplied = Path(folder) / "c.json", Path(folder) / "s.json"
            confirmed.write_text(json.dumps({"confirmed": {}, "held": {}, "dismissed": {}}))
            supplied.write_text(json.dumps({"gaps": []}))
            with mock.patch.object(outline, "CONFIRMED_FILE", confirmed), mock.patch.object(outline, "SUPPLEMENTS_FILE", supplied):
                nest, flat, _ = outline.reading_gate(["BDB-1"], {"BDB-1"}, set(), {"BDB-1": {"tree": plain}},
                                                     {"BDB-1": []}, {"BDB-1": 2},
                                                     [{"id": "BDB-1/1", "entry": "BDB-1", "before": "x", "after": "",
                                                       "text": ["more"], "join": {"before": " ", "after": ""}}])
        self.assertEqual((nest, dict(flat)), ([], {"supplemented, outline not confirmed": 1}))

    def test_held_routed_and_deep_entries_stay_flat(self):
        plain = self.tree("x «1.» go Gn 1:1. «2.» come Gn 1:2.")
        trees = {"BDB-1": plain, "BDB-2": plain, "BDB-3": plain}
        confirmed = {key: {"listing": "0 | 1. | 2.", "read": "r", "starts": ["- Qal: starts at …"]} for key in trees}
        starts = {"BDB-1": ["- Qal: starts at …"], "BDB-2": ["- Qal: starts somewhere else"], "BDB-3": ["- Qal: starts at …"]}
        nest, flat, changed = self.gate({"confirmed": confirmed, "held": {"BDB-3": {"listing": "0", "read": "r", "kinds": [3]}}},
                                        list(trees), single=list(trees), routed=["BDB-1", "BDB-2"], starts=starts, trees=trees)
        self.assertEqual((nest, dict(flat), changed),
                         (["BDB-1"], {"stem starts not confirmed": 1, "a reader disagreed": 1}, ["BDB-2"]))
        nest, flat, _ = self.gate({"confirmed": {"BDB-1": confirmed["BDB-1"]}}, ["BDB-1"], single=["BDB-1"],
                                  starts=starts, depth={"BDB-1": 9}, trees={"BDB-1": plain})
        self.assertEqual((nest, dict(flat)), ([], {"deeper than a 3.0 tree": 1}))
        nest, flat, _ = self.gate({"confirmed": {"BDB-1": confirmed["BDB-1"]}}, ["BDB-1"], single=["BDB-1"],
                                  starts=starts, depth={"BDB-1": 8}, trees={"BDB-1": plain})
        self.assertEqual((nest, dict(flat)), (["BDB-1"], {}))

    def test_confirmed_starts_are_checked_routed_or_not(self):
        plain = self.tree("x «1.» go Gn 1:1. «2.» come Gn 1:2.")
        record = {"listing": "0 | 1. | 2.", "read": "r"}
        # No longer routed, but the starts drifted: listed.
        nest, _, changed = self.gate({"confirmed": {"BDB-1": {**record, "starts": ["- Qal: a"]}}}, ["BDB-1"],
                                     single=["BDB-1"], starts={"BDB-1": ["- Qal: b"]}, trees={"BDB-1": plain})
        self.assertEqual((nest, changed), (["BDB-1"], ["BDB-1"]))
        # Newly routed with no starts read: flat, and listed, unless the
        # record says why they were never shown (BDB-8365).
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": record}}, ["BDB-1"], single=["BDB-1"], routed=["BDB-1"],
                                        starts={"BDB-1": ["- Qal: a"]}, trees={"BDB-1": plain})
        self.assertEqual((nest, dict(flat), changed), ([], {"stem starts not confirmed": 1}, ["BDB-1"]))
        nest, flat, changed = self.gate({"confirmed": {"BDB-1": {**record, "startsNotShown": "why"}}}, ["BDB-1"],
                                        single=["BDB-1"], routed=["BDB-1"], starts={"BDB-1": ["- Qal: a"]},
                                        trees={"BDB-1": plain})
        self.assertEqual((nest, dict(flat), changed), ([], {"stem starts not confirmed": 1}, []))

    def test_stem_starts_walk_every_level(self):
        # BDB-8365's shape: stems under capitals.
        marked = "x vb. «A.» intrans. «Qal» Pf. Gn 1:1. «Pu.» Pf. Gn 1:2. «B.» trans. «Hiph.» Pf. Gn 1:3; cf. Hiph. Gn 1:4."
        item, annotations = entry(marked)
        text = outline.entry_text(item)
        tree = outline.outline(item, text, annotations)["tree"]
        self.assertEqual(outline.stored_listing(tree), "0 | A. [Qal Pu.] | B. [Hiph.]")
        lines = outline.stem_starts(text, tree)
        self.assertEqual([line.split(":")[0] for line in lines if line.startswith("-")], ["- Qal", "- Pu.", "- Hiph."])
        self.assertEqual(sum(line.startswith("    also named at") for line in lines), 1)
        self.assertIn("«Hiph.» Pf. Gn 1:3; cf. Hiph. Gn 1:4.…", lines[2])
        # A mention joined to another ("Qal/Hiph.") is two mentions, as the
        # routing reads them.
        marked = "x vb. «Qal» Pf. Gn 1:1. «Hiph.» Pf. Gn 1:2 (cf. Qal/Hiph. Gn 1:3)."
        item, annotations = entry(marked)
        text = outline.entry_text(item)
        lines = outline.stem_starts(text, outline.outline(item, text, annotations)["tree"])
        mentions = [line for line in lines if line.startswith("    also named at")]
        self.assertEqual(len(mentions), 2)
        self.assertIn("(cf. «Qal» /Hiph. Gn", mentions[0])
        self.assertIn("(cf. Qal/ «Hiph.» Gn", mentions[1])


class MainStateTests(unittest.TestCase):
    def test_main_audits_with_the_gaps_it_loaded(self):
        import tempfile
        from unittest import mock
        given, seen = [{"id": "BDB-1/1", "entry": "BDB-1", "before": "x", "after": ""}], []
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(outline, "load_all", lambda *args: ({"entries": []}, {"entries": []}, "0", given)), \
                mock.patch.object(outline, "audit", lambda entries, lexicon, labels, gaps: (seen.append(gaps), None)[1]):
            try:
                outline.main(["--model", str(Path(folder) / "m.json"), "--lexicon", str(Path(folder) / "l.json"),
                              "--output", folder, "--no-open-scriptures"])
            except (TypeError, AttributeError):
                pass                                 # the stand-in audit returns nothing to write
        self.assertEqual(seen, [given])

    def test_a_run_s_supplements_do_not_outlive_it(self):
        import tempfile
        before = outline.SUPPLEMENTS_FILE
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / outline.AUDIT_FILE).write_text("{}")
            # Stopped before loading (it would overwrite an input), after reading --supplements.
            outline.main(["--model", str(folder / outline.AUDIT_FILE), "--lexicon", str(folder / "l.json"),
                          "--output", str(folder), "--supplements", str(folder / "s.json")])
        self.assertEqual(outline.SUPPLEMENTS_FILE, before)


class SampleTests(unittest.TestCase):
    def test_the_audit_reports_a_changed_confirmation(self):
        import tempfile
        from unittest import mock
        item = entry("x «1.» go «a.» walk Gn 1:1. «b.» run Gn 1:2. «2.» come Gn 1:3.", key="BDB-1")[0]
        lexicon = {"BDB-1": {"senses": [{"definition": {"text": outline.entry_text(item), "annotations": []}}]}}
        with tempfile.TemporaryDirectory() as folder:
            confirmed, sample = Path(folder) / "confirmed.json", Path(folder) / "sample.json"
            sample.write_text(json.dumps({"entries": {}}))
            with mock.patch.object(outline, "CONFIRMED_FILE", confirmed), mock.patch.object(outline, "SAMPLE_FILE", sample):
                for listing, nest, changed in (("0 | 1. [a. b.] | 2.", ["BDB-1"], []), ("0 | 1. [a.] | 2.", [], ["BDB-1"])):
                    confirmed.write_text(json.dumps({"confirmed": {"BDB-1": {"listing": listing, "read": "r"}},
                                                     "held": {}, "dismissed": {}}))
                    predicate = outline.audit([item], lexicon)["predicate"]
                    self.assertEqual((predicate["nest"], predicate["confirmedChanged"]), (nest, changed))

    def test_the_sample_file_is_the_one_read(self):
        # The 100 entries read and the outlines confirmed (2026-12-05):
        # changing the file is changing the evidence.
        import hashlib
        entries = json.loads(outline.SAMPLE_FILE.read_text(encoding="utf-8"))["entries"]
        self.assertEqual(len(entries), 100)
        self.assertEqual(hashlib.sha256(json.dumps(entries, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                         "2e4dde9f0805c3487ce2c9ec6b1b0e56113530da995cb5193ce56e2cdb8bb057")

    def test_the_audit_lists_sample_entries_whose_outline_changed(self):
        import tempfile
        from unittest import mock
        items = [entry("x «1.» go Gn 1:1. «2.» come Gn 1:2.", key="BDB-1")[0],
                 entry("x go Gn 1:1.", key="BDB-2")[0]]
        for number, item in enumerate(items, 1):
            item["entry"] = number
        lexicon = {item["key"]: {"senses": [{"definition": {"text": outline.entry_text(item), "annotations": []}}]}
                   for item in items}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            with mock.patch.object(outline, "SAMPLE_FILE", path):
                path.write_text(json.dumps({"entries": {"BDB-1": "0 | 1. | 2."}}))
                self.assertEqual(outline.audit(items, lexicon)["predicate"]["singleLevelSampleChanged"], [])
                path.write_text(json.dumps({"entries": {"BDB-1": "0 | 1."}}))
                self.assertEqual(outline.audit(items, lexicon)["predicate"]["singleLevelSampleChanged"], ["BDB-1"])
                # No longer eligible (no outline at all).
                path.write_text(json.dumps({"entries": {"BDB-2": "0"}}))
                self.assertEqual(outline.audit(items, lexicon)["predicate"]["singleLevelSampleChanged"], ["BDB-2"])


class EligibilityTests(unittest.TestCase):
    def test_reasons(self):
        self.assertEqual(outline.eligibility(run("x go Gn 1:1."), False), ["no outline"])
        self.assertEqual(outline.eligibility(run("x «1.» go Gn 1:1. «2.» come Gn 1:2."), False), [])
        self.assertEqual(outline.eligibility(run("x «1.» go Gn 1:1. «2.» come Gn 1:2."), True),
                         ["Open Scriptures disagrees"])
        self.assertIn("unsettled label", outline.eligibility(
            run("x «1.» go Gn 1:1. «2.» come Gn 1:2. «2.» walk Gn 1:3."), False))
        self.assertIn("printed gap", outline.eligibility(run("x «1.» go Gn 1:1. «3.» come Gn 1:2."), False))
        self.assertIn("correction candidate", outline.eligibility(run("x «1.» go Gn 1:1. «2» come Gn 1:2."), False))
        self.assertIn("inferred sense", outline.eligibility(
            run("x «1.» go: «a.» old, «b.» elder;—«a.» old Gn 1:1. «b.» elder Gn 1:2."), False))
        self.assertIn("senses under the head", outline.eligibility(
            run("x «a.» go Gn 1:1. «b.» come Gn 1:2. «Qal» Pf. Gn 1:3."), False))


class OpenScripturesTests(unittest.TestCase):
    def test_a_stem_s_spellings_agree(self):
        ours = [outline.normalised_label(label) for label in ("Qal", "Hoph", "Hithpoïlel", "Hithpō‘leēl")]
        theirs = [outline.normalised_label(label) for label in ("Qal", "Hophal", "Hithpo‛lel", "Hithpolel")]
        self.assertTrue(outline.same_labels(ours, theirs))
        self.assertFalse(outline.same_labels(ours, theirs[:3] + ["Hithpael"]))


class BaselineTests(unittest.TestCase):
    def test_comparable_reads_the_old_listings(self):
        old = outline.listing_tree("0 | Qal [1 2] | Niph`al [1 [a b (f=feminine?)]] | rem [(a)] | hr")
        new = outline.listing_tree("0 | Qal [1 2] | Niph [1 [a b f]] | ¶ [(a)]")
        self.assertEqual(outline.comparable(old), outline.comparable(new))

    def test_an_unmapped_scan_entry_is_neither_agreement_nor_disagreement(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "scan_result_a.json").write_text(json.dumps([{"id": "x1", "status": "agrees", "findings": []}]))
            (folder / "scan_result_b.json").write_text("[]")
            (folder / "scan_check_entries.json").write_text(json.dumps([{"id": "x1", "outline": "0", "page": "1"}]))
            found = outline.baseline(folder, {}, {"BDB-1": {"listing": "0"}})
        self.assertEqual((found["confirmedAgree"], found["confirmedDisagree"]), ([], []))
        self.assertEqual(found["unmapped"], [{"old": "x1", "entry": None}])


SOURCES_PRESENT = all((bdb.SOURCE_ROOT / name).is_dir()
                      for name in ("BDBHebrewLexicon", "BDBAramaicLexicon", "jcuenod-BDB"))


@unittest.skipUnless(SOURCES_PRESENT, "the pinned BDB sources have not been fetched")
class PinnedOutlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model = lex.load_model(None, bdb.SOURCE_ROOT)
        document, _ = lex.convert(model, lex.core_versify, lex.Abbreviations.from_file(lex.ABBREVIATIONS))
        cls.entries = model["entries"]
        cls.lexicon = {item["key"]: item for item in document["entries"]}
        # With Open Scriptures' labels, as the build runs it: they change eligibility.
        cls.audit = outline.audit(cls.entries, cls.lexicon, outline.open_scriptures_top_labels(model))

    def test_each_print_reading_pins_one_place(self):
        entries = {item["key"]: item for item in self.entries}
        for key, readings in outline.PRINT_READINGS.items():
            text = outline.entry_text(entries[key])
            for reading in readings:
                self.assertEqual(text.count(reading["context"]), 1, key)

    def test_the_gate_passes(self):
        gate = self.audit["gate"]
        self.assertEqual(self.audit["gateProblems"], [])
        self.assertTrue(gate["passes"])
        self.assertEqual(gate["notOnExceptionList"], [])
        self.assertEqual(gate["exceptionsNotHeavy"], [])

    def test_pinned_counts(self):
        counts = self.audit["counts"]
        self.assertEqual({key: counts[key] for key in PINNED_COUNTS}, PINNED_COUNTS)
        self.assertEqual(self.audit["predicate"]["ineligibleByReason"], PINNED_INELIGIBLE)
        self.assertEqual({name: item["count"] for name, item in self.audit["corrections"].items()},
                         PINNED_CORRECTIONS)

    def test_the_reading_gate(self):
        # The evidence is the reads of 2026-12-04/05, and the supplemented
        # entries' re-reads (batch 10, 2026-12-06): changing the file is
        # changing the evidence.
        import hashlib
        evidence = json.loads(outline.CONFIRMED_FILE.read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(json.dumps({name: evidence[name] for name in ("confirmed", "held", "dismissed")},
                                                   sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                         "defebdd6b5096c333814a56950a97e160d464266b4cdeda60a2cee9d17dd67cf")
        predicate = self.audit["predicate"]
        self.assertEqual(predicate["confirmedChanged"], [])
        self.assertEqual((predicate["nestNested"], predicate["nestSingleLevel"]), (873, 2037))
        self.assertEqual(hashlib.sha256(json.dumps(predicate["nest"]).encode()).hexdigest(),
                         "f893d86d333bfc146aed64799edfff6b4d1d5218e887def27e1800de8ea6c0b6")
        self.assertEqual(predicate["flatByReason"], {"a reader disagreed": 33, "outline not confirmed": 2,
                                                     "supplemented, outline not confirmed": 2,
                                                     "stem starts not confirmed": 1})

    def test_the_gap_register(self):
        # Gaps found against the print (batch 9, 2026-12-05): each anchored
        # once in its entry's corrected text, none in the read sample.
        import bdb_aquifer_supplements
        supplements = json.loads(outline.SUPPLEMENTS_FILE.read_text(encoding="utf-8"))
        texts = {item["key"]: item["text"] for item in self.entries}
        for gap in supplements["gaps"]:
            if "text" not in gap:
                # Open: its place, once, in the prepared text.
                self.assertEqual(texts[gap["entry"]].count(gap["before"] + gap["after"]), 1, gap["id"])
            else:
                # Filled: the rendered fill stands between its anchors.
                body = bdb_aquifer_supplements.render(gap["text"])[0]
                lead = "" if gap["join"]["before"] == "" else " "
                placed = gap["before"].rstrip() + lead + body
                self.assertEqual(texts[gap["entry"]].count(placed), 1, gap["id"])
                entry = next(item for item in self.entries if item["key"] == gap["entry"])
                start = entry["text"].index(placed) + len(placed) - len(body)
                self.assertEqual(start in entry["breaks"], gap["join"]["before"] == "¶", gap["id"])
                tail = "" if gap["join"]["after"] == "" else " "
                self.assertTrue(texts[gap["entry"]].endswith(body) if gap["after"] == "" else
                                body + tail + gap["after"].lstrip() in texts[gap["entry"]], gap["id"])
        sample = json.loads(outline.SAMPLE_FILE.read_text(encoding="utf-8"))["entries"]
        self.assertEqual(sorted(outline.open_gaps() & set(sample)), [])
        # All filled (2026-12-06).
        self.assertEqual(len(outline.open_gaps()), 0)
        self.assertEqual(sorted(outline.filled_gaps(), key=lambda key: int(key.split("-")[1])),
                         ["BDB-2315", "BDB-2675", "BDB-4434", "BDB-4465", "BDB-4730", "BDB-6337", "BDB-7227",
                          "BDB-7230", "BDB-7232", "BDB-7982", "BDB-8804", "BDB-10098"])

    def test_the_single_level_sample(self):
        predicate = self.audit["predicate"]
        sample = predicate["singleLevelSample"]
        self.assertEqual(len(sample), 100)
        self.assertEqual(sample, sorted(sample, key=lambda key: int(key.split("-")[1])))
        eligible = set(predicate["eligibleEntries"])
        for key in sample:
            self.assertIn(key, eligible)
            self.assertNotIn("[", self.audit["outlines"][key]["listing"])
        self.assertEqual(sample[:5], PINNED_SAMPLE_START)
        # The sample read against the print: each still eligible,
        # single-level, and outlined as the readers confirmed.
        self.assertEqual(predicate["singleLevelSampleChanged"], [])

    def test_the_scan_check_s_confirmed_outlines(self):
        # Expectations, not certifications: the 78 outlines the 1906 print
        # confirmed in the scan check of 2026-12-03, as this parser reads them.
        outlines = self.audit["outlines"]
        found = {key: outlines[key]["listing"] for key in CONFIRMED_OUTLINES}
        self.assertEqual(found, CONFIRMED_OUTLINES)


PINNED_COUNTS = {'entries': 11508,
 'entriesOutlined': 3312,
 'labelledSenses': 16413,
 'labels': 21475,
 'byVerdict': {'sense': 16413, 'text': 1360, 'reference': 3331, 'unsettled': 371},
 'byRank': {'arabic': {'sense': 7410, 'reference': 1500, 'unsettled': 90, 'text': 106},
            'stem': {'sense': 3149, 'text': 694, 'reference': 346},
            'letter': {'reference': 1295, 'text': 430, 'sense': 4820, 'unsettled': 136},
            'numbered': {'reference': 102, 'text': 41, 'unsettled': 64, 'sense': 417},
            'paren': {'reference': 38, 'sense': 389, 'unsettled': 57, 'text': 6},
            'greek': {'unsettled': 22, 'reference': 20, 'sense': 166, 'text': 46},
            'roman': {'reference': 28, 'sense': 52, 'text': 37, 'unsettled': 2},
            'capital': {'sense': 10, 'reference': 2}},
 'reasons': {'sense: -': 16411,
             'reference: bare number': 1998,
             'reference: no text of its own': 393,
             'text: part of speech': 360,
             'text: run into a bare number': 292,
             'reference: stem after a cue': 289,
             'text: inline stem, not heading': 276,
             'unsettled: contained': 267,
             'reference: inside brackets': 237,
             "text: stem in the head's part of speech": 195,
             'reference: after an open bracket': 132,
             'reference: after a cue word': 94,
             'text: summary list, restarted after —': 86,
             'reference: followed by )': 71,
             'unsettled: orphan': 60,
             'text: greek letter, no series open': 46,
             'reference: after a cross-reference': 39,
             'text: repeated stem': 33,
             'unsettled: back': 29,
             'text: lone label': 25,
             'text: bracketed number mid-clause': 24,
             'unsettled: repeat': 15,
             'reference: back after a function word': 14,
             'reference: orphan after a Hebrew word': 12,
             'reference: gap mid-clause': 9,
             'reference: followed by supr.': 7,
             'reference: repeat after a function word': 7,
             'text: homograph numeral': 7,
             'reference: followed by infr.': 6,
             'reference: repeat after a Hebrew word': 6,
             'text: lone bracketed letter': 6,
             'text: forms counted': 6,
             'reference: back after a Hebrew word': 5,
             'reference: followed by above': 5,
             'reference: followed by ]': 4,
             'reference: back after a cue': 2,
             'text: stem mentioned': 2,
             'sense: stem proved by a restart': 2,
             'text: numeral before a headword': 2,
             'reference: repeat after a cue': 1},
 'skips': 25,
 'tokens': {'tokens.partOfSpeechWithoutPeriod': 5,
            'tokens.periodOutsideBold': 73,
            'tokens.fusedLabels': 8,
            'tokens.partOfSpeechRunIntoNumber': 6,
            'tokens.partOfSpeechRunIntoLetter': 1},
 'ownerLists': {'alphaAgainstA': 70,
                'alphaAsA': 24,
                'bareNumbers': 1998,
                'capitalRuns': 5,
                'citationsAfterBracket': 132,
                'citationsAfterCue': 89,
                'citationsAfterLink': 38,
                'greekForLetter': 1,
                'greekOpened': 29,
                'italicForBold': 5,
                'loneBracketed': 31,
                'midClause': 21,
                'missingPeriods': 3,
                'numberedRuns': 133,
                'oneMisread': 3,
                'paragraphs': 27,
                'parenRomanForNumber': 4,
                'partsOfSpeech': 360,
                'repeatedStems': 33,
                'stemBoundaryReads': 951,
                'stemSectionsAfterHeading': 13,
                'stemsByRestart': 2,
                'stemsInHead': 194,
                'stemsInHeadBesideStems': 35,
                'stemsNotHeading': 278,
                'summaryLists': 41,
                'unclosedBrackets': 49},
 'entriesByDepth': {'0': 8196, '1': 2199, '2': 815, '3': 245, '4': 47, '5': 4, '6': 2},
 'openScripturesCompared': 1987,
 'openScripturesDisagreements': 142}
PINNED_INELIGIBLE = {'no outline': 8196,
 'Open Scriptures disagrees': 142,
 'correction candidate': 84,
 'unsettled label': 80,
 'inferred sense': 60,
 'senses under the head': 35,
 'stem in the head beside stem headings': 35,
 'printed gap': 25,
 'stem section after its heading': 12,
 'stem left as text beside stem senses': 9}
PINNED_CORRECTIONS = {'missingPeriods': 3,
 'oneMisread': 3,
 'unclosedBrackets': 49,
 'parenRomanForNumber': 4,
 'alphaAgainstA': 70,
 'italicForBold': 5,
 'plainForBold': 0,
 'hebrewForLetter': 0,
 'greekForLetter': 1,
 'stemSpellings': 0}
PINNED_SAMPLE_START = ['BDB-135', 'BDB-174', 'BDB-207', 'BDB-244', 'BDB-273']
CONFIRMED_OUTLINES = {'BDB-8': '0 | Qal [1 2 3] | Pi [1 2 3] | Hiph [1 2]',
 'BDB-66': '0 | 1 | 2 | 3 | 4 | 5 | 6',
 'BDB-73': '0',
 'BDB-473': '0 | 1 | 2 | 3 [(a) (b) (c)] | 4 | 5 | 6 | 7 | 8 | 9 | ¶ | ¶ [(a) (b)]',
 'BDB-481': '0 | 1 | 2 | 3 | 4 | 5 | 6 [(a) (b) (c) (d) (e) (f)] | 7',
 'BDB-483': '0 | 1 [a b c d] | 2 [a b c d] | 3 [(a) (b)] | 4 [a b [(a) (β)] c]',
 'BDB-530': '0 | 1 | 2 | 3 [(a) (b)] | 4',
 'BDB-611': '0 | Qal [1 2] | Pi [1 2 3] | Hithp [1 2 3] | Hiph',
 'BDB-803': '0 | 1 [a b] | 2',
 'BDB-975': '0 | I [1 2 [a b c] 3 4 5 6 7 [a b c d]] | II [1 2 3 4 [a b]] | III [1 [a b c] 2 [a b c d e] 3 '
            '[a b] 4 5 6 7 8] | IV [a b c d e] | V [1 2 3] | ¶',
 'BDB-1028': '0 | Hiph [1 2 3 4] | Niph [1 [a b c d] 2 [a b]]',
 'BDB-1088': '0 | Qal [1 2 3] | Polel | Hiph [1 2 [a b c d]] | Hithp',
 'BDB-1220': '0 | Pi [1 2] | Pu | Hiph',
 'BDB-1615': '0 | Qal [1 2 [a b]] | Pi | Hiph | Hithp',
 'BDB-1825': '0 | 1 | 2 [a b]',
 'BDB-1868': '0 | Qal [1 2]',
 'BDB-2081': '0 [1 2] | Qal',
 'BDB-2370': '0 | 1 | 2 | 3',
 'BDB-2490': '0 | 1 [a b] | 2',
 'BDB-2597': '0 | Qal | Hiph [1 2]',
 'BDB-2606': '0 | 1 [a b] | 2',
 'BDB-2646': '0 | Qal [1 2 [a b]]',
 'BDB-2677': '0 | a | b | c',
 'BDB-2748': '0 | Qal [1 [a b c] 2] | Pu',
 'BDB-2758': '0 | Niph | Pu | Hiph | Hoph | Hithp [1 2]',
 'BDB-2908': '0 | Qal [a b c]',
 'BDB-3010': '0 | 1 [a b c] | 2 | 3 | 4',
 'BDB-3102': '0 | Qal [1 [a b] 2 3 [a b]] | Pi | Hiph [1 2]',
 'BDB-3235': '0 | Qal [1 2]',
 'BDB-3244': '0',
 'BDB-3272': '0 | Qal [1 2] | Hiph [1 2]',
 'BDB-3281': '0 | 1 [a b c] | 2 [a b]',
 'BDB-3311': '0 | Qal [1] | Niph',
 'BDB-3395': '0 | 1 | 2 [a b c d e]',
 'BDB-3705': '0 | Pi [1 2]',
 'BDB-3734': '0 | Hiph [1 2 3]',
 'BDB-3842': '0 | I [1 2 3 4 5 6 7] | II',
 'BDB-4094': '0 | Qal [1 [a b c] 2 [a b]] | Niph | Pu | Hoph',
 'BDB-4167': '0 | 1 [a b] | 2 | 3',
 'BDB-4288': '0 | 1 [a b] | 2 [a b c] | 3',
 'BDB-4515': '0 | Niph [1 2]',
 'BDB-4544': '0 | Niph [1 2] | Hiph [1 2]',
 'BDB-4546': '0 | 1 | 2 [a b]',
 'BDB-4817': '0 | 1 [a b c d] | 2',
 'BDB-5649': '0 | Qal [1 2] | Niph | Pu',
 'BDB-5839': '0 | 1 [a b] | 2 | 3',
 'BDB-5898': '0 | 1 | 2 [a b c]',
 'BDB-5928': '0 | Pi [1 2 3 4 5] | Hithp',
 'BDB-5999': '0 | 1 | 2 [a b]',
 'BDB-6318': '0 | Qal [1 [a b c d] 2] | Niph [1 [a b c] 2] | Piel | Hoph | Hithp',
 'BDB-6346': '0 | 1 [a b c] | 2 | 3 | 4 [a b c d e]',
 'BDB-6350': '0 | Hiph [1 [a b] 2 [a b] 3]',
 'BDB-6509': '0 | Hiph [1 [a b] 2]',
 'BDB-6600': '0 | Qal [1 [a b] 2] | Niph | Pi',
 'BDB-6712': '0 | Qal [1 2 3 4 [a b] 5] | Niph [1 2] | Pual | Hiph [1 2 3] | Hoph',
 'BDB-6836': '0 | 1 [a b c] | 2 [a b]',
 'BDB-6852': '0 | 1 [a [(a) (b)] b c] | 2 [a [(a) (b)] b]',
 'BDB-7743': '0 | 1 | 2 [a b]',
 'BDB-7799': '0 | Qal [A [1 [a b c d] 2 3 4] B [1 2]] | Niph [1 2 3 4] | Pi | Pu | Hithp | Hothp | Hiph [1 2 '
             '[a b]] | Hoph [1 2 3]',
 'BDB-7800': '0 | 1 [a b] | 2 [a b c d] | 3 | 4',
 'BDB-8082': '0 [1 2] | Qal [1 2] | Hiph',
 'BDB-8439': '0 | 1 [a b c] | 2 [a b c d e]',
 'BDB-8462': '0 | Qal | Pi [1 2 3]',
 'BDB-8553': '0 | 1 [a b c] | 2 | 3 | 4',
 'BDB-8742': '0 | 1 [a b c d] | 2 | 3 | 4 | 5',
 'BDB-9061': '0 | Qal [1 2 3 4] | Hiph',
 'BDB-9066': '0 | 1 | 2 [a b]',
 'BDB-9293': '0 | 1 | 2',
 'BDB-9611': '0 | 1 [a b] | 2 | 3',
 'BDB-9664': '0 | 1 [a b] | 2',
 'BDB-9683': '0 | 1 [a b c d] | 2 | 3 | 4 | 5',
 'BDB-9944': '0 | 1 | 2 | 3 | 4 | 5 [a b]',
 'BDB-10514': '0 | Qal | Niph [1 2] | Pi | Pu',
 'BDB-10810': '0 | Pe [1 2] | Pa',
 'BDB-11116': '0 | Pe [1 [a b] 2]',
 'BDB-11321': '0 | Pe [1 2]',
 'BDB-11408': '0 | Pe | Pe‘îl [1 2]',
 'BDB-11501': '0 | Pe | Haph [1 2]'}


if __name__ == "__main__":
    unittest.main()
