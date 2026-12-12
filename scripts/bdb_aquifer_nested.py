#!/usr/bin/env python3
"""Nest the BDB entries the reading gate passes (item 7 of the rebuild).

Reads the flat lexicon the converter wrote (outputs/bdb_aquifer/
bdb_lexicon.json, checked against its report and the corrections ledger by
the outline's load()), runs the outline audit with Open Scriptures' labels
as its build does, and writes outputs/bdb_aquifer/bdb_lexicon_nested.json
and nested_report.json. Every entry the gate does not pass is the flat
entry, unchanged; nothing else is read or written.

It writes nothing while the audit's gate fails, the single-level sample or
a reader's confirmation no longer matches the parser (singleLevelSampleChanged,
confirmedChanged), or Open Scriptures' labels are missing (they change
which entries are eligible).

A nested entry's first sense becomes its outline (lexicon 3.0, core's
record 0144):

- **Senses** in print order: the head (the text before the first label,
  id "0", unlabelled; left out when it has no text), then each printed
  top-level sense, the senses printed under each inside it. A "Note."
  paragraph is an unlabelled sense ("¶1"). The addenda follow unchanged.
- **Ids** are the label path as stored, joined by "/" ("Qal", "Qal/1.",
  "Qal/1./(a)"), unique in the entry (the audit proves it).
- **Labels** are the printed marks, out of the text: each sense's
  definition is its own text, trimmed (the audit's partition). Its
  annotations are the flat ones re-based onto it; one across senses is
  split, one wholly in a label goes with the label (the audit's split).
  Its references are its own scripture annotations', in text order.
- **A dagger** ending a sense's text is printed before the next label (all
  occurrences cited): it moves into that label ("†2."); the id stays "2.".
- **A parent with no text of its own** ("Hiph." before "1.") carries its
  label and senses only.
- **The part of speech** (bdb_aquifer_head) is the head sense's: read again
  from the flat text, it must be the flat sense's and its mark must lie in
  the head's text; then it moves onto sense "0".

The hard zeros (each stops the run): the audit's partition and annotation
problems; an annotation that is not its slice; a leaf with no text; a tree
deeper than a 3.0 tree goes; an id repeated; and against the flat entry,
the labels and texts not joining to its text (whitespace aside), a
scripture, entry-link or Hebrew annotation gained or lost, the
references not the same, or the head's part of speech not on sense "0"
alone.

Usage:
    python3 scripts/bdb_aquifer_nested.py [--validate]
"""

import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bdb_aquifer_head as head_mark  # noqa: E402
import bdb_aquifer_lexicon as lex  # noqa: E402
import bdb_aquifer_outline as outline  # noqa: E402

OUTPUT = lex.OUTPUT
NESTED_FILE = "bdb_lexicon_nested.json"
NESTED_REPORT = "nested_report.json"
KEPT_TYPES = ("scripture", "lexicon-ref", "hebrew")      # never lost to a label
HEAD_FIELDS = ("partOfSpeech", "gloss")                   # the head sense's, from its printed head
DAGGER = "†"


class NestingError(ValueError):
    """An entry the gate passed that cannot be nested as the print has it."""


def sense_id(path: Tuple[str, ...]) -> str:
    return "/".join(path)


