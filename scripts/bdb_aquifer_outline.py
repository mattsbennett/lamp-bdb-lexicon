#!/usr/bin/env python3
"""The outline of a BDB entry's senses on the BibleAquifer text, proved from
its printed labels, and the audit of it (item 5 of the rebuild).

An audit only: the lexicon stays one sense per entry, and nothing here is
written into it. It reads the source model (outputs/bdb_aquifer/
source_model.json) for the bold and italic runs, and the lexicon item 3
writes (bdb_lexicon.json) for each entry's text and flat annotations, and
writes outputs/bdb_aquifer/outline_audit.json.

BDB prints a sense's subdivisions under labels: a verb's stems (Qal, Niph.,
...), roman numerals, arabic numbers, bold letters, bracketed numbers
"(1)", italic letters in brackets "(a)" and Greek letters. The Aquifer text
is one run-on paragraph per entry (a printed paragraph that starts a line is
the only layout kept), so nothing marks where a sense starts: every label is
judged from its words, its series and the syntax round it.

  - sense: the first of its series under the open parent, or a later one
    (the next, or one past a printed gap, which is kept and counted), with
    its own text or senses under it;
  - reference: a citation of a sense, whose words stay text: right after a
    cross-reference link, an open bracket or a cue word (v., cf., sub,
    exc., comp., vid., see; not supr. or infr., which end a citation:
    "v. infr. Pi. Pf.", "v. בֹּכִים infr. Pi."), a stem named in a sentence
    ("to expl. Hiph.", "Kt perhaps intends Pu. Pt.", "only Qal or Hiph.",
    "Jb 7:8 is Qal Pt."; "Inf. abs. Pi‘lēl" is a print reading), followed by ")", "]", supr.,
    infr., above or below,
    inside brackets (a dash straight before a label closes them), a repeat
    after a cue or a function word, a repeat, step back or orphan right
    after a Hebrew word ("= שַׁמּוּעַ 3."), a gap mid-clause ("noun, 10."),
    or with no text of its own;
  - unsettled: a repeat, a step back, or a series starting past its first,
    with no reference syntax. It stays text, and holds later labels of its
    rank and below until a label above it is proved. Ambiguous means
    unsettled, which keeps the entry flat;
  - text: never a label: a bare bold number or letter (no period; a cited
    sense, "(= **1** supr.)"), a label run into one, a roman numeral before
    a headword, a part of speech, a stem in the head's part of speech
    ("vb. Pi."; one that may head its own section holds the entry flat:
    see outline()), a bracketed "(a)" the print reads as
    the gloss's article ("n.f. (a) possession": PRINT_READINGS), an
    inline stem that does not
    head its forms, a letter
    counting a stem's forms ("Impf. rarely a.", "b. (629 t.)"), and a lone
    label mid-clause, with neither the value before it earlier nor the
    value after it later ("v. sub חנך. p. 335", "WeHeid. (2), 126").

The bold-run tokeniser splits each run into its words: a part of speech
fused with a label ("n.pr.m. 1.") goes to the text before, the label is
judged ("n.pr.m.1.", "n. pr. m 1.": the gender's period lost); two labels
in one run ("1. a.", "Hiph. 1.", "Hiph. A.") are one double label when each
later part opens its series ("2. m." is a sense and a part of speech);
a period printed just outside the bold belongs to the label. A lone "f.",
"m.", "n." or "s." is a letter label only where its series goes on to it,
and otherwise a part of speech.

The free-rank series open one level below the sense open where they are
printed: capitals A., B. ...; bracketed numbers (1), (2) ...; and Greek
letters, opened by a printed α, "(α)" or "α.", or by an italic "(a)" that
"(β)" follows (BDB's (α) read as (a)). A series restarting at 1. right
after "—" makes its earlier members a summary list, text of the parent. A
repeated stem is a mention. A restart at 1. right after one stem left as
inline text proves that stem a heading. Before the first sense, a bracket
spanning labels is an etymology's own numbering unless it is still open at
the line's end. A note after the outline ("Note.—", "Note 2.—") opens an
unlabelled paragraph at the top ("¶"), unless the next label goes on with
the outline.

Correction candidates are applied in the tree, listed, and keep the entry
flat until confirmed against the print (the eligibility predicate):
"(I)" for "(1)"; a roman "I." or a letter "l." where the arabic series goes
on with 2., a "1." between "k." and "m." (l.), and a "1." followed by
another "1." with "II." later (I.); a bare bold number or letter that its
series goes on to at a clause's start (the period missing); a label read
inside a bracket that stays open past the next label of its rank (the
bracket lost); a plain "1.", "a." or "I." after a dash with the bold 2.
next, and a plain stem after a dash before its forms, in an entry whose
stems are bold (the bold lost); a Hebrew letter for a letter label
("a. … ב: be set apart"); a Greek "(χ)" the print reads as "(c)"
(PRINT_READINGS). The listing shows a corrected label as read
("1" for "l."). (α) against (a) and italic letters where the print has bold
are listed, not applied.

The reading gate (reading_gate, sources/bdb_aquifer/confirmed_outlines.json)
picks the eligible entries that nest: not missing printed text (supplements.json)
nor held by a reader's disagreement;
single-level with no unlabelled paragraph (the read sample of 100 stands for
them) or with the outline a reader confirmed; with the stem starts a reader
confirmed if they were routed; no deeper than a 3.0 tree. A confirmation the
parser no longer matches is listed (confirmedChanged), never dropped quietly.

Each sense's depth is how many senses are open above it, not its rank.
Addenda are their own senses in the lexicon and stay out of the outline.

Usage:
    python3 scripts/bdb_aquifer_outline.py [--model ...] [--lexicon ...] [--scan-results DIR]
"""

import argparse
import bisect
import copy
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
OUTPUT = REPOSITORY_ROOT / "outputs/bdb_aquifer"
MODEL_FILE = OUTPUT / "source_model.json"
LEXICON_FILE = OUTPUT / "bdb_lexicon.json"
AUDIT_FILE = "outline_audit.json"
GLOSSES_FILE = REPOSITORY_ROOT / "sources/bdb_aquifer/confirmed_heads.json"   # bdb_aquifer_gloss.CONFIRMED
OPEN_SCRIPTURES = REPOSITORY_ROOT / "sources/openscriptures"

# Ranks. A free-rank sense (capital, bracketed number) takes its parent's
# rank and a fraction when it opens; these are the parts' nominal ranks.
STEM, CAPITAL, ROMAN, ARABIC, LETTER, NUMBERED, PAREN, GREEK = 0, 0.5, 1, 2, 3, 3.5, 4, 5
KINDS = {"stem": STEM, "capital": CAPITAL, "roman": ROMAN, "arabic": ARABIC, "letter": LETTER,
         "numbered": NUMBERED, "paren": PAREN, "greek": GREEK}
RANK_NAMES = {rank: kind for kind, rank in KINDS.items()}
FREE_RANKS = {"capital": 0.25, "numbered": 0.5}
ROOT_RANK, PARAGRAPH, NEVER_PARENT = -2, -1, 99
# A note after the outline ("Note.—", "Note 2.—"): a paragraph of the entry's own.
NOTE = re.compile(r"Note(?:\s+(?:[IV]+|\d+))?\.(?=\s|[—–])")
# Through π: no series in BDB runs further, and a lone φ or χ is a misread θ.
GREEK_LETTERS = "αβγδεζηθικλμνξοπ"

# The stems as Aquifer's bold runs spell them, each by the stem it names
# (so a repeat is seen): letters only, accents, ‘ and ï (a misread ‘) off.
STEMS = {
    "qal": "qal", "oal": "qal", "qa": "qal",
    "niph": "niphal", "ni": "niphal", "nithp": "nithpael",
    "pi": "piel", "pie": "piel", "piel": "piel", "pu": "pual", "pual": "pual", "paul": "pual",
    "hiph": "hiphil", "hiphp": "hiphil", "hilph": "hiphil", "hoph": "hophal",
    "hithp": "hithpael", "hitph": "hithpael", "hitp": "hithpael", "hithpa": "hithpael",
    "hithpe": "hithpeel", "hothp": "hothpaal",
    "pe": "peal", "pa": "pael", "haph": "haphel", "hephal": "haphel", "hêphal": "haphel",
    "peil": "peil", "pealal": "pealal",
    "pilp": "pilpel", "pilpel": "pilpel", "palp": "palpel", "polp": "polpal",
    "po": "poel", "poel": "poel", "poeel": "poel", "poiel": "poel", "poi": "poel", "poal": "poal",
    "pol": "polel", "poil": "polel", "polel": "polel", "poilel": "polel", "poile": "polel", "poleel": "polel",
    "polal": "polal", "poilal": "polal", "poolal": "polal",
    "pil": "pilel", "pilel": "pilel", "piilel": "pilel", "pilil": "pilel", "pail": "palel", "palel": "palel",
    "pul": "pulal",
    "hithpo": "hithpoel", "hithpol": "hithpolel", "hithpoil": "hithpolel", "hithpoilel": "hithpolel",
    "hithpoleel": "hithpolel", "hithpalp": "hithpalpel", "hithpalel": "hithpalel",
    "tiph": "tiphel", "shaph": "shaphel", "ishtaph": "ishtaphal", "ithpa": "ithpaal", "ithpe": "ithpeel",
    "ethpol": "ethpolel",
}
# A stem's full name names it too ("Hithpo‛lel" in Open Scriptures).
STEMS.update({name: name for name in set(STEMS.values())})
# Words BDB opens a stem's forms with (italic in Aquifer); one bracketed
# aside may come between ("Pi. (chiefly in poetry) Pf."), or a count.
FORM_WORDS = re.compile(r"\s*(?::\s*\d+\s*)?(?:\([^()]*\)\s*)?(?:(?:only|once|chiefly|rarely|late)\s+)?"
                        r"(?:Pf|Impf|Pt|Inf|Imv|Juss|Coh|Perf|Part)\b"
                        # or a person and number: "Hithp. 2 ms.", "Qal 3 fs. sf."
                        r"|\s*[123]\s?(?:[mfc]\.?\s?(?:s|pl)|[mfc]s|[mfc]pl|s|pl)\.")
# Parts of speech, as the bold runs print them ("n.pr.m.", "adj. gent.",
# "n.[m.]", "vb. denom."). A lone "m.", "f.", "n." or "s." is also a letter.
POS_WORDS = (
    "n", "m", "f", "pr", "loc", "gent", "adj", "vb", "adv", "prep", "conj", "subst", "interj", "coll", "denom",
    "pl", "du", "terr", "div", "fl", "flum", "mont", "font", "urb", "verb", "verbal", "pron", "num", "part",
    "abstr", "abst", "demonstr", "intens", "interrog", "interr", "ord", "ordin", "indecl", "comm", "quadril",
    "emph", "indef", "rel", "exclam", "sg", "mpl", "fpl", "fem", "dei", "divin", "acc", "accus", "cstr", "abs",
    "unit", "pt", "inf", "impf", "perf", "hypoth", "s", "mp", "fp", "prm", "p", "r", "v", "b", "Pers", "Plur",
    "Interrog", "Interj", "Pron", "Prep", "Denom", "pers", "et", "gentil",
)
POS_CHUNK = re.compile(r"[\[(]?(?:(?:" + "|".join(sorted(POS_WORDS, key=len, reverse=True))
                       + r")\.?[\[\]()]*)+[,:;.]*")
AMBIGUOUS_LETTERS = {"f", "m", "n", "s"}
LABEL_CHUNKS = (
    ("roman", re.compile(r"(?:I{1,3}|IV|VI{0,3}|IX|X)\.")),
    ("capital", re.compile(r"[A-H]\.")),
    ("arabic", re.compile(r"\d{1,2}\.")),
    ("letter", re.compile(r"[a-z]\.")),
)
BARE_CHUNK = re.compile(r"(?:\d{1,3}|[a-z]|I{1,3}|IV|VI{0,3})[,;:)]*")
FUSED_LABELS = re.compile(r"((?:I{1,3}|IV|VI{0,3}|\d{1,2})\.)([a-z]\.)")

# The citation syntax. Cue words as printed, right before a label.
CITED_AFTER = re.compile(r"(?:(?<![\w.])(?:v|cf|comp|vid|sub|exc|see|so|in)\.?)"
                         r"\s*(?:also\s+|sub\s+|further\s+|esp\.\s+)?$")
# A cue and the Hebrew word it cites, a stem straight after naming that
# word's stem ("v. ירה Hiph. Pt.", BDB-5637; "v. חָוַק Qal Inf.", BDB-2973).
# Not past "infr." or "supr." ("v. בֹּכִים infr. Pi. Pt." heads a section).
CITED_WORD_AFTER = re.compile(r"(?<![\w.])(?:v|cf|vid|sub|see)\.?\s+(?:[IVX]+\.\s*)?\[?[\u0590-\u05FF´\-־]+\]?\s*$")
REFERENCE_AFTER = re.compile(r"\s*(?:[)\]]|(?:supr|infr)\.|above\b|below\b)")
# A cue in the clause before (no punctuation between): a repeat or step back
# after it is cited.
REFERENCE_BEFORE = re.compile(r"(?<![\w.])(?:v|cf|comp|vid|sub|see|as|so|under)\.?\s[^.;()\[\]—]{0,30}$")
# A stem after a cue, or one named in a sentence ("to expl. Hiph.", "Kt
# perhaps intends Pu. Pt.", "only Qal or Hiph."), is mentioned.
STEM_CUES = re.compile(r"(?<![\w.])(?:(?:v|cf|comp|vid|sub|see|exc|as|so|of|than|like|with|in|expl)\.?"
                       r"|(?:or|is|explain|intends?|supposed|probably))\s*(?:also\s+)?$")
FUNCTION_WORD = re.compile(r"(?:\b(?:as|and|or|of|in|to|with|whether|either|both|than|from|like|quod|at|on|by)|[=&,])\s*$")
FREQUENCY_BEFORE = re.compile(r"(?<![\w.])(?:Pf|Impf|Pt|Inf|Imv|cstr|abs)\.\s+(?:rarely|usually|usu\.)$")
FREQUENCY_AFTER = re.compile(r"\s*\(\d+\s?t\.\)")
HEBREW_NEXT = re.compile(r"\s*\[?[א-ת]")
CLAUSE_END = (".", ";", ":", "—", "–", "†", "\n")
DIVISION = re.compile(r"[;.:)]\s?—")


