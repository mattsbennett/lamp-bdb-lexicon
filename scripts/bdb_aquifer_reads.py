#!/usr/bin/env python3
"""Blind reads of BDB entry heads in the 1906 print.

Each read shows one reader (Codex) one page scan of the public-domain print
(archive.org hebrewenglishlex00browuoft, leaf = page + 23) and the entry's
digitised text up to, not including, its part-of-speech mark, and asks how
the print sets the opening: the mark as printed and the type weight of each
word after it (heavy, medium, roman …). The cutoff is the mark the head
reader (bdb_aquifer_head) finds; a head it finds no mark in is not read
this way, so no prompt can show text after the mark.

The reader works in a folder of its own holding only the page and its work
space. Codex's sandbox does not stop a reader looking outside that folder;
the folder keeps it from coming on another read's answer by accident, and
the prompt tells it not to look.

Every read is kept as evidence in sources/bdb_aquifer/head_reads/, one file
per read, named <entry>.<n>.json: the reader's final answer verbatim with
where it came from — the rendered prompt and its SHA-256, the page and leaf,
the SHA-256 of the exact scan attached, the reader and its effort, the date.
An answer is kept only if the reader finished, the answer is a JSON object
of the expected fields, and its key and page are the ones asked; an answer
saying the head was not found is kept (it is a finding) but is no
successful read. Ids are reserved atomically, so reads running at once
never share one, and a kept record is never overwritten. No path of the
machine it ran on is kept.

Page overrides (head_reads/pages.json) give the page of a head the source
model places wrongly, each with the read that found it.

Which entry a read is of: identity() scores the text the reader was not
shown (its transcription past the prompt's opening) against the opening of
every entry on its page and the pages either side, in the source model's
uncorrected text. A read is usable only if it found its head, is "own" and
is not listed in head_reads/rejected.json; the ledger, calibration and any
gloss or part of speech taken from reads use usable reads only.

What this defends against: a reader that read another entry, and evidence
that contradicts the ledger. Not against fabricated records: a record's
authenticity rests on the pinned scan, the kept prompt and two blind reads,
which anyone can run again. Limits left as they are:
- About 70 heads (near-twin proper-name entries and "v. sub" stubs, with no
  gloss to take) cannot be told from a neighbour by identity(); their reads
  come out "unsettled", which every use treats as none.
- The path filter refuses the path forms a reader has been seen to write and
  more, but not every conceivable one; no read so far has written a path,
  and every record is checked again by the tests before it is committed.

Usage:
  scripts/bdb_aquifer_reads.py BDB-3380 BDB-7597 …   read these heads (once more each)
  scripts/bdb_aquifer_reads.py --parallel 6 …        readers at a time (default 6)
  scripts/bdb_aquifer_reads.py --plan-only …         print the first prompt, read nothing

Pages and the readers' folders live under .cache/bdb_aquifer_reads/.
"""
import argparse
import datetime
import difflib
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
READS = REPOSITORY_ROOT / "sources/bdb_aquifer/head_reads"
PROMPT = READS / "prompt_v3.md"                          # what new reads are shown
PROMPT_FILES = ("prompt_v1.md", "prompt_v2.md", "prompt_v3.md", "prompt_v4.md", "prompt_v5.md")   # every template a kept read was shown
# v4 (2026-12-11, owner): v3, reading on through a note in parentheses after the mark to the 15th word after it, for
# heads whose gloss follows an etymology's note longer than v3's window (--prompt v4); v5 (2026-12-11, owner): v4,
# reading on through a numbered head's every next number ("1. lady, queen, 1 K 11:19; 2. queen-mother")
# v3 (2026-12-08, planner): v2's steps unchanged, and step 4: the bold English stretches as printed, so the gloss's
# extent is stated by the reader and checked against the weights rather than inferred from them alone.
# v2 (2026-12-08): the headword as printed ("[Hebrew]" only for later Hebrew), the whole of a joined mark,
# and weights for every word through the 15th after the mark, the span identity() reads.
PAGE_OVERRIDES = READS / "pages.json"
SCANS = READS / "scans.json"            # each page's SHA-256 as first fetched: the scans a read may attach
REJECTED = READS / "rejected.json"      # kept reads not to be used, each with why
CACHE = REPOSITORY_ROOT / ".cache/bdb_aquifer_reads"
MODEL = REPOSITORY_ROOT / "outputs/bdb_aquifer/source_model.json"
LEXICON = REPOSITORY_ROOT / "outputs/bdb_aquifer/bdb_lexicon.json"
SCAN = "https://archive.org/download/hebrewenglishlex00browuoft/page/n{leaf}.jpg"
LEAF_OFFSET = 23
READER = {"model": "gpt-6.2-sol", "effort": "high"}
# the readers the run may use: Sol, or from shard 6 Terra at medium (owner 2026-12-09: Sol cost too much; the
# model trial found two Terra reads gated confirm nothing wrong, at about 38% of Sol medium's API cost a read)
MODELS = {"sol": "gpt-6.2-sol", "terra": "gpt-6.1-terra", "astra": "gpt-6.3-astra",   # Astra for Sol (owner 2026-12-11)
          "sonnet": "claude-sonnet-5-5"}      # beside Terra only: its no-gloss reads abstain (bdb_aquifer_gloss)
