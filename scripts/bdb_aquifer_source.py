#!/usr/bin/env python3
"""Read BibleAquifer's CC0 Brown-Driver-Briggs into a source model.

This is item 1 of the BDB rebuild on the Aquifer base: it reads the pinned
sources (sources/bdb_aquifer/manifest.json; fetch them with
scripts/fetch_bdb_aquifer_sources.py) and writes
outputs/bdb_aquifer/source_model.json and outputs/bdb_aquifer/report.json.
It writes no module, and it reads nothing from the eliranwong CSV.

Sources, each checked against its pinned size, git blob id and SHA-256
before it is read:

- BibleAquifer/BDBHebrewLexicon and BibleAquifer/BDBAramaicLexicon at their
  v2026-11-20 commits: eng/json/NNN.content.json give the text. Each article
  is a root with its derivatives; its first entry comes before its first
  <blockquote>, and each <blockquote> holds one more entry: a <p class="p">,
  then what follows its </p> (the entry's further printed paragraphs, which
  Aquifer runs in, and any <p class="addenda"> blocks). The ABBR.* articles (the digitised
  abbreviation list, the same 726 in both repositories) are kept apart for the
  abbreviation work; the two FRONT articles (title page and preface) are left
  out.
- jcuenod/BDB's data/raw.html: read for each entry's number and the printed
  page it starts on. Its Strong's numbers and Latin letters serve only to
  check and repair the join; its Hebrew (legacy Bwhebb encoding) and its text
  are never copied.

Each entry in the model has

- `key`, "BDB-" and the raw entry number, refused if it could equal an old
  key (^BDB\\d+$) or equals another key case-insensitively;
- `entry` and `page`, from raw.html; `article`, the Aquifer content id; and
  `language`, hebrew or aramaic;
- `headword`, the first Hebrew span, as Aquifer gives it (Unicode, not
  normalised);
- `strongs`, the numbers the leading "[Str N]" names ("143–44" names 143
  and 144), with `strongsPrinted` as printed and `strongsOdd` for tokens that
  name none ("410l"); the marker is taken off the text. `strongsRunIn` holds
  a marker found after a paragraph break: a printed entry neither source
  starts, left in this one;
- `text`, with `breaks` at the offsets where a further printed paragraph
  starts, and `spans`: [start, end, kind] or [start, end, kind, data] over the
  text, where kind is bold, italic, sup, hebrew, script (data.script), ref
  (data.start and data.end, Aquifer's data-start-ref and data-end-ref), looseRef
  (data.ref, a reference Aquifer gives as text only), resourceRef (data.contentId,
  data.resourceCode, data.language) or marker (data.tag, a digitiser's tag kept
  as a mark);
- `addenda`: each <p class="addenda"> cut out of the entry, with its text and
  spans, the page and column it prints at, and its headword.

Aquifer's <abbr data-bdb> wrappers are stripped: the tagging is wrong in bulk
("c." tagged as ABBR.380 cum). Their text stays.

Entries are joined to raw.html by order within the article: an article's id
names its first entry's number, and its entries take the raw numbers from
there up to the next article's id. Each pair is checked: Strong's numbers that
differ, or Latin letters under half alike, contradict it. Where the counts
differ or a pair is contradicted, the article falls back to a text alignment,
and every entry so joined is reported. A digitiser's entry start left in a
comment splits the entry there, and the join must give that comment's number
and page.

The reader stops on markup outside the closed tables below, on an entry it
cannot join, on a raw entry no Aquifer entry takes, on a refused key, on an
addendum outside an entry and on a source that does not match its pin.

Known limits, left on purpose (review rounds 1 to 3, 2026-12-04):

- Entries of one article that read alike (same Latin letters in their first
  and last 160, no Strong's numbers or the same ones) keep Aquifer's order,
  in the order join and in the fallback alike: nothing compared tells them
  apart. Two long entries differing only in their middles are such a pair.
  Any other order raw.html contradicts is moved.
- The report's rawAddendaNotPlacedByAquifer is a diagnostic over Latin
  letters; a short raw paragraph is matched within a printed page. It may
  misjudge a few short corrections; nothing is built from it.
- addendumPointingDifferences lists addenda whose headword is pointed
  differently from their entry's (52 in the pinned data, many a root's
  addendum naming a derivative); they are for the reading pass, not errors.

Usage:
    python3 scripts/bdb_aquifer_source.py --report
"""

import argparse
import difflib
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fetch_bdb_aquifer_sources as fetcher  # noqa: E402

SOURCE_ROOT = fetcher.SOURCE_ROOT
OUTPUT = REPOSITORY_ROOT / "outputs/bdb_aquifer"
MODEL_FILE = "source_model.json"
REPORT_FILE = "report.json"

AQUIFER_SOURCES = (("hebrew", "aquifer-hebrew"), ("aramaic", "aquifer-aramaic"))
RAW_SOURCE = "jcuenod-raw"
RAW_PATH = "data/raw.html"
CONTENT_PATH = re.compile(r"eng/json/\d{3}\.content\.json")

ARTICLE_FIELDS = {"associations", "content", "content_id", "index_reference", "language",
                  "media_type", "reference_id", "review_level", "title", "version"}
ENTRY_ARTICLE = re.compile(r"BDB\d+")
ABBREVIATION_ARTICLE = re.compile(r"ABBR\.\d+")
FRONT_ARTICLE = re.compile(r"BDB(?:Hebrew|Aramaic)Lexicon-FRONT-\d{3}")
OLD_KEY = re.compile(r"BDB\d+")

# Inline markup: (tag, class) -> (kind, the attributes it must carry).
INLINE = {
    ("b", None): ("bold", set()),
    ("i", None): ("italic", set()),
    ("sup", None): ("sup", set()),
    ("span", "hebrew"): ("hebrew", {"class"}),
    ("data", "bible-ref"): ("ref", {"class", "data-start-ref", "data-end-ref"}),
    ("span", "ref"): ("looseRef", {"class", "data-ref"}),
    ("data", "resource-ref"): ("resourceRef", {"class", "data-content-id", "data-resource-code", "data-language"}),
}
SCRIPTS = {"greek", "arabic", "syriac", "ethiopic", "samaritan", "persian"}
# One-off digitiser tags Aquifer carried over from raw.html, each handled by
# name (see Reader.inline).
STRAY = {"chbr": {"idref"}, "eht": set(), "esp.": {"as", "grouppage"}, "d": set(), "l": set()}
# The one comment shape allowed: a digitiser's entry start left inside the
# previous entry's paragraph. The entry is split there.
ENTRY_START_COMMENT = re.compile(
    r'\s*<p class="p"><entry><entrynum>(\d+)</entrynum><page><span style="color:blue">(\d+):</span>\s*</page>\s*')
STRONGS_NUMBER = re.compile(r"\d+")
STRONGS_RANGE = re.compile(r"(\d+)–(\d+)")
VERSE_ID = re.compile(r"\d{8}")
DOUBT_BELOW = 0.5
ALIGN_AT_LEAST = 0.6
PREFER_BY = 0.0
PROBE = 20
ADDENDUM_LABEL = re.compile(r"(?:Page\s+)?(\d+):\s*([ab])[.,]")