# Readings of single places that no rule of the parser can tell apart, each
# checked against the 1906 print (page given), keyed by entry and pinned by
# a passage that must occur exactly once in the entry's text: "article", a
# bracketed "(a)" that is the gloss's article, not a label ("n.f. (a)
# possession"); "(c)", a Greek "(χ)" printed as the letter "(c)"; "mention",
# a bold stem that names a form, not a heading ("Inf. abs. Pi‘lēl");
# "spelling", a stem heading the print spells as the digital text does,
# though the print seldom spells it so (stemSpellings: "Qal.", "Pôl‘el").
PRINT_READINGS = {
    "BDB-472": [{"context": "(χ) in poetry", "label": "(χ)", "reading": "(c)", "page": 39}],
    "BDB-1734": [{"context": "RV;—Qal. Pf.", "label": "Qal.", "reading": "spelling", "page": 158}],
    "BDB-3214": [{"context": "n.pl. (a) fifty", "label": "(a)", "reading": "article", "page": 332}],
    "BDB-4189": [{"context": "n.f. (a) possession", "label": "(a)", "reading": "article", "page": 440}],
    "BDB-7486": [{"context": "n.pl.indecl. (a) twenty", "label": "(a)", "reading": "article", "page": 797}],
    "BDB-7895": [{"context": "Inf. abs. Pi‘lēl (Ges", "label": "Pi‘lēl", "reading": "mention", "page": 831}],
    "BDB-9423": [{"context": "). Pôl‘el meditate", "label": "Pôl‘el", "reading": "spelling", "page": 967}],
}


def apply_print_readings(key: str, text: str, labels: List["Label"]) -> List["Label"]:
    """The labels with the entry's print readings applied (see
    PRINT_READINGS); a passage not found exactly once stops the run."""
    for reading in PRINT_READINGS.get(key, ()):
        hits = [match.start() for match in re.finditer(re.escape(reading["context"]), text)]
        if len(hits) != 1:
            raise ValueError(f"{key}: the print reading's passage {reading['context']!r} occurs {len(hits)} times")
        at = hits[0] + reading["context"].index(reading["label"])
        if reading["reading"] == "spelling":
            continue                    # read by outline()'s stemSpellings
        if reading["reading"] in ("article", "mention"):
            labels = [label for label in labels if label.anchor != at]
        elif reading["reading"] == "(c)":
            label = Label([Part("paren", reading["label"], at + 1, at + 2, value=3)], "plain")
            label.correction = "Greek χ for c"
            labels = sorted(labels + [label], key=lambda label: (label.anchor, label.start))
        else:
            raise ValueError(f"{key}: unknown print reading {reading['reading']!r}")
    return labels


# A verb's opening part of speech and the stem word after it ("vb. Pa.",
# "vb. denom. Pi.", "vb. Qal"), bold or not; only part-of-speech words
# between ("vb. cf. Qal" cites).
OPENING_VERB = re.compile(r"(?<![\w.])vb\.")
OPENING_STEM = re.compile(r"(?:[^\S\n]*(?:denom|quadril|intens|caus)\.)*[^\S\n]*([A-Z][^\s.,;:()\[\]]*\.?)")
# A stem straight after the headword ("† 1. [שִׁלֵּשׁ]Pi. denom.").
# Stems the print abbreviates, always with a period ("Niph.", "Pō‘.",
# "Hithpo‘l."; by STEMS key, so a stem cut off after its ‘ or ’, "Pe‘" of a
# split "Pe‘ al‘ al" in BDB-3195, is one without its period), and
# misreadings of a stem's spelling: a digit or "ï" for a letter or "‘"
# ("Pie1", "Poïlel" for "Po‘lel"), "(" for "‘" ("Hithpo(el"), "‘" after the
# l or e of a Po‘lel or Po‘el ("Pôl‘el", BDB-9423; "Poe‘l", BDB-3251; "Poe‘ēl",
# BDB-10368), "Qal" with a
# period, which the print never gives it, and the misread spellings STEMS
# reads ("Oal", "Paul", "Hitph.", "Hilph.", "Hithpō‘leēl" for "Hithpō‘lēl",
# BDB-8992).
ABBREVIATED_STEM_KEYS = frozenset((
    "haph", "hiph", "hithp", "hithpa", "hithpalp", "hithpe", "hithpo", "hithpol", "hoph", "hothp", "ithpa", "ithpe",
    "ishtaph", "niph", "nithp", "pa", "palp", "pe", "pi", "pil", "pilp", "po", "pol", "polp", "pu", "pul", "shaph",
    "tiph"))
STEM_MISREAD = re.compile(r"[0-9ï(]|^Qal\.$|^(?:Hith)?P[oōô][le][‘’]")
MISREAD_STEM_KEYS = frozenset(("oal", "qa", "pie", "paul", "hiphp", "hilph", "hitph", "poolal", "poleel",
                               "hithpoleel"))
# A stem word anywhere in the text, bold or not, in brackets or not, or run
# on to a capital abbreviation before it ("NHPi.", BDB-8283; no stem spelling
# has a capital inside it).
STEM_WORD = re.compile(r"(?:(?<![\w‘’])|(?<=[A-Z]))[A-Z][^\sA-Z.,;:()\[\]/—–-]*\.?")
# What follows a stem that starts its section: its forms, with their
# period ("Pf.", "Impf.", "pf."; not the gloss "Part the waters") or
# its first sense ("1.", "a.", "I.").
SECTION_START = re.compile(r"(?:" + FORM_WORDS.pattern + r")(?:(?<=\.)|\.)"
                           r"|\s*(?:pf|impf|pt|inf|imv|juss|coh)\.(?=\s)|\s*(?:1|a|I)\.(?=\s)")
# A cue before the opening "vb.", sentence-initial too ("Cf. vb. Niph.").
OPENING_CITED = re.compile(CITED_AFTER.pattern, re.IGNORECASE)
HEADWORD_STEM = re.compile(r"\s*[†‡]?\s*(?:\d+\.|[IVX]+\.)?\s*\[?[\u0590-\u05FF\s\-־]+\]?(?::\d+)?\s*"
                           r"([A-Z][^\s.,;:()\[\]]*\.?)")


def bracket_depth(text: str, position: int) -> Tuple[int, int]:
    """Where bracket counting starts before a position, and the depth there,
    as the parser counts brackets (depth_at): from the line's start or the
    last division (";—"), which no bracket spans, any closer closing the
    innermost opener."""
    since = max([text.rfind("\n", 0, position) + 1]
                + [division.end() for division in DIVISION.finditer(text, 0, position)][-1:])
    depth = 0
    for char in text[since:position]:
        depth = depth + 1 if char in "([" else max(0, depth - 1) if char in ")]" else depth
    return since, depth


def cue_window(prior: str) -> str:
    """Where a stem's cue is looked for: the last 24 characters before it,
    within its printed line (a paragraph ending "Inf. abs." cues nothing in
    the next)."""
    return prior[-24:].rsplit("\n", 1)[-1]


def normalised_stem(word: str) -> Optional[str]:
    """The stem a bold word names, or None: accents, ‘ and ï off."""
    if not word or not word[0].isupper():
        return None
    return STEMS.get(stem_key(word))


def stem_key(word: str) -> str:
    """A stem word as STEMS keys it: letters only, accents, ‘ and ï off,
    subscript letters read as letters ("Pₑ‘îl" as "Pe‘îl")."""
    letters = unicodedata.normalize("NFKD", word.rstrip(".,;:").replace("ï", "i"))
    return re.sub(r"[^a-z]", "", "".join(c for c in letters if not unicodedata.combining(c)).lower())


def roman_to_int(roman: str) -> int:
    values = {"I": 1, "V": 5, "X": 10}
    total, previous = 0, 0
    for char in reversed(roman):
        value = values[char]
        total += -value if value < previous else value
        previous = max(previous, value)
    return total


def part_value(kind: str, printed: str):
    core = printed.strip("().")
    if kind == "stem":
        return normalised_stem(printed)
    if kind == "roman":
        return roman_to_int(core)
    if kind in ("arabic", "numbered"):
        return 1 if core == "I" else int(core)
    if kind == "capital":
        return ord(core) - ord("A") + 1
    if kind == "greek":
        return GREEK_LETTERS.index(core) + 1
    return ord(core) - ord("a") + 1


class Part:
    """One printed label: its kind, value, the text as printed (with its
    brackets or the period just outside the bold), where it is."""

    def __init__(self, kind, printed, start, end, value=None):
        self.kind, self.printed, self.start, self.end = kind, printed, start, end
        self.rank = KINDS[kind]
        self.value = part_value(kind, printed) if value is None else value
        self.bracketed = printed.startswith("(")

    @property
    def anchor(self):
        return self.start - 1 if self.bracketed else self.start

    @property
    def after(self):
        return self.end + 1 if self.bracketed else self.end


class Label:
    """A label: one or more parts in falling rank ("1. a.", "Hiph. 1.")."""

    def __init__(self, parts, source="bold", never=None):
        self.parts = list(parts)
        self.source = source        # bold, italic or plain
        self.never = never          # why it can't be a label, if it can't
        self.ambiguous = False      # a lone f., m., n. or s.: a letter only where its series goes on to it
        self.after_pos = False      # printed after a part of speech in the same run ("n.pr.m. 1.")
        self.stem_in_head = False   # a stem in the head's part of speech ("vb. Pi.")
        self.correction = None      # a correction candidate applied: what it is
        self.bare = False           # a bare bold number or letter (no period)

    @property
    def start(self):
        return self.parts[0].start

    @property
    def end(self):
        return self.parts[-1].end

    @property
    def anchor(self):
        return self.parts[0].anchor

    @property
    def after(self):
        return self.parts[-1].after

    @property
    def printed(self):
        return " ".join(part.printed for part in self.parts)


def chunk_kind(chunk: str) -> str:
    if normalised_stem(chunk):
        return "stem"
    for kind, pattern in LABEL_CHUNKS:
        if pattern.fullmatch(chunk):
            return kind
    if BARE_CHUNK.fullmatch(chunk):
        return "bare"
    if POS_CHUNK.fullmatch(chunk) and not re.fullmatch(r"[a-z]\.", chunk):
        return "pos"
    return "word"


def bold_labels(text: str, start: int, end: int, counts: Counter) -> List[Label]:
    """The labels in one bold run (see the module's notes)."""
    chunks = []
    for match in re.finditer(r"\S+", text[start:end]):
        word, at = match.group(), start + match.start()
        fused = FUSED_LABELS.fullmatch(word)
        pos_then_letter = re.fullmatch(r"((?:[a-z]+\.)+)([a-z]\.)", word)
        pos_then_number = re.fullmatch(r"((?:[a-z]+\.)+)(\d{1,2}\.)", word)
        if pos_then_number and all(piece in POS_WORDS for piece in pos_then_number.group(1).split(".")[:-1]):
            # "n.pr.m.1.": a part of speech run into the first sense.
            chunks += [(pos_then_number.group(1), at), (pos_then_number.group(2), at + len(pos_then_number.group(1)))]
            counts["tokens.partOfSpeechRunIntoNumber"] += 1
        elif pos_then_letter and pos_then_letter.group(2)[0] not in POS_WORDS and all(
                piece in POS_WORDS for piece in pos_then_letter.group(1).split(".")[:-1]):
            # "m.a.": a part of speech run into the letter after it.
            chunks += [(pos_then_letter.group(1), at), (pos_then_letter.group(2), at + len(pos_then_letter.group(1)))]
            counts["tokens.partOfSpeechRunIntoLetter"] += 1
        elif fused:
            chunks += [(fused.group(1), at), (fused.group(2), at + len(fused.group(1)))]
            counts["tokens.fusedLabels"] += 1
        else:
            chunks.append((word, at))
    kinds = [chunk_kind(word) for word, _ in chunks]
    # A lone letter that is also a part of speech is one where another part
    # of speech stands beside it in the run.
    for index, (word, _) in enumerate(chunks):
        if kinds[index] == "letter" and word[0] in AMBIGUOUS_LETTERS and "pos" in kinds:
            kinds[index] = "pos"
        elif kinds[index] == "bare" and word.rstrip(",;:") in AMBIGUOUS_LETTERS and "pos" in kinds[:index]:
            # "n. pr. m 1.": the gender's period lost.
            kinds[index] = "pos"
            counts["tokens.partOfSpeechWithoutPeriod"] += 1
    # A period just outside the bold ("**d**." for "d."): the last chunk, bare.
    if chunks and kinds[-1] in ("bare", "stem") and text[end:end + 1] == "." and re.fullmatch(
            r"\d{1,2}|[a-z]|I{1,3}|IV|VI{0,3}|[A-Z]\S*", chunks[-1][0]) and not chunks[-1][0][-1:] in ",;:":
        word, at = chunks[-1]
        if kinds[-1] == "bare":
            kinds[-1] = "roman" if re.fullmatch(r"[IVX]+", word) else "arabic" if word.isdigit() else "letter"
        chunks[-1] = (word + ".", at)
        counts["tokens.periodOutsideBold"] += 1
    labels: List[Label] = []
    parts: List[Part] = []
    touched = False
    seen_pos = False
    first_label_of_run = True

    def close(touching_after: bool):
        nonlocal first_label_of_run
        if parts:
            label = Label(list(parts), "bold", never="run into a bare number" if touched or touching_after else None)
            label.after_pos = seen_pos
            if label.parts[0].kind == "stem" and seen_pos and first_label_of_run:
                label.stem_in_head = True
            if (len(label.parts) == 1 and label.parts[0].kind == "letter"
                    and label.parts[0].printed[0] in AMBIGUOUS_LETTERS):
                label.ambiguous = True
            labels.append(label)
            first_label_of_run = False
            parts.clear()

    previous_end = None
    for index, ((word, at), kind) in enumerate(zip(chunks, kinds)):
        adjacent = previous_end is not None and not text[previous_end:at].strip()
        if kind in ("stem", "roman", "capital", "arabic", "letter"):
            part = Part(kind, word if kind != "stem" else word.rstrip(",;:"), at,
                        at + len(word if kind != "stem" else word.rstrip(",;:")))
            # A label's later parts each open their series ("1. a.", "Hiph. 1."):
            # "2. m." is a sense and a part of speech.
            if not (parts and adjacent and part.rank > parts[-1].rank and part.kind != "stem" and part.value == 1):
                close(False)
                touched = adjacent and index > 0 and kinds[index - 1] == "bare"
            parts.append(part)
        else:
            close(kind == "bare" and adjacent)
            touched = False
            if kind == "pos":
                seen_pos = True
            if kind == "bare":
                # A bare number, letter or roman alone (no period): a cited sense.
                core = word.rstrip(",;:)")
                kind_of = ("arabic" if core.isdigit() else "letter" if re.fullmatch(r"[a-z]", core)
                           else "roman" if re.fullmatch(r"I{1,3}|IV|VI{0,3}", core) else None)
                bare = Label([Part(kind_of, core + ".", at, at + len(core))]
                             if kind_of and not re.fullmatch(r"\d{3}", core) else [], "bold", never="bare number")
                if bare.parts:
                    bare.bare = True
                    bare.parts[0].printed = word.rstrip(",;:)")
                    labels.append(bare)
        previous_end = at + len(word)
    close(False)
    return labels


