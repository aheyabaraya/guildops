"""First-screen frame. Calls convert and frame_view. Names here are synthetic."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from io import StringIO
from contextlib import redirect_stdout
from pathlib import Path

from product.service.convert_local import convert_workbook
from product.service.frame_view import build_frame, main
from product.service.test_local_service import _xlsx_book

NICK = "synthetic-frame-nick"
CHECK = "synthetic-frame-check"
MEMO = "synthetic-frame-memo"


class FrameViewTest(unittest.TestCase):
    def test_missing_guild_stays_empty(self):
        payload = build_frame("g-nope")
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["empty_frame"])
        self.assertEqual(payload["self_status"], [])
        self.assertIsNone(payload["posted_share"])

    def test_classified_rows_stay_off_the_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "제우스 낭만연합 시트.xlsx"
            db = root / "convert.sqlite"
            _xlsx_book(
                path,
                {
                    "은행 총괄현황판": {"B6": NICK, "C6": "10"},
                    "7주차 정산내역": {"B2": CHECK, "C2": "999"},
                    "합성 작업시트": {"A2": MEMO},
                },
            )
            converted = convert_workbook(str(path), db)
            payload = build_frame("g-zeus", db)
            conn = sqlite3.connect(db)
            ledger = conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
            conn.close()
        self.assertEqual(converted["ledger_delta"], 0)
        self.assertEqual(converted["characters_delta"], 0)
        self.assertFalse(payload["empty_frame"])
        self.assertEqual(payload["amount_effect"], "none")
        self.assertEqual(payload["sheet_reader"], "secondary")
        self.assertIn(NICK, [row["label"] for row in payload["bank"]])
        self.assertIn(CHECK, [row["label"] for row in payload["checks"]])
        self.assertEqual(
            next(row["amount"] for row in payload["checks"] if row["label"] == CHECK),
            999,
        )
        self.assertNotIn(CHECK, [row["label"] for row in payload["self_status"]])
        self.assertIn(MEMO, [row["label"] for row in payload["memo"]])
        self.assertNotIn("sale_minor", payload)
        self.assertNotIn("draft", payload)
        self.assertGreater(ledger, 0)

    def test_cli_prints_one_object(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = root / "convert.sqlite"
            previous = os.environ.get("GUILDOPS_CONVERT_DB")
            os.environ["GUILDOPS_CONVERT_DB"] = str(db)
            buffer = StringIO()
            try:
                with redirect_stdout(buffer):
                    code = main(["g-lords"])
            finally:
                if previous is None:
                    os.environ.pop("GUILDOPS_CONVERT_DB", None)
                else:
                    os.environ["GUILDOPS_CONVERT_DB"] = previous
        payload = json.loads(buffer.getvalue().strip())
        self.assertEqual(code, 0)
        self.assertTrue(payload["empty_frame"])
        self.assertIn("내판 순번이라는 시트 이름이 없어요.", payload["gaps"])
        result = subprocess.run(
            [sys.executable, "-m", "product.service.frame_view", "g-hit"],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "GUILDOPS_CONVERT_DB": str(db)},
        )
        hit = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(result.returncode, 0)
        self.assertIn("전투력 열이 없어요. 아직 연결 전이에요.", hit["gaps"])
        self.assertIn("지원이라는 시트 이름이 없어요.", hit["gaps"])
