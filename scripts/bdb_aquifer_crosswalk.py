#!/usr/bin/env python3
"""Write each BDB entry's other names (outputs/bdb_aquifer/bdb_crosswalk.json).

An entry's key (BDB-N) is BibleAquifer's numbering: its article ids are the
numbers of their first entries. The crosswalk adds what others cite an entry
by: the printed page and column ("BDB 788a", left column a, right b, the
column as the reads of the 1906 scan found it), BibleAquifer's article id,
the Open Scriptures Hebrew Lexicon's entry id (paired as the outline audit
pairs them), and the Strong's numbers that lead to it (the Strong's-to-BDB
mapping, and the numbers BibleAquifer's edition prints).

    python3 scripts/bdb_aquifer_crosswalk.py
"""
import collections
import glob
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bdb_aquifer_outline as outline  # noqa: E402
import bdb_aquifer_reads as reads  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "outputs/bdb_aquifer/bdb_crosswalk.json"
MAPPING = ROOT / "outputs/bdb_aquifer/strongs_hebrew_to_bdb_mapping.json"
COLUMNS = {"left": "a", "right": "b"}


def columns_read() -> Dict[str, str]:
    """BDB-N -> the column its kept, found reads agree on (none where they
    differ or no read found it)."""
    rejected = reads.rejected()
    seen: Dict[str, set] = collections.defaultdict(set)
    for path in glob.glob(str(reads.READS / "BDB-*.json")):
        record = json.load(open(path, encoding="utf-8"))
        result = record["result"]
        if record["read"] in rejected or not result.get("found") or result.get("column") not in COLUMNS:
            continue
        seen[record["entry"]].add(result["column"])
    return {key: next(iter(columns)) for key, columns in seen.items() if len(columns) == 1}


def strongs_numbers(entries: List[dict]) -> Dict[str, List[str]]:
    """BDB-N -> the Strong's numbers that lead to it, in number order."""
    found: Dict[str, set] = collections.defaultdict(set)
    if MAPPING.exists():
        for number, keys in json.load(open(MAPPING, encoding="utf-8"))["mappings"].items():
            for key in keys:
                found[key].add(number)
    for entry in entries:
        for number in entry.get("strongs") or []:
            found[entry["key"]].add(number if str(number).startswith("H") else f"H{number}")
    order = lambda number: (int("".join(c for c in number if c.isdigit()) or 0), number)   # noqa: E731
    return {key: sorted(numbers, key=order) for key, numbers in found.items()}


def crosswalk(model: dict, columns: Dict[str, str], paired: Optional[Dict[str, object]],
              strongs: Dict[str, List[str]]) -> List[dict]:
    """One row per entry, in the model's order."""
    pages = reads.pages_for(model["entries"])           # the first page, as the overrides correct it
    rows = []
    for entry in model["entries"]:
        key = entry["key"]
        page = str(pages[key][1])
        column = columns.get(key)
        element = (paired or {}).get(key)
        rows.append({"key": key, "headword": entry.get("headword"), "language": entry["language"],
                     "page": page, "column": column,
                     "citation": f"BDB {page}{COLUMNS[column]}" if column else f"BDB {page}",
                     "aquiferArticle": entry["article"],
                     "openScriptures": element.get("id") if element is not None else None,
                     "strongs": strongs.get(key, [])})
    return rows


def main() -> int:
    model = json.load(open(reads.MODEL, encoding="utf-8"))
    rows = crosswalk(model, columns_read(), outline.open_scriptures_entries(model), strongs_numbers(model["entries"]))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document = {"description": __doc__.split("\n\n")[0] + " " + __doc__.split("\n\n")[1].replace("\n", " "),
                "entries": rows}
    OUTPUT.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counted = collections.Counter("column" if row["column"] else "page only" for row in rows)
    print(f"Wrote {OUTPUT}: {len(rows)} entries ({dict(counted)}; "
          f"{sum(1 for row in rows if row['openScriptures'])} with an Open Scriptures id, "
          f"{sum(1 for row in rows if row['strongs'])} with a Strong's number)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
