#!/usr/bin/env python3
"""The head gloss from blind reads of the print (scripts/bdb_aquifer_gloss.py)."""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bdb_aquifer_gloss as gloss  # noqa: E402
import bdb_aquifer_reads as reads  # noqa: E402


def stretches(after) -> list:
    """The bold stretches a careful v3 reader states for these weights."""
    out, run = [], []
    for word, weight in after:
        item = {"word": word, "weight": weight}
        if weight in gloss.BOLD and gloss.could_be_gloss(item):
            run.append(word)
        elif run:
            out, run = out + [" ".join(run)], []
    return out + ([" ".join(run)] if run else [])


def record(opening: str, mark: str, after, read: str = "BDB-1.1", bold="weights") -> dict:
    """A read: its transcription, its mark and the weighed words after it;
    v3's bold stretches (by default those of its weights; None: a v2 read)."""
    result = {"found": True, "opening": opening, "mark": mark,
              "after": [{"word": word, "weight": weight} for word, weight in after]}
    if bold is not None:
        result["bold"] = stretches(after) if bold == "weights" else bold
    return {"read": read, "entry": read.rsplit(".", 1)[0],
            "promptFile": "prompt_v2.md" if bold is None else "prompt_v3.md", "result": result}


def place(text: str, mark: str, found: dict, mark_end: int = None):
    """The slice a read places in text, the mark being the digitised one."""
    run = gloss.run_of(found, mark, text)
    if run is None:
        return None
    end = mark_end if mark_end is not None else text.index(mark) + len(mark)
    return gloss.gloss_of(text, end, *run) if run[1] else ""


def bold_mark(text: str, mark: str) -> dict:
    """A definition whose mark is bold, as the converter annotates it."""
    start, word = text.index(mark), re.search(r"[\u0590-\u05ff]+", text)
    return {"text": text, "annotations": [
        {"type": "hebrew", "start": word.start(), "end": word.end(), "text": word.group()},
        {"type": "emphasis", "start": start, "end": start + len(mark), "text": mark, "data": {"style": "bold"}}]}


class RunTests(unittest.TestCase):
    def test_the_bold_run_after_the_mark_is_the_gloss_heavy_or_medium(self):
        text = "† נֵצֶר n.m. sprout, shoot Is 11:1."
        found = record("† נֵצֶר **n.m.** **sprout**, **shoot** Is 11^{1}.", "n.m.",
                       [("sprout,", "heavy"), ("shoot", "medium"), ("Is", "roman"), ("11", "superscript")])
        self.assertEqual(place(text, "n.m.", found), "sprout, shoot")

    def test_no_bold_after_the_mark_is_no_gloss(self):
        text = "† פֹּת n.f. an odorif. gum Ex 30:34."
        found = record(text, "n.f.", [("an", "roman"), ("odorif.", "roman"), ("gum", "roman")])
        self.assertEqual(place(text, "n.f.", found), "")

    def test_the_mark_s_raised_citation_and_attribute_are_the_mark_s(self):
        """The reader may end the mark before what the head reader reads as
        the mark's ("n.m.:Est 8:10 coll."): the run counts from the mark's end."""
        text = "† רֶכֶשׁ n.m.:Est 8:10 coll. steeds (connex.)"
        found = record("† רֶכֶשׁ **n.m.**^{Est 8, 10} **coll.** steeds (connex.)", "n.m.",
                       [("Est 8, 10", "superscript"), ("coll.", "heavy"), ("steeds", "medium"), ("(connex.)", "roman")])
        self.assertEqual(place(text, "n.m. coll.", found, text.index(" steeds")), "steeds")

    def test_a_reader_s_longer_mark_runs_on_only_over_mark_words(self):
        found = record("† כּוּשׁ **n. pr. pers. m., gent. et terr.** (Egypt.", "n. pr. pers. m., gent. et terr.",
                       [("(Egypt.", "roman")])
        self.assertEqual(place("† כּוּשׁ n. pr. pers. m., gent. et terr. (Egypt.", "n. pr. pers. m.", found), "")
        found = record("† כּוּשׁ **n.m. bold gloss** here", "n.m. bold gloss", [("here", "roman")])
        self.assertIsNone(place("† כּוּשׁ n.m. bold gloss here", "n.m.", found))

    def test_a_label_a_stem_id_or_a_mark_word_ends_the_run(self):
        for word in ("1.", "Qal", "Niph.", "id.", "coll."):
            text = f"† בָּא vb. go {word} more"
            found = record(text, "vb.", [("go", "medium"), (word, "heavy"), ("more", "medium")])
            self.assertEqual(place(text, "vb.", found), "go", word)

    def test_id_is_no_gloss(self):
        text = "† בָּא n.m. id. Gn 1:1."
        self.assertEqual(place(text, "n.m.", record(text, "n.m.", [("id.", "heavy"), ("Gn", "roman")])), "")

    def test_a_stem_before_the_gloss_only_where_it_is_the_verb_s_only_stem(self):
        text = "† [לָקַט] vb. Pō‘. glean, gather Ru 2:7; Pō‘. Pf. ..."
        found = record(text, "vb.", [("Pō‘.", "heavy"), ("glean,", "medium"), ("gather", "medium"), ("Ru", "roman")])
        self.assertEqual(place(text, "vb.", found), "glean, gather")
        text = "† [יָצַג] vb. Hiph. set, place; Hoph. be left"
        found = record(text, "vb.", [("Hiph.", "heavy"), ("set,", "medium"), ("place;", "medium"), ("Hoph.", "heavy")])
        self.assertEqual(place(text, "vb.", found), "")

    def test_a_stem_in_the_digitised_mark_is_the_mark_s_and_still_the_verb_s_only_stem(self):
        """BDB-7202: the digitised mark is "vb. Pi. denom."; the reader's mark
        stops at "vb.", weighing "Pi. denom." bold after it."""
        text = "† [עִמֵּר] vb. Pi. denom. bind sheaves (NH id.);—Pt. Ps 129:7."
        after = [("Pi.", "heavy"), ("denom.", "heavy"), ("bind", "heavy"), ("sheaves", "heavy"), ("(NH", "roman"),
                 ("id.);—", "italic"), ("Pt.", "italic")]
        self.assertEqual(place(text, "vb. Pi. denom.", record(text, "vb.", after)), "bind sheaves")
        text = "† [עִמֵּר] vb. Pi. denom. bind sheaves (NH id.);—Pu. Pt. Ps 129:7."
        later = after[:-1] + [("Pu.", "heavy"), ("Pt.", "italic")]
        self.assertEqual(place(text, "vb. Pi. denom.", record(text, "vb.", later)), "")

    def test_interrupted_bold_is_taken_as_printed_when_nothing_bold_follows(self):
        text = "† פָּקַח vb. open eyes and (once) ears 2 K 4:35."
        after = [("open", "heavy"), ("eyes", "heavy"), ("and", "roman"), ("(once)", "roman"), ("ears", "heavy"),
                 ("2", "roman"), ("K", "roman")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "open eyes and (once) ears")
        later = after + [("4", "roman"), ("35.", "roman"), ("shut", "heavy")]
        self.assertEqual(place(text + " shut", "vb.", record(text + " shut", "vb.", later)), "open eyes")

    def test_interrupted_bold_joins_in_a_chain(self):
        """BDB-3710: bold, light, bold, light, bold, and nothing bold after
        the last: the whole as printed; bold after it, the first alone."""
        text = "† [טָפַל] vb. smear or plaster (over), stick, glue (NH id., besmear"
        after = [("smear", "medium"), ("or", "roman"), ("plaster", "medium"), ("(over),", "roman"), ("stick,", "medium"),
                 ("glue", "medium"), ("(NH", "roman"), ("id.,", "italic"), ("besmear", "italic")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "smear or plaster (over), stick, glue")
        later = after + [("daub", "medium")]
        self.assertEqual(place(text + " daub", "vb.", record(text + " daub", "vb.", later)), "smear")

    def test_a_later_stem_heading_is_not_bold_that_follows_the_gloss(self):
        """BDB-7122: both reads weigh "act or play the child ;—only Pō‘." so;
        the print's gloss is the whole of it."""
        text = "† [עָלַל] vb. denom. act or play the child;—only Pō‘. Pt. עַמִּי Is 3:12"
        after = [("act", "medium"), ("or", "roman"), ("play", "medium"), ("the", "medium"), ("child", "medium"),
                 ("only", "roman"), ("Pō‘.", "heavy"), ("Pt.", "italic"), ("עַמִּי", "hebrew")]
        self.assertEqual(place(text, "vb. denom.", record(text, "vb. denom.", after)), "act or play the child")
        text = "† [עָלַל] vb. denom. act or play the child;—only Pō‘. Pt. ܚܰܡ 1. id. coll."
        later = after[:-1] + [("ܚܰܡ", "heavy"), ("1.", "heavy"), ("id.", "heavy"), ("coll.", "heavy")]
        self.assertEqual(place(text, "vb. denom.", record(text, "vb. denom.", later)), "act or play the child")
        text = "† [עָלַל] vb. denom. act or play the child;—only Pō‘. Pt. young"
        more = after[:-1] + [("young", "medium")]
        self.assertEqual(place(text, "vb. denom.", record(text, "vb. denom.", more)), "act")

    def test_a_join_needs_a_bold_word_after_the_light_ones(self):
        """BDB-10888: "burn (BH);—Pe. Pt.": a stem after "(BH)" resumes no gloss."""
        text = "† [דְּלַק] vb. burn (BH);—Pe. Pt. act. Dn 7:9"
        after = [("burn", "medium"), ("(BH);", "roman"), ("—", "roman"), ("Pe.", "heavy"), ("Pt.", "italic"),
                 ("act.", "italic"), ("Dn", "roman")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "burn")

    def test_bold_not_right_after_the_mark_in_the_text_places_nothing(self):
        """The slice is the digitised text's: a run it doesn't have there
        ("strift" for the print's "strife") is held for the ledger."""
        text = "† [גּוּר] vb. stir up strift, quarrel (cf.)"
        found = record("† [גּוּר] **vb.** stir up strife, quarrel (cf.)", "vb.",
                       [("stir", "medium"), ("up", "medium"), ("strife,", "medium"), ("quarrel", "medium"), ("(cf.)", "roman")])
        self.assertEqual(gloss.run_of(found, "vb.", text), ([], ["stir", "up", "strife", "quarrel"]))
        self.assertIsNone(place(text, "vb.", found))

    def test_the_run_must_start_right_after_the_mark_past_only_what_the_read_skipped(self):
        text = "† נֵצֶר n.m. Is 11:1 shoot, sprout."
        end = text.index(" Is")
        self.assertIsNone(gloss.gloss_of(text, end, [], ["shoot"]))
        self.assertIsNone(gloss.gloss_of(text, end, [], ["sprout"]))
        self.assertEqual(gloss.gloss_of(text, end, ["is", "11", "1"], ["shoot"]), "shoot")
        self.assertIsNone(gloss.gloss_of(text, end, ["is", "11", "1"], ["sprout"]))

    def test_bold_and_or_and_words_like_part_stay_in_the_gloss(self):
        """Only a mark word as printed, period and all, ends the run."""
        text = "† רָכַב vb. mount and ride, ride Gn 24:61"
        after = [("mount", "medium"), ("and", "medium"), ("ride,", "medium"), ("ride", "medium"), ("Gn", "roman")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "mount and ride, ride")
        text = "† חֵלֶק n.m. part, portion Gn 14:24"
        after = [("part,", "medium"), ("portion", "medium"), ("Gn", "roman")]
        self.assertEqual(place(text, "n.m.", record(text, "n.m.", after)), "part, portion")

    def test_a_word_s_closing_parenthesis_goes_with_it(self):
        text = "† רֹכֵל n.m. trader, merchant(s) Ez 27:3"
        after = [("trader,", "medium"), ("merchant(s)", "medium"), ("Ez", "roman")]
        self.assertEqual(place(text, "n.m.", record(text, "n.m.", after)), "trader, merchant(s)")
        text = "† עַיִט n.m. bird(s) of prey Gn 15:11"
        after = [("bird(s)", "medium"), ("of", "medium"), ("prey", "medium"), ("Gn", "roman")]
        self.assertEqual(place(text, "n.m.", record(text, "n.m.", after)), "bird(s) of prey")

    def test_a_sign_weighed_on_its_own_is_passed_over(self):
        text = "† [גּוּר] vb. stir up strife, quarrel (cf. גרה)"
        after = [("stir", "medium"), ("up", "medium"), ("strife", "medium"), (",", "roman"), ("quarrel", "medium"),
                 ("(cf.", "roman")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "stir up strife, quarrel")
        text = "† [רָהִיט] n.m. rafters? boards? (as strips)"
        after = [("rafters", "medium"), ("?", "roman"), ("boards", "medium"), ("?", "roman"), ("as", "roman")]
        self.assertEqual(place(text, "n.m.", record(text, "n.m.", after)), "rafters? boards?")

    def test_a_sign_the_first_word_opens_with_is_the_gloss_s(self):
        text = "† עֲבָרִים n.pr.loc. ‘Abarîm, mountains Nu 27:12"
        after = [("‘Abarîm,", "medium"), ("mountains", "medium"), ("Nu", "roman")]
        self.assertEqual(place(text, "n.pr.loc.", record(text, "n.pr.loc.", after)), "‘Abarîm, mountains")
        text = "† [דָּדָה] vb. [move slowly] Is 38:15"
        after = [("[move", "medium"), ("slowly]", "medium"), ("Is", "roman")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "[move slowly]")
        text = "† [דָּדָה] vb. (move slowly, Is 38:15"            # an opening it doesn't close is not the gloss's
        after = [("(move", "medium"), ("slowly,", "medium"), ("Is", "roman")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "move slowly")

    def test_an_end_the_reader_did_not_weigh_surely_gives_none(self):
        text = "† רָכַב vb. mount and ride, ride Gn 24:61"
        cut = [("mount", "medium"), ("and", "medium"), ("ride,", "medium")]          # the list stops in the bold
        self.assertIsNone(gloss.run_of(record("† רָכַב **vb.** mount and ride,", "vb.", cut), "vb.", text))
        unsure = [("mount", "medium"), ("and", "unsure"), ("ride,", "unsure"), ("ride", "unsure"), ("Gn", "roman")]
        self.assertIsNone(gloss.run_of(record(text, "vb.", unsure), "vb.", text))
        first = [("mount", "unsure"), ("and", "roman")]
        self.assertIsNone(gloss.run_of(record("† רָכַב **vb.** mount and", "vb.", first), "vb.", text))
        self.assertIsNone(gloss.run_of(record("† רָכַב **vb.**", "vb.", []), "vb.", text))

    def test_unsure_syriac_or_arabic_is_not_in_doubt(self):
        """Readers give "unsure" to other scripts, never set as a gloss."""
        text = "† חָמַם vb. be or become warm (NH id., Aram. ܚܰܡ)"
        after = [("be", "medium"), ("or", "roman"), ("become", "medium"), ("warm", "medium"), ("(NH", "roman"),
                 ("id.,", "italic"), ("Aram.", "roman"), ("ܚܰܡ)", "unsure")]
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "be or become warm")
        after[-1] = ("warm)", "unsure")
        self.assertIsNone(place(text + " warm", "vb.", record(text[:-1] + " warm)", "vb.", after)))

    def test_a_list_that_does_not_follow_the_mark_is_unreadable(self):
        text = "† נֵצֶר n.m. sprout Is 11:1."
        found = record(text, "n.m.", [("Is", "roman"), ("sprout", "heavy")])
        self.assertIsNone(gloss.run_of(found, "n.m.", text))


