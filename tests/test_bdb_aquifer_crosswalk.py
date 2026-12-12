"""Tests for scripts/bdb_aquifer_crosswalk.py: each BDB entry's other names."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bdb_aquifer_crosswalk as crosswalk  # noqa: E402


class Element(dict):
    """An Open Scriptures <entry> as far as the crosswalk reads it: its id."""


MODEL = {"entries": [
    {"key": "BDB-7406", "headword": "עָרַג", "language": "hebrew", "page": "788", "article": "BDB07406", "strongs": [6165]},
    {"key": "BDB-7407", "headword": "עֲרוּגָה", "language": "hebrew", "page": "788", "article": "BDB07406", "strongs": []},
    {"key": "BDB-7408", "headword": "עֲרָד", "language": "hebrew", "page": "789", "article": "BDB07408"},
]}


class CrosswalkTests(unittest.TestCase):
    def rows(self, columns, paired, strongs):
        with mock.patch.object(crosswalk.reads, "page_overrides", return_value={"BDB-7408": {"page": 788}}):
            return {row["key"]: row for row in crosswalk.crosswalk(MODEL, columns, paired, strongs)}

    def test_the_print_s_citation_page_and_column(self):
        rows = self.rows({"BDB-7406": "left", "BDB-7407": "right"}, {}, {})
        self.assertEqual([rows[key]["citation"] for key in ("BDB-7406", "BDB-7407", "BDB-7408")],
                         ["BDB 788a", "BDB 788b", "BDB 788"])    # no column read: the page alone
        self.assertEqual(rows["BDB-7408"]["page"], "788")          # the page as the overrides correct it
        self.assertIsNone(rows["BDB-7408"]["column"])

    def test_aquifer_open_scriptures_and_strong_s(self):
        rows = self.rows({}, {"BDB-7406": Element(id="p.fh.aa")}, {"BDB-7406": ["H6165"]})
        self.assertEqual((rows["BDB-7406"]["aquiferArticle"], rows["BDB-7407"]["aquiferArticle"]), ("BDB07406", "BDB07406"))
        self.assertEqual((rows["BDB-7406"]["openScriptures"], rows["BDB-7407"]["openScriptures"]), ("p.fh.aa", None))
        self.assertEqual((rows["BDB-7406"]["strongs"], rows["BDB-7407"]["strongs"]), (["H6165"], []))
        self.assertIsNone(self.rows({}, None, {})["BDB-7406"]["openScriptures"])   # no Open Scriptures files

    def test_strong_s_numbers_from_the_mapping_and_the_edition_in_number_order(self):
        with mock.patch.object(crosswalk, "MAPPING", Path("/nonexistent")):
            self.assertEqual(crosswalk.strongs_numbers(MODEL["entries"]), {"BDB-7406": ["H6165"]})
        mapping = {"mappings": {"H6166": ["BDB-7406"], "H9": ["BDB-7406"], "H6165": ["BDB-7406", "BDB-7408"]}}
        with mock.patch.object(crosswalk, "MAPPING", Path("/x")), mock.patch.object(Path, "exists", return_value=True), \
                mock.patch("builtins.open", mock.mock_open(read_data=json.dumps(mapping))):
            found = crosswalk.strongs_numbers(MODEL["entries"])
        self.assertEqual(found["BDB-7406"], ["H9", "H6165", "H6166"])   # the edition's 6165 and the mapping's, once
        self.assertEqual(found["BDB-7408"], ["H6165"])

    def test_a_column_only_where_the_kept_reads_agree(self):
        records = {
            "a": {"read": "BDB-1.1", "entry": "BDB-1", "result": {"found": True, "column": "left"}},
            "b": {"read": "BDB-1.2", "entry": "BDB-1", "result": {"found": True, "column": "left"}},
            "c": {"read": "BDB-2.1", "entry": "BDB-2", "result": {"found": True, "column": "left"}},
            "d": {"read": "BDB-2.2", "entry": "BDB-2", "result": {"found": True, "column": "right"}},
            "e": {"read": "BDB-3.1", "entry": "BDB-3", "result": {"found": True, "column": "right"}},
            "f": {"read": "BDB-3.2", "entry": "BDB-3", "result": {"found": True, "column": "left"}},   # rejected
            "g": {"read": "BDB-4.1", "entry": "BDB-4", "result": {"found": False, "column": "left"}},
        }
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            for record in records.values():
                (Path(folder) / f"{record['read']}.json").write_text(json.dumps(record), encoding="utf-8")
            with mock.patch.object(crosswalk.reads, "READS", Path(folder)), \
                    mock.patch.object(crosswalk.reads, "rejected", return_value={"BDB-3.2": "read the next entry"}):
                self.assertEqual(crosswalk.columns_read(), {"BDB-1": "left", "BDB-3": "right"})


if __name__ == "__main__":
    unittest.main()
