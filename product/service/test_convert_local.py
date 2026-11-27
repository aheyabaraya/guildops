"""Local workbook convert. The shipped entry prints counts and not labels."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from io import StringIO
from contextlib import redirect_stdout
from pathlib import Path

from product.service.convert_local import convert_workbook, main
from product.service.test_local_service import _xlsx_book

NICK = "synthetic-convert-nick"
ZEUS_NAME = "제우스 낭만연합 시트.xlsx"


class ConvertLocalTest(unittest.TestCase):
    def test_missing_file_stays_closed(self):
        result = convert_workbook("/tmp/guildops-no-such-workbook.xlsx")
        self.assertEqual(result["reason"], "missing")
        self.assertEqual(result["records"], 0)
        self.assertNotIn("guildops-no-such-workbook", json.dumps(result))

    def test_unknown_workbook_name_is_not_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "other.xlsx"
            _xlsx_book(path, {"은행 총괄현황판": {"B6": NICK, "C6": "10"}})
            result = convert_workbook(str(path))
        self.assertEqual(result["reason"], "unknown")
        self.assertEqual(result["records"], 0)
        self.assertNotIn(NICK, json.dumps(result))

    def test_matching_file_replaces_rows_and_does_not_post(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / ZEUS_NAME
            db = root / "convert.sqlite"
            _xlsx_book(
                path,
                {
                    "은행 총괄현황판": {"B6": NICK, "C6": "10"},
                    "정산내역": {"A1": "derived"},
                },
            )
            first = convert_workbook(str(path), db)
            second = convert_workbook(str(path), db)
            conn = sqlite3.connect(db)
            stored = conn.execute(
                "SELECT COUNT(*) FROM sheet_records WHERE label = ?",
                (NICK,),
            ).fetchone()[0]
            conn.close()
        self.assertEqual(first["reason"], "loaded")
        self.assertGreaterEqual(first["loaded"], 1)
        self.assertGreaterEqual(first["records"], 1)
        self.assertEqual(first["ledger_delta"], 0)
        self.assertEqual(first["characters_delta"], 0)
        self.assertEqual(second["records"], first["records"])
        self.assertEqual(stored, 1)
        self.assertNotIn(NICK, json.dumps(first))
        self.assertNotIn(str(path), json.dumps(first))

    def test_cli_stdout_is_counts_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / ZEUS_NAME
            db = root / "convert.sqlite"
            _xlsx_book(path, {"은행 총괄현황판": {"B6": NICK, "C6": "10"}})
            previous = os.environ.get("GUILDOPS_CONVERT_DB")
            os.environ["GUILDOPS_CONVERT_DB"] = str(db)
            buffer = StringIO()
            try:
                with redirect_stdout(buffer):
                    code = main([str(path)])
            finally:
                if previous is None:
                    os.environ.pop("GUILDOPS_CONVERT_DB", None)
                else:
                    os.environ["GUILDOPS_CONVERT_DB"] = previous
            text = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertNotIn(NICK, text)
        self.assertNotIn(str(path), text)
        parsed = json.loads(text)
        self.assertEqual(parsed["reason"], "loaded")
        self.assertEqual(parsed["ledger_delta"], 0)
        self.assertEqual(parsed["characters_delta"], 0)


if __name__ == "__main__":
    unittest.main()