KEPT = {True: "ok", False: "kept: not found"}           # the outcomes of a read that is kept
RECORD_FIELDS = {"read", "entry", "page", "leaf", "image", "prompt", "promptText", "promptFile", "reader", "date",
                 "result"}
RESULT_FIELDS = {"key", "found", "page", "column", "opening", "mark", "after", "confidence"}
RESULT_OPTIONAL = {"notes"}
# fields a template asks for beyond RESULT_FIELDS: v3's bold stretches as printed (bdb_aquifer_gloss checks them)
PROMPT_RESULT_FIELDS = {"prompt_v3.md": {"bold"}, "prompt_v4.md": {"bold"}, "prompt_v5.md": {"bold"}}


def pages_for(model_entries: List[dict]) -> Dict[str, Tuple[Optional[str], int, int]]:
    """Each entry's headword, first page and last page (the next entry's
    page), the first page as the overrides correct it."""
    overrides = page_overrides()
    found = {}
    for i, entry in enumerate(model_entries):
        following = model_entries[i + 1] if i + 1 < len(model_entries) else None
        last = following["page"] if following and following["key"].startswith("BDB-") else entry["page"]
        first = overrides.get(entry["key"], {}).get("page", int(entry["page"]))
        found[entry["key"]] = (entry.get("headword"), first, max(first, int(last)))
    return found


# Identity: a read is of its entry when the text it was not shown (what it
# transcribed after the prompt's opening) matches that entry's digitised text
# far better than any entry on the same page or the pages either side. The
# candidates' text is the source model's (before any ledger item), so a
# ledger item made from a read cannot make the read look more like its entry.
IDENTITY_TOKENS = 60                  # of each candidate's text
IDENTITY_MINIMUM = 4                  # unseen tokens needed to say anything
IDENTITY_OWN = 0.65                   # least score against the entry itself
IDENTITY_MARGIN = 0.20                # over the best other candidate
IDENTITY_SLACK = 3                    # tokens a reader may add to what it was shown


def tokens(text: str) -> List[str]:
    """Words and numbers, lowercased, without marks, markup or "[Hebrew]"."""
    text = text.replace("[Hebrew]", " ")
    text = re.sub(r"\^\{([^}]*)\}", r" \1 ", text).replace("**", " ").replace("*", " ")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return re.findall(r"[a-z]+|\d+", text.lower())


@functools.lru_cache(maxsize=None)
def opening_tokens(text: str) -> Tuple[str, ...]:
    """A candidate's first IDENTITY_TOKENS tokens."""
    return tuple(tokens(text)[:IDENTITY_TOKENS])


