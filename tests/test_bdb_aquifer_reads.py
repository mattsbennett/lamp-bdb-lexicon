"""The blind reads of the 1906 print kept as evidence
(sources/bdb_aquifer/head_reads/) and the harness that makes them
(scripts/bdb_aquifer_reads.py). No test here runs a reader: the harness
takes one as an argument."""
import collections
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bdb_aquifer_reads as reads  # noqa: E402

# Ledger items whose read sets the print's typography a little differently
# from the item: BDB-3706's print has the brackets of "n.[m.]" roman, the
# item bolds the whole mark (one item can't bold part of its words); so too
# BDB-4191's, BDB-4355's and BDB-7405's. BDB-7716.5 sets no bold in its
# transcription, where its weights and stretches (and every other read) bold
# "for a judge, calling for judgment".
TYPOGRAPHY_ALLOWED = {"BDB-3706.1", "BDB-4191.1", "BDB-4355.1", "BDB-7405.5", "BDB-7716.5", "BDB-8713.5"}
# A rejected read cited as evidence: BDB-11045.2 is not a read of that
# entry's head but of the separate cross-reference entry the digitised text
# runs on at its end, whose numeral the ledger item corrects.
CROSS_REFERENCE_READS = {"BDB-11045.2": ("II.", "I.", "Dn 6:19.—")}   # its item: from, to, and the text before
# Headwords the digitised text spells otherwise than the print (both reads
# agree): kept as they are until headwords can be corrected.
HEADWORD_DIFFERENCES = {"BDB-3360": "digitised חָצַן, printed [חָצַץ]",
                        "BDB-4194": "printed מ(וֺ)רַשְׁתִּי: the parenthesis parts the read's first Hebrew word",
                        "BDB-5723": "digitised מִשְׁאֶלֶת, printed [מִשְׁאֶרֶת]",
                        "BDB-6086": "digitised נָעַץ, printed נָטַע",
                        "BDB-7411": "digitised עָרָהע, printed [עָרָה]", "BDB-7423": "digitised מַּעֲרֶ֫נֶת, printed מַעֲרֶ֫כֶת",
                        "BDB-7727": "digitised פַּלָּחוּת, printed פַּלָּצוּת", "BDB-7789": "digitised [פִּחְלָה], printed [פְּצָלָה]",
                        "BDB-7790": "digitised [פָּחַם], printed [פָּצַם]", "BDB-7879": "digitised פַּרְחִי, printed פַּרְצִי",
                        "BDB-8284": "digitised חִפּוּי, printed צִפּוּי", "BDB-8320": "digitised חִםפֹּ֫רֶן, printed צִפֹּ֫רֶן",
                        "BDB-8958": "digitised רָרַח, printed רָוַח", "BDB-9425": "digitised שֵׁךְַ, printed [שֵׂחַ]",
                        "BDB-9667": "printed מִשְׁבְּצ(וֹ)ת: the parenthesis parts the read's first Hebrew word",
                        "BDB-11073": "digitised כָּרוֺו, printed כָּרוֹז", "BDB-11519": "digitised תְּוַל, printed תְּקַל",
                        "BDB-10038": "printed שָׁלִ(י)שׁ: the parenthesis parts the read's first Hebrew word",
                        "BDB-10142": "digitised שִׁמְוֺנִי, printed שִׁמְרֹנִי",
                        "BDB-10544": "digitised תּוֺלָיִ, printed תּוֺלָעִי",
                        "BDB-10547": "digitised מְתַלְּיוֺת, printed מְתַלְּעוֹת",
                        "BDB-10652": "digitised תִּרְוָה (Terra's read too), Sol reads תִּרְזָה",
                        "BDB-10703": "digitised אַךְ, printed [אַח]",
                        "BDB-10711": "digitised אֲחַשְׁדַּרְפְּנִרן, printed [אֲחַשְׁדַּרְפְּנִין]",
                        "BDB-10807": "digitised בְּבָה, printed [בְּנָה]",
                        "BDB-10837": "digitised דְַד, printed [גְּדַד]",
                        "BDB-10865": "digitised זָהָב, printed דְּהַב",
                        "BDB-10885": "digitised דְּבַר, printed [דְּכַר]",
                        "BDB-10970": "digitised תֵלֶם, printed חֵ֫לֶם",
                        "BDB-11006": "digitised פְעֵם, printed טְעֵם",
                        "BDB-11015": "digitised יְדַל, printed יְדַע",
                        "BDB-11040": "digitised יְרַךְ, printed [יְרַח]",
                        "BDB-11070": "digitised כְּפַחת, printed כְּפַת",
                        "BDB-11071": "digitised לְּרָא, printed [כְּרָא]",
                        "BDB-11094": "digitised לֵרָי, printed [לֵוָי]",
                        "BDB-11138": "digitised מִנְרָן, printed מִנְיָן",
                        "BDB-11148": "digitised טְרַט, printed [מְרַט]",
                        "BDB-11156": "digitised נְבִרא, printed [נְבִיא]",
                        "BDB-11172": "digitised נְוָלוּ, נְוָלִר, printed נְוָלִי, נְוָלוּ",
                        "BDB-11179": "digitised נִרחוֺךְַ, printed [נִיחוֹחַ]",
                        "BDB-11187": "digitised נְכַּק, printed נְפַק",
                        "BDB-11198": "digitised נִשְׁתְּרָן (Sol's read too), Terra reads [נִשְׁתְּוָן]",
                        "BDB-11199": "digitised נְתִינִרן, printed [נְתִינִין]",
                        "BDB-11207": "digitised סְִ+גד, printed סְגִד",
                        "BDB-11214": "digitised סְילק, printed [סְלֵק]",
                        "BDB-11294": "digitised פֶּצָר, printed פֶּחָר",
                        "BDB-11310": "digitised פַּרְסַר, printed פַּרְסָי",
                        "BDB-11326": "digitised צַא, printed צַד",
                        "BDB-11354": "digitised פיתרס Kt, printed קיתרס Kt",
                        "BDB-11412": "digitised שַגִּרא, printed שַׂגִּיא",
                        "BDB-11427": "digitised שְׁבַךְ, printed שְׁבַח"}
# Homographs the print leaves unnumbered but its own cross-references call
# "I." ("v. however I. אוה"), as the digitised text numbers them (both reads
# and the scan agree): the numeral stays, which the links resolve by.
NUMERAL_DIFFERENCES = {"BDB-201": "printed † [אָוָה], digitised † I. [אָוָה]",
                       "BDB-206": "printed † תַּאֲוָה, digitised † I. תַּאֲוָה"}
# A read that misreads the headword the digitised text and the other read have
# right (the scan checked): a reader's slip, no ledger item missing.
# A printer's slip in a mark the digitised text sets right, which the parser
# could not read as printed (both reads and the scan agree): the mark stays.
MARK_DIFFERENCES = {"BDB-6924": "printed n[.m.], digitised n.[m.] (the print's full stop inside the bracket)",
                    "BDB-8223": "printed [n.m.], digitised n. [m.] (an item can't move the bracket across the bold)"}
HEADWORD_MISREADS = {"BDB-2014.2": "reads דַּבֶּ֫רֶה for the print's דַּבֶּ֫רֶת (the tav's foot)",
                     "BDB-7589.2": "reads [הֲפִיגָה] for the print's [הֲפוּגָה] (its other reads and the digitised text agree)",
                     "BDB-11182.3": "reads נְסַח for the print's נְסַךְ (the digitised text and Sol's read)"}


def records():
    return [(path, json.loads(path.read_text(encoding="utf-8"))) for path in sorted(reads.READS.glob("BDB-*.json"))]


def bold_definition(text, *bold):
    """A definition with each given piece bold (first occurrence in order)."""
    items = [{"type": "hebrew", "start": m.start(), "end": m.end(), "text": m.group()}
             for m in re.finditer(r"[\u0590-\u05ff][\u0590-\u05ff\s]*[\u0590-\u05ff]|[\u0590-\u05ff]", text)]
    at = 0
    for piece in bold:
        start = text.index(piece, at)
        items.append({"type": "emphasis", "start": start, "end": start + len(piece), "data": {"style": "bold"}})
        at = start + len(piece)
    return {"text": text, "annotations": items}


