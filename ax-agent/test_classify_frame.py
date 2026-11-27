"""Sheet classification. Calls the shipped ax-agent/classify_frame.py entry."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(*args: str) -> dict:
    result = subprocess.run(
        [sys.executable, "ax-agent/classify_frame.py", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


class ClassifyFrameTest(unittest.TestCase):
    def test_empty_sheet_list_is_the_same_frame(self):
        payload = _run("--empty")
        self.assertEqual(payload["status"], "proposed")
        self.assertEqual(payload["amount_effect"], "none")
        self.assertTrue(payload["empty_frame"])
        self.assertEqual(payload["first_screen"], ["week", "bank"])
        self.assertEqual(payload["sheet_reader"], "secondary")
        self.assertEqual(payload["unplaced"], [])
        self.assertNotIn("approved", json.dumps(payload))
        self.assertNotIn("posted", json.dumps(payload))

    def test_known_names_land_in_the_frame(self):
        zeus = _run("--game", "zeus", "--sheets", "7주차 정산내역,클래스별 전투력,없는 시트")
        lords = _run("--game", "lordsnine", "--sheets", "보스탈것 현황")
        hit = _run("--game", "hit2", "--sheets", "길드창고")
        checks = zeus["slots"]["central"]
        self.assertEqual(checks[0]["role"], "check")
        self.assertEqual(checks[0]["destination"], "bank")
        self.assertEqual(zeus["slots"]["combat_power"][0]["role"], "already")
        self.assertEqual(zeus["unplaced"], ["없는 시트"])
        self.assertEqual(lords["slots"]["memo"][0]["destination"], "review")
        self.assertEqual(hit["slots"]["central"][0]["sheet"], "길드창고")
        self.assertEqual(zeus["amount_effect"], "none")
        self.assertFalse(zeus["empty_frame"])

    def test_name_contains_places_work_sheet(self):
        payload = _run("--game", "zeus", "--sheets", "합성 작업시트")
        memo = payload["slots"]["memo"]
        self.assertTrue(memo)
        self.assertEqual(memo[0]["destination"], "review")
        self.assertEqual(memo[0]["sheet"], "합성 작업시트")
        self.assertEqual(payload["amount_effect"], "none")
        self.assertEqual(payload["status"], "proposed")