# raw.html's entry-start shapes, each with the entry number and the page.
RAW_ENTRY_SHAPES = (
    ("comment-number", re.compile(
        r'<!--<entry><entrynum>--><!--(\d+)--><!--</entrynum>--><!--<page>--><span style="color:blue">(\d+):</span>')),
    ("upper-case", re.compile(
        r'<!--<ENTRY><ENTRYNUM>(\d+)</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">(\d+):</span>')),
    ("upper-case-comment-number", re.compile(
        r'<!--<ENTRY><ENTRYNUM>--><!--(\d+)--><!--</ENTRYNUM>--><!--<PAGE>--><span style="color:blue">(\d+):</span>')),
    ("grouppage", re.compile(
        r'<!--<entry><entrynum>-->(\d+)<!--</entrynum><esp\. as grouppage>(\d+)</page>-->')),
)
RAW_HEADINGS = {"lexicon": "<h1>Lexicon</h1>", "aramaic": "<h1>Biblical Aramaic</h1>",
                "addenda": "<h1>Addenda et Corrigenda</h1>"}


class SourceModelError(ValueError):
    pass


class UnknownMarkup(SourceModelError):
    pass


class SourceChanged(SourceModelError):
    pass


class JoinFailed(SourceModelError):
    pass


class RefusedKey(SourceModelError):
    pass


class AddendumUnplaced(SourceModelError):
    pass


# ---------------------------------------------------------------- sources

def read_pinned(root: Path, manifest: dict) -> Dict[Tuple[str, str], bytes]:
    """Every pinned file's bytes, keyed by (source id, path); stops on the
    first that is missing or does not match its pin."""
    files = {}
    for source, path, pin in fetcher.pinned_files(manifest):
        target = fetcher.local_path(root, source, path)
        if not target.is_file():
            raise SourceChanged(f"{target} is missing: run scripts/fetch_bdb_aquifer_sources.py")
        data = target.read_bytes()
        try:
            fetcher.check_bytes(data, pin, str(target))
        except fetcher.SourceMismatch as error:
            raise SourceChanged(str(error)) from None
        files[(source["id"], path)] = data
    return files


# ---------------------------------------------------------------- markup tree

@dataclass
class Node:
    tag: str
    attrs: Dict[str, str] = field(default_factory=dict)
    children: list = field(default_factory=list)

    @property
    def cls(self) -> Optional[str]:
        return self.attrs.get("class")


@dataclass
class Comment:
    text: str


START_TAG = re.compile(r'<[A-Za-z][A-Za-z0-9.]*(?:\s+[A-Za-z][A-Za-z0-9-]*(?:="[^"<>]*")?)*\s*>')


class TreeBuilder(HTMLParser):
    """A strict tree: every end tag must close the open element and nothing
    may stay open."""

    def __init__(self, where: str):
        super().__init__(convert_charrefs=True)
        self.where = where
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        if not START_TAG.fullmatch(self.get_starttag_text() or ""):
            raise UnknownMarkup(f"{self.where}: start tag of unknown shape {self.get_starttag_text()!r}")
        if len(set(name for name, _ in attrs)) != len(attrs):
            raise UnknownMarkup(f"{self.where}: <{tag}> repeats an attribute")
        node = Node(tag, {name: (value or "") for name, value in attrs})
        self.stack[-1].children.append(node)
        self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        raise UnknownMarkup(f"{self.where}: self-closing <{tag}/>")

    def handle_endtag(self, tag):
        if len(self.stack) == 1 or self.stack[-1].tag != tag:
            raise UnknownMarkup(f"{self.where}: </{tag}> closes <{self.stack[-1].tag}>")
        self.stack.pop()

    def handle_data(self, data):
        children = self.stack[-1].children
        if children and isinstance(children[-1], str):
            children[-1] += data
        else:
            children.append(data)

    def handle_comment(self, data):
        self.stack[-1].children.append(Comment(data))

    def handle_decl(self, decl):
        raise UnknownMarkup(f"{self.where}: declaration <!{decl}>")

    def handle_pi(self, data):
        raise UnknownMarkup(f"{self.where}: processing instruction <?{data}>")

    def unknown_decl(self, data):
        raise UnknownMarkup(f"{self.where}: declaration <![{data}]>")


def parse_tree(markup: str, where: str) -> Node:
    for end_tag in re.finditer(r"</[^>]*>", markup):
        if not re.fullmatch(r"</[A-Za-z][A-Za-z0-9.]*>", end_tag.group(0)):
            raise UnknownMarkup(f"{where}: end tag of unknown shape {end_tag.group(0)!r}")
    builder = TreeBuilder(where)
    builder.feed(markup)
    builder.close()
    if len(builder.stack) != 1:
        raise UnknownMarkup(f"{where}: <{builder.stack[-1].tag}> is never closed")
    return builder.root


def is_blank(child) -> bool:
    return isinstance(child, str) and not child.strip()


# ---------------------------------------------------------------- text and spans

class TextBuilder:
    """Text with spans over it. Runs of white space become one space, and
    the text is trimmed at both ends."""

    def __init__(self):
        self.parts: List[str] = []
        self.length = 0
        self.spans: List[list] = []
        self.ends_in_space = True

    def add(self, text: str):
        text = re.sub(r"\s+", " ", text)
        if self.ends_in_space:
            text = text.lstrip(" ")
        if not text:
            return
        self.parts.append(text)
        self.length += len(text)
        self.ends_in_space = text.endswith(" ")

    def open(self) -> int:
        return self.length

    def close(self, start: int, kind: str, data: Optional[dict] = None):
        span = [start, self.length, kind]
        if data:
            span.append(data)
        self.spans.append(span)

    def finish(self) -> Tuple[str, List[list], int]:
        """(text, spans, spans dropped as empty)."""
        text = "".join(self.parts)
        trimmed = text.rstrip(" ")
        spans, empty = [], 0
        for span in self.spans:
            span[0] = min(span[0], len(trimmed))
            span[1] = min(span[1], len(trimmed))
            if span[0] >= span[1]:
                empty += 1
                continue
            spans.append(span)
        spans.sort(key=lambda span: (span[0], -span[1]))
        return trimmed, spans, empty


# ---------------------------------------------------------------- the reader

@dataclass
class Part:
    """One entry's worth of an Aquifer segment."""
    article: str
    language: str
    index: int
    text: str = ""
    spans: List[list] = field(default_factory=list)
    strongs: List[int] = field(default_factory=list)
    strongs_text: Optional[str] = None
    strongs_odd: List[str] = field(default_factory=list)
    strongs_run_in: List[dict] = field(default_factory=list)
    addenda: List[dict] = field(default_factory=list)
    breaks: List[int] = field(default_factory=list)
    marked_entry: Optional[int] = None
    marked_page: Optional[str] = None


@dataclass
class RawEntry:
    number: int
    page: str
    section: str
    shape: str
    strongs: List[int]
    latin: str


