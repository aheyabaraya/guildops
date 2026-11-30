"""Face intake routes. Calls the shipped Next face server."""

from __future__ import annotations

import json
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from product.service.test_next_face import FACE, NextFaceTest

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

_XLSX_VECTOR_SCRIPT = """
import ExcelJS from "exceljs";
import { readFileSync, writeFileSync } from "node:fs";
const vectors = JSON.parse(readFileSync("../../ax-agent/calc_vectors.json", "utf8"));
const book = vectors[process.argv[2]];
const workbook = new ExcelJS.Workbook();
for (const tab of book.tabs) {
  const sheet = workbook.addWorksheet(tab.name);
  (tab.rows || []).forEach((row, rowIndex) => {
    (row || []).forEach((cell, colIndex) => {
      const target = sheet.getCell(rowIndex + 1, colIndex + 1);
      const formula = cell?.f ? String(cell.f).replace(/^=/, "") : "";
      if (formula) {
        target.value = { formula, result: cell?.v == null ? undefined : cell.v };
      } else if (cell?.v != null && cell.v !== "") {
        const numeric = /^-?\\d+(\\.\\d+)?$/.test(String(cell.v));
        target.value = numeric ? Number(cell.v) : cell.v;
      }
    });
  });
}
writeFileSync(process.argv[1], Buffer.from(await workbook.xlsx.writeBuffer()));
"""


def _xlsx_intake(path: Path) -> None:
    subprocess.check_call(
        ["node", "--input-type=module", "-e", _XLSX_SCRIPT, str(path)],
        cwd=str(FACE),
    )


