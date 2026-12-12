#!/usr/bin/env python3
"""Tests for scripts/bdb_aquifer_nested.py: nesting the gate's BDB entries."""

import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bdb_aquifer_nested as nested  # noqa: E402
import bdb_aquifer_outline as outline  # noqa: E402
from test_bdb_aquifer_outline import entry  # noqa: E402


def scripture(text, cited, sv):
    start = text.index(cited)
    return {"type": "scripture", "start": start, "end": start + len(cited), "text": cited, "data": {"sv": sv}}


def flat_of(marked, key="BDB-1", cited=(), extra=()):
    """A model entry, its flat lexicon entry (citations linked, references
    in text order) and the outline result."""
    item, _ = entry(marked, key=key)
    text = outline.entry_text(item)
    annotations = [scripture(text, form, sv) for form, sv in cited] + [dict(a) for a in extra]
    annotations.sort(key=lambda a: (a["start"], -a["end"], a["type"]))
    sense = {"id": "1", "definition": {"text": text, **({"annotations": annotations} if annotations else {})}}
    references = [dict(a["data"]) for a in annotations if a["type"] == "scripture"]
    if references:
        sense["references"] = references
    flat = {"key": key, "lemma": "x", "senses": [sense]}
    return item, flat, outline.outline(item, text, annotations)


def ids(senses):
    return [(sense["id"], [child for child in ids(sense.get("senses", []))]) if sense.get("senses") else sense["id"]
            for sense in senses]


STEMS = "x vb. go ‹far›;—«Qal» Pf. Gn 1:1. «1.» walk Gn 1:2. «2.» run Gn 1:3. «Hiph.» «1.» lead Gn 1:4. «2.» drive Gn 1:5."
CITED = (("Gn 1:1", 1001001), ("Gn 1:2", 1001002), ("Gn 1:3", 1001003), ("Gn 1:4", 1001004), ("Gn 1:5", 1001005))


