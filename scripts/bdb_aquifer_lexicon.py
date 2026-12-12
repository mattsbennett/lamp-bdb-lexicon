#!/usr/bin/env python3
"""Convert the BDB source model into a lexicon 3.0 (item 3 of the rebuild).

Reads the pinned sources through scripts/bdb_aquifer_source.py (or a model
file written by it) and writes outputs/bdb_aquifer/bdb_lexicon.json and
outputs/bdb_aquifer/lexicon_report.json. Nothing is bundled from here.

Each entry has one top-level sense, id "1", holding the entry's whole text,
and after it one unlabelled top-level sense per addendum ("addendum-1", ...),
its text as printed, label included; what an addendum says is not applied.
This is the flat lexicon: scripts/bdb_aquifer_nested.py replaces the first
sense of the entries the reading gate passes with their printed outline.

- **Text** is the model's, with the corrections ledger applied (scripts/
  bdb_aquifer_corrections.py: places read against the 1906 print): the "[Str N]" markers are already off, "Psalm"
  stays as the source prints it, and each further printed paragraph starts a
  line (the space before it becomes "\\n", so offsets stay the model's).
  Bold and italic become `emphasis`, Hebrew (Aramaic too) `hebrew`, Greek
  `greek`. Syriac, Arabic, Ethiopic, Samaritan and Persian spans have no
  annotation type and stay plain text; they are counted. Superscripts and the
  digitiser's two marks keep their text and lose their span.
- **No page annotations**: raw.html marks a page only where an entry starts
  (all 11,774 of its page marks), never inside one, so there is no position
  to mark. The entry's page stays in the source model for scan links.
- **Scripture**: the printed chapter and verse are the authority, read in the
  Hebrew numbering and converted to Lamp's with core's `versify` (org to
  eng), as scripts/bdb_to_lexicon_schema.py does. The book is the printed
  abbreviation: in the citation, just before it ("Ez 6:3", where Aquifer
  tags only "6:3", and the annotation then covers both; "v:28" and "Ob
  v:10" likewise), named between two citations ("in ψ: … 22:20", "Ec.
  uses … 2:3"), or else the last one cited in that text, as BDB writes; a
  citation in brackets does not carry its book past the bracket, and a book
  off the list ("2 Macc 9:3") is carried as unknown. A bare number is a
  verse only after a chapter and verse, and not alone in brackets ("(13)"
  numbers a list). A range end Aquifer left outside its tag ("Nu 5:18–27")
  is read. Abbreviations are read from a closed table: BDB's printed list,
  forms only the digitised text uses that the list gives no other meaning,
  and four the list gives a meaning that takes no chapter and verse ("Jer"
  is Jerome), read as the book only in a citation. A form that names two
  books ("Jn" is Jonah, Judges and John in this text) is not read. A
  citation that cannot be read, or names no verse the Hebrew numbering has,
  stays text and is listed. Aquifer's data-start-ref is compared, never
  used: every citation is classed equal, equal after conversion to Lamp's
  numbering, book differs, or verse differs. Aquifer's text-only references
  (looseRef) link only where their own text gives a chapter and verse.
- **Entry links**: "v." or "sub" before a Hebrew word (with "v. sub", "v.
  BH", a homograph numeral and pages where printed) link to the entry that
  word heads (see find_entry). A word that finds no single entry stays text
  and is listed. Aquifer's resource-ref targets are compared with ours,
  agree or disagree, and never used.
- **Abbreviations**: `abbrev` annotations from BDB's printed list
  (sources/bdb_aquifer/abbreviations.json, our transcription of pp.
  xiii-xix; another list with --abbreviations), expanding only what it
  prints, each with its item's whole printed expansion. A joined "n.m." is
  its parts where each part is printed; "JE" its sources. Never inside a
  citation (its printed book included, read or not), Hebrew or another
  script, a sense label (none yet), or where the token is plainly a word
  (see Abbreviations.annotate). The signs (†, ‖, √, [ ] …) are only counted.
- **No Strong's numbers**: they are rebuilt separately.

The conversion stops on a span kind it does not know, an annotation whose
text is not its slice, a scripture annotation without sv, or a link to a key
that is not there. --validate then runs core's `lamp-module inspect`, which
must print no warning or error, and builds the module with core to check that
search_text() gives what core's compiler writes.

Usage:
    python3 scripts/bdb_aquifer_lexicon.py [--model outputs/bdb_aquifer/source_model.json] [--validate]
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bdb_aquifer_corrections as corrections  # noqa: E402
import bdb_aquifer_gloss as gloss_reads  # noqa: E402
import bdb_aquifer_head as head_mark  # noqa: E402
import bdb_aquifer_supplements as supplements  # noqa: E402
import bdb_aquifer_source as source  # noqa: E402

OUTPUT = REPOSITORY_ROOT / "outputs/bdb_aquifer"
LEXICON_FILE = "bdb_lexicon.json"
REPORT_FILE = "lexicon_report.json"

META = {
    "schemaVersion": "3.0",
    "id": "bdb",
    "type": "dictionary",
    "name": "Brown-Driver-Briggs Hebrew and English Lexicon",
    "description": ("The Brown-Driver-Briggs Hebrew and English Lexicon (1906), from BibleAquifer's CC0 "
                    "digitisation, with entry numbers and pages from the University of Toronto digitisation."),
    "author": "Francis Brown, S. R. Driver, Charles A. Briggs",
    "year": 1906,
    "keyType": "bdb",
    "language": "hebrew",
}

SEARCH_TEXT_BOUNDARY = " • "


class ConversionError(ValueError):
    pass


# ---------------------------------------------------------------- books

# BDB's printed list of abbreviations (pp. xiii-xix): its forms for the books.
# "ψ" is printed for the Psalms; the digitisation writes it "Psalm".
PRINTED_BOOKS = {
    "Gn": 1, "Ex": 2, "Lv": 3, "Nu": 4, "Dt": 5, "Jos": 6, "Ju": 7, "Ru": 8, "1 S": 9, "2 S": 10,
    "1 K": 11, "2 K": 12, "1 Ch": 13, "2 Ch": 14, "Ezr": 15, "Ne": 16, "Est": 17, "Jb": 18, "ψ": 19,
    "Ps": 19, "Pr": 20, "Ec": 21, "Ct": 22, "Is": 23, "Je": 24, "La": 25, "Ez": 26, "Dn": 27, "Dan": 27,
    "Ho": 28, "Jo": 29, "Am": 30, "Ob": 31, "Jon": 32, "Mi": 33, "Na": 34, "Hb": 35, "Zp": 36, "Hg": 37,
    "Zc": 38, "Mal": 39,
}
# Forms only the digitised text uses, each naming one book and given no other
# meaning by the printed list. The New Testament is not in that list at all.
TEXT_BOOKS = {
    "Psalm": 19, "Psalms": 19, "Genesis": 1, "Gen": 1, "Lev": 3, "Joshua": 6, "Ruth": 8, "1 Sa": 9,
    "1 Ki": 11, "Ezra": 15, "Neh": 16, "Job": 18, "Isa": 23, "Lam": 25, "Hosea": 28, "Hos": 28,
    "Joel": 29, "Jl": 29, "Ezek": 26, "Mic": 33, "Nah": 34, "Hab": 35, "Hag": 37, "Zech": 38, "Ml": 39,
    "Mt": 40, "Mat": 40, "Matt": 40, "Mk": 41, "Lk": 42, "Luke": 42, "John": 43, "Acts": 44, "Rom": 45,
    "1 Cor": 46, "Eph": 49, "Phil": 50, "Tit": 56, "Ja": 59, "Jas": 59, "1 Pet": 60, "Rev": 66,
}
# Forms the printed list gives another meaning that takes no chapter and
# verse (Jer is Jerome or Jerusalem, Lu Luther, Gal. Galilee, Heb. Hebrew):
# followed by a chapter and verse, as here they always are, only the book is
# meant. Read only in a citation.
CITATION_BOOKS = {"Jer": 24, "Lu": 42, "Gal": 48, "Heb": 58}
BOOKS = {**PRINTED_BOOKS, **TEXT_BOOKS, **CITATION_BOOKS}
# Forms not read, and why.
AMBIGUOUS_BOOKS = {
    "Jn": "Jonah, Judges and John in this text; not in the printed list",
    "Jud": "Judges or Judith; the printed list has Jud. for Judaea",
    "Jd": "Judges or Jude; not in the printed list",
    "Es": "Esther or Esdras; not in the printed list",
    "De": "the printed list has De for Franz Delitzsch, whose commentaries are cited by passage",
    "Hebr": "Hebrews or Hebraeus (Bar Hebraeus)",
    "Kgs": "Kings, without saying which",
}
# Books outside BDB's list, read so the context book is not carried past them.
OTHER_BOOKS = {"Macc", "Makk", "Mac", "Sir", "Ecclus", "Tob", "Tobit", "Judith", "Wisd", "Wis", "Bar", "Esdr", "Enoch",
               "Pet", "Cor", "Thess", "Tim", "Jn",
               # Tractates of the Mishnah and Talmud ("Aboth 2:1", "NH Yoma 5:1", "Ab 1:8").
               "Aboth", "Ab", "Ohaloth", "Sanh", "Sota", "Yoma"}
# A capitalised two-letter form BDB's list has not got, printed just before a
# citation ("cf. Js 7:7", "Ze 3:8"): a book printed in a form we do
# not read, so the citation is not the context's book either. Not these
# words, which run into a citation as prose ("—On 20:16", "Cf. 29:13"), nor
# the readings of the context's verse ("Kt 40:9", "Qr 4:15", "MT v:19").
UNREAD_BOOK_FORM = re.compile(r"[A-Z][a-z]|[A-Z]{2}")
PROSE_BEFORE_CITATION = {"On", "As", "In", "Of", "At", "An", "By", "Or", "So", "To", "If", "It", "No", "Cf",
                         "Kt", "Qr", "MT"}
SINGLE_CHAPTER = {31}
UNKNOWN_BOOK = 0

BOOK_FORM = r"(?:(?P<num>[123])\s?|(?P<roman>I{1,3})\s)?(?P<name>[A-Za-zψ]+)(?P<dot>\.)?"
BOOK_IN_CITATION = re.compile(BOOK_FORM + r"\s?(?=[\d\[])")
BOOK_BEFORE = re.compile(BOOK_FORM + r"(?P<sep>[ :]?)")
BOUNDARY_BEFORE_BOOK = set(" \n([;,:‖=+†—‘“'\"")
# A book named, without a citation, between two citations ("and in ψ: …
# 22:20"): the citations after it are that book's. Only BDB's own forms, set
# off by a colon, semicolon, comma or bracket: before a space "Is", "Am" and
# "1 S." are as often a word or "1st singular"; and not a count's book
# ("+ 6 t. Pr;"). A book's count with "incl." after it ("Ez 14 t.—incl.
# 38:8") names the book of the citations it includes.
BOOK_MENTION = re.compile(r"(?:(?<=[\s(\[;,=])|^)" + BOOK_FORM
                          + r"(?P<after>(?=[:;,)])|(?<=\.)(?=\s[a-z])|(?=\s\()|(?=\s[\u05d0-\u05ea])|(?=\s=\s)|(?P<count>(?=\s\d+\s?t\.\s?[—–-]?\s?incl\.))|(?P<cite>(?=\s?\d+:\d+))|(?P<word>(?=\s[a-z])))")
# Before an untagged citation ("cf. Ez 26:30, 31:16" with "26:30" untagged) a
# form is always the book.
# Undotted before a word, a book is named only after "in" ("nor in Ez except
# 7:12", "in Dt is v:43"); a form only the text uses, only after "in".
IN_BEFORE_MENTION = re.compile(r"\b[Ii]n\s$")
# "Book of Jonah: 1:1": a book named in full, read only after "book of".
BOOK_TITLE = re.compile(r"\b[Bb]ook of (?P<title>[A-Z][a-z]+)\b")
BOOK_TITLES = {
    "Genesis": 1, "Exodus": 2, "Leviticus": 3, "Numbers": 4, "Deuteronomy": 5, "Joshua": 6, "Judges": 7,
    "Ruth": 8, "Ezra": 15, "Nehemiah": 16, "Esther": 17, "Job": 18, "Psalms": 19, "Proverbs": 20,
    "Ecclesiastes": 21, "Isaiah": 23, "Jeremiah": 24, "Lamentations": 25, "Ezekiel": 26, "Daniel": 27,
    "Hosea": 28, "Joel": 29, "Amos": 30, "Obadiah": 31, "Jonah": 32, "Micah": 33, "Nahum": 34, "Habakkuk": 35,
    "Zephaniah": 36, "Haggai": 37, "Zechariah": 38, "Malachi": 39,
}
# Forms that, before a word or a bracket, are as often a word: "Is (", "1 S.
# sf." (first singular), "Am". Named only before [:;,)].
MENTION_ONLY_BEFORE_PUNCTUATION = {"Is", "Am", "1 S"}
MENTION_FORMS = set(PRINTED_BOOKS) | {"Psalm", "Psalms"}
# "1:2 a", "ff"; after a chapter and verse also "16:53d" (a verse's fourth
# part), never after a bare number ("Dn 2d ed." is an edition).
SUFFIX = r"(?:\s?[ab]|ff?)?"
VERSE_SUFFIX = r"(?:\s?[ab]|[cd]|ff?)?"
DASH = "[–-]"
BODY_VERSE = re.compile(r"(?P<c>\d+):(?P<v>\d+|\[\d+\])" + VERSE_SUFFIX + r"(?:" + DASH
                        + r"(?:(?P<c2>\d+):)?(?P<v2>\d+)" + VERSE_SUFFIX + r")?")
BODY_CHAPTERS = re.compile(r"(?P<c>\d+)" + DASH + r"(?P<c2>\d+):(?P<v2>\d+)" + VERSE_SUFFIX)
BODY_NUMBER = re.compile(r"(?P<n>\d+)" + SUFFIX + r"(?:" + DASH + r"(?P<n2>\d+)" + SUFFIX + r")?")
# A range's end Aquifer left outside its tag ("Nu 5:18–27" tagged "Nu 5:18";
# "Ex 12:51–13:2", "Gn 1:1–3a").
UNTAGGED_RANGE_END = re.compile(r" ?" + DASH + r" ?(?:\d+:)?\d+" + SUFFIX + r"(?=[\s,;.)]|$)")
TRAILING = " ,;."


def book_key(match) -> str:
    numeral = match.group("num") or ({"I": "1", "II": "2", "III": "3"}[match.group("roman")]
                                     if match.group("roman") else None)
    return f"{numeral} {match.group('name')}" if numeral else match.group("name")


def look_up_book(key: str) -> Tuple[Optional[int], Optional[str]]:
    """(book, None), or (None, why it is not read)."""
    if key in BOOKS:
        return BOOKS[key], None
    if key in AMBIGUOUS_BOOKS:
        return None, "ambiguous-abbreviation"
    return None, "unknown-abbreviation"


def book_before(text: str, start: int):
    """A book abbreviation printed just before `start` ("Ez 6:3" where only
    "6:3" is tagged, "Ob:12", "Ex4:8"): (where it starts, its key, the
    match), or None."""
    window_start = max(0, start - 16)
    window = text[window_start:start]
    for offset in range(len(window)):
        before = text[window_start + offset - 1] if window_start + offset > 0 else " "
        if before not in BOUNDARY_BEFORE_BOOK and not "\u0590" <= before <= "\u05ff" and before != ".":
            continue   # "חֲדָשָׁהEz 11:19", "cf.2 Ch 8:5", "n.m.Ez1:20": a word or abbreviation run into the book
        match = BOOK_BEFORE.fullmatch(window, offset)
        if match and match.group("num") and book_key(match) not in BOOKS \
                and book_key(match) not in AMBIGUOUS_BOOKS and match.group("name") in BOOKS:
            continue   # "23:1 Ez", "Qal 3 Ct": the number is not the book's; the book is "Ez"
        if match:
            return window_start + offset, book_key(match), match
    return None


# "Ex 14:23 (Psalm), 15:1", "Jos 7:1 (both Psalm)": the Priestly source's
# siglum, (P), which the digitisation wrote as the Psalms, after a citation.
# A book named in brackets is otherwise the next citations' ("(only Ezr)").
SIGLUM_READ_AS_PSALM = re.compile(r"\d\s?\((?:both |all )?$")


def unread_book_form(match) -> bool:
    """Whether a capitalised word just before a citation is a book
    printed in a form we do not read: a two-letter form not in BDB's list of
    books ("Js 7:7", "LV 25:21"), not prose, with no period."""
    name = match.group("name")
    if match.group("dot") or match.group("num") or match.group("roman"):
        return False
    return bool(UNREAD_BOOK_FORM.fullmatch(name)) and name not in PROSE_BEFORE_CITATION and name not in BOOKS


def commentary_book(match) -> Optional[str]:
    """The book of a commentary's siglum run into it ("GFMJu 1:5" is Moore
    on Judges, "DrDt1:7", "COTEz 23:23"): a book form, which starts with a
    capital, ending a longer word. The citation is that book's verse."""
    name = match.group("name")
    if match.group("dot") or match.group("num") or match.group("roman"):
        return None
    return next((book for book in sorted(PRINTED_BOOKS, key=len, reverse=True)
                 if book[0].isupper() and " " not in book and len(name) > len(book) and name.endswith(book)), None)


