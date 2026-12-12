# Brown-Driver-Briggs, checked against the 1906 print

Brown, Driver and Briggs, *A Hebrew and English Lexicon of the Old Testament*
(Oxford, 1906), is in the public domain, and BibleAquifer publishes a CC0
digitisation of its text. This repository builds a lexicon from that text,
checked against the scanned print, and keeps every piece of evidence the
checking rests on:

1. **The text, corrected.** A ledger of 432 places where the digitised text
   differs from the print (homograph numerals, part-of-speech marks, typos),
   each resting on a read of the scan that shows the printed form.
2. **A verified head gloss for each entry**: the English words the print sets
   in bold right after the entry's part-of-speech mark (*n.m.*, *vb.*, *adj.*
   …), each read from the scanned page by two independent readers and checked
   by a third witness.
3. **Each entry's part of speech**, from the printed mark, and **a nested
   outline of its senses** where the outline could be verified (2,910
   entries).
4. **A crosswalk** from each entry to the names others use for it: the
   printed page and column ("BDB 788a"), the Open Scriptures Hebrew Lexicon's
   entry id, BibleAquifer's article id, and its Strong's numbers.

Every result can be checked against the scan: each read records the printed
page and column it found, and the scans are on archive.org
([hebrewenglishlex00browuoft](https://archive.org/details/hebrewenglishlex00browuoft);
leaf = page + 23).

## Building it

```
git clone https://github.com/mattsbennett/lamp-bible-core     # beside this repository
./build.sh
```

`build.sh` fetches BibleAquifer's text by hash, applies the ledger, judges the
reads, and writes `outputs/bdb_aquifer/`:

| File | What it is |
|---|---|
| `bdb_lexicon_nested.json` | The lexicon: every entry's corrected text, part of speech, head gloss and (where verified) nested senses, in the [Lamp lexicon format](https://github.com/mattsbennett/lamp-bible-core/tree/main/Schemas) |
| `bdb_lexicon.json` | The same entries, unnested |
| `strongs_hebrew_to_bdb_mapping.json` | Strong's Hebrew numbers to entries |
| `bdb_crosswalk.json` | Each entry's page and column, Open Scriptures id, Aquifer article id and Strong's numbers |

Core's `lamp-module` tool is built once (about two minutes) to versify the
entries' Scripture references; set `LAMP_CORE_COMMIT` to build it at a
particular commit. The tests run with
`python3 -m unittest discover -s tests`.

## Entry numbers

Each entry's key, `BDB-1234`, is BibleAquifer's numbering: each of its article
ids (`BDB01234`) is the number of the article's first entry, and the entries
after it number on from there. The print itself numbers nothing; to cite the
print, use the crosswalk's page and column.

## What's here

| Path | What it is |
|---|---|
| `sources/bdb_aquifer/corrections.json` | The ledger: each item's digitised text, the printed form, its class, and the read (page, column, what the print shows) it rests on |
| `sources/bdb_aquifer/confirmed_heads.json` | One record per head: `confirmed` (with its gloss), `none` (the print has no head gloss), or `held` (not settled, with the reason), and what each read gave |
| `sources/bdb_aquifer/head_reads/BDB-*.json` | Every read (13,606): the prompt it was given, the reader, the page image's hash, and its transcription of the entry's opening with each word's weight |
| `sources/bdb_aquifer/head_reads/rejected.json` | Reads not used (174), each with the reason: it read a neighbouring entry, or its identity could not be settled |
| `sources/bdb_aquifer/head_reads/scan_checks.json` | The maintainer's own checks of the print (331), for heads the readers or the witnesses disputed |
| `sources/bdb_aquifer/head_reads/pages.json` | Corrections to where an entry begins in the print |
| `sources/bdb_aquifer/head_reads/prompt_v*.md` | The reading prompts |
| `sources/bdb_aquifer/supplements.json`, `confirmed_outlines.json` | Printed text the digitisation lost, and the readers' confirmations of sense outlines |
| `sources/bdb_aquifer/manifest.json` | The pinned upstream sources, by hash |
| `sources/openscriptures/` | The Open Scriptures Hebrew Lexicon (CC BY 4.0): the third witness, and the Strong's index |
| `scripts/`, `tests/` | The reader harness, the gate that turns reads into verdicts, the converter, and their tests |

## Results

Of the 5,842 entries with a part of speech (proper names are not read):

| | Heads |
|---|---|
| Confirmed gloss | 4,880 |
| No head gloss in the print | 776 |
| Held (not settled) | 154 |
| Unread (no read could be tied to the entry) | 32 |

## How a gloss is confirmed

- **Blind reads.** Each read sees one scanned page and a prompt naming the
  entry and the start of its digitised text, in a folder holding nothing
  else. It transcribes the entry's opening, gives each word's weight, and
  states the bold stretches. Readers: OpenAI's GPT-6.2 Sol, GPT-6.1 Terra and
  GPT-6.3 Astra (Codex), and for two of the twelve shards Anthropic's Claude
  Sonnet 5.5 beside Terra.
- **Identity.** A read counts only if the text it transcribed beyond what it
  was shown matches its own entry, clearly better than any neighbour's.
  Near-twin headwords catch readers out; those reads are rejected and listed.
- **Agreement.** Two reads must state the same gloss, their stated stretches
  must match the weights they gave, and the punctuation at its edges must
  agree. A tie is broken by further reads.
- **A third witness.** Open Scriptures' BDB markup (its `<def>` at the head),
  or the maintainer's check of the print. A gloss the witness disputes is
  held until checked.
- **What counts as the gloss.** The bold right after the mark, past a
  citation or gender note, or past an etymology's parenthesis when no bold
  comes before it. Interrupted bold joins across up to two light words
  ("smear or plaster (over), stick, glue"). A numbered head is the whole
  list, each sense's gloss bold or italic ("1. heaviness, weight; 2. mass,
  abundance; 3. vehemence"), and sense 1 alone is given without its number.
  A hedge ("prob.", "perh.") and the print's own queries are kept. A stem
  before the gloss is kept only where it is the verb's only stem. "id." (the
  gloss of the entry before) is never a head's gloss.

