"""The shipped local screen reads the month scenario and rejects the bad settlement cases."""

from __future__ import annotations

import http.cookiejar
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import HTTPServer
from pathlib import Path

from examples.adapters.hit2 import locate_review_cells as locate_hit2
from examples.adapters.lordsnine import locate_review_cells as locate_lordsnine
from examples.adapters.zeus import locate_review_cells as locate_zeus
from product.service.pipeline import dashboard_view
from product.service.store import connect
from product.service.workbook_index import DEFAULT_FILES

ROOT = Path(__file__).resolve().parents[2]


def _html_table(document: str, table_id: str) -> str:
    marker = f'id="{table_id}"'
    start = document.find(marker)
    if start < 0:
        return ""
    end = document.find("</table>", start)
    if end < 0:
        return document[start:]
    return document[start:end]


def _table_headers(document: str, table_id: str) -> str:
    table = _html_table(document, table_id)
    start = table.find("<thead>")
    end = table.find("</thead>")
    if start < 0 or end < 0:
        return ""
    return table[start:end]


def _chip_value(document: str, chip_id: str) -> int:
    marker = f'id="{chip_id}"'
    start = document.find(marker)
    if start < 0:
        raise AssertionError(chip_id)
    chunk = document[start : document.find("</li>", start)]
    value_at = chunk.find('class="value">')
    if value_at < 0:
        raise AssertionError(chunk)
    rest = chunk[value_at + len('class="value">') :]
    return int(rest.split("<", 1)[0])


def _assert_member_home_ops_closed(test, document: str) -> None:
    test.assertNotIn('id="tonight"', document)
    test.assertNotIn('name="sale_minor"', document)
    test.assertNotIn('name="budget_minor"', document)
    test.assertIn('id="chat-form"', document)


def _assert_review_has_no_amount_column(test, document: str) -> None:
    headers = _table_headers(document, "review-table")
    test.assertIn("<th>항목</th>", headers)
    test.assertIn("<th>상태</th>", headers)
    test.assertIn("<th>이유</th>", headers)
    test.assertIn("<th>출처</th>", headers)
    test.assertNotIn("금액", headers)
    test.assertNotIn("112,000", document)
    test.assertNotIn("112000", document)
    test.assertNotIn("1,674.4", document)
    test.assertNotIn("1674.4", document)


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


def _xlsx_book(path: Path, sheets: dict[str, dict[str, str]]) -> None:
    names = list(sheets)
    strings: list[str] = []
    index: dict[str, int] = {}
    for cells in sheets.values():
        for value in cells.values():
            text = str(value)
            if text not in index:
                index[text] = len(strings)
                strings.append(text)
    sheet_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(names) + 1)
    )
    content_types = (
        """<?xml version="1.0" encoding="UTF-8"?>"""
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        f"{sheet_overrides}</Types>"
    )
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    workbook_sheets = "".join(
        f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>'
        for i, name in enumerate(names, start=1)
    )
    workbook = (
        """<?xml version="1.0" encoding="UTF-8"?>"""
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{workbook_sheets}</sheets></workbook>"
    )
    workbook_rels = (
        """<?xml version="1.0" encoding="UTF-8"?>"""
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(names) + 1)
        )
        + "</Relationships>"
    )
    shared = (
        """<?xml version="1.0" encoding="UTF-8"?>"""
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{_xml(value)}</t></si>" for value in strings)
        + "</sst>"
    )
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("[Content_Types].xml", content_types)
        book.writestr("_rels/.rels", rels)
        book.writestr("xl/workbook.xml", workbook)
        book.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        book.writestr("xl/sharedStrings.xml", shared)
        for i, name in enumerate(names, start=1):
            rows = []
            for ref, value in sheets[name].items():
                rows.append(f'<c r="{ref}" t="s"><v>{index[str(value)]}</v></c>')
            worksheet = (
                """<?xml version="1.0" encoding="UTF-8"?>"""
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData><row>{''.join(rows)}</row></sheetData></worksheet>"
            )
            book.writestr(f"xl/worksheets/sheet{i}.xml", worksheet)