def book_mentioned(text: str, start: int, end: int) -> Optional[Tuple[str, int]]:
    """The last book named in text[start:end], if any: (the form, the book)."""
    found = None
    for match in BOOK_MENTION.finditer(text, start, end):
        key = book_key(match)
        if key in MENTION_ONLY_BEFORE_PUNCTUATION and not text.startswith(tuple(":;,)"), match.end()) \
                and match.group("cite") is None:
            continue
        after_in = bool(IN_BEFORE_MENTION.search(text, max(0, match.start() - 4), match.start()))
        if match.group("word") is not None and not after_in:
            continue
        if key in TEXT_BOOKS and after_in and key not in MENTION_FORMS:
            # "only in Job († 3:22", "esp. in Ezek., as 14:5": a form only the
            # digitised text uses names a book after "in".
            found = (match.start(), key, BOOKS[key])
            continue
        if key == "Psalm" and text.startswith(")", match.end()) \
                and SIGLUM_READ_AS_PSALM.search(text, max(0, match.start() - 8), match.start()):
            continue
        if key in MENTION_FORMS and (match.group("count") is not None
                                     or not re.search(r"\bt\.\s*$", text[max(0, match.start() - 6):match.start()])):
            found = (match.start(), key, BOOKS[key])
    for match in BOOK_TITLE.finditer(text, start, end):
        if match.group("title") in BOOK_TITLES and (found is None or match.start() > found[0]):
            found = (match.start(), match.group(0), BOOK_TITLES[match.group("title")])
    return found[1:] if found else None


