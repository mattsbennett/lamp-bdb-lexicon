#!/usr/bin/env python3
"""Printed text the CC0 BDB digitisation leaves out, transcribed from the
1906 print and put back (sources/bdb_aquifer/supplements.json).

Each gap names its entry and where it belongs: "before" and "after" are
the digital words either side, which together occur once in the entry's
corrected text (an empty "after" is the entry's end). A gap is open until
its record carries the transcription: "text", the printed lines as two
readers agreed them (the reading protocol in the plan), "join" (what
stands between the digital text and the supplement on each side: ""
nothing, " " a space, "¶" a new paragraph), "reads" (who read it, and how
the reads compared), "cites" (its witness, below) and its page and column.
One entry's gaps are listed in the order they stand in its text. Nothing
is taken from any other digital text.

The lines are as printed, with only this markup: <b>, <i>, <sup>, <sub>; ¶
at the start of a line that opens a paragraph; ¬ at the end of a line whose
last word runs on; one plain space between words. render() turns them into
the digital text's own conventions (measured on it), so a supplement reads
as the text round it. These are the shapes it renders:

- lines join with a space; a divided word (¬) with none; a line ending in
  an em dash with none ("etc.;—" / "1." → "etc.;—1."); a line ending in a
  hyphen between a letter and a small letter with none ("pre-" / "exilic"
  → "pre-exilic"); a line ending in an en dash, before a number, with none
  (a range: "Gn 1–" / "2³"); ¶ starts a paragraph;
- a superscript verse after a chapter becomes "c:v", a run of them
  "c:v, c:v" ("24¹⁵·¹⁹" → "24:15, 24:19"), and "v⁹" becomes "v:9"; each
  is a printRef span, which the converter reads as it reads Aquifer's
  citation tags (the book from the print, the chapter from context);
  successive citations of one book separated by a space alone are joined
  with ", " ("Gn 2² 16¹⁶" → "Gn 2:2, 16:16"); before a citation naming its
  book the print's space stays (the digital text has both); a chapter
  range "Gn 1–2³" is "1–2:3";
- a dash touching two single-verse citations is one range across chapters
  ("Gn 2⁴ᵇ—3²³" → "Gn 2:4b–3:23");
- a subscript count becomes ":140", joined to the word before it;
- other superscripts stay, as sup spans ("Buhl<sup>ZAW</sup>" → "BuhlZAW",
  "MI<sup>18</sup>");
- ψ is "Psalm"; the blackletter sigla 𝔊 𝔖 𝔗 𝔙 are LXX, SyrVer, Targum,
  Vulgate, and a run of them standing alone is parted by spaces ("(𝔊𝔙)" →
  "(LXX Vulgate)");
- the abbreviation stroke printed after a Hebrew word ("כ׳") is "´"
  before it ("´כ"), before a whole maqqef compound ("´עַד־כ"); a holam on
  a vav is U+05BA (וֺ);
- Hebrew runs (words joined by single spaces) are hebrew spans, Greek
  runs script spans ({"script": "greek"}); bold and italic are spans.

Near those shapes it stops rather than guess: a verse superscript not of
the VERSES grammar; a number left superscript anywhere but straight after
a word; any
other dash between two citations (spaced, or beside a run or a "v" verse); a line-end hyphen or en dash elsewhere; a
chapter range taking a verse for its first chapter or spanning a
paragraph; a run of sigla with ψ; double or other spaces.

The guard on everything else is each fill's witness, "cites": every Bible
citation of the passage as a blind reader listed it from the scan, in
printed order (book as printed or continued, chapter, verse, a range's end
chapter and verse; "unlinked" for one that stays text, with the
converter's reason, and a note why). The converter stops unless its
reading of the printRef citations inside each fill's own text is exactly
that fill's list, linked and placed as listed, and no printRef stands
outside a witnessed fill (bdb_aquifer_lexicon.check_supplement_citations):
a rendering slip that changes a citation, in any shape, cannot pass. The
list is read from the scan and never regenerated from the converter. The witness answers
for the links, not the wording: that the text is what the print says is
the two blind reads' work (reads), as for any line. It
resolves book abbreviations through the converter's own table; that table
is checked by the CC0 text, whose every tagged citation is compared with
Aquifer's verse ids (the pinned counts fail on a wrong mapping).

Accepted, as they stand (no committed fill reaches them; each fails safe
or is cosmetic):
- "Gn:2⁴" (a colon before the chapter, a digital-text shape, not the
  print's) is not a citation: it stays text; the witness count would
  show it in a real fill;
- tags around a line-end dash ("<i>–" / "</i>3²³") and a dash inside a
  superscript divided between lines stop the run; "ZAW–" / "Index" inside
  a note joins without a space (a note's text only);
- "Number 1–" / "¶2ⁿᵈ" stops the run (a refusal, loud);
- a combining mark after ψ splits a Greek span at the mark (a span's edge
  only);
- a number after a dash beside a citation ("Ez 40:4—5") is not part of
  its link and is not refused: it is BDB's own sense label as often
  ("Ex 7:19—1. trouble", 28 times in the digital text), so whether it is
  printed is the reads' to say, like any wording;
- a witness row without a verse (a chapter cited alone: "chap. 9",
  "ψ 42–83") is the reader's record only, not compared: the converter
  makes no citation of such text, so no link can follow from it.

apply() inserts each filled gap at its place in the source model after the
corrections ledger, moving spans, paragraph breaks and run-in Strong's
markers, and passes on each supplemented entry's witness (supplementCites);
it refuses a place inside any span, two supplements at one place, one
entry's gaps out of text order, a passage not found once, and markup it
does not know.
"""