class Sense:
    def __init__(self, kind, rank, start, label=None, value=None, record=None, part_kind=None):
        self.kind, self.rank, self.start, self.label, self.value = kind, rank, start, label, value
        self.record, self.part_kind = record, part_kind
        self.display = None     # a correction candidate's reading ("1." for "l."), for the listing
        self.children = []
        self.parent = None

    def add(self, child):
        if isinstance(child, Sense):
            child.parent = self
        self.children.append(child)
        return child

    def labelled(self, rank=None):
        return [child for child in self.children if isinstance(child, Sense) and child.kind == "label"
                and (rank is None or child.rank == rank)]

    def senses(self):
        return [child for child in self.children if isinstance(child, Sense)]

    def listing(self):
        name = (self.display or self.label).strip(".") if self.kind == "label" else {"head": "0",
                                                                                     "paragraph": "¶"}[self.kind]
        inner = " ".join(child if isinstance(child, str) else child.listing() for child in self.children)
        return f"{name} [{inner}]" if inner else name

    def tree(self):
        node = {"label": self.label, "start": self.start, "kind": self.part_kind or self.kind}
        if self.display:
            node["read"] = self.display
        children = [child.tree() for child in self.senses()]
        if children:
            node["senses"] = children
        return node


def entry_text(entry: dict) -> str:
    """The entry's text as the lexicon has it: each printed paragraph after
    the first starts a line (offsets stay the model's)."""
    text = entry["text"]
    for offset in entry["breaks"]:
        text = text[:offset - 1] + "\n" + text[offset:]
    return text


def candidate_labels(text: str, spans: List[list], counts: Counter, key: str = "") -> List[Label]:
    bold_runs = sorted((span[0], span[1]) for span in spans if span[2] == "bold")
    italic = [(span[0], span[1]) for span in spans if span[2] == "italic"]
    # Greek words: a Greek letter alone in its span ("(β)") is a label's.
    greek = [(span[0], span[1]) for span in spans if span[2] == "script" and (span[3] or {}).get("script") == "greek"
             and span[1] - span[0] > 1]

    def inside(position, runs):
        return any(low <= position < high for low, high in runs)

    labels = []
    for start, end in bold_runs:
        labels += bold_labels(text, start, end, counts)
    # Letters in brackets, "(a)": italic, or plain after a clause or a label.
    for match in re.finditer(r"(?<!\w)\(([a-z])\)", text):
        at = match.start(1)
        if inside(at, bold_runs):
            continue
        if inside(at, italic):
            labels.append(Label([Part("paren", match.group(), at, at + 1)], "italic"))
        elif text[:match.start()].rstrip().endswith(CLAUSE_END + (",",)) and text[match.end():match.end() + 1] == " ":
            labels.append(Label([Part("paren", match.group(), at, at + 1)], "plain"))
    # Greek letters, "(α)" or "α.", outside Greek words.
    for match in re.finditer(r"(?<![\w(])\(([" + GREEK_LETTERS + r"])\)(?!\w)|(?<![\w(])([" + GREEK_LETTERS
                             + r"])\.(?=\s)", text):
        at = match.start(1) if match.group(1) else match.start(2)
        if not inside(at, greek) and not inside(at, bold_runs):
            printed = match.group() if match.group(1) else match.group(2) + "."
            end = at + 1 if match.group(1) else at + 2
            labels.append(Label([Part("greek", printed, at, end)], "plain"))
    # Bracketed numbers "(1)"; "(I)" for "(1)" is a correction candidate.
    for match in re.finditer(r"(?<![\w(])\((\d{1,2}|I)\)", text):
        at = match.start(1)
        if inside(at, bold_runs) or inside(at, greek):
            continue
        label = Label([Part("numbered", match.group(), at, at + len(match.group(1)))], "plain")
        if match.group(1) == "I":
            label.correction = "(I) for (1)"
        labels.append(label)
    # The entry's print readings, before the recoveries below read the
    # labels: a mention dropped here does not bound a stem's window there.
    labels = apply_print_readings(key, text, labels)
    # A plain stem after a dash, its forms next ("…)—Qal Pf."), in an entry
    # whose other stems are bold: the bold lost. Read before plain labels,
    # whose proof stays within their stem.
    if any(label.parts[0].kind == "stem" for label in labels):
        for match in re.finditer(r"(?<![\w.])([A-Z][a-z‘’ʿōē]{0,6}\.?)(?=\s)", text):
            at = match.start()
            word = match.group(1)
            if (normalised_stem(word) is None or inside(at, bold_runs) or inside(at, italic)
                    or not text[:at].rstrip().endswith("—") or not FORM_WORDS.match(text, match.end())):
                continue
            label = Label([Part("stem", word, at, at + len(word))], "plain")
            label.correction = "plain for bold"
            labels.append(label)
    # A plain "1.", "a." or "I." after a dash, where the series' bold "2."
    # comes next and no bold first before: the bold lost.
    for match in re.finditer(r"(?<![\w.])(1|a|I)\.(?=\s)", text):
        at = match.start()
        if inside(at, bold_runs) or inside(at, italic) or not text[:at].rstrip().endswith("—"):
            continue
        part = Part(chunk_kind(match.group()), match.group(), at, match.end())
        same = [label for label in labels if label.parts[0].kind == part.kind and not label.bare and not label.never]
        # Within its stem: the stems before and after it, not one cited
        # ("v. Hiph. supr.", "cf. Pi.").
        stems = [label.anchor for label in labels if label.parts[0].kind == "stem" and not label.never
                 and not STEM_CUES.search(cue_window(text[:label.start].rstrip(" ")))
                 and not REFERENCE_AFTER.match(text, label.end)]
        since = max((anchor for anchor in stems if anchor < at), default=-1)
        until = min((anchor for anchor in stems if anchor > at), default=len(text))
        if any(label.parts[0].value == 1 and since < label.anchor < at for label in same):
            continue
        following = [label for label in same if at < label.anchor < until]
        if following and following[0].parts[0].value == 2:
            label = Label([part], "plain")
            label.correction = "plain for bold"
            labels.append(label)
    # A Hebrew letter for a sense letter ("a. … ב: be set apart"), after a
    # clause, with the letter before it printed as a label.
    for match in re.finditer(r"(?<=[.;]\s)([אבגדהו])[:.](?=\s[a-z‘(])", text):
        at = match.start()
        value = "אבגדהו".index(match.group(1)) + 1
        if value > 1 and any(label.parts[-1].kind == "letter" and label.parts[-1].value == value - 1
                             and label.anchor < at for label in labels):
            label = Label([Part("letter", match.group(), at, match.end(), value=value)], "plain")
            label.correction = "Hebrew letter for a letter"
            labels.append(label)
    labels.sort(key=lambda label: (label.anchor, label.start))
    # A bold "I." with an arabic "2." next and no "II." after it, or a bold
    # "l." with "2." next and no "k." before it: "1." misread.
    for index, label in enumerate(labels):
        part = label.parts[0]
        if len(label.parts) == 1 and not label.never and part.kind == "letter" and part.printed == "l.":
            later = [other for other in labels[index + 1:] if other.parts[0].kind in ("letter", "arabic")
                     and not other.bare]
            if later and later[0].parts[0].kind == "arabic" and later[0].parts[0].value == 2 and not any(
                    other.parts[-1].kind == "letter" and other.parts[-1].value == 11 for other in labels[:index]):
                label.parts[0] = Part("arabic", part.printed, part.start, part.end, value=1)
                label.correction, label.ambiguous = "l. for 1.", False
            continue
        if len(label.parts) == 1 and not label.never and part.kind == "arabic" and part.value == 1:
            # A bold "1." between "k." and "m.": the letter "l." misread.
            earlier = [other for other in labels[:index] if other.parts[-1].kind == "letter"
                       and not other.bare and not other.never]
            later = [other for other in labels[index + 1:] if other.parts[0].kind == "letter"
                     and not other.bare and not other.never]
            if (earlier and earlier[-1].parts[-1].value == 11 and later and later[0].parts[0].value == 13):
                label.parts[0] = Part("letter", part.printed, part.start, part.end, value=12)
                label.correction = "1. for l."
                continue
            # A bold "1." with another "1." as the next number, a roman "II."
            # later and no "I." before: the roman "I." misread.
            numbers = [other for other in labels[index + 1:] if other.parts[0].kind in ("roman", "arabic")
                       and not other.bare and not other.never]
            if (numbers and numbers[0].parts[0].kind == "arabic" and numbers[0].parts[0].value == 1
                    and any(other.parts[0].kind == "roman" and other.parts[0].value == 2 for other in numbers)
                    and not any(other.parts[0].kind == "roman" for other in labels[:index] if not other.never)):
                label.parts[0] = Part("roman", part.printed, part.start, part.end, value=1)
                label.correction = "1. for I."
            continue
        if part.kind != "roman" or part.value != 1 or len(label.parts) != 1 or label.never:
            continue
        later = [other for other in labels[index + 1:] if other.parts[0].kind in ("roman", "arabic") and not other.bare]
        if later and later[0].parts[0].kind == "arabic" and later[0].parts[0].value == 2 and not any(
                other.parts[0].kind == "roman" and other.parts[0].value == 2 for other in later):
            label.parts[0] = Part("arabic", part.printed, part.start, part.end, value=1)
            label.correction = "I. for 1."
    return labels


def outline(entry: dict, text: Optional[str] = None, annotations: Optional[List[dict]] = None) -> dict:
    """The entry's outline proved from its labels: the tree of senses, a
    verdict for every label, and what the audit reports. `annotations` are
    the flat definition's (the lexicon's); only their links are read here.

    A stem in the opening head's part of speech (bold or not: "vb. Pi.",
    "[שִׁלֵּשׁ]Pi. denom.", each of "vb. Pa. Haph.") that no top-level stem
    heading repeats, with a top-level stem heading after it ("vb. Niph. be
    lightly esteemed … Hiph. treat with contempt"), may head its own section
    or name the stem the head's gloss is of; it stays text and is listed
    (stemsInHeadBesideStems), which keeps the entry flat. So does a stem
    repeated where its section starts ("…)—Niph. pf.") after a heading
    taken from an earlier mention (stemSectionsAfterHeading)."""
    result = _outline(entry, text, annotations)
    top = [node for node in result["tree"] if node["kind"] != "head"]
    text = result["text"]
    # The search runs to the end of the first top-level heading's label: a
    # bold opening stem ("vb. «Pi.» engrave") is that heading itself, and
    # then not its own repeat (later headings start after it).
    opening = (top[0]["start"] + len(top[0]["label"]) if top[0]["kind"] == "stem" else top[0]["start"]) if top else None
    # The opening part of speech's stems: one straight after the headword,
    # or the first "vb." outside brackets and the stem word straight after
    # it (past "denom." and the like), bold or not ("vb. Pa." with its bold
    # lost); then any stem straight after those ("vb. Pa. Haph."). All on
    # the printed line.
    match = HEADWORD_STEM.match(text, 0, opening if opening is not None else 0)
    if not (match and normalised_stem(match.group(1))) or "\n" in text[:match.start(1)]:
        match = None
    for verb in [] if match else OPENING_VERB.finditer(text, 0, opening if opening is not None else 0):
        since, depth = bracket_depth(text, verb.start())
        # A "vb." in a bracket, or cited ("cf. vb. Niph."), is not the head's.
        if depth or OPENING_CITED.search(text[max(since, verb.start() - 30):verb.start()]):
            continue
        match = OPENING_STEM.match(text, verb.end(), opening)
        if not (match and normalised_stem(match.group(1))):
            match = None
        break
    records = []
    while match:
        records.append({"at": match.start(1), "label": match.group(1)})
        match = OPENING_STEM.match(text, match.end(), opening)
        if not (match and normalised_stem(match.group(1))):
            match = None
    for record in records:
        own = normalised_stem(record["label"].split()[0])
        later = [node for node in top if node["kind"] == "stem" and node["start"] > record["at"]]
        if later and not any(normalised_stem(node["label"].split()[0]) == own for node in later):
            result["lists"]["stemsInHeadBesideStems"].append({"at": record["at"], "label": record["label"]})
    # A stem read as no heading where a section starts, its forms or first
    # sense next, its heading taken from an earlier mention ("vb. Hiph.
    # deliver; Niph. intrans."): the listing may be right but the section
    # starts in the wrong place. A section starts after a dash ("…)—Niph.
    # pf.", "—Niph. 1."), or after a full stop with another stem heading
    # between ("vb. Pi. await … Niph. … Ru 1:13. Pi. Pf."), outside brackets
    # and not after an abbreviation ("i.q. Qal Pt."). Not a remark after a
    # dash ("—Qal not in D.").
    for record in result["labels"]:
        at = record["at"]
        word = re.match(r"[A-Z][^\s.,;:()\[\]]*\.?", text[at:]) if label_parts(record)[0][0] != "sense" else None
        own = normalised_stem(word.group()) if word else None
        if not own or not SECTION_START.match(text, at + word.end()):
            continue
        same = [node for node in top if node["kind"] == "stem" and node["start"] < at
                and normalised_stem(node["label"].split()[0]) == own]
        prior = text[:at].rstrip()
        sentence = (prior.endswith(".") and not re.search(r"(?:^|[\s(])[\w.]*[a-zA-Z]\.[a-zA-Z.]*\.$|\b[A-Za-z]{1,2}\.$",
                                                            prior)
                    and not bracket_depth(text, at)[1])
        if same and (prior.endswith("—") or sentence and any(
                node["kind"] == "stem" and same[-1]["start"] < node["start"] < at for node in top)):
            result["lists"]["stemSectionsAfterHeading"].append({"at": at, "label": word.group()})
    # A stem heading, at any level, whose start a reader must confirm on the
    # scan (stemBoundaryReads): every one in an entry with no "vb" before its
    # first stem heading (a noun's or a pointer's stem names a form: "Hoph.
    # Pt. fr. בדל", BDB-1030; "v. I נצר Qal Pt.", BDB-6294); any whose stem the
    # text names elsewhere (a word of its own, or in "Qal/Hiph."); any whose
    # forms are derived from elsewhere ("Polel Pt. fr. 1. חוּל", BDB-3087); or
    # that
    # its forms or first sense do not follow. One named once and followed by
    # its forms starts where its section starts. This routes entries to the
    # boundary read; it is not an eligibility reason.
    def every(nodes):
        for node in nodes:
            yield node
            yield from every(node.get("senses", []))
    stem_nodes = [node for node in every(top) if node["kind"] == "stem"]
    no_verb = bool(stem_nodes) and not re.search(r"(?<![\w.])vb\b", text[:min(node["start"] for node in stem_nodes)])
    for node in stem_nodes:
        label = re.match(r"[A-Z][^\s.,;:()\[\]]*\.?", text[node["start"]:])
        own = normalised_stem(node["label"].split()[0])
        elsewhere = any(word.start() != node["start"] and normalised_stem(word.group()) == own
                        for word in STEM_WORD.finditer(text))
        forms = label and SECTION_START.match(text, node["start"] + label.end())
        if no_verb or elsewhere or not forms or re.match(r"\s*(?:(?:pass|act)\.\s*)?fr\.", text[forms.end():]):
            result["lists"]["stemBoundaryReads"].append({"at": node["start"], "label": node["label"]})
    # A stem heading spelt as the print never spells it: a correction
    # candidate (stemSpellings), which keeps the entry flat until the ledger
    # corrects it, unless a print reading says the print spells it so.
    as_printed = {text.index(reading["context"]) + reading["context"].index(reading["label"])
                  for reading in PRINT_READINGS.get(entry.get("key", ""), ()) if reading["reading"] == "spelling"}
    for record in result["labels"]:
        word = record["label"].split()[0]
        if record["rank"] == "stem" and label_parts(record)[0][0] == "sense" and record["at"] not in as_printed and (
                not word.endswith(".") and stem_key(word) in ABBREVIATED_STEM_KEYS or STEM_MISREAD.search(word) or stem_key(word) in MISREAD_STEM_KEYS):
            result["lists"]["stemSpellings"].append({"at": record["at"], "label": word})
    del result["text"]
    return result