# ---------------------------------------------------------------- citations

@dataclass
class Citation:
    text_index: int
    start: int
    end: int
    kind: str                                # ref or looseRef
    aquifer: Optional[Tuple[int, int]]
    book: Optional[int] = None
    first: Optional[Tuple[int, int]] = None  # (chapter, verse)
    last: Optional[Tuple[int, int]] = None
    reason: Optional[str] = None
    book_from: str = ""
    form: Optional[str] = None
    merged: bool = False
    printed_start: Optional[int] = None      # where the printed citation starts, read or not
    sv: Optional[int] = None
    ev: Optional[int] = None


def hebrew_id(book: int, chapter: int, verse: int) -> int:
    return book * 1_000_000 + chapter * 1_000 + verse


# Citation spans: Aquifer's tags (ref, whose verse ids are compared with our
# reading; looseRef, text-only), and printRef, a citation in text transcribed
# from the print (scripts/bdb_aquifer_supplements.py), read as ref is but
# with nothing to compare.
CITATION_KINDS = ("ref", "looseRef", "printRef")


def read_citations(text: str, spans: List[list], text_index: int, counts: Counter) -> List[Citation]:
    """The citations of one text, in order, each read with the book and
    chapter its context gives: the last book printed (in a citation, just
    before one, or named between two), and the last chapter cited. A bare
    number is a verse only after a chapter and verse; after a chapter alone
    ("Ju 9") only "v:2" reads as its verse."""
    citations: List[Citation] = []
    context_book, context_chapter, chapter_with_verse = None, None, False
    chapters: Dict[int, int] = {}   # the last chapter cited of each book, in this text
    last_end = 0
    outer: List[tuple] = []   # the context outside each open bracket
    starts = {span[0] for span in spans if span[2] in CITATION_KINDS}
    by_start = {span[0]: span for span in spans if span[2] in CITATION_KINDS}
    joined = set()   # the starts of verse tags read with the chapter before them
    for span in spans:
        kind = span[2]
        if kind not in CITATION_KINDS:
            continue
        # Aquifer's spans as tagged; citations.<kind> counts them after a dash
        # range's two halves, or a chapter and its bracketed verse, are joined.
        counts[f"citations.{kind}.spans"] += 1
        if span[0] in joined:
            continue
        # A citation in brackets, round or square ("[‖ 2 K 22:19]"), is an
        # aside: after the bracket closes, the context is again what it was
        # before it opened, if there was one.
        for character in text[last_end:span[0]]:
            if character in "([":
                outer.append((character, context_book, context_chapter, chapter_with_verse))
            elif character in ")]" and outer and outer[-1][0] == "([)]"[")]".index(character)]:
                saved = outer.pop()[1:]
                if saved[0] is not None:
                    context_book, context_chapter, chapter_with_verse = saved
        start, end = span[0], span[1]
        verse = by_start.get(end + 2)
        if (verse is not None and verse[2] == kind and text[end:end + 2] == ":["
                and text[verse[1]:verse[1] + 1] == "]" and text[verse[0]:verse[1]].isdigit()):
            # "Ne 7:[72]", tagged "Ne 7" and "72": one citation.
            joined.add(verse[0])
            end = verse[1] + 1
            counts["citations.bracketedVerseJoined"] += 1
        while end > start and text[end - 1] in TRAILING:
            end -= 1
        while start < end and text[start].isspace():
            start += 1
        tail = UNTAGGED_RANGE_END.match(text, end)
        if tail and not any(end < other < tail.end() for other in starts):
            end = tail.end()
            counts["citations.untaggedRangeEndRead"] += 1
        aquifer = (int(span[3]["start"]), int(span[3]["end"])) if kind == "ref" else None
        citation = Citation(text_index, start, end, kind, aquifer)
        printed = re.sub(r" ?([–-]) ?", r"\1", text[start:end])   # "Nu 4:6 – 13"
        rest, verse_marker, book, reason = printed, False, None, None
        match = BOOK_IN_CITATION.match(printed)
        if printed.startswith("v:"):
            rest, verse_marker = printed[2:], True
        elif match and match.group("name") == "v" and not match.group("num") and not match.group("roman"):
            rest, verse_marker = printed[match.end():], True
        elif match:
            rest = printed[match.end():]
            citation.form = book_key(match)
            book, reason = look_up_book(citation.form)
            citation.book_from = "printed"
        body = (BODY_VERSE.fullmatch(rest) or BODY_CHAPTERS.fullmatch(rest) or BODY_NUMBER.fullmatch(rest))
        if body is None:
            reason = reason or "unreadable"
        looked_from = start
        if not citation.book_from and not verse_marker:
            found = book_before(text, start)
            if found and (found[1] in BOOKS or found[1] in AMBIGUOUS_BOOKS):
                citation.form = found[1]
                book, why = look_up_book(found[1])
                reason = reason or why
                citation.book_from = "before"
                looked_from = citation.printed_start = found[0]
                if book:
                    citation.start = found[0]
                    counts["citations.bookPrintedBefore"] += 1
            elif found and body is not None and body.re in (BODY_VERSE, BODY_CHAPTERS) and commentary_book(found[2]):
                citation.form = commentary_book(found[2])
                book = BOOKS[citation.form]
                citation.book_from = "before"
                looked_from = citation.printed_start = found[0]
                citation.start = found[0] + len(found[2].group("name")) - len(citation.form)
                counts["citations.commentaryBook"] += 1
            elif found and found[2].group("name") == "v" and found[2].group("sep") == ":":
                # "v:28", verse 28: the annotation covers "v:" too.
                verse_marker = True
                looked_from = citation.start = found[0]
            elif found and found[2].group("name")[0].isupper() and (
                    found[2].group("num") or found[2].group("roman") or found[2].group("name") in OTHER_BOOKS
                    or (unread_book_form(found[2]) and body is not None
                        and body.re in (BODY_VERSE, BODY_CHAPTERS))):
                # A book BDB's list does not have ("2 Macc 9:3" tagged "9:3"):
                # not the context's book either. Only a numbered form or an
                # apocryphal book: a capitalised word before a citation is
                # most often prose ("of Judah 8:1", "Pers. 19:10").
                citation.form = found[1]
                reason = reason or "unknown-abbreviation"
                citation.book_from = "before"
                looked_from = citation.printed_start = found[0]
        if verse_marker and not citation.book_from:
            # "Ob v:10": a book printed before the verse marker.
            found = book_before(text, citation.start)
            if found and found[1] in BOOKS:
                citation.form = found[1]
                book = BOOKS[found[1]]
                citation.book_from = "before"
                looked_from = citation.printed_start = citation.start = found[0]
                counts["citations.bookPrintedBefore"] += 1
            elif found and found[1] in AMBIGUOUS_BOOKS:
                citation.form = found[1]
                reason = reason or "ambiguous-abbreviation"
                citation.book_from = "before"
                looked_from = citation.printed_start = found[0]
        if not citation.book_from:
            mentioned = book_mentioned(text, last_end, looked_from)
            if mentioned:
                citation.form, book = mentioned
                citation.book_from = "mention"
                # "Dt 1:41 ... (cf. Nu 14:44) ... in Dt is v:43": a verse
                # marker after a book named again is in that book's chapter
                # cited last; a bare number is not read.
                context_chapter, chapter_with_verse = chapters.get(book), False
                counts["citations.bookMentionedBefore"] += 1
            else:
                citation.book_from = "context"
                if context_book is None:
                    reason = reason or "no-book"
                elif context_book == UNKNOWN_BOOK:
                    reason = reason or "context-book-unread"
                else:
                    book = context_book
        last_end = span[1]
        chapter_only = None
        if body is not None:
            groups = body.groupdict()
            if body.re is BODY_VERSE:
                chapter, verse = int(groups["c"]), int(groups["v"].strip("[]"))
                citation.first = (chapter, verse)
                if groups["v2"]:
                    citation.last = (int(groups["c2"] or chapter), int(groups["v2"]))
            elif body.re is BODY_CHAPTERS:
                citation.first = (int(groups["c"]), 1)
                citation.last = (int(groups["c2"]), int(groups["v2"]))
            else:
                number, number2 = int(groups["n"]), groups["n2"]
                if book in SINGLE_CHAPTER:
                    chapter = 1
                elif citation.book_from == "before" and verse_marker:
                    # "Jos v:28": a verse of the chapter in hand if the book is
                    # the one in hand; otherwise its chapter is not given.
                    chapter = context_chapter if book == context_book else None
                    if chapter is None:
                        reason = reason or "chapter-only"
                elif (citation.book_from == "context" and not verse_marker
                      and text[start - 1:start] == "(" and text[end:end + 1] == ")"):
                    # "(13)" numbers an item of a list, as "(14)" after it does.
                    chapter = None
                    reason = reason or "number-in-brackets"
                elif verse_marker or citation.book_from in ("context", "mention"):
                    chapter = context_chapter if (verse_marker or chapter_with_verse) else None
                    if chapter is None and not reason:
                        reason = "no-chapter"
                else:
                    chapter = None
                    reason = reason or "chapter-only"
                    chapter_only = None if number2 else number
                if chapter is not None:
                    citation.first = (chapter, number)
                    if number2:
                        citation.last = (chapter, int(number2))
        if kind == "looseRef" and not reason:
            if body is None or body.re is not BODY_VERSE:
                reason = "loose-without-verse"
            elif text[span[1]:span[1] + 1] == ":":
                reason = "loose-printed-past-span"
        citation.book = book if not reason or book else None
        citation.reason = reason
        # The context the next citation reads: what this one prints, read or not.
        if citation.book_from in ("printed", "before", "mention"):
            context_book = book if book else UNKNOWN_BOOK
        if citation.first:
            context_chapter, chapter_with_verse = (citation.last or citation.first)[0], True
            if citation.book:
                chapters[citation.book] = context_chapter
        elif chapter_only is not None:
            context_chapter, chapter_with_verse = chapter_only, False
        elif citation.book_from not in ("context",):
            context_chapter, chapter_with_verse = None, False
        # A citation run on from the one before with a dash ("Ex 33:7–" then
        # "11") ends that one's range.
        previous = citations[-1] if citations else None
        if (previous and previous.first and previous.last is None and previous.kind == kind
                and citation.book_from == "context" and not reason and citation.first
                and re.fullmatch(r" ?[–-] ?", text[previous.end:start])):
            previous.last = citation.first
            previous.end = end
            previous.merged = True
            if previous.aquifer and aquifer:
                previous.aquifer = (previous.aquifer[0], aquifer[1])
            counts[f"citations.{kind}.dashRangesJoined"] += 1
            continue
        citations.append(citation)
    return citations


