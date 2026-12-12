#!/usr/bin/env python3
"""Map Strong's Hebrew numbers to the rebuilt BDB's entries (item 4 of the rebuild).

Writes outputs/bdb_aquifer/strongs_hebrew_to_bdb_mapping.json, in the shape of
outputs/strongs_hebrew_to_bdb_mapping.json (which bundle_all imports into
lexicon_mappings: source key "H" + the number, unpadded and upper-case;
targets the dictionary's entry keys), and strongs_report.json beside it.

- **The pairs** are the Open Scriptures Hebrew Bible project's Lexical Index
  (sources/openscriptures/LexicalIndex.xml, CC BY 4.0, upstream 21c9add13bc7),
  which joins Strong's numbers to the entries of Open Scriptures' own
  digitisation of BDB (BrownDriverBriggs.xml). Each of those entries is
  carried to a BDB-N key by finding the same printed entry in our source
  model: both digitisations run in the printed order, so they are aligned
  section by section (Hebrew, then the Aramaic appendix) on the printed page
  (one page apart at most), the headword's letters and pointing, and how
  alike the two entries' opening Latin text is (Aquifer merges stubs and
  garbles headwords, so letters alone pair homographs one off). Only which
  entry is which is taken from Open Scriptures; none of its text. Where
  Aquifer split one printed entry in two, a target brings the whole entry.
- **Aquifer's [Str N]** markers (the source model's strongs and strongsRunIn)
  are a second witness. Where the index has no pair for a number, or none
  whose entry was matched, Aquifer's entries are the mapping; where both have
  pairs, the index's are, and a difference is reported as a conflict.
- **Not used**: the eliranwong CSV's StrongNumber column and the current
  mapping file. --compare-current prints which keys differ from the current
  file, as a diagnostic; nothing of it is written.

Each number is classed: both agree (the same entries), index only, source
only, or conflict. The report lists every conflict, every source-only number,
every Open Scriptures entry with Strong's numbers that found no entry of
ours, and every Strong's number (H1-H8674) left without a target.

Usage:
    python3 scripts/bdb_aquifer_strongs.py [--model outputs/bdb_aquifer/source_model.json]
"""

import argparse
import bisect
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bdb_aquifer_source as source  # noqa: E402

OPEN_SCRIPTURES = REPOSITORY_ROOT / "sources/openscriptures"
OUTPUT = REPOSITORY_ROOT / "outputs/bdb_aquifer"
MAPPING_FILE = "strongs_hebrew_to_bdb_mapping.json"
REPORT_FILE = "strongs_report.json"
CURRENT_MAPPING = REPOSITORY_ROOT / "outputs/strongs_hebrew_to_bdb_mapping.json"
NS = "{http://openscriptures.github.com/morphhb/namespace}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
INDEX_VERSION = "upstream commit 21c9add13bc7 (2019-09-02)"
STRONGS_RANGE = range(1, 8675)

# The alignment: what a pair of entries is worth. Letters the same in any of
# the headword forms each prints at the head of the entry; letters one apart
# (Aquifer's text often has ח for צ, ך for ח); same page.
SAME_LETTERS, NEAR_LETTERS, SAME_PAGE, SAME_POINTS, TEXT, PAIR_COST = 3.0, 1.5, 1.0, 1.0, 3.0, 3.0
LATIN_LETTERS = 60
# How alike the opening text must be for between() to pair one entry with
# one of two; the other must be at most half as alike.
ONE_OF_TWO = 0.3
# Our entry for a bare root ("VI. ערב (√ of foll.; ...") pairs only with an
# Open Scriptures root (type="root", which also marks a section's first
# word): an entry under it is the next entry's.
OTHER_THAN_ROOT = 3.0
ROOT_ENTRY = re.compile(r"[†‡\s]*(?:[IVX]+\.\s*)*\[?[\u05d0-\u05ea]+\]?\s*\(?\s*√")
# How far into an entry a Hebrew word still heads it.
HEAD_CHARACTERS = 60


class MappingError(Exception):
    pass