class Sandbox:
    """The harness pointed at a temporary reads folder and cache."""

    def __enter__(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.saved = (reads.READS, reads.CACHE, reads.SCANS)
        reads.READS, reads.CACHE, reads.SCANS = root / "reads", root / "cache", root / "reads" / "scans.json"
        self.scan = root / "p1.jpg"
        self.scan.write_bytes(b"scan")
        reads.READS.mkdir(parents=True)
        reads.SCANS.write_text(json.dumps({"pages": {"1": hashlib.sha256(b"scan").hexdigest()}}))
        return self

    def __exit__(self, *exc):
        reads.READS, reads.CACHE, reads.SCANS = self.saved
        self.temporary.cleanup()


def answering(result, status=0, seen=None):
    """A reader that answers `result` and exits with `status`."""
    def runner(folder, image, prompt, answer):
        if seen is not None:
            seen["files"] = sorted(str(path.relative_to(folder)) for path in folder.rglob("*"))
            seen["image"] = image
        answer.write_text(json.dumps(result), encoding="utf-8")
        return status
    return runner


def spaced(text):
    """A pattern for text as printed: a space between letters
    is a space, letters together are together, and spacing
    after a mark or bracket may differ."""
    text, out, i = text.replace("**", ""), "", 0
    while i < len(text):
        if text[i].isspace():
            j = len(text) - len(text[i:].lstrip())
            out += r"\s+" if i and j < len(text) and text[i - 1].isalpha() and text[j].isalpha() else r"\s*"
            i = j
            continue
        out += re.escape(text[i])
        if not text[i].isalpha() and i + 1 < len(text) and not text[i + 1].isspace():
            out += r"\s*"
        i += 1
    return out

def raw(text):
    """A reader that answers exactly `text`."""
    def runner(folder, image, prompt, answer):
        answer.write_text(text, encoding="utf-8")
        return 0
    return runner


GOOD = {"key": "BDB-2", "found": True, "page": 1, "column": "left", "opening": "† אָב **n.m.** father",
        "mark": "n.m.", "after": [{"word": "father", "weight": "medium"}], "bold": ["father"], "confidence": "high"}


class HarnessTests(unittest.TestCase):
    def test_the_reader_sees_only_the_text_before_the_mark(self):
        definition = bold_definition("† אָב n.m. father, ancestor", "n.m.")
        self.assertEqual(reads.opening(definition), "† אָב")
        self.assertIsNone(reads.opening({"text": "אָב v. II. אבה", "annotations": []}))
        # the first bold span is a stem heading, the mark roman: no cutoff, no read (BDB-798)
        self.assertIsNone(reads.opening(bold_definition("† אָרַג vb. weave (NH id.)—Qal Pt. weaver", "Qal")))
        entries = [{"key": "BDB-1", "page": 1, "headword": "א"}, {"key": "BDB-2", "page": 1, "headword": "אָב"},
                   {"key": "BDB-3", "page": 2, "headword": "אֵב"}]
        template = reads.PROMPT.read_text(encoding="utf-8")
        prompt, page = reads.prompt_for("BDB-2", entries, {"BDB-2": definition}, template)
        self.assertEqual(page, 1)
        self.assertIn("«† אָב»", prompt)
        self.assertNotIn("father", prompt)                                      # nothing after the mark
        self.assertNotRegex(prompt, r"\{(key|headword|page|opening|previous|next)\}")
        self.assertIn("after the entry headed א and before the entry headed אֵב", prompt)
        with self.assertRaises(ValueError):
            reads.prompt_for("BDB-2", entries, {"BDB-2": {"text": "אָב v. אבה", "annotations": []}}, template)

    def test_a_read_runs_in_a_folder_of_its_own_inputs_and_is_kept_with_its_provenance(self):
        seen = {}
        with Sandbox() as box:
            first = reads.read_one("BDB-2", "the prompt", 1, runner=answering(GOOD, seen=seen), scan=lambda page: box.scan)
            second = reads.read_one("BDB-2", "the prompt", 1, runner=answering(GOOD), scan=lambda page: box.scan)
            record = json.loads((reads.READS / "BDB-2.1.json").read_text(encoding="utf-8"))
        self.assertEqual((first, second), (("BDB-2.1", "ok"), ("BDB-2.2", "ok")))      # each read kept apart
        self.assertEqual(seen["files"], ["pages", "pages/p1.jpg", "work"])               # only its inputs
        self.assertEqual(seen["image"], "pages/p1.jpg")
        self.assertEqual(set(record), reads.RECORD_FIELDS)
        self.assertEqual((record["entry"], record["page"], record["leaf"], record["promptFile"]), ("BDB-2", 1, 24, "prompt_v3.md"))   # new reads are shown v3
        self.assertEqual(record["image"], hashlib.sha256(b"scan").hexdigest())          # the bytes attached
        self.assertEqual((record["promptText"], record["prompt"]), ("the prompt", hashlib.sha256(b"the prompt").hexdigest()))
        self.assertEqual(record["result"], GOOD)

    def test_a_v4_read_reads_on_past_the_note_and_says_so(self):
        """Owner 2026-12-11: heads whose gloss follows an etymology's note
        longer than v3's window are read with v4, which is v3 reading on
        through the note; the record names the template it was shown."""
        v3, v4 = (reads.READS / f"prompt_{v}.md" for v in ("v3", "v4"))
        self.assertIn("prompt_v4.md", reads.PROMPT_FILES)
        self.assertIn("through the 15th word after its closing parenthesis", v4.read_text(encoding="utf-8"))
        self.assertNotIn("closing parenthesis", v3.read_text(encoding="utf-8"))
        with Sandbox() as box:
            outcome = reads.read_one("BDB-2", "the prompt", 1, runner=answering(GOOD), scan=lambda page: box.scan,
                                     prompt_file="prompt_v4.md")
            record = json.loads((reads.READS / "BDB-2.1.json").read_text(encoding="utf-8"))
        self.assertEqual((outcome, record["promptFile"]), (("BDB-2.1", "ok"), "prompt_v4.md"))
        self.assertEqual(reads.answer_problem({k: v for k, v in GOOD.items() if k != "bold"}, "BDB-2", 1, "prompt_v4.md"),
                         "an answer with fields missing ['bold'] or unknown []")   # v4 asks for the stretches too

    def test_the_reader_s_effort_is_given_to_codex_and_kept(self):
        """The full run reads at medium from shard 3 (the 2026-12-09 trial):
        Codex is asked for it and the record says so; high stays the default."""
        import subprocess
        from unittest import mock
        commands = []
        def run(command, **kwargs):
            commands.append(command)
            return subprocess.CompletedProcess(command, 0)
        with Sandbox() as box, mock.patch.object(reads.subprocess, "run", run):
            reads.read_one("BDB-2", "p", 1, scan=lambda page: box.scan, effort="medium")
            reads.read_one("BDB-2", "p", 1, scan=lambda page: box.scan)
            reads.read_one("BDB-2", "p", 1, runner=answering(GOOD), scan=lambda page: box.scan, effort="medium")
            record = json.loads((reads.READS / "BDB-2.3.json").read_text(encoding="utf-8"))
            reads.read_one("BDB-2", "p", 1, scan=lambda page: box.scan, effort="medium", model="gpt-6.1-terra")
            reads.read_one("BDB-2", "p", 1, runner=answering(GOOD), scan=lambda page: box.scan, effort="medium",
                           model="gpt-6.1-terra")
            terra = json.loads((reads.READS / "BDB-2.5.json").read_text(encoding="utf-8"))
        models = [command[command.index("-m") + 1] for command in commands]
        self.assertEqual(models, ["gpt-6.2-sol", "gpt-6.2-sol", "gpt-6.1-terra"])
        self.assertEqual(terra["reader"], "codex gpt-6.1-terra medium")
        commands = commands[:2]
        efforts = [part for command in commands for part in command if part.startswith("model_reasoning_effort=")]
        self.assertEqual(efforts, ["model_reasoning_effort=medium", "model_reasoning_effort=high"])
        self.assertEqual(record["reader"], "codex gpt-6.2-sol medium")
        if reads.MODEL.exists() and reads.LEXICON.exists():                  # the command line passes it on
            batches = []
            with mock.patch.object(reads, "fetch", lambda page: None), \
                    mock.patch.object(reads, "run_batch", lambda tasks, parallel, reader: batches.append(reader) or 0):
                reads.main(["BDB-4", "--effort", "medium"])
                reads.main(["BDB-4"])
                reads.main(["BDB-4", "--effort", "medium", "--model", "terra"])
            self.assertEqual([(reader.keywords["effort"], reader.keywords["model"]) for reader in batches],
                             [("medium", "gpt-6.2-sol"), ("high", "gpt-6.2-sol"), ("medium", "gpt-6.1-terra")])

    def test_a_sonnet_read_runs_claude_confined_to_its_folder_and_says_so(self):
        """Owner 2026-12-10: Sonnet beside Terra. Claude Code reads in print mode
        with no instructions, memory or MCP servers of the machine, file tools
        held to its folder and no command but sips; the answer it wrote to out/
        is kept (its final message may carry a sentence first), and the record
        names the reader, which the gate needs (a Sonnet no-gloss read abstains)."""
        import subprocess
        from unittest import mock
        commands = []
        def run(command, **kwargs):
            commands.append((command, kwargs))
            (Path(kwargs["cwd"]) / "out").mkdir()
            (Path(kwargs["cwd"]) / "out" / "BDB-2.json").write_text(json.dumps(GOOD), encoding="utf-8")
            events = [{"type": "system"}, {"type": "result", "is_error": False, "result": "Saved.\n" + json.dumps(GOOD)}]
            return subprocess.CompletedProcess(command, 0, stdout="\n".join(map(json.dumps, events)), stderr="")
        with Sandbox() as box, mock.patch.object(reads.subprocess, "run", run):
            read, outcome = reads.read_one("BDB-2", "p", 1, scan=lambda page: box.scan, effort="medium",
                                           model="claude-sonnet-5-5")
            record = json.loads((reads.READS / f"{read}.json").read_text(encoding="utf-8"))
        command, kwargs = commands[0]
        self.assertEqual((outcome, record["reader"], record["result"]), ("ok", "claude claude-sonnet-5-5 medium", GOOD))
        self.assertEqual((command[:2], kwargs["input"]), (["claude", "-p"], "p"))
        for flag in ("--safe-mode", "--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, command)
        self.assertEqual(command[command.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(command[command.index("--allowedTools") + 1:command.index("--output-format")],
                         ["Read", "Write", "Bash(sips:*)"])
        self.assertEqual(reads.MODELS["sonnet"], "claude-sonnet-5-5")
        self.assertEqual(reads.MODELS["astra"], "gpt-6.3-astra")             # in Sol's place (owner 2026-12-11)

    def test_an_unsound_answer_is_not_kept(self):
        cases = [(answering(GOOD, status=3), "the reader failed (exit 3)"),
                 (answering(dict(GOOD, key="BDB-9")), "an answer for BDB-9 on page 1, not BDB-2 on 1"),
                 (answering(dict(GOOD, page=7)), "an answer for BDB-2 on page 7, not BDB-2 on 1"),
                 (answering({k: v for k, v in GOOD.items() if k != "mark"}), "an answer with fields missing ['mark'] or unknown []"),
                 (answering(dict(GOOD, extra=1)), "an answer with fields missing [] or unknown ['extra']"),
                 (answering({k: v for k, v in GOOD.items() if k != "bold"}), "an answer with fields missing ['bold'] or unknown []"),
                 (answering(dict(GOOD, bold="father")), "an answer whose bold stretches are malformed"),
                 (answering(dict(GOOD, bold=[" "])), "an answer whose bold stretches are malformed"),
                 (answering(dict(GOOD, bold=[3])), "an answer whose bold stretches are malformed"),
                 (answering(dict(GOOD, notes="see /Volumes/x")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="see ~/x")), "an answer naming a path of the machine"),
                 (answering([1]), "an answer that is not a JSON object"),
                 (answering(dict(GOOD, opening=None)), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, mark=3)), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, after=[None])), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, after=[{"word": "x", "weight": "bold"}])), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, notes="in /var/folders/x")), "an answer naming a path of the machine"),
                 (raw('{"key": "BDB-2", "found": true, "found": false}'), "an answer that is not JSON, or has a key twice"),
                 (answering(dict(GOOD, page=1.0)), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, page=True)), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, after=[{"word": "x", "weight": ["medium"]}])), "an answer whose fields have the wrong types"),
                 (answering(dict(GOOD, found=False, column="middle")), "an answer whose column is malformed"),
                 (answering(dict(GOOD, notes="at /mnt/print/scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at C:/print/scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="in /workspace/x")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="scan at /srv/scans/p1.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="file:/Users/x/p1.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="file:///Users/x/p1.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at //Users/alice/scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at ~alice/print/scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at /My Scans/page.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="file://mac-mini.local/Users/example/scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at /Éditions/scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at C:\\print\\scan.jpg")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="in /root/x")), "an answer naming a path of the machine"),
                 (answering(dict(GOOD, notes="at \\\\server\\share")), "an answer naming a path of the machine"),
                 (lambda folder, image, prompt, answer: 0, "no answer")]
        for runner, outcome in cases:
            with Sandbox() as box:
                got = reads.read_one("BDB-2", "the prompt", 1, runner=runner, scan=lambda page: box.scan)
                kept = list(reads.READS.glob("BDB-*.json")) if reads.READS.exists() else []
            self.assertEqual((got[1], kept), (outcome, []), outcome)
        with Sandbox() as box:                                                   # a finding, kept, but no success
            got = reads.read_one("BDB-2", "p", 1, runner=answering(dict(GOOD, found=False)), scan=lambda page: box.scan)
        self.assertEqual(got, ("BDB-2.1", "kept: not found"))

    def test_an_answer_has_the_fields_its_template_asks_for(self):
        v2 = {k: v for k, v in GOOD.items() if k != "bold"}
        self.assertIsNone(reads.answer_problem(v2, "BDB-2", 1, "prompt_v2.md"))
        self.assertIsNone(reads.answer_problem(GOOD, "BDB-2", 1, "prompt_v3.md"))
        self.assertEqual(reads.answer_problem(GOOD, "BDB-2", 1, "prompt_v2.md"),
                         "an answer with fields missing [] or unknown ['bold']")
        self.assertEqual(reads.answer_problem(v2, "BDB-2", 1, "prompt_v3.md"),
                         "an answer with fields missing ['bold'] or unknown []")

    def test_a_word_ending_in_file_is_no_path(self):
        self.assertFalse(reads.names_a_path("the profile: of the letter; see https://archive.org/details/x"))

    def test_a_read_is_known_by_what_it_was_not_shown(self):
        texts = {"BDB-1": "† [עָלַל] vb. denom. Pō‘. glean (grapes or olives; לִפֵּט of grain);—Pō‘. Impf. Lv 19:10 Dt 24:21",
                 "BDB-2": "† [עָלַל] vb. denom. act or play the child;—only Pō‘. Pt. עַמִּי נֹגְשָׂיו מְעוֺלֵל Is 3:12",
                 "BDB-3": "† I. בָּרִיח n.pr.m. one of tribe of Judah 1 Ch 4:20.",
                 "BDB-4": "† II. בָּרִיח n.pr.m. one of tribe of Judah 1 Ch 4:20.",
                 "BDB-5": "† [כֹּל] n.m. " + "lorem ipsum dolor " * 25 + "act or play the child;—only Pō‘. Pt. Is 3:12",
                 "BDB-9": "† [עָלַל] vb. denom. act or play the child;—only Pō‘. Pt. עַמִּי נֹגְשָׂיו מְעוֺלֵל Is 3:12"}
        pages = {key: (None, 5, 5) for key in texts}
        pages["BDB-1"] = (None, 4, 4)                                           # the page before: a candidate
        pages["BDB-9"] = (None, 9, 9)                                           # two pages away: not a candidate
        # BDB-5 quotes BDB-2's words past its first 60 tokens: only an entry's opening is compared

        def record(entry, shown, opening):
            return {"entry": entry, "page": 5, "promptText": f"x begins «{shown}» and continues y",
                    "result": {"opening": opening}}
        shown = "† [עָלַל]"
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [**עָלַל**] **n.m.** act or play the child ;—only **Pō^{ʿ}.** *Pt.* Is 3^{12}"),
                                        texts, pages), "own")                   # another mark: still its entry
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [עָלַל] **vb. denom.** **Pō^{ʿ}.** glean (grapes or olives; [Hebrew] of grain);—"),
                                        texts, pages), "other:BDB-1")           # its neighbour's text
        self.assertEqual(reads.identity(record("BDB-3", "† I. בָּרִיח", "† I. בָּרִיח **n.pr.m.** one of tribe of Judah 1 Ch 4^{20}."),
                                        texts, pages), "unsettled")             # twins: nothing tells them apart
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [עָלַל] **vb.** act or"), texts, pages), "unsettled")   # too short
        body = " ".join(("act", "or", "play", "the", "child", "only", "Pt", "Is")[n % 8] + f" {n}" for n in range(120))
        longer = {"BDB-2": "† [עָלַל] vb. denom. " + body,                   # a long entry, read far past its opening
                  "BDB-1": "† [עָלַל] vb. denom. glean grapes or olives of grain Lv 19:10 Dt 24:21"}
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [עָלַל] **vb. denom.** " + body), longer,
                                        {key: (None, 5, 5) for key in longer}), "own")
        # only as much of a v5 read as a candidate's first tokens can hold is compared (BDB-8397.5)
        short = {"BDB-6": "† חֵמֶת n.[m.] waterskin (NH id.)—הַחֵמֶת Gn 21:15", "BDB-7": "† חֵמָה n.[m.] heat (NH id.)—Gn 1:1"}
        self.assertEqual(reads.identity(record("BDB-6", "† חֵמֶת", "† חֵמֶת **n.[m.]** waterskin (NH *id.*)"), short,
                                        {key: (None, 5, 5) for key in short}), "own")   # BDB-3221: 1.0 over 0.8, the margin
        self.assertEqual(reads.identity(record("BDB-2", "† [עָלַל] (so Lag BN 31) vb. denom. act or",
                                               "† [עָלַל] (so Lagarde BN 31) vb. denom. act or"), texts, pages),
                         "unsettled")                                           # an echo with one word spelled out
        self.assertEqual(reads.identity(record("BDB-2", "† [עָלַל] (so Lag BN 31) vb. denom. act or",
                                               "† [עָלַל] (so Lagarde, BN p. 31 f.) vb. denom. act or play the"), texts, pages),
                         "unsettled")                                           # an echo with words added: two unseen
        self.assertEqual(reads.identity(record("BDB-2", "† 1. [עָלַל]", "† I. [עָלַל] **vb. denom.** act or play the child;—only "
                                               "**Pō^{ʿ}.** *Pt.* Is 3^{1}"), texts, pages), "own")   # a "1" further on is no echo
        self.assertEqual(reads.identity(record("BDB-2", "† [עָלַל] vb. denom.", "† [עָלַל] vb. denom. act or"), texts, pages),
                         "unsettled")                                           # what it was shown is no evidence
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [עָלַל] **vb.** act play child only Pt. Is"), texts, pages),
                         "unsettled")                                           # agreeing only word by word
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [עָלַל] **vb. denom.** act or plays a child, only Qal Is 9"),
                                        texts, pages), "unsettled")             # too little of its own text
        self.assertEqual(reads.identity(record("BDB-2", shown, "† [עָלַל] **vb.** act or [Hebrew] [Hebrew] [Hebrew] play the child"),
                                        texts, pages), "own")                   # "[Hebrew]" is not a word

    def test_a_scan_another_run_just_pinned_is_taken(self):
        with Sandbox(), mock.patch.object(reads, "looks_like_a_scan", lambda data: True), \
                mock.patch.object(reads, "decodes", lambda path: True):
            page = reads.CACHE / "pages" / "p7.jpg"
            page.parent.mkdir(parents=True)
            pins = reads.scans

            def scans_then_the_other_run():                                     # it pins and installs just after we look
                seen = pins()
                if not page.exists():                                           # its pin, written as record_scan would
                    reads.SCANS.write_text(json.dumps({"pages": dict(seen, **{"7": hashlib.sha256(b"page seven").hexdigest()})}))
                    page.write_bytes(b"page seven")
                return seen
            with mock.patch.object(reads, "scans", scans_then_the_other_run), \
                    mock.patch.object(reads.urllib.request, "urlretrieve", lambda url, to: Path(to).write_bytes(b"page seven")):
                self.assertEqual(reads.fetch(7).read_bytes(), b"page seven")

    def test_the_evidence_holds_in_a_clean_checkout(self):
        """Without the generated model and lexicon, the evidence tests that
        need them skip, and the rest pass."""
        missing = Path(tempfile.gettempdir()) / "no-such-dir"
        with mock.patch.object(reads, "MODEL", missing / "source_model.json"), \
                mock.patch.object(reads, "LEXICON", missing / "bdb_lexicon.json"):
            result = unittest.TestResult()
            unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceTests).run(result)
        self.assertEqual(([str(test) for test, _ in result.failures + result.errors], result.testsRun > 10), ([], True))

    def test_a_correction_keeps_the_print_s_word_boundaries(self):
        self.assertRegex("n.f. marching;—", spaced("n.f. marching"))
        self.assertRegex("n.[m.] pl. abstr.", spaced("n.[m.] pl. abstr."))
        self.assertRegex("n. f. marching", spaced("n.f. marching"))            # spacing after a mark may differ
        self.assertNotRegex("n.f. marching;—", spaced("n.f. march ing"))       # a word split
        self.assertNotRegex("n.f. march ing;—", spaced("n.f. marching"))       # a word joined

    def test_a_batch_says_when_a_read_failed(self):
        outcomes = {"BDB-2": "ok", "BDB-3": "kept: not found", "BDB-4": "the reader failed (exit 1)"}
        reader = lambda key, prompt, page: (key + ".1", outcomes[key])   # noqa: E731
        with mock.patch("sys.stdout"):
            self.assertEqual(reads.run_batch([("BDB-2", "p", 1), ("BDB-3", "p", 1)], 2, reader), 0)
            self.assertEqual(reads.run_batch([("BDB-2", "p", 1), ("BDB-4", "p", 1)], 2, reader), 1)

    def test_a_stale_answer_is_never_taken_for_a_new_read(self):
        with Sandbox() as box:
            (reads.CACHE / "iso").mkdir(parents=True)
            (reads.CACHE / "iso" / "BDB-2.1.answer").write_text(json.dumps(GOOD))   # left by an older layout
            (reads.CACHE / "iso" / "answer.json").write_text(json.dumps(GOOD))
            got = reads.read_one("BDB-2", "p", 1, runner=lambda folder, image, prompt, answer: 0, scan=lambda page: box.scan)
        self.assertEqual(got, ("BDB-2.1", "no answer"))

    def test_a_record_is_published_whole_and_never_over_another(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "BDB-2.1.json"
            reads.publish(path, "first")
            with self.assertRaises(FileExistsError):
                reads.publish(path, "second")
            with self.assertRaises(UnicodeEncodeError):
                reads.publish(Path(temporary) / "BDB-3.1.json", "\ud800")         # fails before the name exists
            self.assertEqual((path.read_text(), sorted(p.name for p in Path(temporary).iterdir())), ("first", ["BDB-2.1.json"]))

    def test_a_scan_must_be_the_recorded_one(self):
        with Sandbox() as box:
            (reads.CACHE / "pages").mkdir(parents=True)
            (reads.CACHE / "pages" / "p7.jpg").write_bytes(b"another page")
            reads.SCANS.write_text(json.dumps({"pages": {"7": hashlib.sha256(b"page seven").hexdigest()}}))
            with self.assertRaises(SystemExit):
                reads.fetch(7)                                                  # a cached scan of other bytes
            (reads.CACHE / "pages" / "p8.jpg").write_bytes(b"page eight")
            with self.assertRaises(SystemExit):
                reads.fetch(8)                                                  # a cached scan with no pin
            box.scan.write_bytes(b"changed")
            got = reads.read_one("BDB-2", "p", 7, runner=answering(dict(GOOD, page=7)), scan=lambda page: box.scan)
        self.assertEqual(got[1], "the attached scan is not the one recorded for its page")

    def test_only_a_whole_jpeg_is_taken_for_a_scan(self):
        page = b"\xff\xd8" + bytes(range(256)) * 400 + b"\xff\xd9"
        self.assertTrue(reads.looks_like_a_scan(page))
        self.assertFalse(reads.looks_like_a_scan(page[:50_000]))                # too small
        self.assertFalse(reads.looks_like_a_scan(page[:-2]))                    # cut short: no end marker
        self.assertFalse(reads.looks_like_a_scan(b"\xff\xd8" + bytes(200_000)))  # padding, no end marker
        self.assertFalse(reads.looks_like_a_scan(b"\xff\xd8" + bytes(200_000) + b"\xff\xd9"))   # mostly padding
        self.assertFalse(reads.looks_like_a_scan(b"GIF8" + page[4:]))

    def test_a_scan_is_decoded_before_its_first_pin(self):
        cached = sorted((ROOT / ".cache/bdb_aquifer_reads/pages").glob("p*.jpg"))[:1]
        if not cached:
            self.skipTest("no page scan cached")
        self.assertTrue(reads.decodes(cached[0]))
        with tempfile.TemporaryDirectory() as temporary:
            fake = Path(temporary) / "p1.jpg"
            fake.write_bytes(b"\xff\xd8" + bytes(range(256)) * 400 + b"\xff\xd9")   # the markers, but no image
            self.assertFalse(reads.decodes(fake))
            small = Path(temporary) / "small.jpg"                              # an image, but not of a page
            subprocess.run(["sips", "-Z", "400", str(cached[0]), "--out", str(small)], capture_output=True, check=True)
            self.assertFalse(reads.decodes(small))
            truncated = Path(temporary) / "truncated.jpg"                      # whole markers, half the data
            data = cached[0].read_bytes()
            truncated.write_bytes(data[:len(data) // 2] + b"\xff\xd9")
            self.assertTrue(reads.looks_like_a_scan(truncated.read_bytes()))
            self.assertFalse(reads.decodes(truncated))
            with mock.patch.object(reads.shutil, "which", lambda name: None), self.assertRaises(SystemExit):
                reads.decodes(cached[0])
            with Sandbox(), mock.patch.object(reads.urllib.request, "urlretrieve",
                                              lambda url, to: shutil.copyfile(fake, to)), \
                    mock.patch.object(reads.time, "sleep", lambda seconds: None):
                with self.assertRaises(SystemExit):
                    reads.fetch(9)
                self.assertEqual((sorted(reads.scans()), sorted(p.name for p in (reads.CACHE / "pages").iterdir())),
                                 (["1"], []))                                   # nothing pinned, nothing cached

    def test_a_pin_is_never_replaced_and_survives_runs_at_once(self):
        with Sandbox():
            reads.record_scan(7, "a" * 64)
            reads.record_scan(8, "b" * 64)
            self.assertEqual(reads.scans()["7"], "a" * 64)
            with self.assertRaises(SystemExit):
                reads.record_scan(7, "c" * 64)
            threads = [threading.Thread(target=reads.record_scan, args=(100 + i, f"{i:064d}")) for i in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(sorted(int(page) for page in reads.scans()), [1, 7, 8] + list(range(100, 108)))

    def test_reads_at_once_never_share_an_id_and_none_is_overwritten(self):
        with Sandbox():
            ids = []
            threads = [threading.Thread(target=lambda: ids.append(reads.reserve("BDB-2")[0])) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(len(set(ids)), 8)
            (reads.READS / "BDB-5.1.json").write_text("{}")
            self.assertEqual(reads.reserve("BDB-5")[0], "BDB-5.2")                 # a kept id is never reused


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = records()
        cls.pages = reads.pages_for(json.load(open(reads.MODEL, encoding="utf-8"))["entries"]) \
            if reads.MODEL.exists() else None

    def test_the_folder_is_kept_in_git(self):
        for name in reads.PROMPT_FILES + ("BDB-1.1.json", "pages.json", "scans.json", "rejected.json", "calibration.json"):
            ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", str(reads.READS / name)], cwd=ROOT).returncode
            self.assertEqual(ignored, 1, name)                                  # 0 would mean ignored
        for name in ("scratch.log", "work/private.txt", ".BDB-1.1.json.9.part", "BDB-scratch.json/private.txt",
                     "scans.json/private.txt"):
            ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", str(reads.READS / name)], cwd=ROOT).returncode
            self.assertEqual(ignored, 0, name)

    def test_every_read_attached_a_recorded_scan(self):
        pages = reads.scans()
        for path, record in self.records:
            self.assertEqual(record["image"], pages[str(record["page"])], path.name)

    def test_a_usable_read_s_mark_differs_only_where_the_ledger_says(self):
        """Not identity (that is identity()): a finding. Where a usable read's
        mark differs from the corrected text, a ledger item is missing (this
        surfaced BDB-6316's gender)."""
        import bdb_aquifer_head as head
        if not (reads.LEXICON.exists() and reads.MODEL.exists()):
            self.skipTest("no lexicon built")
        usable = self.usable()
        definitions = {entry["key"]: entry["senses"][0]["definition"]
                       for entry in json.load(open(reads.LEXICON, encoding="utf-8"))["entries"]}
        # (the dagger a reader keeps inside a joined mark, "n.m. and † f.", BDB-4323, is no mark word)
        squeeze = lambda text: re.sub(r"[\s†]+", "", (text or "").replace("**", ""))   # noqa: E731
        for path, record in self.records:
            if record["read"] not in usable:
                continue
            definition = definitions[record["entry"]]
            digital = squeeze(head.read(definition["text"], definition.get("annotations", [])).mark)
            printed = squeeze(record["result"]["mark"])
            if record["entry"] in MARK_DIFFERENCES:
                continue
            self.assertTrue(printed and (printed.startswith(digital) or digital.startswith(printed)), path.name)

    def test_a_usable_read_s_numeral_and_headword_differ_only_where_listed(self):
        """Findings, as above: the homograph numeral (this surfaced BDB-1457)
        and the headword's consonants (unless the reader wrote "[Hebrew]", as
        prompt_v1 allows, or the print spells it otherwise)."""
        if not (reads.LEXICON.exists() and reads.MODEL.exists()):
            self.skipTest("no lexicon built")
        usable = self.usable()
        definitions = {entry["key"]: entry["senses"][0]["definition"]
                       for entry in json.load(open(reads.LEXICON, encoding="utf-8"))["entries"]}
        consonants = lambda text: re.sub(r"[^\u05d0-\u05ea]", "", text)   # noqa: E731
        for path, record in self.records:
            result = record["result"]
            if record["read"] not in usable:
                continue
            numeral = re.compile(r"^[†\s\[]*\b(I{1,3}|IV|VI{0,3}|V)\.")
            digital, printed = (numeral.match(text) for text in
                                (reads.opening(definitions[record["entry"]]) or "", result["opening"].replace("**", "")))
            if record["entry"] not in NUMERAL_DIFFERENCES:
                self.assertEqual(digital and digital.group(1), printed and printed.group(1), path.name)   # the homograph
            else:
                self.assertEqual((digital and digital.group(1), printed), ("I", None), path.name)
            first = re.search(r"[\u0590-\u05ff][\u0590-\u05ff\u05be]*", reads.opening(definitions[record["entry"]]) or "")
            # the read's own headword: its first Hebrew word (v2 asks for it as printed; v1 allowed "[Hebrew]")
            # (with any Latin combining mark a reader puts in it: BDB-2423.1's "מַהֲלֻמ̄וֹת")
            head = re.findall(r"\[Hebrew\]|[\u0590-\u05ff][\u0590-\u05ff\u05be\u0300-\u036f]*", result["opening"])[:1]
            if record["promptFile"] != "prompt_v1.md":
                self.assertNotEqual(head, ["[Hebrew]"], path.name)
            if first is None or record["entry"] in HEADWORD_DIFFERENCES or record["read"] in HEADWORD_MISREADS \
                    or head in ([], ["[Hebrew]"]):
                continue
            self.assertEqual(consonants(first.group()), consonants(head[0]), path.name)

    def test_reads_whose_word_lists_start_elsewhere_are_known(self):
        """Usable reads whose mark is not the whole digital mark (a joined mark
        cut short, or one the reader ran on): their words after the mark start
        elsewhere, so calibration compares only reads for which whole_mark()
        holds. These are they."""
        import bdb_aquifer_head as head
        if not (reads.LEXICON.exists() and reads.MODEL.exists()):
            self.skipTest("no lexicon built")
        definitions = {entry["key"]: entry["senses"][0]["definition"]
                       for entry in json.load(open(reads.LEXICON, encoding="utf-8"))["entries"]}
        kept = {record["read"]: record for _, record in self.records}
        partial = sorted(read for read in self.usable() if not reads.whole_mark(
            kept[read], head.read(definitions[kept[read]["entry"]]["text"],
                                  definitions[kept[read]["entry"]].get("annotations", [])).mark))
        self.assertEqual(partial, ["BDB-10109.2", "BDB-10177.1", "BDB-10177.2", "BDB-10177.3", "BDB-10177.4",
                                   "BDB-10299.1", "BDB-10299.2", "BDB-10323.1", "BDB-10323.2", "BDB-10329.1",
                                   "BDB-10329.2", "BDB-10354.1", "BDB-10354.3", "BDB-10423.1", "BDB-10423.2",
                                   "BDB-10448.1", "BDB-10546.1", "BDB-10546.2", "BDB-10546.3", "BDB-10546.4",
                                   "BDB-10597.1", "BDB-10597.2", "BDB-10608.1", "BDB-10643.1", "BDB-10643.2",
                                   "BDB-10659.1", "BDB-10659.3", "BDB-10876.1", "BDB-10876.2", "BDB-10876.3",
                                   "BDB-10876.4", "BDB-10932.1", "BDB-11141.1", "BDB-11141.3", "BDB-1122.1",
                                   "BDB-1122.2", "BDB-1422.1", "BDB-1422.2", "BDB-1539.1", "BDB-1539.2", "BDB-1570.3",
                                   "BDB-1570.4", "BDB-1781.1", "BDB-1781.2", "BDB-1901.2", "BDB-199.1", "BDB-199.2",
                                   "BDB-208.1", "BDB-208.2", "BDB-2142.1", "BDB-2142.2", "BDB-2178.1", "BDB-2178.2",
                                   "BDB-2256.1", "BDB-2256.2", "BDB-240.1", "BDB-240.3", "BDB-2430.1", "BDB-2430.2",
                                   "BDB-2564.1", "BDB-2564.2", "BDB-262.1", "BDB-262.2", "BDB-2702.1", "BDB-2702.2",
                                   "BDB-350.1", "BDB-350.2", "BDB-3505.2", "BDB-3505.3", "BDB-3518.1", "BDB-3518.2",
                                   "BDB-3518.3", "BDB-3706.1", "BDB-3706.2", "BDB-3706.3", "BDB-3706.4", "BDB-3706.5",
                                   "BDB-3722.1", "BDB-3722.2", "BDB-3722.3", "BDB-3797.1", "BDB-3797.3", "BDB-3823.1",
                                   "BDB-3823.2", "BDB-3988.1", "BDB-3988.2", "BDB-4323.1", "BDB-4323.2", "BDB-4406.1",
                                   "BDB-4406.2", "BDB-4406.3", "BDB-4406.4", "BDB-4406.5", "BDB-455.1", "BDB-455.2",
                                   "BDB-4552.1", "BDB-4658.1", "BDB-4658.2", "BDB-4696.1", "BDB-4696.2", "BDB-4696.3",
                                   "BDB-472.1", "BDB-472.2", "BDB-4762.2", "BDB-5.2", "BDB-5342.1", "BDB-5837.2",
                                   "BDB-6065.1", "BDB-6065.2", "BDB-6065.3", "BDB-6065.4", "BDB-6146.1", "BDB-6146.2",
                                   "BDB-6372.1", "BDB-6372.2", "BDB-6401.1", "BDB-6401.2", "BDB-647.1", "BDB-647.2",
                                   "BDB-6650.1", "BDB-6650.2", "BDB-6650.3", "BDB-6798.2", "BDB-6896.1", "BDB-6896.2",
                                   "BDB-6924.1", "BDB-6924.2", "BDB-71.1", "BDB-71.2", "BDB-7119.1", "BDB-7119.2",
                                   "BDB-7202.1", "BDB-7202.2", "BDB-7202.3", "BDB-7202.4", "BDB-7269.1", "BDB-7289.1",
                                   "BDB-7315.1", "BDB-7315.2", "BDB-7366.1", "BDB-7367.1", "BDB-7401.1", "BDB-7420.1",
                                   "BDB-7557.1", "BDB-7557.2", "BDB-7636.1", "BDB-7636.2", "BDB-7636.3", "BDB-7636.4",
                                   "BDB-7671.2", "BDB-7724.1", "BDB-7724.2", "BDB-7724.3", "BDB-7724.4", "BDB-7788.2",
                                   "BDB-7801.2", "BDB-7814.2", "BDB-7814.3", "BDB-7815.2", "BDB-7819.4", "BDB-8096.2",
                                   "BDB-8186.1", "BDB-8186.2", "BDB-8223.1", "BDB-8223.2", "BDB-831.1", "BDB-831.2",
                                   "BDB-8375.1", "BDB-8608.1", "BDB-8608.2", "BDB-8715.1", "BDB-8743.1", "BDB-8743.2",
                                   "BDB-8743.3", "BDB-879.1", "BDB-879.2", "BDB-8898.1", "BDB-8898.2", "BDB-8955.1",
                                   "BDB-8955.2", "BDB-8955.3", "BDB-8955.4", "BDB-9048.1", "BDB-9048.2", "BDB-9048.3",
                                   "BDB-9048.4", "BDB-9109.1", "BDB-9109.2", "BDB-9109.3", "BDB-9109.4", "BDB-9109.5",
                                   "BDB-9146.1", "BDB-9146.2", "BDB-9146.3", "BDB-9146.4", "BDB-9242.1", "BDB-9242.2",
                                   "BDB-939.1", "BDB-939.2", "BDB-9464.1", "BDB-9599.2", "BDB-9599.4", "BDB-9637.2",
                                   "BDB-9667.1", "BDB-9667.2", "BDB-9727.1", "BDB-9727.3", "BDB-9727.4", "BDB-9821.1",
                                   "BDB-9821.2", "BDB-9936.1", "BDB-9939.1", "BDB-9939.2", "BDB-9956.1", "BDB-9959.3"])
        self.assertTrue(reads.whole_mark({"result": {"mark": "**adj. gent.**"}}, "adj. gent"))     # a final period
        self.assertFalse(reads.whole_mark({"result": {"mark": "n.f."}}, "n.f. et m."))
        self.assertFalse(reads.whole_mark({"result": {"mark": ""}}, None))

    def test_each_usable_read_s_word_list_follows_its_mark(self):
        """Calibration and the gloss gate compare word lists only where
        after_aligned() holds (and whole_mark()): a neighbour's list put in a
        record does not. These v3 lists start past a note the digitised mark
        runs into (":? cf. Ez 43:13 (f.:Ez 1:18)", ":Gn 1:3 (f.:…)") or that
        the reader's mark takes in ("n.m. (f.)", shards 1–2; the gate passes
        the note, citation_note()), or split
        a siglum the transcription runs together (BDB-6875.1, "𝔊L" as "𝔊"
        and "L"): the gate gives them no answer."""
        if not reads.MODEL.exists():
            self.skipTest("no source model built")
        kept = {record["read"]: record for _, record in self.records}
        self.assertEqual(sorted(read for read in self.usable() if not reads.after_aligned(kept[read])),
                         ["BDB-10002.1", "BDB-10088.1", "BDB-10088.3", "BDB-10101.1", "BDB-10121.1", "BDB-10170.1",
                          "BDB-10188.1", "BDB-10188.3", "BDB-10200.1", "BDB-10319.3", "BDB-10515.1", "BDB-10538.1",
                          "BDB-10575.1", "BDB-10643.1", "BDB-10643.2", "BDB-10659.1", "BDB-10853.1", "BDB-10853.3",
                          "BDB-10944.1", "BDB-10944.3", "BDB-10970.1", "BDB-11074.1", "BDB-11166.1", "BDB-11168.1",
                          "BDB-11173.1", "BDB-11173.2", "BDB-1122.1", "BDB-1122.2", "BDB-11233.1", "BDB-11303.1",
                          "BDB-11303.3", "BDB-11306.1", "BDB-11307.1", "BDB-11319.1", "BDB-11319.3", "BDB-11345.1",
                          "BDB-11351.1", "BDB-11393.1", "BDB-11420.1", "BDB-11463.1", "BDB-1422.2", "BDB-1539.1",
                          "BDB-1539.2", "BDB-1570.3", "BDB-1570.4", "BDB-1781.1", "BDB-1781.2", "BDB-199.1",
                          "BDB-199.2", "BDB-208.1", "BDB-208.2", "BDB-2142.1", "BDB-2142.2", "BDB-2218.2",
                          "BDB-240.1", "BDB-240.3", "BDB-2430.1", "BDB-2430.2", "BDB-262.1", "BDB-262.2",
                          "BDB-2761.1", "BDB-3085.2", "BDB-3988.1", "BDB-3988.2", "BDB-455.2", "BDB-4658.1",
                          "BDB-4658.2", "BDB-4815.1", "BDB-4815.2", "BDB-4953.3", "BDB-5188.1", "BDB-5303.2",
                          "BDB-5313.1", "BDB-5342.1", "BDB-5634.1", "BDB-5807.1", "BDB-5852.2", "BDB-5857.1",
                          "BDB-5857.2", "BDB-5887.1", "BDB-5887.2", "BDB-5887.3", "BDB-5908.1", "BDB-5915.1",
                          "BDB-5951.2", "BDB-5958.1", "BDB-5958.3", "BDB-5990.1", "BDB-6065.3", "BDB-6065.4",
                          "BDB-6074.1", "BDB-6134.2", "BDB-6140.2", "BDB-6153.2", "BDB-6240.2", "BDB-6251.1",
                          "BDB-6255.2", "BDB-6255.3", "BDB-6255.4", "BDB-6358.1", "BDB-6394.1", "BDB-6489.1",
                          "BDB-6494.2", "BDB-6494.3", "BDB-6494.4", "BDB-6518.1", "BDB-6518.3", "BDB-6534.1",
                          "BDB-6534.2", "BDB-6552.1", "BDB-6661.2", "BDB-6672.1", "BDB-6756.1", "BDB-6756.2",
                          "BDB-6763.1", "BDB-6763.2", "BDB-6875.1", "BDB-6883.1", "BDB-6897.2", "BDB-6929.1",
                          "BDB-6969.2", "BDB-6990.5", "BDB-7041.1", "BDB-71.1", "BDB-71.2", "BDB-7117.1",
                          "BDB-7117.2", "BDB-7121.2", "BDB-7124.2", "BDB-7231.2", "BDB-7231.3", "BDB-7232.1",
                          "BDB-7248.2", "BDB-7273.2", "BDB-7280.2", "BDB-7280.3", "BDB-7305.2", "BDB-7338.1",
                          "BDB-7367.1", "BDB-7464.2", "BDB-7506.2", "BDB-7506.3", "BDB-7514.1", "BDB-7583.1",
                          "BDB-7635.2", "BDB-7635.3", "BDB-7635.4", "BDB-7666.2", "BDB-7666.3", "BDB-7680.3",
                          "BDB-7680.4", "BDB-7698.2", "BDB-7781.3", "BDB-7781.4", "BDB-7819.2", "BDB-7843.2",
                          "BDB-7870.1", "BDB-7963.3", "BDB-7965.2", "BDB-7965.3", "BDB-7965.4", "BDB-8078.2",
                          "BDB-8164.2", "BDB-8186.2", "BDB-8202.2", "BDB-8207.2", "BDB-8212.2", "BDB-8237.2",
                          "BDB-831.1", "BDB-831.2", "BDB-8320.2", "BDB-8397.4", "BDB-8428.3", "BDB-8440.2",
                          "BDB-8448.2", "BDB-8449.2", "BDB-8450.1", "BDB-8491.2", "BDB-8506.2", "BDB-8506.3",
                          "BDB-8628.2", "BDB-8628.4", "BDB-8631.2", "BDB-8655.2", "BDB-8660.2", "BDB-8701.2",
                          "BDB-8704.2", "BDB-8704.3", "BDB-8704.4", "BDB-879.2", "BDB-8795.2", "BDB-8801.2",
                          "BDB-8801.4", "BDB-8844.2", "BDB-8864.1", "BDB-8874.2", "BDB-8897.3", "BDB-8897.4",
                          "BDB-8911.1", "BDB-8955.1", "BDB-8955.2", "BDB-8955.3", "BDB-8955.4", "BDB-9025.1",
                          "BDB-9048.1", "BDB-9093.1", "BDB-9146.1", "BDB-9146.3", "BDB-9272.1", "BDB-9332.3",
                          "BDB-9335.1", "BDB-9335.3", "BDB-9408.1", "BDB-9599.3", "BDB-9627.1", "BDB-9638.1",
                          "BDB-9638.3", "BDB-9798.1", "BDB-9814.1", "BDB-9915.1", "BDB-9915.3", "BDB-9958.1",
                          "BDB-9968.1"])
        swapped = dict(kept["BDB-9391.1"], result=dict(kept["BDB-9391.1"]["result"], after=kept["BDB-9392.1"]["result"]["after"]))
        self.assertFalse(reads.after_aligned(swapped))                          # round 9's substitution
        longer = dict(kept["BDB-3686.1"], result=dict(kept["BDB-3686.1"]["result"], after=kept["BDB-3767.1"]["result"]["after"]))
        self.assertFalse(reads.after_aligned(longer))                           # round 10's: the same start, then more
        cut = kept["BDB-9391.1"]["result"]["after"]
        self.assertTrue(reads.after_aligned(dict(kept["BDB-9391.1"], result=dict(kept["BDB-9391.1"]["result"], after=cut[:2]))))
        whole = reads.tokens(kept["BDB-9391.1"]["result"]["opening"])          # "n m is 51 3 exultation …"
        rest = whole[whole.index("m") + 1:]
        self.assertTrue(reads.after_aligned(dict(kept["BDB-9391.1"], result=dict(
            kept["BDB-9391.1"]["result"], after=[{"word": " ".join(rest), "weight": "roman"}]))))
        past = [{"word": " ".join(rest), "weight": "roman"}, {"word": "more", "weight": "roman"}]   # all it read, then more
        self.assertFalse(reads.after_aligned(dict(kept["BDB-9391.1"], result=dict(kept["BDB-9391.1"]["result"], after=past))))
        self.assertFalse(reads.after_aligned(dict(kept["BDB-9391.1"], result=dict(
            kept["BDB-9391.1"]["result"], after=cut[:2] + [{"word": "glean", "weight": "medium"}]))))
        self.assertFalse(reads.after_aligned(dict(kept["BDB-9391.1"], result=dict(kept["BDB-9391.1"]["result"], after=[]))))
        self.assertFalse(reads.after_aligned(dict(kept["BDB-9391.1"], result=dict(kept["BDB-9391.1"]["result"], mark="n.m. adv."))))   # a mark not all there

    def test_the_calibration_reads_are_all_kept(self):
        """150 heads read twice for calibration; the ledger items that cite
        both reads have both, agreeing."""
        kept = {record["read"]: record for _, record in self.records}
        calibration = json.load(open(reads.READS / "calibration.json", encoding="utf-8"))   # by id: more reads may come
        self.assertEqual((len(calibration["v1"]), len(calibration["v2"])), (150, 40))
        for version, heads in (("prompt_v1.md", calibration["v1"]), ("prompt_v2.md", calibration["v2"])):
            for head, ids in heads.items():
                self.assertGreaterEqual(len(ids), 2, head)
                for read in ids:
                    self.assertIn(read, kept)
                    self.assertEqual((kept[read]["entry"], kept[read]["promptFile"]), (head, version), read)
        # a read the harness refused still took its id (reserve()): BDB-4257.1 answered fields of the wrong types,
        # BDB-7475.1 an answer that was not JSON; BDB-282.3 the Sonnet trial's (2026-12-10), kept in its own folder
        refused = {"BDB-4257.1", "BDB-7475.1", "BDB-282.3"}
        for read in kept:
            entry, number = read.rsplit(".", 1)
            self.assertIn(f"{entry}.{int(number) - 1}", (kept.keys() | refused) if number != "1" else {f"{entry}.0"}, read)
        self.assertFalse(refused & kept.keys())
        both = [item for item in json.load(open(ROOT / "sources/bdb_aquifer/corrections.json", encoding="utf-8"))["corrections"]
                if "both blind reads" in item.get("notes", "")]
        self.assertEqual(sorted(item["entry"] for item in both), ["BDB-1457", "BDB-6316"])
        numbered = lambda text: re.sub(r"[^a-z0-9.\[\]&]", "", unicodedata.normalize(   # noqa: E731
            "NFKD", text.replace("**", "")).lower())
        for item in both:
            first, second = (kept[item["entry"] + suffix]["result"] for suffix in (".1", ".2"))
            self.assertEqual((second["found"], second["confidence"], second["mark"]), (True, "high", first["mark"]), item["entry"])
            self.assertIn(item["entry"] + ".2", self.usable() if reads.MODEL.exists() else {item["entry"] + ".2"})
            for result in (first, second):                                      # each transcription shows the correction
                tail = re.split(r"[\u0590-\u05ff]+", item["before"])[-1].lstrip("]) ,")
                self.assertIn(numbered(tail[-30:] + item["to"] + item["after"][:4]), numbered(result["opening"]), item["entry"])

    def identities(self):
        """Each kept record's identity, and what it was scored against."""
        if not hasattr(type(self), "_identities"):
            import bdb_aquifer_outline as outline
            model = json.load(open(reads.MODEL, encoding="utf-8"))["entries"]
            texts = {entry["key"]: outline.entry_text(entry) for entry in model}
            pages = reads.pages_for(model)
            found = {record["read"]: reads.identity(record, texts, pages)
                     for _, record in self.records if record["result"]["found"]}
            near = type(self)._near = {}                                        # the entries on or beside each page
            for key in texts:
                if key.startswith("BDB-"):
                    for page in range(pages[key][1] - 1, pages[key][2] + 2):
                        near.setdefault(page, []).append(key)
            type(self)._identities = (found, texts, pages)
        return type(self)._identities

    def usable(self):
        """Found, of its own entry, and not rejected: the only reads any use takes."""
        found, rejected = self.identities()[0], reads.rejected()
        return {read for read, status in found.items() if status == "own" and read not in rejected}

    def test_a_found_read_of_another_entry_or_of_none_for_sure_is_rejected(self):
        """The threat: a reader that read another entry. These checks do not
        defend against fabricated records; a record's authenticity rests on
        the pinned scan, the kept prompt and two blind reads anyone can re-run."""
        if not reads.MODEL.exists():
            self.skipTest("no source model built")
        found, texts, pages = self.identities()
        consonants = lambda text: re.sub(r"[^\u05d0-\u05ea]", "", text or "")   # noqa: E731
        self.assertEqual(sorted(read for read, status in found.items() if status != "own"),
                         ["BDB-10086.1", "BDB-10086.3", "BDB-10390.1", "BDB-10390.2", "BDB-10390.3", "BDB-10411.1",
                          "BDB-10411.2", "BDB-10411.3", "BDB-10513.1", "BDB-10532.1", "BDB-10532.2", "BDB-10750.1",
                          "BDB-10750.2", "BDB-10750.3", "BDB-10842.1", "BDB-10842.3", "BDB-10940.1", "BDB-10940.2",
                          "BDB-10940.3", "BDB-11035.1", "BDB-11035.2", "BDB-11035.3", "BDB-11045.2", "BDB-11045.3",
                          "BDB-11144.1", "BDB-11144.3", "BDB-11150.1", "BDB-11150.2", "BDB-11150.3", "BDB-11182.2",
                          "BDB-11182.4", "BDB-11182.5", "BDB-11373.1", "BDB-11373.3", "BDB-11415.1", "BDB-11415.3",
                          "BDB-11476.3", "BDB-11476.4", "BDB-11476.5", "BDB-11494.1", "BDB-11494.3", "BDB-11504.1",
                          "BDB-11504.3", "BDB-177.1", "BDB-177.2", "BDB-1936.1", "BDB-1936.2", "BDB-2107.1",
                          "BDB-2107.2", "BDB-2135.1", "BDB-2135.2", "BDB-2517.1", "BDB-2517.2", "BDB-2517.3",
                          "BDB-3233.1", "BDB-3233.2", "BDB-3341.1", "BDB-3341.3", "BDB-3360.2", "BDB-3360.3",
                          "BDB-3360.4", "BDB-3567.2", "BDB-374.1", "BDB-374.2", "BDB-4087.3", "BDB-4087.4",
                          "BDB-4319.1", "BDB-4319.2", "BDB-5312.2", "BDB-5685.1", "BDB-5685.2", "BDB-5685.4",
                          "BDB-5806.1", "BDB-5806.2", "BDB-5806.3", "BDB-5806.4", "BDB-5816.1", "BDB-5816.2",
                          "BDB-5816.3", "BDB-5875.1", "BDB-5959.1", "BDB-5959.2", "BDB-5959.3", "BDB-5959.4",
                          "BDB-5959.5", "BDB-5959.6", "BDB-5960.2", "BDB-6344.1", "BDB-635.1", "BDB-635.2",
                          "BDB-6381.2", "BDB-643.2", "BDB-644.1", "BDB-644.2", "BDB-6510.1", "BDB-6510.2",
                          "BDB-6870.1", "BDB-6870.2", "BDB-6919.1", "BDB-6919.2", "BDB-7083.1", "BDB-7083.2",
                          "BDB-7105.1", "BDB-7105.2", "BDB-7393.1", "BDB-7396.2", "BDB-7417.1", "BDB-7417.2",
                          "BDB-7535.2", "BDB-7537.2", "BDB-7540.2", "BDB-7540.3", "BDB-7540.4", "BDB-7540.5",
                          "BDB-7540.6", "BDB-7540.7", "BDB-7696.1", "BDB-7696.2", "BDB-7738.1", "BDB-7738.2",
                          "BDB-805.1", "BDB-805.2", "BDB-8072.1", "BDB-8161.1", "BDB-8161.3", "BDB-8375.2",
                          "BDB-8375.3", "BDB-8375.4", "BDB-8413.2", "BDB-8413.3", "BDB-8413.4", "BDB-8422.2",
                          "BDB-8422.3", "BDB-8425.1", "BDB-8425.2", "BDB-8535.1", "BDB-8535.4", "BDB-8568.2",
                          "BDB-878.1", "BDB-878.2", "BDB-884.1", "BDB-884.2", "BDB-8879.2", "BDB-8879.3",
                          "BDB-8879.5", "BDB-9143.1", "BDB-9143.2", "BDB-9143.3", "BDB-9287.1", "BDB-9287.3",
                          "BDB-9342.1", "BDB-9342.2", "BDB-9425.2", "BDB-9427.1", "BDB-9443.1", "BDB-9746.1",
                          "BDB-9746.2", "BDB-9746.3", "BDB-9766.1", "BDB-9766.2", "BDB-9766.3", "BDB-9767.3",
                          "BDB-9776.1", "BDB-9776.2", "BDB-9776.3", "BDB-9874.1"])
        for read, status in found.items():
            if status != "own":
                self.assertIn(read, reads.rejected())
            if status.startswith("other:"):                                     # the reason names what it read
                self.assertIn(consonants(pages[status[6:]][0]), consonants(reads.rejected()[read]), read)

    def test_no_neighbour_s_text_or_read_passes_for_an_entry(self):
        """Rounds 4-6 substituted another entry's answer into a record: every
        such substitution, made exhaustively, is never taken for the entry."""
        if not reads.MODEL.exists():
            self.skipTest("no source model built")
        found, texts, pages = self.identities()
        kept = {record["read"]: record for _, record in self.records}
        usable, on_page = self.usable(), {}
        for read in usable:
            on_page.setdefault(kept[read]["page"], []).append(kept[read])
        for read in sorted(usable):
            record = kept[read]
            swaps = [(key, texts[key][:400]) for key in self._near.get(record["page"], []) if key != record["entry"]]
            swaps += [(other["entry"], other["result"]["opening"]) for other in on_page[record["page"]]
                      if other["entry"] != record["entry"]]
            for owner, opening in swaps:
                swapped = dict(record, result=dict(record["result"], opening=opening))
                # more rivals can only take "own" away, so what isn't the entry's beside the text's owner alone
                # isn't beside them all: scoring every rival for every answer took hours
                pair = {key: texts[key] for key in (record["entry"], owner)}
                if reads.identity(swapped, pair, pages) == "own":
                    self.assertNotEqual(reads.identity(swapped, texts, pages), "own", read)

    def test_rejected_reads_are_kept_reads_with_a_reason(self):
        kept = {record["read"] for _, record in self.records}
        self.assertEqual(sorted(reads.rejected()), ["BDB-10086.1", "BDB-10086.3", "BDB-10390.1", "BDB-10390.2",
                                                    "BDB-10390.3", "BDB-10411.1", "BDB-10411.2", "BDB-10411.3",
                                                    "BDB-10513.1", "BDB-10532.1", "BDB-10532.2", "BDB-10750.1",
                                                    "BDB-10750.2", "BDB-10750.3", "BDB-10842.1", "BDB-10842.3",
                                                    "BDB-10940.1", "BDB-10940.2", "BDB-10940.3", "BDB-11035.1",
                                                    "BDB-11035.2", "BDB-11035.3", "BDB-11045.2", "BDB-11045.3",
                                                    "BDB-11144.1", "BDB-11144.3", "BDB-11150.1", "BDB-11150.2",
                                                    "BDB-11150.3", "BDB-11182.2", "BDB-11182.4", "BDB-11182.5",
                                                    "BDB-11373.1", "BDB-11373.3", "BDB-11415.1", "BDB-11415.3",
                                                    "BDB-11476.1", "BDB-11476.3", "BDB-11476.4", "BDB-11476.5",
                                                    "BDB-11494.1", "BDB-11494.3", "BDB-11504.1", "BDB-11504.3",
                                                    "BDB-177.1", "BDB-177.2", "BDB-1936.1", "BDB-1936.2",
                                                    "BDB-2107.1", "BDB-2107.2", "BDB-2135.1", "BDB-2135.2",
                                                    "BDB-2517.1", "BDB-2517.2", "BDB-2517.3", "BDB-3233.1",
                                                    "BDB-3233.2", "BDB-3341.1", "BDB-3341.3", "BDB-3360.2",
                                                    "BDB-3360.3", "BDB-3360.4", "BDB-3567.2", "BDB-374.1",
                                                    "BDB-374.2", "BDB-4087.3", "BDB-4087.4", "BDB-4319.1",
                                                    "BDB-4319.2", "BDB-4614.1", "BDB-5312.2", "BDB-5685.1",
                                                    "BDB-5685.2", "BDB-5685.4", "BDB-5806.1", "BDB-5806.2",
                                                    "BDB-5806.3", "BDB-5806.4", "BDB-5816.1", "BDB-5816.2",
                                                    "BDB-5816.3", "BDB-5875.1", "BDB-5959.1", "BDB-5959.2",
                                                    "BDB-5959.3", "BDB-5959.4", "BDB-5959.5", "BDB-5959.6",
                                                    "BDB-5960.2", "BDB-6125.1", "BDB-6344.1", "BDB-635.1",
                                                    "BDB-635.2", "BDB-6381.2", "BDB-643.2", "BDB-644.1", "BDB-644.2",
                                                    "BDB-6510.1", "BDB-6510.2", "BDB-6870.1", "BDB-6870.2",
                                                    "BDB-6919.1", "BDB-6919.2", "BDB-7083.1", "BDB-7083.2",
                                                    "BDB-7105.1", "BDB-7105.2", "BDB-7393.1", "BDB-7396.2",
                                                    "BDB-7417.1", "BDB-7417.2", "BDB-7535.2", "BDB-7537.2",
                                                    "BDB-7540.2", "BDB-7540.3", "BDB-7540.4", "BDB-7540.5",
                                                    "BDB-7540.6", "BDB-7540.7", "BDB-7696.1", "BDB-7696.2",
                                                    "BDB-7738.1", "BDB-7738.2", "BDB-805.1", "BDB-805.2",
                                                    "BDB-8072.1", "BDB-8161.1", "BDB-8161.3", "BDB-8279.1",
                                                    "BDB-8375.2", "BDB-8375.3", "BDB-8375.4", "BDB-8413.2",
                                                    "BDB-8413.3", "BDB-8413.4", "BDB-8422.2", "BDB-8422.3",
                                                    "BDB-8425.1", "BDB-8425.2", "BDB-8463.1", "BDB-8471.1",
                                                    "BDB-8535.1", "BDB-8535.4", "BDB-8568.2", "BDB-8673.1",
                                                    "BDB-878.1", "BDB-878.2", "BDB-884.1", "BDB-884.2", "BDB-8871.3",
                                                    "BDB-8879.2", "BDB-8879.3", "BDB-8879.5", "BDB-9143.1",
                                                    "BDB-9143.2", "BDB-9143.3", "BDB-9287.1", "BDB-9287.3",
                                                    "BDB-9342.1", "BDB-9342.2", "BDB-9425.2", "BDB-9427.1",
                                                    "BDB-9443.1", "BDB-9746.1", "BDB-9746.2", "BDB-9746.3",
                                                    "BDB-9766.1", "BDB-9766.2", "BDB-9766.3", "BDB-9767.3",
                                                    "BDB-9776.1", "BDB-9776.2", "BDB-9776.3", "BDB-9874.1"])
        for read, why in reads.rejected().items():
            self.assertIn(read, kept)
            self.assertTrue(why.strip(), read)

    def test_each_prompt_is_the_template_rendered_with_its_own_fields(self):
        ledger = {}
        for item in json.load(open(ROOT / "sources/bdb_aquifer/corrections.json", encoding="utf-8"))["corrections"]:
            ledger.setdefault(item["entry"], []).append(item)
        definitions = {entry["key"]: entry["senses"][0]["definition"]
                       for entry in json.load(open(reads.LEXICON, encoding="utf-8"))["entries"]} \
            if reads.LEXICON.exists() else {}
        model = json.load(open(reads.MODEL, encoding="utf-8"))["entries"] if reads.MODEL.exists() else []
        order = [entry["key"] for entry in model if entry["key"].startswith("BDB-")]
        headwords = {entry["key"]: entry.get("headword") for entry in model}
        for path, record in self.records:
            self.assertIn(record["promptFile"], reads.PROMPT_FILES, path.name)
            template = (reads.READS / record["promptFile"]).read_text(encoding="utf-8")
            text = record["promptText"]
            if definitions:                                                     # the cutoff, derived afresh
                shown = text.split("begins «", 1)[1].split("» and continues", 1)[0]
                now = reads.opening(definitions[record["entry"]])
                before = now                                                    # as it read before a later correction
                for item in ledger.get(record["entry"], []):
                    context = item["before"][-12:] + item["to"]                 # only where its own context is
                    if item["to"] and context in before:
                        before = before.replace(context, item["before"][-12:] + item["from"], 1)
                    elif not item["to"]:                                        # a deletion: both sides, the
                        for n in range(min(12, len(item["after"])), 0, -1):     # opening perhaps cut short in its after
                            sides = item["before"][-12:] + item["after"][:n]
                            if sides in before and (n == min(12, len(item["after"])) or before.endswith(sides)):
                                before = before.replace(sides, item["before"][-12:] + item["from"] + item["after"][:n], 1)
                                break
                self.assertIn(shown, (now, before), path.name)
            pattern = re.escape(template)                                       # the fixed text, always
            for name in ("key", "page"):
                pattern = pattern.replace(re.escape("{" + name + "}"), re.escape(str(record["entry" if name == "key" else name])))
            pattern = re.sub(re.escape(re.escape("{")) + r"\w+" + re.escape(re.escape("}")), "(.*?)", pattern)
            self.assertRegex(text, "^" + pattern + "$", path.name)
            if not definitions:
                continue
            fields = {"key": record["entry"], "page": record["page"], "opening": shown,
                      "headword": headwords[record["entry"]],
                      "previous": headwords[order[order.index(record["entry"]) - 1]],
                      "next": headwords[order[order.index(record["entry"]) + 1]]}
            rendered = template
            for name, value in fields.items():
                rendered = rendered.replace("{" + name + "}", str(value))
            self.assertEqual(text, rendered, path.name)

    def test_every_read_is_a_closed_record_of_its_prompt_entry_and_page(self):
        self.assertTrue(self.records)
        for path, record in self.records:
            self.assertEqual(set(record), reads.RECORD_FIELDS, path.name)
            self.assertEqual(path.name, record["read"] + ".json")
            self.assertRegex(record["read"], r"^BDB-\d+\.\d+$")
            self.assertTrue(record["read"].startswith(record["entry"] + "."), path.name)
            self.assertEqual(record["prompt"], hashlib.sha256(record["promptText"].encode("utf-8")).hexdigest(), path.name)
            self.assertTrue((reads.READS / record["promptFile"]).exists(), path.name)
            self.assertRegex(record["image"], r"^[0-9a-f]{64}$")
            self.assertEqual(record["leaf"], record["page"] + reads.LEAF_OFFSET)
            self.assertIsNone(reads.answer_problem(record["result"], record["entry"], record["page"], record["promptFile"]),
                              path.name)
            if self.pages is not None:
                override = reads.page_overrides().get(record["entry"], {})
                expected = override["was"] if record["read"] in override.get("readsOnOldPage", []) \
                    else self.pages[record["entry"]][1]
                self.assertEqual(record["page"], expected, path.name)               # the head's page

    def test_a_page_override_rests_on_a_kept_read_that_did_not_find_the_head(self):
        kept = {record["read"]: record for _, record in self.records}
        self.assertEqual(sorted(reads.page_overrides()), ["BDB-1159", "BDB-4087", "BDB-5312", "BDB-7974"])
        for key, override in reads.page_overrides().items():
            evidence = kept[override["evidence"]]
            self.assertEqual((evidence["entry"], evidence["page"], evidence["result"]["found"]),
                             (key, override["was"], False), key)
            self.assertNotEqual(override["page"], override["was"], key)
            found = kept[override["found"]]                                     # a read found it there
            self.assertEqual((found["entry"], found["page"], found["result"]["found"], found["result"]["confidence"]),
                             (key, override["page"], True, "high"), key)
            self.assertNotIn(override["found"], reads.rejected())
            if self.pages is not None:
                self.assertEqual(self.pages[key][1], override["page"], key)

    def test_no_read_keeps_a_path_of_the_machine(self):
        for path, _ in self.records:
            self.assertFalse(reads.names_a_path(path.read_text(encoding="utf-8")), path.name)

    def test_the_ledger_s_print_read_items_rest_on_kept_reads_that_support_them(self):
        """Every ledger item made from a head read cites a kept read of its
        entry, on its page and column, that found the head with high
        confidence and shows the item's text (bold where the item is)."""
        ledger = json.load(open(ROOT / "sources/bdb_aquifer/corrections.json", encoding="utf-8"))["corrections"]
        kept = {record["read"]: record for _, record in self.records}
        cited = [item for item in ledger if re.match(r"BDB-\d+\.\d+$", item.get("readId", ""))]
        self.assertEqual(len(cited), 221)
        # the rest cite the 2026-12-05 outline-era reads, kept outside the repository until their prompts are checked
        self.assertEqual(len(ledger) - len(cited), 211)
        import bdb_aquifer_outline as outline
        model = {entry["key"]: entry for entry in json.load(open(reads.MODEL, encoding="utf-8"))["entries"]} \
            if reads.MODEL.exists() else {}
        squeeze = lambda text: re.sub(r"\s+", "", text.replace("**", ""))   # noqa: E731
        for item in cited:
            record = kept.get(item["readId"])
            self.assertIsNotNone(record, item["readId"])
            result = record["result"]
            self.assertEqual((record["entry"], result["found"], result["confidence"], result["page"], result["column"]),
                             (item["entry"], True, "high", item["page"], item["column"]), item["readId"])
            if reads.MODEL.exists():                                            # a read of its entry, for sure
                status = self.identities()[0][item["readId"]]
                self.assertTrue(item["readId"] in self.usable() if item["readId"] not in CROSS_REFERENCE_READS
                                else status != "own", item["readId"])
            self.assertTrue(item["readId"] not in reads.rejected() or item["readId"] in CROSS_REFERENCE_READS, item["readId"])
            self.assertEqual(item["printShows"], result["opening"][:120], item["readId"])
            self.assertIn(squeeze(item["to"]), squeeze(result["opening"]), item["readId"])
            # at its place: the item's Latin context, corrected, is in the print's opening
            latin = lambda text: re.sub(r"[^A-Za-z.\[\]&]", "", text.replace("**", "")).lower()   # noqa: E731

            # …and with its numbers (sense numbers, "1." against "2."): raised and lowered digits as plain ones
            numbered = lambda text: re.sub(r"[^a-z0-9.\[\]&]", "", unicodedata.normalize(   # noqa: E731
                "NFKD", text.replace("**", "")).lower())
            if model:                                                           # never before the mark's first letter
                text = outline.entry_text(model[item["entry"]])
                at = text.find(item["before"] + item["from"] + item["after"]) + len(item["before"])
                numeral = re.fullmatch(r"[†\s]*", text[:at]) and re.fullmatch(r"\s*(?:I{1,3}|IV|VI{0,3}|V|\d)\.\s*", item["to"])
                self.assertTrue(numeral or at >= re.search(r"[A-Za-z]", text).start(), item["readId"])   # or the homograph's
            following, ended = re.match(r"[A-Za-z.\s]*", item["after"]).group()[:4], False   # " 1." keeps no stray "."
            if model:                                                           # within the head the read covers
                self.assertLess(at, 160, item["readId"])
                # what follows the edit in the corrected text, not the item's own anchor: three Latin letters of it
                run = latin(re.match(r"[A-Za-z.\s]*", text[at + len(item["from"]):]).group())
                following = run[:4]
                ended = len(run) <= 4 and not re.match(r"[A-Za-z.\s]*[A-Za-z]", text[at + len(item["from"]):])
            if item["readId"] in CROSS_REFERENCE_READS:                         # the cross-reference's own read, its one item
                self.assertEqual((item["from"], item["to"], item["before"][-len(CROSS_REFERENCE_READS[item["readId"]][2]):]),
                                 CROSS_REFERENCE_READS[item["readId"]], item["readId"])
                self.assertRegex(latin(result["opening"]), r"^[\[\]]*" + re.escape(latin(item["to"] + following)) + "(?![a-z])",
                                 item["readId"])
                continue
            self.assertNotIn(item["readId"], reads.rejected())
            tail = re.split(r"[\u0590-\u05ff]+", item["before"])[-1].lstrip("]) ,")   # after the headword
            needle = re.escape(numbered(tail[-30:] + item["to"]) + latin(following))
            if not tail.strip():                                                # right after the headword: at the start
                needle = r"^[\[\]]*(?:[ivx]+\.)?[\[\]]*" + needle
            if not needle:                                                      # a numeral the print lacks, dropped
                self.assertNotRegex(numbered(result["opening"]), r"^[\[\]]*[ivx]+\.", item["readId"])
                continue
            self.assertRegex(numbered(result["opening"]), needle, item["readId"])
            if item["to"]:                                                      # "march ing" is not "marching"
                self.assertRegex(re.sub(r"\*+", "", result["opening"]), spaced(item["to"]), item["readId"])
            if ended:                                                           # whole: "march" is not in "marching"
                self.assertRegex(squeeze(result["opening"]), re.escape(squeeze(item["to"])) + "(?![A-Za-z])", item["readId"])
            if item.get("bold") and item["readId"] not in TYPOGRAPHY_ALLOWED:
                bold = "".join(re.findall(r"\*\*(.*?)\*\*", result["opening"]))
                self.assertIn(squeeze(item["to"]), squeeze(bold), item["readId"])


if __name__ == "__main__":
    unittest.main()
