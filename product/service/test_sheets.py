"""GET does not call Sheets. Connect and record write ops cells on a synthetic sheet."""

from __future__ import annotations

import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import HTTPServer

from product.service.sheets import (
    book_cells,
    call_count,
    handle,
    reset,
    seed_book,
)


def _seed() -> None:
    seed_book(
        "synthetic-sheet-zeus",
        {
            "synthetic-class-combat": {
                "A1": "이름",
                "B1": "전투력",
                "A2": "synthetic-alpha",
                "B2": "12000",
            },
            "synthetic-attendance": {
                "A1": "이름",
                "B1": "참석",
                "A2": "synthetic-zeus-alpha",
            },
            "synthetic-loot": {
                "A1": "아이템",
                "H1": "내판",
            },
            "은행 총괄현황판": {
                "B6": "합계",
                "C6": "0",
            },
        },
    )


class SheetsMcpTest(unittest.TestCase):
    def setUp(self):
        from product.service.web import Handler, reset_scenario

        reset_scenario()
        reset()
        _seed()
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def get(self, path: str) -> str:
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            return response.read().decode("utf-8")

    def post_code(self, path: str, form: dict) -> tuple[int, str]:
        payload = urllib.parse.urlencode(form, doseq=True).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=payload)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            exc.close()
            return exc.code, body

    def test_posting_tool_is_refused_without_a_sheet_call(self):
        before = call_count()
        refused = handle("post_ledger", {"guild_id": "g-zeus", "amount_minor": "9"})
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["reason"], "tool_not_allowed")
        self.assertEqual(call_count(), before)

    def test_bank_total_write_is_refused(self):
        from product.service.web import CONN

        handle(
            "connect_sheet",
            {"guild_id": "g-zeus", "actor_id": "u-zeus-op", "sheet_id": "synthetic-sheet-zeus"},
            CONN,
        )
        after_connect = call_count()
        refused = handle(
            "record_sale",
            {
                "guild_id": "g-zeus",
                "tab": "은행 총괄현황판",
                "cell": "C6",
                "value": "999",
            },
            CONN,
        )
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["reason"], "cell_not_ops")
        self.assertEqual(book_cells("synthetic-sheet-zeus", "은행 총괄현황판")["C6"], "0")
        self.assertEqual(call_count(), after_connect)

    def test_get_does_not_call_sheets(self):
        before = call_count()
        self.get("/g/g-zeus?actor=u-zeus-op")
        self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertEqual(call_count(), before)

    def test_member_cannot_connect_sheet(self):
        before = call_count()
        code, body = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-mem",
                "guild_id": "g-zeus",
                "sheet_id": "synthetic-sheet-zeus",
            },
        )
        self.assertEqual(code, 403)
        self.assertEqual(call_count(), before)
        self.assertNotIn("시트를 연결했어요", body)

    def test_connect_and_attendance_write_then_get_does_not_recall(self):
        before = call_count()
        code, connected = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "sheet_id": "synthetic-sheet-zeus",
            },
        )
        self.assertEqual(code, 200)
        after_connect = call_count()
        self.assertGreater(after_connect, before)
        self.assertIn("시트를 연결했어요", connected)
        self.assertIn("synthetic-sheet-zeus", connected)
        self.assertIn('id="tonight"', connected)
        self.get("/g/g-zeus?actor=u-zeus-op")
        self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertEqual(call_count(), after_connect)
        code, recorded = self.post_code(
            "/g/g-zeus/tonight",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "participant": ["c-zeus-a"],
                "boss_name": "synthetic-sheet-raid",
                "sale_minor": "9",
                "occurred_on": "2026-11-22",
            },
        )
        self.assertEqual(code, 200)
        self.assertGreater(call_count(), after_connect)
        self.assertIn("초안을 만들었습니다", recorded)
        self.assertEqual(book_cells("synthetic-sheet-zeus", "synthetic-attendance")["B2"], "참석")
        after_record = call_count()
        week = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertEqual(call_count(), after_record)
        self.assertIn("synthetic-sheet-raid", week)

    def test_secret_sheet_id_is_refused(self):
        before = call_count()
        code, body = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "sheet_id": "guild.token.sheet",
            },
        )
        self.assertEqual(code, 200)
        self.assertIn("플레이시트를 연결할 수 없어요", body)
        self.assertEqual(call_count(), before)

    def test_record_sale_writes_loot_cell(self):
        from product.service.web import CONN

        handle(
            "connect_sheet",
            {"guild_id": "g-zeus", "actor_id": "u-zeus-op", "sheet_id": "synthetic-sheet-zeus"},
            CONN,
        )
        written = handle(
            "record_sale",
            {
                "guild_id": "g-zeus",
                "tab": "synthetic-loot",
                "cell": "H2",
                "value": "9",
            },
            CONN,
        )
        self.assertTrue(written["ok"])
        self.assertEqual(book_cells("synthetic-sheet-zeus", "synthetic-loot")["H2"], "9")


if __name__ == "__main__":
    unittest.main()
