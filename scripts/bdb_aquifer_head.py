#!/usr/bin/env python3
"""The printed head of a BDB entry: its part-of-speech mark.

BDB opens an entry with a dagger, a homograph numeral and the headword(s),
then the part of speech in bold ("n.m.", "vb.", "adj. gent.",
"n.pr.loc."). This module finds that mark in an entry's first text and
names it in the house vocabulary TBESG uses ("noun masculine", "verb",
"proper name, masculine"), as `partOfSpeech` on the entry's head sense.

The rule is fail-closed: where the mark could be read wrongly or only in
part, no part of speech, never a shorter or different one. The mark is
read token by token from a closed table, never as a whole:

- **Where.** The first bold run of the text, and only if everything before
  it is head: daggers, a homograph numeral (roman or arabic), the
  headword(s) in Hebrew with brackets, a query, "or", commas, "Kt"/"Qr"
  and each one's count of occurrences (":1191"); or the headword and a
  note, the head at most 200 characters: variant spellings joined by
  NOTE_JOINERS ("and", "&", "once", "Kt"…), citations, counts, a query on
  a Hebrew word, and inside a closed parenthesis or bracket only the
  grammars and authors its notes cite (NOTE_REFERENCES), their reference
  words and single letters ("† לְחֵם (K§ 54, 3. 7) n.m."). An allowlist:
  any other word, sign or script refuses, so a qualifier or
  cross-reference ("Perh.", "possibly", "v.", "cf.", "fr.", "="), "in" or
  "as", a table token, a sense label, ";" or a dash does. Prose ("גַּת
  wine-press. גַּת n.pr.") refuses: the mark may be another word's.
- **Tokens.** From the run's start, each token in the table inside the
  bold run; after it only a bracketed gender ("n." bold, then "[m.]"; inner
  spaces and a missing inner period read). No other token takes a bracket.
  Only the last token may lack its period ("n.pr.m"); a period standing
  apart ("n .pr. m.") gives none. A capital first letter is read as small
  inside the bold ("Interj.").
- **What ends it.** A word (the bold gloss: "n.f. bank"; one fused on,
  "vb.see"), a label ("n.pr.m. a."), "id.", Hebrew, a digit, a sign, or a
  stem: a stem, fused or not, is never the mark's ("vb. Pi.": "verb"),
  but is read past when denom. follows it in the bold ("vb. Pi. denom.":
  "verb denominative", as "vb. denom. Pi."). After a stem, a period
  standing apart ("vb. Pi.. denom.") gives none, and so does a misspelt
  denom. ("vb.Pidenom", "denomq."). One attribute may resume the mark in
  a bold span of its own after only the mark's superscript citation, a
  count or a space ("n.m.:Lv 2:14 **coll.**", "n. [m.] **pl.**": "noun
  masculine, collective"); the mark then ends there as any mark does.
  A second side may join it the same way: after only the mark's
  citation, a count and one comma, "&", "et" or "and" (bold or roman),
  then table tokens starting in bold ("n.m.:2 S 10:5 + and **f.**",
  "adj. and **subst.**", "**prep. and conj.**"); between the join word
  and the side only a note of how often it occurs ("& (seld.) m.",
  dropped from the name), of its citations ("and (Is 7:20) f."), or a
  dagger. See Names for the join; an attribute may resume after the
  side's citation ("& f.:v 22 coll."), and the mark ends there as any
  mark does.
  An abbreviation-like token not in the table, fused on or not ("n.
  prm.", "n.p.r.loc."), or a token the bold edge cuts ("Pers" bold, "."
  roman), gives none.
- **How it may end** (each a refusal, "the mark may go on" or the like):
  - E1, what touches its last token: the end of the text, a space, ",",
    ";", ":", "(", "—", a digit or a letter; "]" only when the head left a
    "[" open ("[נָקַף vb.]"). Anything else ("n..f.", "n.pr.loc.?") gives
    none.
  - E2, the rest of its bold run: nothing; a plain gloss (no period, digit,
    bracket or parenthesis; "," or ";" at either end); or it opens with a
    label, a stem or "id.", or is a superscript citation on the mark.
    Anything else may hide more mark ("n.pr.m.(loc.)", "pron. 1 pl.").
  - E3, what follows it, past spaces, commas, stems and a superscript
    citation: a table token ("n.f." then a roman "coll."), a bracket that is
    not a plain gloss ("n. [ט:]"), "et" or "vel", "and"/"or" before a
    bold word, a table token, an abbreviation, a stem or a form word, a
    parenthesis of mark tokens alone ("(m. et)", "(loc.)", "(?)") or one a
    table token follows. After "only" only denom. counts ("vb. only Pi.
    denom."; "n.f. only pl." is a usage note). A capital is read as small
    here only in a period-final word of two letters or more ("Denom.", "Pl.";
    not "Pr 28:23"). A grammatical word the table doesn't name ("adj.
    intrans.", "n.m. appell.") gives none too.
  - G, more mark in bold after it: up to the first label or stem heading
    or the head's dash (80 characters), any token of a bold span that can't
    stand alone (a gender, kind, modifier, denom., a join, pr.):
    "n.m.:Lv 2:14 **coll.**", "n.m.:2 S 10:5 and **f.**:Is 15:2". One in a
    parenthesis is a usage note ("(**f.**:Jb 36:32)"), a span opening with
    a class word is another mark ("= **n.pr.loc.**"); a one-letter gender
    is not a label.
- **The tables.** PRINTED holds tokens the print's own abbreviation list
  has (sources/bdb_aquifer/abbreviations.json; "pr." as part of "n.pr.");
  UNLISTED the rest, each one the print uses but its list leaves out.
  A test holds both to the file.
- **Names.** A noun's gender follows it ("noun masculine"; BDB's brackets
  for an inferred gender stay: "noun [masculine]"); anything else follows
  after commas ("noun feminine, plural", "adjective, gentilic",
  "proper name, place"). "pr." alone is BDB's pronoun ("demonstr. pr.
  f." is "demonstrative pronoun, feminine"); "vb. denom." is "verb
  denominative", and on a noun or adjective denom. is an attribute ("n.m.
  denom.": "noun masculine, denominative"); "adj. vb." is "adjective,
  verbal", as "adj. verb." is. One join ("et", "&") is " / " in print order: two
  whole marks ("adj. et n. gent.": "adjective / noun, gentilic"), or one
  gender or kind sharing the mark before it ("n.m. et f.": "noun
  masculine / feminine"; "n.pr.m. et loc.": "proper name, masculine /
  place"); a kind joins only on a proper name, and the same value on
  both sides, two joins or a join at the end give none. A mark whose
  tokens don't fit that grammar (two classes, a gender on a verb, no
  class: "m., f.") gives none and is listed.

Known limits, left by decision (review rounds 1–8; the census, the
property test and the hand list in the tests guard the corpus as it is):
the words E3 looks past are a closed list (QUALIFIERS, "only", stems), so
a qualifier not on it before a mark token ("n.f. rarely coll.") or a mark
token that lost both its bold and its period and is capitalised ("adj.
gent. Pl of") can still leave a name without a modifier ("noun feminine"
for "noun feminine, collective"). The class word is never wrong in these
cases, and none is left in the corpus (the census lists every table token
after a named mark, pinned).

read() is pure: text and its annotations in, a Head out. The converter
writes the name on sense "1"; the nested assembler reads it again from the
flat sense and requires the same, its mark inside the head piece, before
moving it onto sense "0".
"""

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bdb_aquifer_outline as outline  # noqa: E402