def similarity(read: List[str], candidate: Tuple[str, ...]) -> float:
    """The share of the read's tokens in runs of two or more that the
    candidate has in the same order."""
    blocks = difflib.SequenceMatcher(None, read, candidate, autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks if block.size >= 2) / len(read)


def unseen(record: dict) -> List[str]:
    """The tokens of a read's transcription past the opening it was shown:
    past as many tokens as it was shown, and past the last of them it
    repeats (a reader that spells one of them out, "Lag" as "Lagarde", or
    adds one, still repeats the rest)."""
    read = tokens(record["result"]["opening"])
    shown = tokens(record["promptText"].split("begins «", 1)[1].split("» and continues", 1)[0])
    near = read[:len(shown) + IDENTITY_SLACK]                # a repeat, not a chance match further on
    blocks = difflib.SequenceMatcher(None, shown, near, autojunk=False).get_matching_blocks()
    return read[max([len(shown)] + [block.b + block.size for block in blocks if block.size]):]


def identity(record: dict, texts: Dict[str, str], pages: Dict[str, Tuple[Optional[str], int, int]]) -> str:
    """"own", "other:<key>" or "unsettled" (see IDENTITY_*): texts are the
    source model's entry texts, pages as pages_for gives them."""
    read = unseen(record)
    shown = tokens(record["promptText"].split("begins «", 1)[1].split("» and continues", 1)[0])
    read = read[:max(IDENTITY_MINIMUM, IDENTITY_TOKENS - len(shown))]   # what a candidate's first tokens can hold:
    if len(read) < IDENTITY_MINIMUM:                                      # a v4/v5 read reads on far past them
        return "unsettled"
    page = record["page"]
    scores = {key: similarity(read, opening_tokens(text)) for key, text in texts.items()
              if key.startswith("BDB-") and pages[key][1] - 1 <= page <= pages[key][2] + 1}
    scores.setdefault(record["entry"], similarity(read, opening_tokens(texts[record["entry"]])))
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    (best, top), runner = ranked[0], (ranked[1][1] if len(ranked) > 1 else 0.0)
    if top >= IDENTITY_OWN and round(top - runner, 9) >= IDENTITY_MARGIN:   # 1.0 - 0.8 is 0.19999999999999996
        return "own" if best == record["entry"] else "other:" + best
    return "unsettled"


def whole_mark(record: dict, digital_mark: Optional[str]) -> bool:
    """Whether a read's mark is the entry's whole mark, so that its list of
    words after the mark starts where the head reader's does: a read that
    stops inside a joined mark ("n.f." of "n.f. et m.") counts its words from
    elsewhere, and calibration must not compare it word by word."""
    squeeze = lambda text: re.sub(r"\s+", "", (text or "").replace("**", "")).rstrip(".")   # noqa: E731
    return bool(digital_mark) and squeeze(record["result"]["mark"]) == squeeze(digital_mark)


def after_aligned(record: dict) -> bool:
    """Whether a read's list of words after the mark begins where its own
    transcription continues past the mark (the mark's words found in order
    near its start, a frequency note between them allowed): a list from
    another entry, or one counted from elsewhere, does not."""
    result = record["result"]
    opening, mark = tokens(result["opening"]), tokens(result["mark"])
    after = tokens(" ".join(word["word"] for word in result["after"]))
    at, end = 0, None
    for token in mark:                                   # in order, within the first 30 tokens
        at = next((i for i in range(at, min(len(opening), 30)) if opening[i] == token), None)
        if at is None:
            return False
        at = end = at + 1
    rest = opening[end:] if end is not None else []
    return 0 < len(after) <= len(rest) and rest[:len(after)] == after   # the whole list, and nothing past what it read


def page_overrides() -> Dict[str, dict]:
    if not PAGE_OVERRIDES.exists():
        return {}
    return json.loads(PAGE_OVERRIDES.read_text(encoding="utf-8"))["overrides"]