def nested_senses(key: str, flat_sense: dict, result: dict, keys: set) -> List[dict]:
    """The outline's senses for a flat entry's first sense (see the module's
    notes), in print order, top level first."""
    definition = flat_sense["definition"]
    text = definition["text"] if isinstance(definition, dict) else definition
    annotations = definition.get("annotations", []) if isinstance(definition, dict) else []
    head = head_mark.read(text, annotations)             # before anything reads the annotations
    problems = outline.partition_problems(text, result)
    reference = copy.deepcopy(annotations)
    built, dropped = outline.sense_annotations(text, result, annotations)
    found, _fates = outline.annotation_problems(text, result, reference, built, dropped, annotations)
    problems += found
    if problems:
        raise NestingError(f"{key}: {problems[0]}")
    rows = []
    for piece, own_annotations in zip(result["pieces"], built):
        items = sorted(({k: v for k, v in item.items() if k != "source"} for item in own_annotations),
                       key=lambda item: (item["start"], -item["end"], item["type"]))
        rows.append([tuple(piece["path"]), piece["label"], text[piece["textStart"]:piece["textEnd"]], items])
    # A dagger ending a sense's text is printed before the next label ("†2.":
    # every occurrence cited): it goes with that label.
    for row, following in zip(rows, rows[1:]):
        if row[2].endswith(DAGGER) and following[1] is not None:
            row[2] = row[2][:-len(DAGGER)].rstrip()
            kept = []
            for item in row[3]:
                if item["end"] <= len(row[2]):
                    kept.append(item)
                elif item["type"] in KEPT_TYPES:
                    raise NestingError(f"{key}: a {item['type']} annotation covers the dagger before {following[1]}")
                elif item["start"] < len(row[2]):      # formatting reaching over the dagger: up to it
                    kept.append({**item, "end": len(row[2]), "text": row[2][item["start"]:]})
                # wholly on the dagger: it goes with the label, as label formatting does
            row[3] = kept
            following[1] = DAGGER + following[1]
    top: List[dict] = []
    by_path: Dict[Tuple[str, ...], dict] = {}
    for path, label, own, items in rows:                  # paths unique: partition_problems proves it
        lex.check_annotations(own, items, keys, f"{key} {sense_id(path)}")
        sense = {"id": sense_id(path)}
        if label is not None:
            sense["label"] = label
        if own:
            sense["definition"] = {"text": own, **({"annotations": items} if items else {})}
        references = [dict(item["data"]) for item in items if item["type"] == "scripture"]
        if references:
            sense["references"] = references
        by_path[path] = sense
        parent = by_path.get(path[:-1]) if len(path) > 1 else None
        if len(path) > 1 and parent is None:
            raise NestingError(f"{key}: {sense_id(path)} has no parent")
        (parent.setdefault("senses", []) if parent is not None else top).append(sense)

    def finish(senses: List[dict], depth: int) -> List[dict]:
        kept = []
        for sense in senses:
            if depth > outline.MAX_DEPTH:
                raise NestingError(f"{key}: deeper than {outline.MAX_DEPTH} levels at {sense['id']}")
            if "senses" in sense:
                sense["senses"] = finish(sense.pop("senses"), depth + 1)
            if "definition" not in sense and not sense.get("senses"):
                if sense["id"] == "0":
                    continue                     # an empty head: the entry opens at a label
                raise NestingError(f"{key}: {sense['id']} has no text and no senses")
            kept.append(sense)
        return kept
    senses = finish(top, 1)
    carried = {name: flat_sense[name] for name in HEAD_FIELDS if name in flat_sense}
    if (head.part_of_speech or None) != carried.get("partOfSpeech"):
        raise NestingError(f"{key}: the flat sense's part of speech is not its head's ({head.part_of_speech!r}): "
                           "convert the flat lexicon again with this version")
    if carried:
        piece = next((piece for piece in result["pieces"] if tuple(piece["path"]) == ("0",)), None)
        if piece is None or not senses or senses[0]["id"] != "0":
            raise NestingError(f"{key}: a part of speech but no head sense")
        if not (piece["textStart"] <= head.mark_start and head.mark_end <= piece["textEnd"]):
            raise NestingError(f"{key}: the part-of-speech mark is not in the head sense's text")
        if "gloss" in carried:                   # the gloss right after the mark, inside the head sense
            at = text.find(carried["gloss"], head.mark_end)
            if at < 0:                           # a sense list ("1. lady, queen; 2. queen-mother"): its pieces in
                parts, at, cursor = re.split(r";\s(?=\d+\.\s)", carried["gloss"]), None, head.mark_end   # order, the
                for part in parts:                                                                  # first the head's
                    found = text.find(part, cursor)
                    if found < 0:
                        at = -1
                        break
                    at, cursor = found if at is None else at, found + len(part)
                if len(parts) < 2 or at is None or at < 0 or not numbered_after(text, head.mark_end, at):
                    raise NestingError(f"{key}: the gloss is not in the head sense's text")
            elif at + len(carried["gloss"]) > piece["textEnd"] and not stem_only(text[piece["textEnd"]:at]) \
                    and not (re.match(r"1\.\s", carried["gloss"]) and numbered_after(text, head.mark_end, at)):
                raise NestingError(f"{key}: the gloss is not in the head sense's text")
        first = senses[0]
        senses[0] = {"id": first["id"], **carried, **{k: v for k, v in first.items() if k != "id"}}
    return senses