def place_citations(citations: List[Citation], versify: Callable) -> None:
    """Hebrew numbers to Lamp's: sv and ev, or a reason the citation stays text."""
    wanted = set()
    for citation in citations:
        if citation.reason is None and max(citation.first + (citation.last or ())) > 999:
            citation.reason = "no-such-verse"   # "Gn 1:1001" would pack as Genesis 2:1
        if citation.reason is None:
            wanted.add(hebrew_id(citation.book, *citation.first))
            if citation.last:
                wanted.add(hebrew_id(citation.book, *citation.last))
    english = versify(wanted) if wanted else {}
    for citation in citations:
        if citation.reason is not None:
            continue
        first = english.get(hebrew_id(citation.book, *citation.first))
        last = english.get(hebrew_id(citation.book, *citation.last)) if citation.last else first
        if first is None or last is None:
            citation.reason = "no-such-verse"
            continue
        if last[0] < first[0]:
            citation.reason = "range-backwards"
            continue
        citation.sv, citation.ev = first[0], last[0]


def check_supplement_citations(expected: Dict[str, List[dict]], citations: Dict[str, List[Citation]],
                               versify: Callable) -> None:
    """Text put back from the print (bdb_aquifer_supplements) is checked by
    a witness: each fill's citations as a blind reader listed them from the
    scan. The converter's reading of the printRef citations inside each
    fill's own text must be that list, in order: book, chapter and verse, a
    range's end (chapter too), whether it is linked (a row marked unlinked
    stays text for the reason it names, and no other does), and for a linked
    one the verses it links (the witness's verses versified). A row without
    a book is a citation whose print names none: its book comes from
    context, the book the row names as contextBook. Every witnessed entry
    is checked, with printed citations or none, and a printRef outside
    every witnessed fill stops it too, as does any other citation reaching
    into a fill. Rows without a verse (a chapter
    cited alone) are the reader's record only: the converter makes no
    citation of them."""
    def rows_of(block):
        return [row for row in block["cites"] if row["verse"] is not None]

    def book_of(row):
        return look_up_book((row["book"] if row["book"] is not None else row["contextBook"]).strip())[0]

    def last_of(row):
        return (row["chapterEnd"] or row["chapter"], row["verseEnd"]) if row["verseEnd"] is not None else None

    wanted_ids = set()
    for blocks in expected.values():
        for block in blocks:
            for row in rows_of(block):
                if row.get("unlinked") is None:
                    wanted_ids.add(hebrew_id(book_of(row), row["chapter"], row["verse"]))
                    if last_of(row):
                        wanted_ids.add(hebrew_id(book_of(row), *last_of(row)))
    english = versify(wanted_ids) if wanted_ids else {}
    keys = set(expected) | {key for key, group in citations.items() if any(c.kind == "printRef" for c in group)}
    for key in sorted(keys, key=lambda key: int(key.split("-")[1])):
        printed = [c for c in citations.get(key, []) if c.kind == "printRef"]
        blocks = expected.get(key, [])
        stray = [c for c in printed
                 if not (c.text_index == 0 and any(b["start"] <= c.start and c.end <= b["end"] for b in blocks))]
        if stray:
            raise ConversionError(f"{key}: a printed citation no fill's witness covers (at {stray[0].start})")
        # Nor does the digital text's own citation, as printed, reach into a
        # fill ("Ez 40:4" run on by a fill's "–5"; a book read from a fill).
        def printed_from(c):
            return min(c.start, c.printed_start) if c.printed_start is not None else c.start
        reaching = [c for c in citations.get(key, []) if c.kind != "printRef" and c.text_index == 0
                    and any(printed_from(c) < b["end"] and b["start"] < c.end for b in blocks)]
        if reaching:
            raise ConversionError(f"{key}: a citation of the digital text reaches into a fill (at {reaching[0].start})")
        for block in blocks:
            ours = [c for c in printed if c.text_index == 0 and block["start"] <= c.start < block["end"]]
            theirs = rows_of(block)
            if len(ours) != len(theirs):
                raise ConversionError(f"{key} ({block['gap']}): the fill reads {len(ours)} citations, its witness "
                                      f"lists {len(theirs)}")
            for number, (mine, row) in enumerate(zip(ours, theirs), 1):
                where = f"{key} ({block['gap']}, citation {number}, printed {row['printed']!r})"
                book, last = book_of(row), last_of(row)
                wanted = (book, (row["chapter"], row["verse"]), last, row.get("unlinked"))
                got = (mine.book, mine.first, mine.last, mine.reason)
                if got != wanted:
                    raise ConversionError(f"{where}: read as {got}, its witness has {wanted}")
                if row["book"] is None and mine.book_from != "context":
                    raise ConversionError(f"{where}: its print names no book, but the reading takes one from "
                                          f"{mine.book_from or 'nowhere'}")
                if mine.reason is None:
                    first_id = english.get(hebrew_id(book, row["chapter"], row["verse"]))
                    last_id = english.get(hebrew_id(book, *last)) if last else first_id
                    placed = (first_id[0], last_id[0]) if first_id and last_id else None
                    if (mine.sv, mine.ev) != placed:
                        raise ConversionError(f"{where}: linked as {mine.sv}–{mine.ev}, its witness's verses "
                                              f"are {placed}")


def check_digital_citations_kept(unfilled: Dict[str, dict], citations: Dict[str, List[Citation]],
                                 texts: Dict[str, List[Tuple[str, List[list]]]], versify: Callable) -> None:
    """A fill changes nothing of the digital text round it: each
    supplemented entry's own citations (all but printRef) read, link and
    place exactly as in the entry without its fills, printed alike (the
    text from where the book was read to the citation's end)."""
    before: Dict[str, List[Citation]] = {}
    unfilled_texts: Dict[str, List[Tuple[str, List[list]]]] = {}
    for key, entry in unfilled.items():
        unfilled_texts[key] = entry_texts(entry)
        before[key] = [c for number, (text, spans) in enumerate(unfilled_texts[key])
                       for c in read_citations(text, spans, number, Counter())]
    place_citations([c for group in before.values() for c in group], versify)

    def reading(group, own):
        def printed(c):
            start = min(c.start, c.printed_start) if c.printed_start is not None else c.start
            return own[c.text_index][0][start:c.end]
        return [(c.text_index, c.kind, c.book, c.book_from, printed(c), c.first, c.last, c.reason, c.sv, c.ev)
                for c in group if c.kind != "printRef"]
    for key, group in before.items():
        now, then = reading(citations.get(key, []), texts[key]), reading(group, unfilled_texts[key])
        if now != then:
            at = next((n for n, (a, b) in enumerate(zip(now, then)) if a != b), min(len(now), len(then)))
            raise ConversionError(f"{key}: a fill changes the digital text's citation {at + 1}: "
                                  f"{now[at] if at < len(now) else None} where it reads {then[at] if at < len(then) else None}")


def classify(citation: Citation) -> str:
    """How Aquifer's data-start-ref compares with the printed reading."""
    hebrew = (hebrew_id(citation.book, *citation.first),
              hebrew_id(citation.book, *(citation.last or citation.first)))
    if citation.aquifer == hebrew:
        return "equal"
    if citation.aquifer == (citation.sv, citation.ev):
        return "equalAfterConversion"
    if citation.aquifer[0] // 1_000_000 != citation.book or citation.aquifer[1] // 1_000_000 != citation.book:
        return "bookDiffers"
    return "verseDiffers"


# ---------------------------------------------------------------- entry links

ROMAN_VALUES = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
ROMAN = r"(?:VIII|VII|VI|IV|V|III|II|I)"
ENTRY_NUMERALS = re.compile(r"[‡†\s]*(?P<nums>" + ROMAN + r"(?:\s*,\s*" + ROMAN + r")*)\.\s*\[?")
LINK_BEFORE = re.compile(r"(?<![A-Za-z])(?<!\bs\.)(?P<kw>v\.|sub\.?)(?P<mods>(?:\s+(?:sub|BH|also|further))*)(?:\s+|(?<=v\.)(?=[IV\[])|(?<=v\.)(?=\[?$))"
                         r"(?:(?P<num>" + ROMAN + r")\.\s*)?\[?$")
