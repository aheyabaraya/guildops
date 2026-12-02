"""B3 parity: the Python local path and the Postgres path show the same blocks for the same synthetic
folder. Loads the folder into the localhost database (028), then compares binding_view.build() with
binding_screen_read() for a member and a staff member. Needs GUILDOPS_V07_LIVE=1 and the local DSN.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from product.service import binding_view as bv
from product.service import binding_load as bl
from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
MEMBER_NAME = "synthetic-zeus-alpha"
# 003 seed characters of g-zeus: the SQL path reads them from the database, the local path is told.
KNOWN = ["synthetic-zeus-alpha", "synthetic-zeus-bravo", "synthetic-zeus-charlie"]
DIGEST = "c" * 64
FOLDER = "g-parity"
FACE = "g-zeus"


def _make_folder(root: Path) -> None:
    packet = root / FOLDER / "packets" / FOLDER
    packet.mkdir(parents=True, exist_ok=True)
    (packet / "CURRENT").write_text(DIGEST, encoding="utf-8")
    items = [
        {"id": "keep-roster", "type": "input_range", "decision": "keep", "tab": "T", "cells": "A1:B3", "slot": "guild.roster", "feature": None, "part": None},
        {"id": "combine-input", "type": "input_range", "decision": "combine", "tab": "T", "cells": "A2:A3", "slot": None, "feature": "attendance", "part": "input"},
        {"id": "combine-result", "type": "input_range", "decision": "combine", "tab": "T", "cells": "B2:B3", "slot": None, "feature": "attendance", "part": "result"},
        {"id": "pb", "type": "input_range", "decision": "keep", "tab": "P", "cells": "A1:B3", "slot": "bank.personal", "feature": None, "part": None},
        {"id": "provisional", "type": "input_range", "decision": "keep", "tab": "S", "cells": "A2:B3", "slot": "bank.settlements", "feature": None, "part": None},
        # 056: names only in the run's sheet_labels.json; a share column whose names sit beside it, and a 잠정 note
        {"id": "label-share", "type": "family", "decision": "combine", "tab": "L", "cells": "B1:B4", "slot": None, "feature": "distribution", "part": "result"},
        {"id": "label-provisional", "type": "input_range", "decision": "keep", "tab": "Q", "cells": "A2:B3", "slot": "bank.settlements", "feature": None, "part": None},
        # 058: side-by-side groups (`캐릭터명 | 스펙` twice in one label row); the second group's name is no character
        {"id": "party", "type": "input_range", "decision": "keep", "tab": "G", "cells": "A1:H4", "slot": "guild.roster", "feature": None, "part": None},
        {"id": "discard", "type": "input_range", "decision": "discard", "tab": "T", "cells": "A1:A1", "slot": "guild.roster", "feature": None, "part": None},
        {"id": "unplaced", "type": "input_range", "decision": "keep", "tab": "T", "cells": "A1:A1", "slot": "not.a.slot", "feature": None, "part": None},
    ]
    (packet / f"confirmed-{DIGEST}.json").write_text(
        json.dumps({"kind": "service_binding", "definition_hash": "d" * 64, "items": items, "features": {}}, ensure_ascii=False),
        encoding="utf-8",
    )
    db = sqlite3.connect(root / FOLDER / "calc.sqlite")
    db.executescript(
        """
        create table calc_definitions (id integer primary key, definition_hash text unique not null);
        create table calc_results (definition_id integer not null, tab text, row integer, col integer, kind text, num real, txt text, status text);
        create table calc_inputs (definition_id integer not null, tab text, row integer, col integer, kind text, num real, txt text);
        """
    )
    # the real shape (calc_store.py): rows belong to a definition; another definition's rows on the same cells never show
    db.execute("insert into calc_definitions (id, definition_hash) values (1, ?), (2, ?)", ("d" * 64, "0" * 64))
    db.execute("insert into calc_results values (2, 'T', 1, 1, 'text', null, 'another upload', 'match')")
    db.executemany(
        "insert into calc_results values (1,?,?,?,?,?,?,?)",
        [
            ("T", 1, 1, "text", None, "h1", "match"), ("T", 1, 2, "text", None, "h2", "match"),
            ("T", 2, 1, "text", None, MEMBER_NAME, "match"), ("T", 2, 2, "number", 5, None, "match"),
            ("T", 3, 1, "text", None, "synthetic-zeus-bravo", "match"), ("T", 3, 2, "number", 9, None, "match"),
            ("P", 1, 1, "text", None, MEMBER_NAME, "match"), ("P", 1, 2, "number", 10, None, "match"),
            ("P", 2, 1, "text", None, "synthetic-zeus-bravo", "match"), ("P", 2, 2, "number", 20, None, "match"),
            ("P", 3, 1, "text", None, MEMBER_NAME + "2", "match"), ("P", 3, 2, "number", 30, None, "match"),
            ("S", 1, 1, "text", None, "잠정 계산", "match"),
            ("S", 2, 1, "text", None, MEMBER_NAME, "match"), ("S", 2, 2, "number", 1, None, "match"),
            ("S", 3, 1, "text", None, "synthetic-zeus-bravo", "match"), ("S", 3, 2, "number", 2, None, "match"),
            ("L", 2, 2, "number", 7, None, "match"), ("L", 3, 2, "number", 8, None, "match"), ("L", 4, 2, "number", 15, None, "match"),
            ("Q", 2, 2, "number", 1, None, "match"), ("Q", 3, 2, "number", 2, None, "match"),
            ("G", 3, 4, "number", 10, None, "match"), ("G", 3, 7, "number", 20, None, "match"),
            ("G", 4, 4, "number", 11, None, "match"), ("G", 4, 7, "number", 21, None, "match"),
        ],
    )
    db.executemany("insert into calc_inputs values (1,?,?,?,?,?,?)", [("T", 2, 3, "bool", 1, None)])
    db.commit()
    db.close()
    labels = [
        ["L", 1, 1, "닉네임"], ["L", 1, 2, "몫"], ["L", 2, 1, f"  {MEMBER_NAME} "], ["L", 3, 1, "synthetic-zeus-bravo"],
        ["L", 4, 1, "합계"],
        ["Q", 1, 1, "잠정 분배"], ["Q", 2, 1, MEMBER_NAME], ["Q", 3, 1, "synthetic-zeus-bravo"],
        ["T", 2, 1, "a label under a stored result loses"],
        ["G", 2, 2, "번호"], ["G", 2, 3, "캐릭터명"], ["G", 2, 4, "스펙"], ["G", 2, 6, "캐릭터명"], ["G", 2, 7, "스펙"],
        ["G", 3, 3, MEMBER_NAME], ["G", 3, 6, "synthetic-unregistered"], ["G", 4, 3, "synthetic-zeus-bravo"], ["G", 4, 6, MEMBER_NAME],
    ]
    (root / FOLDER / "sheet_labels.json").write_text(
        json.dumps({"kind": "sheet_labels", "definition_hash": "d" * 64, "cells": labels}, ensure_ascii=False), encoding="utf-8"
    )


def _shape(blocks: list[dict]) -> list:
    return sorted(
        (b["id"], b["screen"], b["decision"], json.dumps(b.get("header", []), ensure_ascii=False), json.dumps(b.get("rows", []), ensure_ascii=False),
         b.get("cells") or "", b.get("own", False))
        for b in blocks
    )


def _sql_read(user: str, screen: str | None) -> dict:
    screen_sql = "null" if screen is None else f"'{screen}'"
    sql = (
        "begin;\nreset role;\nset local role guildops_app;\n"
        f"select set_config('app.user_id', '{user}', true);\n"
        f"select guildops_v07.binding_screen_read('{FACE}', '{user}', {screen_sql}) as r;\nrollback;\n"
    )
    payload = run_linked_sql(sql)
    rows = payload.get("rows", []) if isinstance(payload, dict) else payload
    data = rows[-1]["r"] if rows else {}
    if isinstance(data, str):
        data = json.loads(data)
    return data or {}


def _sql_blocks(user: str, screen: str | None) -> list[dict]:
    return _sql_read(user, screen).get("blocks", [])


@unittest.skipUnless(LIVE and bool(os.environ.get("GUILDOPS_V07_LOCAL_DSN")), "GUILDOPS_V07_LIVE=1 and the local DSN")
class BindingParityTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _make_folder(self.root)
        self.counts = bl.load(FOLDER, FACE, pipeline_dir=self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_loader_counts_match_the_folder(self):
        self.assertEqual(self.counts["items"], 8)
        self.assertEqual(self.counts["unplaced"], 1)
        self.assertEqual(self.counts["labels"], 17)  # the label under T!A2's stored result is left out

    def test_a_member_finds_their_row_by_a_label_name_beside_a_result_column(self):
        """056: the name is only a label (no calc cell), padded with spaces, in the column beside the share column."""
        for blocks in (bv.build(FOLDER, "member", MEMBER_NAME, pipeline_dir=self.root, known_names=KNOWN)["blocks"],
                       _sql_read(MEMBER, None)["blocks"]):
            by_id = {b["id"]: b for b in blocks}
            self.assertEqual((by_id["label-share"]["header"], by_id["label-share"]["rows"]), (["몫"], [[7], [15]]))  # own + 합계
            self.assertNotIn("label-provisional", by_id)  # the 잠정 note is a label too

    def test_a_side_by_side_member_gets_their_group_cells_on_both_paths(self):
        """058: one sheet row holds two groups; the member gets their own group's cells and a 근거 of cell references."""
        for blocks in (bv.build(FOLDER, "member", MEMBER_NAME, pipeline_dir=self.root, known_names=KNOWN)["blocks"],
                       _sql_read(MEMBER, None)["blocks"]):
            party = {b["id"]: b for b in blocks}["party"]
            self.assertEqual((party["header"], party["rows"]), (["캐릭터명", "스펙"], [[MEMBER_NAME, 10], [MEMBER_NAME, 21]]))
            self.assertEqual((party["cells"], party["own"]), ("C3:D3, F4:G4", True))
            text = json.dumps(blocks, ensure_ascii=False)
            self.assertNotIn("synthetic-unregistered", text)
            self.assertNotIn("synthetic-zeus-bravo", text)

    def test_member_blocks_are_the_same_on_both_paths(self):
        local = bv.build(FOLDER, "member", MEMBER_NAME, pipeline_dir=self.root, known_names=KNOWN)
        remote = _sql_read(MEMBER, None)
        self.assertEqual(_shape(local["blocks"]), _shape(remote["blocks"]))
        self.assertEqual(local["member_scope"]["character"], remote["member_scope"]["character"])
        self.assertEqual(sorted(local["member_scope"]["hidden_screens"]), sorted(remote["member_scope"]["hidden_screens"]))
        self.assertNotIn("provisional", {b["id"] for b in remote["blocks"]})
        self.assertNotIn("synthetic-zeus-bravo", json.dumps(remote["blocks"], ensure_ascii=False))

    def test_staff_blocks_are_the_same_on_both_paths(self):
        local = bv.build(FOLDER, "operator", "", pipeline_dir=self.root, known_names=KNOWN)["blocks"]
        remote = _sql_blocks(OPERATOR, None)
        self.assertEqual(_shape(local), _shape(remote))



class LoaderGuardTest(unittest.TestCase):
    def test_the_loader_refuses_to_run_without_a_localhost_database(self):
        saved = os.environ.pop("GUILDOPS_V07_LOCAL_DSN", None)
        try:
            with self.assertRaises(ValueError) as caught:
                bl.load(FOLDER, FACE, pipeline_dir=Path(tempfile.gettempdir()))
            self.assertEqual(str(caught.exception), "loader_local_only")
        finally:
            if saved is not None:
                os.environ["GUILDOPS_V07_LOCAL_DSN"] = saved


if __name__ == "__main__":
    sys.exit(unittest.main())