# token -> (role, value). Roles: class, proper (the "pr." of "n.pr."),
# gender, kind (a proper name's kind), attr (after commas), prefix (before
# the class word), denom, join ("et", "&").
PRINTED: Dict[str, Tuple[str, str]] = {
    "n.": ("class", "noun"), "vb.": ("class", "verb"), "adj.": ("class", "adjective"),
    "adv.": ("class", "adverb"), "subst.": ("class", "substantive"), "part.": ("class", "particle"),
    "conj.": ("class", "conjunction"),
    "pr.": ("proper", "proper name"),
    "loc.": ("kind", "place"), "gent.": ("kind", "people"), "div.": ("kind", "deity"),
    "pers.": ("kind", "person"),                    # the print's "pers." (person); "Pers." is Persian
    "pl.": ("attr", "plural"), "sg.": ("attr", "singular"), "coll.": ("attr", "collective"),
    "abstr.": ("attr", "abstract"),
}
# Capitals the print's list of abbreviations defines as other words than
# the table's small tokens: never read as small ("Pers." Persian, "Comm."
# Commentary).
OTHER_CAPITALS = {"Pers.", "Comm."}
UNLISTED: Dict[str, Tuple[str, str]] = {
    "prep.": ("class", "preposition"), "interj.": ("class", "interjection"), "pron.": ("class", "pronoun"),
    "m.": ("gender", "masculine"), "f.": ("gender", "feminine"),
    "[m.]": ("gender", "[masculine]"), "[f.]": ("gender", "[feminine]"), "comm.": ("gender", "common"),
    "terr.": ("kind", "territory"), "dei": ("kind", "deity"), "mont.": ("kind", "mountain"),
    "fl.": ("kind", "river"), "flum.": ("kind", "river"),
    "du.": ("attr", "dual"), "indecl.": ("attr", "indeclinable"), "indeclinable.": ("attr", "indeclinable"),
    "verb.": ("attr", "verbal"), "verbal.": ("attr", "verbal"), "verbal": ("attr", "verbal"),
    "denom.": ("denom", "denominative"),
    "demonstr.": ("prefix", "demonstrative"), "interrog.": ("prefix", "interrogative"),
    "et": ("join", " / "), "&": ("join", " / "),
}
TABLE = {**PRINTED, **UNLISTED}
# A gentilic adjective or noun is "gentilic", a proper name's people "people".
GENTILIC = "gentilic"

# A headword, bracketed or not, with BDB's count of its occurrences after it
# ("אָב:1191"). A dagger may stand inside the bracket ("[† H]"), a query
# after the word ("[H?]"); two spellings may be joined by "or".
# The masks for a Hebrew word and a citation in a head's shape: characters
# no printed text holds, so a Latin "H" or "C" ("van d. H.") stays a letter.
HEB, CIT = "\ue000", "\ue001"
NUMERAL = r"(?:(?:I|II|III|IV|V|VI|\d+)\.\s*)?"
# Atomic groups: each headword and separator is read once, never re-split,
# so a long run of forms can't make the match backtrack exponentially.
HEADWORD = r"(?>[\[(]*(?:†\s*)?" + HEB + r"\s*\??[\])]*(?:\s*:\s*\d+)?)"
SEPARATOR = r"(?>\s*(?:,|or|Kt,?|Qr,?)\s*|\s*)"
HEAD_PREFIX = re.compile(r"[‡†\s]*+" + NUMERAL + HEADWORD +
                         r"(?:" + SEPARATOR + HEADWORD + r")*+\s*+(?:Kt|Qr)?,?\s*")
# A head with a note before its mark: it opens with the headword; the note
# (variant spellings, citations, counts, grammar references: "† אַבְדָן, &
# אָבְדַן (cstr.) n.[m.]", "† לְחֵם (K§ 54, 3. 7) n.m.") holds no word that
# changes what the mark says or whose mark it is.
HEAD_START = re.compile(r"[‡†\s]*(?:(?:I|II|III|IV|V|VI|\d+)\.?\s*)?[\[(]*(?:†\s*)?" + HEB)
# The single letter the closed lists below let through that is a
# cross-reference: "v." (vide), any case. A qualifier ("perh.", "cf.", "so",
# "fr.", "dub.", "pl.") is on none of them, so it refuses.
NOTE_BLOCKS = {"v.", "v"}
# These qualify the spelling after them ("and (rarely) H"); with none after
# them they would qualify the mark ("(rarely) n.f."), so they refuse there.
NOTE_FREQUENCY = {"and", "&", "once", "also", "later", "oftener", "rarely", "seldom"}
# Outside a parenthesis or bracket only these join the spellings ("† עֹז, and
# (rarely) עוֺז", "† אֵפוֺד (28 t.) & אֵפֹד"); any other word is prose the
# mark may not be the headword's after ("גַּת wine-press. גַּת n.pr.").
NOTE_JOINERS = {"and", "&", "once", "also", "later", "oftener", "rarely", "seldom", "Kt", "Qr", "c.", "art.",
                "etc.", "t.", "sf.", "cstr.", "abs."}
NOTE_LENGTH = 200                                    # characters of the note as printed
NOTE_LATIN = "A-Za-z\u00C0-\u024F‘’ʿ"
# Inside a note's brackets only these: the grammars and authors its notes
# cite, by the print's own abbreviations ("K§" Kautzsch, "LagBN" Lagarde,
# "Ol." Olshausen, "Sta§" Stade, "FrMM" Frensdorff, "BaNB" Barth), the
# words of its references ("van d. H.", "erron."), a "§", and a single
# ASCII letter (a subsection, a homograph numeral, a siglum: "K§ 57 a",
# "[I. H]", "(D138)"). A closed list: the print's list of abbreviations also
# names doubt, comparison and derivation ("qy.", "cp.", "fr."), so it can't
# be the allowlist.
NOTE_REFERENCES = {"K§", "LagBN", "Ol.", "Sta§", "FrMM", "BaNB", "§"}
NOTE_REFERENCE_WORDS = {"van", "d.", "H.", "erron.", "Kt."}   # those the corpus's notes use ("exc." would except)
LETTERS = "A-Za-z\u00C0-\u024F‘’ʿ"                  # accented stems: "Pō‘."
# A token: a bracketed gender ("[m.]", "[ m.]", "[m]") or a word with its
# period; no other brackets.
TOKEN = re.compile(r"\s*(\[\s*[mf]\.?\s*\]|[" + LETTERS + r"]+\.?|&)")
GENDER = re.compile(r"\[\s*[mf]\.?\s*\]")
BARE_GENDERS = {"[m]": "[m.]", "[f]": "[f.]"}
LABEL = re.compile(r"(?:[a-z]|[IVX]+|\d+)\.$")
STOPPERS = {"id."}
# What may touch the mark's last token (E1): the end, a space, these signs,
# a digit or a letter (a fused label or gloss: "n.pr.m.1.", "vb.see").
TOUCHING = set(",;:(—")
# The next word after the mark, past a space or a comma (E2, E3).
NEXT = re.compile(r"[\s,]*(\[[^\]]*\]?|[" + LETTERS + r"]+\.?|&)")
PLAIN_BRACKET = re.compile(r"\[[a-z][a-z ,'-]*\]")    # a bracketed gloss: "vb. [move slowly]"
FORMS = {"Pf", "Impf", "Pt", "Inf", "Imv", "Juss", "Coh", "Perf", "Part"}   # a stem's forms open with these
# The rest of the mark's bold run (E2) may be only: nothing; a plain gloss
# (no period, digit, bracket or parenthesis), "," or ";" at either end; or
# it opens with a label, a stem heading or "id.", after which anything.
PLAIN_REST = re.compile(r"[\s,;]*+(?:[" + LETTERS + r"'\-]++(?:[\s,]++[" + LETTERS + r"'\-]++)*+)?+[\s,;]*+")
LABEL_FIRST = re.compile(r"[\s,]*(?:(?:\d+|[a-z]|[IVX]+)\.|\([a-z]\)|id\.)")
# Roles that can't stand alone: in bold after the mark, the mark goes on.
DEPENDENT = {"gender", "kind", "attr", "denom", "join", "proper"}
REACH = 80                                           # how far rule G looks for bold after the mark
# Person and number ("1 pl.", "2 m.pl.", "3 mpl.", "1. pl."); after "1." a
# gender alone is a label and its sense's gender ("n.pr. 1. m.").
PERSON = re.compile(r"[\s,]*\d(?:\s*(?:[mfc]\.?\s?)?(?:s|sg|pl|m|f|mpl|fpl|ms|fs)\b|\s*S\."
                    r"|\.\s*(?:[mfc]\.?\s?)?(?:s|sg|pl|mpl|fpl|ms|fs)\b)")   # "1 S." yes; "2 S 23:9" is Samuel