@dataclass
class Entry:
    key: str                 # BDB-N, or Open Scriptures' id
    language: str            # hebrew or aramaic
    page: int
    letters: Set[str]        # the headword forms' letters
    strongs: List[int] = field(default_factory=list)
    points: Set[str] = field(default_factory=set)   # the same forms, pointed
    bigrams: Set[str] = field(default_factory=set)  # letter pairs of the entry's opening Latin text
    root: bool = False       # ours: a bare root ("√ of foll."); Open Scriptures: type="root"
    continuation: bool = False  # ours: goes on with the entry before (printed_entries); not aligned


# ---------------------------------------------------------------- reading

def heading_letters(words: List[str]) -> Set[str]:
    return {source.skeleton(word) for word in words} - {""}


def opening_bigrams(text: str) -> Set[str]:
    """Pairs of letters in the first LATIN_LETTERS Latin letters of an entry:
    two digitisations of one printed entry open alike ("n.m. splendour,
    majesty"), and a root or a pointer opens otherwise."""
    letters = source.latin_key(text)[:LATIN_LETTERS]
    return {letters[k:k + 2] for k in range(len(letters) - 1)}


def text_likeness(ours: "Entry", theirs: "Entry") -> float:
    if not ours.bigrams or not theirs.bigrams:
        return 0.0
    return 2 * len(ours.bigrams & theirs.bigrams) / (len(ours.bigrams) + len(theirs.bigrams))


def heading_points(words: List[str]) -> Set[str]:
    """Pointed forms only: a form without vowels says nothing about pointing."""
    return {source.pointed(word) for word in words if re.search("[\u05b0-\u05bb\u05c7]", word)}


def read_open_scriptures_bdb(path: Path) -> List[Entry]:
    """Open Scriptures' BDB entries in printed order, each with its section,
    printed page (status p) and the letters of the Hebrew words at its head."""
    entries = []
    for part in ET.parse(path).getroot().findall(NS + "part"):
        language = {"heb": "hebrew", "arc": "aramaic"}.get(part.get(XML_LANG))
        if language is None:
            raise MappingError(f"{path}: part {part.get('id')} is in no known language")
        for element in part.iter(NS + "entry"):
            status = element.find(NS + "status")
            if status is None or not (status.get("p") or "").isdigit():
                raise MappingError(f"{path}: entry {element.get('id')} has no printed page")
            text = "".join(element.itertext())
            if status.text and text.rstrip().endswith(status.text.strip()):
                text = text.rstrip()[:-len(status.text.strip())]   # the editing status, "done"
            words = [w.text for w in element.iter(NS + "w") if w.text and 0 <= text.find(w.text) < HEAD_CHARACTERS]
            entries.append(Entry(element.get("id"), language, int(status.get("p")), heading_letters(words),
                                 points=heading_points(words), bigrams=opening_bigrams(text),
                                 root=element.get("type") == "root"))
    if len({entry.key for entry in entries}) != len(entries):
        raise MappingError(f"{path}: two entries share an id")
    return entries


def mend_pages(entries: List[Entry]) -> List[dict]:
    """Open Scriptures' page for an entry is now and then a slip (h.ff.ae
    "301" among 350s): a page out of order with the entries on both sides of
    it becomes the page before it. Returns what was changed."""
    mended = []
    for language in ("hebrew", "aramaic"):
        run = [entry for entry in entries if entry.language == language]
        for k in range(1, len(run)):
            before, here = run[k - 1].page, run[k].page
            after = run[k + 1].page if k + 1 < len(run) else None
            if (here < before and (after is None or here < after)) or (
                    after is not None and here > after and before <= after and here > before):
                mended.append({"id": run[k].key, "printed": here, "read": before})
                run[k].page = before
    return mended


def model_entries(model: dict) -> List[Entry]:
    """Our entries in printed order, with Aquifer's [Str N] numbers (the
    leading marker's and those run into the text), each once."""
    entries = []
    for item in sorted(model["entries"], key=lambda entry: entry["entry"]):
        words = [item["headword"] or ""] + [item["text"][span[0]:span[1]] for span in item["spans"]
                                            if span[2] == "hebrew" and span[0] < HEAD_CHARACTERS]
        numbers = list(item["strongs"]) + [n for run in item.get("strongsRunIn", []) for n in run["numbers"]]
        entries.append(Entry(item["key"], item["language"], int(item["page"]), heading_letters(words),
                             list(dict.fromkeys(numbers)), heading_points(words), opening_bigrams(item["text"]),
                             bool(ROOT_ENTRY.match(item["text"]))))
    return entries