class VerdictTests(unittest.TestCase):
    def test_two_agreeing_reads_confirm(self):
        self.assertEqual(gloss.verdict(["sprout", "sprout"]), ("confirmed", "sprout"))
        self.assertEqual(gloss.verdict(["", ""]), ("none", None))

    def test_one_read_or_a_tie_holds(self):
        for slices in (["sprout"], ["sprout", None], ["sprout", "shoot"], ["sprout", ""], [None, None], []):
            self.assertEqual(gloss.verdict(slices), ("held", None), slices)

    def test_two_stated_reads_are_needed(self):
        """A v2 read votes but does not state: with one v3 read it confirms nothing."""
        self.assertEqual(gloss.verdict(["sprout", "sprout"], [True, False]), ("held", None))
        self.assertEqual(gloss.verdict(["sprout", "sprout", "sprout"], [True, False, True]), ("confirmed", "sprout"))
        self.assertEqual(gloss.verdict(["", ""], [False, True]), ("held", None))

    def test_a_third_read_settles_a_disagreement(self):
        self.assertEqual(gloss.verdict(["open eyes", "open", "open"]), ("confirmed", "open"))
        self.assertEqual(gloss.verdict(["open eyes", "open", "open eyes", "open"]), ("held", None))

    def test_the_owner_s_check_settles_a_split_two_stated_reads_give(self):
        """Owner 2026-12-09 (option A): BDB-3710's reads gave "smear" twice and
        "smear or plaster" once, the print "smear or plaster"; reads are taken
        until two stated reads give the check, which then stands."""
        split = ["smear", "smear", "smear or plaster"]
        self.assertEqual(gloss.verdict(split, checked="smear or plaster"), ("confirmed", "smear"))   # one: the vote
        self.assertEqual(gloss.verdict(split + ["smear or plaster"], checked="smear or plaster"),
                         ("confirmed", "smear or plaster"))
        self.assertEqual(gloss.verdict(split + ["smear or plaster"], [True, True, True, False], checked="smear or plaster"),
                         ("held", None))                # two reads, one stating it: the tie stands
        self.assertEqual(gloss.verdict(["", "", "cast", "cast", "cast"], checked=""), ("none", None))

    def test_the_owner_s_ruling_on_a_split_needs_one_stated_read(self):
        """Owner 2026-12-11: where the owner ruled on a split (split: true),
        one stated read giving the ruling settles it (BDB-7406 "long for",
        one read of five); an unstated read, or none, never does."""
        reads = ["long for", "long", "long", "long", "long"]
        self.assertEqual(gloss.verdict(reads, checked="long for"), ("confirmed", "long"))
        self.assertEqual(gloss.verdict(reads, checked="long for", split=True), ("confirmed", "long for"))
        self.assertEqual(gloss.verdict(reads, [False, True, True, True, True], checked="long for", split=True),
                         ("confirmed", "long"))
        self.assertEqual(gloss.verdict(["long"] * 3, checked="long for", split=True), ("confirmed", "long"))

    def test_a_case_any_read_doesn_t_print_is_held(self):
        def reads_of(*words):
            return [record(f"† רֶכֶשׁ **n.m.** **{word}** (connex.)", "n.m.", [(word, "medium"), ("(connex.)", "roman")],
                           read=f"BDB-1.{n}") for n, word in enumerate(words, 1)]
        definition = bold_mark("† רֶכֶשׁ n.m. Steeds (connex.)", "n.m.")
        self.assertEqual(gloss.head_verdict(definition, reads_of("steeds", "steeds"))["verdict"], "held")
        self.assertEqual(gloss.head_verdict(definition, reads_of("Steeds", "steeds", "steeds"))["verdict"], "held")
        self.assertEqual(gloss.head_verdict(definition, reads_of("steeds", "Steeds", "Steeds"))["verdict"], "held")
        definition = bold_mark("† רֶכֶשׁ n.m. steeds (connex.)", "n.m.")
        self.assertEqual(gloss.head_verdict(definition, reads_of("steeds", "steeds"))["gloss"], "steeds")

    def test_a_v2_read_in_another_case_holds_the_head(self):
        """v3 reads' case is checked by their stretches; a v2 read giving the
        slice is checked here, whichever read it is."""
        def read_of(word, n, bold="weights"):
            return record(f"† רֶכֶשׁ **n.m.** **{word}** (connex.)", "n.m.", [(word, "medium"), ("(connex.)", "roman")],
                          read=f"BDB-1.{n}", bold=bold)
        definition = bold_mark("† רֶכֶשׁ n.m. Steeds (connex.)", "n.m.")
        stated = [read_of("Steeds", 1), read_of("Steeds", 2)]
        self.assertEqual(gloss.head_verdict(definition, stated)["gloss"], "Steeds")
        for found in (stated + [read_of("steeds", 3, None)], [read_of("steeds", 3, None)] + stated):
            out = gloss.head_verdict(definition, found)
            self.assertEqual((out["verdict"], out.get("reason")), ("held", "the print's case differs"))

    def test_case_is_compared_word_by_word_within_the_gloss(self):
        def reads_of(gloss_words, later="the Strong"):
            words = gloss_words.split()
            return [record(f"† אֵל **n.m.** **{gloss_words}** {later}", "n.m.",
                           [(word, "medium") for word in words] + [(word, "roman") for word in later.split()],
                           read=f"BDB-1.{n}") for n in (1, 2)]
        definition = bold_mark("† אֵל n.m. god, God the Strong", "n.m.")
        self.assertEqual(gloss.head_verdict(definition, reads_of("god, God"))["gloss"], "god, God")
        self.assertEqual(gloss.head_verdict(definition, reads_of("God, God"))["verdict"], "held")
        definition = bold_mark("† אֵל n.m. strong the Strong", "n.m.")
        self.assertEqual(gloss.head_verdict(definition, reads_of("strong"))["gloss"], "strong")
        # tokens alike ("Mac Leod" and "MacLeod" split alike), words not: held
        definition = bold_mark("† אֵל n.m. Mac Leod the Strong", "n.m.")
        self.assertEqual(gloss.head_verdict(definition, reads_of("MacLeod"))["reason"], "the reads' words differ from the text's")

    def test_no_part_of_speech_no_gloss(self):
        """Reads that would confirm a gloss after a mark the head reader
        refuses to name."""
        from unittest import mock
        import bdb_aquifer_head as head
        definition = bold_mark("† רֶכֶשׁ n.m. steeds (connex.)", "n.m.")
        found = [record("† רֶכֶשׁ **n.m.** **steeds** (connex.)", "n.m.", [("steeds", "medium"), ("(connex.)", "roman")],
                        read=f"BDB-1.{n}") for n in (1, 2)]
        named = head.read(definition["text"], definition["annotations"])
        self.assertEqual(gloss.head_verdict(definition, found)["gloss"], "steeds")
        refused = head.Head(mark_start=named.mark_start, mark_end=named.mark_end, mark=named.mark, reason="refused")
        with mock.patch.object(gloss.head, "read", return_value=refused):
            self.assertEqual(gloss.head_verdict(definition, found)["verdict"], "held")


