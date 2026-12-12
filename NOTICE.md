# Notices

## BibleAquifer (CC0 1.0)

The lexicon's text is BibleAquifer's digitisation of Brown, Driver and Briggs, *A Hebrew and
English Lexicon of the Old Testament* (Oxford, 1906), from
<https://github.com/BibleAquifer/BDBHebrewLexicon> and
<https://github.com/BibleAquifer/BDBAramaicLexicon>, tag `v2026-11-20`, dedicated to the public
domain under CC0 1.0. `scripts/fetch_bdb_aquifer_sources.py` downloads it by hash; it is not
reproduced here. Its entry numbers are BibleAquifer's own: each article's id is the number of its
first entry.

## Open Scriptures Hebrew Bible project (CC BY 4.0)

`sources/openscriptures/` holds BrownDriverBriggs.xml, HebrewStrong.xml and LexicalIndex.xml from the
Open Scriptures Hebrew Bible project's Hebrew Lexicon, <https://github.com/openscriptures/HebrewLexicon>,
at upstream commit `21c9add13bc7` (2 September 2019), under the
[Creative Commons Attribution 4.0 International licence](https://creativecommons.org/licenses/by/4.0/).

**What was changed.** Nothing in those files. The build reads BrownDriverBriggs.xml's head
definitions as a third witness to each head gloss, so its wording appears here only where a check
note quotes it. The Strong's-to-BDB mapping carries LexicalIndex.xml's pairs to this edition's
entries, matching each by printed page and headword. The Open Scriptures project has not reviewed
or endorsed this work.

## jcuenod/BDB

The fetch script also downloads `data/raw.html` from <https://github.com/jcuenod/BDB>, which states
no licence. The build reads only each entry's number and the printed page it starts on (facts of the
1906 print, and BibleAquifer's numbering), never its text. Nothing from it is reproduced here.

## The 1906 print

The scans the reads were made from are on archive.org,
<https://archive.org/details/hebrewenglishlex00browuoft> (leaf = page + 23), from a public-domain
copy of the 1906 print. They are not reproduced here; each read records the SHA-256 of the page image
it was shown.
