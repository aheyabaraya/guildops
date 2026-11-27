"""Workbook tab classification. Calls ax-agent/classify_any.py."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHEET_MERGE = ROOT / "wiki" / "sources" / "docs" / "SHEET_MERGE.md"

UNKNOWN = [
    "synthetic-orphan-alpha",
    "synthetic-orphan-bravo",
    "synthetic-orphan-charlie",
    "synthetic-orphan-delta",
    "synthetic-orphan-echo",
    "synthetic-orphan-foxtrot",
    "synthetic-orphan-golf",
    "synthetic-orphan-hotel",
    "synthetic-orphan-india",
    "synthetic-orphan-juliet",
]


def _run(*names: str) -> list:
    result = subprocess.run(
        [sys.executable, "ax-agent/classify_any.py", *names],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


def _area_from_merge(note: str) -> str:
    text = note.strip()
    if text.startswith("메모") or "메모 또는" in text:
        return "memo"
    if "중앙" in text:
        return "bank"
    if "명단" in text or "자기 현황" in text or "이번 주" in text:
        return "guild"
    if "메모" in text:
        return "memo"
    raise AssertionError(text)


def _area_from_cluster(cluster: str) -> str:
    name = cluster.strip()
    if name == "중앙":
        return "bank"
    if name == "메모":
        return "memo"
    if name in {"자기 현황", "전투력", "명단 보조"}:
        return "guild"
    raise AssertionError(cluster)


def sheet_merge_expected() -> list[tuple[str, str]]:
    text = SHEET_MERGE.read_text(encoding="utf-8")
    rows: list[tuple[str, str]] = []
    mode = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            mode = ""
            continue
        cells = [part.strip() for part in line.strip("|").split("|")]
        if cells[:2] == ["원본 시트", "병합"]:
            mode = "merge"
            continue
        if cells[:3] == ["묶음", "붙는 곳", "시트"]:
            mode = "cluster"
            continue
        if not cells or cells[0].startswith("---"):
            continue
        if mode == "merge" and len(cells) >= 2:
            rows.append((cells[0].strip("`"), _area_from_merge(cells[1])))
        elif mode == "cluster" and len(cells) >= 3:
            area = _area_from_cluster(cells[0])
            for name in cells[2].split(","):
                item = name.strip().strip("`").strip()
                if item:
                    rows.append((item, area))
    return rows


class ClassifyAnyTest(unittest.TestCase):
    def test_output_stays_proposed_and_never_silent_source(self):
        payload = _run("없는 탭", "클래스별 전투력")
        self.assertEqual(payload[0]["area"], "unplaced")
        self.assertIsNone(payload[0]["rule_index"])
        self.assertEqual(payload[0]["status"], "proposed")
        self.assertEqual(payload[0]["amount_effect"], "none")
        self.assertNotEqual(payload[0]["area"], "source")
        self.assertEqual(payload[1]["area"], "guild")
        blob = json.dumps(payload)
        self.assertNotIn("approved", blob)
        self.assertNotIn("posted", blob)

    def test_first_matching_rule_keeps_untraded_on_guild(self):
        payload = _run("미거래 아이템 목록의 최신 1월18")
        self.assertEqual(payload[0]["area"], "guild")
        self.assertEqual(payload[0]["rule_index"], 0)

    def test_sheet_merge_names_match_document_areas(self):
        expected = sheet_merge_expected()
        self.assertGreater(len(expected), 40)
        names = [name for name, _area in expected]
        payload = _run(*names)
        for row, (name, area) in zip(payload, expected):
            self.assertEqual(row["tab"], name)
            self.assertEqual(row["area"], area, name)
            self.assertEqual(row["status"], "proposed")
            self.assertEqual(row["amount_effect"], "none")

    def test_unknown_synthetic_names_stay_unplaced(self):
        payload = _run(*UNKNOWN)
        self.assertEqual(len(payload), 10)
        for row in payload:
            self.assertEqual(row["area"], "unplaced")
            self.assertIsNone(row["rule_index"])