def stem_only(between: str) -> bool:
    """Whether the text between the head sense's end and its gloss is one
    stem's name: the verb's only stem, whose gloss the head's is (BDB-4999
    "vb. (cf. Ar. …);—Hiph. prick, pain"; bdb_aquifer_gloss.run_items), or
    the "1." of a numbered head whose sense 1 alone is its gloss (BDB-66
    "n.f. 1. meadow (?)", given without the number)."""
    words = re.findall(r"[^\s;:,—–-]+", between)
    return len(words) == 1 and (outline.stem_key(words[0]) in outline.STEMS or words[0] == "1.")


def numbered_after(text: str, mark_end: int, at: int) -> bool:
    """Whether a numbered head gloss starts right after the mark: its
    numbers are the outline's first senses, so it spans them (BDB-10333
    "n.m. 1. burning heat ; 2. parched ground", owner 2026-12-11)."""
    return at >= mark_end and not text[mark_end:at].strip()


def walk(senses: List[dict]):
    for sense in senses:
        yield sense
        yield from walk(sense.get("senses", []))


def nesting_problems(flat: dict, nested: dict) -> List[str]:
    """The nested entry against the flat one: the same key and lemma, the
    addenda unchanged, labels and texts joining to the flat text but for
    whitespace, no scripture, entry link or Hebrew gained or lost, and the
    same references in the same order."""
    problems = []
    if {k: v for k, v in flat.items() if k != "senses"} != {k: v for k, v in nested.items() if k != "senses"}:
        problems.append("its fields other than senses differ")
    addenda = flat["senses"][1:]
    if nested["senses"][len(nested["senses"]) - len(addenda):] != addenda:
        problems.append("its addenda differ")
    outline_senses = nested["senses"][:len(nested["senses"]) - len(addenda)]
    first = flat["senses"][0]["definition"]
    flat_text = first["text"] if isinstance(first, dict) else first
    flat_annotations = first.get("annotations", []) if isinstance(first, dict) else []
    senses = list(walk(outline_senses))
    joined = "".join(sense.get("label", "") + (sense.get("definition") or {}).get("text", "") for sense in senses)
    if "".join(joined.split()) != "".join(flat_text.split()):
        problems.append("its labels and texts don't join to the flat text")
    ids = Counter(sense["id"] for sense in senses)
    problems += [f"id {name} twice" for name, count in ids.items() if count > 1]
    for kind in KEPT_TYPES:
        def mark(item):
            return item["text"], json.dumps(item.get("data"), sort_keys=True)
        before = Counter(mark(item) for item in flat_annotations if item["type"] == kind)
        after = Counter(mark(item) for sense in senses
                        for item in (sense.get("definition") or {}).get("annotations", []) if item["type"] == kind)
        if before != after:
            problems.append(f"its {kind} annotations differ")
    head_fields = {name: flat["senses"][0][name] for name in HEAD_FIELDS if name in flat["senses"][0]}
    placed = [(sense["id"], name) for sense in senses for name in HEAD_FIELDS if name in sense]
    if head_fields and (senses[0]["id"] != "0" or {name: senses[0].get(name) for name in head_fields} != head_fields):
        problems.append("its head fields differ")
    if sorted(placed) != sorted(("0", name) for name in head_fields):
        problems.append("its head fields are on another sense")
    flat_references = flat["senses"][0].get("references", [])
    if [ref for sense in senses for ref in sense.get("references", [])] != flat_references:
        problems.append("its references differ")
    return problems