def _outline(entry: dict, text: Optional[str], annotations: Optional[List[dict]]) -> dict:
    text = entry_text(entry) if text is None else text
    counts: Counter = Counter()
    labels = candidate_labels(text, entry["spans"], counts, entry.get("key", ""))
    annotations = annotations or []
    link_ends = {a["end"] for a in annotations if a["type"] == "lexicon-ref"}
    link_starts = {a["start"] for a in annotations if a["type"] == "lexicon-ref"}
    scripture_starts = sorted(a["start"] for a in annotations if a["type"] == "scripture")
    breaks = sorted(i for i, c in enumerate(text) if c == "\n")
    lists = {name: [] for name in (
        "citationsAfterLink", "citationsAfterBracket", "citationsAfterCue", "alphaAsA", "greekOpened",
        "midClause", "repeatedStems", "summaryLists", "stemsByRestart", "capitalRuns", "numberedRuns",
        "loneBracketed", "bareNumbers", "stemsInHead", "stemsNotHeading", "partsOfSpeech",
        "oneMisread", "parenRomanForNumber", "missingPeriods", "unclosedBrackets", "alphaAgainstA",
        "italicForBold", "plainForBold", "hebrewForLetter", "greekForLetter", "paragraphs",
        "stemsInHeadBesideStems", "stemSectionsAfterHeading", "stemSpellings", "stemBoundaryReads")}

    def before(position):
        return text[:position].rstrip(" ")

    floor_state = {"floor": 0}

    def window(position, floor):
        """Where brackets are counted from: the last sense's label, the
        line's start or the last dash after a clause (";—", ").—": BDB's
        divisions, which no bracket spans), whichever is latest. The
        digitisation loses or turns round a bracket beside Hebrew now and
        then, so a longer count would go astray."""
        dashes = [m.end() for m in DIVISION.finditer(text, floor, position)]
        return max([floor, text.rfind("\n", 0, position) + 1] + dashes[-1:])

    def depth_at(position, floor):
        """Brackets open at a position (see window). A dash straight before
        it closes them: BDB ends a bracket before its dash (")—Qal"), so
        "ܐܶܢܰܩ—Qal" has lost its bracket."""
        if before(position).endswith(("—", "–")):
            return 0
        depth = 0
        for char in text[window(position, floor):position]:
            if char in "([":
                depth += 1
            elif char in ")]":
                depth = max(0, depth - 1)
        return depth

    def open_bracket(position, floor):
        """Where the innermost bracket open at a position opened."""
        stack = []
        for index in range(window(position, floor), position):
            if text[index] in "([":
                stack.append(index)
            elif text[index] in ")]" and stack:
                stack.pop()
        return stack[-1] if stack else None

    def citation(label):
        stripped = before(label.anchor)
        if len(stripped) in link_ends or (stripped.endswith("]") and len(stripped) - 1 in link_ends):
            return "after a cross-reference"
        if stripped.endswith(("(", "[")):
            return "after an open bracket"
        return None

    def cited_after(position):
        window_text = text[max(0, position - 30):position].rsplit("\n", 1)[-1]   # within the printed line
        # Not supr. or infr.: they end a citation ("v. esp. B. infr. B. Pf.",
        # "v. supr. b. made", "v. בֹּכִים infr. Pi. Pt.").
        # A stem straight after a cited Hebrew word names that word's stem
        # (numbers and letters there can be the entry's own: BDB-3765 "e.").
        stem = re.match(r"[A-Z][^\s.,;:()\[\]]*\.?", text[position:])
        return bool(CITED_AFTER.search(window_text)
                    or stem and normalised_stem(stem.group())
                    and CITED_WORD_AFTER.search(text[max(0, position - 50):position].rsplit("\n", 1)[-1]))

    def syntax(label, floor):
        why = citation(label)
        if why:
            return why
        if cited_after(label.anchor):
            return "after a cue word"
        following = REFERENCE_AFTER.match(text, label.after)
        if following:
            return "followed by " + following.group().strip()
        if depth_at(label.anchor, floor):
            return "inside brackets"
        return None

    def never(label):
        if label.never:
            return label.never
        first = label.parts[0]
        if label.stem_in_head:
            return "stem in the head's part of speech"
        if first.kind == "roman" and not text[:label.anchor].strip(" †‡["):
            return "homograph numeral"
        hebrew = HEBREW_NEXT.match(text, label.end)
        if first.kind == "roman" and len(label.parts) == 1 and hebrew and (
                hebrew.end() - 1 in link_starts or not before(label.start).endswith(CLAUSE_END)):
            return "numeral before a headword"
        return None

    def stem_heads(label):
        """A stem heads its forms after a clause or before a form word, a
        label or a count, unless a cue or a bracket comes before it."""
        prior = before(label.start)
        if prior.endswith(("(", "[")) or STEM_CUES.search(cue_window(prior)):
            return False
        if len(label.parts) > 1 or FORM_WORDS.match(text, label.end):
            return True
        index = bisect.bisect_right(anchors, label.anchor)
        following = labels[index] if index < len(labels) else None
        if (following is not None and not following.bare and following.parts[0].kind != "stem"
                and following.parts[0].value == 1 and not text[label.end:following.start].strip()
                and (prior == "" or prior.endswith(CLAUSE_END))):
            # "—Pe. 1. pay reverence", the stem and its first sense in two runs.
            return True
        if re.match(r"\s*[)\],]|\s*\d", text[label.end:]):
            return False
        return prior == "" or prior.endswith(CLAUSE_END) or prior.endswith("-")

    def not_a_label(label):
        if label.bare:
            return "reference", "bare number"
        why = never(label)
        if why is None and label.parts[0].kind == "stem":
            if citation(label) or STEM_CUES.search(cue_window(before(label.anchor).rstrip("√ "))):
                return "reference", "stem after a cue"
            if not stem_heads(label):
                return "text", "inline stem, not heading"
        return ("text", why) if why else None

    def numbered_starts(label):
        """A bracketed number heads a sense after a clause or a label, not
        mid-clause ("Dr§ 156 (1)")."""
        prior = before(label.anchor)
        # "(… such cases.) (4) with inf.": a bracketed sentence ends a clause.
        return prior == "" or prior.endswith(CLAUSE_END + (",", ".)", ".]")) or prior.endswith(
            tuple(sense.label for sense in senses[-1:] if sense.kind == "label" and sense.label))

    def plausible(label):
        return (not not_a_label(label) and not REFERENCE_AFTER.match(text, label.after) and not citation(label)
                and not cited_after(label.anchor) and not label.ambiguous)

    anchors = [label.anchor for label in labels]
    structural = [label for label in labels if plausible(label)
                  and label.parts[0].kind not in ("capital", "numbered", "greek")
                  and not depth_at(label.anchor, 0)
                  and not (re.search(r"[\u0590-\u05FF]$", before(label.anchor))
                           and not before(label.anchor).endswith(CLAUSE_END))]
    root = Sense("root", ROOT_RANK, 0)
    head = root.add(Sense("head", NEVER_PARENT, 0))   # its rank is set once has_content is defined
    path = [root, head]
    state = {"contain": None, "unaccepted_stems": []}
    records, skips, senses = [], [], [head]

    def locate(rank):
        parent = next(node for node in reversed(path) if node.rank < rank)
        siblings = parent.labelled(rank)
        return parent, (siblings[-1] if siblings else None)

    def follows(kind, value, parent, previous, rank):
        if kind == "stem":
            return "repeat" if any(sense.value == value for sense in parent.labelled(rank)) else (
                "next" if previous else "first")
        if previous is None:
            return "first" if value == 1 else "orphan"
        if value == previous.value + 1:
            return "next"
        if value > previous.value:
            return "skip"
        return "repeat" if value == previous.value else "back"

    def next_event(position):
        later = [len(text)]
        for sorted_starts in (anchors, breaks):
            index = bisect.bisect_right(sorted_starts, position)
            if index < len(sorted_starts):
                later.append(sorted_starts[index])
        return min(later)

    def has_content(label, rank):
        own = text[label.after:next_event(label.after)]
        if re.search(r"\w", own):
            return True
        index = bisect.bisect_right(anchors, label.anchor)
        following = labels[index] if index < len(labels) else None
        # Not a citation ("«1.» «c.» above"): a reference holds no text.
        return bool(following and not never(following) and not REFERENCE_AFTER.match(text, following.after)
                    and not citation(following) and not cited_after(following.anchor)
                    and following.parts[0].rank > rank and following.anchor == next_event(label.after))

    def later_labels(label, limit=None):
        index = bisect.bisect_right(anchors, label.anchor)
        return [other for other in labels[index:] if (limit is None or other.anchor < limit) and plausible(other)]

    def add_sense(parent, rank, part, record, start=None):
        while path[-1] is not parent:
            path.pop()
        sense = parent.add(Sense("label", rank, part.anchor if start is None else start, part.printed, part.value,
                                 record, part.kind))
        path.append(sense)
        senses.append(sense)
        return sense

    def alpha(label, part, standing):
        """An italic "(a)" that repeats, steps back or is the first under its
        parent, with "(β)" after it before the next bracketed label, is α."""
        if part.kind != "paren" or part.value != 1 or standing not in ("repeat", "back", "first"):
            return False
        following = next((other for other in labels if other.anchor > label.anchor and (
            other.parts[0].kind == "paren" or other.parts[0].rank < PAREN and plausible(other))), None)
        limit = following.anchor if following else len(text)
        # A β printed as a label, not one cited ("see (β) above").
        beta = next((other for other in labels if label.after <= other.anchor < limit
                     and other.parts[0].kind == "greek" and other.parts[0].value == 2
                     and other.parts[0].printed == "(β)" and plausible(other)
                     and not depth_at(other.anchor, floor_state["floor"])), None)
        return beta is not None and "(α)" not in text[label.after:beta.anchor]

    def summary_list(label, part, parent):
        """A series restarting at its first straight after "—" opens the real
        series; its earlier members are a list in the parent's text, if they
        are the parent's only labelled senses, have none under them, and none
        but the last holds a citation."""
        if part.value != 1 or not before(label.anchor).rstrip(" †‡").endswith("—"):
            return None
        earlier = parent.labelled(part.rank)
        if not earlier or parent.labelled() != earlier or any(sense.senses() for sense in earlier):
            return None
        for sense, following in zip(earlier, earlier[1:]):
            index = bisect.bisect_left(scripture_starts, sense.start)
            if index < len(scripture_starts) and scripture_starts[index] < following.start:
                return None
        return earlier

    def free_rank(label, part, record, kind):
        """A capital or bracketed number: the first opens just below the
        sense open where it is printed; the next are its siblings."""
        if part.value == 1:
            parent = path[-1] if path[-1].kind in ("label", "paragraph") else root
            return ("open", parent, parent.rank + FREE_RANKS[kind])
        opened = next((node for node in reversed(path) if node.part_kind == kind), None)
        series = opened.parent.labelled(opened.rank) if opened is not None else []
        if series and series[-1].value == part.value - 1:
            return ("next", opened.parent, opened.rank)
        return None

    def fits(part):
        """Whether a part would be the first or the next of its series."""
        if part.kind in FREE_RANKS or part.kind == "greek":
            return False
        parent, previous = locate(part.rank)
        return follows(part.kind, part.value, parent, previous, part.rank) in ("first", "next")

    def unclosed(label):
        """Whether the bracket a label is read inside stays open past the next
        label of its rank or above (or to the end): a bracket the source lost."""
        floor = floor_state["floor"]
        depth = depth_at(label.anchor, floor)
        if not depth:
            return False
        following = next((other for other in labels if other.anchor > label.anchor
                          and other.parts[0].rank <= label.parts[0].rank and plausible(other)), None)
        limit = following.anchor if following is not None else len(text)
        if not any(sense.kind == "label" for sense in senses):
            # Before the first sense, a bracket may hold an etymology's own
            # numbered theories ("(Moab. id.; origin dub.: 1. …"): it is lost
            # only if it is still open at the line's end.
            line_end = text.find("\n", limit)
            limit = line_end if line_end >= 0 else len(text)
        level = depth
        for char in text[label.after:limit]:
            if char in "([":
                level += 1
            elif char in ")]":
                level -= 1
                if level < depth:
                    return False
        return True

    def counted_form(label):
        """A letter after a frequency word lists a stem's forms ("Impf.
        rarely a. … usually b. (629 t.)"), not senses."""
        return label.parts[0].kind == "letter" and bool(FREQUENCY_BEFORE.search(before(label.anchor))
                                                        or FREQUENCY_AFTER.match(text, label.end))

    def lone(label, part):
        """No label of its kind before it with the value before its own, and
        none after with the value after: "v. sub חנך. p. 335", "WeHeid. (2),
        126", mid-clause. Such a label belongs to no series; at a clause's
        start it may be a sense whose series lost its first, so it stays
        unsettled."""
        if before(label.anchor).endswith(CLAUSE_END):
            return False
        return not any(other.parts[-1].kind == part.kind and other.parts[-1].value == part.value - 1
                       for other in labels if other.anchor < label.anchor) and not any(
            other.parts[0].kind == part.kind and other.parts[0].value == part.value + 1
            for other in labels if other.anchor > label.anchor)

    def judge(label, record):
        """A label's verdict; the senses it proves are added to the tree only
        if it is accepted, and only then does the parser's state change."""
        why_not = not_a_label(label)
        if why_not:
            return {"verdict": why_not[0], "reason": why_not[1]}, None
        if counted_form(label):
            return {"verdict": "text", "reason": "forms counted"}, None
        why_reference = syntax(label, floor_state["floor"])
        if why_reference == "inside brackets" and not label.correction and unclosed(label) and fits(label.parts[0]):
            label.correction = "unclosed bracket"
            why_reference = None
        if why_reference:
            return {"verdict": "reference", "reason": why_reference}, None
        if not has_content(label, label.parts[-1].rank):
            return {"verdict": "reference", "reason": "no text of its own"}, None
        plan, notes = [], []       # what the label would add: (parent, rank, part, standing)
        contain = state["contain"]
        # The tree as it would be after each part: a copy of the path to try on.
        trial_path = list(path)

        def trial_locate(rank):
            parent = next(node for node in reversed(trial_path) if node.rank < rank)
            siblings = [s for s in parent.labelled(rank)] + [p[3] for p in plan if p[0] is parent and p[1] == rank]
            return parent, (siblings[-1] if siblings else None)

        mentioned = 0     # a repeated stem before the label's other parts ("= Qal: 1.")
        for index, part in enumerate(label.parts):
            if plan and len(plan) + mentioned != index:
                break
            if part.kind in FREE_RANKS:
                if index > 0:
                    if part.value != 1:
                        break
                    # "Hiph. A.": the series opens under the part before.
                    rank = trial_path[-1].rank + FREE_RANKS[part.kind]
                    plan.append((trial_path[-1], rank, part, _Pending(part.value), "first"))
                    trial_path.append(_TrialNode(rank))
                    continue
                found = free_rank(label, part, record, part.kind)
                if contain is not None:
                    if not (found and found[0] == "next" and found[2] < contain):
                        # Held like any label below an unsettled one.
                        return {"verdict": "unsettled", "reason": "contained"}, ("held", part)
                    contain = None      # the next of a series above the hold releases it
                if found is None:
                    if lone(label, part):
                        return {"verdict": "text", "reason": "lone label"}, ("lone",)
                    # Held at the rank it would open at under the open sense.
                    # Held at its series' rank if one of its kind is open
                    # ("(2) … (2)": the repeat holds its siblings), else at
                    # the rank it would open at under the open sense.
                    opened = next((node for node in reversed(path) if node.part_kind == part.kind), None)
                    hold = (opened.rank if opened is not None
                            else path[-1].rank + FREE_RANKS[part.kind] if path[-1].kind in ("label", "paragraph")
                            else part.rank)
                    return {"verdict": "unsettled", "reason": "orphan"}, ("contain", part, hold)
                how, parent, rank = found
                if part.kind == "numbered" and not numbered_starts(label):
                    return {"verdict": "text", "reason": "bracketed number mid-clause"}, None
                plan.append((parent, rank, part, _Pending(part.value), "first" if how == "open" else "next"))
                trial_path.append(_TrialNode(rank))
                continue
            if contain is not None and part.rank >= contain:
                if not any(step[1] < contain for step in plan):
                    return {"verdict": "unsettled", "reason": "contained"}, ("held", part)
                contain = None      # released by the part before ("2. a.")
            if part.kind == "greek" and index == 0:
                parent, previous = trial_locate(GREEK)
                if previous is None and part.value != 1:
                    return {"verdict": "text", "reason": "greek letter, no series open"}, None
            parent, previous = trial_locate(part.rank)
            standing = follows(part.kind, part.value, parent, previous, part.rank)
            if standing == "skip" and index == 0 and not before(label.anchor).endswith(CLAUSE_END):
                # "noun, 10.", "v. בֵּן 8.": a gap mid-clause is a reference.
                return {"verdict": "reference", "reason": "gap mid-clause"}, None
            if label.ambiguous and standing != "next":
                return {"verdict": "text", "reason": "part of speech"}, ("pos", part)
            if standing in ("repeat", "back", "orphan") and index == 0 and re.search(
                    r"[\u0590-\u05FF]$", before(label.anchor)):
                # "= שַׁמּוּעַ 3.": a Hebrew word's sense, cited.
                return {"verdict": "reference", "reason": f"{standing} after a Hebrew word"}, None
            if part.kind == "stem" and standing == "repeat" and index == 0 and len(label.parts) > 1:
                # "—= Qal: 1. be desolated": the stem is mentioned, the
                # label after it is judged on its own.
                mentioned = 1
                notes.append("stem mentioned")
                continue
            if standing in ("repeat", "back") and index == 0:
                if REFERENCE_BEFORE.search(text[max(0, label.anchor - 60):label.anchor]):
                    return {"verdict": "reference", "reason": f"{standing} after a cue"}, None
                if FUNCTION_WORD.search(before(label.anchor)):
                    return {"verdict": "reference", "reason": f"{standing} after a function word"}, ("midClause",)
                if part.kind == "stem":
                    return {"verdict": "text", "reason": "repeated stem"}, ("repeatedStem",)
            if alpha(label, part, standing):
                part = Part("greek", part.printed, part.start, part.end, value=1)
                parent, previous = trial_locate(GREEK)
                standing = "first"
                notes.append("α")
            restart = None
            if standing in ("repeat", "back") and part.rank in (ARABIC, ROMAN, LETTER) and part.value == 1 and index == 0:
                earlier = summary_list(label, part, parent)
                if earlier:
                    restart = ("summary", earlier)
                    previous, standing = None, "first"
                    notes.append("restart")
                elif len(state["unaccepted_stems"]) == 1 and not re.match(
                        r"\s*(?:[)\];,]|above\b|below\b)", text[state["unaccepted_stems"][0][0].end:]):
                    stem, stem_record = state["unaccepted_stems"][0]
                    stem_parent, stem_previous = locate(STEM)
                    if follows("stem", stem.parts[0].value, stem_parent, stem_previous, STEM) != "repeat":
                        restart = ("stem", stem, stem_record, stem_parent)
                        notes.append("stem proved by a restart")
                        # After the stem, the restart is the stem's first.
                        previous, standing = None, "first"
                        parent = _STEM_PLACEHOLDER
            if standing == "orphan" and part.kind == "paren" and index == 0 and not before(
                    label.anchor).endswith(CLAUSE_END) and not any(
                    other.parts[0].kind == "paren" and other.parts[0].value == part.value + 1
                    for other in later_labels(label)):
                return {"verdict": "text", "reason": "lone bracketed letter"}, ("lone",)
            if standing == "orphan" and index == 0 and lone(label, part):
                return {"verdict": "text", "reason": "lone label"}, ("lone",)
            if standing in ("repeat", "back", "orphan"):
                if index == 0:
                    return {"verdict": "unsettled", "reason": standing}, ("contain", part)
                break
            plan.append((parent, part.rank, part, _Pending(part.value), standing, restart, previous))
            if parent is not _STEM_PLACEHOLDER:
                while trial_path[-1] is not parent:
                    trial_path.pop()
            trial_path.append(_TrialNode(part.rank))
        if not plan:
            return {"verdict": "unsettled", "reason": "contained"}, ("held", label.parts[0])
        return {"verdict": "sense", "plan": plan, "notes": notes}, None

    notes = [match for match in NOTE.finditer(text) if before(match.start()).endswith(CLAUSE_END)]

    def paragraph(note):
        """A note after an outline opens an unlabelled paragraph at the top,
        unless the next label goes on with the outline: then the note is the
        open sense's text."""
        if not any(sense.kind == "label" for sense in senses) or depth_at(note.start(), floor_state["floor"]):
            return
        following = next((other for other in labels if other.anchor >= note.end() and plausible(other)
                          and not depth_at(other.anchor, note.end())
                          and not (other.parts[0].kind == "numbered" and not numbered_starts(other))
                          and has_content(other, other.parts[-1].rank)), None)
        if following is not None:
            part = following.parts[0]
            if part.kind in FREE_RANKS:
                found = free_rank(following, part, None, part.kind) if part.value != 1 else None
                if found is not None and found[0] == "next":
                    return
            else:
                parent, previous = locate(part.rank)
                if previous is not None and follows(part.kind, part.value, parent, previous, part.rank) == "next":
                    return
        while path[-1] is not root:
            path.pop()
        number = len(lists["paragraphs"]) + 1
        sense = root.add(Sense("paragraph", PARAGRAPH, note.start(), value=number))
        path.append(sense)
        senses.append(sense)
        lists["paragraphs"].append({"at": note.start(), "label": note.group()})
        state["contain"], state["unaccepted_stems"] = None, []
        floor_state["floor"] = note.end()

    # The head holds senses only below the highest structural label with
    # text of its own ("«a.» first. «b.» second. «1.»": the bare 1. does not
    # put a. and b. under the head).
    head.rank = min((label.parts[0].rank for label in structural if has_content(label, label.parts[-1].rank)),
                    default=NEVER_PARENT)

    for label in labels:
        while notes and notes[0].start() < label.anchor:
            paragraph(notes.pop(0))
        if label.bare and fits(label.parts[0]) and before(label.anchor).endswith(CLAUSE_END) \
                and (label.parts[0].value != 1 or [
                    other.parts[0].value for other in labels if other.anchor > label.anchor and not other.bare
                    and other.parts[0].kind == label.parts[0].kind][:1] == [2]) \
                and not depth_at(label.anchor, floor_state["floor"]) \
                and re.match(r"\s+[a-z‘(]|:\s", text[label.end:label.end + 3]):
            # A bare bold number or letter its series goes on to, at a
            # clause's start: the period missing.
            label.bare, label.never, label.correction = False, None, "missing period"
        record = {"label": label.printed, "rank": RANK_NAMES[label.parts[0].rank], "source": label.source,
                  "at": label.anchor}
        if label.correction:
            record["correction"] = label.correction
        records.append(record)
        result, effect = judge(label, record)
        if result["verdict"] != "sense":
            record["verdict"], record["reason"] = result["verdict"], result.get("reason")
            if len(label.parts) > 1:
                record["parts"] = [f"{record['verdict']} ({record['reason']})"] * len(label.parts)
                record["partRanks"] = [RANK_NAMES[part.rank] for part in label.parts]
            # The lists and state a label not accepted touches: only these.
            if record["reason"] == "after a cross-reference":
                lists["citationsAfterLink"].append(label.anchor)
            elif record["reason"] == "after an open bracket":
                lists["citationsAfterBracket"].append(label.anchor)
            elif record["reason"] == "after a cue word":
                lists["citationsAfterCue"].append(label.anchor)
            elif record["reason"] == "bare number":
                lists["bareNumbers"].append({"at": label.anchor, "label": label.printed})
            elif record["reason"] == "stem in the head's part of speech":
                lists["stemsInHead"].append(label.anchor)
            elif record["reason"] == "inline stem, not heading":
                lists["stemsNotHeading"].append({"at": label.anchor, "label": label.printed,
                                                 "atClauseStart": before(label.anchor).endswith(CLAUSE_END)
                                                 and not depth_at(label.anchor, 0)})
            elif record["reason"] == "part of speech":
                lists["partsOfSpeech"].append({"at": label.anchor, "label": label.printed})
            if effect and effect[0] == "midClause":
                lists["midClause"].append(label.anchor)
            elif effect and effect[0] == "repeatedStem":
                lists["repeatedStems"].append(label.anchor)
            elif effect and effect[0] == "lone":
                lists["loneBracketed"].append(label.anchor)
            elif effect and effect[0] == "contain":
                rank = effect[2] if len(effect) > 2 else effect[1].rank
                state["contain"] = rank if state["contain"] is None else min(state["contain"], rank)
                path[-1].add("?" + label.parts[0].printed.strip("."))
            elif effect and effect[0] == "held":
                path[-1].add("?" + label.parts[0].printed.strip("."))
            # A stem a restart may prove: one read as inline text, not one
            # cited ("vid. Hiph.") or bracketed.
            if (label.parts[0].kind == "stem" and len(label.parts) == 1 and not never(label)
                    and record["reason"] == "inline stem, not heading"
                    and not REFERENCE_AFTER.match(text, label.after) and not depth_at(label.anchor, 0)
                    and not cited_after(label.anchor)):
                state["unaccepted_stems"].append((label, record))
            if label.correction:
                lists[CORRECTION_LIST[label.correction]].append({"at": label.anchor, "label": label.printed,
                                                                 "applied": False})
            continue
        # Accepted: now the tree and the state change.
        record["verdict"] = "sense"
        part_verdicts = ["text (stem mentioned)"] if "stem mentioned" in result["notes"] else []
        for step in result["plan"]:
            parent, rank, part, _, standing = step[:5]
            restart = step[5] if len(step) > 5 else None
            previous = step[6] if len(step) > 6 else None
            if isinstance(parent, _TrialNode) and parent is not _STEM_PLACEHOLDER:
                parent = path[-1]   # the sense the label's part before just opened
            if restart and restart[0] == "summary":
                for sense in restart[1]:
                    parent.children.remove(sense)
                    senses.remove(sense)
                    why = "summary list, restarted after —"
                    if "parts" in sense.record:
                        sense.record["parts"][-1] = f"text ({why})"
                    else:
                        sense.record.update(verdict="text", reason=why)
                lists["summaryLists"].append({"at": label.anchor, "earlier": [s.label for s in restart[1]]})
            elif restart and restart[0] == "stem":
                _, stem, stem_record, stem_parent = restart
                add_sense(stem_parent, STEM, stem.parts[0], stem_record)
                stem_record.update(verdict="sense", reason="stem proved by a restart")
                lists["stemsByRestart"].append(stem.anchor)
                parent = path[-1]
            if part.kind in FREE_RANKS:
                if standing == "first":
                    sense = add_sense(parent, rank, part, record)
                    if label.correction == "(I) for (1)":
                        sense.display = "(1)"
                    lists["capitalRuns" if part.kind == "capital" else "numberedRuns"].append(
                        {"at": part.anchor, "labels": [part.printed]})
                else:
                    sense = add_sense(parent, rank, part, record)
                    runs = lists["capitalRuns" if part.kind == "capital" else "numberedRuns"]
                    if runs:
                        runs[-1]["labels"].append(part.printed)
            else:
                if part.kind == "greek" and standing == "first" and (part.printed in ("(α)", "α.")):
                    lists["greekOpened"].append(part.anchor)
                sense = add_sense(parent, rank, part, record)
                if label.correction in ("I. for 1.", "l. for 1."):
                    sense.display = "1."
                elif label.correction == "1. for l.":
                    sense.display = "l."
                elif label.correction == "1. for I.":
                    sense.display = "I."
                elif label.correction == "Hebrew letter for a letter":
                    sense.display = "abcdef"[part.value - 1] + "."
                elif label.correction == "Greek χ for c":
                    sense.display = "(c)"
                if standing == "skip":
                    skips.append({"label": part.printed, "after": previous.label if previous else None,
                                  "missing": part.value - previous.value - 1 if previous else None,
                                  "rank": RANK_NAMES[rank], "at": part.start})
            part_verdicts.append("sense")
            if state["contain"] is not None and rank < state["contain"]:
                state["contain"] = None
        if "α" in result["notes"]:
            lists["alphaAsA"].append(label.anchor)
        if result["notes"]:
            record["rule"] = ", ".join(result["notes"])
        if len(label.parts) > 1:
            record["parts"] = part_verdicts + [
                "unsettled (contained)"] * (len(label.parts) - len(part_verdicts))
            record["partRanks"] = [RANK_NAMES[part.rank] for part in label.parts]
            if len(part_verdicts) < len(label.parts):
                held = label.parts[len(part_verdicts)]
                path[-1].add("?" + held.printed.strip("."))
                state["contain"] = held.rank if state["contain"] is None else min(state["contain"], held.rank)
        if label.correction:
            lists[CORRECTION_LIST[label.correction]].append({"at": label.anchor, "label": label.printed,
                                                             "applied": True})
        floor_state["floor"] = label.after
        state["unaccepted_stems"] = []

    for note in notes:
        paragraph(note)
    italic = [(span[0], span[1]) for span in entry["spans"] if span[2] == "italic"]
    corrections(text, labels, records, lists, plausible, depth_at, open_bracket, senses, italic)

    def depth(sense):
        """How many levels down a sense is: a top-level label or a "Note."
        paragraph is 1, and senses under a paragraph are a level below it."""
        count = 0
        while sense is not None and sense.kind in ("label", "paragraph"):
            count, sense = count + 1, sense.parent
        return count

    nodes = []

    def walk(node):
        for child in node.senses():
            nodes.append(child)
            walk(child)
    walk(root)
    pieces = []
    for node, following in zip(nodes, nodes[1:] + [None]):
        end = following.start if following is not None else len(text)
        label_end = node.start + len(node.label) if node.kind == "label" else node.start
        own = text[label_end:end]
        text_start = label_end + len(own) - len(own.lstrip())
        pieces.append({"start": node.start, "labelEnd": label_end, "textStart": text_start,
                       "textEnd": max(text_start, end - (len(own) - len(own.rstrip()))), "end": end,
                       "label": node.label if node.kind == "label" else None,
                       "path": sense_path(node, root)})
    return {
        "text": text,
        "senses": root.children,
        "listing": " | ".join(child if isinstance(child, str) else child.listing() for child in root.children),
        "tree": [child.tree() for child in root.senses()],
        "labels": records,
        "pieces": pieces,
        "depth": max(depth(sense) for sense in senses),
        "headChildren": len(head.senses()),
        "skips": skips,
        "lists": lists,
        "counts": counts,
    }