def opening(definition: dict) -> Optional[str]:
    """The entry's digitised text before its part-of-speech mark, as the head
    reader finds it: all a reader is shown of it; None with no mark found."""
    import bdb_aquifer_head as head
    found = head.read(definition["text"], definition.get("annotations", []))
    if found.mark_start is None:
        return None
    return definition["text"][:found.mark_start].strip()


def prompt_for(key: str, entries: List[dict], definitions: Dict[str, dict], template: str) -> Tuple[str, int]:
    """The prompt for one head and its page."""
    order = [entry["key"] for entry in entries if entry["key"].startswith("BDB-")]
    at = {k: i for i, k in enumerate(order)}
    headwords = {entry["key"]: entry.get("headword") for entry in entries}
    headword, page, _ = pages_for(entries)[key]
    text = opening(definitions[key])
    if text is None:
        raise ValueError(f"{key}: no part-of-speech mark found to read up to")
    i = at[key]
    fields = {"key": key, "headword": headword, "page": page, "opening": text,
              "previous": headwords[order[i - 1]] if i else "(none)",
              "next": headwords[order[i + 1]] if i + 1 < len(order) else "(none)"}
    prompt = template
    for name, value in fields.items():
        prompt = prompt.replace("{" + name + "}", str(value))
    return prompt, page


def fetch(page: int) -> Path:
    """The page's scan, downloaded once into the cache: a JPEG of at least
    100 kB, written under a temporary name and moved into place whole."""
    path = CACHE / "pages" / f"p{page}.jpg"
    if path.exists():
        known = scans().get(str(page))                   # read after the file is seen: another run may just have pinned it
        if not known or hashlib.sha256(path.read_bytes()).hexdigest() != known:
            raise SystemExit(f"page {page}: the cached scan is not one recorded in {SCANS.name}")
        return path
    known = scans().get(str(page))
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{os.getpid()}.part")
    for attempt in range(5):
        try:
            urllib.request.urlretrieve(SCAN.format(leaf=page + LEAF_OFFSET), partial)
            data = partial.read_bytes()
            if not looks_like_a_scan(data):
                raise ValueError("not a page scan")
            if not decodes(partial):
                raise ValueError("not a decodable image")
            digest = hashlib.sha256(data).hexdigest()
            if known and digest != known:
                raise SystemExit(f"page {page}: the archive's scan is not the one recorded in {SCANS.name}")
            if not known:
                record_scan(page, digest)                # pinned before it is installed
            os.replace(partial, path)
            return path
        except Exception:
            time.sleep(5 * (attempt + 1))
        finally:
            partial.unlink(missing_ok=True)              # nothing left behind, whatever happened
    raise SystemExit(f"page {page} could not be fetched")


