"""B3 local path: confirmed sheet results drawn on fixed screens. Synthetic only.

Each test builds a throwaway pipeline folder (confirmed packet + calc.sqlite) in a temp dir and calls
product.service.binding_view.build(). Bad cases: discard/unresolved, staff-only parts for members,
source-only tabs, unplaced slots, similar-but-not-exact names, bad input.
"""

from __future__ import annotations

import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from product.service import binding_view as bv

ROOT = Path(__file__).resolve().parents[2]
GUILD = "g-test"
DIGEST = "a" * 64


def _make_guild(root: Path, items: list[dict], results: list[tuple], inputs: list[tuple]) -> Path:
    packet = root / GUILD / "packets" / GUILD
    packet.mkdir(parents=True, exist_ok=True)
    (root / GUILD / "calc.sqlite").unlink(missing_ok=True)
    (packet / "CURRENT").write_text(DIGEST, encoding="utf-8")
    confirmed = {"kind": "service_binding", "definition_hash": "b" * 64, "items": items, "features": {}}
    (packet / f"confirmed-{DIGEST}.json").write_text(json.dumps(confirmed, ensure_ascii=False), encoding="utf-8")
    db = sqlite3.connect(root / GUILD / "calc.sqlite")
    db.executescript(
        """
        create table calc_definitions (id integer primary key, definition_hash text unique not null);
        create table calc_results (definition_id integer not null, tab text, row integer, col integer, kind text, num real, txt text, status text);
        create table calc_inputs (definition_id integer not null, tab text, row integer, col integer, kind text, num real, txt text);
        """
    )
    # the real shape (calc_store.py): rows belong to a definition; another definition's rows on the same cells never show
    db.execute("insert into calc_definitions (id, definition_hash) values (1, ?), (2, ?)", ("b" * 64, "0" * 64))
    db.execute("insert into calc_results values (2, 'T', 1, 1, 'text', null, 'another upload', 'match')")
    db.executemany("insert into calc_results values (1,?,?,?,?,?,?,?)", results)
    db.executemany("insert into calc_inputs values (1,?,?,?,?,?,?)", inputs)
    db.commit()
    db.close()
    return root


def _item(**kw) -> dict:
    base = {"id": "x", "type": "input_range", "decision": "keep", "tab": "T", "cells": "A1:B2", "slot": None, "feature": None, "part": None}
    base.update(kw)
    return base


class BindingViewTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _build(self, items, results=(), inputs=(), role="member", name=""):
        _make_guild(self.root, items, list(results), list(inputs))
        return bv.build(GUILD, role, name, pipeline_dir=self.root)

    def test_keep_goes_to_its_slot_screen_for_both_roles(self):
        items = [_item(id="k1", slot="guild.roster", tab="명단", cells="A1:B2")]
        results = [
            ("명단", 1, 1, "text", None, "h1", "match"),
            ("명단", 1, 2, "text", None, "h2", "match"),
            ("명단", 2, 1, "text", None, "synthetic-alpha", "match"),
            ("명단", 2, 2, "number", 5, None, "match"),
        ]
        for role in ("member", "operator"):
            out = self._build(items, results, role=role, name="synthetic-alpha" if role == "member" else "")
            self.assertEqual([b["screen"] for b in out["blocks"]], ["guild/roster"], role)
            self.assertEqual(out["blocks"][0]["header"], ["h1", "h2"])
            self.assertEqual(out["blocks"][0]["rows"], [["synthetic-alpha", 5]])

    def test_only_the_confirmed_definitions_cells_show(self):
        """2026-12-02 (060): the folder's calc.sqlite keeps an earlier upload's definition (the fixture puts
        'another upload' on T!A1 under it). The confirmed definition has no A1: the header cell stays blank."""
        items = [_item(id="k1", slot="guild.roster", tab="T", cells="A1:B2")]
        results = [("T", 1, 2, "text", None, "h2", "match"), ("T", 2, 1, "text", None, "synthetic-alpha", "match"),
                   ("T", 2, 2, "number", 5, None, "match")]
        out = self._build(items, results, role="operator")
        self.assertEqual(out["blocks"][0]["header"], ["", "h2"])
        self.assertNotIn("another upload", json.dumps(out, ensure_ascii=False))

    def test_members_never_see_input_calc_or_staff_only_parts(self):
        items = [
            _item(id="c-input", type="input_range", decision="combine", feature="attendance", part="input", tab="T", cells="A1:A1"),
            _item(id="c-res", type="family", decision="combine", feature="attendance", part="result", tab="T", cells="B1"),
            _item(id="c-calc", type="family", decision="combine", feature="attendance", part="calc", tab="T", cells="C1"),
            _item(id="staff", type="input_range", decision="keep", slot="staff.raid", tab="T", cells="D1:D1"),
        ]
        results = [("T", 1, 1, "text", None, "in", "match"), ("T", 1, 2, "number", 7, None, "match"),
                   ("T", 1, 3, "number", 8, None, "match"), ("T", 1, 4, "text", None, "s", "match")]
        member = self._build(items, results, role="member", name="synthetic-alpha")
        member_ids = {b["id"] for b in member["blocks"]}
        staff_ids = {b["id"] for b in self._build(items, results, role="operator")["blocks"]}
        # D96: the result part has no name column, so it is kept from members too (counted, never sent).
        self.assertEqual(member_ids, set())
        self.assertEqual(member["member_scope"], {"character": True, "hidden_screens": ["guild/raids"]})
        self.assertEqual(staff_ids, {"c-input", "c-res", "c-calc", "staff"})

    def test_discard_and_unresolved_are_not_drawn(self):
        items = [_item(id="d", decision="discard", slot="guild.roster"), _item(id="u", decision="unresolved", slot="guild.roster")]
        out = self._build(items, [("T", 1, 1, "text", None, "h", "match")], role="operator")
        self.assertEqual(out["blocks"], [])

    def test_unknown_slot_or_feature_is_counted_as_unplaced(self):
        items = [_item(id="u1", slot="not.a.slot"), _item(id="u2", decision="combine", feature="no_such", part="result")]
        out = self._build(items, [("T", 1, 1, "text", None, "h", "match")], role="operator")
        self.assertEqual(out["blocks"], [])
        self.assertEqual(out["unplaced"], 2)

    def test_source_only_tab_gives_no_table_and_is_listed(self):
        items = [_item(id="k", slot="guild.roster", tab="원본만", cells="A1:A1")]
        results = [("원본만", 1, 1, "number", 1, None, "wrong_cell")]
        out = self._build(items, results, role="operator")
        self.assertEqual(out["blocks"], [])
        self.assertEqual(out["source_only_tabs"], ["원본만"])

    def test_member_personal_bank_shows_only_exact_name_rows_after_trimming(self):
        items = [_item(id="pb", slot="bank.personal", tab="개인", cells="A1:B3")]
        results = [
            ("개인", 1, 1, "text", None, "synthetic-alpha", "match"),
            ("개인", 1, 2, "number", 10, None, "match"),
            ("개인", 2, 1, "text", None, "synthetic-alpha ", "match"),
            ("개인", 2, 2, "number", 20, None, "match"),
            ("개인", 3, 1, "text", None, "synthetic-alpha2", "match"),
            ("개인", 3, 2, "number", 30, None, "match"),
        ]
        out = self._build(items, results, role="member", name="synthetic-alpha")
        rows = out["blocks"][0]["rows"] if out["blocks"] else []
        self.assertEqual(rows, [["synthetic-alpha", 10], ["synthetic-alpha ", 20]])  # 056: trimmed, never alpha2
        staff = self._build(items, results, role="operator")
        self.assertEqual(len(staff["blocks"][0]["rows"]), 3)
        self.assertEqual(self._build(items, results, role="member", name="")["blocks"], [])

    def test_member_gets_own_rows_header_and_guild_total_only(self):
        items = [_item(id="split", slot="bank.settlements", tab="분배", cells="A1:B4")]
        results = [
            ("분배", 1, 1, "text", None, "이름", "match"), ("분배", 1, 2, "text", None, "몫", "match"),
            ("분배", 2, 1, "text", None, "synthetic-alpha", "match"), ("분배", 2, 2, "number", 5, None, "match"),
            ("분배", 3, 1, "text", None, "synthetic-bravo", "match"), ("분배", 3, 2, "number", 9, None, "match"),
            ("분배", 4, 1, "text", None, "합계", "match"), ("분배", 4, 2, "number", 14, None, "match"),
        ]
        _make_guild(self.root, items, results, [])
        known = ["synthetic-alpha", "synthetic-bravo"]
        out = bv.build(GUILD, "member", "synthetic-alpha", pipeline_dir=self.root, known_names=known)
        self.assertEqual(out["blocks"][0]["header"], ["이름", "몫"])
        self.assertEqual(out["blocks"][0]["rows"], [["synthetic-alpha", 5], ["합계", 14]])
        self.assertEqual(out["blocks"][0]["cells"], "A2:B2, A4:B4")  # 058: the 근거 is the shown cells only
        self.assertNotIn("synthetic-bravo", json.dumps(out, ensure_ascii=False))
        staff = bv.build(GUILD, "approver", "", pipeline_dir=self.root, known_names=known)
        self.assertEqual(len(staff["blocks"][0]["rows"]), 3)
        self.assertIsNone(staff["member_scope"])

    def test_provisional_table_and_member_without_character_get_nothing(self):
        items = [_item(id="draft", slot="bank.settlements", tab="분배", cells="A2:B3")]
        results = [
            ("분배", 1, 1, "text", None, "잠정 계산", "match"),
            ("분배", 2, 1, "text", None, "synthetic-alpha", "match"), ("분배", 2, 2, "number", 5, None, "match"),
            ("분배", 3, 1, "text", None, "synthetic-bravo", "match"), ("분배", 3, 2, "number", 9, None, "match"),
        ]
        member = self._build(items, results, role="member", name="synthetic-alpha")
        self.assertEqual(member["blocks"], [])
        self.assertEqual(member["member_scope"]["hidden_screens"], ["bank/split"])
        self.assertEqual(len(self._build(items, results, role="operator")["blocks"][0]["rows"]), 2)
        plain = [_item(id="plain", slot="bank.settlements", tab="분배", cells="A2:B3")]
        lone = self._build(plain, results[1:], role="member", name="")
        self.assertEqual(lone["blocks"], [])
        self.assertEqual(lone["member_scope"], {"character": False, "hidden_screens": ["bank/split"]})

    # 058 (D96): side-by-side groups and the 근거 -------------------------------------------------------------------------

    PARTY = [
        ("편성", 1, 1, "text", None, "합성 편성표", "match"),
        ("편성", 2, 2, "text", None, "번호", "match"),
        ("편성", 2, 3, "text", None, "캐릭터명", "match"), ("편성", 2, 4, "text", None, "스펙", "match"),
        ("편성", 2, 6, "text", None, "캐릭터명", "match"), ("편성", 2, 7, "text", None, "스펙", "match"),
        ("편성", 2, 8, "text", None, "비고", "match"),
        ("편성", 3, 2, "number", 1, None, "match"),
        ("편성", 3, 3, "text", None, "synthetic-alpha", "match"), ("편성", 3, 4, "number", 10, None, "match"),
        ("편성", 3, 6, "text", None, "synthetic-unregistered", "match"), ("편성", 3, 7, "number", 20, None, "match"),
        ("편성", 3, 8, "text", None, "synthetic-note", "match"),
        ("편성", 4, 2, "number", 2, None, "match"),
        ("편성", 4, 3, "text", None, "synthetic-bravo", "match"), ("편성", 4, 4, "number", 11, None, "match"),
        ("편성", 4, 6, "text", None, "synthetic-alpha", "match"), ("편성", 4, 7, "number", 21, None, "match"),
    ]

    def test_side_by_side_member_gets_only_their_group_cells_and_own_evidence(self):
        items = [_item(id="party", slot="guild.roster", tab="편성", cells="A1:H4")]
        _make_guild(self.root, items, self.PARTY, [])
        known = ["synthetic-alpha", "synthetic-bravo"]  # the unregistered name is no character yet
        out = bv.build(GUILD, "member", "synthetic-alpha", pipeline_dir=self.root, known_names=known)
        block = out["blocks"][0]
        self.assertEqual(block["header"], ["캐릭터명", "스펙"])
        self.assertEqual(block["rows"], [["synthetic-alpha", 10], ["synthetic-alpha", 21]])  # one row per group place
        self.assertEqual(block["cells"], "C3:D3, F4:G4")
        self.assertIs(block["own"], True)
        shown = json.dumps(out, ensure_ascii=False)
        for other in ("synthetic-unregistered", "synthetic-bravo", "synthetic-note"):
            self.assertNotIn(other, shown)
        staff = bv.build(GUILD, "operator", "", pipeline_dir=self.root, known_names=known)["blocks"][0]
        self.assertEqual(staff["cells"], "A1:H4")
        self.assertNotIn("own", staff)
        self.assertIn("synthetic-unregistered", json.dumps(staff, ensure_ascii=False))

    def test_side_by_side_groups_that_cannot_be_told_apart_are_kept_from_members(self):
        items = [_item(id="party", slot="guild.roster", tab="편성", cells="A1:H4")]
        renamed = [r[:5] + ("이름",) + r[6:] if r[1:3] == (2, 3) else r for r in self.PARTY]  # 스펙 repeats, 캐릭터명 not
        _make_guild(self.root, items, renamed, [])
        known = ["synthetic-alpha", "synthetic-bravo"]
        out = bv.build(GUILD, "member", "synthetic-alpha", pipeline_dir=self.root, known_names=known)
        self.assertEqual(out["blocks"], [])
        self.assertEqual(out["member_scope"]["hidden_screens"], ["guild/roster"])

    def test_two_name_columns_without_a_label_row_are_kept_from_members(self):
        items = [_item(id="trades", slot="bank.guild_balance", tab="거래", cells="A1:C2")]
        results = [
            ("거래", 1, 1, "text", None, "판매자", "match"), ("거래", 1, 2, "text", None, "구매자", "match"),
            ("거래", 1, 3, "text", None, "금액", "match"),
            ("거래", 2, 1, "text", None, "synthetic-alpha", "match"), ("거래", 2, 2, "text", None, "synthetic-bravo", "match"),
            ("거래", 2, 3, "number", 500, None, "match"),
        ]
        _make_guild(self.root, items, results, [])
        out = bv.build(GUILD, "member", "synthetic-alpha", pipeline_dir=self.root, known_names=["synthetic-alpha", "synthetic-bravo"])
        self.assertEqual(out["blocks"], [])
        self.assertEqual(out["member_scope"]["hidden_screens"], ["bank/ledger"])
        self.assertNotIn("synthetic-bravo", json.dumps(out, ensure_ascii=False))

    def test_a_missing_cell_in_a_checkbox_column_reads_as_false(self):
        items = [_item(id="cb", slot="guild.roster", tab="체크", cells="A1:B2")]
        results = [
            ("체크", 1, 1, "text", None, "이름", "match"),
            ("체크", 1, 2, "text", None, "확인", "match"),
            ("체크", 2, 1, "text", None, "synthetic-alpha", "match"),
            ("체크", 2, 2, "bool", 1, None, "match"),
            ("체크", 3, 2, "bool", 0, None, "match"),
        ]
        out = self._build(items, results, role="operator")
        self.assertEqual(out["blocks"][0]["header"], ["이름", "확인"])
        self.assertEqual(out["blocks"][0]["rows"], [["synthetic-alpha", "TRUE"]])
        wide = [_item(id="cb2", slot="guild.roster", tab="체크", cells="A2:B3")]
        out2 = self._build(wide, results, role="operator")
        self.assertEqual(out2["blocks"][0]["rows"], [["synthetic-alpha", "TRUE"], ["", "FALSE"]])

    def test_a1_text_parses_to_block_geometry(self):
        self.assertEqual(bv.parse_range("A1:R211"), (1, 1, 211, 18))
        self.assertEqual(bv.parse_range("$C$5"), (5, 3, 5, 3))
        self.assertIsNone(bv.parse_range("$C:$C"))
        self.assertIsNone(bv.parse_range("*"))

    def test_large_ranges_are_truncated_not_expanded(self):
        items = [_item(id="big", slot="guild.roster", tab="큰", cells="A1:Z500")]
        out = self._build(items, [("큰", 1, 1, "text", None, "h", "match")], role="operator")
        self.assertTrue(out["blocks"][0]["truncated"])

    def test_cli_rejects_a_bad_guild_id(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = bv.main(["--guild", "../etc"])
        self.assertEqual(code, 2)
        self.assertIn("bad_guild", buf.getvalue())

    def test_screen_map_covers_every_triage_slot_and_feature(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("triage_names", ROOT / "product" / "service" / "triage.py")
        triage = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(triage)
        smap = bv.load_screen_map()
        self.assertEqual([s for s in triage.SLOTS if s not in smap["slots"]], [])
        self.assertEqual([f for f in triage.FEATURES if f not in smap["features"]], [])


class CurrentConfirmedTest(unittest.TestCase):
    """2026-12-01: CURRENT names the proposal packet. A review that changed an item confirms a packet with another hash,
    and its review log names CURRENT as the source. The old reader looked only for confirmed-<CURRENT>.json and then
    took the alphabetically last confirmed file, which here is an older binding."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.source, self.new, self.old = "1" * 64, "2" * 64, "f" * 64  # "f..." sorts last on purpose
        (self.dir / "CURRENT").write_text(self.source + "\n", encoding="utf-8")
        (self.dir / f"{self.source}.json").write_text("{}", encoding="utf-8")
        for digest, note in ((self.new, "new"), (self.old, "old")):
            body = {"kind": "service_binding", "definition_hash": "b" * 64, "items": [], "note": note}
            (self.dir / f"confirmed-{digest}.json").write_text(json.dumps(body), encoding="utf-8")
        (self.dir / f"review-{self.old}.json").write_text(
            json.dumps({"packet_hash": self.old, "source_packet_hash": "9" * 64, "confirmed_at": "2026-11-30T00:00:00Z"}), encoding="utf-8")
        (self.dir / f"review-{self.new}.json").write_text(
            json.dumps({"packet_hash": self.new, "source_packet_hash": self.source, "confirmed_at": "2026-12-01T00:00:00Z"}), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_the_review_log_leads_from_current_to_its_confirmed_binding(self):
        self.assertEqual(bv._current_confirmed(self.dir)["note"], "new")
        self.assertEqual(bv.current_confirmed_hash(self.dir), self.new)

    def test_an_unchanged_review_keeps_the_same_hash(self):
        (self.dir / "CURRENT").write_text(self.old, encoding="utf-8")
        self.assertEqual(bv._current_confirmed(self.dir)["note"], "old")

    def test_no_confirmed_binding_for_current_is_none_not_an_older_one(self):
        (self.dir / f"review-{self.new}.json").unlink()
        self.assertIsNone(bv._current_confirmed(self.dir))
        self.assertEqual(bv.current_confirmed_hash(self.dir), "")


if __name__ == "__main__":
    sys.exit(unittest.main())