# Words that qualify the mark ("n.f. prob. coll."): a table token after one
# is the mark's, its bold lost or not.
COLON = re.compile(r"\s*:\s*(?:\?\s*)?(?:v\s*(?=\d))?")   # ":? Pr 27:20", ":v 22" (verse 22; "v." is "see")
RUN_ON = re.compile(r"\s*[,;]\s*")
COUNT = re.compile(r"\s*(?::\s*\d+\b|\+\s*(?:\d+\s*t\.)?)")
PAREN = re.compile(r"[\s,]*\(([^()]{0,120})\)")
ATTRIBUTED = re.compile(r"[\s,]*(?:\(\s*)+so\s+(?:most|many)\b")
JOINED = re.compile(r"[\s,]*(?:\(\s*)+(?:&|et|and|or|vel|also)\s+(\[\s*[mf]\.?\s*\]|[" + LETTERS + r"]+\.?)")
SEMICOLON = re.compile(r"\s*;")
PERIOD_APART = re.compile(r"\s*\.")
WORD = re.compile(r"[\w‘’ʿ\u0300-\u036f]+\.?")                 # whole stems, subscripts included ("Pₑ‘îl")
HEDGE = re.compile(r"(?i)[\s,]*+\(?\s*+(?:(?:prob|perh|appar|dub|poss|usu)\.|probably|perhaps|possibly|\?)")
QUALIFIERS = {"prob.", "perh.", "appar.", "dub.", "usu.", "alw.", "poss.", "oft.", "also",
              "mostly", "usually", "chiefly", "often", "sometimes"}
# Grammatical words the table doesn't name ("adj. intrans.", "n.m. appell."):
# straight after the mark they are the mark's, and it can't be named whole.
GRAMMAR_UNNAMED = {"intrans.", "appell."}          # not "trans.": it is also "translated" ("usually trans. drop")   # "1 pl.", "2 m.pl.", "3 mpl."


@dataclass
class Head:
    """An entry's head as read: the mark's span and tokens, its name, and
    why there is none."""
    mark_start: Optional[int] = None
    mark_end: Optional[int] = None
    mark: Optional[str] = None
    tokens: List[str] = field(default_factory=list)
    part_of_speech: Optional[str] = None
    reason: Optional[str] = None
    unlisted: List[str] = field(default_factory=list)
    read_end: Optional[int] = None                   # where the reading stopped (a stem after the mark included)


def bold_runs(text: str, annotations: List[dict]) -> List[Tuple[int, int]]:
    """Bold annotations joined where only whitespace lies between them."""
    spans = sorted((item["start"], item["end"]) for item in annotations
                   if item.get("type") == "emphasis" and (item.get("data") or {}).get("style") == "bold")
    runs: List[List[int]] = []
    for start, end in spans:
        if runs and start >= runs[-1][1] and not text[runs[-1][1]:start].strip():
            runs[-1][1] = max(runs[-1][1], end)
        elif runs and start < runs[-1][1]:
            runs[-1][1] = max(runs[-1][1], end)
        else:
            runs.append([start, end])
    return [(start, end) for start, end in runs]


def head_prefix(text: str, end: int, annotations: List[dict]) -> Tuple[bool, int]:
    """Whether text[:end] is head: daggers, a numeral, the headword(s), and
    at most a note that changes nothing about the mark (see NOTE_BLOCKS);
    and how many of its "[" are still open."""
    chars = list(text[:end])
    for item in annotations:
        if item.get("type") in ("hebrew", "scripture") and item["end"] <= end:
            for i in range(item["start"], item["end"]):
                chars[i] = HEB if item["type"] == "hebrew" else CIT
    shape = re.sub(HEB + "+", HEB, re.sub(CIT + "+", CIT, "".join(chars)))
    opened = shape.count("[") - shape.count("]")
    if end > NOTE_LENGTH:
        return False, opened                         # a head is short; this is body text or a long quotation
    if HEAD_PREFIX.fullmatch(shape):
        return True, opened
    # a query on a Hebrew word ("H ?", "H (?)", "?H") doubts its form, not
    # its mark: as HEAD_PREFIX allows "H?"
    shape = re.sub(r"\?(?=" + HEB + r")|(?<=" + HEB + r")\s*(?:\(\?\)|\?)", "", shape)
    start = HEAD_START.match(shape)
    if not start:
        return False, opened                         # no headword first
    if re.search(HEB + r"\s*:\s*" + HEB, shape):
        return False, opened                         # a word split by a colon ("פר:כֹּ֫"): which is the headword is unclear
    note = shape[start.end():]
    if re.search(r"[^" + HEB + CIT + r"\s\d" + NOTE_LATIN + r",.:()\[\]§+\-*/´&]", note):
        return False, opened                         # "—", ";", "?", quotes, Greek, a sign: body text, a doubt, or whose mark is unclear
    outside = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", note)
    if re.search(r"[(\[]\s*(?:[a-z]|[IVX]+|\d+)\.?\s*[)\]]", note) \
            or re.search(r"(?:^|[\s,:.])(?:\d+|[a-z])\.(?=\s|" + HEB + r"|$)", outside):
        return False, opened                         # a sense label: the mark may be a later sense's
    stack = [("head", sign, 0) for sign in start.group() if sign in "[("]   # "[H, LagBN 28]"; where each opened
    for match in re.finditer(r"[\[(]|[\])]|(?:[" + NOTE_LATIN + r"]\.){2,}|[" + NOTE_LATIN + r"§]+\.?", note):
        word = match.group()
        if word in "[(":
            stack.append(("note", word, match.start()))
        elif word in "])":
            # a subsection's ")" after a "§" reference, not a bracket: "(K§ 57 a))",
            # "[H K§ 59 d)]", "[H K§ 60, 3) b)]"; "(K§ 57 a)" closes both
            section = bool(stack) and "§" in closed_out(note[stack[-1][2]:match.start()])   # in the bracket still open
            if word == ")" and section and note[match.end():match.end() + 1] in (")", "]"):
                continue
            if stack and stack[-1][1] == {"]": "[", ")": "("}[word]:
                stack.pop()
            elif word == ")" and section and all(sign != "(" for _, sign, _ in stack) \
                    and re.search(r"[\s,\d][a-z\d]$", note[:match.start()]):
                continue
            else:
                return False, opened                 # a sign closing another's bracket ("(cp. H] n.f.)")
        elif not note_word(word, inside=bool(stack)):
            return False, opened
    if any(kind == "note" or sign == "(" for kind, sign, _ in stack):
        return False, opened                         # the mark inside an open note ("(founded of Ēl n.pr.loc.")
    if set(re.findall(r"[" + NOTE_LATIN + r"]+|&", note[note.rfind(HEB) + 1:])) & NOTE_FREQUENCY:
        return False, opened                         # a frequency with no spelling after it: the mark's ("(rarely) n.f.")
    return True, opened