# Aquifer now and then splits one printed entry in two: a stem's forms
# ("Hiph. Pf. 3 ms. ...") or a numbered sense ("II. As prep. upon") begins an
# entry of its own. Such an entry continues the one before it.
CONTINUATION = re.compile(
    r"(?:†\s*)?(?:(?:Qal|Niph|Pi|Pu|Hiph|Hoph|Hithp|Hithpa|Hithpo|Hithpal|Pilp|Po|Pul|Pe|Pa|Haph|Aph|Ithpe|Ithpa"
    r"|Hithpe|Shaph|Ishtaph)\.\s|[IVX]+\.\s+(?!v\.|[IVX]+\b)[A-Za-z])")


# Or an entry ends mid-sentence ("lattice-work, network;—abs.", "Impf. 3 ms.
# … Is 53:8 (abs.); 1 S.") and the next goes on with the forms.
ENDS_OPEN = re.compile(r";—\s*(?:abs|cstr|pl|sf)\.\s*$|;\s*\d\s?[sS]\.\s*$")
# Or the next entry is a phrase of the entry before it, printed under it
# ("† אַחֲרַי adj. Pr 28:23", then "אָדָם אַחֲרַי a man that turneth
# backwards"): its headword holds the one before as a word, it has no
# dagger, and it points nowhere ("חֲצִי הַמְּנֻחוֺת … v. מָנַהַת" is a pointer).
POINTER_ANYWHERE = re.compile(r"(?<![A-Za-z])v\.\s")


def phrase_of(item: dict, before: Optional[dict]) -> bool:
    if before is None or not item["headword"] or not before["headword"] or item["language"] != before["language"]:
        return False
    words = item["headword"].split()
    return (len(words) > 1 and before["headword"] in words and not item["text"].lstrip().startswith("†")
            and not POINTER_ANYWHERE.search(item["text"]))


def printed_entries(model: dict) -> Dict[str, List[str]]:
    """BDB-N -> the keys that print one entry together: the entry and those
    that continue it, in order. Only entries in such a group are listed."""
    groups: Dict[str, List[str]] = {}
    head: Optional[List[str]] = None
    previous = ""
    before: Optional[dict] = None
    for item in sorted(model["entries"], key=lambda entry: entry["entry"]):
        # An open ending goes on into the next entry unless that one starts
        # with a dagger, its own headword ("; 2 S." then "† אֵם n.f. mother").
        continues = (CONTINUATION.match(item["text"])
                     or (ENDS_OPEN.search(previous) and not item["text"].lstrip().startswith("†"))
                     or phrase_of(item, before))
        previous, before = item["text"], item
        if head is not None and continues:
            head.append(item["key"])
            groups[item["key"]] = head
            groups[head[0]] = head
        else:
            head = [item["key"]]
    return groups


def read_index(path: Path) -> Tuple[Dict[int, List[str]], List[dict]]:
    """Strong's number -> Open Scriptures BDB ids, in the index's order; and
    the xrefs whose strong is not a number (the index's prefix codes, "b" for
    the preposition ב and the like), which are left out."""
    pairs: Dict[int, List[str]] = defaultdict(list)
    other = []
    for xref in ET.parse(path).getroot().iter(NS + "xref"):
        bdb, strong = xref.get("bdb"), xref.get("strong")
        if not bdb or not strong:
            continue
        if not re.fullmatch(r"\d+", strong):
            other.append({"strong": strong, "bdb": bdb})
            continue
        number = int(strong)
        if bdb not in pairs[number]:
            pairs[number].append(bdb)
    return dict(pairs), other


def read_strongs_languages(path: Path) -> Dict[int, str]:
    """H number -> the language Open Scriptures' Strong's dictionary gives its
    word: heb, arc, or x-pn (a name)."""
    languages = {}
    for element in ET.parse(path).getroot().iter(NS + "entry"):
        word = element.find(NS + "w")
        match = re.fullmatch(r"H(\d+)", element.get("id") or "")
        if match and word is not None:
            languages[int(match.group(1))] = word.get(XML_LANG) or ""
    return languages


# ---------------------------------------------------------------- alignment

def one_apart(a: str, b: str) -> bool:
    """Letters that differ by one letter changed, added or dropped (three
    letters or more)."""
    if abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 3:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long = (a, b) if len(a) < len(b) else (b, a)
    return any(long[:k] + long[k + 1:] == short for k in range(len(long)))


