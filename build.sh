#!/bin/sh
# Build the lexicon from the pinned sources: BibleAquifer's CC0 text, the corrections ledger, the reads of the
# 1906 print and their verdicts. Needs Python 3.11+ and, for versifying references, a checkout of
# https://github.com/mattsbennett/lamp-bible-core beside this one (its lamp-module tool is built once, at
# LAMP_CORE_COMMIT if set, else that checkout's HEAD). Outputs go to outputs/bdb_aquifer/.
set -e
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 scripts/fetch_bdb_aquifer_sources.py          # BibleAquifer's text and jcuenod's page index, by hash
python3 scripts/bdb_aquifer_source.py                 # the source model: one record per printed entry
python3 scripts/bdb_aquifer_lexicon.py || true        # the flat lexicon the verdicts are judged on (stops if they're stale)
python3 scripts/bdb_aquifer_gloss.py                  # the head-gloss verdicts, from the reads of the print
python3 scripts/bdb_aquifer_lexicon.py                # the flat lexicon with its glosses
python3 scripts/bdb_aquifer_nested.py                 # the nested lexicon (lexicon 3.0)
python3 scripts/bdb_aquifer_strongs.py                # Strong's numbers to entries (Open Scriptures' index)
python3 scripts/bdb_aquifer_crosswalk.py              # each entry's page and column, Open Scriptures id, Strong's