HEBREW_LETTER = re.compile(r"[א-ת]")
FINAL_FORMS = str.maketrans("ךםןףץ", "כמנפצ")


def skeleton(hebrew: str) -> str:
    return "".join(HEBREW_LETTER.findall(hebrew or "")).translate(FINAL_FORMS)


POINTED_LETTER = re.compile(r"[\u05b0-\u05bc\u05c1\u05c2\u05c7\u05d0-\u05ea]")


def pointed(hebrew: str) -> str:
    """Letters and vowel points in canonical order, accents and punctuation
    dropped: two homographs differ here where skeleton makes them equal."""
    return "".join(POINTED_LETTER.findall(unicodedata.normalize("NFC", hebrew or ""))).translate(FINAL_FORMS)


def latin_key(text: str) -> str:
    """Lower-case Latin letters only: what raw.html and Aquifer can be
    compared on without either's Hebrew."""
    return re.sub(r"[^a-z]", "", text.lower())


class Reader:
    def __init__(self):
        self.report = Counter()
        self.markers: List[dict] = []

    # ------------------------------------------------------------ articles

    def articles(self, language: str, files: Dict[str, bytes]) -> Tuple[List[dict], List[dict], List[dict]]:
        """(entry articles sorted by id, abbreviation articles, front articles)."""
        entries, abbreviations, front = [], [], []
        seen = set()
        for path in sorted(files):
            for article in json.loads(files[path].decode("utf-8")):
                where = f"{language} {path} {article.get('content_id')}"
                if set(article) != ARTICLE_FIELDS:
                    raise UnknownMarkup(f"{where}: article fields {sorted(set(article) ^ ARTICLE_FIELDS)}")
                content_id = article["content_id"]
                if content_id in seen:
                    raise UnknownMarkup(f"{where}: content id given twice")
                seen.add(content_id)
                if article["media_type"] != "Text" or article["language"] != "eng":
                    raise UnknownMarkup(f"{where}: media type {article['media_type']!r}, language {article['language']!r}")
                self.report[f"{language}.articleVersion.{article['version']}"] += 1
                if ENTRY_ARTICLE.fullmatch(content_id):
                    entries.append(article)
                elif ABBREVIATION_ARTICLE.fullmatch(content_id):
                    abbreviations.append(article)
                elif FRONT_ARTICLE.fullmatch(content_id):
                    front.append(article)
                else:
                    raise UnknownMarkup(f"{where}: content id of no known kind")
        entries.sort(key=lambda article: int(article["content_id"][3:]))
        self.report[f"{language}.entryArticles"] = len(entries)
        self.report[f"{language}.abbreviationArticles"] = len(abbreviations)
        self.report[f"{language}.frontArticles"] = len(front)
        return entries, abbreviations, front

    def article_tree(self, article: dict, where: str) -> List:
        """The article's top-level nodes, its one leading <style> dropped."""
        tree = parse_tree(article["content"], where)
        children = list(tree.children)
        while children and is_blank(children[0]):
            children.pop(0)
        if not children or not isinstance(children[0], Node) or children[0].tag != "style":
            raise UnknownMarkup(f"{where}: no leading <style>")
        if children[0].attrs:
            raise UnknownMarkup(f"{where}: <style> with attributes {sorted(children[0].attrs)}")
        if any(isinstance(child, Node) and child.tag == "style" for child in children[1:]):
            raise UnknownMarkup(f"{where}: a second <style>")
        return children[1:]

    # ------------------------------------------------------------ entries

    def segments(self, nodes: List, where: str) -> List[List]:
        """The article's entries as lists of nodes: what comes before the
        first <blockquote>, then each <blockquote>'s children."""
        segments = [[]]
        for node in nodes:
            if isinstance(node, Node) and node.tag == "blockquote":
                if node.attrs:
                    raise UnknownMarkup(f"{where}: <blockquote> with attributes {node.attrs}")
                segments.append(list(node.children))
            elif len(segments) > 1:
                if not is_blank(node):
                    raise UnknownMarkup(f"{where}: {describe(node)} between blockquotes")
            else:
                segments[0].append(node)
        return segments

    def read_segment(self, nodes: List, article: str, language: str, index: int, where: str) -> List[Part]:
        """One segment: its <p class="p">, then what follows the </p> (the
        entry's further printed paragraphs, run in by Aquifer, and any
        <p class="addenda">). Addenda are cut out; a commented entry start
        splits the segment."""
        # White space between inline nodes is text: only leading white space
        # goes.
        nodes = list(nodes)
        while nodes and is_blank(nodes[0]):
            nodes.pop(0)
        if not nodes or not isinstance(nodes[0], Node) or nodes[0].tag != "p" or nodes[0].attrs != {"class": "p"}:
            raise UnknownMarkup(f"{where}: an entry must open with <p class=\"p\">, not {describe(nodes[0] if nodes else None)}")
        children = self.drop_esp(list(nodes[0].children), where)
        strongs: List[int] = []
        printed, odd = None, []
        first = next((i for i, child in enumerate(children) if not is_blank(child)), None)
        if first is not None and self.is_strongs(children[first]):
            printed, strongs, odd = self.read_strongs(children[first], where)
            children = children[first + 1:]
            self.report["strongsMarkers"] += 1
            if odd:
                self.report["strongsMarkersWithOddTokens"] += 1
        stream = [(child, False) for child in children]
        stream += [(child, True) for child in self.drop_esp(nodes[1:], where)]
        parts: List[Part] = []
        current = Part(article, language, index, strongs=strongs, strongs_text=printed, strongs_odd=odd)
        builder = TextBuilder()
        broken = False
        for child, after in stream:
            if isinstance(child, Node) and child.tag == "p":
                if child.attrs != {"class": "addenda"}:
                    raise UnknownMarkup(f"{where}: <p class={child.cls!r}> after the entry's paragraph")
                current.addenda.append(self.read_addendum(child, f"{where} addendum"))
                continue
            if isinstance(child, Comment):
                match = ENTRY_START_COMMENT.fullmatch(child.text)
                if not match:
                    raise UnknownMarkup(f"{where}: comment {child.text!r}")
                self.finish_part(current, builder, where)
                parts.append(current)
                current = Part(article, language, index, marked_entry=int(match.group(1)), marked_page=match.group(2))
                builder = TextBuilder()
                self.report["entryStartComments"] += 1
                self.markers.append({"article": article, "entry": current.marked_entry, "page": current.marked_page,
                                     "handling": "commented entry start: the entry is split there"})
                continue
            if after and not broken and not is_blank(child):
                # The first thing after </p>: a printed paragraph break.
                broken = True
                if builder.length:
                    builder.add(" ")
                    current.breaks.append(builder.length)
                    self.report["paragraphBreaks"] += 1
                if self.is_strongs(child):
                    # A printed entry neither Aquifer nor raw.html starts
                    # (raw.html has it as an unnumbered paragraph): it stays
                    # in this entry, its Strong's marker taken off as data.
                    run_printed, run_numbers, run_odd = self.read_strongs(child, where)
                    current.strongs_run_in.append({"at": builder.length, "printed": run_printed,
                                                   "numbers": run_numbers, "odd": run_odd})
                    self.report["strongsRunIn"] += 1
                    continue
            self.inline(child, builder, where)
        self.finish_part(current, builder, where)
        parts.append(current)
        if len(parts) > 1 and any(part.addenda for part in parts):
            raise AddendumUnplaced(f"{where}: an addendum in a split entry; which part it belongs to is unknown")
        return parts

    def finish_part(self, part: Part, builder: TextBuilder, where: str):
        part.text, part.spans, empty = builder.finish()
        self.report["emptySpansDropped"] += empty
        if not part.text:
            raise UnknownMarkup(f"{where}: an entry with no text")
        part.breaks = [offset for offset in part.breaks if 0 < offset < len(part.text)]
        for run_in in part.strongs_run_in:
            run_in["at"] = min(run_in["at"], len(part.text))

    def drop_esp(self, children: List, where: str) -> List:
        """<esp. as grouppage>188 is raw.html's broken page comment for entry
        2065 ("<esp. as grouppage>188</page>"), which Aquifer's parser opened
        as an element running to the paragraph's end. The element is
        unwrapped and the page digits it opens with are dropped; the page
        comes from raw.html as for every other entry."""
        out = []
        for child in children:
            if not (isinstance(child, Node) and child.tag == "esp."):
                out.append(child)
                continue
            if set(child.attrs) != STRAY["esp."]:
                raise UnknownMarkup(f"{where}: <esp.> with attributes {sorted(child.attrs)}")
            inner = list(child.children)
            match = re.match(r"\s*(\d+)", inner[0]) if inner and isinstance(inner[0], str) else None
            if not match:
                raise UnknownMarkup(f"{where}: <esp. as grouppage> does not open with page digits")
            inner[0] = inner[0][match.end():]
            self.markers.append({"where": where, "tag": "esp.", "text": match.group(1),
                                 "handling": "unwrapped; its page digits dropped"})
            self.report["stray.esp."] += 1
            out.extend(inner)
        return out

    @staticmethod
    def is_strongs(node) -> bool:
        return isinstance(node, Node) and node.tag == "abbr" and not node.attrs

    def read_strongs(self, node: Node, where: str) -> Tuple[str, List[int], List[str]]:
        """(the numbers as printed, the numbers they name, tokens that name
        none). "143–44" names 143 and 144; "410l" (an l for a 1) and the
        like are kept as odd tokens, not mended."""
        kids = [child for child in node.children if not (isinstance(child, str) and not child.strip())]
        if (len(kids) != 3 or not isinstance(kids[0], str) or kids[0].strip() != "[Str"
                or not isinstance(kids[1], Node) or kids[1].tag != "span" or kids[1].attrs != {"class": "strongs-number"}
                or not isinstance(kids[2], str) or kids[2].strip() != "]"):
            raise UnknownMarkup(f"{where}: Strong's marker of unknown shape")
        inner = kids[1].children
        if len(inner) != 1 or not isinstance(inner[0], str) or not inner[0].strip():
            raise UnknownMarkup(f"{where}: Strong's numbers {inner!r}")
        printed = inner[0].strip()
        numbers, odd = parse_strongs(printed)
        return printed, numbers, odd

    def inline(self, node, builder: TextBuilder, where: str):
        if isinstance(node, str):
            builder.add(node)
            return
        if isinstance(node, Comment):
            raise UnknownMarkup(f"{where}: comment inside inline markup: {node.text!r}")
        tag, cls, names = node.tag, node.cls, set(node.attrs)
        if tag == "abbr":
            if names != {"data-bdb"} or not ABBREVIATION_ARTICLE.fullmatch(node.attrs["data-bdb"]):
                raise UnknownMarkup(f"{where}: <abbr {node.attrs}> (a Strong's marker is allowed only at the entry's start)")
            self.report["abbrWrappersStripped"] += 1
            for child in node.children:
                self.inline(child, builder, where)
            return
        if tag in STRAY:
            self.stray(node, builder, where)
            return
        if tag == "span" and cls in SCRIPTS:
            kind, required, data = "script", {"class"}, {"script": cls}
        elif (tag, cls) in INLINE:
            kind, required = INLINE[(tag, cls)]
            data = self.span_data(kind, node, where)
        else:
            raise UnknownMarkup(f"{where}: <{tag}{' class=' + repr(cls) if cls else ''}>")
        if names != required:
            raise UnknownMarkup(f"{where}: <{tag} class={cls!r}> attributes {sorted(names)}, expected {sorted(required)}")
        start = builder.open()
        for child in node.children:
            self.inline(child, builder, where)
        builder.close(start, kind, data)
        self.report[f"span.{kind}"] += 1

    def span_data(self, kind: str, node: Node, where: str) -> Optional[dict]:
        if kind == "ref":
            start, end = node.attrs["data-start-ref"], node.attrs["data-end-ref"]
            if not VERSE_ID.fullmatch(start) or not VERSE_ID.fullmatch(end):
                raise UnknownMarkup(f"{where}: bible-ref {start!r}..{end!r}")
            return {"start": start, "end": end}
        if kind == "looseRef":
            return {"ref": node.attrs["data-ref"]}
        if kind == "resourceRef":
            return {"contentId": node.attrs["data-content-id"], "resourceCode": node.attrs["data-resource-code"],
                    "language": node.attrs["data-language"]}
        return None

    def stray(self, node: Node, builder: TextBuilder, where: str):
        """The digitiser's one-off tags, each by name."""
        tag = node.tag
        if set(node.attrs) != STRAY[tag]:
            raise UnknownMarkup(f"{where}: <{tag}> with attributes {sorted(node.attrs)}")
        self.report[f"stray.{tag}"] += 1
        if tag == "eht":
            # raw.html's commented "<eht>" (Ethiopic) before the span.ethiopic
            # that carries the word, which Aquifer's parser opened as an
            # element running to the paragraph's end: unwrapped.
            self.markers.append({"where": where, "tag": tag, "handling": "unwrapped"})
            for child in node.children:
                self.inline(child, builder, where)
            return
        if tag == "esp.":
            raise UnknownMarkup(f"{where}: <esp.> inside inline markup")
        start = builder.open()
        for child in node.children:
            self.inline(child, builder, where)
        text = "".join(builder.parts)[start:]
        if tag == "chbr":
            # A citation raw.html marks "not found": kept as a loose reference.
            builder.close(start, "looseRef", {"ref": node.attrs["idref"], "unchecked": True})
            handling = "looseRef, unchecked"
        else:
            # <d>f.</d>, a sense label the digitiser marked; <l>Rēš</l>, a
            # letter's name. Kept as marks for the outline work.
            builder.close(start, "marker", {"tag": tag})
            handling = "marker"
        self.markers.append({"where": where, "tag": tag, "text": text.strip(), "handling": handling})

    def read_addendum(self, block: Node, where: str) -> dict:
        paragraphs = [child for child in block.children if not is_blank(child)]
        if not paragraphs or any(not isinstance(child, Node) or child.tag != "p" or child.attrs != {"class": "p"}
                                 for child in paragraphs):
            raise UnknownMarkup(f"{where}: <p class=\"addenda\"> must hold only <p class=\"p\">")
        builder = TextBuilder()
        for number, paragraph in enumerate(paragraphs):
            if number:
                builder.add(" ")
            for child in paragraph.children:
                if self.is_strongs(child):
                    raise UnknownMarkup(f"{where}: a Strong's marker inside an addendum")
                self.inline(child, builder, where)
        text, spans, empty = builder.finish()
        self.report["emptySpansDropped"] += empty
        self.report["addenda"] += 1
        label = ADDENDUM_LABEL.match(text)
        hebrew = next((text[s:e] for s, e, kind, *_ in spans if kind == "hebrew"), None)
        return {"text": text, "spans": spans, "paragraphs": len(paragraphs),
                "printedAt": {"page": label.group(1), "column": label.group(2)} if label else None,
                "headword": hebrew}

    # ------------------------------------------------------------ abbreviations

    def read_abbreviation(self, article: dict, where: str) -> dict:
        nodes = [node for node in self.article_tree(article, where) if not is_blank(node)]
        if (len(nodes) != 2 or not isinstance(nodes[0], Node) or nodes[0].tag != "h1" or nodes[0].attrs
                or not isinstance(nodes[1], Node) or nodes[1].tag != "p" or nodes[1].attrs):
            raise UnknownMarkup(f"{where}: an abbreviation article must be <h1> then <p>")
        heading, expansion = TextBuilder(), TextBuilder()
        for child in nodes[0].children:
            self.inline(child, heading, where)
        for child in nodes[1].children:
            self.inline(child, expansion, where)
        title, title_spans, _ = heading.finish()
        text, spans, _ = expansion.finish()
        return {"id": article["content_id"], "title": article["title"], "abbreviation": title,
                "abbreviationSpans": title_spans, "expansion": text, "expansionSpans": spans}