class NestedSensesTests(unittest.TestCase):
    def test_the_outline_becomes_nested_senses(self):
        item, flat, result = flat_of(STEMS, cited=CITED)
        self.assertEqual(outline.stored_listing(result["tree"]), "0 | Qal [1. 2.] | Hiph. [1. 2.]")
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        self.assertEqual(ids(senses), ["0", ("Qal", ["Qal/1.", "Qal/2."]), ("Hiph.", ["Hiph./1.", "Hiph./2."])])
        head, qal, hiph = senses
        self.assertNotIn("label", head)
        self.assertEqual(head["definition"], {"text": "x vb. go far;—"})
        self.assertEqual((qal["label"], qal["definition"]["text"]), ("Qal", "Pf. Gn 1:1."))
        self.assertEqual(qal["references"], [{"sv": 1001001}])
        walk = qal["senses"][0]
        self.assertEqual((walk["label"], walk["definition"]["text"], walk["references"]),
                         ("1.", "walk Gn 1:2.", [{"sv": 1001002}]))
        self.assertEqual(walk["definition"]["annotations"],
                         [{"type": "scripture", "start": 5, "end": 11, "text": "Gn 1:2", "data": {"sv": 1001002}}])
        # A parent with no text of its own: its label and senses only.
        self.assertEqual(set(hiph), {"id", "label", "senses"})
        record = {**flat, "senses": senses}
        self.assertEqual(nested.nesting_problems(flat, record), [])

    def test_annotations_split_at_labels_and_go_with_them(self):
        item, flat, result = flat_of("x n.m. «1.» walk far «2.» run Gn 1:3.")
        text = flat["senses"][0]["definition"]["text"]
        across = {"type": "emphasis", "start": text.index("far"), "end": text.index("run") + 3,
                  "text": text[text.index("far"):text.index("run") + 3], "data": {"style": "italic"}}
        label = {"type": "emphasis", "start": text.index("1."), "end": text.index("1.") + 2, "text": "1.",
                 "data": {"style": "bold"}}
        flat["senses"][0]["definition"]["annotations"] = [label, across]
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        one, two = senses[1], senses[2]
        self.assertEqual(one["definition"]["annotations"],
                         [{"type": "emphasis", "start": 5, "end": 8, "text": "far", "data": {"style": "italic"}}])
        self.assertEqual(two["definition"]["annotations"],
                         [{"type": "emphasis", "start": 0, "end": 3, "text": "run", "data": {"style": "italic"}}])

    def test_a_dagger_goes_with_the_label_it_is_printed_before(self):
        cited = (("Gn 1:1", 1001001), ("Gn 1:2", 1001002), ("Gn 1:3", 1001003))
        item, flat, result = flat_of("x n.m. «1.» go Gn 1:1. † «2.» «a.» come Gn 1:2.† «b.» run Gn 1:3. †", cited=cited)
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        one, two = senses[1], senses[2]
        self.assertEqual((one["label"], one["definition"]["text"]), ("1.", "go Gn 1:1."))
        # "1."'s dagger is "2."'s; "2." has no text of its own, so it's a parent with a label and senses.
        self.assertEqual((two["label"], set(two)), ("†2.", {"id", "label", "senses"}))
        self.assertEqual([(s["id"], s["label"]) for s in two["senses"]], [("2./a.", "a."), ("2./b.", "†b.")])
        # The last sense's dagger has no label after it, and stays.
        self.assertEqual(two["senses"][1]["definition"]["text"], "run Gn 1:3. †")
        self.assertEqual(nested.nesting_problems(flat, {**flat, "senses": senses}), [])
        self.assertEqual(two["id"], "2.")
        # Before an unlabelled "Note." paragraph it stays too, though a
        # labelled sense follows inside the paragraph.
        cited5 = cited + (("Gn 1:4", 1001004), ("Gn 1:5", 1001005))
        item, flat, result = flat_of("x n.m. «1.» go Gn 1:1. «2.» come Gn 1:2. † Note.—more Gn 1:3. «a.» red Gn 1:4. "
                                     "«b.» blue Gn 1:5.", cited=cited5)
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        self.assertEqual([(s["id"], s.get("label"), s["definition"]["text"][-4:]) for s in senses[2:]],
                         [("2.", "2.", "2. †"), ("¶1", None, "1:3.")])
        self.assertEqual([s["label"] for s in senses[3]["senses"]], ["a.", "b."])
        # From a parent's own text to its first child.
        item, flat, result = flat_of("x vb. «Qal» Pf. Gn 1:1. † «1.» walk Gn 1:2. «2.» run Gn 1:3.", cited=cited)
        qal = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})[1]
        self.assertEqual((qal["definition"]["text"], [s["label"] for s in qal["senses"]]), ("Pf. Gn 1:1.", ["†1.", "2."]))

    def test_formatting_over_a_moved_dagger_goes_with_it(self):
        # "† 2." bold together: the bold goes with the label.
        item, flat, result = flat_of("x n.m. «1.» go ‹far› Gn 1:1. «† 2.» come Gn 1:2.",
                                     cited=(("Gn 1:1", 1001001), ("Gn 1:2", 1001002)))
        text = flat["senses"][0]["definition"]["text"]
        at = text.index("† 2.")
        flat["senses"][0]["definition"]["annotations"].append(
            {"type": "emphasis", "start": at, "end": at + 4, "text": "† 2.", "data": {"style": "bold"}})
        flat["senses"][0]["definition"]["annotations"].append(
            {"type": "emphasis", "start": text.index("Gn 1:1"), "end": at + 1, "text": text[text.index("Gn 1:1"):at + 1],
             "data": {"style": "italic"}})
        one, two = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})[1:]
        self.assertEqual(two["label"], "†2.")
        self.assertEqual([(a["type"], a["text"]) for a in one["definition"]["annotations"] if a["type"] == "emphasis"],
                         [("emphasis", "Gn 1:1.")])
        # A citation over it stops the run.
        flat["senses"][0]["definition"]["annotations"].append(
            {"type": "scripture", "start": at, "end": at + 1, "text": "†", "data": {"sv": 1}})
        with self.assertRaisesRegex(nested.NestingError, "scripture annotation covers the dagger"):
            nested.nested_senses("BDB-1", flat["senses"][0], outline.outline(item, text, flat["senses"][0]["definition"]["annotations"]), {"BDB-1"})

    def test_an_entry_opening_at_a_label_has_no_head(self):
        item, flat, result = flat_of("«1.» go Gn 1:1. «2.» come Gn 1:2.", cited=CITED[:1] + (("Gn 1:2", 1001002),))
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        self.assertEqual([sense["id"] for sense in senses], ["1.", "2."])

    def pieces(self, text, spans):
        """A hand-made result: (start, labelEnd, textStart, textEnd, end, label, path)."""
        return {"pieces": [{"start": s, "labelEnd": le, "textStart": ts, "textEnd": te, "end": e, "label": label,
                            "path": path} for s, le, ts, te, e, label, path in spans]}

    def test_a_leaf_with_no_text_stops(self):
        text = "x 1. 2. go"
        result = self.pieces(text, [(0, 0, 0, 1, 2, None, ("0",)), (2, 4, 5, 5, 5, "1.", ("1.",)),
                                    (5, 7, 8, 10, 10, "2.", ("2.",))])
        with self.assertRaisesRegex(nested.NestingError, "1. has no text and no senses"):
            nested.nested_senses("BDB-1", {"definition": {"text": text}}, result, {"BDB-1"})

    def test_a_tree_deeper_than_a_3_0_tree_stops(self):
        labels = [f"{n}." for n in range(1, 10)]
        text = "x " + " ".join(f"{label} a" for label in labels)
        spans, at, path = [(0, 0, 0, 1, 2, None, ("0",))], 2, ()
        for label in labels:
            path += (label,)
            end = at + len(label) + 2
            spans.append((at, at + len(label), at + len(label) + 1, end, min(end + 1, len(text)), label, path))
            at = end + 1
        result = self.pieces(text, spans)
        self.assertEqual(outline.partition_problems(text, result), [])
        with self.assertRaisesRegex(nested.NestingError, "deeper than 8 levels at 1./2./3./4./5./6./7./8./9."):
            nested.nested_senses("BDB-1", {"definition": {"text": text}}, result, {"BDB-1"})
        # Eight levels are a 3.0 tree.
        result = self.pieces(text[:text.index(" 9.")], spans[:-1])
        result["pieces"][-1]["end"] = len(text[:text.index(" 9.")])
        self.assertEqual(len(list(nested.walk(nested.nested_senses(
            "BDB-1", {"definition": {"text": text[:text.index(" 9.")]}}, result, {"BDB-1"})))), 9)

    def test_a_partition_problem_stops(self):
        item, flat, result = flat_of(STEMS, cited=CITED)
        result["pieces"][1]["textStart"] += 1
        with self.assertRaises(nested.NestingError):
            nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})

    def test_a_repeated_path_stops_at_the_partition(self):
        text = "x 1. a 1. b"
        result = self.pieces(text, [(0, 0, 0, 1, 2, None, ("0",)), (2, 4, 5, 6, 7, "1.", ("1.",)),
                                    (7, 9, 10, 11, 11, "1.", ("1.",))])
        with self.assertRaises(nested.NestingError):
            nested.nested_senses("BDB-1", {"definition": {"text": text}}, result, {"BDB-1"})