class _Pending:
    """A sense a label would add, standing in for it while the label is judged."""

    def __init__(self, value):
        self.value = value
        self.label = None


class _TrialNode:
    def __init__(self, rank):
        self.rank = rank

    def labelled(self, rank=None):
        return []


_STEM_PLACEHOLDER = _TrialNode(STEM)


def sense_path(node: Sense, root: Sense) -> Tuple[str, ...]:
    path = []
    while node is not None and node is not root:
        path.append(node.label if node.kind == "label" else f"¶{node.value}" if node.kind == "paragraph" else "0")
        node = node.parent
    return tuple(reversed(path))


def corrections(text, labels, records, lists, plausible, depth_at, open_bracket, senses, italic):
    """The correction candidates that are only listed (see the module's
    notes), read off the verdicts: a bare bold number or letter at a
    clause's start that the series before it goes on to (the period
    missing); a label read inside brackets whose bracket stays open past
    the next label of its rank (an unclosed bracket); a roman "I." with an
    arabic "2." after it; an "(a)" read as α, and a Greek letter read as
    text; an italic letter or number with a period at a clause's start that
    its series goes on to (bold in print)."""
    by_anchor = {record["at"]: record for record in records}
    accepted = [sense for sense in senses if sense.kind == "label"]

    def follows_accepted(part, position, strict=False):
        last = None
        for sense in accepted:
            if sense.start < position and sense.part_kind == part.kind:
                if last is None or sense.start > last.start:
                    last = sense
        if last is None:
            return part.value == 1 and not strict
        return isinstance(last.value, int) and last.value == part.value - 1

    for index, label in enumerate(labels):
        record = by_anchor.get(label.anchor)
        if record is None:
            continue
        part = label.parts[0]
        if "α" in record.get("rule", "").split(", "):
            lists["alphaAgainstA"].append({"at": label.anchor, "label": label.printed, "read": "α"})
        if part.kind == "greek" and record["verdict"] == "text":
            lists["alphaAgainstA"].append({"at": label.anchor, "label": label.printed, "read": "text"})
    for match in re.finditer(r"(?<![\w.])([a-z]|\d{1,2})\.(?=\s)", text):
        at = match.start()
        if at in by_anchor or not any(low <= at < high for low, high in italic):
            continue
        if not text[:at].rstrip().endswith(CLAUSE_END):
            continue
        part = Part("arabic" if match.group(1).isdigit() else "letter", match.group(), at, match.end())
        if follows_accepted(part, at, strict=True):
            lists["italicForBold"].append({"at": at, "label": match.group()})