def closed_out(text: str) -> str:
    """The text without its closed brackets, nested ones included."""
    while True:
        shorter = re.sub(r"\([^()\[\]]*\)|\[[^()\[\]]*\]", "", text)
        if shorter == text:
            return text
        text = shorter


def note_word(word: str, inside: bool) -> bool:
    """Whether a Latin word may stand in a head's note: never a qualifier, a
    cross-reference or a table token; outside brackets only a joiner;
    inside, a joiner, one of NOTE_REFERENCES or NOTE_REFERENCE_WORDS, or a
    single ASCII letter. Anything else refuses ("(n.f.)", "fr.", "‘")."""
    if word.lower() in NOTE_BLOCKS:
        return False                                 # "(v. H)"
    if table_key(word)[0]:
        return False                                 # "(F.)"
    if word in NOTE_JOINERS:
        return True
    return inside and (word in NOTE_REFERENCES or word in NOTE_REFERENCE_WORDS
                       or re.fullmatch(r"[A-Za-z]\.?", word) is not None)


def table_key(word: str, fold: bool = True) -> Tuple[Optional[str], bool]:
    """The table's token a word spells, and whether it lacks its period;
    in the bold mark (fold) a capital first letter is read as small
    ("Interj.", "Denom."), never after it ("Pr 28:23" is Proverbs); a
    bracketed gender is read without its spaces."""
    if word.startswith("["):
        word = re.sub(r"\s+", "", word)
    unfolded = word.rstrip(".") + "." in OTHER_CAPITALS     # "Pers." is Persian, not "pers." (person)
    forms = [word] + ([word[0].lower() + word[1:]] if fold and word[:1].isupper() and not unfolded else [])
    for form in forms:
        if form in TABLE:
            return form, False
        if form in BARE_GENDERS:
            return BARE_GENDERS[form], True
        if not form.endswith(".") and form + "." in TABLE:
            return form + ".", True
    return None, False


def labelled(text: str, at: int) -> bool:
    """Whether a label opens text at `at` ("1.", "a.", "(a)"): a one-letter
    one that is a gender ("m.", "f.") is the mark's, not a label."""
    match = LABEL_FIRST.match(text, at)
    if not match or text.startswith("id.", at + len(match.group()) - 3):
        return False
    return table_key(match.group().strip(" ,"), fold=False)[0] is None


def tokens_spelled(word: str) -> bool:
    """Whether a plain word is table tokens run together with their periods
    lost ("prm" for "pr.m."): the mark's, not a gloss."""
    bare = {token.strip("[].") for token in TABLE if token.strip("[].").isalpha() and TABLE[token][0] != "join"}
    word = word.lower()
    reachable = [True] + [False] * len(word)
    for i in range(len(word)):
        if reachable[i]:
            for token in bare:
                if word.startswith(token, i):
                    reachable[i + len(token)] = True
    return reachable[-1]


def abbreviation_like(word: str) -> bool:
    return word.endswith(".") or word.startswith("[") or len(word) < 2


def resumed(text: str, end: int, runs: List[Tuple[int, int]],
            annotations: List[dict]) -> Optional[Tuple[str, int, int, bool, int]]:
    """An attribute that resumes the mark in a bold span of its own after
    only the mark's superscript citation, a count or a space ("n.m.:Lv 2:14
    **coll.**", "n. [m.] **pl.**"): its key, span, whether it lacks its
    period, and its bold run's end; or None."""
    look = past_citation(text, end, annotations)
    match = TOKEN.match(text, look)                  # only spaces before it
    if not match:
        return None
    run = next(((start, stop) for start, stop in runs if start == match.start(1)), None)
    key, bare = table_key(match.group(1))
    if run is None or key is None or TABLE[key][0] != "attr" or match.end(1) > run[1]:
        return None                                  # not a bold span of its own opening on an attribute
    return key, match.start(1), match.end(1), bare, run[1]


def past_citation(text: str, end: int, annotations: List[dict]) -> int:
    """Where the mark's own superscript citation (and any it runs on into)
    and a count after it end: the only gap before a resumed attribute or a
    joined side."""
    cited = {item["start"]: item["end"] for item in annotations if item.get("type") == "scripture"}
    look = end
    colon = COLON.match(text, look)
    if colon and colon.end() in cited:
        look = cited[colon.end()]
        while True:
            more = RUN_ON.match(text, look)
            if not (more and more.end() in cited):
                break
            look = cited[more.end()]
    count = COUNT.match(text, look)
    if count and any(item.get("type") == "emphasis" and (item.get("data") or {}).get("style") == "bold"
                     and item["start"] < count.end() and item["end"] > look for item in annotations):
        return look                                  # ":**1**": a sense label in bold, not a count
    return count.end() if count else look


# Between a join word and its second side, a note of how often the side
# occurs ("& (seld.) m.", owner's ruling: dropped from the name), of its
# citations ("and (Is 7:20) f."), or a dagger ("and † f.").
JOIN_NOTE = re.compile(r"\s*+(?:,\s*+)?(†|\((?:[^()]|\([^()]*\))*\))")
FREQUENCY_WORDS = {"seld.", "seldom", "less", "often", "oft.", "rare", "rarely", "oftener", "mostly", "late"}


def join_note(text: str, start: int, note: str, annotations: List[dict]) -> bool:
    """Whether a note between a join word and its side changes nothing: a
    dagger, a parenthesis of frequency words only, or one opening with a
    citation and holding no table token, hedge or join word."""
    if note == "†":
        return True
    words = re.findall(r"[" + LETTERS + r"]+\.?|\?", note)
    if words and all(word.lower() in FREQUENCY_WORDS for word in words) and re.fullmatch(r"\([A-Za-z.,\s]*\)", note):
        return True                                  # not "(rarely;—1. often)": a sense starts there
    opens = start + 1 + (len(note[1:]) - len(note[1:].lstrip()))
    if not any(item.get("type") == "scripture" and item["start"] == opens for item in annotations):
        return False
    chars = list(note)                               # the citations masked: what's left must be references
    for item in annotations:
        if item.get("type") == "scripture" and start <= item["start"] and item["end"] <= start + len(note):
            chars[item["start"] - start:item["end"] - start] = " " * (item["end"] - item["start"])
    rest = "".join(chars)
    if re.search(r"[;—–?=\n]|[\u0590-\u05ff]|(?:^|[\s,])(?:\d+|[a-z])\.", rest):
        return False                                 # "(Is 7:20;—1. fresh)", "(Is 7:20 = H)": the body, a doubt, a form
    # an author's or work's abbreviation ("KöSynt.", "AlbrZAW") or a volume ("xvi"); no word of prose
    # only references: the grammars, an author's or work's abbreviation with
    # a capital inside ("AlbrZAW", "KöSynt."), a volume ("xvi"); never "Qr",
    # "Prob.", "Pl.", "Pt." or prose
    return all(word in NOTE_REFERENCES or re.fullmatch(r"[ivxlc]+", word)
               or (word[:1].isupper() and len(word.rstrip(".")) > 2 and any(char.isupper() for char in word[1:]))
               for word in re.findall(r"[" + LETTERS + r"]+\.?", rest))


JOIN_WORD = re.compile(r"\s*(&|et|and)(?=\s)")
JOIN_KEYS = {"&": "&", "et": "et", "and": "&"}       # "and" joins as "&" does: " / "