class NestingProblemsTests(unittest.TestCase):
    def setUp(self):
        item, self.flat, result = flat_of(STEMS, cited=CITED)
        self.flat["senses"].append({"id": "addendum-1", "definition": {"text": "Page 1:a. more."}})
        senses = nested.nested_senses("BDB-1", self.flat["senses"][0], result, {"BDB-1"})
        self.record = {**self.flat, "senses": senses + self.flat["senses"][1:]}

    def test_a_faithful_entry_has_none(self):
        self.assertEqual(nested.nesting_problems(self.flat, self.record), [])

    def test_each_difference_is_found(self):
        def broken(change):
            record = copy.deepcopy(self.record)
            change(record)
            return nested.nesting_problems(self.flat, record)
        self.assertIn("its fields other than senses differ", broken(lambda r: r.update(lemma="y")))
        self.assertIn("its addenda differ", broken(lambda r: r["senses"][-1].update(id="addendum-2")))
        self.assertIn("its labels and texts don't join to the flat text",
                      broken(lambda r: r["senses"][1]["senses"][0]["definition"].update(text="walked Gn 1:2.")))
        self.assertIn("its scripture annotations differ",
                      broken(lambda r: r["senses"][1]["senses"][0]["definition"].pop("annotations")))
        self.assertIn("its references differ", broken(lambda r: r["senses"][1]["senses"].reverse()))
        hebrew = {"type": "hebrew", "start": 0, "end": 2, "text": "Pf"}
        link = {"type": "lexicon-ref", "start": 0, "end": 2, "text": "Pf", "data": {"lexiconId": "BDB-1"}}
        for kind, extra in (("hebrew", hebrew), ("lexicon-ref", link)):
            # Redirected,
            if kind == "lexicon-ref":
                flat = copy.deepcopy(self.flat)
                record = copy.deepcopy(self.record)
                at = flat["senses"][0]["definition"]["text"].index("Pf. Gn 1:1")
                flat["senses"][0]["definition"]["annotations"].append({**extra, "start": at, "end": at + 2})
                record["senses"][1]["definition"].setdefault("annotations", []).append(
                    {**extra, "data": {"lexiconId": "BDB-2"}})
                self.assertIn("its lexicon-ref annotations differ", nested.nesting_problems(flat, record))
            # gained,
            self.assertIn(f"its {kind} annotations differ", broken(
                lambda r, extra=extra: r["senses"][1]["definition"].setdefault("annotations", []).append(extra)))
            # and lost.
            flat = copy.deepcopy(self.flat)
            at = flat["senses"][0]["definition"]["text"].index("Pf. Gn 1:1")
            flat["senses"][0]["definition"]["annotations"].append({**extra, "start": at, "end": at + 2})
            self.assertIn(f"its {kind} annotations differ", nested.nesting_problems(flat, self.record))
        self.assertIn("id Qal twice", broken(lambda r: r["senses"][2].update(id="Qal")))