# ---------------------------------------------------------------- the gates

def partition_problems(text: str, result: dict) -> List[str]:
    """The text partition's hard zeros for one entry. Each sense owns the
    text from its start to the next sense's, in the tree's order: its label,
    which must be the label as printed, then its own text, trimmed, with
    only whitespace between and after. The slices must join to the flat
    text, every offset is an integer, and no two senses share a path."""
    pieces = result["pieces"]
    problems = []
    for piece in pieces:
        if any(type(piece[key]) is not int for key in ("start", "labelEnd", "textStart", "textEnd", "end")):
            problems.append(f"an offset that is not an integer at {piece['start']!r}")
            return problems
    starts = [piece["start"] for piece in pieces]
    if not starts or starts[0] != 0 or any(later <= earlier for earlier, later in zip(starts[1:], starts[2:])):
        problems.append("senses out of the text's order")
    if "".join(text[piece["start"]:piece["end"]] for piece in pieces) != text:
        problems.append("own texts don't join to the flat text")
    paths = Counter(piece["path"] for piece in pieces)
    problems += [f"two senses at {'/'.join(path)}" for path, count in paths.items() if count > 1]
    for piece, following in zip(pieces, pieces[1:] + [None]):
        if piece["end"] != (following["start"] if following else len(text)):
            problems.append(f"a gap or overlap at {piece['end']}")
        if not piece["start"] <= piece["labelEnd"] <= piece["textStart"] <= piece["textEnd"] <= piece["end"]:
            problems.append(f"a sense's slices out of order at {piece['start']}")
            continue
        if piece["label"] is None and piece["labelEnd"] != piece["start"]:
            problems.append(f"an unlabelled sense with a label slice at {piece['start']}")
        if piece["label"] is not None and text[piece["start"]:piece["labelEnd"]] != piece["label"]:
            problems.append(f"label {text[piece['start']:piece['labelEnd']]!r} printed {piece['label']!r}")
        own = text[piece["textStart"]:piece["textEnd"]]
        if own != own.strip():
            problems.append(f"a sense's text at {piece['textStart']} not trimmed")
        if text[piece["labelEnd"]:piece["textStart"]].strip() or text[piece["textEnd"]:piece["end"]].strip():
            problems.append(f"text outside a sense's label and own text at {piece['start']}")
    return problems


def sense_annotations(text: str, result: dict, annotations: List[dict]):
    """Each sense's own annotations, re-based onto its own text: one across
    senses is split, a piece in each sense's text it touches; one wholly in
    labels and the whitespace between goes with the labels. Each piece is a
    new dict naming the flat annotation it came from ("source")."""
    pieces = result["pieces"]
    ends = [piece["end"] for piece in pieces]
    built, dropped = [[] for _ in pieces], []
    for index, annotation in enumerate(annotations):
        start, end = annotation["start"], annotation["end"]
        made = []
        for number in range(bisect.bisect_right(ends, start), len(pieces)):
            piece = pieces[number]
            if piece["start"] >= end:
                break
            low, high = max(start, piece["textStart"]), min(end, piece["textEnd"])
            if low < high:
                made.append((number, {**copy.deepcopy(annotation), "start": low - piece["textStart"],
                                      "end": high - piece["textStart"], "text": text[low:high], "source": index}))
        if made:
            for number, item in made:
                built[number].append(item)
        else:
            dropped.append(index)
    return built, dropped


def is_integer(value) -> bool:
    return type(value) is int


def annotation_problems(text: str, result: dict, annotations: List[dict], built, dropped, originals: List[dict]):
    """The annotation gate, checked against what sense_annotations built,
    and against `annotations`, which must be a copy taken before it ran:
    `originals` are the flat annotations sense_annotations was given, which
    no piece may share an object with: every flat annotation accounted for exactly once, kept whole, split into
    pieces (at most one in a sense) that with the labels and whitespace they
    skip cover its span exactly, or wholly in labels; each piece a new object inside its
    sense's text, its text that slice, its type and data its source's.
    Offsets and sources must be integers (not True or 1.0)."""
    pieces = result["pieces"]
    problems, fates, covered = [], {"kept": 0, "label": 0, "cut": 0}, {}
    for number, items in enumerate(built):
        piece = pieces[number]
        own = text[piece["textStart"]:piece["textEnd"]]
        for item in items:
            source = item.get("source")
            if not is_integer(source) or not 0 <= source < len(annotations):
                problems.append(f"a piece from no flat annotation at {piece['textStart']}")
                continue
            if any(item is a or item.get("data") is not None and item.get("data") is a.get("data")
                   for a in originals):
                problems.append(f"a piece of annotation {source} is not a copy")
            payload = {key: value for key, value in item.items() if key not in ("start", "end", "text", "source")}
            if payload != {key: value for key, value in annotations[source].items()
                           if key not in ("start", "end", "text")}:
                problems.append(f"a piece of annotation {source} doesn't carry its type and data")
            if not (is_integer(item["start"]) and is_integer(item["end"])) or \
                    not 0 <= item["start"] < item["end"] <= len(own):
                problems.append(f"a piece out of its sense's text at {piece['textStart']}")
                continue
            if item["text"] != own[item["start"]:item["end"]]:
                problems.append(f"a piece's text isn't its slice at {piece['textStart'] + item['start']}")
            covered.setdefault(source, []).append(
                (piece["textStart"] + item["start"], piece["textStart"] + item["end"], number))
    skipped = []
    for piece in pieces:
        skipped += [(piece["start"], piece["textStart"]), (piece["textEnd"], piece["end"])]
    drops = Counter()
    for index in dropped:
        if not is_integer(index) or not 0 <= index < len(annotations):
            problems.append(f"a dropped annotation {index!r} that isn't one")
            continue
        drops[index] += 1
    problems += [f"annotation {index} dropped {count} times" for index, count in drops.items() if count > 1]
    for index, annotation in enumerate(annotations):
        start, end = annotation["start"], annotation["end"]
        if not (is_integer(start) and is_integer(end)) or not 0 <= start < end <= len(text) \
                or annotation.get("text", text[start:end]) != text[start:end]:
            problems.append(f"annotation {index} isn't in the text where it says")
            continue
        here = sorted(covered.get(index, []))
        if index in drops:
            if here:
                problems.append(f"annotation {index} both dropped and kept")
            elif sum(max(0, min(end, high) - max(start, low)) for low, high in skipped) != end - start or not any(
                    piece["label"] is not None and piece["start"] < end and start < piece["labelEnd"]
                    for piece in pieces):
                problems.append(f"annotation {index} dropped outside the labels")
            fates["label"] += 1
            continue
        if not here:
            problems.append(f"annotation {index} lost")
            continue
        if any(low < start or high > end for low, high, _ in here) or any(
                later[0] < earlier[1] for earlier, later in zip(here, here[1:])):
            problems.append(f"annotation {index} duplicated or out of its span")
            continue
        if len({number for _, _, number in here}) != len(here):
            # Within one sense an annotation stays whole: it is cut only
            # where a label falls between its pieces.
            problems.append(f"annotation {index} cut within one sense")
            continue
        length = sum(high - low for low, high, _ in here) + sum(
            max(0, min(end, high) - max(start, low)) for low, high in skipped)
        if length != end - start:
            problems.append(f"annotation {index} not covered exactly")
        fates["kept" if len(here) == 1 and here[0][:2] == (start, end) else "cut"] += 1
    return problems, fates


# ---------------------------------------------------------------- the audit

def label_parts(record):
    """A record's parts, each (verdict, reason, rank)."""
    if "parts" not in record:
        return [(record["verdict"], record.get("reason"), record["rank"])]
    parts = []
    for written, rank in zip(record["parts"], record["partRanks"]):
        verdict, _, reason = written.partition(" (")
        parts.append((verdict, reason[:-1] if reason.endswith(")") else None, rank))
    return parts


# Entries the gate lets keep ten or more unsettled labels, each read and why.
# An entry on it stays flat (an unsettled label makes it ineligible).
UNSETTLED_EXCEPTIONS = {
    "BDB-10492": "תַּחַת: no bold I. (Aquifer prints \"—1. as adv. accus.\"), \"II. as prep.\" runs on after "
                 "\"Ez 47:1 b\" with no clause end, and \"III compounds\" is bare; what follows II. is held.",
    "BDB-4730": "לְ: under 5, a second \"c.\" (\"c. attached to advbs.\") follows \"c. as periph. for the st. c.\", "
                "so the letters and bracketed letters after it step back.",
    "BDB-2401": "הָלַךְ: under Qal I. 5 f, the bracketed numbers restart, \"(1) … (3) (1) … (1)\", with no "
                "level printed between; what follows is held.",
    "BDB-8477": "קוֺל: under 2., a second \"2.\" where b. is meant (\"2. thunder-clap\"); c.–m. and 3. after "
                "it are held.",
    "BDB-7102": "על: no roman I.–III. is bold in Aquifer, so \"IV. Compounds\" has no series, and \"c. עַל "
                "alone\" under 9 has no a. or b.; what follows is held.",
    "BDB-6794": "עַד: \"I. prep.1 of space\" prints its 1 plain, run into \"prep.\", so \"2. Of time\" has "
                "no 1.; its letters are held.",
}