The full rules, and the tests that hold them, are in `scripts/` and `tests/`.

## Known gaps

- **Held heads** (154): mostly the reads disagreeing even after four reads.
- **Unread heads** (32): entries too short, or too like a neighbour, to tie
  a read to.
- **Only the head gloss is verified.** Glosses inside the senses are as the
  digitised text has them.
- **Heads whose gloss belongs to a stem**: "Hiph. ban, devote" for a verb
  with several stems has no head gloss here; the gloss is the stem's.
- **Columns**: the crosswalk has a printed column for the 6,091 entries the
  reads found; the rest have their page only.

## Sources and licences

- **Text**: BibleAquifer, BDBHebrewLexicon and BDBAramaicLexicon (CC0),
  pinned to tag v2026-11-20.
- **Third witness and Strong's index**: the Open Scriptures Hebrew Lexicon
  (CC BY 4.0). Where this repository quotes its wording (in check notes and
  disputes), that wording is theirs; `NOTICE.md` credits it.
- **Printed pages**: jcuenod/BDB's page index, read only for each entry's
  number and first page, never for text.
- **Scans**: archive.org, from a public-domain copy of the 1906 print.
- **This repository's own work**: the data and documents CC0 1.0, the code
  0BSD (`LICENSE.md`).

The print checks were made by Matthew Bennett. Where a check note or a code comment cites "the owner" or
"owner" and a date, it records the maintainer's ruling on how the print is to be read.

## Errata in other editions

- **BibleAquifer**: every ledger item is a correction to its digitised text,
  with the evidence.
- **Open Scriptures**: typos and markup slips the reads exposed
  ("utternace", "prefume", "more then", "threshhold", a broken "thorn(s"),
  and heads whose `<def>` extent the print doesn't bear out.