def joined_side(text: str, end: int, runs: List[Tuple[int, int]], annotations: List[dict],
                span_starts: frozenset):
    """A second side joined to the mark: after only the mark's superscript
    citation, a count and one comma, "&", "et" or "and" (bold or roman),
    then table tokens starting in bold ("n.m.:2 S 10:5 + and **f.**:Is
    15:2", "adj. and **subst.**", "**prep. and conj.**"). The join's key,
    the side's tokens, its run's end and why it can't be read; or None."""
    look = past_citation(text, end, annotations)
    comma = re.match(r"\s*,", text[look:look + 4])
    if comma:
        look += comma.end()
    join = JOIN_WORD.match(text, look)
    if not join:
        return None
    look = join.end()
    note = JOIN_NOTE.match(text, look)
    if note:
        if not join_note(text, note.start(1), note.group(1), annotations):
            return None                              # a note that may change the side: E3 decides
        look = note.end()                            # "& (seld.) m.", "and (Is 7:20) f.", "and † f."
    first = TOKEN.match(text, look)
    run = next(((start, stop) for start, stop in runs if start <= first.start(1) < stop), None) if first else None
    if run is None or table_key(first.group(1))[0] is None:
        return None                                  # the second side is roman, or no mark: E3 decides
    side, why = tokens_of(text, first.start(1), run[1], span_starts, stems=False)   # no stem read past here
    if not why and side and side[-1][3] and re.search(r"[" + LETTERS + r"]", text[side[-1][2]:run[1]]):
        why = f"not in the table: {text[side[-1][1]:side[-1][2]]!r}"     # "and part of the town": a word, bold
    return JOIN_KEYS[join.group(1)], side, run[1], why, text[join.start(1):join.end(1)]


def tokens_of(text: str, start: int, run_end: int, span_starts: frozenset = frozenset(),
              stems: bool = True) -> Tuple[List[Tuple[str, int, int, bool]], Optional[str]]:
    """The mark's tokens (as the table keys them) with their spans and
    whether each lacks its period, and why it has no name if it stopped on
    a token that is neither the table's nor an ending: a word, label,
    digit, "id." or stem ends the mark; an unknown abbreviation, or a token
    the bold edge cuts, refuses."""
    found: List[Tuple[str, int, int, bool]] = []
    reason = None
    at, skipped = start, False
    while True:
        match = TOKEN.match(text, at)
        if not match:
            break                                    # Hebrew, a digit, a sign: the mark ends
        word, word_start, word_end = match.group(1), match.start(1), match.end(1)
        if word_start >= run_end and not GENDER.fullmatch(word):
            break                                    # past the bold: only a bracketed gender
        if word_start < run_end < word_end:
            reason = f"a token runs past the bold: {word!r}"
            break
        fused = bool(found) and word_start == found[-1][2]   # no space since the token before
        key, bare = table_key(word)
        if key is not None:
            found.append((key, word_start, word_end, bare))
            at = word_end
            continue
        if outline.normalised_stem(word):
            after = TOKEN.match(text, word_end)
            if stems and not skipped and found and found[0][0] == "vb." \
                    and all(TABLE[key][0] != "join" for key, *_ in found) and not any(found[-1][1] < at_start <= word_start for at_start in span_starts) \
                    and text[found[-1][1]].islower() and after and (table_key(after.group(1))[0] or "") in TABLE \
                    and TABLE[table_key(after.group(1))[0]][0] == "denom":
                at, skipped = word_end, True         # "vb. Pi. denom.": the stem is skipped (one), denom. is the mark's
                continue                             # (a roman denom. stops at the bold's edge, then E3 refuses)
            break                                    # a stem, fused or not ("vb.Pi."), is never the mark's
        if "denom" in word.lower():
            reason = f"not in the table: {word!r}"           # "vb.Pidenom", "denomq.": denom. misspelt
            break
        if fused and abbreviation_like(word):
            reason = f"not in the table: {word!r}"           # part of the abbreviation ("n.p.r.loc.")
            break
        if LABEL.fullmatch(word) and re.match(r"[" + LETTERS + r"]", text[word_end:word_end + 1]):
            reason = f"not in the table: {word!r}"           # a "label" with more fused on ("n. p.r.loc.")
            break
        if word in STOPPERS or LABEL.fullmatch(word) or (word == "a" and found):
            break                                    # a label, id., the article
        if abbreviation_like(word):
            reason = f"not in the table: {word!r}"
            break
        if tokens_spelled(word):
            reason = f"not in the table: {word!r}"           # "n.prm": tokens with their periods lost
            break
        break                                        # a word: the bold gloss
    if reason is None and any(bare for *_, bare in found[:-1]):
        reason = "a period missing inside the mark"
    if reason is None and found and re.match(r"\s+\.", text[found[-1][2]:]):
        reason = "a period apart"                    # "n .pr. m.": the mark goes on past it
    return found, reason


def rest_reason(text: str, end: int, run_end: int, annotations: List[dict]) -> Optional[str]:
    """E2: why the rest of the mark's bold run may hide more mark, or None."""
    rest = text[end:run_end] if run_end > end else ""
    if PERSON.match(rest):
        return f"the bold goes on: {rest.strip()!r}"   # "pron. 1. pl.": person and number, not a label
    if not rest.strip() or labelled(rest, 0) or re.match(r"[\s,]*id\.", rest):
        return None
    first = re.match(r"[\s,]*([" + LETTERS + r"]+\.?)", rest)
    if first and outline.normalised_stem(first.group(1)):
        return None                                  # a stem heading ("vb., Hiph.")
    if PLAIN_REST.fullmatch(rest):
        return None
    colon = re.match(r"\s*:\s*", rest)
    if colon and any(item.get("type") == "scripture" and item["start"] == end + colon.end()
                     and item["end"] >= run_end for item in annotations):
        return None                                  # a superscript citation on the mark
    return f"the bold goes on: {rest.strip()!r}"


def dependent_bold(text: str, end: int, annotations: List[dict]) -> Optional[str]:
    """Rule G: a bold token that can't stand alone (a gender, kind,
    modifier, denom., a join or pr.) after the mark and before the first
    label or stem heading: the mark goes on in bold ("n.m.:Lv 2:14
    **coll.**")."""
    bolds = sorted(item["start"] for item in annotations if item.get("type") == "emphasis"
                   and (item.get("data") or {}).get("style") == "bold" and end < item["start"] <= end + REACH)
    for start in bolds:
        between = text[end:start]
        if "—" in between:
            return None                              # the head's dash: the body begins
        if between.count("(") > between.count(")"):
            continue                                 # inside a parenthesis: a usage note ("(f.:Jb 36:32)")
        if labelled(text, start) or re.search(r"(?:^|\s)(?:\d+|[IVX]+|[a-eg-h])\.(?=\s|$)", between):
            return None                              # a label ("1.", "a."; not "v." see, "t." times): the head's text is over
        first = TOKEN.match(text, start)
        if first and (table_key(first.group(1))[0] or "") in TABLE \
                and TABLE[table_key(first.group(1))[0]][0] in ("class", "prefix"):
            continue                                 # another mark: a derived word or a note ("**n.pr.loc.**")
        stop = next(item["end"] for item in annotations if item.get("type") == "emphasis"
                    and (item.get("data") or {}).get("style") == "bold" and item["start"] == start)
        at = start
        while True:                                  # every token of the bold span ("abs., pl. intens.")
            match = re.compile(r"[\s,;.:]*(\[[^\]]*\]?|[" + LETTERS + r"]+\.?|&)").match(text, at)
            if not match or match.start(1) >= stop:
                break
            word = match.group(1)
            if outline.normalised_stem(word):
                return None                          # a stem heading
            key, _ = table_key(word)
            if key is not None and TABLE[key][0] in DEPENDENT:
                return f"the mark goes on in bold: {word!r}"
            at = match.end()
    return None


