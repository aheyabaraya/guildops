"""GET reads DB only. Connect and record are the only workbook opens."""

from __future__ import annotations

import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import HTTPServer
from pathlib import Path

from product.service.xlsx_cells import open_count, reset_open_count

ROOT = Path(__file__).resolve().parents[2]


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
        + "".join(f"<si><t>{value}</t></si>" for value in strings)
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


class ConnectRecordTest(unittest.TestCase):
    def setUp(self):
        from product.service.web import Handler, reset_scenario

        reset_scenario()
        reset_open_count()
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.folder = tempfile.TemporaryDirectory()
        self.book = Path(self.folder.name) / "play.xlsx"
        _xlsx_book(
            self.book,
            {
                "synthetic-class-combat": {
                    "A1": "이름",
                    "B1": "전투력",
                    "A2": "synthetic-alpha",
                    "B2": "12000",
                }
            },
        )
        reset_open_count()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.folder.cleanup()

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

    def test_get_does_not_open_workbook(self):
        before = open_count()
        member = self.get("/g/g-zeus?actor=u-zeus-mem")
        operator = self.get("/g/g-zeus?actor=u-zeus-op")
        self.assertEqual(open_count(), before)
        self.assertIn('id="combat"', member)
        self.assertIn('id="connect"', operator)
        self.assertNotIn('id="tonight"', operator)
        self.assertNotIn('id="connect"', member)

    def test_member_cannot_connect(self):
        before = open_count()
        code, body = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-mem",
                "guild_id": "g-zeus",
                "workbook_path": str(self.book),
            },
        )
        self.assertEqual(code, 403)
        self.assertEqual(open_count(), before)
        self.assertNotIn("시트를 연결했어요", body)

    def test_connect_then_get_does_not_reopen_and_record_opens(self):
        before = open_count()
        self.get("/g/g-zeus?actor=u-zeus-op")
        self.assertEqual(open_count(), before)
        code, connected = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "workbook_path": str(self.book),
            },
        )
        self.assertEqual(code, 200)
        after_connect = open_count()
        self.assertGreater(after_connect, before)
        self.assertIn("시트를 연결했어요", connected)
        self.assertIn('id="tonight"', connected)
        self.assertIn("오늘 보탐 추가", connected)
        self.assertNotIn('id="connect"', connected)
        self.get("/g/g-zeus?actor=u-zeus-op")
        self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertEqual(open_count(), after_connect)
        code, recorded = self.post_code(
            "/g/g-zeus/tonight",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "participant": ["c-zeus-a"],
                "boss_name": "synthetic-connect-raid",
                "sale_minor": "9",
                "occurred_on": "2026-11-22",
            },
        )
        self.assertEqual(code, 200)
        self.assertGreater(open_count(), after_connect)
        self.assertIn("초안을 만들었습니다", recorded)
        after_record = open_count()
        week = self.get("/g/g-zeus?actor=u-zeus-mem")
        self.assertEqual(open_count(), after_record)
        self.assertIn("synthetic-connect-raid", week)
        self.assertIn('id="week-table"', week)

    def test_connect_refuses_missing_and_secret_paths(self):
        before = open_count()
        missing_code, missing = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "workbook_path": str(Path(self.folder.name) / "gone.xlsx"),
            },
        )
        self.assertEqual(missing_code, 200)
        self.assertIn("플레이시트를 연결할 수 없어요", missing)
        self.assertIn('id="connect"', missing)
        self.assertNotIn("시트를 연결했어요", missing)
        secret = Path(self.folder.name) / "guild.token.xlsx"
        secret.write_bytes(self.book.read_bytes())
        secret_code, secret_body = self.post_code(
            "/g/g-zeus/connect",
            {
                "actor": "u-zeus-op",
                "guild_id": "g-zeus",
                "workbook_path": str(secret),
            },
        )
        self.assertEqual(secret_code, 200)
        self.assertIn("플레이시트를 연결할 수 없어요", secret_body)
        self.assertNotIn("시트를 연결했어요", secret_body)
        self.assertEqual(open_count(), before)


if __name__ == "__main__":
    unittest.main()
