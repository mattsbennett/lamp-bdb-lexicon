#!/usr/bin/env python3
"""The corrections ledger: places where the BibleAquifer text of BDB differs
from the 1906 print, each read against the scan, applied to the source model
before anything is built from it.

A confirmed correction changes the shown text (the owner's ruling). The
ledger is sources/bdb_aquifer/corrections.json; each item names an entry,
the digital text to change ("from", empty for an insertion), what the print
has ("to"), and the digital words either side ("before", "after"), which
together must occur exactly once in the entry's text; "bold" marks the
corrected words bold where the print is bold and the digital text is not.
Every item records the page and column, who read it and how sure they were.

Only the entry's own text is corrected, never an addendum. An edit is the
smallest change that turns "from" into "to" (the shared start and end
stay), and the source model's positions move with it: spans, paragraph
breaks and run-in Strong's markers. An edit may not touch a citation, a
link or a marker, the headword (the entry's first Hebrew span, which the
converter exports as the lemma) or the space a printed paragraph starts
after. Only Latin-script text is written, changed or made bold (LATIN_BLOCKS),
whether or not a span tags it: another script goes only as a whole tagged
span within the item's words that "to", all Latin, reads ("ב:" read for
"b."), and the span goes with it; a combining mark is never added after
another script's letter, and an edit never ends just before a mark (which
would pass to another letter). Otherwise a
same-length edit moves nothing; a longer or shorter edit drops any span it
replaces whole, and a span starting where it starts keeps its start; an
insertion at a span's end stays outside it, one at its start goes before
it, and one inside an italic or bold span widens it. Anything else stops
the run: a passage not found exactly once, two items overlapping or meeting
at one place, an edit cutting a span or touching another script, a field
of the wrong type.

The source model file itself stays the reading of the pinned sources; the
converter (bdb_aquifer_lexicon.py) and the outline audit
(bdb_aquifer_outline.py) both apply the ledger to it.
"""

import copy
import hashlib
import json
import os
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
LEDGER = REPOSITORY_ROOT / "sources/bdb_aquifer/corrections.json"

# Spans whose text is data (a citation, an entry link, a digitiser's mark):
# no correction may change them.
PROTECTED = {"ref", "resourceRef", "looseRef", "marker"}
# Spans of another script: never edited, only replaced whole by Latin
# ("ב:" read for "b."), when they go.
SCRIPTS = {"hebrew", "script"}
FIELDS = {"entry", "before", "from", "after", "to", "class", "page", "column", "reader", "confidence"}
OPTIONAL = {"bold", "printShows", "readId", "notes"}


class CorrectionError(ValueError):
    """A ledger item that cannot be applied as written."""


def read(path: Path = LEDGER) -> Tuple[List[dict], str]:
    """The ledger's items, checked, and the SHA-256 of the bytes they were
    read from (the converter records it; the outline audit checks it)."""
    data = path.read_bytes()
    return checked(json.loads(data.decode("utf-8"))), hashlib.sha256(data).hexdigest()


def load(path: Path = LEDGER) -> List[dict]:
    return read(path)[0]


def checked(document) -> List[dict]:
    items = document.get("corrections") if isinstance(document, dict) else None
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise CorrectionError("the ledger's corrections must be a list of items")
    for number, item in enumerate(items):
        missing, unknown = FIELDS - set(item), set(item) - FIELDS - OPTIONAL
        if missing or unknown:
            raise CorrectionError(f"ledger item {number} ({item.get('entry')}): "
                                  f"missing {sorted(missing)}, unknown {sorted(unknown)}")
        wrong = [name for name in ("entry", "before", "from", "after", "to", "class", "reader", "confidence")
                 if not isinstance(item[name], str)]
        if not (type(item["page"]) is int and 1 <= item["page"] <= 1200):
            wrong.append("page")
        if item["column"] not in ("left", "right"):
            wrong.append("column")
        if "bold" in item and not isinstance(item["bold"], bool):
            wrong.append("bold")
        wrong += [name for name in ("printShows", "readId", "notes") if name in item and not isinstance(item[name], str)]
        if wrong:
            raise CorrectionError(f"ledger item {number} ({item.get('entry')}): wrong type or value for {wrong}")
        if item["from"] == item["to"] and not item.get("bold"):
            raise CorrectionError(f"ledger item {number} ({item['entry']}): changes nothing")
    return items


# What a correction may write, change or make bold: Latin-script text. ASCII,
# Latin-1, Latin Extended-A and -B, spacing modifiers (ʿ ʾ), combining
# diacritics, Latin Extended Additional (ḳ), general punctuation (— ‘ ’ ‖ …),
# superscripts and subscripts.
LATIN_BLOCKS = ((0x20, 0x7E), (0xA0, 0x24F), (0x2B0, 0x36F), (0x1E00, 0x1EFF), (0x2000, 0x209F))