HEAD = ({"type": "hebrew", "start": 0, "end": 1, "text": "x"},
        {"type": "emphasis", "start": 2, "end": 5, "text": "vb.", "data": {"style": "bold"}})


class PartOfSpeechTests(unittest.TestCase):
    """The head's part of speech: read again from the flat text, the flat
    sense's, then on sense "0" alone."""
    def nested(self, part_of_speech="verb", extra=HEAD):
        item, flat, result = flat_of(STEMS, cited=CITED, extra=extra)
        if part_of_speech:
            flat["senses"][0] = {"id": "1", "partOfSpeech": part_of_speech,
                                 **{k: v for k, v in flat["senses"][0].items() if k != "id"}}
        return flat, nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})

    def test_it_moves_to_the_head_sense(self):
        flat, senses = self.nested()
        self.assertEqual(list(senses[0])[:2], ["id", "partOfSpeech"])
        self.assertEqual([(sense["id"], sense["partOfSpeech"]) for sense in nested.walk(senses)
                          if "partOfSpeech" in sense], [("0", "verb")])
        self.assertEqual(nested.nesting_problems(flat, {**flat, "senses": senses}), [])

    def test_one_the_head_doesn_t_print_stops(self):
        with self.assertRaisesRegex(nested.NestingError, "not its head's"):
            self.nested("noun")
        with self.assertRaisesRegex(nested.NestingError, "not its head's"):
            self.nested(None)                         # the head prints vb.
        with self.assertRaisesRegex(nested.NestingError, "not its head's"):
            self.nested("verb", extra=())             # the head prints none the reader sees

    def test_a_stem_heading_bold_beside_vb_is_not_the_mark_s(self):
        """A separately bold "Qal" heading right after "vb." merges into one
        bold run; it heads its own sense, and the mark is "vb." alone."""
        marked = "x vb. «Qal» Pf. Gn 1:1. «Hiph.» lead Gn 1:4."
        item, flat, result = flat_of(marked, cited=CITED[:1] + CITED[3:4])
        text = flat["senses"][0]["definition"]["text"]
        qal = text.index("Qal")
        extra = HEAD + ({"type": "emphasis", "start": qal, "end": qal + 3, "text": "Qal", "data": {"style": "bold"}},)
        item, flat, result = flat_of(marked, cited=CITED[:1] + CITED[3:4], extra=extra)
        flat["senses"][0] = {"id": "1", "partOfSpeech": "verb",
                             **{k: v for k, v in flat["senses"][0].items() if k != "id"}}
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        self.assertEqual([sense["id"] for sense in senses], ["0", "Qal", "Hiph."])
        self.assertEqual(senses[0].get("partOfSpeech"), "verb")

    def test_a_mark_outside_the_head_sense_stops(self):
        from unittest import mock
        import bdb_aquifer_head as head_mark
        item, flat, result = flat_of(STEMS, cited=CITED, extra=HEAD)
        flat["senses"][0] = {"id": "1", "partOfSpeech": "verb",
                             **{k: v for k, v in flat["senses"][0].items() if k != "id"}}
        text = flat["senses"][0]["definition"]["text"]
        crossing = head_mark.Head(mark_start=2, mark_end=text.index("Pf."), mark=text[2:text.index("Pf.")],
                                  part_of_speech="verb")
        with mock.patch.object(nested.head_mark, "read", return_value=crossing):
            with self.assertRaisesRegex(nested.NestingError, "not in the head sense's text"):
                nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})

    def test_the_gloss_goes_with_it_and_only_from_the_head_sense(self):
        flat, senses = self.nested()
        flat["senses"][0] = {"id": "1", "partOfSpeech": "verb", "gloss": "go",
                             **{k: v for k, v in flat["senses"][0].items() if k not in ("id", "partOfSpeech")}}
        result = flat_of(STEMS, cited=CITED, extra=HEAD)[2]
        senses = nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        self.assertEqual(list(senses[0])[:3], ["id", "partOfSpeech", "gloss"])
        self.assertEqual([sense["id"] for sense in nested.walk(senses) if "gloss" in sense], ["0"])
        self.assertEqual(nested.nesting_problems(flat, {**flat, "senses": senses}), [])
        flat["senses"][0]["gloss"] = "walk"                 # printed, but under Qal 1., not in the head
        with self.assertRaisesRegex(nested.NestingError, "the gloss is not in the head sense's text"):
            nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        flat["senses"][0]["gloss"] = "go; 2. run"           # a sense list: its first piece the head's, the rest in order
        nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})
        for wrong in ("go; 2. fly", "walk; 2. run", "go; 2. run; 2. walk"):
            flat["senses"][0]["gloss"] = wrong
            with self.assertRaisesRegex(nested.NestingError, "the gloss is not in the head sense's text"):
                nested.nested_senses("BDB-1", flat["senses"][0], result, {"BDB-1"})

    def test_a_head_gloss_past_the_head_sense_only_after_one_stem_or_as_a_numbered_list(self):
        """BDB-4999 "vb. (cf. Ar. …);—Hiph. prick, pain": the verb's only
        stem stands between; BDB-10333 "n.m. 1. burning heat ; 2. parched
        ground": the outline's first senses are its numbers. Anything else
        between the head sense and the gloss stops it."""
        self.assertTrue(nested.stem_only(";—Hiph. "))
        self.assertFalse(nested.stem_only(";—Hiph. Pt. "))                 # more than the stem
        self.assertFalse(nested.stem_only("; Ar. "))                        # not a stem
        self.assertTrue(nested.stem_only(" 1. "))                           # BDB-66: sense 1 alone, given without "1."
        self.assertFalse(nested.stem_only(" 2. "))
        text = "† שָׁרָב n.m. 1. burning heat ; 2. parched ground"
        end = text.index("n.m.") + len("n.m.")
        self.assertTrue(nested.numbered_after(text, end, text.index("1.")))
        self.assertFalse(nested.numbered_after(text, end, text.index("2.")))   # words between: not right after the mark

    def test_nesting_problems_find_it_moved_changed_or_lost(self):
        flat, senses = self.nested()

        def broken(change):
            record = copy.deepcopy({**flat, "senses": senses})
            change(record)
            return nested.nesting_problems(flat, record)

        def moved(record):
            record["senses"][1]["partOfSpeech"] = record["senses"][0].pop("partOfSpeech")
        self.assertIn("its head fields differ", broken(moved))
        self.assertIn("its head fields are on another sense", broken(moved))
        self.assertIn("its head fields differ", broken(lambda r: r["senses"][0].update(partOfSpeech="noun")))
        self.assertIn("its head fields are on another sense",
                      broken(lambda r: r["senses"][1].update(partOfSpeech="verb")))