CORRECTION_LIST = {"(I) for (1)": "parenRomanForNumber", "missing period": "missingPeriods",
                   "unclosed bracket": "unclosedBrackets", "I. for 1.": "oneMisread", "l. for 1.": "oneMisread",
                   "1. for l.": "oneMisread", "1. for I.": "oneMisread", "plain for bold": "plainForBold",
                   "Hebrew letter for a letter": "hebrewForLetter", "Greek χ for c": "greekForLetter"}

# Rules that infer a sense, or take one away, beyond its series and syntax:
# an entry they touch is not eligible until read.
INFERRED = ("alphaAsA", "summaryLists", "stemsByRestart")
CORRECTION_LISTS = ("stemSpellings", "missingPeriods", "oneMisread", "unclosedBrackets", "parenRomanForNumber",
                    "alphaAgainstA", "italicForBold", "plainForBold", "hebrewForLetter", "greekForLetter")


def eligibility(result: dict, os_disagrees: bool) -> List[str]:
    """Why an entry's outline may not be nested yet (none: eligible). The
    predicate re-derived for this parser: an outline with no unsettled
    label, no inferred sense, no printed gap, no correction candidate, no
    sense under the head, no stem left as text beside stem senses (nor in
    the head's part of speech beside stem headings), no stem section
    starting after its heading, and
    Open Scriptures' top labels not disagreeing."""
    reasons = []
    records = result["labels"]
    if not any(record["verdict"] == "sense" for record in records):
        return ["no outline"]
    if any(verdict == "unsettled" for record in records for verdict, _, _ in label_parts(record)):
        reasons.append("unsettled label")
    if any(result["lists"][name] for name in INFERRED):
        reasons.append("inferred sense")
    if result["skips"]:
        reasons.append("printed gap")
    if any(result["lists"][name] for name in CORRECTION_LISTS):
        reasons.append("correction candidate")
    if result["headChildren"]:
        reasons.append("senses under the head")
    if result["lists"]["stemsInHeadBesideStems"]:
        reasons.append("stem in the head beside stem headings")
    if result["lists"]["stemSectionsAfterHeading"]:
        reasons.append("stem section after its heading")
    stems = [record for record in records if record["rank"] == "stem"]
    if any(record["verdict"] == "sense" for record in stems) and any(
            item["atClauseStart"] for item in result["lists"]["stemsNotHeading"]):
        reasons.append("stem left as text beside stem senses")
    if os_disagrees:
        reasons.append("Open Scriptures disagrees")
    return reasons


def top_labels(result: dict) -> List[str]:
    return [child.label for child in result["senses"] if isinstance(child, Sense) and child.kind == "label"]


def normalised_label(label: str) -> str:
    label = label.strip().strip(".").strip("[]")
    stem = normalised_stem(label) or normalised_stem(label + ".")
    if stem:
        return stem
    return label.strip("()")


def open_scriptures_entries(model: dict, path: Path = OPEN_SCRIPTURES):
    """BDB-N -> the Open Scriptures <entry> element item 4's alignment pairs
    with it; None if the XML is not there."""
    xml = path / "BrownDriverBriggs.xml"
    if not xml.exists():
        return None
    import xml.etree.ElementTree as ET
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bdb_aquifer_strongs as strongs
    ours = strongs.model_entries(model)
    theirs = strongs.read_open_scriptures_bdb(xml)
    strongs.mend_pages(theirs)
    groups = strongs.printed_entries(model)
    for entry in ours:
        entry.continuation = entry.key in groups and groups[entry.key][0] != entry.key
    matched = strongs.matched_entries(ours, theirs, Counter())
    elements = {element.get("id"): element for element in ET.parse(xml).iter(strongs.NS + "entry")}
    return {key: elements[their] for their, key in matched.items() if their in elements}


def open_scriptures_top_labels(model: dict, path: Path = OPEN_SCRIPTURES) -> Optional[Dict[str, List[str]]]:
    """BDB-N -> Open Scriptures' top-level labels for the entry item 4's
    alignment pairs with it; None if the XML is not there. A report only."""
    paired = open_scriptures_entries(model, path)
    if paired is None:
        return None
    import bdb_aquifer_strongs as strongs
    labels = {}
    for key, element in paired.items():
        top = []
        for sense in element.findall(strongs.NS + "sense"):
            stem = sense.find(strongs.NS + "stem")
            label = sense.get("n") or (stem.text if stem is not None else None)
            if label:
                top.append(label)
        labels[key] = top
    return labels


def same_labels(ours: List[str], theirs: List[str]) -> bool:
    """Whether two top-label sequences agree, a stem's spellings matched."""
    def one(label):
        label = label.strip().strip(".").strip("[]").strip("()")
        if re.match(r"[A-Z][a-zōô‛`'’‘]", label):
            key = re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", label.lower()))
            return key[:4]
        return label
    return [one(label) for label in ours] == [one(label) for label in theirs]


# The single-level sample read against the 1906 print, with the outline
# each reader confirmed (labels as stored): the audit lists any entry that is
# no longer eligible and single-level, or whose outline changed.
SAMPLE_FILE = REPOSITORY_ROOT / "sources/bdb_aquifer/single_level_sample.json"


def stored_listing(tree: list) -> str:
    """The outline as the readers were shown it: labels as stored (with
    their periods), a corrected label as read, an unlabelled paragraph "¶"."""
    def node(item):
        name = "0" if item["kind"] == "head" else "¶" if item.get("label") is None else item.get("read") or item["label"]
        children = item.get("senses") or []
        return name + (" [" + " ".join(node(child) for child in children) + "]" if children else "")
    return " | ".join(node(item) for item in tree) if tree else "0"


# The outlines readers confirmed against the 1906 print, and those a reader
# disagreed with: the reading gate's evidence (see audit()). "confirmed"
# holds each entry's confirmed listing (labels as stored), the read, and for
# an entry whose stem sections' starts a reader checked, the starts as shown
# (stem_starts), or why a routed entry's were never shown (startsNotShown,
# which keeps it flat); "held" an entry whose latest read disagreed, which stays
# flat until its record goes; "dismissed" a disagreement a ruling settled.
CONFIRMED_FILE = REPOSITORY_ROOT / "sources/bdb_aquifer/confirmed_outlines.json"
# Printed text the CC0 digitisation leaves out (sources/bdb_aquifer/
# supplements.json): an entry with a gap not yet filled stays flat.
SUPPLEMENTS_FILE = REPOSITORY_ROOT / "sources/bdb_aquifer/supplements.json"


def gap_records(gaps: Optional[List[dict]] = None) -> List[dict]:
    """The gaps given (as load_all() read and checked them), or else the file's."""
    return json.loads(SUPPLEMENTS_FILE.read_text(encoding="utf-8"))["gaps"] if gaps is None else gaps


def open_gaps(gaps: Optional[List[dict]] = None) -> set:
    """The entries with printed text missing and not yet transcribed."""
    return {gap["entry"] for gap in gap_records(gaps) if "text" not in gap}


