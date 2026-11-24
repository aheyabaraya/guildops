"""Face intake routes. Calls the shipped Next face server."""

from __future__ import annotations

import json
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from service.test_next_face import FACE, NextFaceTest

MAX_UPLOAD = 10 * 1024 * 1024

_XLSX_SCRIPT = """
import ExcelJS from "exceljs";
import { writeFileSync } from "node:fs";
const workbook = new ExcelJS.Workbook();
const guild = workbook.addWorksheet("길드원 정보");
guild.getCell("A1").value = "synthetic-delta";
guild.getCell("B1").value = 10;
guild.getCell("C1").value = { formula: "B1*2", result: 20 };
const unknown = workbook.addWorksheet("synthetic-orphan-tab");
unknown.getCell("A1").value = "keep-me";
writeFileSync(process.argv[1], Buffer.from(await workbook.xlsx.writeBuffer()));
"""


def _xlsx_intake(path: Path) -> None:
    subprocess.check_call(
        ["node", "--input-type=module", "-e", _XLSX_SCRIPT, str(path)],
        cwd=str(FACE),
    )


class FaceIntakeTest(NextFaceTest):
    def post_multipart_status(self, path: str, fields: dict, files: dict) -> tuple[int, str]:
        boundary = "syntheticboundary19"
        chunks: list[bytes] = []
        for key, value in fields.items():
            chunks.append(f"--{boundary}\r\n".encode())
            chunks.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode())
            chunks.append(str(value).encode() + b"\r\n")
        for key, (filename, content, ctype) in files.items():
            chunks.append(f"--{boundary}\r\n".encode())
            chunks.append(
                f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'.encode()
            )
            chunks.append(f"Content-Type: {ctype}\r\n\r\n".encode())
            chunks.append(content if isinstance(content, bytes) else str(content).encode())
            chunks.append(b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode())
        data = b"".join(chunks)
        headers = self._headers(path)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        request = urllib.request.Request(self.base + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=20) as res:
                return res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            return err.code, body

    def post_json_form(self, path: str, form: dict) -> tuple[int, dict | str]:
        data = urllib.parse.urlencode(form, doseq=True).encode()
        request = urllib.request.Request(self.base + path, data=data, headers=self._headers(path))
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                text = res.read().decode()
                try:
                    return res.status, json.loads(text)
                except json.JSONDecodeError:
                    return res.status, text
        except urllib.error.HTTPError as err:
            text = err.read().decode()
            err.close()
            try:
                return err.code, json.loads(text)
            except json.JSONDecodeError:
                return err.code, text

    def test_operator_intake_screen_has_s8_copy(self):
        page = self.get("/g/g-zeus?role=operator&area=intake")
        self.assertIn('id="connect"', page)
        self.assertIn("올리면 탭을 모두 읽어요. 원본 칸은 바꾸지 않아요.", page)
        self.assertIn("기본 틀로 시작해요", page)
        self.assertIn("넣어요", page)
        self.assertIn('id="unplaced-count"', page)

    def test_upload_keeps_formula_text_and_commit_with_unplaced_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.xlsx"
            _xlsx_intake(path)
            code, body = self.post_multipart_status(
                "/g/g-zeus/intake",
                {"role": "operator"},
                {
                    "file": (
                        "synthetic.xlsx",
                        path.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        self.assertEqual(code, 200, body)
        payload = json.loads(body)
        self.assertTrue(payload["ok"])
        preview = payload["preview"]
        guild_tab = next(tab for tab in preview["tabs"] if tab["tabName"] == "길드원 정보")
        formula_cell = guild_tab["cells"][0][2]
        self.assertEqual(formula_cell["f"], "B1*2")
        self.assertNotEqual(formula_cell["f"], "20")
        self.assertEqual(formula_cell["v"], "20")
        self.assertEqual(guild_tab["cells"][0][0]["v"], "synthetic-delta")
        self.assertGreater(preview["unplacedCount"], 0)
        roster = preview["roster"]
        self.assertTrue(any(row["name"] == "synthetic-delta" and row["characterId"] is None for row in roster))
        code, commit = self.post_json_form(
            "/g/g-zeus/intake",
            {"role": "operator", "action": "commit", "intake_id": preview["id"]},
        )
        self.assertEqual(code, 409, commit)
        self.assertEqual(commit["code"], "intake_unplaced_tabs")
        code, decided = self.post_json_form(
            "/g/g-zeus/intake",
            {
                "role": "operator",
                "action": "decide",
                "proposal_id": next(row["id"] for row in roster if row["name"] == "synthetic-delta"),
                "accept": "1",
            },
        )
        self.assertEqual(code, 200, decided)
        self.assertTrue(decided["characterId"])
        code, again = self.post_json_form(
            "/g/g-zeus/intake",
            {"role": "operator", "action": "commit", "intake_id": preview["id"]},
        )
        self.assertEqual(again["code"], "intake_unplaced_tabs")
        self.assertEqual(code, 409)

    def test_csv_xls_and_oversize_never_reach_parser(self):
        code, csv_body = self.post_multipart_status(
            "/g/g-zeus/intake",
            {"role": "operator"},
            {"file": ("sheet.csv", b"a,b\n1,2\n", "text/csv")},
        )
        self.assertEqual(code, 400, csv_body)
        self.assertIn("intake_file_rejected", csv_body)
        code, xls_body = self.post_multipart_status(
            "/g/g-zeus/intake",
            {"role": "operator"},
            {"file": ("sheet.xls", b"not-an-xlsx", "application/vnd.ms-excel")},
        )
        self.assertEqual(code, 400, xls_body)
        self.assertIn("intake_file_rejected", xls_body)
        huge = b"PK" + b"0" * (MAX_UPLOAD + 1)
        code, big_body = self.post_multipart_status(
            "/g/g-zeus/intake",
            {"role": "operator"},
            {
                "file": (
                    "sheet.xlsx",
                    huge,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        self.assertEqual(code, 400, big_body)
        self.assertIn("intake_file_rejected", big_body)

    def test_member_cannot_post_intake(self):
        code, body = self.post_status("/g/g-zeus/intake", {"role": "member", "action": "commit"})
        self.assertEqual(code, 403)
        self.assertNotIn("synthetic-delta", body)