class NestTests(unittest.TestCase):
    def audit_for(self, flats, results, chosen):
        return {"predicate": {"nest": chosen, "nestNested": len(chosen), "nestSingleLevel": 0, "flatByReason": {}},
                "outlines": {key: {"tree": result["tree"]} for key, result in results.items()}}

    def test_only_the_gate_s_entries_change(self):
        item1, flat1, result1 = flat_of(STEMS, key="BDB-1", cited=CITED)
        item2, flat2, result2 = flat_of(STEMS, key="BDB-2", cited=CITED)
        document = {"meta": {"id": "bdb"}, "entries": [flat1, flat2]}
        model = {"entries": [item1, item2]}
        lexicon, report = nested.nest(copy.deepcopy(document), model,
                                      self.audit_for([flat1, flat2], {"BDB-1": result1, "BDB-2": result2}, ["BDB-1"]))
        self.assertEqual(lexicon["meta"], {"id": "bdb"})
        self.assertEqual(lexicon["entries"][1], flat2)
        self.assertEqual([sense["id"] for sense in lexicon["entries"][0]["senses"]], ["0", "Qal", "Hiph."])
        self.assertEqual(report["counts"], {"entries.flat": 1, "entries.headless": 0, "entries.nested": 1,
                                            "senses.outline": 7, "senses.withoutText": 1})
        self.assertEqual(report["depths"], {"2": 1})

    def test_a_model_and_lexicon_with_other_entries_stop(self):
        item1, flat1, result1 = flat_of(STEMS, key="BDB-1", cited=CITED)
        item2, flat2, _ = flat_of(STEMS, key="BDB-2", cited=CITED)
        audit = self.audit_for([flat1], {"BDB-1": result1}, ["BDB-1"])
        with self.assertRaisesRegex(nested.NestingError, "entries and the lexicon's differ"):
            nested.nest({"meta": {}, "entries": [flat1, flat2]}, {"entries": [item1]}, audit)

    def test_an_outline_other_than_the_audit_s_stops(self):
        item, flat, result = flat_of(STEMS, cited=CITED)
        other = outline.outline(*flat_of("x n.m. «1.» go Gn 1:1. «2.» come Gn 1:2.")[0:1],
                                text=None, annotations=None)
        audit = self.audit_for([flat], {"BDB-1": other}, ["BDB-1"])
        with self.assertRaisesRegex(nested.NestingError, "differs from the audit's"):
            nested.nest({"meta": {}, "entries": [flat]}, {"entries": [item]}, audit)