PAGE_AFTER = re.compile(r"\]?\s*[.,]?\s*(?:(?:supr|infr)\.\s*)?,?\s*p\.\s*(?P<pages>\d+(?:\s*[,–-]\s*\d+)*)")
# A word is pointed if it carries a vowel sign, shureq (vav with dagesh)
# included; a dagesh or mappiq alone does not point it.
VOWEL = re.compile(r"[ְ-ׇֻ]|וּ")
POINTER = re.compile(r"\s*v\.\s")


def page_numbers(printed: str) -> Tuple[int, ...]:
    """The pages "p. 992–93" or "p. 21, 22" names: a range's end printed
    short takes the start's leading digits."""
    pages: List[int] = []
    for part in re.split(r"\s*,\s*", printed):
        numbers = re.split(r"\s*[–-]\s*", part)
        first = int(numbers[0])
        last = first
        if len(numbers) > 1:
            end = numbers[-1]
            last = int(numbers[0][:max(0, len(numbers[0]) - len(end))] + end)
        pages += range(first, max(first, last) + 1) if last - first <= 5 else [first, last]
    return tuple(pages)


def loosely_pointed(hebrew: str) -> str:
    """Letters and vowels without dagesh, mappiq or meteg."""
    return source.pointed(hebrew).replace("ּ", "")


@dataclass
class Headword:
    key: str
    article: str
    skeleton: str
    pointed: str
    loose: str
    numerals: frozenset
    root: bool
    pointer: bool
    language: str
    first_page: int
    last_page: int


def headwords(entries: List[dict]) -> Dict[str, List[Headword]]:
    """The entries a link can name, by their letters. An entry covers the
    pages from its own to where the next article (Aquifer's root and its
    derivatives) starts, since "sub X p. N" may point anywhere under X."""
    ordered = sorted(entries, key=lambda entry: entry["entry"])
    article_start: Dict[str, int] = {}
    for entry in ordered:
        article_start.setdefault(entry["article"], int(entry["page"]))
    starts = sorted(set(article_start.values()))
    next_start = {article: next((p for p in starts if p > first), first) for article, first in article_start.items()}
    index: Dict[str, List[Headword]] = {}
    for position, entry in enumerate(ordered):
        if not entry["headword"]:
            continue
        first_hebrew = next(span for span in entry["spans"] if span[2] == "hebrew")
        numerals = ENTRY_NUMERALS.match(entry["text"])
        names = frozenset(ROMAN_VALUES[name.strip()] for name in numerals.group("nums").split(",")) \
            if numerals and numerals.end() <= first_hebrew[0] + 1 else frozenset()
        after = entry["text"][first_hebrew[1]:first_hebrew[1] + 30]
        root = not VOWEL.search(entry["headword"]) or "vb" in after
        page = int(entry["page"])
        following = int(ordered[position + 1]["page"]) if position + 1 < len(ordered) else page
        headword = Headword(entry["key"], entry["article"], source.skeleton(entry["headword"]),
                            source.pointed(entry["headword"]), loosely_pointed(entry["headword"]), names, root,
                            bool(POINTER.match(after)), entry["language"],
                            page, max(page, following, next_start[entry["article"]]))
        index.setdefault(headword.skeleton, []).append(headword)
    return index


def find_entry(index: Dict[str, List[Headword]], word: str, numeral: Optional[int], pages: Optional[tuple],
               hebrew_only: bool, source_key: str, source_language: str) -> Tuple[Optional[Headword], str]:
    """(the entry a link names, "") or (None, why none is). Narrowed in turn
    by the letters, the section "v. BH" names, the printed numeral, the
    printed pages (any of them), then, while more than one is left: the
    link's own section; for a pointed word the same pointing (exactly, then
    without dagesh), for an unpointed one a root over a derivative; an entry
    over a pointer to one ("רַק v. I. רקק")."""
    # Never the entry itself: "v. also II. סֶלַע" in I. סֶלַע, "v. פָּתָה denom.
    # infr." in the verb, name the other homograph. (BDB-1412's "v. also
    # בֶּקַע", which means its own noun, is the cost: it links to the verb.)
    candidates = [one for one in index.get(source.skeleton(word), []) if one.key != source_key]
    if hebrew_only:
        candidates = [one for one in candidates if one.language == "hebrew"]
    if not candidates:
        return None, "no-entry"
    if numeral is not None:
        candidates = [one for one in candidates if numeral in one.numerals]
        if not candidates:
            return None, "numeral"
    if pages:
        candidates = [one for one in candidates if any(one.first_page <= page <= one.last_page for page in pages)]
        if not candidates:
            return None, "page"
    if len(candidates) > 1 and VOWEL.search(word):
        # A pointed word is one of the headwords pointed exactly so, if any
        # is, before its section counts: an Aramaic entry's "v. שַׁ֫עַר" is a
        # Hebrew word, not the Aramaic שְׂעַר. A Hebrew entry is not sent to
        # the Aramaic section by pointing alone ("v. משֶׁה", Moses, lacks
        # its holem and spells the Aramaic headword).
        exact = [one for one in candidates if one.pointed == source.pointed(word)]
        if exact and (source_language == "aramaic" or any(one.language == source_language for one in exact)):
            candidates = exact
    if len(candidates) > 1:
        candidates = [one for one in candidates if one.language == source_language] or candidates
    if len(candidates) > 1:
        if VOWEL.search(word):
            candidates = ([one for one in candidates if one.pointed == source.pointed(word)]
                          or [one for one in candidates if one.loose == loosely_pointed(word)])
            if not candidates:
                return None, "pointing"
        else:
            candidates = [one for one in candidates if one.root] or candidates
    if len(candidates) > 1:
        candidates = [one for one in candidates if not one.pointer] or candidates
    if len(candidates) != 1:
        return None, "ambiguous"
    return candidates[0], ""


@dataclass
class Link:
    text_index: int
    start: int
    end: int
    word: str
    numeral: Optional[int]
    page: Optional[tuple]
    hebrew_only: bool
    target: Optional[Headword] = None
    reason: str = ""


def read_links(text: str, spans: List[list], text_index: int) -> List[Link]:
    links = []
    for span in spans:
        if span[2] != "hebrew":
            continue
        start, end = trimmed(text, span[0], span[1])
        if start >= end:
            continue
        before = LINK_BEFORE.search(text[max(0, start - 40):start])
        if not before:
            continue
        page = PAGE_AFTER.match(text, end)
        links.append(Link(text_index, start, end, text[start:end],
                          ROMAN_VALUES[before.group("num")] if before.group("num") else None,
                          page_numbers(page.group("pages")) if page else None,
                          "BH" in before.group("mods").split()))
    return links


# ---------------------------------------------------------------- abbreviations

ABBREVIATIONS = REPOSITORY_ROOT / "sources/bdb_aquifer/abbreviations.json"
# A note the list prints in brackets after a form, set off by a space ("D (in
# BAram. Appendix)"), or a bracket offering another form ("(or Hist.)"): not
# part of the form.
PRINTED_NOTE = re.compile(r"\s+\([^)]*\)|\((?=[^)]*\bor\b)[^)]*\)")
# Digits in brackets after digits: other editions ("MV11(10,9,8)", "RP2(1)").
EDITIONS = re.compile(r"(\d+)\(([\d,]+)\)")
OPTIONAL = re.compile(r"\(([^()]*)\)")
ARAMAIC_ONLY = re.compile(r"in B\.?\s?Aram\. Appendix")
# Forms the list gives that are, where the body prints them, ordinary words:
# never tagged. Each was read in the body before it was put here.
ORDINARY_WORDS = {
    "A": "the article (Alexandrine MS. prints as a superscript after LXX)",
    "He": "the pronoun (He(ngst) is Hengstenberg)",
    "The": "the article (Th(e) is Thenius)",
    "Or": "the conjunction (Or(elli) is Orelli)",
    "So": "the adverb (So(c) is Socin)",
    "To": "the preposition, every time (\"3. To denote\"; Tobler is never cited so)",
    "Nor": "the conjunction, the one time the body prints it",
}
# Items matched without regard to case, by the owner's decision (2026-12-04):
# the body prints the list's "pt(cp)." as "Pt." 1,531 times. Only these
# items; the list is otherwise matched as printed.
CASELESS_ITEMS = {"pt(cp)."}
# Forms the list gives that are also a word where the text after them is
# this: "Is it not", "Say in the heart". Each was read in the body.
WORD_BEFORE = {
    "Is": re.compile(r" [a-zI]\b| [a-z]| ´"),
    "Am": re.compile(r" [a-zI]\b| [a-z]"),
    "Say": re.compile(r" [a-z(]"),
    "Hast": re.compile(r" [a-z]"),
    "Castle": re.compile(r" of\b"),
    # The pronoun: "We are not able", "We have Abraham", "We may add";
    # Wellhausen otherwise, "We rds.", "We as poss.".
    "We": re.compile(r" (?:are|have|may)\b"),
    # A grammar's remark ("Ges§ 63 R 2"); the Redactor is "(R)".
    "R": re.compile(r" \d+(?![\d:])"),
}
# Forms the list gives that are a word where the text before them is this:
# "3. Be willing", "III. Be" (a sense opening), "the sun-god Ra". Each was read in the
# body.
WORD_AFTER = {
    "Be": re.compile(r"(?:^|(?:\d+|\b[a-h]|\b[IVX]+)\.\s)$"),
    "Ra": re.compile(r"\b(?:god|Amon|the)\s$"),
}
# Forms the list gives for an author that are far more often a biblical
# name: the author only where the citation shape follows ("Joseph.:Ant.",
# "Jacob: ZAW", "Jacob ZAW", "Herod.:ii").
NAME_UNLESS_BEFORE = {
    "Joseph": re.compile(r"[.:](?!$)"),
    "Jacob": re.compile(r":?\s?[A-Z]{2,}\b"),
    "Herod": re.compile(r"\."),
}
# Forms the list says follow a number.
AFTER_A_NUMBER = {"t."}
# The Hexateuch's sources run together ("JE", "RJE"): each letter is its own
# printed item.
SOURCE_SIGLA = re.compile(r"[JEDPRH]{2,4}")
SIGNS = ("†", "‖", "√", "[", "]", "=", "+", ">", "<", "′", "´", "‸")