def likeness(ours: Entry, theirs: Entry) -> str:
    if ours.letters & theirs.letters:
        return "same"
    if any(one_apart(a, b) for a in ours.letters for b in theirs.letters):
        return "near"
    return "other"


def pair_value(ours: Entry, theirs: Entry) -> float:
    value = {"same": SAME_LETTERS, "near": NEAR_LETTERS, "other": 0.0}[likeness(ours, theirs)]
    value += SAME_POINTS if ours.points & theirs.points else 0.0
    value += TEXT * text_likeness(ours, theirs)
    value -= OTHER_THAN_ROOT if ours.root and not theirs.root else 0.0
    return value + (SAME_PAGE if ours.page == theirs.page else 0.0) - PAIR_COST


def align(ours: List[Entry], theirs: List[Entry]) -> List[Tuple[int, int]]:
    """The order-keeping pairing of two runs of entries with the greatest
    total value, an entry pairing only with one printed within a page of it
    (either run may leave an entry out). (i, j) index pairs, in order."""
    if not ours or not theirs:
        return []
    pages = [entry.page for entry in theirs]
    for earlier, later in zip(ours, ours[1:]):
        if later.page < earlier.page:
            raise MappingError(f"{later.key}: printed page goes back ({earlier.page} to {later.page})")
    if pages != sorted(pages):
        raise MappingError("Open Scriptures' printed pages go back")
    m = len(theirs)
    lowest = float("-inf")

    def window(i: int) -> Tuple[int, int]:
        page = ours[i - 1].page
        return (max(0, bisect.bisect_left(pages, page - 2) - 3),
                min(m, bisect.bisect_right(pages, page + 2) + 3))

    previous = {j: 0.0 for j in range(0, window(1)[1] + 1)}
    steps: List[Optional[dict]] = [None]
    for i in range(1, len(ours) + 1):
        low, high = window(i)
        low = min(low, min(previous))
        current, step = {}, {}
        for j in range(low, high + 1):
            best, move = previous.get(j, lowest), "skip ours"
            value = current.get(j - 1, lowest)
            if value > best:
                best, move = value, "skip theirs"
            if j > 0 and abs(ours[i - 1].page - theirs[j - 1].page) <= 1 and previous.get(j - 1, lowest) > lowest:
                value = previous[j - 1] + pair_value(ours[i - 1], theirs[j - 1])
                if value > best:
                    best, move = value, "pair"
            current[j], step[j] = best, move
        steps.append(step)
        previous = current
    j = max(previous, key=lambda k: (previous[k], k))
    pairs, i = [], len(ours)
    while i > 0:
        move = steps[i].get(j, "skip ours")
        if move == "pair":
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif move == "skip theirs":
            j -= 1
        else:
            i -= 1
    return pairs[::-1]