def _xlsx_vector(path: Path, key: str) -> None:
    subprocess.check_call(
        ["node", "--input-type=module", "-e", _XLSX_VECTOR_SCRIPT, str(path), key],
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
        self.assertIn("파일을 올리면 탭을 읽어요.", page)
        self.assertIn("기본 틀로 시작해요", page)
        self.assertIn("넣어요", page)
        self.assertIn('id="unplaced-count"', page)
        self.assertIn("계산에 쓰는 시트", page)
        self.assertIn("계산 결과 시트 (검산)", page)
        self.assertIn("계산과 무관한 시트", page)
        self.assertIn('id="calc-used"', page)
        self.assertIn('id="calc-result"', page)
        self.assertIn('id="calc-unused"', page)
        self.assertRegex(page, r'id="intake-commit"[^>]*disabled')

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
        self.assertEqual(guild_tab["area"], "guild")
        roster = preview["roster"]
        self.assertTrue(any(row["name"] == "synthetic-delta" and row["characterId"] is None for row in roster))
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
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "no-formula.xlsx"
            _xlsx_vector(missing, "no_formulas")
            code, body = self.post_multipart_status(
                "/g/g-zeus/intake",
                {"role": "operator"},
                {
                    "file": (
                        "synthetic-no-formula.xlsx",
                        missing.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        self.assertEqual(code, 200, body)
        empty_preview = json.loads(body)["preview"]
        self.assertGreater(empty_preview["unplacedCount"], 0)
        code, commit = self.post_json_form(
            "/g/g-zeus/intake",
            {"role": "operator", "action": "commit", "intake_id": empty_preview["id"]},
        )
        self.assertEqual(code, 409, commit)
        self.assertEqual(commit["code"], "intake_unplaced_tabs")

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

    def test_upload_without_session_or_role_is_401(self):
        # plan 23: the 401 for a broken body with the dev role switch off is in test_face_upload_queue (Postgres face)
        code, _ = self.post_multipart_status("/g/g-zeus/intake", {}, {"file": ("sheet.xlsx", b"PK\x03\x04", "application/octet-stream")})
        self.assertEqual(code, 401)

    def test_member_cannot_post_intake(self):
        code, body = self.post_status("/g/g-zeus/intake", {"role": "member", "action": "commit"})
        self.assertEqual(code, 403)
        self.assertNotIn("synthetic-delta", body)

    def test_synthetic_guild_preview_groups_and_never_posts_amount(self):
        page = self.get("/g/g-zeus?role=operator&area=intake")
        self.assertIn("계산에 쓰는 시트", page)
        self.assertIn("계산 결과 시트 (검산)", page)
        self.assertIn("계산과 무관한 시트", page)
        self.assertRegex(page, r'id="intake-commit"[^>]*disabled')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic-guild.xlsx"
            _xlsx_vector(path, "synthetic_guild")
            code, body = self.post_multipart_status(
                "/g/g-zeus/intake",
                {"role": "operator"},
                {
                    "file": (
                        "synthetic-guild.xlsx",
                        path.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        self.assertEqual(code, 200, body)
        payload = json.loads(body)
        preview = payload["preview"]
        by_name = {tab["tabName"]: tab for tab in preview["tabs"]}
        self.assertEqual(by_name["보스 참여 기록"]["calcRole"], "input")
        self.assertEqual(by_name["보스 참여 기록"]["area"], "guild")
        self.assertEqual(by_name["내판가표"]["calcRole"], "input")
        self.assertEqual(by_name["내판가표"]["area"], "guild")
        self.assertEqual(by_name["내판가표"]["bankTab"], None)
        self.assertEqual(by_name["3주차 정산내역"]["calcRole"], "result")
        self.assertEqual(by_name["3주차 정산내역"]["area"], "bank")
        self.assertEqual(by_name["3주차 정산내역"]["bankTab"], "checks")
        self.assertNotEqual(by_name["3주차 정산내역"]["bankTab"], "ledger")
        self.assertEqual(by_name["입출금 내역"]["calcRole"], "ledger")
        self.assertEqual(by_name["연합 규칙"]["calcRole"], "none")
        self.assertEqual(by_name["연합 규칙"]["area"], "memo")
        self.assertEqual(by_name["작업시트2"]["calcRole"], "none")
        self.assertEqual(by_name["작업시트2"]["area"], "memo")
        self.assertEqual(by_name["메모장"]["calcRole"], "input")
        self.assertEqual(by_name["메모장"]["area"], "memo")
        self.assertIn("name_conflict", by_name["메모장"]["flags"])
        self.assertIn("external_ref", by_name["외부참조"]["flags"])
        self.assertEqual(preview["unplacedCount"], 0)
        for tab in preview["tabs"]:
            self.assertEqual(tab["amountEffect"], "none")
            if tab["feeds"]:
                self.assertNotEqual(tab["calcRole"], "none", tab["tabName"])
        roles = {tab["calcRole"] for tab in preview["tabs"]}
        self.assertTrue({"input", "ledger"} & roles)
        self.assertIn("result", roles)
        self.assertIn("none", roles)

    def test_unplaced_tabs_keep_commit_disabled(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "no-formula.xlsx"
            _xlsx_vector(path, "no_formulas")
            code, body = self.post_multipart_status(
                "/g/g-zeus/intake",
                {"role": "operator"},
                {
                    "file": (
                        "synthetic-no-formula.xlsx",
                        path.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        self.assertEqual(code, 200, body)
        preview = json.loads(body)["preview"]
        self.assertGreater(preview["unplacedCount"], 0)
        self.assertTrue(all(tab["area"] == "unplaced" for tab in preview["tabs"]))
        self.assertTrue(all(tab["amountEffect"] == "none" for tab in preview["tabs"]))
        page = self.get("/g/g-zeus?role=operator&area=intake")
        self.assertIn("계산에 쓰는 시트", page)
        self.assertRegex(page, r'id="intake-commit"[^>]*disabled')
        code, commit = self.post_json_form(
            "/g/g-zeus/intake",
            {"role": "operator", "action": "commit", "intake_id": preview["id"]},
        )
        self.assertEqual(code, 409, commit)
        self.assertEqual(commit["code"], "intake_unplaced_tabs")