def printed_forms(abbreviation: str) -> List[Tuple[str, bool]]:
    """The forms one printed item stands for, each with whether it was got
    by leaving out an optional part: its alternatives ("LagM, or Mitth."),
    with and without each optional part ("Xen(oph)." is Xen. and Xenoph.),
    and each edition ("RP2(1)" is RP2 and RP1); notes dropped."""
    text = PRINTED_NOTE.sub("", abbreviation).strip()
    forms: Dict[str, bool] = {}
    for alternative in re.split(r",?\s+or\s+|,\s+", text):
        alternative = alternative.strip()
        editions = EDITIONS.search(alternative)
        if editions:
            stem, rest = alternative[:editions.start()], alternative[editions.end():]
            variants = [stem + number + rest for number in [editions.group(1), *editions.group(2).split(",")]]
        else:
            variants = [alternative]
        for variant in variants:
            pending = [(variant, False)]
            while any(OPTIONAL.search(one) for one, _ in pending):
                pending = [result for one, short in pending for result in
                           ([(one, short)] if not OPTIONAL.search(one) else
                            [(OPTIONAL.sub(lambda m: m.group(1), one, count=1), short),
                             (OPTIONAL.sub("", one, count=1), True)])]
            for one, short in pending:
                one = one.strip()
                forms[one] = forms.get(one, True) and short
    return [(form, short) for form, short in forms.items()
            if form and form not in SIGNS and re.search(r"\w", form)]


class Abbreviations:
    """BDB's printed list as forms to match in the body. A form keeps its
    item's whole printed expansion. Where the list scopes an item to the
    Aramaic appendix ("D (in BAram. Appendix)" is Dalman, "D" elsewhere the
    Deuteronomist), that item is read only in Aramaic entries and wins there;
    where two items of one scope print the same form ("Dict.Bib.", Smith's and
    Hastings'), both expansions are given, as printed, without choosing."""

    def __init__(self, items: List[dict]):
        self.items = items
        self.readings: Counter = Counter()
        self.forms: Dict[str, Dict[str, list]] = {}
        for number, item in enumerate(items):
            scope = "aramaic" if ARAMAIC_ONLY.search(item["abbr"] + " " + item["expansion"]) else "all"
            for printed, short in printed_forms(item["abbr"]):
                variants = [printed]
                if item["abbr"] in CASELESS_ITEMS:
                    variants += [v for v in (printed.capitalize(), printed.upper()) if v != printed]
                for form in variants:
                    if form in ORDINARY_WORDS or not re.search(r"[A-Za-z]", form) \
                            or re.search(r"[\u0590-\u05ff]", form):
                        continue
                    held = self.forms.setdefault(form, {}).setdefault(scope, [])
                    if (number, short) not in held:
                        held.append((number, short))
        # A form an item prints whole outranks the same form another item
        # gives only with its optional part left out ("Perles" is Perles, not
        # Perles(Anal.)).
        for scopes in self.forms.values():
            for scope, held in scopes.items():
                whole = [number for number, short in held if not short]
                scopes[scope] = whole or [number for number, _ in held]
        # The digitisation sometimes spaces a form the list prints joined
        # ("Tel Am." for TelAm.): where a lower-case letter meets a capital,
        # each side two letters or more, the spaced form is read as the joined.
        self.spaced: Dict[str, str] = {}
        for form in list(self.forms):
            for boundary in re.finditer(r"(?<=[a-zäöü]{2})(?=[A-ZÄÖÜ][A-Za-zäöü.]{1,})", form):
                if boundary.start() >= 2 and len(form) - boundary.start() >= 2:
                    spaced = form[:boundary.start()] + " " + form[boundary.start():]
                    if spaced not in self.forms:
                        self.spaced[spaced] = form
        ordered = sorted(list(self.forms) + list(self.spaced), key=len, reverse=True)
        alternatives = [SOURCE_SIGLA.pattern] + [re.escape(form) for form in ordered]
        self.pattern = re.compile(r"(?<![\w-])(?:" + "|".join(alternatives) + r")(?!(?<=\w)[\w-])") \
            if ordered else None

    @classmethod
    def from_file(cls, path: Path) -> "Abbreviations":
        value = json.loads(path.read_text(encoding="utf-8"))
        items = value.get("items") if isinstance(value, dict) else None
        if not isinstance(items, list) or not all(isinstance(item, dict) and isinstance(item.get("abbr"), str)
                                                  and isinstance(item.get("expansion"), str) for item in items):
            raise ConversionError(f"{path}: expected items, each with abbr and expansion")
        return cls(items)

    def shared_forms(self) -> Dict[str, List[str]]:
        """Forms two items of one scope print, with those items."""
        return {form: [self.items[n]["abbr"] for n in numbers]
                for form, scopes in self.forms.items() for numbers in scopes.values() if len(numbers) > 1}

    def items_for(self, form: str, language: str) -> List[int]:
        held = self.forms.get(form, {})
        if language == "aramaic" and "aramaic" in held:
            return held["aramaic"]
        return held.get("all", [])

    def annotate(self, text: str, blocked: Iterable[Tuple[int, int]], language: str,
                 per_item: Counter, citation_ends: Iterable[int] = ()) -> List[dict]:
        """`abbrev` annotations for each listed form printed in `text`, the
        longest first, as a whole token (a joined "n.m." is its parts, a
        joined "JE" its sources), outside every blocked stretch. Not where
        the token is plainly something else: a one-letter form with a period
        after it ("R. 4" is a remark), a form joined by a hyphen
        ("Na-ri-ma"), "Is", "Am" or "Say" before a lower-case word ("Is it not"),
        "Be" opening a sense and "Ra" the god (WORD_AFTER),
        "Joseph" and "Jacob" unless a citation follows (WORD_BEFORE,
        NAME_UNLESS_BEFORE).
        "f." or "ff." just after a citation is "and following", the list's
        "f, or ff"."""
        if self.pattern is None:
            return []
        blocked = sorted(blocked)
        ends = set(citation_ends)
        annotations = []
        for match in self.pattern.finditer(text):
            start, end = match.span()
            printed = match.group(0)
            form = self.spaced.get(printed, printed)
            if any(low < end and start < high for low, high in blocked):
                continue
            if form in AFTER_A_NUMBER and not re.search(r"\d\s?$", text[max(0, start - 2):start]):
                continue
            if len(form) == 1 and text[end:end + 1] == ".":
                continue
            if form in WORD_BEFORE and WORD_BEFORE[form].match(text, end):
                continue
            if form in WORD_AFTER and WORD_AFTER[form].search(text[:start][-12:]):
                continue
            if form in NAME_UNLESS_BEFORE and not NAME_UNLESS_BEFORE[form].match(text, end):
                continue
            if form in ("f.", "ff.") and (start in ends or (start - 1 in ends and text[start - 1] == " ")):
                form = "f" if form == "f." else "ff"
            pieces = [(start, end, form)]
            numbers = self.items_for(form, language)
            if not numbers and SOURCE_SIGLA.fullmatch(form):
                pieces = [(start + i, start + i + 1, letter) for i, letter in enumerate(form)]
            for piece_start, piece_end, piece in pieces:
                numbers = self.items_for(piece, language) if piece in self.forms else []
                if not numbers:
                    continue
                for number in numbers:
                    per_item[self.items[number]["abbr"]] += 1
                if printed != form:
                    self.readings[f"{printed} read as {form}"] += 1
                annotations.append({"type": "abbrev", "start": piece_start, "end": piece_end,
                                    "text": text[piece_start:piece_end],
                                    "data": {"expansion": " / ".join(self.items[n]["expansion"] for n in numbers)}})
        return annotations


# A token that looks like an abbreviation: letters and periods, followed by
# no new sentence, or letters with a capital inside ("SyrVer").
ABBREVIATION_LIKE = re.compile(r"(?<!\w)(?![A-Za-z]\.(?!\w))(?![IVX]+\.(?!\w))(?![ivx]+\.(?!\w))(?:[A-Za-zÀ-ÿ]{1,8}\.)+(?=\s?[a-z0-9֐-׿,;:)])"
                               r"|(?<!\w)(?![IVX]+(?!\w))[A-Z][A-Za-zÀ-ÿ]*[A-Z§][A-Za-zÀ-ÿ§]*(?!\w)")


def untagged_tokens(text: str, covered: List[Tuple[int, int]], tally: Counter):
    for match in ABBREVIATION_LIKE.finditer(text):
        if not any(low < match.end() and match.start() < high for low, high in covered):
            tally[match.group(0)] += 1