def folds(word: str) -> bool:
    """After the mark, a capital is read as small only in a period-final
    word of two letters or more ("Denom.", "Pl."; not "Pr", "N.", "Mₑnî")."""
    return word.endswith(".") and len(word) >= 3


def end_reason(text: str, end: int, bare: bool, open_brackets: int, runs: List[Tuple[int, int]],
               annotations: List[dict]) -> Optional[str]:
    """Why the mark may not end where it was read to (see the module's
    notes, E1 and E3), or None."""
    at = end
    if bare and text[at:at + 1] == ".":
        at += 1                                      # its own period, set roman ("n.pr.m" + ".")
    touching = text[at:at + 1]
    if touching == "]" and open_brackets > 0:
        at += 1                                      # the head's bracket closing ("[נָקַף vb.]")
    elif touching and not (touching.isspace() or touching in TOUCHING or touching.isdigit()
                           or touching.isalpha()):
        return f"the mark's end is unread: {touching!r}"

    def bold(position: int) -> bool:
        return any(start <= position < stop for start, stop in runs)

    cited = {item["start"]: item["end"] for item in annotations if item.get("type") == "scripture"}
    look, only, qualified = at, False, False
    while True:                                      # past a space, a comma, stems, "only" and a superscript citation
        # each match from look in place: copying the rest of the text per step is quadratic
        colon = COLON.match(text, look)
        if colon and colon.end() in cited:
            look = cited[colon.end()]                # a superscript citation, queried or not (":? Pr 27:20")
            while True:                              # and any citations it runs on into (":Lv 2:14, 2:15")
                more = RUN_ON.match(text, look)
                if not (more and more.end() in cited):
                    break
                look = cited[more.end()]
            continue
        count = COUNT.match(text, look)
        if count:
            look = count.end()                       # a count on the mark (":49", "+ 7 t.": "n.f.:Gn 7:11 + 7 t. et m.")
            continue
        if ATTRIBUTED.match(text, look):
            return "the mark is attributed: 'so'"   # "vb. (so most) be poor"; "(so in Palm.)" attests the form
        joined = JOINED.match(text, look)
        if joined and (table_key(joined.group(1), fold=folds(joined.group(1)))[0]
                       or joined.group(1).rstrip(".") in FORMS):   # "(or Pt.)"; a stem is no mark's ("(and Hithp.)")
            whole = PAREN.match(text, look) or joined                        # closed or not: "(or f. (in poetry))"
            return f"the mark may go on: {whole.group().strip()!r}"           # "(& loc., v. 9 infr.)"
        paren = PAREN.match(text, look)
        if paren:
            # "(m. et) loc.", "(loc.)": a parenthesis of mark tokens alone, or
            # one the mark goes on after, is the mark's; one with a citation
            # or words ("(f.:Jb 36:32)", "(my father)") is a usage note
            if PERSON.match(paren.group(1)):
                return f"the mark may go on: {paren.group().strip()!r}"   # "(1 pl.)"
            pieces = r"\[\s*[mf]\.?\s*\]|[" + LETTERS + r"]+\.?|&|\?"
            inside = re.findall(pieces, paren.group(1))
            if re.fullmatch(r"(?:[\s,]*(?>" + pieces + r"))+[\s,]*", paren.group(1)) \
                    and all(word == "?" or table_key(word, fold=folds(word))[0] for word in inside):
                return f"the mark may go on: {paren.group().strip()!r}"   # "(?)" queries the mark: none too
            if re.match(r"[\s,]*\(", text[paren.end():paren.end() + 8]):
                look = paren.end()                   # another parenthesis: every check again on it
                continue                             # ("(K§ 55) (or f.)", "(K§ 55) (so most)", "(K§ 55) (f.)")
            after = NEXT.match(text, paren.end())
            if after and table_key(after.group(1), fold=folds(after.group(1)))[0] is not None:
                return f"the mark may go on: {text[look:after.end()].strip()!r}"   # "(my father) loc."
            if after and after.group(1) in ("and", "or", "et", "vel", "&"):
                return join_continues(text, after, bold)    # "(K§ 55) or adj.": a join after it
            return None
        if PERSON.match(text, look):
            return f"the mark may go on: {text[look:PERSON.match(text, look).end()].strip()!r}"   # "pron. 1 pl."
        semicolon = SEMICOLON.match(text, look)
        if semicolon:
            look = semicolon.end()                  # "n.f.; coll." (";—" stops at its dash)
            continue
        match = NEXT.match(text, look)
        if not match:
            return None
        word = match.group(1)
        if outline.normalised_stem(word) and PERIOD_APART.match(text, match.end()):
            return f"a period apart: {text[match.start(1):match.end() + 2].strip()!r}"   # "vb. Pi.. denom."
        if outline.normalised_stem(word) or word == "only" or word in QUALIFIERS:
            only = only or word == "only"
            qualified = qualified or word in QUALIFIERS
            look = match.end()
            continue
        break
    if "denom" in word.lower() and table_key(word, fold=folds(word))[0] is None:
        return f"the mark may go on: {word!r}"       # "vb. Pi. denomq.", "vb. only Pi. denomq.": denom. misspelt
    if only and not qualified:
        # after "only", a modifier is a usage note ("n.f. only pl.") but
        # denom. is the verb's ("vb. only Pi. denom.")
        key = table_key(word, fold=folds(word))[0]
        return f"the mark may go on: {word!r}" if key and TABLE[key][0] == "denom" else None
    if word[:1].islower() and not word.endswith(".") and tokens_spelled(word):
        return f"the mark may go on: {word!r}"       # "n. prm": tokens with their periods lost
    if table_key(word, fold=folds(word))[0] is not None or word in GRAMMAR_UNNAMED:
        return f"the mark may go on: {word!r}"
    if word.startswith("["):
        return None if PLAIN_BRACKET.fullmatch(word) and table_key(word[1:].split()[0], fold=False)[0] is None \
            else "the mark may go on: an unread bracket"
    if word in ("et", "vel"):
        return f"the mark may go on: {word!r}"
    if word == "so":
        return "the mark is attributed: 'so'"     # "n.pr.pl. gent. so most hitherto": others' reading
    if word in ("and", "or"):
        return join_continues(text, match, bold)
    return None


def join_continues(text: str, match, bold) -> Optional[str]:
    """After the mark, "and" or "or" (or "et", "vel", "&" after a usage
    note) followed by more mark (bold, a table token, an abbreviation, a
    stem or a form), or by nothing: why the mark may go on; or None."""
    word = match.group(1)
    after = NEXT.match(text, match.end())
    if not after:
        if not re.sub(r"[\s,;.]", "", text[match.end():]):
            return f"the mark may go on: {word!r}"           # "n.m. and f. and"
        tokens, at = [], match.end()
        for _ in range(3):                           # every note after the join: "or (Lag.) (subst.)"
            inside = re.match(r"[\s,]*\(([^()]{0,60})\)?", text[at:at + 80])
            if not inside:
                break
            tokens += re.findall(r"\[?[" + LETTERS + r"]+\.?\]?", inside.group(1))
            at += inside.end()
        found = [token for token in tokens if table_key(token, fold=folds(token))[0] is not None]
        if found:
            return f"the mark may go on: {word} {found[0]!r}"   # "or (adj.)", "or (prob. adj.)"
        at = match.end()
        for _ in range(3):                           # "and (prob.) (Is 7:20) subst.": past each note
            note = JOIN_NOTE.match(text, at)
            if not note:
                break
            at = note.end()
        beyond = NEXT.match(text, at) if at > match.end() else None
        if beyond and more_mark(beyond, bold):
            return f"the mark may go on: {word} … {beyond.group(1)!r}"   # "and (Is 7:20;—1. fresh) **f.**"
        return None
    if more_mark(after, bold):
        return f"the mark may go on: {word} {after.group(1)!r}"
    return None


