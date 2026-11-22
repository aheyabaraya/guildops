"""Synthetic sheets. These names and amounts are not guild records."""

from __future__ import annotations

import json

ZEUS_SHAPE_SHEET = "synthetic-weight-policy"
LORDSNINE_MATRIX_SHEET = "synthetic-participation-matrix"
LORDSNINE_POINTS_SHEET = "synthetic-point-rows"
HIT2_TRADES_SHEET = "synthetic-trade-rows"

ZEUS_CELLS = {
    "A7": "전투력 60% + 보스 참여도 40%",
    "E4": "0.5",
    "H4": "0.5",
    "C1": "2026-11-20",
    "C2": "synthetic-sample-boss",
    "A10": "synthetic-alpha",
    "B10": "present",
    "A11": "synthetic-bravo",
    "B11": "present",
    "A12": "synthetic-charlie",
    "B12": "present",
}

LORDSNINE_MATRIX = {
    "B1": "2026-11-20",
    "B2": "19:00",
    "B3": "synthetic-boss-north",
    "C3": "synthetic-boss-south",
    "A6": "synthetic-alpha",
    "B6": "TRUE",
    "C6": "FALSE",
    "A7": "synthetic-bravo",
    "B7": "TRUE",
    "C7": "TRUE",
}

LORDSNINE_POINTS = {
    "A2": "synthetic-line-a",
    "B2": "40",
    "A3": "synthetic-line-b",
    "B3": "50",
    "C2": "100",
}

HIT2_TRADES = {
    "B2": "synthetic-sample-item",
    "E2": "10",
    "F2": "11",
    "G2": "F2=E2*1.6*0.7",
}

SHAPES = (
    ("zeus", ZEUS_SHAPE_SHEET, ZEUS_CELLS),
    ("lordsnine", LORDSNINE_MATRIX_SHEET, LORDSNINE_MATRIX),
    ("lordsnine", LORDSNINE_POINTS_SHEET, LORDSNINE_POINTS),
    ("hit2", HIT2_TRADES_SHEET, HIT2_TRADES),
)


def sheet_bytes(cells: dict) -> bytes:
    return json.dumps(cells, ensure_ascii=False, sort_keys=True).encode("utf-8")