def _xml(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


class DashboardFaceTest(unittest.TestCase):
    def setUp(self):
        from product.service.web import Handler, reset_scenario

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

    def test_member_home_has_week_combat_and_no_tonight(self):
        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertIn("이번 주 2026-11-16부터 2026-11-22까지예요", member)
        self.assertIn('id="combat"', member)
        self.assertIn("아직 연결 전", member)
        self.assertNotIn('id="tonight"', member)
        self.assertNotIn("sheet-grid", member)
        _assert_member_home_ops_closed(self, member)
        self.assertIn("명단", member)
        self.assertIn("기여", member)
        self.assertIn("은행", member)
        self.assertIn('id="chatbot"', member)
        self.assertNotIn("7주차 정산내역", member)
        self.assertNotIn("클래스별 전투력", member)
        self.assertIn('id="chat-form"', member)

    def test_chat_refuses_approve_and_answers_bank(self):
        from product.service import chat
        from product.service.pipeline import dashboard_view
        from product.service.web import CONN

        chat.GROK = lambda pack, prompt: (_ for _ in ()).throw(RuntimeError("cli skipped"))
        try:
            refuse, body = self.post_code(
                "/g/g-zeus/chat",
                {"actor": "u-zeus-mem", "guild_id": "g-zeus", "question": "승인해주세요"},
            )
            self.assertEqual(refuse, 200)
            self.assertIn("승인·원장 반영·신원 병합은 할 수 없어요", body)
            self.assertIn('id="chat-answer"', body)
            bank, bank_body = self.post_code(
                "/g/g-zeus/chat",
                {"actor": "u-zeus-mem", "guild_id": "g-zeus", "question": "은행"},
            )
            self.assertEqual(bank, 200)
            view = dashboard_view(CONN, "u-zeus-mem", "g-zeus")
            self.assertIn(str(view["recap"]["bank"]), bank_body)
            denied, denied_body = self.post_code(
                "/g/g-zeus/chat",
                {"actor": "u-lords-mem", "guild_id": "g-zeus", "question": "은행"},
            )
            self.assertEqual(denied, 403)
            self.assertNotIn(str(view["recap"]["bank"]), denied_body)
        finally:
            chat.GROK = chat.call_grok

    def test_operator_tonight_is_rejected_for_members(self):
        from product.service import web

        code, body = self.post_code(
            "/g/g-zeus/tonight",
            {
                "actor": "u-zeus-mem",
                "guild_id": "g-zeus",
                "participant": ["c-zeus-a"],
                "boss_name": "synthetic-tonight",
                "sale_minor": "10",
                "occurred_on": "2026-11-22",
            },
        )
        self.assertEqual(code, 403)
        self.assertNotIn('id="tonight"', body)
        self.assertEqual(
            web.CONN.execute(
                "SELECT COUNT(*) FROM events WHERE name = ?",
                ("synthetic-tonight",),
            ).fetchone()[0],
            0,
        )

    def test_bank_and_raid_routes_open_the_dashboard(self):
        request = urllib.request.Request(self.base + "/g/g-zeus/bank?actor=u-zeus-mem")
        opener = urllib.request.build_opener(urllib.request.HTTPRedirectHandler)
        try:
            opener.open(request, timeout=5)
        except urllib.error.HTTPError:
            pass
        raw = urllib.request.Request(self.base + "/g/g-zeus/bank?actor=u-zeus-mem")
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        try:
            urllib.request.build_opener(NoRedirect).open(raw, timeout=5)
            redirected = False
        except urllib.error.HTTPError as exc:
            redirected = exc.code == 302
            location = exc.headers.get("Location", "")
            exc.close()
            self.assertTrue(redirected)
            self.assertIn("/g/g-zeus", location)
            self.assertIn("tab-bank", location)

    def test_synthetic_combat_sheet_fills_combat_slot(self):
        from examples.adapters.common import load_contract
        from examples.adapters.zeus import extract as extract_zeus
        from product.service import web
        from product.service.pipeline import persist_extracted_specs
        from product.service.samples import ZEUS_COMBAT, ZEUS_COMBAT_SHEET

        before = web.CONN.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
        contract = load_contract()
        extracted = extract_zeus(contract, ZEUS_COMBAT_SHEET, ZEUS_COMBAT, "sha256:synthetic-face-combat")
        persist_extracted_specs(web.CONN, "g-zeus", ZEUS_COMBAT_SHEET, extracted["payload"])
        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertIn(ZEUS_COMBAT["B2"], member)
        self.assertIn('id="combat"', member)
        self.assertNotIn("sheet-grid", member)
        after = web.CONN.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
        self.assertEqual(before, after)


class LocalServiceTest(unittest.TestCase):
    def setUp(self):
        from product.service.web import Handler, reset_scenario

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

    def test_month_pages_keep_each_guild_in_its_own_state(self):
        from product.service import web

        home = self.get("/")
        for game in ("zeus", "lordsnine", "hit2"):
            self.assertIn(game, home)
        self.assertIn('id="entry"', home)
        self.assertIn("총무", home)
        self.assertNotIn("예산 100", home)
        self.assertNotIn('id="month-table"', home)

        zeus = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertIn('id="mine-table"', zeus)
        self.assertIn('id="week-table"', zeus)
        self.assertIn('id="month-table"', zeus)
        self.assertIn('id="review-table"', zeus)
        self.assertIn('id="combat"', zeus)
        self.assertIn("아직 연결 전", zeus)
        self.assertNotIn('id="tonight"', zeus)
        self.assertNotIn("sheet-grid", zeus)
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
        _assert_member_home_ops_closed(self, zeus)
        self.assertNotIn("unresolved", zeus)
        self.assertNotIn("review_required", zeus)
        self.assertNotIn("synthetic-lordsnine", zeus)
        self.assertNotIn("synthetic-hit2", zeus)
        self.assertNotIn("F2=E2", zeus)

        lords = self.get("/g/g-lords?actor=u-lords-mem")
        self.assertIn('id="mine-table"', lords)
        self.assertIn("미체크", lords)
        self.assertNotIn("<td>100</td>", _html_table(lords, "month-table"))
        _assert_member_home_ops_closed(self, lords)
        self.assertNotIn("synthetic-zeus", lords)
        lords_mine = [
            row["amount_minor"]
            for row in web.CONN.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   WHERE settlement_lines.character_id = 'c-lords-a'
                     AND settlement_runs.status = 'posted'"""
            )
        ]
        mine = _html_table(lords, "mine-table")
        for amount in lords_mine:
            self.assertIn(f"<td>{amount}</td>", mine)

        hit = self.get("/g/g-hit?actor=u-hit-mem")
        review = _html_table(hit, "review-table")
        self.assertIn("수식", review)
        self.assertIn("미해결", review)
        self.assertIn("F2=E2*1.6*0.7", review)
        self.assertIn("기초잔액", review)
        self.assertNotIn("unresolved", hit)
        self.assertNotIn("<td>100</td>", _html_table(hit, "month-table"))
        self.assertNotIn("12.32", hit)
        _assert_member_home_ops_closed(self, hit)

        outsider = self.get("/g/g-zeus?actor=user-outsider")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", outsider)
        self.assertNotIn("예산 100", outsider)
        self.assertNotIn('id="mine-table"', outsider)
        other = self.get("/g/g-zeus?actor=u-hit-mem")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", other)
        self.assertNotIn("예산 100", other)
        self.assertNotIn('id="review-table"', other)

    def test_record_lanes_match_loaded_database(self):
        from product.service import web

        pages = {
            "g-zeus": self.get("/g/g-zeus?actor=u-zeus-mem"),
            "g-lords": self.get("/g/g-lords?actor=u-lords-mem"),
            "g-hit": self.get("/g/g-hit?actor=u-hit-mem"),
        }
        actors = {"g-zeus": "u-zeus-mem", "g-lords": "u-lords-mem", "g-hit": "u-hit-mem"}
        seen = {"characters": [], "items": [], "payouts": [], "raids": []}
        for guild_id, document in pages.items():
            self.assertIn('id="recap"', document)
            self.assertIn('id="combat"', document)
            self.assertIn('id="tab-roster"', document)
            self.assertIn('id="tab-week"', document)
            self.assertIn('id="tab-contribution"', document)
            self.assertIn('id="tab-bank"', document)
            self.assertIn('id="mine-table"', document)
            self.assertIn('id="month-table"', document)
            self.assertIn('id="review-table"', document)
            self.assertNotIn("sheet-grid", document)
            _assert_member_home_ops_closed(self, document)
            self.assertNotIn("unresolved", document)
            self.assertNotIn("7주차 정산내역", document)
            self.assertNotIn("보탐 포인트", document)
            counts = {
                "characters": web.CONN.execute(
                    "SELECT COUNT(*) FROM characters WHERE guild_id = ?", (guild_id,)
                ).fetchone()[0],
                "items": web.CONN.execute(
                    "SELECT COUNT(*) FROM items WHERE guild_id = ?", (guild_id,)
                ).fetchone()[0],
                "payouts": web.CONN.execute(
                    """SELECT
                         (SELECT COUNT(*) FROM settlement_lines
                          JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                          WHERE settlement_runs.guild_id = ? AND settlement_runs.status = 'posted')
                       + (SELECT COUNT(*) FROM sheet_records
                          WHERE guild_id = ? AND kind = 'payout')""",
                    (guild_id, guild_id),
                ).fetchone()[0],
                "raids": web.CONN.execute(
                    """SELECT
                         (SELECT COUNT(*) FROM events WHERE guild_id = ?)
                       + (SELECT COUNT(*) FROM sheet_records
                          WHERE guild_id = ? AND kind = 'raid')""",
                    (guild_id, guild_id),
                ).fetchone()[0],
            }
            roster = _html_table(document, "roster-table")
            self.assertEqual(roster.count("<tr>"), counts["characters"] + 1)
            for key, value in counts.items():
                seen[key].append(value)
            payouts = web.CONN.execute(
                """SELECT characters.display_name AS display_name, settlement_lines.amount_minor AS amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   JOIN characters ON characters.character_id = settlement_lines.character_id
                   WHERE settlement_runs.guild_id = ? AND settlement_runs.status = 'posted'""",
                (guild_id,),
            ).fetchall()
            shared = _html_table(document, "payout-table")
            self.assertTrue(payouts)
            for row in payouts:
                self.assertIn(row["display_name"], shared)
                self.assertIn(f"<td>{row['amount_minor']}</td>", shared)
            personal = _html_table(document, "personal-payout-table")
            kept = {
                row["character_id"]
                for row in web.CONN.execute(
                    """SELECT character_id FROM character_links
                       WHERE user_id = ? AND status = 'kept'""",
                    (actors[guild_id],),
                )
            }
            for row in payouts:
                character_id = web.CONN.execute(
                    "SELECT character_id FROM characters WHERE display_name = ?",
                    (row["display_name"],),
                ).fetchone()["character_id"]
                if character_id in kept:
                    self.assertIn(row["display_name"], personal)
                else:
                    self.assertNotIn(row["display_name"], personal)
            bank = _html_table(document, "bank-table")
            openings = web.CONN.execute(
                "SELECT amount_minor FROM opening_balances WHERE guild_id = ?",
                (guild_id,),
            ).fetchall()
            if openings:
                self.assertIn("기초잔액", bank)
                self.assertIn("—", bank)
            remainders = web.CONN.execute(
                """SELECT amount_minor FROM ledger_entries
                   JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
                   WHERE ledger_entries.guild_id = ?
                     AND ledger_entries.kind = 'remainder'
                     AND settlement_runs.status = 'posted'""",
                (guild_id,),
            ).fetchall()
            for row in remainders:
                self.assertIn(f"<td>{row['amount_minor']}</td>", bank)
                self.assertIn("길드 잔여", bank)
            raids = _html_table(document, "raid-table")
            events = web.CONN.execute(
                "SELECT name FROM events WHERE guild_id = ?", (guild_id,)
            ).fetchall()
            self.assertTrue(events)
            for row in events:
                self.assertIn(row["name"], raids)
            roster = _html_table(document, "roster-table")
            for row in web.CONN.execute(
                "SELECT display_name FROM characters WHERE guild_id = ?", (guild_id,)
            ):
                self.assertIn(row["display_name"], roster)
        for key, values in seen.items():
            self.assertEqual(len(set(values)), 3, (key, values))
        outsider = self.get("/g/g-zeus?actor=user-outsider")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", outsider)
        self.assertNotIn('id="payout-table"', outsider)
        self.assertNotIn('id="bank-table"', outsider)
        self.assertNotIn('id="raid-table"', outsider)
        self.assertNotIn('id="counts"', outsider)
        other = self.get("/g/g-zeus?actor=u-lords-mem")
        self.assertNotIn('id="month-table"', other)
        self.assertNotIn("synthetic-zeus-alpha", other)

    def test_role_entry_opens_desks(self):
        home = self.get("/")
        self.assertIn('id="entry"', home)
        self.assertIn("총무", home)
        self.assertIn("승인자", home)
        self.assertIn("구성원", home)
        self.assertNotIn("예산 100", home)

        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertNotIn('id="tonight"', member)
        self.assertIn('id="combat"', member)
        _assert_member_home_ops_closed(self, member)

        operator = self.get("/g/g-zeus?actor=u-zeus-op")
        self.assertIn('id="desk"', operator)
        self.assertIn('id="connect"', operator)
        self.assertIn("플레이시트를 연결해요", operator)
        self.assertNotIn('id="tonight"', operator)
        self.assertIn("총무 업무", operator)
        self.assertIn('id="draft-table"', operator)

        approver = self.get("/g/g-zeus?actor=u-zeus-ap")
        self.assertIn('id="approve-desk"', approver)
        self.assertIn("승인 대기", approver)
        self.assertNotIn('id="tonight"', approver)
        self.assertNotIn('name="sale_minor"', approver)

        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        payload = urllib.parse.urlencode({"guild_id": "g-zeus", "role": "operator"}).encode("utf-8")
        opener.open(urllib.request.Request(self.base + "/login", data=payload), timeout=5)
        desk = opener.open(self.base + "/g/g-zeus", timeout=5).read().decode("utf-8")
        self.assertIn('id="desk"', desk)
        self.assertIn("총무 업무", desk)
        names = {cookie.name for cookie in jar}
        self.assertIn("guildops_actor", names)

    def test_writes_are_denied_by_role(self):
        from product.service import web

        member_add, member_body = self.post_code(
            "/g/g-zeus/events",
            {
                "actor": "u-zeus-mem",
                "guild_id": "g-zeus",
                "event_name": "synthetic-member-should-fail",
                "occurred_on": "2026-11-18",
                "starts_at": "2026-11-18T21:00",
                "event_kind": "boss",
                "boss_name": "synthetic-member-should-fail",
            },
        )
        self.assertEqual(member_add, 403)
        self.assertIn("이 세션은 이 작업을 할 수 없다.", member_body)
        self.assertNotIn('id="month-table"', member_body)
        self.assertEqual(
            web.CONN.execute(
                "SELECT COUNT(*) FROM events WHERE name = ?",
                ("synthetic-member-should-fail",),
            ).fetchone()[0],
            0,
        )
        other_add, other_body = self.post_code(
            "/g/g-zeus/events",
            {
                "actor": "u-lords-op",
                "guild_id": "g-zeus",
                "event_name": "synthetic-other-guild-should-fail",
                "occurred_on": "2026-11-18",
                "starts_at": "2026-11-18T21:00",
                "event_kind": "boss",
                "boss_name": "synthetic-other-guild-should-fail",
            },
        )
        self.assertEqual(other_add, 403)
        self.assertNotIn("synthetic-zeus-alpha", other_body)
        approver_add, _ = self.post_code(
            "/g/g-zeus/events",
            {
                "actor": "u-zeus-ap",
                "guild_id": "g-zeus",
                "event_name": "synthetic-approver-should-fail",
                "occurred_on": "2026-11-18",
                "starts_at": "2026-11-18T21:00",
                "event_kind": "boss",
                "boss_name": "synthetic-approver-should-fail",
            },
        )
        self.assertEqual(approver_add, 403)
        member_split, _ = self.post_code(
            "/g/g-zeus/settlements",
            {
                "actor": "u-zeus-mem",
                "guild_id": "g-zeus",
                "event_id": "e-zeus-w4",
                "participant": ["c-zeus-a"],
                "budget_minor": "10",
                "currency": "synthetic-coin",
            },
        )
        self.assertEqual(member_split, 403)
        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        month = _html_table(member, "month-table")
        self.assertNotIn("초안", month)
        self.assertNotIn('id="desk"', member)
        self.assertNotIn('id="draft-table"', member)

    def test_source_sheets_enter_dashboard_and_derived_sheets_do_not(self):
        from product.service import web
        from product.service.sheet_records import derived_sheet, load_workbook

        self.assertTrue(derived_sheet("7주차 정산내역"))
        self.assertTrue(derived_sheet("보탐 포인트 (3월16일~3월 23일)"))
        self.assertFalse(derived_sheet("분배금 거래내역"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "book.xlsx"
            _xlsx_book(
                path,
                {
                    "분배금 거래내역": {
                        "B1": "이름",
                        "C1": "금액",
                        "H1": "거래일자",
                        "B2": "synthetic-sheet-alpha",
                        "C2": "50",
                        "H2": "2026-11-10",
                    },
                    "7주차 정산내역": {
                        "B2": "synthetic-derived",
                        "C2": "999",
                    },
                    "게릴라쟁 참여 기록": {
                        "A1": "날짜",
                        "B1": "게릴라쟁 명",
                        "C1": "참여자",
                        "A2": "2026-11-11",
                        "B2": "synthetic-raid",
                        "C2": "synthetic-sheet-alpha",
                    },
                    "은행 총괄현황판": {
                        "B5": "캐릭터명",
                        "C5": "누적다이아",
                        "B6": "synthetic-sheet-alpha",
                        "C6": "70",
                    },
                },
            )
            load_workbook(web.CONN, path, "g-zeus", "zeus")
        page = self.get("/g/g-zeus?actor=u-zeus-mem")
        payouts = _html_table(page, "payout-table")
        self.assertIn("synthetic-sheet-alpha", payouts)
        self.assertIn("<td>50</td>", payouts)
        self.assertIn("분배금 거래내역", payouts)
        self.assertNotIn("synthetic-derived", payouts)
        self.assertNotIn("<td>999</td>", page)
        self.assertNotIn("7주차 정산내역", payouts)
        bank = _html_table(page, "bank-table")
        self.assertIn("synthetic-sheet-alpha", bank)
        self.assertIn("<td>70</td>", bank)
        raids = _html_table(page, "raid-table")
        self.assertIn("synthetic-raid", raids)
        stored = web.CONN.execute(
            """SELECT COUNT(*) FROM sheet_records
               WHERE guild_id = 'g-zeus' AND kind = 'payout' AND amount_minor = 50"""
        ).fetchone()[0]
        self.assertEqual(stored, 1)

    def test_event_page_shows_posted_ledger_without_member_forms(self):
        from product.service import web

        operator_home = self.get("/g/g-zeus?actor=u-zeus-op")
        self.assertIn('id="connect"', operator_home)
        self.assertIn("시트를 연결해요", operator_home)
        self.assertNotIn('id="tonight"', operator_home)
        member_home = self.get("/g/g-zeus?actor=u-zeus-mem")
        _assert_member_home_ops_closed(self, member_home)
        self.assertNotIn('name="event_name"', member_home)
        approver_home = self.get("/g/g-zeus?actor=u-zeus-ap")
        self.assertNotIn('name="event_name"', approver_home)

        member = self.get("/g/g-zeus/e/e-zeus-w1-mon?actor=u-zeus-mem")
        self.assertIn('id="event"', member)
        self.assertIn('id="participation-table"', member)
        self.assertIn('id="item-table"', member)
        self.assertIn('id="ledger-table"', member)
        self.assertIn("시트에서 온 일정", member)
        self.assertNotIn("<form", member)
        self.assertNotIn("아직 반영되지 않았습니다.", member)
        self.assertNotIn("unresolved", member)
        self.assertNotIn("review_required", member)
        self.assertNotIn("정정", member)
        ledger = _html_table(member, "ledger-table")
        entries = web.CONN.execute(
            """SELECT characters.display_name AS display_name,
                      ledger_entries.amount_minor AS amount_minor,
                      ledger_entries.kind AS kind
               FROM ledger_entries
               LEFT JOIN characters ON characters.character_id = ledger_entries.character_id
               WHERE ledger_entries.run_id = 'run-zeus-w1'
                 AND ledger_entries.kind != 'adjustment'"""
        ).fetchall()
        self.assertTrue(entries)
        for row in entries:
            self.assertIn(f"<td>{row['amount_minor']}</td>", ledger)
            if row["kind"] == "remainder":
                self.assertIn("길드 잔여", ledger)
                self.assertIn("<td>—</td>", ledger)
            else:
                self.assertIn(row["display_name"], ledger)
                self.assertIn("몫", ledger)
        item = _html_table(member, "item-table")
        stored_item = web.CONN.execute(
            "SELECT item_name, grade FROM items WHERE item_id = 'item-zeus-rare'"
        ).fetchone()
        self.assertIn(stored_item["item_name"], item)
        self.assertIn(stored_item["grade"], item)
        self.assertIn("검토", item)
        participation = _html_table(member, "participation-table")
        self.assertIn("참석", participation)
        self.assertNotIn("불참", participation)

        operator = self.get("/g/g-zeus/e/e-zeus-w1-mon?actor=u-zeus-op")
        self.assertIn("<form", operator)
        self.assertIn('name="character_id"', operator)
        self.assertIn('name="budget_minor"', operator)
        self.assertIn('name="grade_status"', operator)
        self.assertNotIn("/payouts/", operator)
        self.assertNotIn("정정", operator)

        unposted = self.get("/g/g-zeus/e/e-zeus-w4?actor=u-zeus-mem")
        self.assertIn('id="ledger-table"', unposted)
        self.assertIn("아직 반영되지 않았습니다.", unposted)
        self.assertNotIn("<form", unposted)

        outsider = self.get("/g/g-zeus/e/e-zeus-w1-mon?actor=u-hit-mem")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", outsider)
        self.assertNotIn('id="ledger-table"', outsider)
        self.assertNotIn('id="participation-table"', outsider)
        self.assertNotIn('id="item-table"', outsider)

    def test_added_split_posts_only_after_a_different_approver(self):
        from product.service import web

        operator = self.get("/g/g-zeus?actor=u-zeus-op")
        self.assertIn('id="month-table"', operator)
        self.assertIn("총무", operator)
        self.assertIn('id="connect"', operator)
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
        self.assertIn("일정을 추가했습니다.", added)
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
        self.assertEqual(stored_event["occurred_on"], "2026-11-18")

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
        self.assertIn("참여를 기록했습니다.", unmarked)
        self.assertIn('id="event"', unmarked)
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
        self.assertIn("참여는 참석 또는 미체크만 기록합니다.", rejected)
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
                "event_id": event_id,
                "item_id": "item-zeus-rare",
                "grade_status": "kept",
            },
        )
        self.assertIn("등급 상태를 저장했습니다.", graded)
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
        run = web.CONN.execute(
            """SELECT run_id, remainder_minor, budget_minor, status, created_by
               FROM settlement_runs WHERE event_id = ? AND status = 'draft'""",
            (event_id,),
        ).fetchone()
        run_id = run["run_id"]
        self.assertIn("초안을 만들었습니다.", drafted)
        self.assertIn(str(run["remainder_minor"]), drafted)
        self.assertEqual(run["created_by"], "u-zeus-op")
        member_during = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertNotIn(run_id, member_during)
        _assert_member_home_ops_closed(self, member_during)
        self.assertNotIn("초안을 만들었습니다.", member_during)
        member_event = self.get(f"/g/g-zeus/e/{event_id}?actor=u-zeus-mem")
        self.assertIn('id="event"', member_event)
        self.assertIn("아직 반영되지 않았습니다.", member_event)
        self.assertNotIn("<form", member_event)
        self.assertNotIn(run_id, member_event)
        self.assertNotIn("<td>10</td>", _html_table(member_event, "ledger-table"))
        operator_event = self.get(f"/g/g-zeus/e/{event_id}?actor=u-zeus-op")
        self.assertNotIn("/approve", operator_event)
        self.assertIn('name="budget_minor"', operator_event)
        approver_event = self.get(f"/g/g-zeus/e/{event_id}?actor=u-zeus-ap")
        self.assertIn("/approve", approver_event)
        self.assertNotIn('name="budget_minor"', approver_event)
        self.assertNotIn('name="event_name"', approver_event)

        denied = self.post(
            f"/runs/{run_id}/approve",
            {"actor": "u-zeus-op", "guild_id": "g-zeus"},
        )
        self.assertIn("초안을 만든 사람은 승인할 수 없습니다.", denied)
        self.assertEqual(
            web.CONN.execute("SELECT status FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()["status"],
            "draft",
        )
        approved = self.post(
            f"/runs/{run_id}/approve",
            {"actor": "u-zeus-ap", "guild_id": "g-zeus"},
        )
        self.assertIn("승인했습니다.", approved)
        self.assertEqual(
            web.CONN.execute(
                "SELECT status, approved_by, created_by FROM settlement_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()["approved_by"],
            "u-zeus-ap",
        )
        operator_approved = self.get(f"/g/g-zeus/e/{event_id}?actor=u-zeus-op")
        self.assertIn("/post", operator_approved)
        posted = self.post(
            f"/runs/{run_id}/post",
            {"actor": "u-zeus-op", "guild_id": "g-zeus", "idempotency_key": "flow-post-1"},
        )
        self.assertIn("반영했습니다.", posted)
        first_count = web.CONN.execute(
            "SELECT COUNT(*) FROM ledger_entries WHERE run_id = ?",
            (run_id,),
        ).fetchone()[0]
        self.post(
            f"/runs/{run_id}/post",
            {"actor": "u-zeus-op", "guild_id": "g-zeus", "idempotency_key": "flow-post-1"},
        )
        second_count = web.CONN.execute(
            "SELECT COUNT(*) FROM ledger_entries WHERE run_id = ?",
            (run_id,),
        ).fetchone()[0]
        self.assertEqual(first_count, second_count)
        run = web.CONN.execute(
            "SELECT status, remainder_minor, budget_minor FROM settlement_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        self.assertEqual(run["status"], "posted")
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
        _assert_member_home_ops_closed(self, member)
        self.assertNotIn("synthetic-lordsnine", member)
        posted_event = self.get(f"/g/g-zeus/e/{event_id}?actor=u-zeus-mem")
        posted_ledger = _html_table(posted_event, "ledger-table")
        self.assertNotIn("아직 반영되지 않았습니다.", posted_event)
        self.assertIn("몫", posted_ledger)
        self.assertIn("길드 잔여", posted_ledger)
        other = self.get(f"/g/g-zeus/e/{event_id}?actor=u-hit-mem")
        self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", other)
        self.assertNotIn('id="ledger-table"', other)
        self.assertNotIn('id="month-table"', other)
        self.assertNotIn("synthetic-added-boss", other)
        self.assertNotIn(f"<td>{run['budget_minor']}</td>", other)
        self.assertNotIn(f"<td>{run['remainder_minor']}</td>", other)

    def test_tax_and_siege_pools_reject_character_payouts(self):
        from product.service import web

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
            self.assertIn("세금과 공성 풀은 캐릭터 지급이 아닙니다.", body)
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

    def test_zeus_weight_shape_is_review_only(self):
        from product.service import web

        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        review = _html_table(member, "review-table")
        mine = _html_table(member, "mine-table")
        _assert_review_has_no_amount_column(self, member)
        self.assertIn("가중치 문구", review)
        self.assertIn("문구와 입력 칸이 다르다. 새 분배는 균등 분배다.", review)
        self.assertIn("synthetic-weight-policy A7", review)
        self.assertNotIn("0.5", review)
        self.assertEqual(mine.count("<td>33</td>"), 1)
        self.assertEqual(mine.count("<td>30</td>"), 1)
        self.assertNotIn("<td>40</td>", mine)
        self.assertNotIn("<td>60</td>", mine)
        self.assertNotIn("synthetic-zeus-bravo", mine)
        self.assertNotIn("synthetic-zeus-charlie", mine)
        active = [
            row["policy_type"]
            for row in web.CONN.execute(
                """SELECT policy_type FROM policy_versions
                   WHERE guild_id = 'g-zeus' AND status = 'active_for_new_events'"""
            )
        ]
        self.assertEqual(active, ["equal_split"])
        self.assertEqual(
            web.CONN.execute(
                "SELECT COUNT(*) FROM validation_issues WHERE code = 'policy_parameter_mismatch'"
            ).fetchone()[0],
            1,
        )
        posted = self.get("/g/g-zeus/e/e-zeus-w1-mon?actor=u-zeus-mem")
        ledger = _html_table(posted, "ledger-table")
        entries = web.CONN.execute(
            """SELECT amount_minor FROM ledger_entries
               WHERE run_id = 'run-zeus-w1' AND kind != 'adjustment'"""
        ).fetchall()
        self.assertTrue(entries)
        for row in entries:
            self.assertIn(f"<td>{row['amount_minor']}</td>", ledger)
        self.assertNotIn("<td>40</td>", ledger)
        self.assertNotIn("<td>60</td>", ledger)

    def test_lordsnine_wide_participation_mismatch_is_review_only(self):
        from product.service import web

        member = self.get("/g/g-lords?actor=u-lords-mem")
        review = _html_table(member, "review-table")
        mine = _html_table(member, "mine-table")
        month = _html_table(member, "month-table")
        _assert_review_has_no_amount_column(self, member)
        self.assertIn("포인트", review)
        self.assertIn("시트에 적힌 합과 행의 합이 다르다. 그 차이를 개인 지급으로 나누지 않는다.", review)
        self.assertIn("synthetic-point-rows C2", review)
        self.assertIn("synthetic-boss-north", month)
        self.assertIn("synthetic-boss-south", month)
        self.assertIn("시트", month)
        self.assertNotIn("<td>100</td>", month)
        self.assertNotIn("<td>90</td>", month)
        self.assertNotIn("<td>10</td>", month)
        self.assertNotIn("<td>90</td>", mine)
        self.assertNotIn("<td>40</td>", mine)
        self.assertNotIn("<td>50</td>", mine)
        mismatch_amount = web.CONN.execute(
            "SELECT detail FROM validation_issues WHERE code = 'source_total_mismatch'"
        ).fetchone()["detail"]
        self.assertIn("100", mismatch_amount)
        south = self.get("/g/g-lords/e/e-lords-south?actor=u-lords-mem")
        participation = _html_table(south, "participation-table")
        ledger = _html_table(south, "ledger-table")
        self.assertIn("미체크", participation)
        self.assertIn("참석", participation)
        self.assertNotIn("불참", south)
        self.assertIn("아직 반영되지 않았습니다.", south)
        self.assertNotIn("<td>10</td>", ledger)
        self.assertNotIn("<td>90</td>", ledger)
        self.assertNotIn("<td>100</td>", ledger)
        north = self.get("/g/g-lords/e/e-lords-north?actor=u-lords-mem")
        self.assertNotIn("<td>10</td>", _html_table(north, "ledger-table"))
        self.assertNotIn("불참", north)

    def test_hit2_formula_shape_is_review_only(self):
        from product.service import web

        member = self.get("/g/g-hit?actor=u-hit-mem")
        review = _html_table(member, "review-table")
        mine = _html_table(member, "mine-table")
        _assert_review_has_no_amount_column(self, member)
        self.assertIn("수식", review)
        self.assertIn("수식 문구는 보이되 계산해 넣지 않는다.", review)
        self.assertIn("F2=E2*1.6*0.7", review)
        self.assertIn("synthetic-trade-rows G2", review)
        self.assertNotIn("<td>11</td>", review)
        self.assertNotIn("11.2", member)
        self.assertNotIn("12.32", member)
        self.assertNotIn("<td>11</td>", mine)
        stored_mine = [
            row["amount_minor"]
            for row in web.CONN.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   WHERE settlement_lines.character_id = 'c-hit-a'
                     AND settlement_runs.status = 'posted'"""
            )
        ]
        for amount in stored_mine:
            self.assertIn(f"<td>{amount}</td>", mine)
        self.assertEqual(
            web.CONN.execute("SELECT written_amount_text FROM trades WHERE trade_id = 'trade-w3'").fetchone()[
                "written_amount_text"
            ],
            "11",
        )
        event = self.get("/g/g-hit/e/e-hit-w3?actor=u-hit-mem")
        ledger = _html_table(event, "ledger-table")
        posted_ledger = web.CONN.execute(
            """SELECT amount_minor FROM ledger_entries
               WHERE run_id = 'run-hit-w3' AND kind = 'credit'"""
        ).fetchall()
        self.assertTrue(posted_ledger)
        for row in posted_ledger:
            self.assertIn(f"<td>{row['amount_minor']}</td>", ledger)
        self.assertNotIn("<td>11</td>", ledger)
        self.assertNotIn("11.2", event)
        self.assertNotIn("12.32", event)
        self.assertNotIn("F2=E2*1.6*0.7", ledger)


class DashboardViewTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        self.conn.executescript((ROOT / "examples" / "db" / "draft" / "scenario_month.sql").read_text(encoding="utf-8"))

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
        stored_lords = [
            row["amount_minor"]
            for row in self.conn.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   JOIN character_links ON character_links.character_id = settlement_lines.character_id
                   WHERE character_links.user_id = 'u-lords-mem'
                     AND character_links.status = 'kept'
                     AND settlement_runs.status = 'posted'
                     AND settlement_runs.guild_id = 'g-lords'"""
            )
        ]
        self.assertEqual(sorted(row["amount_minor"] for row in lords["mine"]), sorted(stored_lords))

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

    def test_three_shapes_have_synthetic_source_without_amounts(self):
        zeus = dashboard_view(self.conn, "u-zeus-mem", "g-zeus")
        lords = dashboard_view(self.conn, "u-lords-mem", "g-lords")
        hit = dashboard_view(self.conn, "u-hit-mem", "g-hit")
        weight = next(item for item in zeus["review"] if item["reason_code"] == "policy_parameter_mismatch")
        mismatch = next(item for item in lords["review"] if item["reason_code"] == "source_total_mismatch")
        formula = next(item for item in hit["review"] if item["reason_code"] == "formula_unapplied")
        for item in (weight, mismatch, formula):
            self.assertTrue(item["sheet"].startswith("synthetic-"), item)
            self.assertTrue(item["cell"])
            self.assertNotIn("amount_minor", item)
            self.assertNotIn("amount", item)
            self.assertNotIn("written_amount_text", item)
            self.assertTrue(all(not key.startswith("amount") or item[key] is None for key in item))
        self.assertEqual(weight["kind"], "policy")
        self.assertEqual(weight["sheet"], "synthetic-weight-policy")
        self.assertEqual(weight["cell"], "A7")
        self.assertEqual(mismatch["kind"], "points")
        self.assertEqual(mismatch["sheet"], "synthetic-point-rows")
        self.assertEqual(mismatch["cell"], "C2")
        self.assertEqual(formula["kind"], "formula")
        self.assertEqual(formula["sheet"], "synthetic-trade-rows")
        self.assertEqual(formula["cell"], "G2")
        self.assertIn("1.6*0.7", formula["formula_text"])
        self.assertEqual(sorted(row["amount_minor"] for row in zeus["mine"]), [30, 33])
        lords_mine = [
            row["amount_minor"]
            for row in self.conn.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   JOIN character_links ON character_links.character_id = settlement_lines.character_id
                   WHERE character_links.user_id = 'u-lords-mem'
                     AND character_links.status = 'kept'
                     AND settlement_runs.status = 'posted'
                     AND settlement_runs.guild_id = 'g-lords'"""
            )
        ]
        self.assertEqual(sorted(row["amount_minor"] for row in lords["mine"]), sorted(lords_mine))
        hit_mine = [
            row["amount_minor"]
            for row in self.conn.execute(
                """SELECT settlement_lines.amount_minor
                   FROM settlement_lines
                   JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                   JOIN character_links ON character_links.character_id = settlement_lines.character_id
                   WHERE character_links.user_id = 'u-hit-mem'
                     AND character_links.status = 'kept'
                     AND settlement_runs.status = 'posted'
                     AND settlement_runs.guild_id = 'g-hit'"""
            )
        ]
        self.assertEqual(sorted(row["amount_minor"] for row in hit["mine"]), sorted(hit_mine))
        self.assertEqual(
            self.conn.execute(
                """SELECT COUNT(*) FROM ledger_entries
                   WHERE guild_id = 'g-hit' AND amount_minor IN (11, 12)"""
            ).fetchone()[0],
            0,
        )
        south = [
            row["status"]
            for row in self.conn.execute(
                """SELECT characters.display_name AS display_name, participations.status AS status
                   FROM participations
                   JOIN characters ON characters.character_id = participations.character_id
                   WHERE participations.event_id = 'e-lords-south'
                   ORDER BY characters.display_name"""
            )
        ]
        self.assertEqual(south, ["unmarked", "present"])
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM participations WHERE event_id = 'e-lords-south' AND status = 'absent'"
            ).fetchone()[0],
            0,
        )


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