def more_mark(after, bold) -> bool:
    """Whether a word after a join may be more mark: bold, a table token,
    an abbreviation, a stem or a verb form ("or Pt.")."""
    following = after.group(1)
    return bool(bold(after.start(1)) or table_key(following, fold=folds(following))[0] is not None
                or abbreviation_like(following)
                or outline.normalised_stem(following) or following.rstrip(".") in FORMS)


def a(word: str) -> str:
    return ("an " if word[:1] in "aeiou" else "a ") + word


def named(tokens: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """The mark's name in the house vocabulary, or why it has none. One
    join ("et", "&") at most, named " / " in print order: two whole marks
    ("adj. et n. gent.": "adjective / noun, gentilic"), or one gender or
    kind sharing the rest of the mark before it ("n.m. et f.": "noun
    masculine / feminine"; "n.pr.m. et loc.": "proper name, masculine /
    place"; "pr.pl.m. & f.": "pronoun, masculine / feminine, plural")."""
    joins = [i for i, token in enumerate(tokens) if TABLE[token][0] == "join"]
    if not joins:
        return named_one(tokens)
    if len(joins) > 1:
        return None, "two joins"
    left, right, joined = tokens[:joins[0]], tokens[joins[0] + 1:], TABLE[tokens[joins[0]]][1]   # " / "
    if not left or not right:
        return None, f"{tokens[joins[0]]!r} joins nothing"
    left_name, why = named_one(left)
    if left_name is None:
        return None, why
    if TABLE[right[0]][0] in ("class", "prefix"):
        right_name, why = named_one(right)       # two whole marks
        if right_name is None:
            return None, why
        if right_name == left_name:
            return None, "the same on both sides"
        return f"{left_name}{joined}{right_name}", None
    (left_role, left_value), (right_role, right_value) = TABLE[left[-1]], TABLE[right[0]]
    if right_role not in ("gender", "kind") or left_role not in ("gender", "kind"):
        return None, f"{right[0]!r} joined to {left[-1]!r}"
    if "kind" in (left_role, right_role) and not left_name.startswith("proper name"):
        klass = next((TABLE[token][1] for token in left if TABLE[token][0] == "class"), "pronoun")   # "pr." alone
        return None, f"a kind joined on {a(klass)}"   # only a proper name has kinds
    if left_value.strip("[]") == right_value.strip("[]"):
        return None, "the same on both sides"
    if any(TABLE[token][0] != "attr" for token in right[1:]):
        return None, f"{right[1]!r} after a join"
    if sum(TABLE[token][0] in ("gender", "kind") for token in left) > 1:
        return None, "the join's scope is unclear"   # "n.pr.pers. m. and loc.": "pers. m." or "m." alone?
    attrs = [TABLE[token][1] for token in right[1:]]
    return ", ".join([left_name.replace(left_value, f"{left_value}{joined}{right_value}")] + attrs), None


def named_one(tokens: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """named() for a mark with no join."""
    prefix, attrs, genders, kinds = [], [], [], []
    klass, proper, denominative = None, False, False
    for position, token in enumerate(tokens):
        role, value = TABLE[token]
        if role == "class":
            if klass == "adjective" and value == "verb" and position and tokens[position - 1] == "adj.":
                attrs.append("verbal")                       # "adj. vb.": "adjective, verbal", as "adj. verb."
                continue
            if klass is not None:
                return None, f"two classes: {klass}, {value}"
            klass = value
        elif klass is None and role not in ("prefix", "proper"):
            return None, f"{token!r} before the class"
        elif role == "prefix":
            prefix.append(value)
        elif role == "proper" and klass is None:
            klass = "pronoun"                        # "pr." alone: BDB's pronoun ("demonstr. pr. f.")
        elif role == "proper":
            if klass != "noun" or proper or genders or attrs or prefix:
                return None, "pr. not right after n."
            proper = True
        elif role == "gender":
            if klass in ("verb", "adverb", "preposition", "conjunction", "interjection", "particle"):
                return None, f"a gender on {a(klass)}"
            if genders:
                return None, "two genders"
            genders.append(value)
        elif role == "kind":
            if proper:
                if kinds:
                    return None, "two kinds"
                kinds.append(value)
            elif value == "people":
                attrs.append(GENTILIC)
            else:
                return None, f"{token!r} on {a('common ' + klass)}"
        elif role == "attr":
            attrs.append(value)
        elif role == "denom":
            if klass in ("noun", "adjective") and not proper:
                attrs.append("denominative")                 # "n.m. denom.": "noun masculine, denominative"
            elif klass != "verb":
                return None, f"denom. on {a(klass)}"
            else:
                denominative = True
        elif role == "join":
            return None, f"{token!r} joins nothing"          # named() splits at the join
    if klass is None:
        return None, "no class"
    if klass == "verb":
        if attrs or prefix:
            return None, "more than denom. after vb."
        return "verb denominative" if denominative else "verb", None
    if proper:
        parts = ["proper name"] + [" / ".join(kinds)] * bool(kinds) + [" and ".join(genders)] * bool(genders) + attrs
        return ", ".join(parts), None
    name = " ".join(prefix + [klass])
    if genders:
        gender = " and ".join(genders)
        name = f"{name} {gender}" if klass == "noun" else f"{name}, {gender}"
    return ", ".join([name] + attrs), None


def resumed_reason(text: str, found: list, more, annotations: List[dict]) -> Optional[str]:
    """Why a resumed attribute may not be the mark's: a period missing
    inside the mark it joins, or what follows it (follow_reason); or None."""
    if not more:
        return None
    if any(bare for *_, bare in found[:-1]):
        return "a period missing inside the mark"
    return follow_reason(text, more[1], more[2], annotations, "the attribute")


LONE_HEDGE = re.compile(r"(?i)[\s,]*+(?:\(\s*+(?:(?:prob|perh|appar|dub|poss|usu)\.|probably|perhaps|possibly|\?)\s*+\)"
                        r"|(?:(?:prob|perh|appar|dub|poss|usu)\.|probably|perhaps|possibly)(?=\s))")


def joined_reason(text: str, end: int, annotations: List[dict]) -> Optional[str]:
    """Why a joined side may not be the mark's: a Hebrew form straight
    after it ("and f. אָבוֹת": the form's gender), or a hedge standing alone
    after it ("and f. (prob.)", "and f. prob."); or None (a period apart is
    tokens_of()'s). A parenthesis going on is a note (an etymology:
    "n.pr.f. et m. (? ´י is exalted)", BDB-7530)."""
    end = past_citation(text, end, annotations)     # "and f.:Gn 1:2 (prob.)": the side's citation first
    after = re.match(r"[\s,]*", text[end:end + 40]).end() + end   # not past "´": "´ק:" heads the usage (BDB-8561)
    for _ in range(3):                               # "sf. אָבוֹת", "c. sf. אָבוֹת": form notes before it
        note = NEXT.match(text, after)
        if not (note and note.start(1) == after and note.group(1).endswith(".") and abbreviation_like(note.group(1))):
            break
        after = re.match(r"[\s,]*", text[note.end():note.end() + 40]).end() + note.end()
    if any(item.get("type") == "hebrew" and item["start"] == after for item in annotations):
        return "a form follows the joined side"
    hedge = LONE_HEDGE.match(text, end)
    if hedge:
        return f"the joined side is qualified: {hedge.group().strip()!r}"
    note = re.match(r"[\s,]*\(([^()]*)\)", text[end:end + 120])
    words = re.findall(r"[" + LETTERS + r"]+\.?|&", note.group(1)) if note else []
    if any(word in ("also", "or", "and", "&", "et", "vel") and table_key(following)[0]
           for word, following in zip(words, words[1:])):
        return f"the joined side is qualified: {note.group().strip()!r}"   # "f. (Lag. also pl.)"
    return None


def follow_reason(text: str, start: int, end: int, annotations: List[dict], what: str) -> Optional[str]:
    """Why a piece read past the mark's first bold run (a resumed attribute,
    a joined side) may not be the mark's: a period apart after it, a form
    after it ("pl. אִמּוֹת", "pl. sf."), or a hedge or qualifying note after
    it ("coll. (prob.)", "(also pl.)"); or None."""
    more = (None, start, end)
    if PERIOD_APART.match(text, more[2]) and text[more[2]:more[2] + 1].isspace():
        return "a period apart"                      # "pl . f.": the mark may go on past it
    following = NEXT.match(text, more[2])
    if following and following.group(1).endswith(".") and abbreviation_like(following.group(1)):
        return f"a form may follow {what}: {following.group(1)!r}"   # "pl. sf. אַחְוֺתַי"
    after = re.match(r"[\s,´]*", text[more[2]:more[2] + 40]).end() + more[2]    # "pl. ´אִמּוֹת" too
    if any(item.get("type") == "hebrew" and item["start"] == after for item in annotations):
        return f"a form follows {what}: {text[more[1]:more[2]]!r}"
    hedge = HEDGE.match(text, more[2])
    if hedge:
        return f"{what} is qualified: {hedge.group().strip()!r}"
    clause = re.split(r"[;—]", text[more[2]:more[2] + 120])[0]
    for note in re.finditer(r"\(([^()]*)\)", clause):
        words = re.findall(r"[" + LETTERS + r"]+\.?|\?|&", note.group(1))
        if any(HEDGE.match(word) or word.lower() in QUALIFIERS for word in words) \
                or any(word in ("also", "or", "and", "&", "et", "vel") and table_key(nxt)[0]
                       for word, nxt in zip(words, words[1:])):
            return f"{what} is qualified: {note.group()!r}"   # "coll. (also pl.)", "(Lag.) (prob.)"
    return None


def depths(text: str) -> List[int]:
    """The bracket depth at each position, in one pass, as the outline
    counts it (outline.bracket_depth): from the line's start or the last
    division (";—"), any closer closing the innermost opener."""
    resets = {division.end() for division in outline.DIVISION.finditer(text)}
    found, depth = [], 0
    for position, char in enumerate(text):
        if position in resets or (position and text[position - 1] == "\n"):
            depth = 0
        found.append(depth)
        depth = depth + 1 if char in "([" else max(0, depth - 1) if char in ")]" else depth
    found.append(depth)
    return found


def stem_reason(text: str, found: list) -> Optional[str]:
    """Why a denom. read past a stem ("vb. Pi. denom.") may be that stem's
    alone: another stem heads a section later, outside brackets, without
    denom. of its own (BDB-8419 "vb. Pi. denom. … Hiph."); or None."""
    if not any(TABLE[key][0] == "denom" for key, *_ in found):
        return None
    mark = text[found[0][1]:found[-1][2]]
    own = {outline.normalised_stem(word) for word in re.findall(r"[" + LETTERS + r"]+\.?", mark)} - {None}
    if not own:
        return None
    depth = depths(text)
    for match in WORD.finditer(text, found[-1][2]):
        stem = outline.normalised_stem(match.group())
        if not stem or stem in own:
            continue
        after = TOKEN.match(text, match.end())
        if after and TABLE.get(table_key(after.group(1))[0] or "", ("",))[0] == "denom" \
                and text[after.end(1):after.end(1) + 1] != ".":
            continue                                 # its own denom. ("Hiph.denom."; not "denom..")
        if not depth[match.start()]:
            return f"denom. may be one stem's: {match.group()!r} follows"
    return None


def read(text: str, annotations: List[dict]) -> Head:
    """The head of an entry's first text: see the module's notes."""
    runs = bold_runs(text, annotations)
    if not runs:
        return Head(reason="no bold")
    start, run_end = runs[0]
    is_head, open_brackets = head_prefix(text, start, annotations)
    if not is_head:
        return Head(reason="not after the headword")
    span_starts = frozenset(item["start"] for item in annotations if item.get("type") == "emphasis"
                            and (item.get("data") or {}).get("style") == "bold")
    found, stopped = tokens_of(text, start, run_end, span_starts)
    if stopped:
        return Head(mark_start=start, mark=text[start:run_end], reason=stopped)
    if not found:
        first = TOKEN.match(text, start)
        label = first and (outline.normalised_stem(first.group(1)) or LABEL.fullmatch(first.group(1)))
        return Head(reason="a label first" if label else "no mark")
    mark = text[found[0][1]:found[-1][2]]
    more = resumed(text, found[-1][2], runs, annotations)
    second = None if more else joined_side(text, found[-1][2], runs, annotations, span_starts)
    if second:
        key, side, run_end, why, word = second
        if why or not side:
            return Head(mark_start=found[0][1], mark=mark, reason=why or "the join has no second side")
        mark += f" {word} " + text[side[0][1]:side[-1][2]]   # the mark as one: "n.m. and f." (citations left out)
        found = found + [(key, -1, -1, False)] + side
        after_side = resumed(text, side[-1][2], runs, annotations)
        if after_side and follow_reason(text, after_side[1], after_side[2], annotations, "the attribute"):
            return Head(mark_start=found[0][1], mark=mark,
                        reason=follow_reason(text, after_side[1], after_side[2], annotations, "the attribute"))
        if after_side:                               # "& f.:v 22 coll.": an attribute after the side's citation
            run_end = after_side[4]
            mark += " " + text[after_side[1]:after_side[2]]
            found.append(after_side[:4])
    if more:
        key, more_start, more_end, more_bare, run_end = more
        mark += " " + text[more_start:more_end]      # the mark as one: "n.m. coll." (its citation between left out)
        found.append((key, more_start, more_end, more_bare))
    head_kept = (resumed_reason(text, found, more, annotations) or stem_reason(text, found)
                 or (second and any(bare for *_, bare in found[:-1]) and "a period missing inside the mark")
                 or (any(TABLE[key][0] == "join" for key, *_ in found) and joined_reason(text, found[-1][2], annotations)))
    head = Head(mark_start=found[0][1], mark_end=found[-1][2], tokens=[token for token, *_ in found])
    head.mark = mark
    head.read_end = head.mark_end
    head.part_of_speech, head.reason = named(head.tokens)
    verbal = [i for i, token in enumerate(head.tokens[1:], 1) if token == "vb." and head.tokens[i - 1] == "adj."]
    if verbal:
        clause = re.split(r"[;—]", text[head.mark_end:head.mark_end + 60])[0]   # its citation included
        verb = next((word for word in WORD.findall(clause)
                     if outline.normalised_stem(word) or word.rstrip(".") in FORMS), None)
        if verb:                                     # "adj. vb. Pi.", "adj. vb. Pf. 3 ms.": vb. may be a verb's
            head_kept = head_kept or f"a verb's stem or form after vb.: {verb!r}"
    if head.part_of_speech and head_kept:
        head.part_of_speech, head.reason = None, head_kept
    if head.part_of_speech:
        bare = found[-1][3]
        rest_from = head.mark_end + (1 if bare and text[head.mark_end:head.mark_end + 1] == "." else 0)
        ended = (rest_reason(text, rest_from, run_end, annotations)
                 or end_reason(text, head.mark_end, bare, open_brackets, runs, annotations)
                 or dependent_bold(text, head.mark_end, annotations))
        if ended:
            head.part_of_speech, head.reason = None, ended
    head.unlisted = [token for token in head.tokens if token in UNLISTED]
    return head