def between(ours: List[Entry], theirs: List[Entry], pairs: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Entries the alignment left out on both sides between the same two
    pairs, as many on each side (two at most) and each on the same page as
    its partner: the same printed entries, whose headwords one digitisation
    garbled ("(א)רָמַת" read as מַת). Paired in order."""
    found = []
    for (i0, j0), (i1, j1) in zip([(-1, -1)] + pairs, pairs + [(len(ours), len(theirs))]):
        gap, other = i1 - i0 - 1, j1 - j0 - 1
        if 0 < gap <= 2 and other == gap and all(
                ours[i0 + k].page == theirs[j0 + k].page for k in range(1, gap + 1)):
            found += [(i0 + k, j0 + k) for k in range(1, gap + 1)
                      if not (ours[i0 + k].root and not theirs[j0 + k].root)]
        elif {gap, other} == {1, 2}:
            # One entry against two: the one whose opening text is like it
            # (Aquifer garbled "[שֵׂחַ] n.[m.] thought" and printed a pointer beside it).
            options = [(i0 + k, j0 + 1) for k in (1, 2)] if gap == 2 else [(i0 + 1, j0 + k) for k in (1, 2)]
            options = [(i, j) for i, j in options if ours[i].page == theirs[j].page
                       and not (ours[i].root and not theirs[j].root)]
            scored = sorted(((text_likeness(ours[i], theirs[j]), (i, j)) for i, j in options), reverse=True)
            if scored and scored[0][0] >= ONE_OF_TWO and (len(scored) == 1 or scored[1][0] <= scored[0][0] / 2):
                found.append(scored[0][1])
    return found


def matched_entries(ours: List[Entry], theirs: List[Entry], counts: Counter) -> Dict[str, str]:
    """Open Scriptures id -> BDB-N, section by section. A pair is kept when
    the headword letters are the same, or one letter apart on the same page
    (Aquifer's צ printed ח); one letter apart a page off only between two kept
    neighbours. Unlike letters come only on one page (between() pairs only
    there, and align() values them a page apart at nothing), and are kept."""
    matched = {}
    for language in ("hebrew", "aramaic"):
        a = [entry for entry in ours if entry.language == language and not entry.continuation]
        b = [entry for entry in theirs if entry.language == language]
        pairs = align(a, b)
        pairs = sorted(pairs + between(a, b, pairs))
        at = {i: j for i, j in pairs}
        kinds = {i: likeness(a[i], b[j]) for i, j in pairs}
        for i, j in pairs:
            kind = kinds[i]
            keep = kind in ("same", "other") or (kind == "near" and (
                a[i].page == b[j].page
                or (kinds.get(i - 1) == "same" and at.get(i - 1) == j - 1
                    and kinds.get(i + 1) == "same" and at.get(i + 1) == j + 1)))
            counts[f"alignment.{language}.pairs.{kind}" + ("" if keep else ".dropped")] += 1
            if keep:
                matched[b[j].key] = a[i].key
        counts[f"alignment.{language}.ours"] = len(a)
        counts[f"alignment.{language}.openScriptures"] = len(b)
    return matched


# ---------------------------------------------------------------- the mapping

def build_mapping(ours: List[Entry], index: Dict[int, List[str]], matched: Dict[str, str],
                  counts: Counter, groups: Optional[Dict[str, List[str]]] = None
                  ) -> Tuple[Dict[str, List[str]], dict]:
    """"H<n>" -> BDB-N keys in printed order, and what the report lists. A key
    in a split printed entry (groups) brings the whole entry's keys."""
    groups = groups or {}
    order = {entry.key: position for position, entry in enumerate(ours)}
    language = {entry.key: entry.language for entry in ours}

    def whole(keys) -> List[str]:
        return sorted({k for key in keys for k in groups.get(key, [key])}, key=order.get)

    by_index: Dict[int, List[str]] = {}
    lost: Dict[int, List[str]] = {}
    for number, targets in index.items():
        found = whole(matched[target] for target in targets if target in matched)
        missing = [target for target in targets if target not in matched]
        if found:
            by_index[number] = found
        if missing:
            lost[number] = missing
    by_source: Dict[int, List[str]] = defaultdict(list)
    for entry in ours:
        for number in entry.strongs:
            by_source[number].append(entry.key)
    by_source = {number: whole(keys) for number, keys in by_source.items()}

    mapping: Dict[int, List[str]] = {}
    classes: Dict[int, str] = {}
    conflicts, source_only = [], []
    for number in sorted(set(by_index) | set(by_source)):
        mine, theirs = by_index.get(number), by_source.get(number)
        if mine and theirs:
            if set(mine) == set(theirs):
                classes[number] = "bothAgree"
            else:
                classes[number] = "conflict"
                kind = "overlap" if set(mine) & set(theirs) else "disjoint"
                counts[f"strongs.conflict.{kind}"] += 1
                conflicts.append({"strong": f"H{number}", "index": mine, "source": theirs, "kind": kind})
            mapping[number] = mine
        elif mine:
            classes[number] = "indexOnly"
            mapping[number] = mine
        else:
            classes[number] = "sourceOnly"
            mapping[number] = theirs
            why = "index entry unmatched" if number in lost else "not in the index"
            counts[f"strongs.sourceOnly.{why}"] += 1
            source_only.append({"strong": f"H{number}", "source": theirs, "why": why,
                                "indexEntries": lost.get(number, [])})
    for number, kind in classes.items():
        counts[f"strongs.{kind}"] += 1
    outside = sorted(number for number in mapping if number not in STRONGS_RANGE)
    for number in outside:
        counts["strongs.outsideH1-H8674"] += 1
    output = {f"H{number}": targets for number, targets in sorted(mapping.items())}
    pairs = sum(len(targets) for targets in output.values())
    counts["mapping.numbers"], counts["mapping.pairs"] = len(output), pairs
    counts["mapping.pairs.aramaicEntries"] = sum(1 for targets in output.values() for key in targets
                                                 if language[key] == "aramaic")
    details = {"conflicts": conflicts, "sourceOnly": source_only,
               "indexPairsLost": {f"H{n}": ids for n, ids in sorted(lost.items())},
               "outsideH1-H8674": [f"H{n}" for n in outside], "classes": classes}
    return output, details


def report(ours: List[Entry], theirs: List[Entry], index: Dict[int, List[str]], other_codes: List[dict],
           matched: Dict[str, str], mapping: Dict[str, List[str]], details: dict, languages: Dict[int, str],
           counts: Counter) -> dict:
    strong_of = defaultdict(list)
    for number, ids in index.items():
        for bdb_id in ids:
            strong_of[bdb_id].append(f"H{number}")
    unmatched = [{"id": entry.key, "language": entry.language, "page": entry.page,
                  "letters": sorted(entry.letters), "strongs": strong_of.get(entry.key, [])}
                 for entry in theirs if entry.key not in matched]
    counts["openScriptures.unmatched"] = len(unmatched)
    counts["openScriptures.unmatched.withStrongs"] = sum(1 for item in unmatched if item["strongs"])
    ours_matched = set(matched.values())
    unmatched_ours = [{"key": entry.key, "language": entry.language, "page": entry.page,
                       "letters": sorted(entry.letters), "strongs": entry.strongs}
                      for entry in ours if entry.key not in ours_matched]
    counts["ours.unmatched"] = len(unmatched_ours)
    counts["index.numbers"] = len(index)
    counts["index.pairs"] = sum(len(ids) for ids in index.values())
    counts["index.prefixCodesLeftOut"] = len(other_codes)
    no_target = [f"H{number}" for number in STRONGS_RANGE if f"H{number}" not in mapping]
    counts["strongs.noTarget"] = len(no_target)
    # Aramaic: numbers Open Scriptures' Strong's dictionary gives as Aramaic,
    # and the Aramaic appendix's entries.
    language_of = {entry.key: entry.language for entry in ours}
    aramaic_numbers = [n for n, lang in languages.items() if lang == "arc"]
    counts["aramaic.strongsNumbers"] = len(aramaic_numbers)
    counts["aramaic.strongsNumbers.mapped"] = sum(1 for n in aramaic_numbers if f"H{n}" in mapping)
    counts["aramaic.strongsNumbers.mappedToAramaicEntries"] = sum(
        1 for n in aramaic_numbers if any(language_of[k] == "aramaic" for k in mapping.get(f"H{n}", [])))
    reached = {key for targets in mapping.values() for key in targets}
    aramaic_entries = [entry.key for entry in ours if entry.language == "aramaic"]
    counts["aramaic.entries"] = len(aramaic_entries)
    counts["aramaic.entries.reached"] = sum(1 for key in aramaic_entries if key in reached)
    counts["hebrew.entries.reached"] = sum(1 for entry in ours if entry.language == "hebrew" and entry.key in reached)
    by_language = Counter(languages.get(int(key[1:]), "?") for key in no_target)
    for lang, number in by_language.items():
        counts[f"strongs.noTarget.{lang}"] = number
    return {
        "counts": dict(sorted(counts.items())),
        "conflicts": details["conflicts"],
        "sourceOnly": details["sourceOnly"],
        "openScripturesUnmatched": unmatched,
        "oursUnmatched": unmatched_ours,
        "indexPairsLost": details["indexPairsLost"],
        "indexPrefixCodesLeftOut": other_codes,
        "strongsWithoutTarget": no_target,
        "outsideH1-H8674": details["outsideH1-H8674"],
    }


def compare_with_current(mapping: Dict[str, List[str]], current: dict) -> dict:
    """The keys the current bundle's mapping has and this one lacks, and the
    other way: a diagnostic, printed and never written (that file's pairs
    came from elsewhere, and its targets are another digitisation's ids)."""
    old, new = set(current.get("mappings", {})), set(mapping)
    return {"inBoth": len(old & new), "onlyCurrent": sorted(old - new, key=lambda k: int(k[1:])),
            "onlyNew": sorted(new - old, key=lambda k: int(k[1:]))}


def mapping_document(mapping: Dict[str, List[str]], model: dict) -> dict:
    return {
        "meta": {
            "schemaVersion": "1.0",
            "id": "strongs_hebrew_to_bdb",
            "type": "lexicon-mapping",
            "name": "Strong's Hebrew to BDB Mapping",
            "description": (
                "Maps Strong's Hebrew numbers to Brown-Driver-Briggs entries. The pairs are the Open Scriptures "
                "Hebrew Bible project's Lexical Index (CC BY 4.0), carried to this BDB (BibleAquifer's CC0 "
                "edition) by finding each index entry's printed entry by page and headword; numbers the index "
                "has no matched entry for keep the Strong's numbers BibleAquifer's edition prints."
            ),
            "source": "strongs-hebrew",
            "target": "bdb",
            "sourceVersion": INDEX_VERSION,
        },
        "mappings": mapping,
    }


def convert(model: dict, open_scriptures: Path) -> Tuple[dict, dict]:
    counts: Counter = Counter()
    ours = model_entries(model)
    theirs = read_open_scriptures_bdb(open_scriptures / "BrownDriverBriggs.xml")
    mended = mend_pages(theirs)
    counts["openScriptures.pagesMended"] = len(mended)
    index, other_codes = read_index(open_scriptures / "LexicalIndex.xml")
    unknown = sorted({bdb_id for ids in index.values() for bdb_id in ids} - {entry.key for entry in theirs})
    if unknown:
        raise MappingError(f"the index names entries BrownDriverBriggs.xml lacks: {unknown[:5]}")
    groups = printed_entries(model)
    for entry in ours:
        entry.continuation = entry.key in groups and groups[entry.key][0] != entry.key
    matched = matched_entries(ours, theirs, counts)
    counts["ours.splitPrintedEntries"] = len({tuple(keys) for keys in groups.values()})
    mapping, details = build_mapping(ours, index, matched, counts, groups)
    keys = {entry.key for entry in ours}
    stray = [key for targets in mapping.values() for key in targets if key not in keys]
    if stray:
        raise MappingError(f"targets that are not entries: {stray[:5]}")
    if any(not re.fullmatch(r"H[1-9]\d*", key) for key in mapping):
        raise MappingError("a source key is not H and an unpadded number")
    languages = read_strongs_languages(open_scriptures / "HebrewStrong.xml")
    document = mapping_document(mapping, model)
    report_data = report(ours, theirs, index, other_codes, matched, mapping, details, languages, counts)
    report_data["openScripturesPagesMended"] = mended
    report_data["splitPrintedEntries"] = sorted({tuple(keys) for keys in groups.values()})
    return document, report_data


def write_output(document: dict, report_data: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    report_data = {"mappingSha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), **report_data}
    for name, content in ((MAPPING_FILE, text),
                          (REPORT_FILE, json.dumps(report_data, ensure_ascii=False, indent=1) + "\n")):
        target = output / name
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(target)


def load_model(path: Optional[Path], sources: Path) -> dict:
    if path is not None:
        return json.loads(path.read_text(encoding="utf-8"))
    manifest = source.fetcher.load_manifest(sources / "manifest.json")
    model, _report = source.build(source.read_pinned(sources, manifest), manifest)
    return model


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", type=Path, help="a source model file; by default the pinned sources are read")
    parser.add_argument("--sources", type=Path, default=source.SOURCE_ROOT)
    parser.add_argument("--open-scriptures", type=Path, default=OPEN_SCRIPTURES)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--compare-current", action="store_true",
                        help="print which keys differ from the current bundle's mapping (a diagnostic; not written)")
    args = parser.parse_args(argv)
    try:
        model = load_model(args.model, args.sources)
        document, report_data = convert(model, args.open_scriptures)
    except (MappingError, source.SourceModelError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    write_output(document, report_data, args.output)
    print(f"Wrote {args.output / MAPPING_FILE}")
    for key, value in report_data["counts"].items():
        print(f"  {key}: {value:,}")
    if args.compare_current and CURRENT_MAPPING.exists():
        comparison = compare_with_current(document["mappings"], json.loads(CURRENT_MAPPING.read_text(encoding="utf-8")))
        print(f"Compared with {CURRENT_MAPPING.name} (keys only): {comparison}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