def filled_gaps(gaps: Optional[List[dict]] = None) -> Dict[str, Dict[str, str]]:
    """Each entry's gaps filled from the print: id → the transcription's
    digest (a confirmation names both, so an edited fill needs a new read)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bdb_aquifer_supplements as supplements
    filled: Dict[str, Dict[str, str]] = {}
    for gap in gap_records(gaps):
        if "text" in gap:
            filled.setdefault(gap["entry"], {})[gap["id"]] = supplements.text_digest(gap)
    return filled
MAX_DEPTH = 8                   # a lexicon 3.0 tree's levels


def stem_starts(text: str, tree: list) -> List[str]:
    """Where each stem heading's section starts, at every level, as a
    boundary reader was shown it: about eight words either side, the stem
    marked «», then each other place the same stem is named."""
    def quote(at, end, words=8):
        before = " ".join(text[:at].split()[-words:])
        after = " ".join(text[end:].split()[:words])
        return f"…{before} «{text[at:end]}» {after}…"

    def every(nodes):
        for node in nodes:
            yield node
            yield from every(node.get("senses") or [])
    lines = []
    for node in every(tree):
        if node["kind"] != "stem":
            continue
        label = re.match(r"[A-Z][^\s.,;:()\[\]]*\.?", text[node["start"]:])
        end = node["start"] + (label.end() if label else len(node["label"]))
        own = normalised_stem(node["label"].split()[0])
        lines.append(f"- {node['label']}: starts at {quote(node['start'], end)}")
        for mention in STEM_WORD.finditer(text):      # as the routing reads mentions
            if mention.start() != node["start"] and normalised_stem(mention.group()) == own:
                lines.append(f"    also named at {quote(mention.start(), mention.end())}")
    return lines


def reading_gate(eligible: List[str], single: set, routed: set, outlines: Dict[str, dict],
                 starts_now: Dict[str, List[str]], depth_of: Dict[str, int], gaps: Optional[List[dict]] = None):
    """The entries that nest (CONFIRMED_FILE): eligible, with no printed
    text missing (SUPPLEMENTS_FILE), not held, and
    either single-level with no unlabelled paragraph (the single-level
    sample stands for them) or with the confirmed listing; and, if its
    stem starts were routed to a reader, with the confirmed starts; and no
    deeper than a 3.0 tree goes. Returns them, the eligible entries kept
    flat by reason, and every confirmed record that no longer holds: its
    entry no longer eligible, or its listing or starts changed. A changed
    confirmation is listed, never silently dropped: the emitter refuses to
    write while any is."""
    evidence = json.loads(CONFIRMED_FILE.read_text(encoding="utf-8"))
    confirmed, held = evidence["confirmed"], evidence["held"]
    missing, supplemented = open_gaps(gaps), filled_gaps(gaps)
    nest, flat = [], Counter()
    for key in eligible:
        listing = stored_listing(outlines[key].get("tree", []))
        record = confirmed.get(key)
        if key in missing:
            flat["printed text missing"] += 1
        elif key in supplemented and not (record and record.get("supplements") == supplemented[key]
                                          and record["listing"] == listing):
            # Text put back from the print: its outline is read afresh,
            # the sample of 100 does not stand for it.
            flat["supplemented, outline not confirmed"] += 1
        elif key in held:
            flat["a reader disagreed"] += 1
        elif (key not in single or "¶" in listing) and not (record and record["listing"] == listing):
            flat["outline not confirmed"] += 1
        elif key in routed and not (record and record.get("starts") == starts_now[key]):
            flat["stem starts not confirmed"] += 1
        elif depth_of[key] > MAX_DEPTH:
            flat["deeper than a 3.0 tree"] += 1
        else:
            nest.append(key)
    eligible_set = set(eligible)
    changed = sorted((key for key, record in confirmed.items()
                      if key not in eligible_set
                      or record["listing"] != stored_listing(outlines[key].get("tree", []))
                      or ("starts" in record and record["starts"] != starts_now[key])
                      # Newly routed, its starts never read: unless the record
                      # says why they were not (startsNotShown).
                      or (key in routed and "starts" not in record and "startsNotShown" not in record)
                      # Confirmed before its supplements went in.
                      or record.get("supplements", {}) != supplemented.get(key, {})),
                     key=lambda key: int(key.split("-")[1]))
    return nest, flat, changed


def audit(entries: List[dict], lexicon: Dict[str, dict], os_labels: Optional[Dict[str, List[str]]] = None,
          gaps: Optional[List[dict]] = None) -> dict:
    """The outline audit: each entry's proved tree, counts by verdict, rank
    and reason, the owner lists, the gates, the eligibility predicate and
    the correction candidates."""
    def around(text, position):
        return text[max(0, position - 50):position + 50].replace("\n", " ⏎ ")

    verdicts, by_rank, reasons, depths = Counter(), {}, Counter(), Counter()
    owner, outlines, unsettled, skips = {}, {}, [], []
    fates = Counter()
    gate_problems, lost, senses, outlined, entries_unsettled = [], 0, 0, 0, 0
    eligible, by_reason, first_reason, single_level, boundary_reads = [], Counter(), Counter(), [], []
    starts_now: Dict[str, List[str]] = {}
    depth_of: Dict[str, int] = {}
    token_counts = Counter()
    os_compared = os_disagreements = 0
    for entry in sorted(entries, key=lambda item: item["entry"]):
        key = entry["key"]
        sense = lexicon[key]["senses"][0]["definition"]
        text = sense["text"]
        flat = sense.get("annotations", [])
        if text != entry_text(entry):
            gate_problems.append({"entry": key, "problem": "the lexicon's text is not the model's"})
            continue
        result = outline(entry, text, flat)
        token_counts.update(result["counts"])
        outlines[key] = {"listing": result["listing"], **({"tree": result["tree"]} if result["tree"] else {})}
        depths[result["depth"]] += 1
        for problem in partition_problems(text, result):
            gate_problems.append({"entry": key, "problem": problem})
        reference = copy.deepcopy(flat)
        built, dropped = sense_annotations(text, result, flat)
        problems, entry_fates = annotation_problems(text, result, reference, built, dropped, flat)
        # Strictly: True == 1 in Python, so compare their JSON.
        if json.dumps(flat, sort_keys=True, ensure_ascii=False) != json.dumps(reference, sort_keys=True,
                                                                             ensure_ascii=False):
            problems.append("the flat annotations changed while they were split")
        lost += len(problems)
        gate_problems += [{"entry": key, "problem": problem} for problem in problems]
        fates.update(entry_fates)
        count = 0
        for record in result["labels"]:
            for verdict, reason, rank in label_parts(record):
                verdicts[verdict] += 1
                by_rank.setdefault(rank, Counter())[verdict] += 1
                reasons[f"{verdict}: {reason or '-'}"] += 1
                senses += verdict == "sense"
                count += verdict == "unsettled"
        if any(record["verdict"] == "sense" for record in result["labels"]):
            outlined += 1
        if count:
            entries_unsettled += 1
            unsettled.append({"entry": key, "headword": entry["headword"], "unsettled": count,
                              "outline": result["listing"]})
        for name, items in result["lists"].items():
            for item in items:
                at = item["at"] if isinstance(item, dict) else item
                details = {k: v for k, v in item.items() if k != "at"} if isinstance(item, dict) else {}
                owner.setdefault(name, []).append({"entry": key, **details, "context": around(text, at)})
        skips += [{"entry": key, **{k: v for k, v in skip.items() if k != "at"},
                   "context": around(text, skip["at"])} for skip in result["skips"]]
        ours_top = [normalised_label(label) for label in top_labels(result)]
        theirs_top = (os_labels or {}).get(key)
        disagrees = False
        if theirs_top and ours_top:
            os_compared += 1
            disagrees = not same_labels(ours_top, [normalised_label(label) for label in theirs_top])
            os_disagreements += disagrees
        why = eligibility(result, disagrees)
        if not why:
            eligible.append(key)
            starts_now[key] = stem_starts(text, result["tree"])
            depth_of[key] = result["depth"]
            if result["lists"]["stemBoundaryReads"]:
                boundary_reads.append(key)
            if result["depth"] == 1:
                single_level.append(key)
        else:
            for reason in why:
                by_reason[reason] += 1
            first_reason[why[0]] += 1
    unsettled.sort(key=lambda item: (-item["unsettled"], item["entry"]))
    labels = sum(verdicts.values())
    heavy = [item["entry"] for item in unsettled if item["unsettled"] >= 10]
    gate = {
        "partitionProblems": len(gate_problems) - lost,
        "annotationsLost": lost,
        "annotationFates": dict(fates),
        "unsettledShare": round(verdicts["unsettled"] / labels, 4) if labels else 0,
        "unsettledCeiling": 0.03,
        "entriesWithUnsettled": entries_unsettled,
        "entriesCeiling": 130,
        "entriesWithTenOrMore": heavy,
        "notOnExceptionList": [key for key in heavy if key not in UNSETTLED_EXCEPTIONS],
        "exceptionsNotHeavy": sorted(key for key in UNSETTLED_EXCEPTIONS if key not in heavy),
    }
    # In integers: unsettled labels at most 3 in 100.
    gate["passes"] = (not gate_problems and verdicts["unsettled"] * 100 <= 3 * labels and entries_unsettled <= 130
                      and not gate["notOnExceptionList"])
    confirmed = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["entries"]
    sample = sorted(confirmed, key=lambda key: int(key.split("-")[1]))
    single = set(single_level)
    nest, flat_by_reason, confirmed_changed = reading_gate(eligible, single, set(boundary_reads), outlines,
                                                           starts_now, depth_of, gaps)
    corrections_found = {name: owner.get(name, []) for name in CORRECTION_LISTS}
    nested = [key for key in eligible if key not in set(single_level)]
    # Eligible entries whose stem sections' starts a reader must confirm
    # before they nest (see outline()).
    return {
        "counts": {
            "entries": len(entries),
            "entriesOutlined": outlined,
            "labelledSenses": senses,
            "labels": labels,
            "byVerdict": dict(verdicts),
            "byRank": {rank: dict(counter) for rank, counter in by_rank.items()},
            "reasons": dict(reasons.most_common()),
            "skips": len(skips),
            "tokens": dict(token_counts),
            "ownerLists": {name: len(items) for name, items in sorted(owner.items())},
            "entriesByDepth": {str(depth): count for depth, count in sorted(depths.items())},
            "openScripturesCompared": os_compared,
            "openScripturesDisagreements": os_disagreements,
        },
        "gate": gate,
        "gateProblems": gate_problems,
        "predicate": {
            "eligible": len(eligible),
            "eligibleSingleLevel": len(single_level),
            "eligibleNested": len(nested),
            "ineligibleByReason": dict(by_reason.most_common()),
            "ineligibleByFirstReason": dict(first_reason.most_common()),
            "singleLevelSample": sample,
            "singleLevelSampleChanged": [key for key in sample if key not in single
                                         or stored_listing(outlines[key].get("tree", [])) != confirmed[key]],
            "eligibleEntries": eligible,
            "boundaryReads": boundary_reads,
            "boundaryReadsNested": sum(key not in set(single_level) for key in boundary_reads),
            "nest": nest,
            "nestNested": sum(key not in single for key in nest),
            "nestSingleLevel": sum(key in single for key in nest),
            "flatByReason": dict(flat_by_reason.most_common()),
            "confirmedChanged": confirmed_changed,
        },
        "corrections": {name: {"count": len(items), "items": items} for name, items in corrections_found.items()},
        "ownerLists": {name: items for name, items in owner.items() if name not in CORRECTION_LISTS},
        "skips": skips,
        "mostUnsettled": unsettled[:50],
        "outlines": outlines,
    }


# ---------------------------------------------------------------- the baseline

def listing_tree(listing: str) -> list:
    """A listing ("0 | 1 [a b] | 2") as a nested list of (label, children)."""
    tokens = re.findall(r"\[|\]|\||[^\s\[\]|]+", listing)
    stack = [[]]
    last = None
    for token in tokens:
        if token == "|":
            continue
        if token == "[":
            stack.append(last[1])
        elif token == "]":
            stack.pop()
        else:
            last = (token, [])
            stack[-1].append(last)
    return stack[0]


def comparable(tree: list) -> list:
    """A tree with the head, unsettled marks, remarks and segments dropped
    (they hold no labelled sense of their own), gender marks read as the
    letters they stand for, and stems by the stem they name."""
    out = []
    for label, children in tree:
        if label.startswith("?") or label in ("rem", "hr", "¶"):
            out += comparable(children)
            continue
        if label == "0":
            out += comparable(children)
            continue
        if label.startswith("(f=") or label.startswith("(m="):
            label = label[1]
        stem = normalised_stem(label) or normalised_stem(label + ".")
        if stem is None and re.match(r"[A-Z][a-z`‛']", label):
            stem = old_stem(label)
        out.append((stem or label, comparable(children)))
    return out


def old_stem(label: str) -> Optional[str]:
    """A stem as the old listings spell it ("Niph`al", "Hithpa`el")."""
    key = re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", label.lower()))
    full = {"qal": "qal", "niphal": "niphal", "piel": "piel", "pual": "pual", "hiphil": "hiphil",
            "hophal": "hophal", "hithpael": "hithpael", "polel": "polel", "pilel": "pilel", "poel": "poel",
            "polal": "polal", "pulal": "pulal", "pilpel": "pilpel", "hithpolel": "hithpolel",
            "hithpoel": "hithpoel", "hithpalpel": "hithpalpel", "peal": "peal", "pael": "pael",
            "haphel": "haphel", "hithpeel": "hithpeel", "hithpaal": "hithpael", "peil": "peil",
            "ithpeel": "ithpeel", "ithpaal": "ithpaal", "shaphel": "shaphel", "hothpaal": "hothpaal",
            "palpel": "palpel", "polpal": "polpal", "tiphel": "tiphel", "nithpael": "nithpael",
            "poal": "poal", "pealal": "pealal", "ishtaphal": "ishtaphal", "hophil": "hophal"}
    return full.get(key)


def flatten(tree: list, prefix=()) -> List[Tuple[str, ...]]:
    out = []
    for label, children in tree:
        path = prefix + (label,)
        out.append(path)
        out += flatten(children, path)
    return out


def baseline(scan_dir: Path, scan_ids: Dict[str, str], outlines: Dict[str, dict]) -> dict:
    """The new outlines against the scan check of 2026-12-03: for the
    entries whose old outline the print confirmed, agree or disagree (and
    how); for the others, their findings, to judge one by one."""
    results = json.loads((scan_dir / "scan_result_a.json").read_text(encoding="utf-8")) + json.loads(
        (scan_dir / "scan_result_b.json").read_text(encoding="utf-8"))
    checked = {item["id"]: item for item in json.loads((scan_dir / "scan_check_entries.json").read_text(
        encoding="utf-8"))}
    agree, disagree, findings, unmapped = [], [], [], []
    for item in results:
        key = scan_ids.get(item["id"])
        if key not in outlines:
            # No entry here to compare: neither agreement nor disagreement.
            unmapped.append({"old": item["id"], "entry": key})
            continue
        ours = outlines[key]["listing"]
        old = checked[item["id"]]["outline"]
        row = {"old": item["id"], "entry": key, "page": checked[item["id"]]["page"], "confirmed": old,
               "new": ours}
        if item["status"] == "agrees":
            same = comparable(listing_tree(old)) == comparable(listing_tree(ours))
            if not same:
                a, b = set(flatten(comparable(listing_tree(old)))), set(flatten(comparable(listing_tree(ours))))
                row["missing"] = ["/".join(p) for p in sorted(a - b)]
                row["extra"] = ["/".join(p) for p in sorted(b - a)]
            (agree if same else disagree).append(row)
        else:
            # Only each finding's kind and label: its notes quote the old
            # digitisation's text, which stays out of the outputs.
            row["findings"] = [{"kind": finding["kind"], "label": finding["label"]} for finding in item["findings"]]
            findings.append(row)
    return {"confirmedAgree": agree, "confirmedDisagree": disagree, "printDisagreed": findings, "unmapped": unmapped}


# ---------------------------------------------------------------- main

def load(model_path: Path, lexicon_path: Path, ledger: Optional[Path] = None,
         supplied: Optional[Path] = None) -> Tuple[dict, Dict[str, dict]]:
    """The source model with the corrections ledger applied, as the
    converter applies it, and the converter's lexicon by key."""
    model, document, _sha = load_inputs(model_path, lexicon_path, ledger, supplied)
    return model, {entry["key"]: entry for entry in document["entries"]}


def load_inputs(model_path: Path, lexicon_path: Path, ledger: Optional[Path] = None,
                supplied: Optional[Path] = None) -> Tuple[dict, dict, str]:
    """load()'s inputs: the prepared model (corrections ledger and
    supplements, as the converter prepares it), the converter's whole
    lexicon document and the SHA-256 of the bytes it was read from."""
    return load_all(model_path, lexicon_path, ledger, supplied)[:3]


def load_all(model_path: Path, lexicon_path: Path, ledger: Optional[Path] = None,
             supplied: Optional[Path] = None) -> Tuple[dict, dict, str, List[dict]]:
    """load_inputs(), and the gaps as read and checked with it: the reading
    gate is to use these, not another read of the file."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bdb_aquifer_corrections as corrections
    import bdb_aquifer_supplements as supplements
    import hashlib
    ledger = corrections.LEDGER if ledger is None else ledger
    supplied = SUPPLEMENTS_FILE if supplied is None else supplied
    # The lexicon must be the converter's for this ledger: a correction that
    # only adds bold leaves the text alone, so the text check cannot see it.
    # Each file is read once, and the bytes checked are the bytes used.
    lexicon_bytes = lexicon_path.read_bytes()
    items, ledger_sha = corrections.read(ledger)
    gaps, supplements_sha = supplements.read(supplied)
    report_path = lexicon_path.parent / "lexicon_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    glosses = GLOSSES_FILE
    glosses_bytes = glosses.read_bytes() if glosses.exists() else None   # read once: the bytes hashed are checked
    glosses_sha = hashlib.sha256(glosses_bytes).hexdigest() if glosses_bytes is not None else None
    if (report.get("lexiconSha256") != hashlib.sha256(lexicon_bytes).hexdigest()
            or report.get("correctionsSha256") != ledger_sha or report.get("supplementsSha256") != supplements_sha
            or report.get("glossesSha256") != glosses_sha):
        raise ValueError(f"{lexicon_path} was not converted with {ledger}, {supplied} and {glosses} as they stand: "
                         "run scripts/bdb_aquifer_lexicon.py again")
    if glosses_sha is not None:                   # the verdicts themselves of the reads as they stand
        import bdb_aquifer_gloss as gloss
        gloss.parse(glosses_bytes, ledger_sha, supplements_sha, str(glosses))   # StaleGlosses: a ValueError
    model = supplements.prepared(json.loads(model_path.read_text(encoding="utf-8")), items, gaps)
    return model, json.loads(lexicon_bytes.decode("utf-8")), hashlib.sha256(lexicon_bytes).hexdigest(), gaps


def main(argv: Optional[List[str]] = None) -> int:
    global SUPPLEMENTS_FILE
    default = SUPPLEMENTS_FILE
    try:
        return _main(argv)
    finally:
        SUPPLEMENTS_FILE = default    # --supplements is this run's only


def _main(argv: Optional[List[str]]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", type=Path, default=MODEL_FILE)
    parser.add_argument("--lexicon", type=Path, default=LEXICON_FILE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--scan-results", type=Path, help="the scan check's folder (scan_result_a/b.json, "
                        "scan_check_entries.json), for the baseline")
    parser.add_argument("--scan-ids", type=Path, help="old id -> BDB-N for the scan check's entries")
    parser.add_argument("--no-open-scriptures", action="store_true")
    parser.add_argument("--supplements", type=Path, help="the supplements the lexicon was converted with "
                        "(by default sources/bdb_aquifer/supplements.json)")
    parser.add_argument("--corrections", type=Path, help="the corrections ledger the lexicon was converted with "
                        "(by default scripts/bdb_aquifer_corrections.py's)")
    args = parser.parse_args(argv)
    path = args.output / AUDIT_FILE
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bdb_aquifer_corrections as corrections
    global SUPPLEMENTS_FILE
    if args.supplements:
        SUPPLEMENTS_FILE = args.supplements       # the reading gate's open gaps come from it too
    inputs = (args.model, args.lexicon, args.corrections or corrections.LEDGER, SUPPLEMENTS_FILE)
    if any(corrections.same_file(path, item) for item in inputs):
        print("Stopped: the audit would overwrite its input", file=sys.stderr)
        return 1
    try:
        model, document, _sha, gaps = load_all(args.model, args.lexicon, args.corrections, SUPPLEMENTS_FILE)
    except ValueError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    lexicon = {entry["key"]: entry for entry in document["entries"]}
    os_labels = None if args.no_open_scriptures else open_scriptures_top_labels(model)
    result = audit(model["entries"], lexicon, os_labels, gaps)
    if args.scan_results and args.scan_ids:
        result["baseline"] = baseline(args.scan_results, json.loads(args.scan_ids.read_text(encoding="utf-8")),
                                      result["outlines"])
    args.output.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts, gate, predicate = result["counts"], result["gate"], result["predicate"]
    print(f"Outline audit: {counts['entriesOutlined']:,} entries outlined, {counts['labelledSenses']:,} senses; "
          f"labels {dict(sorted(counts['byVerdict'].items()))}; unsettled in {gate['entriesWithUnsettled']} entries "
          f"({gate['unsettledShare']:.2%}); gate {'passes' if gate['passes'] else 'FAILS'}; eligible "
          f"{predicate['eligible']:,} ({predicate['eligibleNested']:,} nested, {predicate['eligibleSingleLevel']:,} "
          f"single-level); nest {len(predicate['nest']):,} ({predicate['nestNested']:,} nested); "
          f"confirmations changed {len(predicate['confirmedChanged'])}; written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