import copy
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SUPPLEMENTS = REPOSITORY_ROOT / "sources/bdb_aquifer/supplements.json"

TAG = re.compile(r"<(/?)(b|i|sup|sub)>")
# Anything else shaped like a tag ("<br/>", "<sup >", "<I>"): refused. A bare
# "<" is BDB's own sign ("Kt (< Qr …)") and stays.
TAG_LIKE = re.compile(r"</?[A-Za-z][^<>]*>")       # a tag starts at once: "< Qr" is the sign
FORMATS = {"b": "bold", "i": "italic", "sup": "sup", "sub": "sub"}
SIGLA = {"ψ": "Psalm", "𝔊": "LXX", "𝔖": "SyrVer", "𝔗": "Targum", "𝔙": "Vulgate"}
JOINS = ("", " ", "¶")
VERSES = re.compile(r"\d+[a-d]?(?:[–-]\d+[a-d]?)?(?:[.·,]\s?\d+[a-d]?(?:[–-]\d+[a-d]?)?)*")


class SupplementError(ValueError):
    """A supplement that cannot be applied as written."""


def is_hebrew(char: str) -> bool:
    return "֑" <= char <= "״" or "יִ" <= char <= "ﭏ"


def is_greek(char: str) -> bool:
    return "Ͱ" <= char <= "Ͽ" or "ἀ" <= char <= "῿"


def read(path: Path = SUPPLEMENTS) -> Tuple[List[dict], str]:
    """The gaps, checked, and the SHA-256 of the bytes they were read from."""
    data = path.read_bytes()
    document = json.loads(data.decode("utf-8"))
    gaps = document.get("gaps") if isinstance(document, dict) else None
    if not isinstance(gaps, list) or not all(isinstance(gap, dict) for gap in gaps):
        raise SupplementError("the supplements' gaps must be a list of records")
    ids = set()
    for gap in gaps:
        where = gap.get("id")
        if not all(isinstance(gap.get(name), str) for name in ("id", "entry", "before", "after")):
            raise SupplementError(f"gap {where}: id, entry, before and after must be text")
        if where in ids:
            raise SupplementError(f"gap {where} twice")
        ids.add(where)
        if "text" not in gap and any(name in gap for name in ("join", "reads", "cites")):
            raise SupplementError(f"gap {where}: a fill's join, reads or cites without its text")
        if "text" in gap:
            if not (isinstance(gap["text"], list) and gap["text"]
                    and all(isinstance(line, str) and TAG.sub("", line).strip(" ¶¬") for line in gap["text"])):
                raise SupplementError(f"gap {where}: text must be the printed lines, none empty")
            join = gap.get("join")
            if not (isinstance(join, dict) and set(join) == {"before", "after"} and all(join[side] in JOINS for side in join)):
                raise SupplementError(f"gap {where}: join must say before and after ({JOINS})")
            if gap["text"][0].strip().startswith("¶") != (join["before"] == "¶"):
                raise SupplementError(f"gap {where}: its first line and join before disagree on a paragraph")
            reads = gap.get("reads")
            if not (isinstance(reads, dict) and all(isinstance(reads.get(name), str) and reads[name].strip()
                                                    for name in ("A", "B", "compared"))):
                raise SupplementError(f"gap {where}: a filled gap records its two reads and how they compared")
            check_cites(gap)
    return gaps, hashlib.sha256(data).hexdigest()