def parse_strongs(printed: str) -> Tuple[List[int], List[str]]:
    """The numbers a printed "[Str ...]" names, split on commas and plus
    signs, and the tokens that name none. A range's second number may be
    shortened ("143–44"); a range must run forwards over at most 20."""
    numbers, odd = [], []
    for token in re.split(r"\s*[,+]\s*", printed):
        if not token:
            continue
        if STRONGS_NUMBER.fullmatch(token):
            numbers.append(int(token))
            continue
        match = STRONGS_RANGE.fullmatch(token)
        if match:
            first, last = match.group(1), match.group(2)
            if len(last) < len(first):
                last = first[:len(first) - len(last)] + last
            low, high = int(first), int(last)
            if low < high <= low + 20:
                numbers.extend(range(low, high + 1))
                continue
        odd.append(token)
    return numbers, odd


def describe(node) -> str:
    if node is None:
        return "nothing"
    if isinstance(node, Comment):
        return f"comment {node.text!r}"
    if isinstance(node, str):
        return f"text {node.strip()[:40]!r}"
    return f"<{node.tag}{' class=' + repr(node.cls) if node.cls else ''}>"


# ---------------------------------------------------------------- raw.html

def raw_sections(raw: str) -> Dict[str, Tuple[int, int]]:
    positions = {}
    for name, heading in RAW_HEADINGS.items():
        if raw.count(heading) != 1:
            raise UnknownMarkup(f"raw.html: heading {heading!r} occurs {raw.count(heading)} times")
        positions[name] = raw.index(heading)
    if not positions["lexicon"] < positions["aramaic"] < positions["addenda"]:
        raise UnknownMarkup("raw.html: section headings out of order")
    return {"hebrew": (positions["lexicon"], positions["aramaic"]),
            "aramaic": (positions["aramaic"], positions["addenda"]),
            "addenda": (positions["addenda"], len(raw))}