def same_file(first: Path, second: Path) -> bool:
    """Whether two paths name one file: links followed, and names differing
    only in case where the volume ignores case (macOS's does)."""
    if first.exists() and second.exists():
        return os.path.samefile(first, second)
    return first.resolve() == second.resolve()


def latin(char: str) -> bool:
    return any(low <= ord(char) <= high for low, high in LATIN_BLOCKS)


def combining(char: str) -> bool:
    return unicodedata.category(char).startswith("M")


def base(text: str, position: int) -> Optional[str]:
    """The letter a mark at position belongs to: the nearest character at or
    before it that is not a combining mark."""
    while position >= 0 and combining(text[position]):
        position -= 1
    return text[position] if position >= 0 else None


def latin_at(text: str, position: int) -> bool:
    """Latin, and for a combining mark, on a Latin character ("γ̄" is Greek)."""
    letter = base(text, position)
    return latin(text[position]) and (letter is None or latin(letter))


def latin_reading(text: str) -> bool:
    return any(char.isalpha() for char in text) and all(latin_at(text, position) for position in range(len(text)))


def smallest_edit(old: str, new: str) -> Tuple[int, int, str]:
    """(start, end, replacement) within old: the shared start and end kept,
    a combining mark kept only with its letter."""
    start = 0
    while start < min(len(old), len(new)) and old[start] == new[start]:
        start += 1
    end = 0
    while end < min(len(old), len(new)) - start and old[-1 - end] == new[-1 - end]:
        end += 1
    # A mark shared at the end stays with the letter edited before it.
    while end and combining(old[len(old) - end]):
        end -= 1
    return start, len(old) - end, new[start:len(new) - end]


def find(text: str, item: dict) -> int:
    """Where the item's "from" starts in text: its passage must occur once."""
    passage = item["before"] + item["from"] + item["after"]
    hits, at = [], text.find(passage)
    while at != -1:
        hits.append(at)
        at = text.find(passage, at + 1)
    if len(hits) != 1:
        raise CorrectionError(f"{item['entry']}: the passage {passage!r} occurs {len(hits)} times")
    return hits[0] + len(item["before"])


def shift(position: int, start: int, end: int, delta: int, where: str) -> int:
    """A position outside the edit [start, end), moved by it."""
    if position <= start:
        return position
    if position >= end:
        return position + delta
    raise CorrectionError(f"{where}: position {position} falls inside the edit {start}-{end}")