CITE_FIELDS = {"book", "chapter", "verse", "chapterEnd", "verseEnd", "printed"}
UNLINKED = ("no-such-verse", "chapter-only")


def check_cites(gap: dict) -> None:
    """A filled gap's "cites": every Bible citation of the passage as a blind
    reader listed it from the scan (book as printed or continued, chapter,
    verse, and a range's end), in printed order; where the print names no
    book and the reader's guess is not the context's, book is null and
    contextBook the book the print's context gives. It is the fill's witness:
    the converter must read the fill's citations exactly so (see
    bdb_aquifer_lexicon.check_supplement_citations). "unlinked" marks one
    that stays text, with the converter's reason; "note" says why."""
    where, rows = gap["id"], gap.get("cites")
    if not isinstance(rows, list):
        raise SupplementError(f"gap {where}: a filled gap lists its citations as a reader read them (cites)")
    for number, row in enumerate(rows, 1):
        def bad(why):
            raise SupplementError(f"gap {where}: citation {number}: {why}")
        if not isinstance(row, dict) or not CITE_FIELDS <= set(row) or set(row) - CITE_FIELDS - {"unlinked", "note", "contextBook"}:
            bad(f"fields must be {sorted(CITE_FIELDS)} (and unlinked, note, contextBook)")
        whole = lambda value: isinstance(value, int) and not isinstance(value, bool) and value > 0
        if not (whole(row["chapter"]) and isinstance(row["printed"], str) and row["printed"].strip()):
            bad("a chapter and the printed form")
        if not all(row[name] is None or whole(row[name]) for name in ("verse", "chapterEnd", "verseEnd")):
            bad("verse, chapterEnd and verseEnd are numbers or null")
        if not (row["book"] is None or (isinstance(row["book"], str) and row["book"].strip())):
            bad("book is the printed abbreviation or null")
        unlinked = row.get("unlinked")
        if unlinked is not None and unlinked not in UNLINKED:
            bad(f"unlinked must be one of {UNLINKED}")
        if (row["verse"] is None) != (unlinked == "chapter-only"):
            bad("a citation without a verse, and only that, is chapter-only")
        if row["book"] is None and unlinked is None:
            bad("a citation without a book stays text (unlinked)")
        context = row.get("contextBook")
        if (row["book"] is None) != (isinstance(context, str) and bool(context.strip())) or (row["book"] is not None and "contextBook" in row):
            bad("a citation whose print names no book names the book its context gives (contextBook), and only it")
        if unlinked is not None and not (isinstance(row.get("note"), str) and row["note"].strip()):
            bad("an unlinked citation says why (note)")
        if row["chapterEnd"] is not None and row["verseEnd"] is None and unlinked != "chapter-only":
            bad("a range's end chapter comes with its end verse")