# ---------------------------------------------------------------- assembly

STYLE_KINDS = {"bold": "bold", "italic": "italic"}
KNOWN_KINDS = {"bold", "italic", "sup", "hebrew", "script", "ref", "looseRef", "printRef", "resourceRef", "marker"}


def trimmed(text: str, start: int, end: int) -> Tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def annotation(text: str, kind: str, start: int, end: int, data: Optional[dict] = None) -> dict:
    record = {"type": kind, "start": start, "end": end, "text": text[start:end]}
    if data:
        record["data"] = data
    return record


def check_annotations(text: str, annotations: List[dict], keys: set, where: str):
    """The hard zeros: every annotation's text is its slice in code points,
    every scripture annotation has sv, every link's key is there."""
    for item in annotations:
        if not (0 <= item["start"] < item["end"] <= len(text)) or text[item["start"]:item["end"]] != item["text"]:
            raise ConversionError(f"{where}: annotation {item} is not its slice")
        if item["type"] == "scripture" and not isinstance(item.get("data", {}).get("sv"), int):
            raise ConversionError(f"{where}: scripture annotation without sv: {item}")
        if item["type"] == "lexicon-ref" and item["data"]["lexiconId"] not in keys:
            raise ConversionError(f"{where}: link to {item['data']['lexiconId']}, which is not a key")


def entry_texts(entry: dict) -> List[Tuple[str, List[list]]]:
    """The entry's texts: its own, a printed paragraph starting a line, then
    each addendum's."""
    text = entry["text"]
    for offset in entry["breaks"]:
        if text[offset - 1] != " ":
            raise ConversionError(f"{entry['key']}: no space before the paragraph at {offset}")
        text = text[:offset - 1] + "\n" + text[offset:]
    return [(text, entry["spans"])] + [(addendum["text"], addendum["spans"]) for addendum in entry["addenda"]]


def search_text(entry: dict) -> str:
    """What core's compiler writes to search_text (DictionaryModuleCompiler
    .searchParts, record 0144): each sense's definition, short definition and
    gloss as plain text, then the senses under it, depth first, the empty
    ones dropped, joined by " • "."""
    def plain(value) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, dict) and isinstance(value.get("text"), str):
            return value["text"]
        raise ConversionError(f"search_text: a text of unexpected shape {type(value).__name__}")

    def parts(senses: List[dict]) -> List[str]:
        out = []
        for sense in senses:
            out += [plain(sense.get("definition")), plain(sense.get("shortDefinition"))]
            if isinstance(sense.get("gloss"), str):
                out.append(sense["gloss"])
            out += parts(sense.get("senses") or [])
        return out

    return SEARCH_TEXT_BOUNDARY.join(part for part in parts(entry["senses"]) if part)


def convert(model: dict, versify: Callable, abbreviations: Optional[Abbreviations] = None,
            glosses: Optional[Dict[str, dict]] = None) -> Tuple[dict, dict]:
    """glosses: the confirmed head glosses (bdb_aquifer_gloss.load()), put on
    the head sense after its part of speech; a stale one stops the run."""
    abbreviations = abbreviations or Abbreviations([])
    glosses = glosses or {}
    placed_glosses = 0
    abbreviations.readings = Counter()   # this conversion's readings only
    per_item: Counter = Counter()
    untagged: Counter = Counter()
    signs: Counter = Counter()
    counts: Counter = Counter()
    heads: Counter = Counter()
    head_reasons: Counter = Counter()
    head_listed: List[dict] = []
    head_unlisted: Counter = Counter()
    entries = sorted(model["entries"], key=lambda entry: entry["entry"])
    keys = {entry["key"] for entry in entries}
    if len(keys) != len(entries):
        raise ConversionError("two entries share a key")
    articles = {entry["key"]: entry["article"] for entry in entries}
    index = headwords(entries)

    texts: Dict[str, List[Tuple[str, List[list]]]] = {}
    citations: Dict[str, List[Citation]] = {}
    for entry in entries:
        texts[entry["key"]] = entry_texts(entry)
        for span in (span for _, spans in texts[entry["key"]] for span in spans):
            if span[2] not in KNOWN_KINDS:
                raise ConversionError(f"{entry['key']}: span kind {span[2]!r} is not one this converter knows")
        citations[entry["key"]] = [citation for number, (text, spans) in enumerate(texts[entry["key"]])
                                   for citation in read_citations(text, spans, number, counts)]
    place_citations([c for group in citations.values() for c in group], versify)
    check_supplement_citations(model.get("supplementCites", {}), citations, versify)
    check_digital_citations_kept(model.get("unfilledEntries", {}), citations, texts, versify)
    for key in model.get("supplementCites", {}):
        # A citation's text ends where its number does: a digit run on
        # ("Ez 40:4" + "1") would show a verse its link is not.
        text = texts[key][0][0]
        for c in citations.get(key, []):
            if c.text_index == 0 and ((c.end < len(text) and text[c.end].isdigit())
                                      or (c.start and text[c.start - 1].isdigit())):
                raise ConversionError(f"{key}: a citation runs into a number: {text[max(0, c.start - 4):c.end + 4]!r}")

    unresolved_citations, disagreements, unresolved_links, link_disagreements = [], [], [], []
    classes: Counter = Counter()
    scripts: Counter = Counter()
    out_entries = []
    for entry in entries:
        key = entry["key"]
        links = [link for number, (text, spans) in enumerate(texts[key]) for link in read_links(text, spans, number)]
        for link in links:
            link.target, link.reason = find_entry(index, link.word, link.numeral, link.page, link.hebrew_only,
                                                  key, entry["language"])
            counts["links.found"] += 1
            if link.target:
                counts["links.resolved"] += 1
            else:
                counts[f"links.unresolved.{link.reason}"] += 1
                unresolved_links.append({"key": key, "text": texts[key][link.text_index][0][
                    max(0, link.start - 12):link.end + 12], "word": link.word, "numeral": link.numeral,
                    "page": link.page, "reason": link.reason})
        senses = []
        for number, (text, spans) in enumerate(texts[key]):
            items: List[dict] = []
            references: List[dict] = []
            for span in spans:
                kind = span[2]
                start, end = trimmed(text, span[0], span[1])
                if start >= end:
                    counts["spans.emptyAfterTrim"] += 1
                    continue
                if kind in STYLE_KINDS:
                    items.append(annotation(text, "emphasis", start, end, {"style": STYLE_KINDS[kind]}))
                elif kind == "hebrew":
                    items.append(annotation(text, "hebrew", start, end))
                elif kind == "script":
                    scripts[span[3]["script"]] += 1
                    if span[3]["script"] == "greek":
                        items.append(annotation(text, "greek", start, end))
                elif kind == "resourceRef":
                    ours = next((link for link in links if link.text_index == number
                                 and start <= link.start and link.end <= end), None)
                    if ours and ours.target and ours.target.article == span[3]["contentId"]:
                        counts["resourceRefs.agree"] += 1
                    else:
                        counts["resourceRefs.disagree"] += 1
                        link_disagreements.append({
                            "key": key, "word": text[start:end], "aquiferArticle": span[3]["contentId"],
                            "ours": ours.target.key if ours and ours.target else None,
                            "oursArticle": ours.target.article if ours and ours.target else None,
                            "why": (ours.reason if ours else "no v./sub before it") if not (ours and ours.target)
                            else "another article"})
                elif kind not in CITATION_KINDS:
                    # Superscripts and the digitiser's marks: their text stays.
                    counts[f"spans.{kind}.textOnly"] += 1
            for citation in citations[key]:
                if citation.text_index != number:
                    continue
                counts[f"citations.{citation.kind}"] += 1
                if citation.reason:
                    counts[f"citations.{citation.kind}.unresolved.{citation.reason}"] += 1
                    unresolved_citations.append({
                        "key": key, "kind": citation.kind, "text": text[citation.start:citation.end],
                        "context": text[max(0, citation.start - 24):citation.end + 8],
                        "reason": citation.reason, "form": citation.form,
                        "aquifer": list(citation.aquifer) if citation.aquifer else None})
                    continue
                counts[f"citations.{citation.kind}.linked"] += 1
                counts["citations.renumbered"] += (citation.sv != hebrew_id(citation.book, *citation.first)
                                                   or citation.ev != hebrew_id(citation.book,
                                                                               *(citation.last or citation.first)))
                data = {"sv": citation.sv}
                if citation.ev != citation.sv:
                    data["ev"] = citation.ev
                items.append(annotation(text, "scripture", citation.start, citation.end, data))
                references.append(dict(data))
                if citation.kind == "ref":
                    verdict = classify(citation)
                    classes[verdict] += 1
                    counts[f"citations.ref.bookFrom.{citation.book_from}.{verdict}"] += 1
                    if verdict != "equal":
                        disagreements.append({
                            "key": key, "class": verdict, "text": text[citation.start:citation.end],
                            "hebrew": hebrew_id(citation.book, *citation.first), "sv": citation.sv,
                            "ev": citation.ev, "aquifer": list(citation.aquifer)})
            for link in links:
                if link.text_index == number and link.target:
                    items.append(annotation(text, "lexicon-ref", link.start, link.end,
                                            {"lexiconId": link.target.key}))
            # Never inside a citation (its printed book included), Hebrew or
            # another script; there are no sense labels yet.
            blocked = [(item["start"], item["end"]) for item in items
                       if item["type"] in ("scripture", "hebrew", "greek")]
            blocked += [(s[0], s[1]) for s in spans if s[2] in ("script", "hebrew") + CITATION_KINDS]
            mine = [c for c in citations[key] if c.text_index == number]
            blocked += [(min(c.start, c.printed_start if c.printed_start is not None else c.start), c.end) for c in mine]
            found = abbreviations.annotate(text, blocked, entry["language"], per_item,
                                           [c.end for c in mine if not c.reason])
            untagged_tokens(text, blocked + [(item["start"], item["end"]) for item in found], untagged)
            items += found
            for sign in SIGNS:
                signs[sign] += text.count(sign)
            items.sort(key=lambda item: (item["start"], -item["end"], item["type"]))
            check_annotations(text, items, keys, f"{key} text {number}")
            for item in items:
                counts[f"annotations.{item['type']}"] += 1
            sense = {"id": "1" if number == 0 else f"addendum-{number}"}
            if number == 0:
                # The part of speech BDB prints in bold after the headword
                # (bdb_aquifer_head): on the head sense, or none.
                head = head_mark.read(text, items)
                judged = glosses.get(key)                  # the reads' verdict (bdb_aquifer_gloss), any kind
                if judged is not None and "definitionSha256" in judged \
                        and judged["definitionSha256"] != gloss_reads.definition_sha256(text, items):
                    raise ConversionError(f"{key}: its head was judged on another text: "
                                          "run scripts/bdb_aquifer_gloss.py again")
                confirmed = judged if judged is not None and judged.get("verdict") == "confirmed" else None
                if head.part_of_speech:
                    sense["partOfSpeech"] = head.part_of_speech
                    heads[head.part_of_speech] += 1
                    head_unlisted.update(head.unlisted)
                    if confirmed is not None:
                        # the bold gloss after the mark, from two agreeing reads of the print (bdb_aquifer_gloss)
                        gloss = gloss_reads.place(text, head.mark_end, confirmed)
                        if gloss is None:
                            raise ConversionError(f"{key}: its confirmed gloss {confirmed['gloss']!r} is not after "
                                                  "its mark in the text it was judged on: run "
                                                  "scripts/bdb_aquifer_gloss.py again")
                        sense["gloss"] = gloss
                        placed_glosses += 1
                else:
                    if confirmed is not None:
                        raise ConversionError(f"{key}: a confirmed gloss but no part of speech: "
                                              "run scripts/bdb_aquifer_gloss.py again")
                    head_reasons[head.reason.split(":")[0]] += 1
                    if head.mark is not None:
                        head_listed.append({"key": key, "mark": head.mark, "reason": head.reason})
            sense["definition"] = {"text": text, **({"annotations": items} if items else {})}
            if references:
                sense["references"] = references
            senses.append(sense)
        record = {"key": key}
        if entry["headword"]:
            record["lemma"] = entry["headword"]
        record["senses"] = senses
        out_entries.append(record)
        counts["entries"] += 1
        counts["senses.addenda"] += len(senses) - 1

    for verdict, number in classes.items():
        counts[f"citations.ref.class.{verdict}"] = number
    for script, number in scripts.items():
        counts[f"scripts.{script}"] = number
    lexicon = {"meta": dict(META), "entries": out_entries}
    report = {
        "counts": dict(sorted(counts.items())),
        "pageAnnotations": "none: raw.html marks a page only where an entry starts, never inside one",
        "abbreviationsPerItem": dict(per_item.most_common()),
        "abbreviationItemsNeverFound": [item["abbr"] for item in abbreviations.items if item["abbr"] not in per_item],
        "untaggedAbbreviationLikeTokens": dict(untagged.most_common(20)),
        "abbreviationsSharedByTwoItems": abbreviations.shared_forms(),
        "abbreviationsReadSpacedOrInContext": dict(abbreviations.readings.most_common()),
        "signs": dict(signs),
        "unresolvedCitations": unresolved_citations,
        "citationsDisagreeingWithAquifer": disagreements,
        "unresolvedLinks": unresolved_links,
        "resourceRefsDisagreeing": link_disagreements,
        "head": {"partOfSpeech": dict(heads.most_common()), "noPartOfSpeech": dict(head_reasons.most_common()),
                 "unlistedTokens": dict(head_unlisted.most_common()), "marksListed": head_listed,
                 "glosses": placed_glosses},
    }
    return lexicon, report