class StatedTests(unittest.TestCase):
    """Prompt v3: the reader states the bold stretches; the gate needs two
    reads whose stated answer, weights and signs agree."""
    def verdict(self, text, mark, after, bolds, prompt="v3"):
        definition = bold_mark(text, mark)
        found = [record(text, mark, after, read=f"BDB-1.{n}", bold=bold if prompt == "v3" else None)
                 for n, bold in enumerate(bolds, 1)]
        return gloss.head_verdict(definition, found)

    def test_stretches_joined_as_printed(self):
        text = "† [עָלַל] vb. denom. act or play the child;—only Pō‘. Pt. עַמִּי Is 3:12"
        after = [("act", "medium"), ("or", "roman"), ("play", "medium"), ("the", "medium"), ("child", "medium"),
                 ("only", "roman"), ("Pō‘.", "heavy"), ("Pt.", "italic"), ("עַמִּי", "hebrew")]
        stated = ["act", "play the child"]
        self.assertEqual(self.verdict(text, "vb. denom.", after, [stated, stated])["gloss"], "act or play the child")

    def test_two_stretches_too_far_apart_give_the_first(self):
        """Three words between, or "fig." (not a connector): the first stands."""
        text = "† יְאֹר n.m. stream of the Nile, stream, canal (Egypt."
        after = [("stream", "medium"), ("of", "roman"), ("the", "roman"), ("Nile,", "roman"), ("stream,", "medium"),
                 ("canal", "medium"), ("(Egypt.", "roman")]
        stated = ["stream", "stream, canal"]
        self.assertEqual(self.verdict(text, "n.m.", after, [stated, stated])["gloss"], "stream")
        text = "† [רָקַע] vb. beat out, fig. beat down, subdue (NH"
        after = [("beat", "medium"), ("out,", "medium"), ("fig.", "roman"), ("beat", "medium"), ("down,", "medium"),
                 ("subdue", "medium"), ("(NH", "roman")]
        stated = ["beat out,", "beat down, subdue"]
        self.assertEqual(self.verdict(text, "vb.", after, [stated, stated])["gloss"], "beat out")

    def test_reads_without_stretches_vote_but_never_confirm(self):
        text = "† נֵצֶר n.m. sprout, shoot Is 11:1."
        after = [("sprout,", "medium"), ("shoot", "medium"), ("Is", "roman")]
        self.assertEqual(self.verdict(text, "n.m.", after, [None, None, None], prompt="v2")["verdict"], "held")
        mixed = gloss.head_verdict(bold_mark(text, "n.m."), [
            record(text, "n.m.", after, read="BDB-1.1", bold=None), record(text, "n.m.", after, read="BDB-1.2"),
            record(text, "n.m.", after, read="BDB-1.3")])
        self.assertEqual(mixed["gloss"], "sprout, shoot")
        none = [("Is", "roman")]
        self.assertEqual(self.verdict("† נֵצֶר n.m. Is 11:1.", "n.m.", none, [[], []])["verdict"], "none")

    def test_a_bold_id_stated_alone_states_no_gloss(self):
        """"id." is the entry before's gloss, never the head's (owner
        2026-12-11): a reader that weighs it bold and states it agrees with
        one that weighs it roman and states nothing."""
        text = "† מַרְצֶ֫פֶת n.f. id.;—cstr. אֲבָנִים ´מ: 2 K 16:17."
        after = [("id.;—", "medium"), ("cstr.", "roman"), ("אֲבָנִים", "hebrew")]
        self.assertEqual(self.verdict(text, "n.f.", after, [["id."], []])["verdict"], "none")
        self.assertEqual(self.verdict(text, "n.f.", after, [["id."], ["id."]])["verdict"], "none")
        held = self.verdict(text, "n.f.", after, [["id. cstr."], []])      # more than "id.": still weighed against
        self.assertEqual(held["verdict"], "held")

    def test_a_gloss_after_an_etymology_s_parenthesis(self):
        """Owner 2026-12-11: "adv. (cf. Ar. …) at that time, then": the bold
        after a parenthesis right after the mark is the gloss, where nothing
        bold comes before it; a gloss's own parenthesis is the gloss's."""
        text = "† אָז adv. (cf. Ar. id., also BAram.) at that time, then (late) Gn 2:5"
        after = [("(cf.", "roman"), ("Ar.", "roman"), ("id.,", "italic"), ("also", "roman"), ("BAram.)", "roman"),
                 ("at", "medium"), ("that", "medium"), ("time,", "medium"), ("then", "medium"), ("(late)", "roman")]
        self.assertEqual(self.verdict(text, "adv.", after, [["at that time, then"]] * 2)["gloss"], "at that time, then")
        short = after[:4]                                # the list stops inside the note: it can't say
        self.assertEqual(self.verdict(text, "adv.", short, [[]] * 2)["verdict"], "held")
        own = "† [מַנּוֺס] n.m. (flight) fugitive (Ar. id.)"
        after = [("(flight)", "medium"), ("fugitive", "medium"), ("(Ar.", "roman"), ("id.)", "italic")]
        self.assertEqual(self.verdict(own, "n.m.", after, [["(flight) fugitive"]] * 2)["gloss"], "(flight) fugitive")

    def test_the_parenthesis_is_the_note_s_in_any_script(self):
        """Hebrew within the note, before its first Latin word or before its
        close, is the note's (BDB-5772 "(? = מִשְׁעִית cf. Thes Sm) cleansing",
        BDB-282 "see מֵאָז) at that time"); Hebrew after the close is not."""
        for text, after in (
                ("† מִשְׁעִי n.[m.] (? = מִשְׁעִית cf. Thes Sm) cleansing, only Ez 16:4",
                 [("(?", "roman"), ("=", "roman"), ("מִשְׁעִית", "hebrew"), ("cf.", "roman"), ("Thes", "roman"),
                  ("Sm)", "roman"), ("cleansing,", "medium"), ("only", "roman")]),
                ("† מִשְׁעִי n.[m.] (cf. Thes, see מֵאָז) cleansing, only Ez 16:4",
                 [("(cf.", "roman"), ("Thes,", "roman"), ("see", "roman"), ("מֵאָז)", "hebrew"),
                  ("cleansing,", "medium"), ("only", "roman")])):
            self.assertEqual(self.verdict(text, "n.[m.]", after, [["cleansing"]] * 2)["gloss"], "cleansing", text)
        text = "† מִשְׁעִי n.[m.] (cf. Thes) מֵאָז cleansing, only Ez 16:4"
        after = [("(cf.", "roman"), ("Thes)", "roman"), ("מֵאָז", "hebrew"), ("cleansing,", "medium"), ("only", "roman")]
        self.assertNotEqual(self.verdict(text, "n.[m.]", after, [["cleansing"]] * 2).get("gloss"), "cleansing")

    def test_a_v4_read_with_no_bold_past_the_note_finds_none(self):
        """A v4 read reads on past the note: no bold in it or after it is
        no head gloss. A v3 read may stop inside the note: it can't say."""
        text = "† אֲרִאֵלִם n.m.pl. (form & meaning dub. v. infr.)—only in Is 33:7; Ges heroes"
        after = [("(form", "roman"), ("&", "roman"), ("meaning", "roman"), ("dub.", "roman"), ("v.", "roman"),
                 ("infr.)—only", "roman"), ("in", "roman"), ("Is", "roman"), ("33:7;", "roman"), ("Ges", "roman"),
                 ("heroes", "italic")]
        definition = bold_mark(text, "n.m.pl.")
        def found(prompt):
            return [dict(record(text, "n.m.pl.", after, read=f"BDB-1.{n}", bold=[]), promptFile=prompt) for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(definition, found("prompt_v4.md"))["verdict"], "none")
        self.assertEqual(gloss.head_verdict(definition, found("prompt_v3.md"))["verdict"], "held")

    def test_a_sense_list_is_the_numbered_glosses_joined(self):
        """Owner 2026-12-11: "1. lady, queen, 1 K 11:19; 2. queen-mother, 1 K
        15:13": each next number's bold gloss joins the list past the sense's
        citations; a gloss not bold ends it; a read that stops short of a
        number the text has can't say; place() finds each piece again."""
        text = "† גְּבִירָה n.f. 1. lady, queen, 1 K 11:19; 2. queen-mother, 1 K 15:13 = 2 Ch 15:16."
        after = [("1.", "heavy"), ("lady,", "medium"), ("queen,", "medium"), ("1 K 11^{19};", "roman"),
                 ("2.", "heavy"), ("queen-mother,", "medium"), ("1 K 15^{13}", "roman"), ("=", "roman"),
                 ("2 Ch 15^{16}.", "roman")]
        out = self.verdict(text, "n.f.", after, [["lady, queen,", "queen-mother,"]] * 2)
        self.assertEqual((out["gloss"], out["pieces"]), ("1. lady, queen; 2. queen-mother",
                                                         ["1. lady, queen", "2. queen-mother"]))
        mark_end = text.index("n.f.") + len("n.f.")
        self.assertEqual(gloss.place(text, mark_end, out), "1. lady, queen; 2. queen-mother")
        self.assertIsNone(gloss.place(text.replace("queen-mother", "queen-mothers"), mark_end, out))
        italic = after[:5] + [("queen-mother,", "italic")] + after[6:]  # italic is a sense's gloss too (owner)
        self.assertEqual(self.verdict(text, "n.f.", italic, [["lady, queen,"]] * 2)["gloss"],
                         "1. lady, queen; 2. queen-mother")
        noted = "† מַלְבֵּן n.m. 1. brick-mould; 2. quadrangle (on meaning brick-mould, and fig. something)"   # BDB-4787
        after4787 = [("1.", "heavy"), ("brick-mould;", "medium"), ("2.", "heavy"), ("quadrangle", "medium"),
                     ("(on", "roman"), ("meaning", "roman"), ("brick-mould,", "italic"), ("and", "roman"),
                     ("fig.", "roman"), ("something)", "roman")]
        self.assertEqual(self.verdict(noted, "n.m.", after4787, [["brick-mould;", "quadrangle"]] * 2)["gloss"],
                         "1. brick-mould; 2. quadrangle")              # a note's light words carry nothing on
        light = after4787[:4] + [("and", "roman"), ("something", "italic"), ("rectangular", "roman")]
        self.assertEqual(self.verdict("† מַלְבֵּן n.m. 1. brick-mould; 2. quadrangle and something rectangular", "n.m.", light,
                                      [["brick-mould;", "quadrangle"]] * 2).get("gloss"), "1. brick-mould; 2. quadrangle")
        pipe = "† מוּצָקָה n.f. 1. pipe (through which oil is poured) Zc 4:2."   # an italic note after the gloss
        after4093 = [("1.", "heavy"), ("pipe", "medium"), ("(through", "italic"), ("which", "italic"), ("oil", "italic"),
                     ("is", "roman"), ("poured)", "roman"), ("Zc 4^{2}.", "roman")]
        self.assertEqual(self.verdict(pipe, "n.f.", after4093, [["pipe"]] * 2).get("gloss"), "pipe")
        past = "† מַהֲמֹרוֺת n.f.pl. 1. desire ; 2. chasm, fig. destruction (cf. Ar.)"   # BDB-2312: bold past the list
        after2312 = [("1.", "heavy"), ("desire", "medium"), (";", "roman"), ("2.", "heavy"), ("chasm,", "medium"),
                     ("fig.", "roman"), ("destruction", "medium"), ("(cf.", "roman"), ("Ar.)", "roman")]
        self.assertEqual(self.verdict(past, "n.f.pl.", after2312, [["desire", "chasm,", "destruction"]] * 2)["gloss"],
                         "1. desire ; 2. chasm")
        self.assertEqual(self.verdict(text, "n.f.", after[:4], [["lady, queen,"]] * 2)["verdict"], "held")
        named = "† אָבֵל n.f. 1. meadow (?) 1 S 6:18. 2. n.pr.loc. city in N. Isr."   # BDB-66: a name, not a gloss
        after = [("1.", "heavy"), ("meadow", "medium"), ("(?)", "roman"), ("1 S 6^{18}.", "roman"), ("2.", "heavy"),
                 ("n.pr.loc.", "heavy"), ("city", "roman"), ("in", "roman"), ("N.", "roman"), ("Isr.", "roman")]
        self.assertEqual(self.verdict(named, "n.f.", after, [["meadow"]] * 2)["gloss"], "meadow (?)")   # sense 1 alone:
        # its gloss without the "1.", which reads as an error (owner 2026-12-11)
        noted = "† [חָלַשׁ] vb. 1. be weak, prostrate. 2. (si vera l.) weaken, disable, prostrate (Aram."   # BDB-3135
        after3135 = [("1.", "heavy"), ("be", "medium"), ("weak,", "medium"), ("prostrate.", "medium"), ("2.", "heavy"),
                     ("(si", "roman"), ("vera", "roman"), ("l.)", "roman"), ("weaken,", "medium"), ("disable,", "medium"),
                     ("prostrate", "medium"), ("(Aram.", "roman")]
        out = self.verdict(noted, "vb.", after3135, [["be weak, prostrate.", "weaken, disable, prostrate"]] * 2)
        self.assertEqual((out["gloss"], out["pieces"]), ("1. be weak, prostrate; 2. weaken, disable, prostrate",
                                                         ["1. be weak, prostrate", "2. weaken, disable, prostrate"]))
        self.assertEqual(gloss.place(noted, noted.index("vb.") + 3, out), out["gloss"])   # past the note again
        bare = "† [נָשַׁל] vb. 1. intrans. slip or drop off; 2. draw off (NH)"     # BDB-6374: "1." with no bold after it
        after = [("1.", "heavy"), ("intrans.", "roman"), ("slip", "medium"), ("or", "roman"), ("drop", "medium"),
                 ("off;", "medium"), ("2.", "heavy"), ("draw", "medium"), ("off", "medium"), ("(NH)", "roman")]
        held = self.verdict(bare, "vb.", after, [["slip", "drop off;", "draw off"]] * 2)
        self.assertEqual((held["verdict"], set(held["reads"].values())), ("held", {None}))   # no read can say

    def test_a_list_s_stated_stretches_cover_its_bold_in_order(self):
        self.assertTrue(gloss.listed("1. loosen. 2. abide", ["loosen", "abide"], ["loosen.", "abide"]))   # BDB-11488
        self.assertTrue(gloss.listed("1. desire ; 2. chasm", ["desire;", "chasm,", "destruction"], ["desire;", "chasm,"]))
        self.assertFalse(gloss.listed("1. desire ; 2. chasm", ["desire;"], ["desire;", "chasm,"]))   # bold not stated
        self.assertFalse(gloss.listed("1. desire ; 2. chasm", ["chasm", "desire"], ["desire;", "chasm,"]))  # out of order
        self.assertTrue(gloss.listed("1. be weak, prostrate; 2. weaken", ["be weak, prostrate.", "weaken"],
                                     ["be", "weak,", "prostrate.", "weaken"]))                     # BDB-3135: its stop
        self.assertTrue(gloss.listed("mistress", [], []))                  # BDB-1353: italic, nothing bold to state
        self.assertFalse(gloss.listed("mistress", [], ["mistress"]))

    def test_a_numbered_head_gloss_is_the_whole_list(self):
        """Owner 2026-12-11: "vb. 1. be light, worthless, 2. make light of"
        is the head's gloss, numbers and all; a read stating its bold
        stretches without the numbers states it."""
        text = "† [זָלַל] vb. 1. be light, worthless, 2. make light of (As. zalâlu)"
        after = [("1.", "heavy"), ("be", "medium"), ("light,", "medium"), ("worthless,", "medium"), ("2.", "heavy"),
                 ("make", "medium"), ("light", "medium"), ("of", "medium"), ("(As.", "roman")]
        stated = ["be light, worthless,", "make light of"]
        self.assertEqual(self.verdict(text, "vb.", after, [stated, stated])["gloss"],
                         "1. be light, worthless, 2. make light of")
        roman = after[:4] + [("2.", "heavy"), ("make", "roman"), ("light", "roman"), ("of", "roman")] + after[8:]
        self.assertEqual(self.verdict(text, "vb.", roman, [stated[:1]] * 2)["gloss"], "be light, worthless")   # sense 1
        # alone: without its "1."
        unnumbered = "† [זָלַל] vb. be light, worthless, 2. make light of (As."   # no "1.": the run stops at "2."
        self.assertEqual(self.verdict(unnumbered, "vb.", after[1:], [stated[:1]] * 2)["gloss"], "be light, worthless")

    def test_stretches_that_disagree_with_their_weights_hold_the_head(self):
        text = "† נֵצֶר n.m. sprout, shoot Is 11:1."
        after = [("sprout,", "medium"), ("shoot", "medium"), ("Is", "roman")]
        held = self.verdict(text, "n.m.", after, [["sprout, shoot"], ["sprout, shoot"], ["sprout"]])
        self.assertEqual((held["verdict"], held["reason"]), ("held", "a read's stretches and weights disagree"))
        self.assertIn("weighed", held["notes"]["BDB-1.3"])

    def test_signs_the_reader_copies_witness_the_edges(self):
        text = "† [רָהִיט] n.m. rafters? boards? (as strips)"
        after = [("rafters", "medium"), ("?", "roman"), ("boards", "medium"), ("?", "roman"), ("as", "roman")]
        stated = ["rafters ? boards ?"]
        self.assertEqual(self.verdict(text, "n.m.", after, [stated, stated])["gloss"], "rafters? boards?")
        text = "† [הָרַס] vb. tear down (?) (NH"                  # a separate "(?)": one reader copies it (owner: kept)
        after = [("tear", "medium"), ("down", "medium"), ("(?)", "roman"), ("(NH", "roman")]
        kept = self.verdict(text, "vb.", after, [["tear down"], ["tear down (?)"], ["tear down"]])
        self.assertEqual((kept["verdict"], kept["gloss"]), ("confirmed", "tear down (?)"))
        text = "† עֲבָרִים n.pr.loc. ‘Abarîm, mountains Nu 27:12"
        after = [("‘Abarîm,", "medium"), ("mountains", "medium"), ("Nu", "roman")]
        stated = ["ʿAbarîm, mountains"]
        self.assertEqual(self.verdict(text, "n.pr.loc.", after, [stated, stated])["gloss"], "‘Abarîm, mountains")
        self.assertEqual(self.verdict(text, "n.pr.loc.", after, [["Abarîm, mountains"]] * 2)["verdict"], "held")

    def test_the_full_stop_of_the_sentence_a_gloss_ends_is_not_the_gloss_s(self):
        """BDB-1954: both readers copy "violence." with its full stop; any
        other sign at the end still holds the head."""
        text = "† [גְּרוּשָׁה] n.f. expulsion, violence. Only pl. sf. Ez 45:9"
        after = [("expulsion,", "medium"), ("violence.", "medium"), ("Only", "roman"), ("pl.", "roman")]
        stated = ["expulsion, violence."]
        self.assertEqual(self.verdict(text, "n.f.", after, [stated, stated])["gloss"], "expulsion, violence")
        self.assertTrue(gloss.signs_agree("act or play", ["act", "play."]))
        self.assertFalse(gloss.signs_agree("expulsion, violence", ["expulsion, violence?"]))
        self.assertFalse(gloss.signs_agree("expulsion, violence", ["expulsion. violence"]))

    def test_the_dash_of_the_semicolon_dash_after_a_gloss_is_not_the_gloss_s(self):
        """BDB-6671: a reader bolds "number;—" (the print's separator); the
        other states "number". A dash inside the gloss is still a sign."""
        text = "† [סְפֹרָה] n.f. number;—pl. abs. Psalm 71:15"
        after = [("number;—", "medium"), ("pl.", "roman"), ("abs.", "roman")]
        self.assertEqual(self.verdict(text, "n.f.", after, [["number;—"], ["number"]])["gloss"], "number")
        self.assertTrue(gloss.signs_agree("lop off boughs", ["lop off boughs;—"]))
        self.assertTrue(gloss.signs_agree("dainty (food), delight", ["dainty", "delight;—"]))
        self.assertFalse(gloss.signs_agree("go up, ascend", ["go up—ascend"]))

    def test_one_stretch_witnesses_the_signs_of_the_whole_slice(self):
        """BDB-1276: the stretch has its comma and the weighed list does not;
        with two stretches the words between are witnessed by the list."""
        text = "† [בָּלַק] vb. waste, lay waste (As. balâḳu"
        after = [("waste", "medium"), ("lay", "medium"), ("waste", "medium"), ("(As.", "roman")]
        stated = ["waste, lay waste"]
        self.assertEqual(self.verdict(text, "vb.", after, [stated, stated])["gloss"], "waste, lay waste")
        text = "† [עָלַל] vb. act, or play the child;—only Pō‘."
        after = [("act", "medium"), ("or", "roman"), ("play", "medium"), ("the", "medium"), ("child", "medium"),
                 ("only", "roman"), ("Pō‘.", "heavy")]
        held = self.verdict(text, "vb.", after, [["act", "play the child"]] * 2)
        self.assertEqual((held["verdict"], held.get("reason")), ("held", "signs differ"))

    def test_the_mark_s_attributes_copied_into_a_stretch_are_the_mark_s(self):
        """BDB-3706: the reader's mark is "n.[m.]", the text's "n.[m.] pl. abstr."."""
        text = "† טִפֻּחִים n.[m.] pl. abstr. dandling, עֹלֲלֵי La 2:20."
        after = [("pl.", "heavy"), ("abstr.", "heavy"), ("dandling,", "medium"), ("עֹלֲלֵי", "hebrew"), ("La", "roman")]
        found = [record("† טִפֻּחִים **n.[m.]** **pl. abstr.** dandling, עֹלֲלֵי La 2:20.", "n.[m.]", after,
                        read=f"BDB-1.{n}", bold=["pl. abstr. dandling"]) for n in (1, 2)]
        definition = bold_mark(text, "n.[m.] pl. abstr.")
        self.assertEqual(gloss.head_verdict(definition, found)["gloss"], "dandling")

    def test_stretches_join_in_a_chain_each_gap_light(self):
        """Owner 2026-12-09 (BDB-3710: "smear, plaster, stick, glue are all
        bold"): stretches join while every gap is light words an interrupted
        run may carry; a gap too wide anywhere leaves the first alone."""
        text = "† [טָפַל] vb. smear or plaster (over), stick, glue (NH id., besmear"
        after = [("smear", "medium"), ("or", "roman"), ("plaster", "medium"), ("(over),", "roman"), ("stick,", "medium"),
                 ("glue", "medium"), ("(NH", "roman"), ("id.,", "italic"), ("besmear", "italic")]
        found = record(text, "vb.", after, bold=["smear", "plaster", "stick, glue"])
        mark_end = text.index("vb.") + len("vb.")
        self.assertEqual(gloss.stated_of(found, text, mark_end, []),
                         (["smear", "or", "plaster", "over", "stick", "glue"], ["smear", "plaster", "stick, glue"]))
        text = "† [עָלַל] vb. act or play the child, fig. the man;—only Pō‘."
        found = record(text, "vb.", after, bold=["act", "play the child", "man"])   # "fig. the": not light
        self.assertEqual(gloss.stated_of(found, text, mark_end, []), (["act"], ["act"]))
        found = record(text, "vb.", after, bold=["act", "play the child"])
        self.assertEqual(gloss.stated_of(found, text, mark_end, [])[1], ["act", "play the child"])

    def test_letters_the_read_left_out_between_mark_and_gloss_place_nothing(self):
        """BDB-6260 with its Hebrew weight left out of both lists: the text's
        "= נָצָה =" still stands between the mark and "fly"."""
        text = "† [נוּץ] vb. = נָצָה = fly, acc. Thes"
        after = [("=", "roman"), ("=", "roman"), ("fly,", "medium"), ("acc.", "roman")]
        found = [record(text, "vb.", after, read=f"BDB-1.{n}", bold=["fly"]) for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "vb."), found)["verdict"], "confirmed")
        self.assertIsNone(gloss.gloss_of(text, text.index("vb.") + 3, [], ["fly"]))

    def test_the_read_s_next_word_is_the_text_s(self):
        """BDB-9086 with the second "ride" left out by both readers; a siglum
        the text spells out ("𝔊" as "LXX") is not a word to compare."""
        text = "† רָכַב vb. mount and ride, ride (NH = BH)"
        opening = "† רָכַב **vb.** **mount and ride,** (NH = BH)"
        after = [("mount", "medium"), ("and", "medium"), ("ride,", "medium"), ("(NH", "roman"), ("=", "roman")]
        found = [record(opening, "vb.", after, read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "vb."), found)["verdict"], "confirmed")
        text = "† תְּנוּךְ n.[m.] tip (LXX λοβὸς)"
        opening = "† תְּנוּךְ **n.[m.]** **tip** (𝔊 λοβὸς)"
        after = [("tip", "medium"), ("(𝔊", "roman"), ("λοβὸς)", "roman")]
        found = [record(opening, "n.[m.]", after, read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.[m.]"), found)["gloss"], "tip")

    def test_what_the_read_weighed_next_is_right_after_the_gloss(self):
        """Round 4: both reads drop the gloss's last word. BDB-7728 "horrid
        thing (thing to shudder at)", whose parenthesis has "thing" too;
        BDB-3326 "delight, pleasure;—חֵפֶץ", where Hebrew follows."""
        text = "† מִפְלֶצֶת n.f. horrid thing (thing to shudder at)"
        whole = [("horrid", "medium"), ("thing", "medium"), ("(thing", "roman"), ("to", "roman"), ("shudder", "roman")]
        found = [record(f"† מִפְלֶצֶת **n.f.** **horrid thing** (thing to shudder at)", "n.f.", whole,
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.f."), found)["gloss"], "horrid thing")
        found = [record(f"† מִפְלֶצֶת **n.f.** **horrid** (thing to shudder at)", "n.f.", [whole[0]] + whole[2:],
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.f."), found)["verdict"], "confirmed")
        text = "† חֵפֶץ n.m. delight, pleasure;—חֶפְצְךָ Is 54:12"
        whole = [("delight,", "medium"), ("pleasure;", "medium"), ("—[Hebrew]", "hebrew"), ("Is", "roman")]
        found = [record("† חֵפֶץ **n.m.** **delight, pleasure**;—[Hebrew] Is 54:12", "n.m.", whole,
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["gloss"], "delight, pleasure")
        found = [record("† חֵפֶץ **n.m.** **delight,** [Hebrew] Is 54:12", "n.m.", [whole[0]] + whole[2:],
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "confirmed")
        # Hebrew the reads left out between the gloss and their next word: the next word matches, the gap doesn't
        text = "† [נוּץ] vb. fly, נָצָה acc. Thes"
        found = [record("† [נוּץ] **vb.** **fly,** acc. Thes", "vb.", [("fly,", "medium"), ("acc.", "roman"),
                                                                     ("Thes", "roman")], read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "vb."), found)["verdict"], "confirmed")
        # two tokens, not three: the digitisation expands the print's abbreviations ("Aram." printed, "cf. Ar.")
        text = "† [טוּחַ] vb. coat, besmear (NH id.; cf. Ar. foo)"
        after = [("coat,", "medium"), ("besmear", "medium"), ("(NH", "roman"), ("id.;", "roman"), ("Aram.", "roman")]
        found = [record("† [טוּחַ] **vb.** **coat, besmear** (NH id.; Aram. foo)", "vb.", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "vb."), found)["gloss"], "coat, besmear")
        # a siglum the text spells out with a suffix ("𝔊L", "LXXL") can't say
        text = "† תְּנוּךְ n.[m.] tip (LXXL λοβὸς)"
        after = [("tip", "medium"), ("(𝔊L", "roman"), ("λοβὸς)", "roman")]
        found = [record("† תְּנוּךְ **n.[m.]** **tip** (𝔊L λοβὸς)", "n.[m.]", after, read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.[m.]"), found)["gloss"], "tip")
        # shard 2 (BDB-1387): the print's Hebrew after the gloss, which the digitisation leaves out; the read's
        # next Latin words are the text's. A read that left out a gloss word still meets that word there.
        text = "† בֶּצַע n.m. gain, profit—Gn 37:26 + 7 t."
        after = [("gain,", "medium"), ("profit", "medium"), ("[Hebrew]", "hebrew"), ("Gn 37^{26}", "roman"), ("+", "roman")]
        found = [record("† בֶּצַע **n.m.** **gain, profit**—[Hebrew] Gn 37^{26} + 7 t.", "n.m.", after,
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["gloss"], "gain, profit")
        found = [record("† בֶּצַע **n.m.** **gain,** [Hebrew] Gn 37^{26}", "n.m.", [after[0]] + after[2:],
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "confirmed")
        found = [record("† בֶּצַע **n.m.** **gain, profit** [Hebrew]", "n.m.", after[:3], read=f"BDB-1.{n}")
                 for n in (1, 2)]                         # nothing Latin weighed after the Hebrew: can't say
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "confirmed")

    def test_the_print_s_psalm_sign_and_script_placeholders(self):
        """Shard 1: the print's "ψ" is the digitised "Psalm" (BDB-551, 1089);
        a reader's "[Syriac]" is no Latin word (BDB-773); a digitised word run
        on from its raised part meets the reader's two ("GFMPOS", BDB-799)."""
        self.assertEqual(gloss.read_tokens("ψ 56^{1}"), ["psalm", "56", "1"])
        self.assertEqual(gloss.read_tokens("(cf. [Syriac] elbow)"), ["cf", "elbow"])
        self.assertEqual(gloss.script_of("[Syriac]"), "other")
        text = "† אֵלֶם n.[m.] silence, Psalm 56:1 (title) vid. Ol"
        after = [("silence,", "medium"), ("ψ 56^{1}", "roman"), ("(title)", "roman"), ("vid.", "roman")]
        found = [record("† אֵלֶם **n.[m.]** **silence,** ψ 56^{1} (title) vid. Ol", "n.[m.]", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.[m.]"), found)["gloss"], "silence")
        text = "† אֲחַז n.m. joining, joint (cf. ܝܰܨܺܝܠܴܐ elbow)—pl."
        after = [("joining,", "medium"), ("joint", "medium"), ("(cf.", "roman"), ("[Syriac]", "roman"), ("elbow)", "roman")]
        found = [record("† אֲחַז **n.m.** **joining, joint** (cf. [Syriac] elbow)", "n.m.", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["gloss"], "joining, joint")
        text = "† אֶרֶג n.m. loom (v. GFMPOS Oct.1889)—Ju 16:4"
        after = [("loom", "medium"), ("(v.", "roman"), ("GFM^{POS}", "roman"), ("Oct.", "roman")]
        opening = "† אֶרֶג **n.m.** **loom** (v. GFM^{POS} Oct."
        found = [record(opening, "n.m.", after, read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["gloss"], "loom")
        # word boundaries must agree on the first token ("vg fm" is not "v gfm"), though the letters run on alike
        text = "† אֶרֶג n.m. loom (vg fm Oct.1889)"
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "confirmed")
        # the first token must still be the text's: a word the reads left out of the gloss shows there
        text = "† אֶרֶג n.m. loom, web (v. GFMPOS Oct.1889)"
        found = [record(opening, "n.m.", after, read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "confirmed")

    def test_the_first_word_after_may_be_glued_to_its_superscript(self):
        """Shard 4: "(Lag^{l. c.})", digitised "(Lagl. c.)" (BDB-3369): the
        text's first token is the read's first and its raised part's first."""
        opening = "† [חָצֵר] **n.m.** **settled abode, village** (Lag^{l. c.})—always"

        def verdict(text, weight="superscript"):
            after = [("settled", "medium"), ("abode,", "medium"), ("village", "medium"), ("(Lag", "roman"),
                     ("l. c.", weight), ("always", "roman")]
            found = [record(opening, "n.m.", after, read=f"BDB-1.{n}") for n in (1, 2)]
            return gloss.head_verdict(bold_mark(text, "n.m."), found)
        self.assertEqual(verdict("† [חָצֵר] n.m. settled abode, village (Lagl. c.)—always pl.")["gloss"],
                         "settled abode, village")
        self.assertNotEqual(verdict("† [חָצֵר] n.m. settled abode, village (Lagl. c.)—always pl.", "roman")["verdict"],
                            "confirmed")                # a roman word after is a word of its own
        self.assertNotEqual(verdict("† [חָצֵר] n.m. settled abode, village (Lagx c.)—always pl.")["verdict"],
                            "confirmed")                # glued to something else
        self.assertNotEqual(verdict("† [חָצֵר] n.m. settled abode, village (Laglong c.)—always pl.")["verdict"],
                            "confirmed")                # or to more than the raised part's first token

    def test_a_skipped_word_of_several_tokens_is_taken_out_of_the_gap_once(self):
        """A camel-cased word gives several tokens with one span: taking it
        out once per token ate the Hebrew after it."""
        text = "† [נוּץ] vb. AbCdEf = נָצָה = fly, acc."
        self.assertIsNone(gloss.gloss_of(text, text.index("vb.") + 3, ["ab", "cd", "ef"], ["fly"]))
        text = "† [נוּץ] vb. AbCdEf fly, acc."
        self.assertEqual(gloss.gloss_of(text, text.index("vb.") + 3, ["ab", "cd", "ef"], ["fly"]), "fly")

    def test_a_joined_gloss_is_witnessed_whole(self):
        """A sign the text has inside a join but no reader weighed holds the
        head; a query within it is the print's, kept (BDB-3979)."""
        after = [("act", "medium"), ("or", "roman"), ("play", "medium"), ("the", "medium"), ("child;—", "medium"),
                 ("only", "roman"), ("Pō‘.", "heavy")]
        clean = "† [עָלַל] vb. act or play the child;—only Pō‘."
        stated = ["act", "play the child"]
        self.assertEqual(self.verdict(clean, "vb.", after, [stated, stated])["gloss"], "act or play the child")
        stray = "† [עָלַל] vb. act] or play the child;—only Pō‘."
        held = self.verdict(stray, "vb.", after, [stated, stated])
        self.assertEqual((held["verdict"], held["reason"]), ("held", "signs differ"))
        text = "† [יָנָה] vb. suppress (?), oppress, maltreat (NH"
        after = [("suppress", "medium"), ("(?),", "roman"), ("oppress,", "medium"), ("maltreat", "medium"),
                 ("(NH", "roman")]
        kept = self.verdict(text, "vb.", after, [["suppress (?)", "oppress, maltreat"]] * 2)
        self.assertEqual(kept["gloss"], "suppress (?), oppress, maltreat")

    def test_stems_named_in_a_comparison_are_not_the_entry_s(self):
        """BDB-11431: "Hithp. be perplexed (Targum … Pa. …)" has one stem."""
        text = "† [שְׁבַשׁ] vb. Hithp. be perplexed (Targum id., cf. Pa. entangle);—Pf. 3 mpl. Dn 5:9"
        after = [("Hithp.", "heavy"), ("be", "medium"), ("perplexed", "medium"), ("(Targum", "roman")]
        self.assertEqual(gloss.stems_of(text), {"hithpael"})
        self.assertEqual(place(text, "vb.", record(text, "vb.", after)), "be perplexed")
        # a parenthesis the text leaves open may hide a real stem heading (BDB-9634): every stem counts
        text = "† [שָׁבַח] vb. Pi. laud, praise (Aram. id., cf. Targum Pa.;—Pi. Impf. Ps 63:4; Hithp. boast"
        self.assertEqual(gloss.stems_of(text), {"piel", "pael", "hithpael"})

    def test_a_query_beside_the_gloss_is_kept_as_printed(self):
        """Owner 2026-12-08: a query standing next to the gloss is the gloss's
        ("? divide", "tear down (?)"), whether or not a reader copied it; one
        opening a note is the note's ("wail (?; cf."), as is "(so most, but dub.)"."""
        text = "† [הָבַר] vb. ? divide (so most, but dub.)"
        after = [("?", "roman"), ("divide", "medium"), ("(so", "roman")]
        for stated in (["divide"], ["? divide"]):
            self.assertEqual(self.verdict(text, "vb.", after, [stated] * 2)["gloss"], "? divide")
        text = "† [הָרַס] vb. tear down (?) (NH"
        after = [("tear", "medium"), ("down", "medium"), ("(?)", "roman"), ("(NH", "roman")]
        for stated in (["tear down"], ["tear down (?)"]):
            self.assertEqual(self.verdict(text, "vb.", after, [stated] * 2)["gloss"], "tear down (?)")
        text = "† [דָּמַם] vb. wail (?; cf. As. damâmu, groan)"
        after = [("wail", "medium"), ("(?;", "roman"), ("cf.", "roman"), ("As.", "roman")]
        self.assertEqual(self.verdict(text, "vb.", after, [["wail"]] * 2)["gloss"], "wail")
        text = "† [רָקַק] vb. be empty(?), clean (NH"                   # BDB-6312: the query flush against a word
        after = [("be", "medium"), ("empty(?),", "medium"), ("clean", "medium"), ("(NH", "roman")]
        self.assertEqual(self.verdict(text, "vb.", after, [["be empty(?), clean"]] * 2)["gloss"], "be empty(?), clean")
        text = "† [קָרָה] n.m. rafters? boards? (NH"                    # the print's doubt on the gloss's words
        after = [("rafters?", "medium"), ("boards?", "medium"), ("(NH", "roman")]
        self.assertEqual(self.verdict(text, "n.m.", after, [["rafters? boards?"]] * 2)["gloss"], "rafters? boards?")
        definition = bold_mark("† [הָבַר] vb. ? divide (so", "vb.")
        self.assertEqual(gloss.place(definition["text"], definition["text"].index("vb.") + 3,
                                     {"gloss": "? divide", "skipped": []}), "? divide")

    def test_the_gloss_s_exclamation_is_the_gloss_s(self):
        text = "הִנֵּה demonstr. part. lo ! behold ! (إِنَّ certainly"      # BDB-2445: spaced, as printed
        after = [("lo !", "medium"), ("behold !", "medium"), ("(إِنَّ", "unknown"), ("certainly", "italic")]
        self.assertEqual(self.verdict(text, "demonstr. part.", after, [["lo ! behold !"]] * 2)["gloss"], "lo ! behold !")
        text = "הִנֵּה demonstr. part. behold! (إِنَّ certainly"            # or flush against the word
        after = [("behold!", "medium"), ("(إِنَّ", "unknown"), ("certainly", "italic")]
        self.assertEqual(self.verdict(text, "demonstr. part.", after, [["behold!"]] * 2)["gloss"], "behold!")

    def test_a_hedge_before_the_bold_is_kept_with_it(self):
        """Owner 2026-12-08: "prob. roof" (BDB-8036), the hedge as printed;
        a hedge before roman words gives none ("perh. a celestial appearance")."""
        text = "† צֹהַר n.f. prob. roof (cf. Ar. back)"
        after = [("prob.", "roman"), ("roof", "medium"), ("(cf.", "roman"), ("Ar.", "roman")]
        out = self.verdict(text, "n.f.", after, [["roof"]] * 2)
        self.assertEqual((out["verdict"], out["gloss"], out["skipped"]), ("confirmed", "prob. roof", []))
        self.assertEqual(gloss.place(text, text.index("n.f.") + 4, out), "prob. roof")
        text = "† מַשְׁקוֹף n.[m.] prob. lintel of door ;—Ex 12:7"
        after = [("prob.", "roman"), ("lintel", "medium"), ("of", "roman"), ("door;", "roman"), ("—", "roman"),
                 ("Ex", "roman")]
        self.assertEqual(self.verdict(text, "n.[m.]", after, [["lintel"]] * 2)["gloss"], "prob. lintel")
        text = "† זִיק n.m. perh. a celestial appearance, phenomenon (Rabb."
        after = [("perh.", "roman"), ("a", "roman"), ("celestial", "roman"), ("appearance,", "medium"),
                 ("phenomenon", "medium"), ("(Rabb.", "roman")]
        self.assertEqual(self.verdict(text, "n.m.", after, [["appearance, phenomenon"]] * 2)["verdict"], "none")
        text = "† זִיק n.m. prob. Arabic loan"                           # nothing bold after the hedge
        after = [("prob.", "roman"), ("Arabic", "roman"), ("loan", "roman")]
        self.assertEqual(self.verdict(text, "n.m.", after, [[]] * 2)["verdict"], "none")

    def test_a_citation_note_between_the_mark_and_the_gloss(self):
        """Owner 2026-12-08: the mark's frequency and gender note (BDB-262,
        10448) is passed, whether or not the reads weigh it: the print's
        citations differ from the digitisation's."""
        text = "† אוֺר n.m. :Gn 1:3 (f.:Jb 36:32; Je 13:16) light (As. urru = ûru DlW).—abs. Gn 1:3"
        after = [("light", "medium"), ("(As.", "roman"), ("urru", "italic"), ("=", "roman")]
        found = [record("**אוֺר** **n.m.**^{Gn 1,3} (**f.**^{Jb 36,32}) **light** (As. *urru*", "n.m. (f.)", after,
                        read=f"BDB-1.{n}") for n in (1, 2)]
        out = gloss.head_verdict(bold_mark(text, "n.m."), found)
        self.assertEqual((out["verdict"], out["gloss"]), ("confirmed", "light"))
        self.assertEqual(gloss.place(text, text.index("n.m.") + 4, out), "light")
        text = "† תְּהוֹם n.f. et m. :Jb. 28, 14 + 5 t. (AlbrZAW xvi (1896), 62 Ency. Bib.:DEEP) deep, sea, abyss (almost alw. poet.);—abs."
        after = [("et", "heavy"), ("m.", "heavy"), ("Jb. 28, 14 + 5 t.", "superscript"), ("(Albr", "roman"), ("ZAW xvi (1896), 62", "superscript"),
                 ("Ency.", "roman"), ("Bib.", "roman"), ("DEEP)", "superscript"), ("deep,", "medium"),
                 ("sea,", "medium"), ("abyss", "medium"), ("(almost", "roman"), ("alw.", "roman")]
        found = [record("† תְּהוֹם **n.f.** ^{Gn 7, 11} **et m.** ^{Jb. 28, 14 + 5 t.} (Albr", "n.f. et m.", after,
                        read=f"BDB-1.{n}", bold=["deep, sea, abyss"]) for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.f. et m."), found).get("gloss"), "deep, sea, abyss")
        # a bold word of the note's own that is not the gloss: the run is not right after the note
        bad = [("Jb.", "medium")] + after
        found = [record("† תְּהוֹם **n.f.** **Jb.**", "n.f. et m.", bad, read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.f. et m."), found)["verdict"], "confirmed")
        # the note's other forms (shard 1): a dagger in it, or a gender parenthesis alone
        for text, mark in (("† אִי n.m. :Is 20:5 († f.:Is. 23:2) coast, region (contr.", "n.m."),
                           ("† אַיָּל n.[m.] (f. Psalm 42:2) hart, stag, deer (Aram.", "n.[m.]")):
            end = gloss.citation_note(text, text.index(mark) + len(mark), mark)
            self.assertEqual(text[end:end + 4], text.split(") ")[1][:4], text)
        text = "† אַיָּל n.[m.] (f. Psalm 42:2) hart, stag, deer (Aram. id.)"
        found = [record("† אַיָּל **n.[m.]** (f. ψ 42^{2}) **hart, stag, deer** (Aram.", "n.[m.]",
                        [("hart,", "medium"), ("stag,", "medium"), ("deer", "medium"), ("(Aram.", "roman"), ("id.)", "roman")],
                        read=f"BDB-1.{n}", bold=["hart, stag, deer"]) for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.[m.]"), found).get("gloss"), "hart, stag, deer")
        # shard 2: a queried gender (BDB-2142), and Hebrew within the note (BDB-1901), passed with it
        text = "† דֶּלֶת n.f. (? m. Ne 13:19) door (NH id.; As. daltu"
        after = [("door", "medium"), ("NH", "roman"), ("id.", "italic"), ("As.", "roman")]
        found = [record("**דֶּלֶת** **n.f.** (? **m.** Ne 13^{19}) **door** (NH *id.*", "n.f. (? m.)", after,
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.f."), found).get("gloss"), "door")
        text = "† גֶּפֶן n.f. :Ju 9:13 + (m. only Ho 10:1, perh. infl. of יִשְרָאֵל 2 K 4:39) vine (NH id., Ar."
        after = [("only", "roman"), ("Ho 10^{1},", "roman"), ("perh.", "roman"), ("infl.", "roman"), ("of", "roman"),
                 ("[Hebrew],", "hebrew"), ("2 K 4^{39})", "roman"), ("vine", "medium"), ("(NH", "roman"), ("id.,", "italic")]
        found = [record("**גֶּפֶן** **n.f.** ^{Ju 9, 13+} (**m.** only Ho 10^{1}", "n.f.", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        out = gloss.head_verdict(bold_mark(text, "n.f."), found)
        self.assertEqual(out.get("gloss"), "vine")
        self.assertEqual(gloss.place(text, text.index("n.f.") + 4, out), "vine")
        # among skipped words only another script's: Hebrew before the first or after the last still holds
        self.assertEqual(gloss.gloss_of("† x vb. ab נָצָה cd fly, acc.", 7, ["ab", "cd"], ["fly"]), "fly")
        self.assertIsNone(gloss.gloss_of("† x vb. נָצָה ab cd fly, acc.", 7, ["ab", "cd"], ["fly"]))
        # no note: a parenthesis with no gender, plain space, or a mark's gender with nothing but space after it
        for text, mark in (("† x n.m. (fig.) light (As.", "n.m."), ("† x n.f. et m. light (As.", "n.f. et m.")):
            self.assertIsNone(gloss.citation_note(text, text.index(mark) + len(mark), mark), text)
        # owner 2026-12-09: citations with no gender are the note too (BDB-1677, the digitisation's "Ex" for "Ez"),
        # but not a parenthesis after them that names no gender
        text = "† גָּדֵר n.m. :Ex 42:7 wall (NH id."
        self.assertEqual(text[gloss.citation_note(text, text.index("n.m.") + 4, "n.m."):][:4], "wall")
        found = [record("**גָּדֵר** **n.m.** ^{Ez 42, 7} **wall** (NH *id.*", "n.m.",
                        [("Ez 42, 7", "superscript"), ("wall", "medium"), ("(NH", "roman"), ("id.", "italic")],
                        read=f"BDB-1.{n}") for n in (1, 2)]
        out = gloss.head_verdict(bold_mark(text, "n.m."), found)
        self.assertEqual((out.get("gloss"), out.get("skipped")), ("wall", ["ex", "42", "7"]))
        self.assertEqual(gloss.place(text, text.index("n.m.") + 4, out), "wall")
        text = "† אֶלֶף n.m.:Psalm 8:8; only pl . cattle (Ph."                   # BDB-562: roman words still give none
        found = [record("[אֶ֫לֶף] **n.m.** ^{ψ 8, 8}; only pl. **cattle** (Ph.", "n.m.",
                        [("ψ 8, 8;", "superscript"), ("only", "roman"), ("pl.", "roman"), ("cattle", "medium"),
                         ("(Ph.", "roman")], read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "none")
        text = "† אוֺר n.m. :Gn 1:3 (fig.) light (As."
        self.assertEqual(text[gloss.citation_note(text, text.index("n.m.") + 4, "n.m."):][:6], "(fig.)")
        found = [record("**אוֺר** **n.m.** ^{Gn 1, 3} (fig.) **light** (As.", "n.m.",
                        [("Gn 1, 3", "superscript"), ("(fig.)", "roman"), ("light", "medium"), ("(As.", "roman")],
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.m."), found)["verdict"], "confirmed")

    def test_with_the_article_after_the_mark_is_the_mark_s(self):
        """Owner 2026-12-09: "adj.gent. c. art. the Bethelite" (BDB-1163),
        "c. art." weighed as one item or two; elsewhere it is no gloss's."""
        text = "† בֵּיתְאֵלִי adj.gent. c. art. the Bethelite 1 K 16:34."      # a one-word headword for the fixture
        for light in ([("c.", "roman"), ("art.", "roman")], [("c. art.", "roman")]):
            after = light + [("the", "medium"), ("Bethelite", "medium"), ("1 K 16", "roman"), ("34", "superscript")]
            found = [record("† בֵּיתְאֵלִי **adj.gent.** c. art. **the Bethelite** 1 K 16^{34}.", "adj.gent.", after,
                            read=f"BDB-1.{n}") for n in (1, 2)]
            out = gloss.head_verdict(bold_mark(text, "adj.gent."), found)
            self.assertEqual((out.get("gloss"), out.get("skipped")), ("the Bethelite", ["c", "art"]), light)
            self.assertEqual(gloss.place(text, text.index("adj.gent.") + 9, out), "the Bethelite")
        text = "† אַרְדִּי adj.gent. c. art. as n.pr.coll. Nu 26:40."            # nothing bold after it: none
        after = [("c.", "roman"), ("art.", "roman"), ("as", "roman"), ("n.pr.coll.", "roman"), ("Nu", "roman")]
        found = [record("† x **adj.gent.** c. art. as n.pr.coll. Nu 26^{40}.", "adj.gent.", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "adj.gent."), found)["verdict"], "none")
        text = "† אַרְדִּי adj.gent. c. acc. the Bethelite 1"                        # another roman pair is not the mark's
        after = [("c.", "roman"), ("acc.", "roman"), ("the", "medium"), ("Bethelite", "medium"), ("1", "roman")]
        found = [record("† x **adj.gent.** c. acc. **the Bethelite** 1", "adj.gent.", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "adj.gent."), found)["verdict"], "confirmed")
        self.assertEqual(gloss.run_items(found[0], "adj.gent.", text)[:2], ([], []))     # bold not right after the mark

    def test_as_adv_and_of_time_after_the_mark_are_the_mark_s(self):
        """Owner 2026-12-09: "n.[m.] as adv. silently, secretly" (BDB-3518) and
        "adv. of time, not yet" (BDB-3722), whose readers took the words into
        the mark (or weighed them after it); "of time" only after "adv."."""
        text = "† חֶרֶשׁ n.[m.] as adv. silently, secretly—Jos 2:1 (JE)."
        weighed = [("silently,", "medium"), ("secretly", "medium"), ("Jos", "roman"), ("2", "superscript")]
        for mark, after in (("n.[m.] as adv.", weighed), ("n.[m.]", [("as", "roman"), ("adv.", "heavy")] + weighed)):
            found = [record("† חֶרֶשׁ **n.[m.]** as **adv.** **silently, secretly**—Jos 2^{1} (JE).", mark, after,
                            read=f"BDB-1.{n}") for n in (1, 2)]
            out = gloss.head_verdict(bold_mark(text, "n.[m.]"), found)
            self.assertEqual((out.get("gloss"), out.get("skipped")), ("silently, secretly", ["as", "adv"]), mark)
        text = "טֶרֶם adv. of time, not yet, ere, before that (deriv. unknown)"
        after = [("not", "medium"), ("yet,", "medium"), ("ere,", "medium"), ("before", "medium"), ("that", "medium"),
                 ("(deriv.", "roman"), ("unknown)", "roman")]
        found = [record("טֶרֶם **adv. of time,** **not yet, ere, before that** (deriv. unknown)", "adv. of time", after,
                        read=f"BDB-1.{n}") for n in (1, 2)]
        self.assertEqual(gloss.head_verdict(bold_mark(text, "adv."), found).get("gloss"), "not yet, ere, before that")
        text = "† עֵת n.f. of time, season (deriv. unknown)"                     # after another mark: not the mark's
        after = [("season", "medium"), ("(deriv.", "roman"), ("unknown)", "roman")]
        found = [record("† עֵת **n.f. of time,** **season** (deriv. unknown)", "n.f. of time", after, read=f"BDB-1.{n}")
                 for n in (1, 2)]
        self.assertNotEqual(gloss.head_verdict(bold_mark(text, "n.f."), found)["verdict"], "confirmed")

    def test_hebrew_between_the_mark_and_the_bold_is_not_the_mark_s(self):
        """BDB-6260 "= נָצָה = fly": the bold is not right after the mark."""
        text = "† [נוּץ] vb. = נָצָה = fly, acc. Thes"
        after = [("=", "roman"), ("נָצָה", "hebrew"), ("=", "roman"), ("fly,", "medium"), ("acc.", "roman")]
        self.assertEqual(gloss.run_of(record(text, "vb.", after), "vb.", text), ([], []))
        held = self.verdict(text, "vb.", after, [["fly"], ["fly"]])
        self.assertEqual((held["verdict"], held["reason"]), ("held", "a read's stretches and weights disagree"))

    def test_a_stretch_not_in_the_text_gives_the_read_no_answer(self):
        text = "† נֵצֶר n.m. sprout, shoot Is 11:1."
        after = [("sprout,", "medium"), ("shoot", "medium"), ("Is", "roman")]
        out = self.verdict(text, "n.m.", after, [["sprout, shoot"], ["sprout, shoots"], ["sprout, shoot"]])
        self.assertEqual((out["verdict"], out["gloss"]), ("confirmed", "sprout, shoot"))
        self.assertEqual(out["notes"], {"BDB-1.2": "a stretch is not in the text after the mark"})
        out = self.verdict(text, "n.m.", after, [["sprout, shoot"], ["sprout, shoots"]])   # it does not state
        self.assertEqual(out["verdict"], "held")

    def test_a_first_stretch_away_from_the_mark_states_none(self):
        definition = "† [לָקַט] vb. Hiph. set, place; Hoph. be left"
        found = record(definition, "vb.", [("Hiph.", "heavy"), ("set,", "medium"), ("place;", "medium"),
                                           ("Hoph.", "heavy"), ("be", "medium"), ("left", "medium")],
                       bold=["set, place;", "be left"])
        self.assertEqual(gloss.stated_of(found, definition, definition.index(" Hiph."), []), ([], []))
        self.assertEqual(gloss.stated_of(found, definition, definition.index(" Hiph."), ["hiph"])[0], ["set", "place"])


class SonnetReadTests(unittest.TestCase):
    """Owner 2026-12-10: Sonnet reads beside Terra's only if the outcome is
    no worse. On the trial Sonnet saw the bold gloss as roman on about one
    head in five, so its no-gloss read abstains, and a gloss needs a Codex read."""
    TEXT = "† רֶכֶשׁ n.m. steeds (connex.)"

    def read(self, n, reader, bold):
        found = record(f"† רֶכֶשׁ **n.m.** {'**steeds**' if bold else 'steeds'} (connex.)", "n.m.",
                       [("steeds", "medium" if bold else "roman"), ("(connex.)", "roman")], read=f"BDB-1.{n}")
        found["reader"] = reader
        return found

    def verdict(self, *reads):
        return gloss.head_verdict(bold_mark(self.TEXT, "n.m."),
                                  [self.read(n, reader, bold) for n, (reader, bold) in enumerate(reads, 1)])

    TERRA, SONNET = "codex gpt-6.1-terra medium", "claude claude-sonnet-5-5 medium"

    def test_a_sonnet_read_never_witnesses_that_a_head_has_no_gloss(self):
        # BDB-393 on the trial: Terra and Sonnet both missed the bold "gentleness"
        self.assertEqual(self.verdict((self.TERRA, False), (self.SONNET, False))["verdict"], "held")
        self.assertEqual(self.verdict((self.TERRA, False), (self.TERRA, False))["verdict"], "none")

    def test_a_sonnet_no_gloss_read_does_not_tie_the_reads_that_settle_the_head(self):
        out = self.verdict((self.TERRA, False), (self.SONNET, False), (self.TERRA, True), (self.TERRA, True))
        self.assertEqual((out["verdict"], out.get("gloss")), ("confirmed", "steeds"))

    def test_a_sonnet_read_helps_confirm_a_gloss_a_codex_read_states(self):
        self.assertEqual(self.verdict((self.TERRA, True), (self.SONNET, True)).get("gloss"), "steeds")

    def test_sonnet_reads_alone_never_confirm(self):
        out = self.verdict((self.SONNET, True), (self.SONNET, True))
        self.assertEqual((out["verdict"], out.get("reason")), ("held", "no Codex read states the gloss"))

    def test_the_owner_s_ruling_gives_a_bold_gloss_after_a_roman_lead(self):
        """BDB-3509: the print's "an eruptive disease, itch" has only "itch"
        bold; no read puts bold right after the mark, but the owner ruled its
        gloss "itch" (ruling: true), which two Codex reads state bold."""
        text = "† III. [חֶ֫רֶס] n.[m.] an eruptive disease, itch (Aram."
        after = [("an", "roman"), ("eruptive", "roman"), ("disease,", "roman"), ("itch", "medium"), ("(Aram.", "roman")]
        reads = [dict(record(text, "n.[m.]", after, read=f"BDB-1.{n}", bold=["itch"]), reader=self.TERRA)
                 for n in (1, 2)]
        check = {"bold": "itch", "page": 1, "column": "left", "checked": "2026-12-11", "why": "ruling"}
        definition = bold_mark(text, "n.[m.]")
        self.assertEqual(gloss.head_verdict(definition, reads, {"check": check})["verdict"], "held")
        ruled = gloss.head_verdict(definition, reads, {"check": dict(check, ruling=True)})
        self.assertEqual((ruled["verdict"], ruled["gloss"], ruled["skipped"]),
                         ("confirmed", "itch", ["an", "eruptive", "disease"]))
        one = [reads[0], dict(record(text, "n.[m.]", after, read="BDB-1.2", bold=[]), reader=self.TERRA)]
        self.assertEqual(gloss.head_verdict(definition, one, {"check": dict(check, ruling=True)})["verdict"], "held")
        sonnet = [reads[0], dict(reads[1], reader=self.SONNET)]
        self.assertEqual(gloss.head_verdict(definition, sonnet, {"check": dict(check, ruling=True)})["verdict"], "held")

    def test_the_owner_s_split_ruling_needs_no_codex_read(self):
        """BDB-7406: the owner ruled "long for", which only the Sonnet read
        states; the ruling (split: true) is the witness, so it confirms."""
        reads = [self.read(1, self.SONNET, True), self.read(2, self.TERRA, False), self.read(3, self.TERRA, False)]
        check = {"bold": "steeds", "page": 1, "column": "left", "checked": "2026-12-11", "why": "split"}
        held = gloss.head_verdict(bold_mark(self.TEXT, "n.m."), reads, {"check": check})
        self.assertEqual(held["verdict"], "held")                          # a check, not a ruling on a split
        ruled = gloss.head_verdict(bold_mark(self.TEXT, "n.m."), reads, {"check": dict(check, split=True)})
        self.assertEqual((ruled["verdict"], ruled.get("gloss")), ("confirmed", "steeds"))


def os_entry(inner: str):
    """An Open Scriptures <entry>, as the XML has it."""
    import xml.etree.ElementTree as ET
    return ET.fromstring(f'<entry xmlns="http://openscriptures.github.com/morphhb/namespace">{inner}'
                         '<status p="1">base</status></entry>')


class WitnessTests(unittest.TestCase):
    """The third witness: a confirmation needs Open Scriptures' head <def>s
    to be the same words, or an owner's scan check of the print."""
    def test_open_scriptures_head_definitions(self):
        cases = {
            '[<w>שָׂתַר</w>] <pos>vb</pos>. <stem>Niph</stem>. <def>burst</def> or <def>break out</def>, of tumours;'
            '—<stem>Niph</stem>. 1 S 5:9': "burst or break out",
            '<w>עַ֫יִט</w> <pos>n.m</pos>. <def>bird</def>(<def>s</def>) <def>of prey</def> (from <def>scream</def>)':
                "bird(s) of prey",
            '<w>זָקָן</w> <pos>n.m</pos>. and <pos>f</pos>. <def>chin</def>, <def>beard</def>': "chin, beard",
            '<w>כִּיס</w> <pos>n.m</pos>. <ref r="Prov.1.14">Pr 1:14</ref> <def>bag</def>, <def>purse</def> (perh.)':
                "bag, purse",
            '<w>קָדַר</w> <pos>vb</pos>. <def>be dark</def> (<def>dull-coloured</def>)<sense><stem>Qal</stem></sense>':
                "be dark",
            '<w>אֲדֹנִיָּה</w> <pos>n.pr.m</pos>. (<def>my Lord is Yahweh</def>)': "",
            '<w>לֹד</w> <pos>n.pr.loc</pos>. = <foreign>Λυδδα</foreign>, <def>Lydda</def>, c. 11 miles': "",
            '<w>שַׁי</w> <pos>n.m</pos>. <def>gift</def> offered as homage': "gift",
            # round 5: a bracket or an ellipsis between <def>s joins nothing (BDB-6321, BDB-2074)
            '<w>x</w> <pos>vb</pos>. <def>be</def> [<def>severed</def>, fig.] cut off': "be",
            '<w>x</w> <pos>n.f</pos>. <def>silence</def> … <def>stone of silence</def>': "silence",
            '<w>x</w> <pos>vb</pos>. <def>burst</def>, or <def>break out</def>': "burst, or break out",
            '<w>x</w> <pos>n.m.coll</pos>. <def>rafters</def> ? <def>boards</def> ? (as strips)': "rafters ? boards",
            '<w>צֹהַר</w> <pos>n.f</pos>. prob. <def>roof</def>;—<ref r="Gen.6.16">Gn 6:16</ref>.': "roof",
            # a numbered head gloss runs on past its later numbers (BDB-1855, owner 2026-12-11)
            '<w>גָּמַל</w> <pos>vb</pos>. 1. <def>deal fully</def> or <def>adequately with</def>, <def>deal out to</def>. '
            '2. <def>wean</def>. 3. <def>ripen</def> <sense><stem>Qal</stem></sense>':
                "deal fully or adequately with, deal out to. 2. wean. 3. ripen",
        }
        for inner, expected in cases.items():
            self.assertEqual(gloss.os_head(os_entry(inner))["text"], expected, inner)
        self.assertFalse(gloss.os_head(os_entry('<w>זקן</w> (√ of foll.; meaning dubious).'))["pos"])
        # pp. 797–801 tag no part of speech: a <def> right after the headword is the head's (BDB-7494, BDB-7545)
        self.assertEqual(gloss.os_head(os_entry('<w>עָשָׁן</w> <def>smoke</def>'))["text"], "smoke")
        self.assertEqual(gloss.os_head(os_entry('[<w>עָתָר</w>] <def>odour</def>, of incense'))["text"], "odour")
        self.assertFalse(gloss.os_head(os_entry('<w>x</w> of time, <def>now</def>'))["pos"])   # other words first
        self.assertEqual(gloss.os_head(os_entry(
            '<w>x</w> <pos>vb</pos>. <def>go</def><sense><stem>Qal</stem></sense><sense><stem>Hiph</stem></sense>'
        ))["stems"], {"qal", "hiphil"})

    def verdict(self, witness, text="† [שָׂתַר] vb. burst or break out, of tumours", mark="vb.",
                after=(("burst", "medium"), ("or", "roman"), ("break", "medium"), ("out,", "medium"),
                       ("of", "roman"), ("tumours", "roman"))):
        found = [record(text, mark, list(after), read=f"BDB-1.{n}", bold=["burst", "break out,"]) for n in (1, 2)]
        return gloss.head_verdict(bold_mark(text, mark), found, witness)

    def test_open_scriptures_bears_the_gloss_out_or_the_head_is_held(self):
        same = {"pos": True, "text": "burst or break out", "stems": set()}
        out = self.verdict({"os": same, "check": None})
        self.assertEqual((out["verdict"], out["gloss"], out["witness"]), ("confirmed", "burst or break out",
                                                                          "Open Scriptures"))
        longer = dict(same, text="burst or break out, of tumours")       # round 4: both reads take "of tumours" bold
        self.assertEqual(self.verdict({"os": longer, "check": None})["reason"], "Open Scriptures marks another extent")
        shorter = dict(same, text="burst")
        self.assertEqual(self.verdict({"os": shorter, "check": None})["reason"], "Open Scriptures marks another extent")
        for missing in (None, dict(same, pos=False), dict(same, text="")):
            self.assertEqual(self.verdict({"os": missing, "check": None})["reason"], "no Open Scriptures witness")
        self.assertEqual(self.verdict(None)["gloss"], "burst or break out")   # (unit use: no witness asked)

    def test_bold_stopping_on_an_article_runs_on_to_its_phrase_s_end(self):
        """Owner 2026-12-09: BDB-3800 "cast a" (bold) lot (roman) is the
        gloss "cast a lot", witnessed whole; a preposition ends a gloss."""
        cast = (("cast", "medium"), ("a", "medium"), ("lot", "roman"), ("(cf.", "roman"), ("Eth.", "roman"))
        text = "† I. [יָדַד] vb. cast a lot (cf. Eth. immittere)"

        def witnessed(check, text=text, after=cast, bold=("cast a",)):
            found = [record(text, "vb.", list(after), read=f"BDB-1.{n}", bold=list(bold)) for n in (1, 2)]
            return gloss.head_verdict(bold_mark(text, "vb."), found, {"os": None, "check": check})
        out = witnessed({"bold": "cast a lot"})
        self.assertEqual((out["gloss"], out["runOn"], out["witness"]), ("cast a lot", "lot", "scan check"))
        self.assertEqual(gloss.place(text, text.index("vb.") + 3, out), "cast a lot")
        self.assertEqual(witnessed({"bold": "cast a"})["reason"], "the scan check gives another gloss")
        out = witnessed({"bold": "shout at"}, "† [הוּת] vb. shout at him (Ar.",       # roman right after: not run on
                        (("shout", "medium"), ("at", "medium"), ("him", "roman"), ("(Ar.", "roman")), ("shout at",))
        self.assertEqual((out["gloss"], "runOn" in out), ("shout at", False))
        self.assertEqual(gloss.run_on("what is stripped off a person, as plunder", 0, "what is stripped off a"), " person")
        self.assertEqual(gloss.run_on("cast the lot of the tribes now (cf.", 0, "cast the"), "")   # no sign in three words

    def test_open_scriptures_witnesses_a_hedge(self):
        """"prob. roof": Open Scriptures prints the hedge before the <def> too."""
        self.assertTrue(gloss.os_head(os_entry('<w>צֹהַר</w> <pos>n.f</pos>. prob. <def>roof</def>;'))["hedged"])
        self.assertFalse(gloss.os_head(os_entry('<w>גָּג</w> <pos>n.m</pos>. <def>roof</def>, <def>top</def>'))["hedged"])
        text = "† צֹהַר n.f. prob. roof (cf. Ar. back)"
        after = [("prob.", "roman"), ("roof", "medium"), ("(cf.", "roman"), ("Ar.", "roman")]
        found = [record(text, "n.f.", after, read=f"BDB-1.{n}", bold=["roof"]) for n in (1, 2)]
        theirs = {"pos": True, "text": "roof", "stems": set(), "hedged": True}
        self.assertEqual(gloss.head_verdict(bold_mark(text, "n.f."), found, {"os": theirs, "check": None})["gloss"],
                         "prob. roof")
        out = gloss.head_verdict(bold_mark(text, "n.f."), found, {"os": dict(theirs, hedged=False), "check": None})
        self.assertEqual(out["reason"], "Open Scriptures hedges otherwise")

    def test_open_scriptures_witnesses_a_numbered_gloss_from_its_first_number(self):
        """Open Scriptures' head starts after the "1." a numbered gloss keeps."""
        theirs = {"os": {"pos": True, "text": "be light, worthless, 2. make light of", "stems": set()}, "check": None}
        self.assertIsNone(gloss.witnessed("1. be light, worthless, 2. make light of", [], [], theirs))
        first = {"os": dict(theirs["os"], text="be light, worthless"), "check": None}   # its first sense only
        self.assertEqual(gloss.witnessed("1. be light, worthless, 2. make light of", [], [], first),
                         "Open Scriptures marks another extent")

    def test_a_scan_check_stands_for_open_scriptures(self):
        other = {"pos": True, "text": "threshhold, sill", "stems": set()}   # BDB-6660: its typo
        check = {"bold": "burst or break out", "page": 1, "column": "left"}
        out = self.verdict({"os": other, "check": check})
        self.assertEqual((out["verdict"], out["witness"]), ("confirmed", "scan check"))
        out = self.verdict({"os": {"pos": True, "text": "burst or break out", "stems": set()},
                            "check": dict(check, bold="burst")})
        self.assertEqual((out["verdict"], out["reason"]), ("held", "the scan check gives another gloss"))

    def test_open_scriptures_extra_words_the_reads_weigh_italic_are_no_dispute(self):
        text = "† [שָׂתַר] vb. burst or break out, of tumours"
        italic = (("burst", "medium"), ("or", "roman"), ("break", "medium"), ("out,", "medium"),
                  ("of", "italic"), ("tumours", "italic"))
        longer = {"pos": True, "text": "burst or break out, of tumours", "stems": set()}
        self.assertEqual(self.verdict({"os": longer, "check": None}, text, after=italic)["gloss"], "burst or break out")
        half = italic[:4] + (("of", "italic"), ("tumours", "roman"))
        self.assertEqual(self.verdict({"os": longer, "check": None}, text, after=half)["reason"],
                         "Open Scriptures marks another extent")

    def test_every_read_giving_the_gloss_weighs_the_extra_words_italic(self):
        text = "† [שָׂתַר] vb. burst or break out, of tumours"
        italic = [("burst", "medium"), ("or", "roman"), ("break", "medium"), ("out,", "medium"),
                  ("of", "italic"), ("tumours", "italic")]
        found = [record(text, "vb.", italic, read="BDB-1.1", bold=["burst", "break out,"]),
                 record(text, "vb.", italic[:4] + [("of", "roman"), ("tumours", "roman")], read="BDB-1.2",
                        bold=["burst", "break out,"])]
        longer = {"pos": True, "text": "burst or break out, of tumours", "stems": set()}
        self.assertEqual(gloss.head_verdict(bold_mark(text, "vb."), found, {"os": longer, "check": None})["reason"],
                         "Open Scriptures marks another extent")

    def test_a_build_needs_the_third_witness(self):
        from unittest import mock
        with mock.patch.object(gloss.outline, "open_scriptures_entries", return_value=None):
            with self.assertRaisesRegex(FileNotFoundError, "the third witness is not there"):
                gloss.third_witness({"entries": []})
        with mock.patch.object(gloss.outline, "open_scriptures_entries",
                               return_value={"BDB-1": os_entry('<w>x</w> <pos>vb</pos>. <def>go</def>')}):
            self.assertEqual(gloss.third_witness({"entries": []})["BDB-1"]["text"], "go")

    def test_a_skipped_stem_is_open_scriptures_only_stem_too(self):
        text = "† [שָׂתַר] vb. Niph. burst out, of tumours"
        after = (("Niph.", "heavy"), ("burst", "medium"), ("out,", "medium"), ("of", "roman"))
        found = [record(text, "vb.", list(after), read=f"BDB-1.{n}", bold=["burst out,"]) for n in (1, 2)]
        one = {"pos": True, "text": "burst out", "stems": {"niphal"}}
        self.assertEqual(gloss.head_verdict(bold_mark(text, "vb."), found, {"os": one, "check": None})["gloss"],
                         "burst out")
        two = dict(one, stems={"niphal", "hiphil"})
        self.assertEqual(gloss.head_verdict(bold_mark(text, "vb."), found, {"os": two, "check": None})["reason"],
                         "Open Scriptures names other stems")

    def test_generate_asks_every_head_for_its_witness(self):
        from unittest import mock
        text = "† [שָׂתַר] vb. burst or break out, of tumours"
        definition = bold_mark(text, "vb.")
        after = [("burst", "medium"), ("or", "roman"), ("break", "medium"), ("out,", "medium"), ("of", "roman"),
                 ("tumours", "roman")]
        found = [record(text, "vb.", after, read=f"BDB-1.{n}", bold=["burst", "break out,"]) for n in (1, 2)]
        flat = [{"key": "BDB-1", "senses": [{"definition": definition}]}]
        with mock.patch.object(gloss, "usable_reads", return_value={"BDB-1": found}):
            held = gloss.generate([], flat, {})["heads"]["BDB-1"]
            self.assertEqual(held["reason"], "no Open Scriptures witness")
            out = gloss.generate([], flat, {}, {"BDB-1": {"pos": True, "text": "burst or break out", "stems": set()}})
            self.assertEqual(out["heads"]["BDB-1"]["witness"], "Open Scriptures")
            out = gloss.generate([], flat, {}, {}, {"BDB-1": {"bold": "burst or break out"}})
            self.assertEqual(out["heads"]["BDB-1"]["witness"], "scan check")

    def test_the_stamp_names_the_witnesses(self):
        stamp = gloss.inputs("a" * 64, "b" * 64)
        self.assertEqual(stamp["openScripturesSha256"], gloss.file_sha256(gloss.OPEN_SCRIPTURES_XML))
        self.assertEqual(stamp["scanChecksSha256"], gloss.file_sha256(gloss.SCAN_CHECKS))
        self.assertIsNone(gloss.file_sha256(ROOT / "no such file"))

    def test_every_scan_check_names_its_page_and_the_owner_s_reading(self):
        self.assertGreaterEqual(len(gloss.scan_checks()), 41)       # the owner's checks of 2026-12-08, at least
        for key, check in gloss.scan_checks().items():
            self.assertRegex(key, r"^BDB-\d+$")
            self.assertTrue({"bold", "page", "column", "checked", "why"} <= set(check), key)
            self.assertIn(check["column"], ("left", "right"), key)


class ConverterTests(unittest.TestCase):
    def test_a_file_from_other_inputs_is_refused(self):
        import tempfile
        ledger, supplements = "a" * 64, "b" * 64
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "confirmed_heads.json"
            heads = {"BDB-1": {"verdict": "confirmed", "gloss": "go", "skipped": [], "definitionSha256": "d" * 64},
                     "BDB-2": {"verdict": "none", "definitionSha256": "e" * 64}}
            path.write_text(gloss.dumps({"inputs": gloss.inputs(ledger, supplements), "heads": heads}))
            self.assertEqual(list(gloss.load(path, ledger, supplements)), ["BDB-1"])
            self.assertEqual(list(gloss.parse(path.read_bytes(), ledger, supplements, every=True)), ["BDB-1", "BDB-2"])
            for unjudged in ({"BDB-1": {"verdict": "confirmed", "gloss": "go", "skipped": []}},   # no text named
                             {"BDB-2": {"verdict": "held"}}):
                path.write_text(gloss.dumps({"inputs": gloss.inputs(ledger, supplements), "heads": unjudged}))
                with self.assertRaisesRegex(gloss.StaleGlosses, "the text each head was judged on"):
                    gloss.load(path, ledger, supplements)
            path.write_text(gloss.dumps({"inputs": gloss.inputs(ledger, supplements), "heads": heads}))
            for other in ((ledger, "c" * 64), ("c" * 64, supplements)):
                with self.assertRaisesRegex(gloss.StaleGlosses, "run scripts/bdb_aquifer_gloss.py again"):
                    gloss.load(path, *other)
            stamp = dict(gloss.inputs(ledger, supplements), readsSha256="0" * 64)   # a read kept or withdrawn since
            path.write_text(gloss.dumps({"inputs": stamp, "heads": heads}))
            with self.assertRaises(gloss.StaleGlosses):
                gloss.load(path, ledger, supplements)

    def test_the_reads_hash_moves_with_a_read_or_a_rejection(self):
        from unittest import mock
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(reads, "READS", Path(folder)):
                empty = gloss.reads_sha256()
                (Path(folder) / "BDB-1.1.json").write_text("{}")
                one = gloss.reads_sha256()
                (Path(folder) / "rejected.json").write_text("{}")
                rejected = gloss.reads_sha256()
                (Path(folder) / "pages.json").write_text("{}")
                self.assertEqual(len({empty, one, rejected, gloss.reads_sha256()}), 4)

    def test_a_stale_gloss_stops_the_converter(self):
        confirmed = {"gloss": "sprout", "skipped": []}
        self.assertEqual(gloss.place("† נֵצֶר n.m. sprout Is 11:1.", 12, confirmed), "sprout")
        self.assertIsNone(gloss.place("† נֵצֶר n.m. shoot, sprout Is 11:1.", 12, confirmed))


SOURCES_PRESENT = all((ROOT / "sources/bdb_aquifer" / name).is_dir()
                      for name in ("BDBHebrewLexicon", "BDBAramaicLexicon", "jcuenod-BDB"))


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.committed = json.load(open(gloss.CONFIRMED, encoding="utf-8"))

    def test_the_committed_verdicts_are_of_the_reads_ledger_and_supplements_as_they_stand(self):
        import bdb_aquifer_corrections as corrections
        import bdb_aquifer_supplements as supplements
        self.assertEqual(self.committed["inputs"], gloss.inputs(corrections.read(corrections.LEDGER)[1],
                                                                 supplements.read(supplements.SUPPLEMENTS)[1]))

    @unittest.skipUnless(SOURCES_PRESENT, "the pinned BDB sources have not been fetched")
    def test_the_committed_verdicts_are_the_reads_verdicts(self):
        """confirmed_heads.json is what the kept reads give on the text the
        pinned sources, the ledger and the supplements give: regenerate it
        (scripts/bdb_aquifer_gloss.py) when any of them changes."""
        self.assertEqual(gloss.dumps(gloss.build()), gloss.CONFIRMED.read_text(encoding="utf-8"))

    def test_the_verdicts_of_heads_the_reads_settle(self):
        """Pinned by head: more reads may settle the held ones."""
        heads = self.committed["heads"]
        self.assertEqual({key: (heads[key]["verdict"], heads[key].get("gloss"))
                          for key in ("BDB-7808", "BDB-2702", "BDB-1734", "BDB-1985", "BDB-4084", "BDB-3171", "BDB-7013")},
                         {"BDB-7808": ("confirmed", "open"), "BDB-2702": ("confirmed", "chin, beard"),
                          "BDB-1734": ("confirmed", "stir up strife, quarrel"), "BDB-1985": ("none", None),
                          "BDB-4084": ("none", None), "BDB-3171": ("confirmed", "be or become warm"),
                          "BDB-7013": ("confirmed", "bird(s) of prey")})
        # the owner's rulings of 2026-12-08: a query beside the gloss, a hedge, a citation note
        self.assertEqual({key: (heads[key]["verdict"], heads[key].get("gloss"))
                          for key in ("BDB-2256", "BDB-8763", "BDB-2166", "BDB-8036", "BDB-9431", "BDB-262", "BDB-10448")},
                         {"BDB-2256": ("confirmed", "? divide"), "BDB-8763": ("confirmed", "tear down (?)"),
                          "BDB-2166": ("confirmed", "wail"), "BDB-8036": ("confirmed", "prob. roof"),
                          "BDB-9431": ("none", None), "BDB-262": ("confirmed", "light"),
                          "BDB-10448": ("confirmed", "deep, sea, abyss")})
        # each confirmation's third witness: Open Scriptures, or the owner's scan check (BDB-3735, 6660, 8896, 9098:
        # Open Scriptures marks meaning, misspells or pairs another entry; the print bears the reads out)
        self.assertEqual({key: heads[key].get("witness") for key in ("BDB-3735", "BDB-6660", "BDB-8896", "BDB-9098",
                                                                     "BDB-1734")},
                         {"BDB-3735": "scan check", "BDB-6660": "scan check", "BDB-8896": "scan check",
                          "BDB-9098": "scan check", "BDB-1734": "Open Scriptures"})
        self.assertTrue(all(head.get("witness") for head in heads.values() if head["verdict"] == "confirmed"))

    @unittest.skipUnless(gloss.reads.MODEL.parent.joinpath("bdb_lexicon.json").exists(), "no lexicon built")
    def test_the_lexicon_carries_every_confirmed_gloss_on_its_head_sense(self):
        flat = json.load(open(gloss.reads.MODEL.parent / "bdb_lexicon.json", encoding="utf-8"))["entries"]
        confirmed = {key: head["gloss"] for key, head in self.committed["heads"].items()
                     if head["verdict"] == "confirmed"}
        found = {entry["key"]: entry["senses"][0]["gloss"] for entry in flat if "gloss" in entry["senses"][0]}
        self.assertEqual(found, confirmed)
        self.assertFalse([entry["key"] for entry in flat for sense in entry["senses"][1:] if "gloss" in sense])


if __name__ == "__main__":
    unittest.main()
