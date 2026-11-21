"""The shipped local screen reads the month scenario and rejects the bad settlement cases."""

from __future__ import annotations

import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import zipfile
from http.server import HTTPServer
from pathlib import Path

from adapters.hit2 import locate_review_cells as locate_hit2
from adapters.lordsnine import locate_review_cells as locate_lordsnine
from adapters.zeus import locate_review_cells as locate_zeus
from service.pipeline import dashboard_view
from service.store import connect
from service.workbook_index import DEFAULT_FILES

ROOT = Path(__file__).resolve().parents[1]


def _html_table(document: str, table_id: str) -> str:
    marker = f'id="{table_id}"'
    start = document.find(marker)
    if start < 0:
        return ""
    end = document.find("</table>", start)
    if end < 0:
        return document[start:]
    return document[start:end]


def _xlsx(path: Path, sheet: str, cell: str, label: str) -> None:
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    workbook_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>"""
    workbook = f"""<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>"""
    shared = f"""<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>{label}</t></si></sst>"""
    worksheet = f"""<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<sheetData><row><c r="{cell}" t="s"><v>0</v></c></row></sheetData></worksheet>"""
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("[Content_Types].xml", content_types)
        book.writestr("_rels/.rels", rels)
        book.writestr("xl/workbook.xml", workbook)
        book.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        book.writestr("xl/sharedStrings.xml", shared)
        book.writestr("xl/worksheets/sheet1.xml", worksheet)


class LocalServiceTest(unittest.TestCase):
    def setUp(self):
        from service.web import Handler, reset_scenario

        reset_scenario()
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def get(self, path: str) -> str:
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return response.read().decode("utf-8")

    def post(self, path: str, form: dict) -> str:
        payload = urllib.parse.urlencode(form, doseq=True).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=payload)
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return response.read().decode("utf-8")

    def test_month_pages_keep_each_guild_in_its_own_state(self):
        from service import web

        home = self.get("/")
        for game in ("zeus", "lordsnine", "hit2"):
            self.assertIn(game, home)
        self.assertNotIn("예산 100", home)
        self.assertNotIn('id="month-table"', home)

        zeus = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertIn('id="mine-table"', zeus)
        self.assertIn('id="month-table"', zeus)
        self.assertIn('id="review-table"', zeus)
        mine = _html_table(zeus, "mine-table")
        self.assertIn("<td>33</td>", mine)
        self.assertIn("<td>30</td>", mine)
        self.assertEqual(mine.count("<td>33</td>"), 1)
        self.assertEqual(mine.count("<td>30</td>"), 1)
        posted = web.CONN.execute(
            """SELECT budget_minor, remainder_minor FROM settlement_runs
               WHERE event_id = 'e-zeus-w1-mon' AND status = 'posted'"""
        ).fetchone()
        month = _html_table(zeus, "month-table")
        self.assertIn(f"<td>{posted['budget_minor']}</td>", month)
        self.assertIn(f"<td>{posted['remainder_minor']}</td>", month)
        self.assertIn("시트", month)
        self.assertIn("이후 입력", month)
        self.assertIn("길드 잔여 1", zeus)
        self.assertNotIn("<form", zeus)
        self.assertNotIn("unresolved", zeus)
        self.assertNotIn("review_required", zeus)
        self.assertNotIn("synthetic-lordsnine", zeus)
        self.assertNotIn("synthetic-hit2", zeus)
        self.assertNotIn("F2=E2", zeus)

        lords = self.get("/g/g-lords?actor=u-lords-mem")
        self.assertIn('id="mine-table"', lords)
        self.assertIn("미체크", lords)
        self.assertNotIn("<td>100</td>", _html_table(lords, "month-table"))
        self.assertNotIn("<form", lords)
        self.assertNotIn("synthetic-zeus", lords)
        self.assertIn("반영된 내 몫이 없습니다.", lords)

        hit = self.get("/g/g-hit?actor=u-hit-mem")
        review = _html_table(hit, "review-table")
        self.assertIn("수식", review)
        self.assertIn("미해결", review)
        self.assertIn("F2=E2*1.6*0.7", review)
        self.assertIn("기초잔액", review)
        self.assertNotIn("unresolved", hit)
        self.assertNotIn("<td>100</td>", _html_table(hit, "month-table"))
        self.assertNotIn("12.32", hit)
        self.assertNotIn("<form", hit)

        outsider = self.get("/g/g-zeus?actor=user-outsider")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", outsider)
        self.assertNotIn("예산 100", outsider)
        self.assertNotIn('id="mine-table"', outsider)
        other = self.get("/g/g-zeus?actor=u-hit-mem")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", other)
        self.assertNotIn("예산 100", other)
        self.assertNotIn('id="review-table"', other)

    def test_added_split_posts_only_after_a_different_approver(self):
        from service import web

        operator = self.get("/g/g-zeus?actor=u-zeus-op")
        self.assertIn('id="month-table"', operator)
        self.assertIn("운영자", operator)
        added = self.post(
            "/g/g-zeus/events",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "event_name": "synthetic-added-boss",
                "occurred_on": "2026-11-18",
                "starts_at": "2026-11-18T21:00",
                "event_kind": "boss",
                "boss_name": "synthetic-added-boss",
            },
        )
        self.assertIn("일정 ", added)
        event_id = web.CONN.execute(
            "SELECT event_id FROM events WHERE name = ?",
            ("synthetic-added-boss",),
        ).fetchone()["event_id"]
        stored_event = web.CONN.execute(
            "SELECT origin, starts_at, occurred_on FROM events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        self.assertEqual(stored_event["origin"], "operator_entry")
        self.assertEqual(stored_event["starts_at"], "2026-11-18T21:00")

        unmarked = self.post(
            "/g/g-zeus/participations",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "event_id": event_id,
                "character_id": "c-zeus-c",
                "participation_status": "unmarked",
            },
        )
        self.assertIn("참여 unmarked", unmarked)
        self.assertEqual(
            web.CONN.execute(
                "SELECT status FROM participations WHERE event_id = ? AND character_id = ?",
                (event_id, "c-zeus-c"),
            ).fetchone()["status"],
            "unmarked",
        )
        rejected = self.post(
            "/g/g-zeus/participations",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "event_id": event_id,
                "character_id": "c-zeus-a",
                "participation_status": "absent",
            },
        )
        self.assertIn("participation_status_invalid", rejected)
        self.assertEqual(
            web.CONN.execute("SELECT COUNT(*) FROM participations WHERE status = 'absent'").fetchone()[0],
            0,
        )
        for character_id in ("c-zeus-a", "c-zeus-b", "c-zeus-c"):
            self.post(
                "/g/g-zeus/participations",
                {
                    "actor": "u-zeus-op",
                    "guild_id": "g-zeus",
                    "event_id": event_id,
                    "character_id": character_id,
                    "participation_status": "present",
                },
            )
        graded = self.post(
            "/g/g-zeus/grades",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "item_id": "item-zeus-rare",
                "grade_status": "kept",
            },
        )
        self.assertIn("등급 상태 kept", graded)
        item = web.CONN.execute("SELECT grade, grade_status FROM items WHERE item_id = 'item-zeus-rare'").fetchone()
        self.assertEqual(item["grade"], "rare")
        self.assertEqual(item["grade_status"], "kept")

        drafted = self.post(
            "/g/g-zeus/settlements",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "event_id": event_id,
                "participant": ["c-zeus-a", "c-zeus-b", "c-zeus-c"],
                "budget_minor": "10",
                "currency": "synthetic-coin",
            },
        )
        self.assertIn("초안 ", drafted)
        run_id = drafted.split("초안 ", 1)[1].split(" ", 1)[0]
        self.assertTrue(run_id.startswith("run-"))
        member_during = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertNotIn(run_id, member_during)
        self.assertNotIn("<form", member_during)
        self.assertEqual(
            web.CONN.execute("SELECT status FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()["status"],
            "draft",
        )

        denied = self.post(
            f"/runs/{run_id}/approve",
            {"actor": "u-zeus-op", "guild_id": "g-zeus"},
        )
        self.assertIn("approver_must_differ", denied)
        self.assertEqual(
            web.CONN.execute("SELECT status FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()["status"],
            "draft",
        )
        approved = self.post(
            f"/runs/{run_id}/approve",
            {"actor": "u-zeus-ap", "guild_id": "g-zeus"},
        )
        self.assertIn("정산 초안을 승인했다.", approved)
        self.assertEqual(
            web.CONN.execute(
                "SELECT status, approved_by, created_by FROM settlement_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()["approved_by"],
            "u-zeus-ap",
        )
        posted = self.post(
            f"/runs/{run_id}/post",
            {"actor": "u-zeus-op", "guild_id": "g-zeus", "idempotency_key": "flow-post-1"},
        )
        self.assertIn("원장 항목", posted)
        run = web.CONN.execute(
            "SELECT status, remainder_minor, budget_minor FROM settlement_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        self.assertEqual(run["status"], "posted")
        self.assertEqual(run["budget_minor"], 10)
        lines = web.CONN.execute(
            "SELECT character_id, amount_minor FROM settlement_lines WHERE run_id = ? ORDER BY character_id",
            (run_id,),
        ).fetchall()
        self.assertEqual(len(lines), 3)
        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        month = _html_table(member, "month-table")
        mine = _html_table(member, "mine-table")
        self.assertIn("synthetic-added-boss", month)
        self.assertIn(f"<td>{run['budget_minor']}</td>", month)
        self.assertIn(f"<td>{run['remainder_minor']}</td>", month)
        mine_amount = next(row["amount_minor"] for row in lines if row["character_id"] == "c-zeus-a")
        self.assertIn(f"<td>{mine_amount}</td>", mine)
        self.assertNotIn("synthetic-zeus-bravo", mine)
        self.assertNotIn("synthetic-zeus-charlie", mine)
        self.assertNotIn(run_id, member)
        self.assertNotIn("<form", member)
        self.assertNotIn("synthetic-lordsnine", member)

    def test_tax_and_siege_pools_reject_character_payouts(self):
        from service import web

        for payout_id in ("pay-zeus-tax", "pay-zeus-siege"):
            before = web.CONN.execute(
                "SELECT character_id, amount_minor, status FROM payouts WHERE payout_id = ?",
                (payout_id,),
            ).fetchone()
            body = self.post(
                f"/payouts/{payout_id}/character",
                {
                    "actor": "u-zeus-op",
                    "guild_id": "g-zeus",
                    "character_id": "c-zeus-a",
                    "amount_minor": "10",
                },
            )
            self.assertIn("pool_not_character_payout", body)
            after = web.CONN.execute(
                "SELECT character_id, amount_minor, status FROM payouts WHERE payout_id = ?",
                (payout_id,),
            ).fetchone()
            self.assertIsNone(after["character_id"])
            self.assertIsNone(after["amount_minor"])
            self.assertEqual(after["status"], "unresolved")
            self.assertEqual(after["character_id"], before["character_id"])
            self.assertEqual(after["amount_minor"], before["amount_minor"])
            self.assertNotIn("synthetic-lordsnine", body)


class DashboardViewTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        self.conn.executescript((ROOT / "schema" / "draft" / "scenario_month.sql").read_text(encoding="utf-8"))

    def tearDown(self):
        self.conn.close()

    def test_zeus_member_month_has_posted_budget_and_kept_character_lines(self):
        view = dashboard_view(self.conn, "u-zeus-mem", "g-zeus")
        self.assertTrue(view["allowed"])
        self.assertEqual(view["guild_id"], "g-zeus")
        self.assertEqual(view["game_key"], "zeus")
        self.assertEqual(view["guild_name"], "synthetic-zeus-guild")
        self.assertEqual(view["role"], "member")
        self.assertEqual(view["period"], "2026-11-02–2026-11-27")
        posted = [row for row in view["month"] if row["budget_minor"] == 100]
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0]["remainder_minor"], 1)
        self.assertEqual(posted[0]["state"], "posted")
        stored = self.conn.execute(
            """SELECT budget_minor, remainder_minor FROM settlement_runs
               WHERE event_id = ? AND status = 'posted'""",
            (posted[0]["event_id"],),
        ).fetchone()
        self.assertEqual(posted[0]["budget_minor"], stored["budget_minor"])
        self.assertEqual(posted[0]["remainder_minor"], stored["remainder_minor"])
        mine_amounts = [row["amount_minor"] for row in view["mine"]]
        self.assertEqual(sorted(mine_amounts), [30, 33])
        stored_mine = [
            row["amount_minor"]
            for row in self.conn.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   WHERE settlement_lines.character_id = 'c-zeus-a'
                     AND settlement_runs.status = 'posted'
                     AND settlement_runs.guild_id = 'g-zeus'
                   ORDER BY settlement_lines.amount_minor"""
            )
        ]
        self.assertEqual(sorted(mine_amounts), stored_mine)
        bravo = {
            row["amount_minor"]
            for row in self.conn.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   WHERE settlement_lines.character_id = 'c-zeus-b'
                     AND settlement_runs.status = 'posted'"""
            )
        }
        self.assertTrue(bravo)
        self.assertEqual(mine_amounts.count(33) + mine_amounts.count(30), 2)
        for row in view["mine"]:
            self.assertIn(row["status_label"], {"참석", "미체크", "—"})
            self.assertNotIn("raw_value", row)
            for item in row["evidence"]:
                self.assertEqual(set(item), {"sheet", "cell"})
                self.assertNotIn("raw_value", item)
            self.assertNotIn("synthetic-lordsnine", row["event_name"])
            self.assertNotIn("synthetic-hit2", row["event_name"])
        for row in view["month"]:
            self.assertIn(row["origin"], {"import", "operator_entry"})
            self.assertNotEqual(row["state"], "draft")
            self.assertNotEqual(row["state"], "approved")
        self.assertEqual(
            view["guild_remainder"],
            [{"event_id": "e-zeus-w1-mon", "amount_minor": 1}],
        )

    def test_other_guild_member_is_denied_and_lords_has_no_zeus_budget(self):
        denied = dashboard_view(self.conn, "u-lords-mem", "g-zeus")
        self.assertEqual(denied, {"allowed": False, "guild_id": "g-zeus"})
        self.assertNotIn("month", denied)
        self.assertNotIn("mine", denied)
        self.assertNotIn("review", denied)
        self.assertNotIn(100, denied.values())
        lords = dashboard_view(self.conn, "u-lords-mem", "g-lords")
        self.assertTrue(lords["allowed"])
        self.assertNotIn(100, [row["budget_minor"] for row in lords["month"]])
        self.assertFalse(any(row["state"] == "posted" and row["budget_minor"] == 100 for row in lords["month"]))
        self.assertEqual(lords["mine"], [])

    def test_review_items_for_tax_siege_formula_and_opening_have_no_amount(self):
        zeus = dashboard_view(self.conn, "u-zeus-mem", "g-zeus")
        hit = dashboard_view(self.conn, "u-hit-mem", "g-hit")
        wanted = {
            "tax_unresolved": False,
            "siege_unresolved": False,
            "formula_unapplied": False,
            "opening_unresolved": False,
        }
        for item in zeus["review"] + hit["review"]:
            if item["reason_code"] not in wanted:
                continue
            wanted[item["reason_code"]] = True
            self.assertNotIn("amount_minor", item)
            self.assertNotIn("amount", item)
            self.assertNotIn("written_amount_text", item)
            self.assertTrue(all(not key.startswith("amount") or item[key] is None for key in item))
            if item["reason_code"] == "formula_unapplied":
                self.assertIn("1.6*0.7", item["formula_text"])
        self.assertTrue(all(wanted.values()), wanted)


class ReviewCellTest(unittest.TestCase):
    def test_exact_header_returns_sheet_and_cell_without_a_value(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "headers.xlsx"
            _xlsx(path, "loot", "B4", "등급")
            found = locate_zeus(path)
        self.assertEqual(found["grade"], {"sheet": "loot", "cell": "B4"})
        self.assertEqual(found["tax_rate"], "unresolved")
        self.assertEqual(found["formula"], "unresolved")
        self.assertEqual(found["opening_balance"], "unresolved")
        self.assertNotIn("value", found["grade"])

    def test_fee_sentence_is_not_a_tax_rate_cell(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fees.xlsx"
            _xlsx(path, "ledger", "E2", "수수료 결제")
            found = locate_lordsnine(path)
        self.assertEqual(set(found.values()), {"unresolved"})

    def test_missing_workbook_stays_unresolved(self):
        found = locate_hit2(Path("/no/such/guildops-workbook.xlsx"))
        self.assertEqual(
            found,
            {"grade": "unresolved", "tax_rate": "unresolved", "formula": "unresolved", "opening_balance": "unresolved"},
        )

    def test_local_workbooks_have_no_labeled_review_cells(self):
        locate = {"zeus": locate_zeus, "lordsnine": locate_lordsnine, "hit2": locate_hit2}
        names = ("zeus", "lordsnine", "hit2")
        for name, path in zip(names, DEFAULT_FILES, strict=True):
            found = locate[name](path)
            self.assertEqual(
                found,
                {"grade": "unresolved", "tax_rate": "unresolved", "formula": "unresolved", "opening_balance": "unresolved"},
                name,
            )


if __name__ == "__main__":
    unittest.main()