def text_digest(gap: dict) -> str:
    """What a confirmation of the entry's outline names for this gap: the
    transcription, where it goes and how it joins (any change to them calls
    for a new read)."""
    placed = {name: gap[name] for name in ("before", "after", "join", "text")}
    return hashlib.sha256(json.dumps(placed, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def load(path: Path = SUPPLEMENTS) -> List[dict]:
    return read(path)[0]


class Chars:
    """Text as characters, each with its formats; paragraph starts kept."""

    def __init__(self):
        self.chars: List[str] = []
        self.formats: List[frozenset] = []
        self.refs: List[bool] = []
        self.paragraphs: List[int] = []

    def add(self, text: str, formats: frozenset, ref: bool = False):
        for char in text:
            self.chars.append(char)
            self.formats.append(formats)
            self.refs.append(ref)

    def text(self) -> str:
        return "".join(self.chars)

    def replace(self, start: int, end: int, new: str, formats: frozenset, ref: bool = False):
        self.chars[start:end] = list(new)
        self.formats[start:end] = [formats] * len(new)
        self.refs[start:end] = [ref] * len(new)
        delta = len(new) - (end - start)
        self.paragraphs = [p if p <= start else p + delta for p in self.paragraphs]


def parse(lines: List[str]) -> Chars:
    """The lines joined, with their markup read off. A superscript run on
    from one line to the next ("5<sup>13.</sup>" / "<sup>14</sup>") is one."""
    merged: List[str] = []
    for line in lines:
        if merged and merged[-1].rstrip().endswith("</sup>") and line.lstrip().startswith("<sup>"):
            head = merged[-1].rstrip()[:-len("</sup>")]
            merged[-1] = head + ("" if head.endswith(("–", "-")) else " ") + line.lstrip()[len("<sup>"):]
        else:
            merged.append(line)
    lines = merged
    out = Chars()
    open_formats: List[str] = []
    for number, raw in enumerate(lines):
        line = raw.strip()
        if re.search(r"[^\S ]| {2}", line):
            # One plain space between words: every spacing rule reads so.
            raise SupplementError(f"line {number + 1}: a double space or a space other than U+0020 in {raw!r}")
        paragraph = line.startswith("¶")
        if paragraph:
            line = line[1:].lstrip()
        runs_on = line.endswith("¬")
        if runs_on:
            line = line[:-1]
        if number:
            previous = lines[number - 1].strip()
            previous_runs_on = previous.endswith("¬")
            # A line ending in a dash or a hyphen of the word ("etc.;—",
            # "pre-") runs on to the next as the digital text has it
            # (";—1.", "pre-exilic"), with no space. An en dash there is a
            # range ("Gn 1–" / "2³"): before anything but a number it is a
            # shape not known, and stops.
            ending = re.search(r"([—–‐-])(?:</?(?:b|i|sup|sub)>)*$", previous)
            previous_closes_up = ending is not None
            if ending and ending.group(1) == "–" and not re.match(r"(?:<(?:b|i|sup|sub)>)*\d", line):
                raise SupplementError(f"line {number + 1}: an en dash ends the line before {line[:12]!r}")
            if ending and ending.group(1) in "‐-" and not (
                    previous[:ending.start()][-1:].isalpha()
                    and re.match(r"(?:</?(?:b|i|sup|sub)>)*[^\W\d_]", line)
                    and re.sub(r"^(?:</?(?:b|i|sup|sub)>)*", "", line)[:1].islower()):
                # A hyphen of the word: a letter before it, a small letter after.
                raise SupplementError(f"line {number + 1}: a hyphen ends the line, not inside a word: …{previous[-12:]!r}")
            if paragraph:
                if previous_runs_on:
                    raise SupplementError(f"line {number + 1}: a paragraph starts inside a divided word")
                out.add(" ", frozenset())
                out.paragraphs.append(len(out.chars))
            elif not (previous_runs_on or previous_closes_up):
                out.add(" ", frozenset())
        elif paragraph:
            out.paragraphs.append(0)
        at = 0
        for match in TAG.finditer(line):
            piece = line[at:match.start()]
            if TAG_LIKE.search(piece) or "¶" in piece or "¬" in piece:
                raise SupplementError(f"line {number + 1}: markup out of place in {raw!r}")
            out.add(piece, frozenset(open_formats))
            closing, name = match.group(1) == "/", match.group(2)
            if closing:
                if not open_formats or open_formats[-1] != name:
                    raise SupplementError(f"line {number + 1}: </{name}> closes nothing open")
                open_formats.pop()
            else:
                if name in open_formats:
                    raise SupplementError(f"line {number + 1}: <{name}> inside <{name}>")
                open_formats.append(name)
            at = match.end()
        rest = line[at:]
        if TAG_LIKE.search(rest) or "¶" in rest or "¬" in rest:
            raise SupplementError(f"line {number + 1}: markup out of place in {raw!r}")
        out.add(rest, frozenset(open_formats))
    if open_formats:
        raise SupplementError(f"<{open_formats[-1]}> never closed")
    return out


def runs(chars: Chars, name: str) -> List[Tuple[int, int]]:
    """Maximal runs of characters carrying a format."""
    found, start = [], None
    for index, formats in enumerate(chars.formats + [frozenset()]):
        if name in formats and start is None:
            start = index
        elif name not in formats and start is not None:
            found.append((start, index))
            start = None
    return found


def house_style(chars: Chars) -> Chars:
    """The digital text's conventions (see the module's notes)."""
    # Superscript verses: "18<sup>33</sup>", "6<sup>9.14</sup>", "v<sup>9</sup>".
    for start, end in reversed(runs(chars, "sup")):
        verses = "".join(chars.chars[start:end])
        before = chars.text()[:start]
        # The chapter, with the first of a printed range ("Gn 1–2³": 1–2:3).
        chapter = re.search(r"(?<![\w.:])((?:\d+ ?[–-] ?)?)(\d+)$", before)
        if chapter and any("sup" in chars.formats[i] for i in range(chapter.start(1), chapter.end(1))):
            # Not a range's first chapter but a verse before it ("2⁴–" / "3²³").
            chapter = re.search(r"(?<![\w.:])()(\d+)$", before)
        if chapter and any(chapter.start(1) < offset <= chapter.start(2) for offset in chars.paragraphs):
            raise SupplementError(f"a chapter range across a paragraph: …{before[-12:]}<sup>{verses}</sup>")
        verse_mark = re.search(r"(?<![\w])v$", before)
        if not (verses[:1].isdigit() and (chapter or verse_mark)):
            continue                                 # a superscript note ("ZAW", "i. 545"): it stays one
        if not VERSES.fullmatch(verses):
            # A verse superscript of a shape the grammar does not know: stop,
            # never guess (a shape joins VERSES when a real gap prints it).
            raise SupplementError(f"a verse superscript of an unknown shape: …{before[-12:]}<sup>{verses}</sup>")
        items = [item.strip() for item in re.split(r"[.·,]", verses) if item.strip()]
        formats = chars.formats[start - 1] - {"sup"} if start else frozenset()
        if chapter:
            first = chapter.start(1)
            pieces = [f"{chapter.group(1) if number == 0 else ''}{chapter.group(2)}:{item}"
                      for number, item in enumerate(items)]
        elif verse_mark:
            first = verse_mark.start()
            if any(re.search(r"[cd](?=\s?[–-])", item) for item in items):
                raise SupplementError(f"a verse superscript of an unknown shape: …{before[-12:]}<sup>{verses}</sup>")
            pieces = [f"v:{item}" for item in items]
            # A verse's c or d (a part the citation reader does not take after
            # "v:") stays text, out of the citation.
        else:
            continue
        # Rebuild "c:v, c:v" with each citation a printRef.
        chars.replace(first, end, "", formats)
        at = first
        for number, piece in enumerate(pieces):
            if number:
                chars.chars[at:at] = list(", ")
                chars.formats[at:at] = [formats] * 2
                chars.refs[at:at] = [False] * 2
                chars.paragraphs = [p if p <= at else p + 2 for p in chars.paragraphs]
                at += 2
            chars.chars[at:at] = list(piece)
            chars.formats[at:at] = [formats] * len(piece)
            cited = len(piece) - (1 if piece.startswith("v:") and piece[-1] in "cd" else 0)
            chars.refs[at:at] = [True] * cited + [False] * (len(piece) - cited)
            chars.paragraphs = [p if p <= at else p + len(piece) for p in chars.paragraphs]
            at += len(piece)
    # Successive citations parted by a space alone are joined with ", ".
    text = chars.text()
    for match in reversed(list(re.finditer(r"(?<=\d) (?=\d+:\d)", text))):
        left, right = match.start() - 1, match.end()
        if chars.refs[left] and chars.refs[right]:
            chars.replace(match.start(), match.end(), ", ", chars.formats[match.start()])
    # A range across chapters, a dash between two citations ("2⁴ᵇ—3²³"), is
    # one citation as the digital text sets it: "2:4b–3:23".
    text = chars.text()
    for match in re.finditer(r"(?<=[\da-d])(?: [–—-]|[–—-] | [–—-] )(?=\d+:\d)", text):
        dash = match.start() + match.group(0).index(match.group(0).strip())
        if chars.refs[match.start() - 1] and chars.refs[match.end()] and not chars.refs[dash]:
            raise SupplementError(f"a spaced dash between two citations: {text[match.start() - 6:match.end() + 5]!r}")
    for match in reversed(list(re.finditer(r"(?<=[\da-d])[–—-](?=\d+:\d)", text))):
        left, right = match.start() - 1, match.end()
        if chars.refs[left] and chars.refs[right] and not chars.refs[match.start()]:
            first = left
            while first and chars.refs[first - 1]:
                first -= 1
            last = right
            while last < len(chars.refs) and chars.refs[last]:
                last += 1
            if not (re.fullmatch(r"\d+:\d+[a-d]?", text[first:left + 1]) and re.fullmatch(r"\d+:\d+[a-d]?", text[right:last])):
                raise SupplementError(f"a dash between two citations that are not single verses: {text[first:last]!r}")
            chars.replace(match.start(), match.end(), "–", chars.formats[match.start()], ref=True)
    # A superscript with a number in it is a note's only after its word:
    # a number straight after it ("MI¹⁸", "D²"), a note's words after it or
    # across the space of a line's end ("Kö^iii. 571", "Ges^§ 45 d",
    # "We" / "^JD Th xxi, 540"); anywhere else ("1²¹—²²", "4⁵·⁶ ²⁷",
    # "18c—¹⁹", "–^[22]") it is a verse in a place the grammar does not
    # know: stop.
    text = chars.text()
    def a_notes(start):
        if text[start].isdigit():
            return start > 0 and text[start - 1].isalpha()
        word = start - 1 if start and text[start - 1] != " " else start - 2
        return (text[start].isalpha() or text[start] == "§") and word >= 0 and text[word].isalpha()
    for start, end in runs(chars, "sup"):
        if any(char.isdigit() for char in text[start:end]) and not a_notes(start):
            raise SupplementError(f"a number superscript not after a word: {text[max(0, start - 8):end]!r}")
    # Subscript counts: ":140", joined to the word before.
    for start, end in reversed(runs(chars, "sub")):
        count = "".join(chars.chars[start:end])
        if not count.isdigit():
            raise SupplementError(f"a subscript that is not a count: {count!r}")
        chars.replace(start, end, ":" + count, chars.formats[start] - {"sub"})
    # Sigla, standing alone (ψ inside a Greek word is the letter). A run of
    # blackletter sigla ("𝔊𝔙") stands alone if the run does, and its sigla
    # are parted by a space as the digital text has them ("LXX Vulgate"). A
    # run with ψ ("ψψ", which the citation reader would take for a book)
    # is a shape not known, and stops.
    index = len(chars.chars)
    while index:
        end = index
        while index and chars.chars[index - 1] in SIGLA:
            index -= 1
        if index == end:
            index -= 1
            continue
        neighbours = chars.chars[index - 1:index] + chars.chars[end:end + 1]
        if any(is_greek(char) or char.isalpha() or unicodedata.category(char).startswith("M") for char in neighbours):
            continue
        if end - index > 1 and "ψ" in chars.chars[index:end]:
            raise SupplementError(f"a run of sigla with ψ: {''.join(chars.chars[index:end])!r}")
        for at in reversed(range(index, end)):
            if at + 1 < end:                         # the space between two: only what both share
                chars.replace(at + 1, at + 1, " ", chars.formats[at] & chars.formats[at + 1])
            chars.replace(at, at + 1, SIGLA[chars.chars[at]], chars.formats[at])
    # The abbreviation stroke: "כ׳" → "´כ".
    for index in reversed(range(len(chars.chars))):
        if chars.chars[index] == "׳" and index and is_hebrew(chars.chars[index - 1]):
            word = index
            while word and is_hebrew(chars.chars[word - 1]):     # a maqqef compound is one word
                word -= 1
            formats = chars.formats[word]
            chars.replace(index, index + 1, "", chars.formats[index])
            chars.replace(word, word, "´", formats)
    # A holam on a vav.
    for index in range(1, len(chars.chars)):
        if chars.chars[index] == "\u05b9" and chars.chars[index - 1] == "\u05d5":
            chars.chars[index] = "\u05ba"
    return chars


def script_runs(text: str, test, paragraphs=()) -> List[Tuple[int, int]]:
    """Runs of a script's characters, words joined by single spaces, never
    across the start of a paragraph."""
    found, index = [], 0
    starts = set(paragraphs)
    while index < len(text):
        if test(text[index]) and text[index] != "׳":
            start = index
            while index < len(text) and (test(text[index]) or (
                    text[index] == " " and index + 1 < len(text) and test(text[index + 1]) and test(text[index - 1])
                    and index + 1 not in starts)):
                index += 1
            found.append((start, index))
        else:
            index += 1
    return found


def render(lines: List[str]) -> Tuple[str, List[list], List[int]]:
    """The printed lines as the digital text has its own: text, spans and
    the offsets where paragraphs start."""
    chars = house_style(parse(lines))
    text = chars.text()
    spans: List[list] = []
    for name in ("bold", "italic", "sup"):
        key = [k for k, v in FORMATS.items() if v == name][0]
        spans += [[start, end, name] for start, end in runs(chars, key)]
    refs, start = [], None
    for index, flag in enumerate(chars.refs + [False]):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            refs.append((start, index))
            start = None
    spans += [[a, b, "printRef"] for a, b in refs]
    spans += [[a, b, "hebrew"] for a, b in script_runs(text, is_hebrew, chars.paragraphs)]
    spans += [[a, b, "script", {"script": "greek"}] for a, b in script_runs(text, is_greek, chars.paragraphs)]
    if any(text[a:b] != text[a:b].strip() for a, b, *_ in spans):
        raise SupplementError("a span with space at its edge")
    return text, sorted(spans, key=lambda span: (span[0], span[1])), chars.paragraphs


def apply_entry(entry: dict, gaps: List[dict]) -> List[dict]:
    """Insert the entry's filled gaps, in place; returns what was applied."""
    key, text = entry["key"], entry["text"]
    places = []
    for gap in gaps:
        passage = gap["before"] + gap["after"]
        hits, found = [], text.find(passage) if passage else -1
        while found != -1:
            hits.append(found)
            found = text.find(passage, found + 1)        # overlapping occurrences count
        if len(hits) != 1:
            raise SupplementError(f"{gap['id']}: its place occurs {len(hits)} times in {key}")
        at = hits[0] + len(gap["before"])
        # Where spaces part the words either side, whichever anchor holds
        # them: a fill joined to the word before goes before them, any other
        # after them. One join, one layout.
        start, end = at, at
        while start and text[start - 1] == " ":
            start -= 1
        while end < len(text) and text[end] == " ":
            end += 1
        at = start if gap["join"]["before"] == "" else end
        if gap["after"] == "" and at != len(text):
            raise SupplementError(f"{gap['id']}: an empty after is the entry's end, but text follows")
        places.append((at, gap))
    if [at for at, _ in places] != sorted(at for at, _ in places):
        # The record order is the text order: an entry's citations are its
        # gaps' cites in file order.
        raise SupplementError(f"{key}: its gaps are not listed in the order they stand in the text")
    for (at, gap), (later, other) in zip(places, places[1:]):
        if at == later:
            raise SupplementError(f"{gap['id']} and {other['id']} at one place")
    applied = []
    for at, gap in reversed(places):
        for span in entry["spans"]:
            if span[0] < at < span[1]:
                raise SupplementError(f"{gap['id']}: its place is inside a {span[2]} span")
        body, spans, paragraphs = render(gap["text"])
        # A join is exactly one space (or a paragraph after one), whatever
        # space the digital text already has there.
        text = entry["text"]
        lead = " " if gap["join"]["before"] != "" and not text[:at].endswith(" ") else ""
        tail = " " if gap["join"]["after"] != "" and not text[at:].startswith(" ") else ""
        if gap["join"]["after"] != "" and not text[at:].strip():
            raise SupplementError(f"{gap['id']}: a join after it, but nothing follows")
        inserted = lead + body + tail
        shift = len(inserted)
        moved = []
        for span in entry["spans"]:
            new = list(span)
            new[0] = span[0] if span[0] < at else span[0] + shift
            new[1] = span[1] if span[1] <= at else span[1] + shift
            moved.append(new)
        base = at + len(lead)
        moved += [[span[0] + base, span[1] + base] + span[2:] for span in spans]
        # A paragraph starting where the supplement goes: the supplement starts
        # it only if it begins a paragraph itself; else the paragraph moves on.
        breaks = [offset if offset < at or (offset == at and gap["join"]["before"] == "¶") else offset + shift
                  for offset in entry["breaks"]]
        if gap["join"]["before"] == "¶":
            breaks.append(base)
        breaks += [base + offset for offset in paragraphs if offset]
        new_text = text[:at] + inserted + text[at:]
        if gap["join"]["after"] == "¶":
            following = base + len(body)            # the following text's first character
            while new_text[following] == " ":
                following += 1
            breaks.append(following)
        for run in entry.get("strongsRunIn", []):
            if run["at"] >= at:                      # it marks the text that follows
                run["at"] += shift
        entry["text"] = new_text
        entry["spans"] = sorted(moved, key=lambda span: (span[0], span[1]))
        entry["breaks"] = sorted(set(breaks))
        for offset in entry["breaks"]:
            if entry["text"][offset - 1:offset] != " ":
                raise SupplementError(f"{gap['id']}: a paragraph with no space before it at {offset}")
        applied.append({"id": gap["id"], "entry": key, "at": at, "length": shift,
                        "body": (len(lead), len(body))})
    applied.reverse()
    # Where each fill's own text stands in the finished entry: earlier
    # fills (in text order) push it on.
    pushed = 0
    for item in applied:
        lead, length = item.pop("body")
        item["start"] = item["at"] + pushed + lead
        item["end"] = item["start"] + length
        pushed += item["length"]
    return applied


def prepared(model: dict, ledger_items: Optional[List[dict]], gaps: Optional[List[dict]]) -> dict:
    """The model as everything after it reads it: the corrections ledger
    applied, then the printed text the digitisation leaves out put back.
    The converter and the outline audit both prepare it so."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bdb_aquifer_corrections as corrections
    if ledger_items is not None:
        model = corrections.apply(model, ledger_items)[0]
    if gaps is not None:
        model = apply(model, gaps)[0]
    return model


def apply(model: dict, gaps: Optional[List[dict]] = None) -> Tuple[dict, List[dict]]:
    """A copy of the (corrected) source model with the filled gaps put in."""
    gaps = load() if gaps is None else gaps
    filled: Dict[str, List[dict]] = {}
    for gap in gaps:
        if "text" in gap:
            filled.setdefault(gap["entry"], []).append(gap)
    result = copy.deepcopy(model)
    entries = {entry["key"]: entry for entry in result["entries"]}
    missing = sorted(set(filled) - set(entries))
    if missing:
        raise SupplementError(f"supplements for entries the model does not have: {missing[:5]}")
    applied = []
    unfilled = dict(result.get("unfilledEntries", {}))
    for key in filled:
        # The entry as the digital text has it: its own citations must read
        # the same once the fills are in (bdb_aquifer_lexicon).
        unfilled[key] = copy.deepcopy(entries[key])
    witnesses: Dict[str, List[dict]] = dict(result.get("supplementCites", {}))
    twice = sorted(set(filled) & set(witnesses))
    if twice:
        raise SupplementError(f"entries supplemented already: {twice[:5]}")
    for key in sorted(filled, key=lambda key: int(key.split("-")[1])):
        placed = apply_entry(entries[key], filled[key])
        applied += placed
        # Each fill's citations as its reader listed them, and where its text
        # stands: what the converter's reading there must equal.
        witnesses[key] = [{"gap": gap["id"], "start": item["start"], "end": item["end"], "cites": gap["cites"]}
                          for gap, item in zip(filled[key], placed)]
    if filled:
        result["supplementCites"] = witnesses
        result["unfilledEntries"] = unfilled
    return result, applied