def nest(document: dict, model: dict, audit: dict) -> Tuple[dict, dict]:
    """The lexicon with the gate's entries nested, and the report."""
    entries = {entry["key"]: entry for entry in model["entries"]}
    keys = {entry["key"] for entry in document["entries"]}
    if set(entries) != keys:
        raise NestingError(f"the model's entries and the lexicon's differ: {sorted(set(entries) ^ keys)[:5]}")
    chosen = set(audit["predicate"]["nest"])
    out_entries, counts, depths = [], Counter(), Counter()
    for flat in document["entries"]:
        key = flat["key"]
        if key not in chosen:
            out_entries.append(flat)
            counts["entries.flat"] += 1
            continue
        first = flat["senses"][0]["definition"]
        text = first["text"] if isinstance(first, dict) else first
        result = outline.outline(entries[key], text, first.get("annotations", []) if isinstance(first, dict) else [])
        if outline.stored_listing(result["tree"]) != outline.stored_listing(audit["outlines"][key].get("tree", [])):
            raise NestingError(f"{key}: the outline differs from the audit's")
        senses = nested_senses(key, flat["senses"][0], result, keys)
        record = {**{k: v for k, v in flat.items() if k != "senses"}, "senses": senses + flat["senses"][1:]}
        problems = nesting_problems(flat, record)
        if problems:
            raise NestingError(f"{key}: {problems[0]}")
        out_entries.append(record)
        counts["entries.nested"] += 1
        counts["senses.outline"] += sum(1 for _ in walk(senses))
        counts["senses.withoutText"] += sum(1 for sense in walk(senses) if "definition" not in sense)
        counts["entries.headless"] += senses[0]["id"] != "0"

        def depth(items, level=1):
            return max([level] + [depth(item["senses"], level + 1) for item in items if item.get("senses")])
        depths[depth(senses)] += 1
    lexicon = {"meta": document["meta"], "entries": out_entries}
    predicate = audit["predicate"]
    report = {"counts": dict(sorted(counts.items())), "depths": {str(k): v for k, v in sorted(depths.items())},
              "nestNested": predicate["nestNested"], "nestSingleLevel": predicate["nestSingleLevel"],
              "flatByReason": predicate["flatByReason"]}
    return lexicon, report


def refusals(audit: dict, os_labels) -> List[str]:
    """Why the audit does not allow writing."""
    found = []
    if not os_labels or not any(os_labels.values()):
        found.append("Open Scriptures' labels are missing (sources/openscriptures)")
    if not audit["gate"]["passes"]:
        found.append("the outline audit's gate fails")
    if audit["predicate"]["singleLevelSampleChanged"]:
        found.append(f"the single-level sample changed: {audit['predicate']['singleLevelSampleChanged'][:5]}")
    if audit["predicate"]["confirmedChanged"]:
        found.append(f"readers' confirmations no longer match: {audit['predicate']['confirmedChanged'][:5]}")
    return found


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", type=Path, default=outline.MODEL_FILE)
    parser.add_argument("--lexicon", type=Path, default=outline.LEXICON_FILE)
    parser.add_argument("--corrections", type=Path, help="the corrections ledger the lexicon was converted with")
    parser.add_argument("--supplements", type=Path, help="the supplements the lexicon was converted with")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--validate", action="store_true", help="run core's inspect and compare search_text")
    args = parser.parse_args(argv)
    inputs = (args.model, args.lexicon, args.lexicon.parent / lex.REPORT_FILE) + tuple(
        path for path in (args.corrections, args.supplements) if path)
    if any(lex.corrections.same_file(args.output / name, item) for name in (NESTED_FILE, NESTED_REPORT)
           for item in inputs):
        print("Stopped: the nesting would overwrite its input", file=sys.stderr)
        return 1
    try:
        # One read of each input: the bytes checked are the bytes nested.
        model, document, report_sha, gaps = outline.load_all(args.model, args.lexicon, args.corrections, args.supplements)
        flat_by_key = {entry["key"]: entry for entry in document["entries"]}
        if {entry["key"] for entry in model["entries"]} != set(flat_by_key):
            raise ValueError("the model's entries and the lexicon's differ")
        os_labels = outline.open_scriptures_top_labels(model)
        audit = outline.audit(model["entries"], flat_by_key, os_labels, gaps)
        found = refusals(audit, os_labels)
        if found:
            raise ValueError("; ".join(found))
        lexicon, report = nest(document, model, audit)
    except ValueError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / NESTED_FILE
    encoded = (json.dumps(lexicon, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    lex.source.write_atomically(path, encoded)
    lex.source.write_atomically(args.output / NESTED_REPORT, lex.source.encode_json(
        {"nestedSha256": hashlib.sha256(encoded).hexdigest(), "flatSha256": report_sha, **report}))
    print(f"Wrote {path}: {report['counts']}")
    if args.validate:
        problems = lex.inspect_clean(path)
        print(f"lamp-module inspect: {'clean' if not problems else f'{len(problems)} problems'}")
        for line in problems[:20]:
            print(f"  {line}")
        differing = lex.search_text_differences(lexicon)
        print(f"search_text against core's compiler: {len(differing)} entries differ {differing[:5]}")
        if problems or differing:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