def looks_like_a_scan(data: bytes) -> bool:
    """A whole JPEG of a page's size: its start and end markers, and not
    mostly padding. (That it is the page asked for rests on archive.org's
    leaf numbering, leaf = page + 23, which every read checks by finding
    its head on it.)"""
    return (len(data) >= 100_000 and data.startswith(b"\xff\xd8") and data.rstrip(b"\x00").endswith(b"\xff\xd9")
            and data.count(b"\x00") <= len(data) // 2)


def decodes(path: Path) -> bool:
    """Whether libjpeg decodes every pixel of it without a warning (djpeg
    exits 2 on a truncated or corrupt scan, which macOS's sips does not
    notice) and sips gives it a page's height: checked before a scan's first
    pin."""
    if shutil.which("djpeg") is None:
        raise SystemExit("djpeg (libjpeg) is needed to check a scan before its first pin")
    try:
        strict = subprocess.run(["djpeg", "-outfile", os.devnull, str(path)], capture_output=True, timeout=120)
        out = subprocess.run(["sips", "-g", "pixelHeight", str(path)], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    height = re.search(r"pixelHeight: (\d+)", out.stdout)
    return strict.returncode == 0 and out.returncode == 0 and height is not None and int(height.group(1)) >= 1000


def scans() -> Dict[str, str]:
    return json.loads(SCANS.read_text(encoding="utf-8"))["pages"] if SCANS.exists() else {}


def record_scan(page: int, digest: str) -> None:
    """Record a page's scan the first time it is fetched, under a lock (runs
    at once may fetch), written whole and moved into place."""
    import fcntl
    SCANS.parent.mkdir(parents=True, exist_ok=True)
    with open(SCANS.with_name(".scans.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pages = scans()
        if pages.get(str(page), digest) != digest:
            raise SystemExit(f"page {page}: pinned already with other bytes")
        pages[str(page)] = digest
        document = {"description": "SHA-256 of each page scan of the 1906 print as first fetched from archive.org "
                                   "(hebrewenglishlex00browuoft, leaf = page + 23); a read attaches only these bytes.",
                    "pages": dict(sorted(pages.items(), key=lambda item: int(item[0])))}
        partial = SCANS.with_name(f".scans.{os.getpid()}.part")
        partial.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
        os.replace(partial, SCANS)


def rejected() -> Dict[str, str]:
    return json.loads(REJECTED.read_text(encoding="utf-8"))["reads"] if REJECTED.exists() else {}


def codex(folder: Path, image: str, prompt: str, answer: Path, effort: str = READER["effort"],
          model: str = READER["model"]) -> int:
    """The default reader: Codex in its folder, the page attached; its final
    message is written to `answer`."""
    command = ["codex", "exec", "-m", model, "-c", f"model_reasoning_effort={effort}",
               "-s", "workspace-write", "-C", str(folder), "--skip-git-repo-check", "-i", image,
               "-o", str(answer), "--", prompt]
    with open(folder.parent / "log.txt", "w") as log:            # outside the reader's folder
        try:
            return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=1800, cwd=folder).returncode
        except subprocess.TimeoutExpired:
            return -1


def claude(folder: Path, image: str, prompt: str, answer: Path, effort: str = READER["effort"],
           model: str = "claude-sonnet-5-5") -> int:
    """Sonnet beside Terra (owner 2026-12-10): Claude Code in print mode in
    its folder, with none of the machine's instructions, memory, skills, hooks
    or MCP servers (safe mode), file tools confined to the folder and settings
    files ignored (restricted), and no command but sips (to crop the page);
    the prompt names the page in the folder. The answer it wrote to out/ (or
    else its final message) is written to `answer`; the run's own report,
    with its token use and cost, beside the log."""
    command = ["claude", "-p", "--model", model, "--effort", effort, "--safe-mode", "--restricted",
               "--strict-mcp-config", "--no-session-persistence", "--permission-mode", "dontAsk",
               "--tools", "Read,Write,Bash", "--allowedTools", "Read", "Write", "Bash(sips:*)",
               "--output-format", "stream-json", "--verbose"]    # every tool call on record, for the audit
    with open(folder.parent / "log.txt", "w") as log:            # outside the reader's folder
        try:
            done = subprocess.run(command, input=prompt, capture_output=True, text=True, timeout=1800, cwd=folder)
        except subprocess.TimeoutExpired:
            return -1
        log.write(done.stderr)
    (folder.parent / "claude.jsonl").write_text(done.stdout, encoding="utf-8")
    if done.returncode == 0:
        try:
            report = [event for event in map(json.loads, done.stdout.splitlines()) if event.get("type") == "result"][-1]
        except (json.JSONDecodeError, IndexError):
            return 2
        if report.get("is_error") or not isinstance(report.get("result"), str):
            return 3
        written = sorted((folder / "out").glob("*.json"))      # the file the prompt asks for: Sonnet's final
        answer.write_text(written[0].read_text(encoding="utf-8") if len(written) == 1   # message may carry a
                          else report["result"], encoding="utf-8")                      # sentence before it
    return done.returncode


RUNNERS = {"codex": codex, "claude": claude}


def runner_of(model: str) -> str:
    return "claude" if model.startswith("claude-") else "codex"


def reserve(key: str) -> Tuple[str, Path]:
    """The next free read id of the entry and its folder, made atomically:
    reads running at once never share one, and none reuses a kept id."""
    (CACHE / "iso").mkdir(parents=True, exist_ok=True)
    taken = [int(path.name.split(".")[1]) for path in READS.glob(f"{key}.*.json")]
    number = max(taken, default=0) + 1
    while True:
        read = f"{key}.{number}"
        folder = CACHE / "iso" / read
        try:
            folder.mkdir()                           # atomic; folders are kept, so a used id is never free again
            return read, folder
        except FileExistsError:
            number += 1


def answer_problem(result, key: str, page: int, prompt_file: str = "prompt_v2.md") -> Optional[str]:
    """Why an answer can't be kept, or None: its fields are the ones the
    template it was shown asks for."""
    if not isinstance(result, dict):
        return "an answer that is not a JSON object"
    asked = RESULT_FIELDS | PROMPT_RESULT_FIELDS.get(prompt_file, set())
    missing = asked - set(result)
    extra = set(result) - asked - RESULT_OPTIONAL
    if missing or extra:
        return f"an answer with fields missing {sorted(missing)} or unknown {sorted(extra)}"
    if not isinstance(result["page"], int) or isinstance(result["page"], bool) or not isinstance(result["key"], str):
        return "an answer whose fields have the wrong types"
    if result["key"] != key or result["page"] != page:
        return f"an answer for {result['key']} on page {result['page']}, not {key} on {page}"
    if not isinstance(result["found"], bool) or result["confidence"] not in ("high", "medium", "low"):
        return "an answer whose found or confidence is malformed"
    if not all(isinstance(result[name], str) for name in ("opening", "mark")) \
            or not isinstance(result.get("notes", ""), str) or not isinstance(result["after"], list) \
            or not all(isinstance(word, dict) and set(word) == {"word", "weight"} and isinstance(word["word"], str)
                       and isinstance(word["weight"], str) and word["weight"] in WEIGHTS for word in result["after"]):
        return "an answer whose fields have the wrong types"
    if "bold" in result and not (isinstance(result["bold"], list)
                                 and all(isinstance(stretch, str) and stretch.strip() for stretch in result["bold"])):
        return "an answer whose bold stretches are malformed"
    if result["column"] not in ("left", "right") and (result["found"] or result["column"] is not None):
        return "an answer whose column is malformed"
    if names_a_path(json.dumps(result, ensure_ascii=False)):
        return "an answer naming a path of the machine"
    return None


PRIVATE_PATH = re.compile(r"\b(?i:file):|~[\w.-]*/|\\\\[A-Za-z]")   # file URLs (even to a named host), home and backslashed paths (checked on JSON text, which doubles each \\)
# …and any other absolute path: a slash after a space, quote or bracket, then two or more parts
ABSOLUTE_PATH = re.compile(r"(?<![\w./])(?!//[\w-]+\.[\w.-]+/)/+(?:[\w.~-][\w .~-]*/)+[\w.~-]*")


def names_a_path(text: str) -> bool:
    """Whether text names a path of a machine (never published)."""
    return bool(PRIVATE_PATH.search(text) or ABSOLUTE_PATH.search(text))
WEIGHTS = {"heavy", "medium", "roman", "italic", "hebrew", "superscript", "unsure"}


def read_one(key: str, prompt: str, page: int, runner: Callable[[Path, str, str, Path], int] = None,
             scan: Callable[[int], Path] = fetch, effort: str = READER["effort"],
             model: str = READER["model"], prompt_file: str = PROMPT.name) -> Tuple[str, str]:
    """One blind read of one head, kept as a record if sound; its id and
    outcome. effort: the reader's (high, or medium since the 2026-12-09
    trial), and model (MODELS), given to Codex and kept in the record;
    prompt_file: the template the prompt was rendered from."""
    runner = runner or functools.partial(RUNNERS[runner_of(model)], effort=effort, model=model)
    source = scan(page)
    read, reserved = reserve(key)
    folder = reserved / "reader"                                  # the reader's folder
    for sub in ("pages", "work"):
        (folder / sub).mkdir(parents=True)
    attached = folder / "pages" / f"p{page}.jpg"
    shutil.copy(source, attached)
    image = hashlib.sha256(attached.read_bytes()).hexdigest()   # the exact bytes the reader is given
    if scans().get(str(page)) != image:
        return read, "the attached scan is not the one recorded for its page"
    answer = reserved / "answer.json"                             # this reservation's, outside the reader's folder
    status = runner(folder, f"pages/p{page}.jpg", prompt, answer)
    if status != 0:
        return read, f"the reader failed (exit {status})"
    if not answer.exists():
        return read, "no answer"
    text = answer.read_text(encoding="utf-8").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        result = json.loads(text, object_pairs_hook=no_duplicates)
    except (json.JSONDecodeError, ValueError):
        return read, "an answer that is not JSON, or has a key twice"
    problem = answer_problem(result, key, page, prompt_file)
    if problem:
        return read, problem
    record = {
        "read": read, "entry": key, "page": page, "leaf": page + LEAF_OFFSET, "image": image,
        "prompt": hashlib.sha256(prompt.encode("utf-8")).hexdigest(), "promptText": prompt,
        "promptFile": prompt_file, "reader": f"{runner_of(model)} {model} {effort}",
        "date": datetime.date.today().isoformat(), "result": result,
    }
    publish(READS / f"{read}.json", json.dumps(record, ensure_ascii=False, indent=1) + "\n")
    return read, KEPT[result["found"]]


def publish(path: Path, text: str) -> None:
    """Write a record whole or not at all, and never over another: written
    beside it, then linked into place (the link fails if the name is taken)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.{os.getpid()}.part")
    partial.write_bytes(text.encode("utf-8"))
    try:
        os.link(partial, path)
    finally:
        partial.unlink()


def no_duplicates(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("a key twice")
    return dict(pairs)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--parallel", type=int, default=6)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--effort", choices=("medium", "high"), default=READER["effort"],
                        help="the reader's reasoning effort (medium matched high on the 2026-12-09 trial)")
    parser.add_argument("--model", choices=sorted(MODELS), default="sol", help="the reader (MODELS)")
    parser.add_argument("--prompt", choices=("v3", "v4", "v5"), default="v3",
                        help="the template: v4 reads on through a note in parentheses after the mark, v5 also "
                             "through a numbered head's series")
    options = parser.parse_args(argv)
    entries = json.load(open(MODEL, encoding="utf-8"))["entries"]
    definitions = {entry["key"]: entry["senses"][0]["definition"]
                   for entry in json.load(open(LEXICON, encoding="utf-8"))["entries"]}
    template_file = READS / f"prompt_{options.prompt}.md"
    template = template_file.read_text(encoding="utf-8")
    tasks = [(key, *prompt_for(key, entries, definitions, template)) for key in dict.fromkeys(options.keys)]
    if options.plan_only:
        print(tasks[0][1])
        return 0
    for page in sorted({page for _, _, page in tasks}):
        fetch(page)
    return run_batch(tasks, options.parallel, functools.partial(read_one, effort=options.effort,
                                                             model=MODELS[options.model],
                                                             prompt_file=template_file.name))


def run_batch(tasks: List[Tuple[str, str, int]], parallel: int,
              reader: Callable[..., Tuple[str, str]] = None) -> int:
    """Read each (key, prompt, page); 0 when every read was kept, else 1
    (the kept reads stay)."""
    reader = reader or read_one
    failed = 0
    with ThreadPoolExecutor(parallel) as pool:
        for i, (read, outcome) in enumerate(pool.map(lambda task: reader(*task), tasks), 1):
            print(i, read, outcome, flush=True)
            failed += outcome not in KEPT.values()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