class MainTests(unittest.TestCase):
    """The CLI with its inputs and the audit stood in for."""
    def run_main(self, labels=("x",), passes=True, changed=(), sample=(), empty_labels=False, nested_name=None,
                 model_name="m.json", read=None, other_model=False, extra=None):
        import tempfile
        from unittest import mock
        item, flat, result = flat_of(STEMS, cited=CITED)
        document = {"meta": {"id": "bdb"}, "entries": [flat]}
        audit = {"gate": {"passes": passes},
                 "predicate": {"singleLevelSampleChanged": list(sample), "confirmedChanged": list(changed), "nest": ["BDB-1"],
                               "nestNested": 1, "nestSingleLevel": 0, "flatByReason": {"held": 2}},
                 "outlines": {"BDB-1": {"tree": result["tree"]}}}
        gaps, seen, loaded = [{"id": "BDB-1/1", "entry": "BDB-1", "before": "x", "after": ""}], [], []
        self.seen, self.loaded = seen, loaded
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(outline, "load_all", lambda *args: (
                    loaded.append(args),
                    ({"entries": [{**item, "key": "BDB-9"}] if other_model else [item]}, document, "0" * 64, gaps))[1]), \
                mock.patch.object(outline, "open_scriptures_top_labels",
                                  lambda model: dict.fromkeys(labels, [] if empty_labels else ["1"])), \
                mock.patch.object(outline, "audit", lambda entries, lexicon, labels, given: (
                    # As the audit does: each model entry's lexicon entry; the
                    # gate's gaps are the ones load_all read.
                    [lexicon[item["key"]] for item in entries], seen.append(given), audit)[2]):
            folder = Path(folder)
            lexicon = folder / "bdb_lexicon.json"
            if nested_name:
                patch = mock.patch.object(nested, nested_name[0], nested_name[1])
                patch.start()
            try:
                code = nested.main(["--model", str(folder / model_name), "--lexicon", str(lexicon),
                                    "--output", str(folder)] + [str(folder / arg[4:]) if arg.startswith("OUT/") else arg
                                                                for arg in (extra or [])])
            finally:
                if nested_name:
                    patch.stop()
            names = sorted(path.name for path in folder.iterdir())
            if read:
                read(folder)
            return code, names

    def test_it_writes_when_nothing_refuses(self):
        written = {}

        def read(folder):
            import hashlib
            written["lexicon"] = json.loads((folder / nested.NESTED_FILE).read_text())
            written["sha"] = hashlib.sha256((folder / nested.NESTED_FILE).read_bytes()).hexdigest()
            written["report"] = json.loads((folder / nested.NESTED_REPORT).read_text())
        self.assertEqual(self.run_main(read=read), (0, [nested.NESTED_FILE, nested.NESTED_REPORT]))
        self.assertEqual([sense["id"] for sense in written["lexicon"]["entries"][0]["senses"]], ["0", "Qal", "Hiph."])
        self.assertEqual(written["report"]["flatSha256"], "0" * 64)
        import hashlib
        self.assertEqual(written["report"]["nestedSha256"], written["sha"])
        self.assertEqual(set(written["report"]), {"nestedSha256", "flatSha256", "counts", "depths", "nestNested",
                                                  "nestSingleLevel", "flatByReason"})
        self.assertEqual((written["report"]["nestNested"], written["report"]["nestSingleLevel"],
                          written["report"]["flatByReason"]), (1, 0, {"held": 2}))
        self.assertEqual(written["report"]["counts"]["entries.nested"], 1)
        self.assertEqual(self.seen, [[{"id": "BDB-1/1", "entry": "BDB-1", "before": "x", "after": ""}]])

    def test_the_ledger_and_supplements_given_are_the_ones_loaded(self):
        self.run_main(extra=["--corrections", "/l/c.json", "--supplements", "/l/s.json"])
        self.assertEqual([tuple(str(a) for a in args[2:]) for args in self.loaded], [("/l/c.json", "/l/s.json")])

    def test_each_refusal_writes_nothing(self):
        for case in ({"labels": ()}, {"empty_labels": True}, {"passes": False}, {"changed": ["BDB-1"]},
                     {"sample": ["BDB-1"]}, {"other_model": True}):
            self.assertEqual(self.run_main(**case), (1, []), case)

    def test_it_never_writes_over_its_input(self):
        for name in ("NESTED_FILE", "NESTED_REPORT"):
            for target in ("bdb_lexicon.json", "lexicon_report.json", "m.json"):
                self.assertEqual(self.run_main(nested_name=(name, target)), (1, []), (name, target))
        # Nor over the ledger or supplements it was given.
        for option in ("--corrections", "--supplements"):
            code, written = self.run_main(extra=[option, "OUT/" + nested.NESTED_FILE])
            self.assertEqual((code, written), (1, []), option)