def apply_entry(entry: dict, items: List[dict]) -> List[dict]:
    """Apply the entry's ledger items to it in place; returns what was
    applied, with each item's position in the uncorrected text."""
    key, text = entry["key"], entry["text"]
    headword = next((span for span in entry["spans"] if span[2] == "hebrew"), None)
    edits = []
    for item in items:
        at = find(text, item)
        start, end, replacement = smallest_edit(item["from"], item["to"])
        edits.append((at + start, at + end, replacement, at, item))
    # Whole items may not overlap or meet at one place (a bold correction
    # covers all its words, an insertion has no order against another).
    edits.sort(key=lambda edit: (edit[3], edit[3] + len(edit[4]["from"])))
    for before, after in zip(edits, edits[1:]):
        if after[3] < before[3] + len(before[4]["from"]) or after[3] == before[3]:
            raise CorrectionError(f"{key}: corrections at {before[3]} and {after[3]} overlap")
    # Nor may the smallest edits meet ("a" to "a!" beside "b" to "?b").
    smallest = sorted((start, end) for start, end, *_ in edits)
    for before, after in zip(smallest, smallest[1:]):
        if after[0] < before[1] or after[0] == before[0] or (after[0] == before[1] and (after[0] == after[1] or before[0] == before[1])):
            raise CorrectionError(f"{key}: corrections at {before[0]} and {after[0]} meet")
    for start, end, replacement, at, item in edits:
        # Only Latin-script text is written, changed or made bold, tagged or
        # not; another script only goes as a whole tagged span within the
        # item's words that "to" reads as Latin ("ב:" for "b.").
        item_end = at + len(item["from"])
        read_whole = [span for span in entry["spans"] if span[2] in SCRIPTS and at <= span[0] and span[1] <= item_end
                      and latin_reading(item["to"])]
        if not all(latin(char) for char in replacement):
            raise CorrectionError(f"{key}: the correction at {start} writes another script")
        if replacement and combining(replacement[0]) and start > 0 and not latin_at(text, start - 1):
            raise CorrectionError(f"{key}: the correction at {start} marks another script")
        if end < len(text) and combining(text[end]):
            raise CorrectionError(f"{key}: the correction at {start} parts a mark from its letter")
        if not all(latin_at(text, position) or any(span[0] <= position < span[1] for span in read_whole)
                   for position in range(start, end)):
            raise CorrectionError(f"{key}: the correction at {start} changes another script")
        if item.get("bold") and (not all(latin_at(item["to"], position) for position in range(len(item["to"]))) or any(
                span[2] in SCRIPTS | PROTECTED and span[0] < item_end and span[1] > at and span not in read_whole
                for span in entry["spans"])):
            raise CorrectionError(f"{key}: the bold correction at {at} covers another script, a citation or a link")
        if headword and (headword[0] < end and headword[1] > start if end > start else headword[0] < start < headword[1]):
            raise CorrectionError(f"{key}: the correction at {start} touches the headword")
        if any(start <= offset - 1 < end for offset in entry["breaks"]):
            raise CorrectionError(f"{key}: the correction at {start} replaces a paragraph's space")
    applied = []
    for start, end, replacement, at, item in reversed(edits):
        delta = len(replacement) - (end - start)
        spans = []
        for span in entry["spans"]:
            span_start, span_end, kind = span[0], span[1], span[2]
            touches = span_start < end and span_end > start if end > start else span_start < start < span_end
            if kind in PROTECTED and touches:
                raise CorrectionError(f"{key}: the correction at {start} touches a {kind} span")
            if kind in SCRIPTS and touches:
                # Another script is never edited, only read for Latin whole
                # ("ב:" for "b."): the span goes, and must lie within the
                # item's words, and "to" be Latin.
                if end > start and span_start >= at and span_end <= at + len(item["from"]) \
                        and latin_reading(item["to"]):
                    continue
                raise CorrectionError(f"{key}: the correction at {start} touches a {kind} span")
            if end > start:
                if delta == 0:
                    spans.append(list(span))             # same length: nothing moves
                    continue
                if start <= span_start and span_end <= end:
                    continue                             # replaced whole
                if start < span_start < end or start < span_end < end:
                    raise CorrectionError(f"{key}: the correction at {start} cuts a {kind} span")
            moved = list(span)
            # A span starting where a replacement starts keeps its start
            # (the replacement joins it); one starting at an insertion moves.
            moved[0] = span_start if span_start < start or (span_start == start < end) else span_start + delta
            moved[1] = span_end if span_end <= start else span_end + delta
            spans.append(moved)
        entry["text"] = entry["text"][:start] + replacement + entry["text"][end:]
        entry["breaks"] = [shift(offset, start, end, delta, key) for offset in entry["breaks"]]
        for run in entry.get("strongsRunIn", []):
            run["at"] = shift(run["at"], start, end, delta, key)
        if item.get("bold"):
            bold_start, bold_end = at, at + len(item["to"])
            for span in spans:
                if span[2] == "italic" and span[0] < bold_end and span[1] > bold_start:
                    if not (bold_start <= span[0] and span[1] <= bold_end):
                        raise CorrectionError(f"{key}: the bold correction at {at} cuts an italic span")
            spans = [span for span in spans if not (span[2] == "italic" and bold_start <= span[0] and span[1] <= bold_end)]
            # One bold span over the words, joined with any bold it meets
            # ("1" bold, "1." corrected bold: one label, not two).
            while True:
                joined = [span for span in spans if span[2] == "bold" and span[0] <= bold_end and span[1] >= bold_start]
                if not joined:
                    break
                spans = [span for span in spans if span not in joined]
                bold_start = min([bold_start] + [span[0] for span in joined])
                bold_end = max([bold_end] + [span[1] for span in joined])
            spans.append([bold_start, bold_end, "bold"])
        entry["spans"] = sorted(spans, key=lambda span: (span[0], span[1]))
        applied.append({"entry": key, "at": at, "from": item["from"], "to": item["to"], "class": item["class"],
                        "page": item["page"]})
    return list(reversed(applied))


def apply(model: dict, items: Optional[List[dict]] = None) -> Tuple[dict, List[dict]]:
    """A copy of the source model with the ledger applied, and what was
    applied. Every item's entry must be in the model."""
    items = load() if items is None else items
    by_entry: Dict[str, List[dict]] = {}
    for item in items:
        by_entry.setdefault(item["entry"], []).append(item)
    corrected = copy.deepcopy(model)
    entries = {entry["key"]: entry for entry in corrected["entries"]}
    unknown = sorted(set(by_entry) - set(entries))
    if unknown:
        raise CorrectionError(f"the ledger names entries the model does not have: {unknown[:5]}")
    applied = []
    for key in sorted(by_entry, key=lambda key: int(key.split("-")[1])):
        applied += apply_entry(entries[key], by_entry[key])
    return corrected, applied