# ---------------------------------------------------------------- core checks

def inspect_clean(json_path: Path) -> List[str]:
    """What core's `lamp-module inspect` says is wrong with the file: its
    warning and error lines, or its verdict if it is not valid."""
    import core_module_builder
    result = subprocess.run([str(core_module_builder.lamp_module_cli()), "inspect", str(json_path)],
                            capture_output=True, text=True, encoding="utf-8")
    lines = result.stdout.split("\n")
    problems = [line.strip() for line in lines[1:] if line.strip().startswith(("warning", "error"))]
    if result.returncode != 0 or not lines or lines[0] != f"{json_path.name}: valid dictionary":
        problems.insert(0, lines[0] if lines else f"inspect exited {result.returncode}")
    return problems


def search_text_differences(lexicon: dict) -> List[str]:
    """Keys whose search_text() differs from what core's compiler writes."""
    import core_module_builder
    database = core_module_builder.built_database(lexicon)
    built = dict(database.execute("SELECT key, search_text FROM dictionary_entries"))
    return [entry["key"] for entry in lexicon["entries"] if built.get(entry["key"]) != search_text(entry)]


def core_versify(references) -> dict:
    import core_module_builder
    return core_module_builder.versify(references, "org", "eng")


# ---------------------------------------------------------------- output

def write_output(out: Path, lexicon: dict, report: dict) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(lexicon, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    source.write_atomically(out / LEXICON_FILE, data)
    source.write_atomically(out / REPORT_FILE, source.encode_json(
        {"lexiconSha256": hashlib.sha256(data).hexdigest(), **report}))
    return out / LEXICON_FILE


def load_model(path: Optional[Path], sources: Path, ledger=corrections.LEDGER,
               supplied=supplements.SUPPLEMENTS) -> dict:
    """The source model (a file, or read from the pinned sources) prepared:
    see supplements.prepared(). ledger and supplied: a path, items already read, or None
    to leave that step out."""
    if path is not None:
        model = json.loads(path.read_text(encoding="utf-8"))
    else:
        manifest = source.fetcher.load_manifest(sources / "manifest.json")
        model, _report = source.build(source.read_pinned(sources, manifest), manifest)
    items = corrections.load(ledger) if isinstance(ledger, Path) else ledger
    gaps = supplements.load(supplied) if isinstance(supplied, Path) else supplied
    return supplements.prepared(model, items, gaps)




def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", type=Path, help="a source model file; by default the pinned sources are read")
    parser.add_argument("--sources", type=Path, default=source.SOURCE_ROOT)
    parser.add_argument("--abbreviations", type=Path, default=ABBREVIATIONS,
                        help="BDB's printed abbreviation list (items with abbr and expansion)")
    parser.add_argument("--corrections", type=Path, default=corrections.LEDGER,
                        help="the corrections ledger (scripts/bdb_aquifer_corrections.py)")
    parser.add_argument("--supplements", type=Path, default=supplements.SUPPLEMENTS,
                        help="printed text the digitisation leaves out (scripts/bdb_aquifer_supplements.py)")
    parser.add_argument("--glosses", type=Path, default=None,
                        help="the confirmed head glosses (scripts/bdb_aquifer_gloss.py)")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--validate", action="store_true", help="run core's inspect and compare search_text")
    args = parser.parse_args(argv)
    if any(corrections.same_file(given, args.output / name) for name in (LEXICON_FILE, REPORT_FILE)
           for given in (args.corrections, args.supplements)):
        print("Stopped: the conversion would overwrite its corrections ledger or supplements", file=sys.stderr)
        return 1
    try:
        items, ledger_sha = corrections.read(args.corrections)
        gaps, supplements_sha = supplements.read(args.supplements)
        model = load_model(args.model, args.sources, items, gaps)
        if args.glosses is not None and not args.glosses.exists():
            raise ConversionError(f"{args.glosses}: no such verdict file")       # named: it must be there
        glosses_path = args.glosses or gloss_reads.CONFIRMED                       # the default may not exist yet
        glosses_bytes = glosses_path.read_bytes() if glosses_path.exists() else None   # read once, hashed as used
        glosses = gloss_reads.parse(glosses_bytes, ledger_sha, supplements_sha, str(glosses_path), every=True) \
            if glosses_bytes is not None else {}                                  # stale: stops
        lexicon, report = convert(model, core_versify, Abbreviations.from_file(args.abbreviations), glosses)
        report = {"correctionsSha256": ledger_sha, "supplementsSha256": supplements_sha,
                  "glossesSha256": hashlib.sha256(glosses_bytes).hexdigest() if glosses_bytes is not None else None,
                  **report}
        path = write_output(args.output, lexicon, report)
    except (ConversionError, gloss_reads.StaleGlosses, corrections.CorrectionError, supplements.SupplementError, source.SourceModelError,
            source.fetcher.SourceMismatch) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {path}")
    for key, value in report["counts"].items():
        print(f"  {key}: {value:,}")
    if args.validate:
        problems = inspect_clean(path)
        print(f"lamp-module inspect: {'clean' if not problems else f'{len(problems)} problems'}")
        for line in problems[:20]:
            print(f"  {line}")
        differing = search_text_differences(lexicon)
        print(f"search_text against core's compiler: {len(differing)} entries differ")
        if problems or differing:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