def raw_plain(markup: str) -> str:
    """raw.html's text without its Hebrew and other scripts (Bwhebb Hebrew,
    Greek in Latin letters, Arabic and the like transliterated inside
    commented-out span tags), so that its Latin letters compare with
    Aquifer's text outside such spans."""
    markup = re.sub(r'(?s)<!--<span class="\w+">-->.*?<!--</span>-->', " ", markup)
    markup = re.sub(r"(?s)<!--.*?-->", "", markup)
    markup = re.sub(r'(?s)<span class="(?:Bwhebb|greek|arabic|syriac|ethiopic|samaritan|persian)">.*?</span>', " ", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def read_raw(raw: str, report: Counter) -> Tuple[Dict[str, List[RawEntry]], List[dict]]:
    """Entries per section (hebrew, aramaic) in order, and the Addenda et
    Corrigenda paragraphs. Only numbers, pages and Strong's numbers are kept
    from raw.html; the Latin letters serve the text fallback and checks."""
    sections = raw_sections(raw)
    out: Dict[str, List[RawEntry]] = {"hebrew": [], "aramaic": []}
    for section in ("hebrew", "aramaic"):
        start, end = sections[section]
        current: Optional[RawEntry] = None
        for match in re.finditer(r'(?s)<p class="(\w+)">(.*?)</p>', raw[start:end]):
            body = match.group(2)
            if not re.match(r"<!--<entry>", body, re.I):
                report[f"raw.{section}.continuationParagraphs"] += 1
                if current is not None:
                    current.latin += latin_key(raw_plain(body))
                continue
            for shape, pattern in RAW_ENTRY_SHAPES:
                entry_match = pattern.match(body)
                if entry_match:
                    break
            else:
                raise UnknownMarkup(f"raw.html: entry start of unknown shape: {body[:120]!r}")
            report[f"raw.shape.{shape}"] += 1
            rest = body[entry_match.end():]
            strongs_match = re.match(r"\s*(?:<!--.*?-->\s*)*<STRONGS>(.*?)</STRONGS>", rest, re.S | re.I)
            strongs = []
            if strongs_match:
                # One marker carries a stray comment: <STRONGS><!--&#60;-->3971,4462</STRONGS>.
                printed = re.sub(r"(?s)<!--.*?-->", "", strongs_match.group(1))
                if "<" in printed:
                    raise UnknownMarkup(f"raw.html: Strong's marker of unknown shape: {strongs_match.group(0)[:80]!r}")
                strongs = parse_strongs(html.unescape(printed).strip().replace("-", "–"))[0]
            current = RawEntry(int(entry_match.group(1)), entry_match.group(2), section, shape, strongs,
                               latin_key(raw_plain(rest)))
            out[section].append(current)
        numbers = [entry.number for entry in out[section]]
        markers = len(re.findall(r"<\s*entrynum\b", raw[start:end], re.I))
        paragraphs = len(re.findall(r"<p\b", raw[start:end], re.I))
        read = len(re.findall(r'<p class="\w+">', raw[start:end]))
        if paragraphs != read:
            raise UnknownMarkup(f"raw.html: {section} has {paragraphs} paragraphs but {read} of the shape read")
        if markers != len(numbers):
            raise UnknownMarkup(f"raw.html: {section} has {markers} entry-number markers but {len(numbers)} "
                                f"entries were read from <p class=\"p\"> starts")
        if numbers != sorted(set(numbers)):
            raise UnknownMarkup(f"raw.html: {section} entry numbers repeat or run backwards")
        report[f"raw.{section}.entries"] = len(numbers)
    if out["hebrew"] and out["aramaic"] and out["hebrew"][-1].number >= out["aramaic"][0].number:
        raise UnknownMarkup("raw.html: Aramaic numbers overlap the Hebrew")
    addenda = []
    start, end = sections["addenda"]
    number = None
    for match in re.finditer(r'(?s)<p class="p">(.*?)</p>', raw[start:end]):
        body = match.group(1)
        entry_start = re.match(r'<!--<ENTRY><ENTRYNUM>(\d+)</ENTRYNUM>-->(?:<!--<PAGE>--><span style="color:blue">\d+:</span>\s*<!--</PAGE>-->)?', body)
        if entry_start:
            number, continuation = int(entry_start.group(1)), False
            body = body[entry_start.end():]
        else:
            continuation = True
        plain = re.sub(r"\s+", " ", raw_plain(body)).strip()
        label = ADDENDUM_LABEL.match(plain)
        addenda.append({"entry": number, "continuation": continuation,
                        "label": f"{label.group(1)}:{label.group(2)}" if label else None,
                        "latin": latin_key(without_label(plain))})
    report["raw.addendaParagraphs"] = len(addenda)
    return out, addenda


# ---------------------------------------------------------------- the join

def similarity(a: str, b: str, width: int = 160) -> float:
    """How alike two Latin keys read at their opening and at their end (the
    first and last width letters, each compared; the lower of the two). A
    difference only in the middle of two long entries goes unseen."""
    if not a and not b:
        return 1.0

    def ratio(x: str, y: str) -> float:
        return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()
    head = ratio(a[:width], b[:width])
    if len(a) <= width and len(b) <= width:
        return head
    return min(head, ratio(a[-width:], b[-width:]))


def part_key(part: Part) -> str:
    return latin_key(plain_without_hebrew(part))


def pair_score(part: Part, key: str, entry: RawEntry) -> float:
    """How well a part reads as a raw entry: Latin letters alike, with
    Strong's numbers counting for (equal) or against (different) the pair."""
    score = similarity(key, entry.latin)
    if part.strongs and entry.strongs:
        score += 0.5 if part.strongs == entry.strongs else -0.5
    return score


def disagrees(part: Part, entry: RawEntry) -> bool:
    """A pair the text contradicts: both give Strong's numbers and they
    differ, or their Latin letters are under half alike."""
    if part.strongs and entry.strongs and part.strongs != entry.strongs:
        return True
    return similarity(part_key(part), entry.latin) < DOUBT_BELOW


def order_contradicted(parts: List[Part], span: List[RawEntry]) -> bool:
    """The order pairing is contradicted when a pair disagrees, or when a
    part reads better (by more than PREFER_BY, zero: any margin) as another
    raw entry of the article than as its own. Entries that read exactly
    alike keep their order: nothing in the text tells them apart."""
    for position, part in enumerate(parts):
        if disagrees(part, span[position]):
            return True
        key = part_key(part)
        own = pair_score(part, key, span[position])
        if any(pair_score(part, key, other) > own + PREFER_BY
               for other_position, other in enumerate(span) if other_position != position):
            return True
    return False


def join_language(language: str, articles: List[Tuple[str, List[Part]]], raw: List[RawEntry],
                  fallbacks: List[dict]) -> List[Tuple[Part, RawEntry, str]]:
    """Pair every Part with a raw entry. Each article takes the raw numbers
    from its id up to the next article's id. By order where the counts agree
    and the order is not contradicted (see order_contradicted); otherwise
    the article falls back to a text alignment, and each entry so joined is
    reported."""
    numbers = [entry.number for entry in raw]
    by_number = {entry.number: entry for entry in raw}
    ids = [int(article[3:]) for article, _ in articles]
    if ids != sorted(set(ids)):
        raise JoinFailed(f"{language}: article ids repeat")
    pairs = []
    used = set()
    for i, (article, parts) in enumerate(articles):
        low = ids[i]
        high = ids[i + 1] if i + 1 < len(ids) else numbers[-1] + 1 if numbers else low
        span = [by_number[number] for number in numbers if low <= number < high]
        if not span or span[0].number != low:
            raise JoinFailed(f"{language} {article}: raw.html has no entry {low} to start the article")
        ordered = len(span) == len(parts)
        if ordered and not order_contradicted(parts, span):
            joined = [(part, entry, "order") for part, entry in zip(parts, span)]
        else:
            if not ordered:
                matched = align_by_text(parts, span)
                left = [entry.number for entry in span if entry not in [e for _, e in matched]]
                raise JoinFailed(f"{language} {article}: {len(parts)} Aquifer entries, {len(span)} raw entries; "
                                 f"raw entries no Aquifer entry takes: {left}")
            joined = []
            for position, (part, entry) in enumerate(align_by_text(parts, span)):
                if entry is None:
                    raise JoinFailed(f"{language} {article}: entry {position + 1} of {len(parts)} matches no raw entry by text")
                joined.append((part, entry, "text"))
                by_order = span[position].number
                fallbacks.append({"language": language, "article": article, "position": position,
                                  "entry": entry.number, "byOrder": by_order, "moved": entry.number != by_order,
                                  "reason": "order contradicted", "aquiferEntries": len(parts), "rawEntries": len(span)})
        for part, entry, _ in joined:
            used.add(entry.number)
            if part.marked_entry is not None and (part.marked_entry != entry.number or part.marked_page != entry.page):
                raise JoinFailed(f"{language} {article}: the commented entry start says {part.marked_entry} "
                                 f"p. {part.marked_page}, the join gives {entry.number} p. {entry.page}")
        pairs.extend(joined)
    missing = [number for number in numbers if number not in used]
    if missing:
        raise JoinFailed(f"{language}: raw entries no Aquifer entry takes: {missing[:20]}")
    return pairs


def align_by_text(parts: List[Part], raw: List[RawEntry]) -> List[Tuple[Part, Optional[RawEntry]]]:
    """The assignment of parts to the article's raw entries with the
    greatest total pair_score, using only pairs scoring ALIGN_AT_LEAST; a
    part the best assignment leaves without such a pair gets None."""
    keys = [part_key(part) for part in parts]
    scores = [[pair_score(part, keys[i], entry) for entry in raw] for i, part in enumerate(parts)]
    assignment = best_assignment(scores, ALIGN_AT_LEAST)
    return [(part, raw[assignment[i]] if assignment[i] is not None else None) for i, part in enumerate(parts)]


def best_assignment(scores: List[List[float]], floor: float) -> List[Optional[int]]:
    """For each row, the column it takes in the assignment that pairs the
    most rows at or above floor and, among those, has the greatest total
    score (the Hungarian method on a padded square matrix); None where a
    row is left without a pair at or above floor."""
    rows = len(scores)
    columns = len(scores[0]) if rows else 0
    size = max(rows, columns)
    # A pair at or above floor earns a large bonus, so that pairing more
    # rows always beats a higher total on fewer.
    bonus = 1000.0
    cost = [[0.0] * size for _ in range(size)]
    for i in range(rows):
        for j in range(columns):
            if scores[i][j] >= floor:
                # Ties go to the pairing nearest Aquifer's order.
                cost[i][j] = -(bonus + scores[i][j]) + 1e-6 * abs(i - j)
    infinity = float("inf")
    u, v = [0.0] * (size + 1), [0.0] * (size + 1)
    owner, way = [0] * (size + 1), [0] * (size + 1)
    for i in range(1, size + 1):
        owner[0] = i
        j0 = 0
        least = [infinity] * (size + 1)
        visited = [False] * (size + 1)
        while True:
            visited[j0] = True
            i0, delta, j1 = owner[j0], infinity, 0
            for j in range(1, size + 1):
                if not visited[j]:
                    current = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if current < least[j]:
                        least[j], way[j] = current, j0
                    if least[j] < delta:
                        delta, j1 = least[j], j
            for j in range(size + 1):
                if visited[j]:
                    u[owner[j]] += delta
                    v[j] -= delta
                else:
                    least[j] -= delta
            j0 = j1
            if owner[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            owner[j0] = owner[j1]
            j0 = j1
    result: List[Optional[int]] = [None] * rows
    for j in range(1, size + 1):
        i = owner[j] - 1
        if i < rows and j - 1 < columns and scores[i][j - 1] >= floor:
            result[i] = j - 1
    return result


def plain_without_hebrew(part: Part) -> str:
    """The part's text with its Hebrew and other scripts blanked: comparable
    with raw_plain."""
    chars = list(part.text)
    for start, end, kind, *_ in part.spans:
        if kind in ("hebrew", "script"):
            for k in range(start, end):
                chars[k] = " "
    return "".join(chars)


# ---------------------------------------------------------------- the model

def make_key(number: int) -> str:
    key = f"BDB-{number}"
    if OLD_KEY.fullmatch(key):
        raise RefusedKey(f"{key} could equal an old key")
    return key


def check_keys(entries: Iterable[dict]):
    seen = {}
    for entry in entries:
        key = entry["key"]
        if OLD_KEY.fullmatch(key):
            raise RefusedKey(f"{key} could equal an old key")
        folded = key.casefold()
        if folded in seen:
            raise RefusedKey(f"{key} equals {seen[folded]} case-insensitively")
        seen[folded] = key


def headword_of(part: Part) -> Optional[str]:
    return next((part.text[s:e] for s, e, kind, *_ in part.spans if kind == "hebrew"), None)


def build(files: Dict[Tuple[str, str], bytes], manifest: dict) -> Tuple[dict, dict]:
    reader = Reader()
    raw_text = files[(RAW_SOURCE, RAW_PATH)].decode("utf-8")
    raw, raw_addenda = read_raw(raw_text, reader.report)
    entries, fallbacks, abbreviations = [], [], {}
    abbreviation_sources: Dict[str, List[str]] = {}
    doubts, headword_mismatches, page_mismatches, unlabelled = [], [], [], []
    pointing_differences: List[dict] = []
    for language, source_id in AQUIFER_SOURCES:
        contents = {path: data for (sid, path), data in files.items()
                    if sid == source_id and CONTENT_PATH.fullmatch(path)}
        if not contents:
            raise SourceChanged(f"{source_id}: no content files pinned")
        articles, abbreviation_articles, _front = reader.articles(language, contents)
        for article in abbreviation_articles:
            # A reader of its own, so the abbreviation list's markup does not
            # count in the entries' figures.
            record = Reader().read_abbreviation(article, f"{language} {article['content_id']}")
            record_id = record["id"]
            if record_id in abbreviations and abbreviations[record_id] != record:
                raise UnknownMarkup(f"{record_id}: differs between the Hebrew and Aramaic repositories")
            abbreviations[record_id] = record
            abbreviation_sources.setdefault(record_id, []).append(language)
        read_articles = []
        for article in articles:
            content_id = article["content_id"]
            where = f"{language} {content_id}"
            parts = []
            for index, blocks in enumerate(reader.segments(reader.article_tree(article, where), where)):
                for part in reader.read_segment(blocks, content_id, language, index, f"{where} #{index}"):
                    part.index = len(parts)
                    parts.append(part)
            reader.report[f"{language}.segments"] += sum(1 for p in parts if p.marked_entry is None)
            read_articles.append((content_id, parts))
        for part, raw_entry, how in join_language(language, read_articles, raw[language], fallbacks):
            if disagrees(part, raw_entry):
                doubts.append({"key": f"BDB-{raw_entry.number}", "joinedBy": how,
                               "similarity": round(similarity(part_key(part), raw_entry.latin), 3),
                               "aquiferStrongs": part.strongs, "rawStrongs": raw_entry.strongs})
            reader.report[f"join.{how}"] += 1
            reader.report["join.strongsCompared"] += bool(part.strongs and raw_entry.strongs)
            headword = headword_of(part)
            reader.report["entriesWithoutHeadword"] += headword is None
            entry = {"key": make_key(raw_entry.number), "entry": raw_entry.number, "page": raw_entry.page,
                     "article": part.article, "language": language, "headword": headword,
                     "strongs": part.strongs, "strongsPrinted": part.strongs_text,
                     "strongsOdd": part.strongs_odd, "strongsRunIn": part.strongs_run_in,
                     "text": part.text, "breaks": part.breaks, "spans": part.spans, "addenda": part.addenda}
            for addendum in part.addenda:
                if addendum["printedAt"] is None:
                    unlabelled.append(entry["key"])
                if skeleton(addendum["headword"]) != skeleton(headword):
                    headword_mismatches.append({"key": entry["key"], "entryHeadword": headword,
                                                "addendumHeadword": addendum["headword"],
                                                "printedAt": addendum["printedAt"]})
                elif pointed(addendum["headword"]) != pointed(headword):
                    pointing_differences.append({"key": entry["key"], "entryHeadword": headword,
                                                 "addendumHeadword": addendum["headword"],
                                                 "printedAt": addendum["printedAt"]})
            entries.append(entry)
    entries.sort(key=lambda entry: entry["entry"])
    check_keys(entries)
    # Where an addendum's pointing differs from its entry's, name the
    # entries within two printed pages whose headword it spells exactly: the
    # likelier home for it.
    for difference in pointing_differences:
        entry = next(e for e in entries if e["key"] == difference["key"])
        target = pointed(difference["addendumHeadword"])
        difference["entriesSpellingIt"] = [
            other["key"] for other in entries
            if other["key"] != entry["key"] and pointed(other["headword"]) == target
            and abs(int(other["page"]) - int(entry["page"])) <= 2]
    for entry, following in zip(entries, entries[1:] + [None]):
        for addendum in entry["addenda"]:
            if addendum["printedAt"] is None:
                continue
            page = int(addendum["printedAt"]["page"])
            last = int(following["page"]) if following else page
            if not int(entry["page"]) <= page <= last:
                page_mismatches.append({"key": entry["key"], "entryPage": entry["page"],
                                        "printedAt": addendum["printedAt"]})

    placed = [addendum for entry in entries for addendum in entry["addenda"]]
    raw_unplaced = unmatched_raw_addenda(raw_addenda, placed)
    hard_zeros = {
        "sourceMismatches": 0,  # read_pinned stops on the first
        "unknownMarkup": 0,  # the Reader stops on the first
        "entriesUnkeyedOrUnjoined": sum(1 for e in entries if not e["key"] or e["entry"] is None or not e["page"]),
        "duplicateKeys": len(entries) - len({e["key"].casefold() for e in entries}),
        "addendaUnplaced": reader.report["addenda"] - len(placed),
    }
    if any(hard_zeros.values()):
        raise JoinFailed(f"hard zeros not met: {hard_zeros}")
    report_counts = dict(sorted(reader.report.items()))
    report_counts.update({
        "entries": len(entries),
        "entries.hebrew": sum(1 for e in entries if e["language"] == "hebrew"),
        "entries.aramaic": sum(1 for e in entries if e["language"] == "aramaic"),
        "abbreviations": len(abbreviations),
        "addendaPlaced": len(placed),
        "joinFallbacks": len(fallbacks),
        "joinDoubts": len(doubts),
        "addendumHeadwordMismatches": len(headword_mismatches),
        "addendumPointingDifferences": len(pointing_differences),
        "addendumPageMismatches": len(page_mismatches),
        "addendaWithoutLabel": len(unlabelled),
        "rawAddendaNotPlacedByAquifer": len(raw_unplaced),
    })
    metadata = {}
    for language, source_id in AQUIFER_SOURCES:
        meta = json.loads(files[(source_id, "eng/metadata.json")].decode("utf-8"))
        metadata[language] = {"resourceVersion": meta["resource_metadata"]["version"],
                              "licence": meta["resource_metadata"]["license_info"]["licenses"]}
    model = {
        "description": "BibleAquifer's CC0 Brown-Driver-Briggs read into a source model "
                       "(scripts/bdb_aquifer_source.py). Entry numbers and pages from jcuenod/BDB raw.html.",
        "sources": [{key: source[key] for key in ("id", "repository", "tag", "commit") if key in source}
                    for source in manifest["sources"]],
        "aquiferMetadata": metadata,
        "entries": entries,
        "abbreviations": [dict(abbreviations[key], repositories=abbreviation_sources[key])
                          for key in sorted(abbreviations, key=lambda k: int(k.split(".")[1]))],
    }
    report = {
        "hardZeros": hard_zeros,
        "counts": report_counts,
        "joinFallbacks": fallbacks,
        "joinDoubts": doubts,
        "addendumHeadwordMismatches": headword_mismatches,
        "addendumPointingDifferences": pointing_differences,
        "addendumPageMismatches": page_mismatches,
        "addendaWithoutLabel": unlabelled,
        "rawAddendaNotPlacedByAquifer": raw_unplaced,
        "strayMarkup": reader.markers,
    }
    return model, report


def without_label(text: str) -> str:
    """The text after a leading "Page 3:b." label: the label is compared as
    a label, not as letters."""
    label = ADDENDUM_LABEL.match(text)
    return text[label.end():] if label else text


def probes_in_order(probes: List[str], text: str) -> int:
    """How many probes occur in text one after another, each after the end
    of the last found: one excerpt cannot count for two probes."""
    found, position = 0, 0
    for probe in probes:
        at = text.find(probe, position)
        if at >= 0:
            found += 1
            position = at + len(probe)
    return found


def near(label: Optional[str], other: Optional[str]) -> bool:
    """Labels within a printed page of each other: an unlabelled
    continuation takes the label before it, which in Aquifer's entry order
    and raw.html's page order need not be the same one."""
    if not label or not other:
        return False
    return abs(int(label.split(":")[0]) - int(other.split(":")[0])) <= 1


def inherit_labels(labels: List[Optional[str]]) -> List[Optional[str]]:
    """Each label, or for an unlabelled paragraph ("— ...", continuing the
    one before) the last label before it."""
    out, last = [], None
    for label in labels:
        last = label or last
        out.append(last)
    return out


def unmatched_raw_addenda(raw_addenda: List[dict], placed: List[dict]) -> List[dict]:
    """raw.html's Addenda et Corrigenda paragraphs that no Aquifer addendum
    carries. A paragraph is carried by one Aquifer addendum holding at
    least half of its Latin letters in runs of PROBE; one with fewer letters
    than that must occur whole in an Aquifer addendum printed within a page
    of it (labels carried over to unlabelled continuations in both). A diagnostic only: raw.html's text is never copied, and the report
    names each paragraph by raw entry number and printed label."""
    keys = [latin_key(without_label(plain_without_hebrew(Part("", "", 0, text=a["text"], spans=a["spans"]))))
            for a in placed]
    placed_labels = inherit_labels([f"{a['printedAt']['page']}:{a['printedAt']['column']}" if a["printedAt"] else None
                                    for a in placed])
    raw_labels = inherit_labels([a["label"] for a in raw_addenda])
    out = []
    for addendum, label in zip(raw_addenda, raw_labels):
        key = addendum["latin"]
        if len(key) >= PROBE:
            probes = [key[i:i + PROBE] for i in range(0, len(key) - PROBE + 1, PROBE)]
            if len(key) % PROBE:
                probes.append(key[-PROBE:])
            carried = any(probes_in_order(probes, other) * 2 >= len(probes) for other in keys)
        else:
            carried = bool(key) and label is not None and any(
                key in other and near(other_label, label) for other, other_label in zip(keys, placed_labels))
        if not carried:
            out.append({"rawEntry": addendum["entry"], "continuation": addendum["continuation"],
                        "label": addendum["label"], "printedAt": label})
    return out


# ---------------------------------------------------------------- output

def encode_json(value, compact: bool = False) -> bytes:
    if compact:
        return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    return (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def write_atomically(path: Path, data: bytes):
    """Write a temporary file beside the target, flush it to disk, then move
    it onto the target's name. On failure only that temporary file goes."""
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        if os.path.lexists(temporary):
            os.unlink(temporary)
        raise


def write_output(out: Path, model: dict, report: dict):
    """The model first, the report last: the report records the model's
    SHA-256, so a report beside another run's model shows it."""
    out.mkdir(parents=True, exist_ok=True)
    model_bytes = encode_json(model, compact=True)
    write_atomically(out / MODEL_FILE, model_bytes)
    write_atomically(out / REPORT_FILE, encode_json({"modelSha256": hashlib.sha256(model_bytes).hexdigest(), **report}))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sources", type=Path, default=SOURCE_ROOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--report", action="store_true", help="print the report's counts")
    args = parser.parse_args(argv)
    try:
        manifest = fetcher.load_manifest(args.sources / "manifest.json")
        model, report = build(read_pinned(args.sources, manifest), manifest)
        write_output(args.output, model, report)
    except (SourceModelError, fetcher.SourceMismatch) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.output}")
    if args.report:
        for key, value in report["counts"].items():
            print(f"  {key}: {value:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