class RefusalTests(unittest.TestCase):
    def test_each_reason_to_write_nothing(self):
        audit = {"gate": {"passes": True}, "predicate": {"singleLevelSampleChanged": [], "confirmedChanged": []}}
        self.assertEqual(nested.refusals(audit, {"BDB-1": ["1"]}), [])
        self.assertEqual(len(nested.refusals(audit, None)), 1)
        self.assertEqual(len(nested.refusals(audit, {})), 1)
        for change in ({"gate": {"passes": False}},
                       {"predicate": {"singleLevelSampleChanged": ["BDB-1"], "confirmedChanged": []}},
                       {"predicate": {"singleLevelSampleChanged": [], "confirmedChanged": ["BDB-1"]}}):
            self.assertEqual(len(nested.refusals({**audit, **change}, {"BDB-1": ["1"]})), 1, change)


SOURCES_PRESENT = all((outline.REPOSITORY_ROOT / "sources/bdb_aquifer" / name).is_dir()
                      for name in ("BDBHebrewLexicon", "BDBAramaicLexicon", "jcuenod-BDB"))


@unittest.skipUnless(SOURCES_PRESENT, "the pinned BDB sources have not been fetched")
class PinnedNestedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import bdb_aquifer_lexicon as lex
        import bdb_aquifer_source as bdb
        model = lex.load_model(None, bdb.SOURCE_ROOT)
        import bdb_aquifer_gloss as gloss
        document, _ = lex.convert(model, lex.core_versify, lex.Abbreviations.from_file(lex.ABBREVIATIONS), gloss.load())
        cls.flat = copy.deepcopy(document)
        labels = outline.open_scriptures_top_labels(model)
        audit = outline.audit(model["entries"], {item["key"]: item for item in document["entries"]}, labels)
        cls.refusals = nested.refusals(audit, labels)
        cls.nest = list(audit["predicate"]["nest"])
        cls.lexicon, cls.report = nested.nest(document, model, audit)

    def test_the_gate_s_entries_nest_and_no_other_changes(self):
        self.assertEqual(self.refusals, [])
        self.assertEqual(self.report["counts"], {"entries.flat": 8598, "entries.headless": 2, "entries.nested": 2910,
                                                 "senses.outline": 15330, "senses.withoutText": 237})
        self.assertEqual(self.report["depths"], {"1": 2037, "2": 675, "3": 175, "4": 21, "5": 2})
        self.assertEqual((self.report["nestNested"], self.report["nestSingleLevel"]), (873, 2037))
        self.assertEqual([item["key"] for item in self.lexicon["entries"]], [item["key"] for item in self.flat["entries"]])
        changed = [new["key"] for old, new in zip(self.flat["entries"], self.lexicon["entries"]) if old != new]
        self.assertEqual(sorted(changed), sorted(self.nest))
        self.assertEqual(self.lexicon["meta"], self.flat["meta"])

    def test_an_entry_as_printed(self):
        # BDB-10001 שָׁלֵם, p. 1022 (batch 2 and 4 reads agree).
        entry = next(item for item in self.lexicon["entries"] if item["key"] == "BDB-10001")
        self.assertEqual(ids(entry["senses"]), [
            "0", ("Qal", ["Qal/1.", "Qal/2."]), ("Pi.", ["Pi./1.", "Pi./2.", "Pi./3.", "Pi./4.", "Pi./5."]),
            ("Pu.", ["Pu./1.", "Pu./2."]), ("Hiph.", ["Hiph./1.", "Hiph./2."])])
        self.assertEqual(entry["senses"][2]["senses"][1]["definition"]["text"], "make safe, c. acc. Jb 8:6.")

    def test_core_inspects_it_clean_and_writes_the_same_search_text(self):
        import tempfile
        import bdb_aquifer_lexicon as lex
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bdb.json"
            path.write_text(json.dumps(self.lexicon, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(lex.inspect_clean(path), [])
        self.assertEqual(lex.search_text_differences(self.lexicon), [])

    def test_the_part_of_speech_is_the_head_sense_s(self):
        """On sense "0" of a nested entry, as on sense "1" of the flat one,
        and on no other sense, the gloss with it; without them both
        lexicons are the bytes they were before (4b0ebbb's code with this
        ledger)."""
        import hashlib
        flat = {item["key"]: item for item in self.flat["entries"]}
        moved = 0
        for entry in self.lexicon["entries"]:
            if entry["key"] not in self.nest:
                continue
            for field in nested.HEAD_FIELDS:
                want = flat[entry["key"]]["senses"][0].get(field)
                found = [(sense["id"], sense[field]) for sense in nested.walk(entry["senses"]) if field in sense]
                self.assertEqual(found, [("0", want)] if want else [], entry["key"])
                moved += bool(want)
        glossed = sum("gloss" in flat[key]["senses"][0] for key in self.nest)    # grows with the reads
        self.assertEqual(moved, 2714 + glossed)
        import bdb_aquifer_gloss as gloss
        self.assertEqual({item["key"]: item["senses"][0]["gloss"] for item in self.flat["entries"]
                          if "gloss" in item["senses"][0]}, {key: head["gloss"] for key, head in gloss.load().items()})

        def without(document):
            document = copy.deepcopy(document)
            for entry in document["entries"]:
                for sense in nested.walk(entry["senses"]):
                    for field in nested.HEAD_FIELDS:
                        sense.pop(field, None)
            return hashlib.sha256((json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n")
                                  .encode("utf-8")).hexdigest()
        self.assertEqual(without(self.flat), "a328364f9285ab651db62483ff236fd4ed7ddac33185c5e84153e462dc55a6ee")
        self.assertEqual(without(self.lexicon), "7568290940b8b5314904aebbfd6cb20d58d5e8d61f7e147c261e3da4fcc26388")


if __name__ == "__main__":
    unittest.main()
